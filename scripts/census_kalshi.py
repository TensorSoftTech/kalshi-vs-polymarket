#!/usr/bin/env python3
"""Measure Kalshi global historical-trades volume for representative days
(2024 election day, 2023, a recent quiet day) to derive trade-walk budgets."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
BASE = "https://api.elections.kalshi.com/trade-api/v2"
p = Progress("kalshi_census")
res = {}
for label, ts in [("2024-11-05 election", 1730764800), ("2023-11-15", 1700006400), ("2026-05-15", 1778803200)]:
    n, pages, cur = 0, 0, ""
    t0 = time.time()
    while pages < 5000:
        u = f"{BASE}/historical/trades?min_ts={ts}&max_ts={ts+86400}&limit=1000" + (f"&cursor={cur}" if cur else "")
        d = fetch("kalshi", u)
        rows = d.get("trades", [])
        n += len(rows); pages += 1; cur = d.get("cursor", "")
        p.tick(rows=len(rows), day=label, pages=pages)
        if not cur or not rows: break
    res[label] = {"trades": n, "pages": pages, "secs": round(time.time()-t0)}
    log(f"{label}: {res[label]}")
    json.dump(res, open(os.path.join(os.path.dirname(__file__), "..", "raw", "kalshi_census_days.json"), "w"), indent=1)
p.done(str(res))
