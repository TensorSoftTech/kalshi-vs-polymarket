#!/usr/bin/env python3
"""Build the GitHub-facing dataset in the publish folder (budget ~250-500 MB compressed)."""
import os, sys, json, gzip, csv, shutil, hashlib, zlib, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw"); D = os.path.join(HERE, "..", "data")
PUB = "/home/oktogen/Documents/VAULT/Vault/RW/ResearchToPublishTensorSoftTech/kalshi-vs-polymarket"
PD = os.path.join(PUB, "data"); os.makedirs(PD, exist_ok=True)
CUT = "2026-09-17"
def dayfmt(d):
    if isinstance(d, str) and len(d) >= 10: return d[:10]
    return datetime.datetime.fromtimestamp(int(d), datetime.timezone.utc).strftime("%Y-%m-%d")

# 1) kalshi market-days (the flagship file)
p = os.path.join(PD, "kalshi_market_days.csv.gz")
if not os.path.exists(R + "/kalshi_rollup_final.jsonl"): print("NO FINAL ROLLUP"); raise SystemExit(1)
n = 0
with gzip.open(p, "wt", encoding="utf-8", compresslevel=6) as o:
    o.write("date,ticker,contracts,usd_taker,taker_yes_usd,taker_no_usd,fills\n")
    for l in open(R + "/kalshi_rollup_final.jsonl"):
        r = json.loads(l)
        d = dayfmt(r["day"])
        if d >= CUT: continue
        o.write(f"{d},{r['ticker']},{r['contracts']:.2f},{(r['taker_yes_usd']+r['taker_no_usd']):.2f},"
                f"{r['taker_yes_usd']:.2f},{r['taker_no_usd']:.2f},{r['n']}\n"); n += 1
print("kalshi_market_days rows:", f"{n:,}", os.path.getsize(p)//2**20, "MB")

# 2) pm event-days
p = os.path.join(PD, "polymarket_event_days.csv.gz"); n = 0
with gzip.open(p, "wt", encoding="utf-8", compresslevel=6) as o:
    o.write("date,event,usd,fills\n")
    for f in sorted(__import__("glob").glob(os.path.join(R, "pm_rollup_s*.jsonl"))) + sorted(__import__("glob").glob(os.path.join(R, "pm_rollup_retry_s*.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            d = dayfmt(r["day"])
            if d >= CUT: continue
            o.write(f"{d},{r['event']},{r['usd']:.2f},{r['n']}\n"); n += 1
print("pm_event_days rows:", f"{n:,}", os.path.getsize(p)//2**20, "MB")

# 3) deterministic 1/512 fills sample from RAW gz (trade_id hash; dup re-fetches collide in-set)
p = os.path.join(PD, "kalshi_fills_sample.csv.gz"); n = 0
seen_tid = set()
husd = [0.0]*24; hn = [0]*24
with gzip.open(p, "wt", encoding="utf-8", compresslevel=6) as o:
    o.write("date,ticker,trade_id,contracts,yes_price,taker_side\n")
    import glob as _g
    for f in sorted(_g.glob(os.path.join(R, "trades", "kalshi_trades_s*.jsonl.gz"))):
        try: fh = gzip.open(f, "rt", encoding="utf-8")
        except Exception as e: print("skip", os.path.basename(f), repr(e)[:50]); continue
        with fh:
            while True:
                try: l = next(fh)
                except StopIteration: break
                except (zlib.error, EOFError, OSError) as e:
                    print("corrupt tail:", os.path.basename(f), repr(e)[:40], flush=True); break
                try: t = json.loads(l)
                except Exception: continue
                if not isinstance(t, dict): continue
                tid = t.get("trade_id") or ""
                day = (t.get("created_time") or "")[:10]
                if not tid or day >= CUT or zlib.crc32(tid.encode()) % 512 != 7: continue
                if tid in seen_tid: continue
                seen_tid.add(tid)
                pr = t.get("yes_price_dollars")
                if pr is None: pr = (t.get("yes_price") or 0) / 100.0
                if day >= "2026-01-01":
                    ct2 = t.get("created_time") or ""
                    if len(ct2) >= 13:
                        try: hh = int(ct2[11:13])
                        except ValueError: hh = -1
                        if 0 <= hh < 24:
                            c_ = float(t.get("count_fp") or 0)
                            side = t.get("taker_outcome_side") or t.get("taker_side") or "yes"
                            husd[hh] += c_ * (float(pr) if side != "no" else 1 - float(pr)); hn[hh] += 1
                o.write(f"{day},{t.get('ticker')},{tid},{t.get('count_fp')},{float(pr):.4f},{(t.get('taker_outcome_side') or t.get('taker_side') or '')}\n"); n += 1
        if n and n % 500000 < 4000: print(f"  sample {n:,} @ {os.path.basename(f)}", flush=True)
print("fills sample rows:", f"{n:,}", os.path.getsize(p)//2**20, "MB")
with open(os.path.join(D, "hourly_curve.csv"), "w") as o2:
    o2.write("hour_utc,hour_et,usd,fills\n")
    for h in range(24): o2.write(f"{h},{(h-4)%24},{round(husd[h]*512)},{hn[h]*512}\n")
print("hour curve from 1/512 dedup sample, extrapolated x512:", f"{sum(hn)*512:,} fills, ${sum(husd)/1e9*512:.1f}B")

# 4) tables + charts + scripts copy
for src_dir, dst_sub in ((D, ""), (os.path.join(HERE, "..", "charts"), "charts")):
    pass
for f in ("weekly_venue_category.csv","weekly_sport_league.csv","monthly_totals.csv","taker_flow_monthly.csv",
          "topic_momentum.csv","kalshi_top_series.csv","pm_top_events.csv","kalshi_fees_exact.csv",
          "price_band_dist.csv","fill_size_dist.csv","taker_pnl_bands.csv","kalshi_lifetime.json"):
    s = os.path.join(D, f)
    dst = os.path.join(PD, f)
    if os.path.exists(s):
        if os.path.exists(dst) and os.path.samefile(s, dst): print("in-place", f)
        else: shutil.copy(s, dst); print("copy", f)
os.makedirs(os.path.join(PD, "charts"), exist_ok=True)
for s in __import__("glob").glob(os.path.join(D, "*.svg")) + __import__("glob").glob(os.path.join(PUB, "data", "charts", "*.svg")):
    dch = os.path.join(PD, "charts", os.path.basename(s))
    if not (os.path.exists(dch) and os.path.samefile(s, dch)): shutil.copy(s, dch)
os.makedirs(os.path.join(PUB, "scripts"), exist_ok=True)
for s in ("make_study_tables.py","rebuild_kalshi_rollup.py","mine_from_tsv.py","fetch_kalshi_trades.py","fetch_pm_trades.py","make_charts.py","export_github_data.py"):
    f = os.path.join(HERE, s)
    if os.path.exists(f): shutil.copy(f, os.path.join(PUB, "scripts", s))
man = []
for root, _, fs in os.walk(PD):
    for f in sorted(fs):
        p2 = os.path.join(root, f)
        h = hashlib.sha256()
        with open(p2, "rb") as fh:
            while chunk := fh.read(1 << 22): h.update(chunk)
        man.append(f"{h.hexdigest()[:16]}  {os.path.relpath(p2, PUB)}  {os.path.getsize(p2)}")
open(os.path.join(PD, "MANIFEST.sha256"), "w").write("\n".join(man) + "\n")
tot = sum(int(x.split()[-1]) for x in man)
print(f"EXPORT_DONE total publish data {tot/2**20:.0f} MB")
