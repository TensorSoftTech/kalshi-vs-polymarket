#!/usr/bin/env python3
"""Swap re-downloaded Kalshi days into the shipped per-day exports.

usage: kalshi_patch_exports.py <refetch_dir> <data_dir>

Every day with all 288 windows in <refetch_dir> (see kalshi_refetch_days.py) replaces that day whole in
  kalshi_market_days_<year>.csv.gz   day (days since 2021-01-01), ticker, n, contracts, taker_yes_usd, taker_no_usd
  kalshi_series_days_2026.csv.gz     date, series_ticker, usd, fills, taker_yes_usd, taker_no_usd
Untouched rows keep their original order; the replaced days are appended at the end
(market days sorted by ticker, then day; series days by date, then series).
Prints, per file, how many days were replaced and the fills before/after.
"""
import sys, os, glob, json, gzip, csv, datetime as dt, collections as C

RF, D = sys.argv[1], sys.argv[2]
EPOCH = dt.date(2021, 1, 1)

new = C.defaultdict(dict)                     # day -> ticker -> [fills, contracts, yes, no]
for dd in sorted(glob.glob(os.path.join(RF, "20*"))):
    fs = glob.glob(os.path.join(dd, "*.json"))
    if len(fs) != 288: continue
    day = os.path.basename(dd); agg = new[day]
    for f in fs:
        for tk, v in json.load(open(f)).items():
            a = agg.setdefault(tk, [0, 0.0, 0.0, 0.0])
            a[0] += v[0]; a[1] += v[1]; a[2] += v[2]; a[3] += v[3]


def rewrite(path, hdr, keep, new_rows, sort_key, fmt):
    rows, old_fills = [], 0
    with gzip.open(path, "rt") as fh:
        r = csv.reader(fh); assert next(r) == hdr, path
        for row in r:
            if keep(row): rows.append(row)
            else: old_fills += int(row[hdr.index("n" if "n" in hdr else "fills")])
    rows += sorted(new_rows, key=sort_key)   # untouched rows keep their original order; replaced days go at the end
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt", newline="") as fh:
        fh.write(",".join(hdr) + "\n")
        for row in rows: fh.write(fmt(row) + "\n")
    os.replace(tmp, path)
    return old_fills


# market-level files, one per year 2021-2025
for p in sorted(glob.glob(os.path.join(D, "kalshi_market_days_*.csv.gz"))):
    year = p[-11:-7]; days = [d for d in new if d[:4] == year]
    if not days: continue
    idx = {(dt.date.fromisoformat(d) - EPOCH).days: d for d in days}
    rows = [[str(i), tk, str(v[0]), f"{v[1]:.2f}", f"{v[2]:.2f}", f"{v[3]:.2f}"]
            for i, d in idx.items() for tk, v in new[d].items()]
    of = rewrite(p, ["day", "ticker", "n", "contracts", "taker_yes_usd", "taker_no_usd"],
                 lambda r: int(r[0]) not in idx, rows, lambda r: (r[1], int(r[0])),
                 lambda r: f'{r[0]},"{r[1]}",' + ",".join(r[2:]))   # same layout as the original export
    print(f"{os.path.basename(p)}: {len(days)} days replaced, fills {of:,} -> {sum(int(r[2]) for r in rows):,}")

# series-level file for 2026
p = os.path.join(D, "kalshi_series_days_2026.csv.gz")
days = {d for d in new if d[:4] == "2026"}
ser = C.defaultdict(lambda: [0.0, 0, 0.0, 0.0])
for d in days:
    for tk, v in new[d].items():
        s = ser[(d, tk.split("-")[0])]; s[0] += v[2] + v[3]; s[1] += v[0]; s[2] += v[2]; s[3] += v[3]
rows = [[d, s, f"{v[0]:.2f}", str(v[1]), f"{v[2]:.2f}", f"{v[3]:.2f}"] for (d, s), v in ser.items()]
of = rewrite(p, ["date", "series_ticker", "usd", "fills", "taker_yes_usd", "taker_no_usd"],
             lambda r: r[0] not in days, rows, lambda r: (r[0], r[1]), ",".join)
print(f"{os.path.basename(p)}: {len(days)} days replaced, fills {of:,} -> {sum(int(r[3]) for r in rows):,}")
