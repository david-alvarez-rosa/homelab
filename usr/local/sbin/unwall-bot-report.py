#!/usr/bin/env python3
"""Daily digest of bot activity on the UnWall API from yesterday's nginx logs.

Prints to stdout; with --mail, sends it to root. Pass log paths to override the defaults.
"""
import collections, datetime, glob, gzip, ipaddress, json, re, time, subprocess, sys, urllib.parse

D = "/var/log/nginx"
C = collections.Counter
ACCESS = re.compile(r'^(\S+) (\S+) - \S+ \[[^\]]+\] "(\S+) (\S+) [^"]*" (\d+) \d+ "[^"]*" "([^"]*)"')
PROOF = re.compile(r'^(\S+) (\S+) (\d+) proof="([^"]*)" origin="[^"]*" site=(\S*) dest=\S* mode=\S* asn=(\S*) lang="[^"]*" "\S+ (\S+)[^"]*" "([^"]*)"')
FRONT = {"unwall.app", "www.unwall.app", "direct.unwall.app", "live.unwall.app", "direct.live.unwall.app"}


def rotated(name):
    """Yesterday's file: logrotate keeps .1 plain (delaycompress)."""
    return [p for p in (f"{D}/{name}.1",) if glob.glob(p)]


def lines(paths):
    for p in paths:
        with (gzip.open if p.endswith(".gz") else open)(p, "rt", errors="replace") as f:
            yield from f


