#!/usr/bin/env python3
"""collect_mine: merge raw/bins/out/cells_*.json -> data/*.csv + kalshi_lifetime.json,
print gate lines (election-day, totals) into the log tail_chain watches."""
import os, json, csv, glob, collections, array
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
D = os.path.join(HERE, "..", "data"); OUTD = os.path.join(R, "bins", "out")
cells = sorted(glob.glob(os.path.join(OUTD, "cells_*.json")))
if len(cells) != 64: print(f"COLLECT_INCOMPLETE {len(cells)}/64"); raise SystemExit(1)
fee_q = collections.defaultdict(float); nol_q = collections.defaultdict(float)
pl = collections.defaultdict(lambda: [0.0, 0.0])
bd_u = [0.0]*7; bd_n = [0]*7; sz_u = [0.0]*5; sz_n = [0]*5; ok_u = [0.0, 0.0]
tot_n = tot_c = 0; tot_usd = 0.0; eday = 0; n2 = 0
SER = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); SER[s["series_ticker"].split("-")[0].upper()] = s.get("category") or "?"
CATS = sorted({v for v in SER.values()} | {"?"})
BNAME = ["0-5c","5-20c","20-40c","40-60c","60-80c","80-95c","95-100c"]
SZNAME = ["<$10","$10-100","$100-1k","$1k-10k",">=$10k"]
lab = collections.Counter()
NT = 0
for cf in cells:
    j = json.load(open(cf))
    for kk, (fv, nv) in j["fee_q"].items():
        q, ci = kk.split("|"); fee_q[(q, int(ci))] += fv; nol_q[(q, int(ci))] += nv
    for kk, v in j["pl"].items():
        ci, bn = kk.split("|"); pl[(int(ci), int(bn))][0] += v[0]; pl[(int(ci), int(bn))][1] += v[1]
    for n in range(7): bd_u[n] += j["bd_u"][n]; bd_n[n] += j["bd_n"][n]
    for n in range(5): sz_u[n] += j["sz_u"][n]; sz_n[n] += j["sz_n"][n]
    ok_u[0] += j["ok_u"][0]; ok_u[1] += j["ok_u"][1]
    tot_n += j["tot_n"]; tot_c += j["tot_c"]; tot_usd += j["tot_usd"]; eday += j["eday"]; n2 += j["n2"]
# label counts from lab bins (each bucket's bin covers same NT bytes; nonzero entries are its tids)
ly = ln = 0
for bf in glob.glob(os.path.join(OUTD, "lab_*.bin")):
    a = array.array("b"); a.fromfile(open(bf, "rb"), os.path.getsize(bf))
    c = collections.Counter(a); ly += c[1]; ln += c[2]
NT = 1 + open(os.path.join(R, "bins", "tickers.txt"), "rb").read().count(b"\n")
lq = NT - ly - ln
def w(name, header, rws):
    with open(os.path.join(D, name), "w", newline="") as fh:
        wr = csv.writer(fh); wr.writerow(header); wr.writerows(rws)
    print(name, len(rws))
w("kalshi_fees_exact.csv", ["quarter","category","fee_usd","notional_usd","take_pct"],
  [[q, CATS[ci], round(fv), round(nol_q[(q,ci)]), round(100*fv/nol_q[(q,ci)],2) if nol_q[(q,ci)]>1000 else ""]
   for (q,ci),fv in sorted(fee_q.items())])
w("price_band_dist.csv", ["band","usd","fills"], [[BNAME[n],round(bd_u[n]),bd_n[n]] for n in range(7)])
w("fill_size_dist.csv", ["bucket","usd","fills"], [[SZNAME[n],round(sz_u[n]),sz_n[n]] for n in range(5)])
w("taker_pnl_bands.csv", ["category","band_paid","staked_usd","pnl_usd","pnl_pct"],
  [[CATS[ci],BNAME[bn],round(v[0]),round(v[1]),round(100*v[1]/v[0],2) if v[0]>1e6 else ""]
   for (ci,bn),v in sorted(pl.items())])
json.dump({"unique_fills": tot_n, "notional_usd": round(tot_usd), "contracts": round(tot_c),
           "fees_usd": round(sum(fee_q.values())),
           "yes_side_usd_share": round(ok_u[1]/(ok_u[0]+ok_u[1]), 4),
           "labeled_markets": ly+ln, "label_counts": {"yes": ly, "no": ln, "ambiguous": lq},
           "window_end": "2026-09-16"}, open(os.path.join(D, "kalshi_lifetime.json"), "w"), indent=1)
print("election-day-2024 unique fills:", f"{eday:,}", "(truth 313,750)", flush=True)
print("pnl labeled fills:", f"{n2:,}", "stake-cov:", f"{100*sum(v[0] for v in pl.values())/tot_usd:.1f}%", flush=True)
print("MINE_DONE", f"{tot_n:,} fills | ${tot_usd/1e9:.2f}B | fees ${sum(fee_q.values())/1e6:,.1f}M", flush=True)
