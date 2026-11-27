#!/usr/bin/env python3
"""Hour-of-day curve from raw tape (json per line; correctness > speed here).
Cut Sep-16. Output data/hourly_curve.csv (hour_utc, hour_et, usd, fills)."""
import os, glob, gzip, json, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw"); D = os.path.join(HERE, "..", "data")
OUT = os.path.join(D, "hourly_curve.csv")
if os.path.exists(OUT): print("HOUR_OK (already present)"); raise SystemExit(0)
usd = [0.0] * 24; n = [0] * 24
files = sorted(glob.glob(os.path.join(R, "trades", "kalshi_trades_s*.jsonl.gz")))
for i, f in enumerate(files):
    try: fh = gzip.open(f, "rt", encoding="utf-8")
    except Exception: continue
    with fh:
        while True:
            try: l = next(fh)
            except StopIteration: break
            except (zlib.error, EOFError, OSError): break
            try: t = json.loads(l)
            except Exception: continue
            if not isinstance(t, dict): continue
            ct = t.get("created_time") or ""
            if not ("2026-01-01" <= ct[:10] < "2026-09-17") or len(ct) < 13: continue
            try: h = int(ct[11:13])
            except ValueError: continue
            c = t.get("count_fp"); p = t.get("yes_price_dollars")
            if c is None or p is None:
                yp = t.get("yes_price")
                if c is None or yp is None: continue
                c, p = float(c), float(yp) / 100.0
            else:
                c, p = float(c), float(p)
            tos = t.get("taker_outcome_side")
            usd[h] += c * (p if tos != "no" else 1 - p); n[h] += 1
    if i % 60 == 59: print(f"hour scan {i+1}/{len(files)}", flush=True)
with open(OUT, "w") as o:
    o.write("hour_utc,hour_et,usd,fills\n")
    for h in range(24): o.write(f"{h},{(h-4)%24},{round(usd[h])},{n[h]}\n")
print("HOUR_OK", flush=True)
