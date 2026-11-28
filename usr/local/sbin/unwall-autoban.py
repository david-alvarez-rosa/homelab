#!/usr/bin/env python3
"""Ban clients that are caught automating the web app and then get served under a clean identity.

A client (IPv4 address or IPv6 /64) is banned for BAN_DAYS when, within the scanned proof logs, it
sent at least MIN_AUTOMATION requests marked as automation (HeadlessChrome user agent, or a proof
nonce with the WebDriver leading zero) and afterwards had at least MIN_SERVED /fetch requests served
without either mark, under an Accept-Language it also used while marked. The mark alone is not
enough: the homelab's own tests, search-engine renderers and archive.org all send HeadlessChrome.

Writes /etc/nginx/unwall-autoban.geo (included by the geo block in conf.d/unwall-blocklist.conf)
and reloads nginx when the set changes. --dry-run prints what it would ban. Addresses or networks
listed one per line in /etc/unwall-autoban-allow are never banned.
"""
import collections, ipaddress, json, os, re, subprocess, sys, time

LOGS = ["/var/log/nginx/unwall-fetch-proof.log.1", "/var/log/nginx/unwall-fetch-proof.log"]
GEO = "/etc/nginx/unwall-autoban.geo"
STATE = "/var/lib/unwall-autoban.json"
ALLOW = "/etc/unwall-autoban-allow"
STATIC = "/etc/nginx/conf.d/unwall-blocklist.conf"
BAN_DAYS = 7
MIN_AUTOMATION = 20
MIN_SERVED = 3
LINE = re.compile(r'^\S+ (\S+) (\d+) proof="([^"]*)" origin="[^"]*" site=\S* dest=\S* mode=\S* asn=\S* lang="([^"]*)" "\S+ (\S+)[^"]*" "([^"]*)"')
SHARED = ["104.28.0.0/16", "2a09:bac0::/29"]


def client(ip):
    a = ipaddress.ip_address(ip)
    return ipaddress.ip_network(ip if a.version == 4 else f"{ip}/64", strict=False)


def allowed():
    nets = list(SHARED)
    try:
        nets += [l.split("#")[0].strip() for l in open(ALLOW)]
    except OSError:
        pass
    try:
        nets += re.findall(r"^\s*([0-9a-fA-F.:]+(?:/\d+)?) 1;", open(STATIC).read(), re.M)
    except OSError:
        pass
    return [ipaddress.ip_network(n, strict=False) for n in nets if n]


def offenders():
    marked, served, langs = collections.Counter(), collections.Counter(), collections.defaultdict(set)
    for path in LOGS:
        try:
            f = open(path, errors="replace")
        except OSError:
            continue
        with f:
            for line in f:
                m = LINE.match(line)
                if not m:
                    continue
                ip, status, proof, lang, url, ua = m.groups()
                try:
                    key = client(ip)
                except ValueError:
                    continue
                if "HeadlessChrome" in ua or re.match(r"0\d", proof):
                    marked[key] += 1
                    langs[key].add(lang)
                elif status in ("200", "304") and url.startswith("/fetch?") and lang in langs[key]:
                    served[key] += 1
    return {k: (marked[k], served[k]) for k in marked if marked[k] >= MIN_AUTOMATION and served[k] >= MIN_SERVED}


def main():
    dry = "--dry-run" in sys.argv
    allow = allowed()
    now = time.time()
    try:
        state = json.load(open(STATE))
    except (OSError, ValueError):
        state = {}
    bans = {k: v for k, v in state.items() if v["until"] > now}
    for key, (marked, served) in offenders().items():
        if key.is_private or key.is_loopback or any(key.version == a.version and key.overlaps(a) for a in allow):
            continue
        k = str(key)
        if k not in bans:
            print(f"ban {k}: {marked} automation requests, then {served} served unmarked")
        bans.setdefault(k, {"since": now, "marked": marked, "served": served})["until"] = now + BAN_DAYS * 86400
    if dry:
        return
    geo = "".join(f"{k} 1;\n" for k in sorted(bans))
    try:
        old = open(GEO).read()
    except OSError:
        old = None
    if geo != old:
        with open(GEO, "w") as f:
            f.write(geo)
        if subprocess.run(["nginx", "-t"], capture_output=True).returncode:
            with open(GEO, "w") as f:
                f.write(old or "")
            sys.exit("nginx -t failed; ban list reverted")
        subprocess.run(["systemctl", "reload", "nginx"], check=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(bans, f, indent=1)
    os.replace(tmp, STATE)


main()
