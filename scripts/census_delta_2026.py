#!/usr/bin/env python3
"""CENSUS 2026 sports in-game delta class: full tape (capped 3 pages) for a random
2,000-market sample -> per-market lifetime fills + notional -> class total estimate w/ CI."""
import sys, os, json, random, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch
from concurrent.futures import ThreadPoolExecutor
from progress import Progress
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
skip = set()
for l in open(os.path.join(R, "cohort_pm.tsv")): skip.add(l.split("\t")[0])
for l in open(os.path.join(R, "universe_pm_markets.jsonl")):
    try: skip.add(json.loads(l).get("conditionId"))
    except: continue
cand = []
for l in open(os.path.join(R, "clob_sports.jsonl")):
    r = json.loads(l)
    if r["condition_id"] not in skip and (r.get("end") or "")[:4] == "2026":
        cand.append(r["condition_id"])
random.seed(int(os.environ.get("SEED", "404")))
samp = random.sample(cand, min(2000, len(cand)))
p = Progress("census2k", of=len(samp))
def full(cid):
    rows = 0; usd = 0.0; cur = ""
    for _ in range(3):
        u = f"https://data-api.polymarket.com/v2/trades?condition_id={cid}&limit=1000" + (f"&pagination.cursor={urllib.parse.quote(cur, safe='')}" if cur else "")
        try: d = fetch("pmtrades", u)
        except Exception: return None
        rs = d.get("data", []); rows += len(rs)
        for r in rs: usd += float(r.get("size") or 0) * float(r.get("price") or 0)
        cur = (d.get("pagination") or {}).get("next_cursor", "")
        if len(rs) < 1000 or not cur: break
    return (rows, usd)
with ThreadPoolExecutor(10) as ex:
    res = [r for r in ex.map(full, samp) if r]
p.tick(rows=len(res))
import statistics
us = sorted(u for _, u in res); n = len(us); mean = statistics.mean(us); sd = statistics.stdev(us)
N = len(cand)
out = {"N_class": N, "n_sample": n, "mean_usd": mean, "sum_est_usd": mean * N,
       "ci95_total": [ (mean - 1.96*sd/(n**.5))*N, (mean + 1.96*sd/(n**.5))*N ],
       "zero_frac": sum(1 for u in us if u == 0)/n,
       "p50": us[n//2], "p90": us[int(n*.9)], "p99": us[int(n*.99)], "max": us[-1],
       "pages_est": sum(max(1, -(-r//1000)) for r, _ in res)/n*N}
json.dump(out, open(os.path.join(R, "census_2026_sports.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