def client(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return ip if a.version == 4 else str(ipaddress.ip_network(f"{ip}/64", strict=False))


def blocked_nets():
    try:
        text = open("/etc/nginx/conf.d/unwall-blocklist.conf").read()
    except OSError:
        return []
    return [ipaddress.ip_network(m, strict=False) for m in re.findall(r"^\s*([0-9a-fA-F.:]+(?:/\d+)?) 1;", text, re.M)]


BLOCKED = blocked_nets()
try:
    OWN = {l.split("#")[0].strip() for l in open("/etc/unwall-autoban-allow")}
except OSError:
    OWN = set()


def blocked(key):
    try:
        net = ipaddress.ip_network(key, strict=False)
    except ValueError:
        return False
    return any(net.version == b.version and net.overlaps(b) for b in BLOCKED)


def target_host(path):
    q = urllib.parse.parse_qs(path.partition("?")[2])
    return urllib.parse.urlsplit((q.get("url") or [""])[0]).hostname or "?"


def access_report(paths, out):
    new = lambda: dict(ok=0, n=0, other=0, st=C(), hosts=C(), ua=C(), lower=0, headless=0, urls=C(), served_ua=set())
    clients = collections.defaultdict(new)
    status = C()
    for line in lines(paths):
        m = ACCESS.match(line)
        if not m:
            continue
        host, ip, _, path, st, ua = m.groups()
        if ip == "127.0.0.1":
            continue
        d = clients[client(ip)]
        if host in FRONT or (host.endswith("api.unwall.app") and not path.startswith("/fetch?")):
            d["other"] += 1
            continue
        if not host.endswith("api.unwall.app"):
            continue
        d["n"] += 1
        d["st"][st] += 1
        d["ua"][ua] += 1
        status[st] += 1
        if re.search(r"[?&]url=https?%3a", path):
            d["lower"] += 1
        if "HeadlessChrome" in ua:
            d["headless"] += 1
        d["urls"][path.partition("&")[0]] += 1
        if st in ("200", "304"):
            d["ok"] += 1
            d["hosts"][target_host(path)] += 1
            d["served_ua"].add(ua)

    def row(k, d):
        return (f"{d['n']:>6} ok={d['ok']:<5} {k:<40} {dict(d['st'].most_common(3))} "
                f"{[h for h, _ in d['hosts'].most_common(2)]} {d['ua'].most_common(1)[0][0][:50]!r}"
                + ("  [since blocklisted]" if d["ok"] and blocked(k) else ""))

    total = sum(status.values())
    out(f"/fetch requests: {total}  " + "  ".join(f"{s}:{n}" for s, n in status.most_common(6)))
    out(f"clients: {sum(1 for d in clients.values() if d['n'])}")
    out("\n== Getting through: API-only clients (>=10 served, no asset/xfetch/bootstrap/page traffic)")
    sus = sorted(((k, d) for k, d in clients.items() if d["ok"] >= 10 and d["other"] == 0), key=lambda kv: -kv[1]["ok"])
    for k, d in sus[:25]:
        out(row(k, d))
    out(f"({len(sus)} clients, {sum(d['ok'] for _, d in sus)} served requests)" if sus else "(none)")
    out("\n== Getting through: heaviest served clients")
    for k, d in sorted(clients.items(), key=lambda kv: -kv[1]["ok"])[:10]:
        if d["ok"]:
            out(row(k, d) + f" other={d['other']}")
    out("\n== Refused: top clients (403/429)")
    refused = lambda d: d["st"]["403"] + d["st"]["429"]
    for k, d in sorted(clients.items(), key=lambda kv: -refused(kv[1]))[:15]:
        if refused(d) >= 20:
            out(row(k, d))
    out("\n== Served but behaving like a script (review by hand)")
    odd = []
    for k, d in clients.items():
        if d["ok"] < 5 or blocked(k) or k in OWN:
            continue
        why = []
        if d["headless"]:
            why.append(f"{d['headless']} HeadlessChrome requests")
        top = d["urls"].most_common(1)[0][1]
        if top >= 15:
            why.append(f"one URL fetched {top}x")
        if len(d["served_ua"]) >= 5:
            why.append(f"{len(d['served_ua'])} user agents served")
        if why:
            odd.append((k, d, why))
    for k, d, why in sorted(odd, key=lambda r: -r[1]["ok"])[:15]:
        out(row(k, d) + "  <- " + ", ".join(why))
    if not odd:
        out("(none)")
    try:
        bans = json.load(open("/var/lib/unwall-autoban.json"))
    except (OSError, ValueError):
        bans = {}
    out(f"\n== Auto-banned (unwall-autoban.py): {len(bans)}")
    for k, v in sorted(bans.items(), key=lambda kv: -kv[1]["since"]):
        out(f"  {k:<40} since {time.strftime('%m-%d %H:%M', time.localtime(v['since']))}  "
            f"{v['marked']} automation requests, then {v['served']} served unmarked")
    low = sum(d["lower"] for d in clients.values())
    out(f"\nlowercase-escaped url= requests: {low} from {sum(1 for d in clients.values() if d['lower'])} clients")


def proof_report(paths, out):
    served, denied = C(), C()
    noproof_ua = C()
    day = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    for line in lines(paths):
        m = PROOF.match(line)
        if not m:
            continue
        ts, ip, st, proof, site, asn, path, ua = m.groups()
        if ip == "127.0.0.1" or not ts.startswith(day):
            continue
        key = ("NO-PROOF" if proof == "-" else "webdriver-proof" if re.match(r"0\d", proof) else "proof",
               f"site={site}", "hosting" if asn else "")
        if st[0] in "23":
            served[key] += 1
            if proof == "-":
                noproof_ua[ua[:70]] += 1
        elif st == "403":
            denied[key + (("xfetch (incl. upstream 403s)",) if path.startswith("/xfetch") else ("HeadlessChrome",) if "HeadlessChrome" in ua else ())] += 1
    n = sum(served.values())
    if not n:
        out("\n(no proof shadow log for yesterday)")
        return
    missing = sum(v for k, v in served.items() if k[0] == "NO-PROOF")
    out(f"\n== Proof gate (/fetch + /xfetch): {n} served, {missing} without a proof ({100 * missing / n:.1f}%)")
    for k, v in served.most_common(8):
        out(f"{v:>7} served  {' '.join(x for x in k if x)}")
    for k, v in denied.most_common(8):
        out(f"{v:>7} 403     {' '.join(x for x in k if x)}")
    out("-- served without a proof, by user agent")
    for ua, v in noproof_ua.most_common(8):
        out(f"{v:>7} {ua}")


def main():
    args = [a for a in sys.argv[1:] if a != "--mail"]
    buf = []
    out = buf.append
    out("UnWall bot report (yesterday's logs)\n")
    access_report(args or rotated("access.log"), out)
    proof_report(rotated("unwall-fetch-proof.log") if not args else [], out)
    text = "\n".join(buf) + "\n"
    if "--mail" in sys.argv:
        subprocess.run(["mail", "-s", "UnWall bot report", "root"], input=text, text=True, check=True)
    else:
        sys.stdout.write(text)


main()
