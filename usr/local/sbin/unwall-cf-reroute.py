#!/usr/bin/env python3
import json
import os
import socket
import ssl
import subprocess
import sys
import time

TABLE = "unwall_cf"
MARK = 0x66
CF_RANGES = [
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
    "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
    "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
    "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
]
TARGETS = (os.environ.get("CF_REROUTE_TARGETS") or
           "188.114.98.5 188.114.99.5 104.21.48.7 104.21.96.1 172.67.70.5").split()
CANARY = os.environ.get("CF_REROUTE_CANARY", "unwall.app")
EXTRA_SOURCES = (os.environ.get("CF_REROUTE_SOURCES") or "").split()

UNANSWERED_S = 3
PENDING_TTL_S = 20
ENTRY_TTL_S = 20 * 60
RECHECK_S = 10 * 60
REACHABLE_TTL_S = 60
TARGET_TTL_S = 10 * 60
PROBE_TIMEOUT_S = 2.5
MAX_ENTRIES = 500
MAX_PROBES_PER_TICK = 20

RULESET = f"""
table ip {TABLE} {{
  set cf {{ type ipv4_addr; flags interval; elements = {{ {", ".join(CF_RANGES)} }} }}
  set pending {{ type ipv4_addr . ipv4_addr; flags dynamic,timeout; timeout {PENDING_TTL_S}s; size 8192; }}
  map reroute {{ type ipv4_addr . ipv4_addr : ipv4_addr; flags timeout; timeout {ENTRY_TTL_S}s; size 4096; }}
  chain rewrite {{
    type nat hook output priority -110;
    meta mark != {MARK} meta l4proto {{ tcp, udp }} th dport {{ 80, 443 }} dnat to ip saddr . ip daddr map @reroute
  }}
  chain syn_out {{
    type filter hook output priority 10;
    meta mark != {MARK} ip daddr @cf tcp dport {{ 80, 443 }} tcp flags & (syn | ack) == syn add @pending {{ ip saddr . ip daddr }}
  }}
  chain synack_in {{
    type filter hook input priority 10;
    ip saddr @cf tcp sport {{ 80, 443 }} tcp flags & (syn | ack) == (syn | ack) delete @pending {{ ip daddr . ip saddr }}
  }}
}}
"""


def nft(*args, stdin=None, check=True):
    return subprocess.run(["nft", *args], input=stdin, text=True, capture_output=True, check=check)


def log(*parts):
    print(*parts, flush=True)


def connect(src, dst):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, MARK)
    sock.settimeout(PROBE_TIMEOUT_S)
    sock.bind((src, 0))
    sock.connect((dst, 443))
    return sock


def blocked(src, dst):
    for attempt in range(2):
        try:
            sock = connect(src, dst)
        except OSError:
            continue
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            with ctx.wrap_socket(sock, server_hostname=CANARY):
                return False
        except ssl.SSLCertVerificationError:
            return True
        except OSError:
            return False
        finally:
            sock.close()
    return True


def serves_canary(src, dst):
    try:
        sock = connect(src, dst)
    except OSError:
        return False
    try:
        with ssl.create_default_context().wrap_socket(sock, server_hostname=CANARY):
            return True
    except OSError:
        return False
    finally:
        sock.close()


def default_source():
    out = subprocess.run(["ip", "-4", "route", "get", "104.21.0.1"], text=True, capture_output=True).stdout.split()
    return out[out.index("src") + 1] if "src" in out else ""


class Rerouter:
    def __init__(self):
        self.sources = [s for s in dict.fromkeys([default_source(), *EXTRA_SOURCES]) if s]
        self.entries = {}    # (src, dst) -> (target, recheck_at)
        self.reachable = {}  # (src, dst) -> until
        self.targets = {}    # src -> (target, until)

    def target_for(self, src, avoid):
        cached = self.targets.get(src)
        now = time.monotonic()
        if cached and cached[1] > now and cached[0] != avoid:
            return cached[0]
        for candidate in TARGETS:
            if candidate != avoid and serves_canary(src, candidate):
                self.targets[src] = (candidate, now + TARGET_TTL_S)
                return candidate
        self.targets.pop(src, None)
        return ""

    def set_entry(self, src, dst, target):
        nft("delete", "element", "ip", TABLE, "reroute", f"{{ {src} . {dst} }}", check=False)
        nft("add", "element", "ip", TABLE, "reroute", f"{{ {src} . {dst} : {target} }}")
        if self.entries.get((src, dst), ("",))[0] != target:
            log(f"reroute {dst} -> {target} from {src}")
        self.entries[(src, dst)] = (target, time.monotonic() + RECHECK_S)

    def drop_entry(self, src, dst, why):
        nft("delete", "element", "ip", TABLE, "reroute", f"{{ {src} . {dst} }}", check=False)
        if self.entries.pop((src, dst), None):
            log(f"restore {dst} from {src}: {why}")

    def judge(self, src, dst):
        if not blocked(src, dst):
            self.reachable[(src, dst)] = time.monotonic() + REACHABLE_TTL_S
            self.drop_entry(src, dst, "reachable again")
            return False
        target = self.target_for(src, dst) if len(self.entries) < MAX_ENTRIES or (src, dst) in self.entries else ""
        if target:
            self.set_entry(src, dst, target)
        else:
            self.drop_entry(src, dst, "no reachable alternate")
        return True

    def unanswered(self):
        raw = nft("-j", "list", "set", "ip", TABLE, "pending", check=False).stdout
        try:
            items = json.loads(raw)["nftables"]
        except (ValueError, KeyError):
            return []
        found = []
        for item in items:
            for elem in item.get("set", {}).get("elem", []):
                body = elem.get("elem", {})
                pair = body.get("val", {}).get("concat")
                if pair and body.get("timeout", PENDING_TTL_S) - body.get("expires", PENDING_TTL_S) >= UNANSWERED_S:
                    found.append(tuple(pair))
        return found

    def tick(self):
        now = time.monotonic()
        self.reachable = {k: until for k, until in self.reachable.items() if until > now}
        probes = 0
        for src, dst in self.unanswered():
            if (src, dst) in self.entries or (src, dst) in self.reachable:
                continue
            if probes >= MAX_PROBES_PER_TICK:
                break
            probes += 1
            if self.judge(src, dst):
                for other in self.sources:
                    if other != src and (other, dst) not in self.entries:
                        self.judge(other, dst)
        for (src, dst), (_, recheck_at) in list(self.entries.items()):
            if recheck_at <= now:
                self.judge(src, dst)


def main():
    nft("delete", "table", "ip", TABLE, check=False)
    if "--remove" in sys.argv:
        return
    nft("-f", "-", stdin=RULESET)
    rerouter = Rerouter()
    log("watching Cloudflare ranges; sources:", " ".join(rerouter.sources), "targets:", " ".join(TARGETS))
    while True:
        try:
            rerouter.tick()
        except subprocess.CalledProcessError as err:
            log("nft failed:", (err.stderr or "").strip())
        time.sleep(2)


if __name__ == "__main__":
    main()
