#!/usr/bin/env python3
"""mine_from_tsv: exact fill-level tables from the deduped sorted fill TSV, cut 2026-09-16.
pass1: totals, fees by (quarter,cat), price-band + size dist, ticker outcome labels.
pass2: taker P&L by (category, price band) using labels from pass1.
Outputs into data/: kalshi_fees_exact.csv price_band_dist.csv fill_size_dist.csv
                     taker_pnl_bands.csv kalshi_lifetime.json ; labels -> raw/tsv_outcomes.json"""
import os, sys, json, csv, collections
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw"); D = os.path.join(HERE, "..", "data")
CUT = "2026-09-17"; MAKER_CUT = "2025-07-01"
TSV = os.path.join(R, "kalshi_rows.tsv"); LAB = os.path.join(R, "tsv_outcomes.json")

SER = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); SER[s["series_ticker"].split("-")[0].upper()] = s.get("category") or "?"
FC = os.path.join(R, "series_fee_type.json")
if os.path.exists(FC): SF = json.load(open(FC))
else:
    sys.path.insert(0, HERE); from api_common import fetch
    SF = {}; cur = ""
    while True:
        d = fetch("kalshi", "https://api.elections.kalshi.com/trade-api/v2/series?limit=10000" + (f"&cursor={cur}" if cur else ""))
        if not d: break
        for s in d.get("series", []): SF[s["ticker"].split("-")[0].upper()] = str(s.get("fee_type") or "")
        cur = d.get("cursor", "")
        if not cur: break
    json.dump(SF, open(FC, "w"))
SPRE = {k for k, v in SF.items() if "maker" in v}

def qcat(tk, day):
    pre = tk.split("-")[0].upper(); k = pre
    while k and k not in SER: k = k[:-1]
    return f"{day[:4]}-Q{(int(day[5:7])-1)//3+1}", SER.get(k, "?")
BANDS = [(0,.05,"0-5c"),(.05,.20,"5-20c"),(.20,.40,"20-40c"),(.40,.60,"40-60c"),
         (.60,.80,"60-80c"),(.80,.95,"80-95c"),(.95,1.01,"95-100c")]
band = lambda p: next(n for lo,hi,n in BANDS if lo <= p < hi)
def szb(u):
    return "<$10" if u<10 else "$10-100" if u<100 else "$100-1k" if u<1000 else "$1k-10k" if u<10000 else ">=$10k"

fee_q = collections.defaultdict(float); nol_q = collections.defaultdict(float)
bd_u = collections.defaultdict(float); bd_n = collections.Counter()
sz_u = collections.defaultdict(float); sz_n = collections.Counter()
ok_u = collections.defaultdict(float); ok_n = collections.Counter()
tot_n = tot_f = tot_c = 0; tot_usd = 0.0

def rows():
    with open(TSV) as fh:
        for l in fh:
            tk, day, tid, c, p, side = l.rstrip("\n").split("\t")
            yield tk, day, float(c), float(p), side, day < CUT

print("pass1...", flush=True)
prev_tk = None; last_day = None; maxp_last_day = 0.0
labels = {}
for tk, day, c, p, side, keep in rows():
    # label tracking (runs regardless of cut: outcomes need full history)
    if tk != prev_tk:
        if prev_tk is not None:
            labels[prev_tk] = "yes" if maxp_last_day >= 0.95 else ("no" if maxp_last_day <= 0.05 else "?")
        prev_tk = tk; last_day = day; maxp_last_day = p
    elif day != last_day:
        last_day = day; maxp_last_day = p
    elif p > maxp_last_day: maxp_last_day = p
    if not keep or c <= 0 or not (0 < p < 1): continue
    tot_n += 1; tot_f += 1; tot_c += c
    usd = c * (p if side == "yes" else 1 - p); tot_usd += usd
    q, cat = qcat(tk, day)
    fee_q[(q, cat)] += 0.07 * c * p * (1 - p) * (1 + (0.25 if (day >= MAKER_CUT and tk.split("-")[0].upper() in SPRE) else 0))
    nol_q[(q, cat)] += usd
    bd_u[band(p)] += usd; bd_n[band(p)] += 1
    sz_u[szb(usd)] += usd; sz_n[szb(usd)] += 1
    ok_u[side] += usd; ok_n[side] += 1
if prev_tk is not None: labels[prev_tk] = "yes" if maxp_last_day >= 0.95 else ("no" if maxp_last_day <= 0.05 else "?")
json.dump(labels, open(LAB, "w"))
print("pass1 done. uniq fills:", f"{tot_n:,}", flush=True)

print("pass2 (pnl)...", flush=True)
pl = collections.defaultdict(lambda: [0.0, 0.0])   # (cat,band)->staked,pnl
n2 = 0
prev = None; cached = None
for tk, day, c, p, side, keep in rows():
    if not keep: continue
    if tk != prev: out = labels.get(tk, "?"); prev = tk; cached = out
    else: out = cached
    if out == "?": continue
    n2 += 1
    q, cat = qcat(tk, day)
    stake = c * p                       # cost of buying side at yes-price p...
    if side != "yes": stake = c * (1 - p)
    won = (side == "yes") == (out == "yes")
    pnlv = (c - stake) if won else -stake
    k = (cat, band(p if side == "yes" else 1 - p))  # band = price PAID for the side taken
    pl[k][0] += stake; pl[k][1] += pnlv
print("pass2 labeled fills:", f"{n2:,}", flush=True)

def w(name, header, rws):
    with open(os.path.join(D, name), "w", newline="") as fh:
        wr = csv.writer(fh); wr.writerow(header); wr.writerows(rws)
    print(name, len(rws))
w("kalshi_fees_exact.csv", ["quarter","category","fee_usd","notional_usd","take_pct"],
  [[q,cat,round(fv),round(nol_q[(q,cat)]),round(100*fv/nol_q[(q,cat)],2) if nol_q[(q,cat)]>1000 else ""] for (q,cat),fv in sorted(fee_q.items())])
w("price_band_dist.csv", ["band","usd","fills"], [[n,round(bd_u[n]),bd_n[n]] for _,_,n in BANDS])
w("fill_size_dist.csv", ["bucket","usd","fills"], [[b,round(sz_u[b]),sz_n[b]] for b in ["<$10","$10-100","$100-1k","$1k-10k",">=$10k"]])
w("taker_pnl_bands.csv", ["category","band_paid","staked_usd","pnl_usd","pnl_pct"],
  [[c,b,round(v[0]),round(v[1]),round(100*v[1]/v[0],2) if v[0]>1e6 else ""] for (c,b),v in sorted(pl.items())])
lab_counts = collections.Counter(labels.values())
json.dump({"unique_fills": tot_n, "notional_usd": round(tot_usd),
           "contracts": round(tot_c), "fees_usd": round(sum(fee_q.values())),
           "yes_side_usd_share": round(ok_u["yes"]/(ok_u["yes"]+ok_u["no"]),4),
           "labeled_markets": len(labels), "label_counts": dict(lab_counts),
           "window_end": "2026-09-16"}, open(os.path.join(D, "kalshi_lifetime.json"), "w"), indent=1)
print("MINE_DONE", f"{tot_n:,} fills | ${tot_usd/1e9:.2f}B | fees ${sum(fee_q.values())/1e9:.2f}B", flush=True)
