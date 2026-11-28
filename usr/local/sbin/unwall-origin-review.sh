#!/bin/bash
set -u
D=/var/log/nginx
TESTS='evil\.example|evilunwall\.app|shadowlog-test|^[^ ]+ 127\.0\.0\.1 '
read_log() { zcat -f "$D/$1"* 2>/dev/null | grep -vE "$TESTS"; }
routes() { sed -E 's/^[^ ]+ [^ ]+ ("[^"]*") .* ([0-9]{3}) "[A-Z]+ \/([a-zA-Z-]*).*/\1 \/\3 \2/' | sort | uniq -c | sort -rn | head -"$1"; }
report() {
  echo "UnWall Origin rule review, $(date)"
  echo
  echo "== Foreign Origin: origin, route, status (403 = blocked by the rule)"
  read_log unwall-foreign-origin.log | routes 40
  echo
  echo "== Blocked requests from origins mentioning unwall (should be empty)"
  read_log unwall-foreign-origin.log | grep -E ' "[^"]*unwall[^"]*" .* 403 "' | routes 20
  echo
  echo "== Origin: null by route (is the /asset exception used at all?)"
  read_log unwall-foreign-origin.log | grep ' "null" ' | routes 10
  echo
  echo "== Headless /asset shadow log: enforce a 403 only if this is mostly non-readers"
  echo "requests: $(read_log unwall-asset-headless.log | wc -l)  distinct IPs: $(read_log unwall-asset-headless.log | awk '{print $2}' | sort -u | wc -l)"
  echo "-- top user agents"
  read_log unwall-asset-headless.log | sed -E 's/.*"([^"]*)"$/\1/' | cut -c1-90 | sort | uniq -c | sort -rn | head -15
  echo "-- top IPs by requests"
  read_log unwall-asset-headless.log | awk '{print $2}' | sort | uniq -c | sort -rn | head -10
}
if [ "${1:-}" = --mail ]; then report | mail -s "UnWall Origin rule review" root; else report; fi
