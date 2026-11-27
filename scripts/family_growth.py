#!/usr/bin/env python3
"""Kalshi monthly notional by venue category (window <= 2026-09-16) -> data/family_growth.csv.
Source: the deduped rollup directly (market_days csv may not exist yet at this chain point;
same series->category logic as make_study_tables)."""
import os, json, csv, datetime, collections
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw"); D = os.path.join(HERE, "..", "data")
CUT = "2026-09-17"
SER = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); SER[s["series_ticker"].split("-")[0].upper()] = s.get("category") or "?"
def cat(tk):
    pre = tk.split("-")[0].upper(); k = pre
    while k and k not in SER: k = k[:-1]
    return SER.get(k, "?")
def norm(d):
    if str(d).isdigit(): return (datetime.date(1970,1,1)+datetime.timedelta(days=int(d)//86400)).isoformat()
    return str(d)[:10]
agg = collections.defaultdict(float)
for l in open(os.path.join(R, "kalshi_rollup_final.jsonl")):
    r = json.loads(l); d = norm(r["day"])
    if d >= CUT: continue
    agg[(d[:7], cat(r["ticker"]))] += r["taker_yes_usd"] + r["taker_no_usd"]
months = sorted({m for m, _ in agg}); cats = sorted({c for _, c in agg})
with open(os.path.join(D, "family_growth.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["month"] + cats)
    for m in months: w.writerow([m] + [round(agg[(m, c)]) for c in cats])
print("family_growth.csv:", len(months), "months x", len(cats), "categories")
