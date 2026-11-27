#!/usr/bin/env python3
"""One-off: slim + dedupe universe_pm_markets.jsonl (drop fat seed fields, dupes)."""
import json, os
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw", "universe_pm_markets.jsonl")
tmp = p + ".slim"
keep = ("src","id","conditionId","question","slug","startDate","endDate","volumeNum","volume24hr","liquidityNum","category","closed","negRisk")
n = d = 0
seen = set()
with open(tmp, "w") as o:
    for l in open(p):
        try: m = json.loads(l)
        except Exception: d += 1; continue
        key = (m.get("conditionId"), m.get("src"))
        if key in seen: d += 1; continue
        seen.add(key); n += 1
        o.write(json.dumps({k: m[k] for k in keep if k in m}) + "\n")
os.replace(tmp, p)
print("kept", n, "dropped", d)
