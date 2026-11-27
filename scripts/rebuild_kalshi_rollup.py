#!/usr/bin/env python3
"""Definitive Kalshi rollup from RAW fills (the tape of record).
Exact per-fill dedupe via external sort on (ticker, day, trade_id), then aggregate
(ticker, day) -> contracts, taker_notional, taker_yes_usd, taker_no_usd, n.
Output raw/kalshi_rollup_final.jsonl + prints lifetime fills/$ and election-day check.
Two passes over 150 GB: pass1 TSV emission, sort -u, pass2 join-aggregate."""
import sys, os, json, gzip, glob, datetime, subprocess, collections
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
TSV = os.path.join(R, "kalshi_rows.tsv")
OUT = os.path.join(R, "kalshi_rollup_final.jsonl")
files = sorted(glob.glob(os.path.join(R, "trades", "kalshi_trades_s*.jsonl.gz")))
print("raw files:", len(files))
if not os.path.exists(OUT):
    if not os.path.exists(TSV):
        with open(TSV, "w", buffering=1 << 20) as o:
            for i, f in enumerate(files):
                try:
                    with gzip.open(f, "rt", encoding="utf-8") as fh:
                        for l in fh:
                            try: t = json.loads(l)
                            except Exception: continue
                            c = float(t.get("count_fp") or 0)
                            if c <= 0: continue
                            p = float(t.get("yes_price_dollars") or 0)
                            day = (t.get("created_time") or "")[:10]
                            side = (t.get("taker_outcome_side") or "yes")[:3]
                            o.write(f"{t['ticker']}\t{day}\t{t['trade_id']}\t{c}\t{p}\t{side}\n")
                except Exception as e:
                    print("corrupt tail skipped:", f, repr(e)[:60])
                print(f"emitted {i+1}/{len(files)}", flush=True)
        subprocess.run(["sort", "-S", "30G", "-T", R, "-u", "-o", TSV + ".u", TSV], check=True)
        os.replace(TSV + ".u", TSV)
    # aggregate sorted-unique stream
    o = open(OUT, "w", buffering=1 << 20)
    cur = None; acc = [0, 0.0, 0.0, 0.0]
    tot_n = 0; tot_usd = 0.0; eday = 0

    def emitline():
        global tot_n, tot_usd
        o.write(json.dumps({"ticker": cur[0], "day": cur[1], "n": acc[0], "contracts": acc[1],
                            "taker_yes_usd": acc[2], "taker_no_usd": acc[3]}) + "\n")
        tot_n += acc[0]; tot_usd += acc[2] + acc[3]
    for l in open(TSV):
        tk, day, tid, c, p, side = l.rstrip("\n").split("\t")
        c = float(c); p = float(p)
        if (tk, day) != cur:
            if cur is not None: emitline()
            cur = (tk, day); acc = [0, 0.0, 0.0, 0.0]
        acc[0] += 1
        if side == "yes": acc[2] += c * p
        else: acc[3] += c * (1 - p)
        acc[1] += c
        if day == "2024-11-05": eday += 1
    if cur is not None: emitline()
    o.close()
    print(f"LIFETIME unique fills {tot_n:,} | taker notional ${tot_usd/1e9:.2f}B")
print("election-day-2024 unique fills:", f"{eday:,}", "(truth 313,750)")
