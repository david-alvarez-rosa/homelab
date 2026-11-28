#!/usr/bin/env python3
"""Rebuild the nginx geo map of hosting-provider prefixes from iptoasn.com data."""
import gzip, ipaddress, os, re, shutil, subprocess, sys, urllib.request

URL = "https://iptoasn.com/data/ip2asn-combined.tsv.gz"
DATA = "/var/lib/unwall-asn/ip2asn-combined.tsv.gz"
OUT = "/etc/nginx/conf.d/unwall-hosting-asn.conf"

KW = re.compile(r"\b(hosting|hoster|webhost|cloud|servers?|vps|datacent(er|re)|data cent(er|re)|dedicated|colocation|digitalocean|ovh|hetzner|linode|vultr|choopa|contabo|leaseweb|g-core|gcore|frantech|ponynet|oracle|amazon|aws|google|microsoft|azure|alibaba|tencent|scaleway|hostinger|ionos|psychz|quadranet|zenlayer|netcup|aeza)\b", re.I)
EXTRA = {215467, 40663, 44894, 202422, 53667, 36114, 40021, 209101, 215811, 43362, 34665, 35100, 11878,
         20738, 44144, 202044, 11798, 36352, 18779}
KEEP = {13335, 54113, 20940, 16625, 36183, 62044, 22616, 212238, 60068, 9009, 16591, 35540, 41012, 394089}

def fetch():
    tmp = DATA + ".new"
    req = urllib.request.Request(URL, headers={"User-Agent": "unwall-asn-update"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    if os.path.getsize(tmp) < 5_000_000:
        sys.exit("download too small, keeping current data")
    os.replace(tmp, DATA)

def build():
    lines = []
    for l in gzip.open(DATA, "rt", errors="replace"):
        a, b, n, _, name = l.rstrip("\n").split("\t")
        n = int(n)
        if not n or n in KEEP or not (n in EXTRA or KW.search(name)):
            continue
        for net in ipaddress.summarize_address_range(ipaddress.ip_address(a), ipaddress.ip_address(b)):
            lines.append(f"  {net} {n};\n")
    return lines

def nginx_ok():
    return subprocess.run(["nginx", "-t"], capture_output=True).returncode == 0

def main():
    if "--no-download" not in sys.argv:
        fetch()
    lines = build()
    if len(lines) < 10000:
        sys.exit(f"only {len(lines)} prefixes, refusing to write")
    prev = open(OUT).read() if os.path.exists(OUT) else None
    with open(OUT, "w") as f:
        f.write("geo $unwall_hosting_asn {\n  default \"\";\n" + "".join(lines) + "}\n")
    if not nginx_ok():
        if prev is None:
            os.remove(OUT)
        else:
            open(OUT, "w").write(prev)
        sys.exit("nginx -t failed, restored previous map")
    subprocess.run(["systemctl", "reload", "nginx"], check=True)
    print(f"{len(lines)} prefixes")

main()
