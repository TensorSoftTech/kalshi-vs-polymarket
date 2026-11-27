#!/usr/bin/env python3
"""Stream the sorted Kalshi market-day TSV (from growth_extract.sh) one market at a time and write
growth tables.

usage: growth_aggregate.py <kalshi_market_day.tsv> <universe_kalshi_series.jsonl> <outdir>

Input rows: ticker \t day(YYYY-MM-DD) \t usd(taker yes+no) \t fills, sorted by ticker, day.
Series = ticker prefix before the first '-'. Category = Kalshi's official series category.

Outputs (outdir):
  kalshi_monthly_markets.csv   month, markets_traded, new_markets, usd, fills, mean/median $ per
                               market-month, share of the month's $ taken by the top 1% of markets
  kalshi_market_size.csv       first-trade year x lifetime-$ bucket: markets, usd
  kalshi_series_monthly.csv    month, series, category, usd, fills, markets_traded
  kalshi_series_daily.csv      day, series, category, usd, fills   (large; scratch use)
"""
import sys, os, json, csv, collections, statistics
from array import array

src, series_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)

cat = {}
for l in open(series_path):
    d = json.loads(l)
    cat[d["series_ticker"]] = d.get("category") or "?"

BUCKETS = [(10, "<$10"), (100, "$10-100"), (1e3, "$100-1k"), (1e4, "$1k-10k"),
           (1e5, "$10k-100k"), (1e6, "$100k-1M"), (float("inf"), ">=$1M")]
def bucket(u):
    for hi, name in BUCKETS:
        if u < hi:
            return name

mon_vals = collections.defaultdict(lambda: array("d"))   # month -> $ per market traded that month
mon_new = collections.Counter()
mon_usd = collections.Counter(); mon_fills = collections.Counter()
size = collections.defaultdict(lambda: [0, 0.0])          # (year, bucket) -> [markets, usd]
ser_m = collections.defaultdict(lambda: [0.0, 0, 0])      # (month, series) -> [usd, fills, markets]
ser_d = collections.defaultdict(lambda: [0.0, 0])         # (day, series) -> [usd, fills]

cur = None; first = None; tot = 0.0; months = collections.defaultdict(float)
def flush():
    if cur is None:
        return
    s = cur.split("-")[0]
    mon_new[first[:7]] += 1
    b = size[(first[:4], bucket(tot))]; b[0] += 1; b[1] += tot
    for m, u in months.items():
        mon_vals[m].append(u)
        ser_m[(m, s)][2] += 1

n = 0
with open(src, buffering=1 << 24) as fh:
    for line in fh:
        t, day, usd, fills = line.rstrip("\n").split("\t")
        u = float(usd); f = int(fills or 0)
        if t != cur:
            flush()
            cur, first, tot = t, day, 0.0
            months = collections.defaultdict(float)
        m = day[:7]; s = t.split("-")[0]
        tot += u; months[m] += u
        mon_usd[m] += u; mon_fills[m] += f
        a = ser_m[(m, s)]; a[0] += u; a[1] += f
        b = ser_d[(day, s)]; b[0] += u; b[1] += f
        n += 1
        if n % 50_000_000 == 0:
            print(f"{n:,} rows", file=sys.stderr, flush=True)
    flush()

with open(os.path.join(out, "kalshi_monthly_markets.csv"), "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["month", "markets_traded", "new_markets", "usd", "fills",
                "mean_usd_per_market", "median_usd_per_market", "top1pct_market_share"])
    for m in sorted(mon_usd):
        v = sorted(mon_vals[m], reverse=True); k = len(v)
        top = sum(v[:max(1, k // 100)]) / sum(v) if sum(v) else 0
        w.writerow([m, k, mon_new[m], round(mon_usd[m]), mon_fills[m],
                    round(mon_usd[m] / k, 2) if k else 0,
                    round(statistics.median(v), 2) if k else 0, round(top, 4)])

with open(os.path.join(out, "kalshi_market_size.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["first_trade_year", "lifetime_usd_bucket", "markets", "usd"])
    order = {name: i for i, (_, name) in enumerate(BUCKETS)}
    for (y, b), (k, u) in sorted(size.items(), key=lambda x: (x[0][0], order[x[0][1]])):
        w.writerow([y, b, k, round(u)])

with open(os.path.join(out, "kalshi_series_monthly.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["month", "series", "category", "usd", "fills", "markets_traded"])
    for (m, s), (u, f, k) in sorted(ser_m.items()):
        w.writerow([m, s, cat.get(s, "?"), round(u, 2), f, k])

with open(os.path.join(out, "kalshi_series_daily.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["day", "series", "category", "usd", "fills"])
    for (d, s), (u, f) in sorted(ser_d.items()):
        w.writerow([d, s, cat.get(s, "?"), round(u, 2), f])

print(f"done: {n:,} rows; {sum(mon_new.values()):,} markets; ${sum(mon_usd.values())/1e9:.2f}B",
      file=sys.stderr)
