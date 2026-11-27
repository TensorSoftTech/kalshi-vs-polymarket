#!/usr/bin/env python3
"""Compact market-days: rollup -> yearly integer-encoded gz parts (tid dict only ~6G, 12G scope cap).
tid = index in raw/bins/tickers.txt (first-seen order, stable). day = days since 2021-01-01. money as-is."""
import os, json, gzip, datetime, array
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
PUB = os.path.expanduser("~/Documents/VAULT/Vault/RW/ResearchToPublishTensorSoftTech/kalshi-vs-polymarket/data")
EPOCH = datetime.date(2021, 1, 1); CUT_D = (datetime.date(2026, 9, 17) - EPOCH).days
tickers = open(os.path.join(R, "bins", "tickers.txt")).read().split("\n")
TIDX = {t: i for i, t in enumerate(tickers)}
NT = len(tickers); del tickers
with gzip.open(os.path.join(PUB, "kalshi_ticker_ids.csv.gz"), "wt", compresslevel=9) as o:
    o.write("tid,ticker\n")
    with open(os.path.join(R, "bins", "tickers.txt")) as f:
        buf = []; n = 0
        for l in f:
            buf.append(f"{n},{l}"); n += 1
            if len(buf) >= 200000: o.writelines(buf); buf = []
        if buf: o.writelines(buf)
print("id map + dict ready", f"{NT:,}", flush=True)
outs = {}
FIRST = array.array("i", [-1]) * NT
LAST = array.array("i", [-1]) * NT
try:
    with open(os.path.join(R, "kalshi_rollup_final.jsonl")) as fh:
        for l in fh:
            a = l.index('"ticker":"') + 10; b = l.index('"', a)
            c = l.index('","day":"') + 9
            dv = (datetime.date.fromisoformat(l[c:c+10]) - EPOCH).days
            if dv > CUT_D: continue
            tid = TIDX[l[a:b]]
            if FIRST[tid] < 0: FIRST[tid] = dv
            LAST[tid] = dv
            e = l.index('"n":') + 4; f_ = l.index(',"contracts"')
            g = l.index('"contracts":') + 13; h = l.index(',"taker_yes_usd"')
            i2 = l.index('"taker_yes_usd":') + 16; j2 = l.index(',"taker_no_usd"')
            k2 = l.index('"taker_no_usd":') + 15; l2 = l.index(',"lp"')
            y = l[c:c+4]
            of = outs.get(y)
            if of is None:
                of = gzip.open(os.path.join(PUB, f"kalshi_market_days_{y}.csv.gz"), "wt", compresslevel=9)
                of.write("day,tid,n,contracts,taker_yes_usd,taker_no_usd\n"); outs[y] = of
            of.write(f"{dv},{tid},{l[e:f_]},{l[g:h]},{l[i2:j2]},{l[k2:l2]}\n")
finally:
    for of in outs.values(): of.close()
p = os.path.join(PUB, "kalshi_market_days.csv.gz")
if os.path.exists(p): os.remove(p)
# lifespan histogram: markets by lifetime (days traded) + birth-year table
import csv as _csv
BUCKETS = [(1, "1 day"), (2, "2 days"), (4, "3-4 days"), (8, "5-8 days"), (16, "9-16 days"),
           (32, "17-32 days"), (93, "33-93 days"), (366, "94-366 days"), (10**9, ">1 year")]
hist = [0] * len(BUCKETS)
bybirth = {}
for k in range(NT):
    if FIRST[k] < 0: continue
    life = LAST[k] - FIRST[k] + 1
    for bi, (hi, _) in enumerate(BUCKETS):
        if life <= hi: hist[bi] += 1; break
    y = (EPOCH + datetime.timedelta(days=FIRST[k])).year
    b = bybirth.setdefault(y, [0, 0, 0]); b[0] += 1; b[1] += life
    if life > 30: b[2] += 1
with open(os.path.join(PUB, "kalshi_market_lifespans.csv"), "w", newline="") as fh:
    w = _csv.writer(fh); w.writerow(["lifetime", "markets"])
    for bi, (lab, _) in enumerate(BUCKETS): w.writerow([lab, hist[bi]])
    w.writerow([]); w.writerow(["birth_year", "markets", "avg_lifetime_days", "pct_over_30d"])
    for y in sorted(bybirth):
        m, s, o = bybirth[y]; w.writerow([y, m, round(s / m, 1), round(100 * o / m, 1)])
print("lifespans hist:", dict(zip([x[1] for x in BUCKETS], hist)))
for y in sorted(outs):
    fn = os.path.join(PUB, f"kalshi_market_days_{y}.csv.gz")
    print(os.path.basename(fn), os.path.getsize(fn) // 2**20, "MB")
print("COMPACT_OK")
