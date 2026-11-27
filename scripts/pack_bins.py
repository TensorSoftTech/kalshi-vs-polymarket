#!/usr/bin/env python3
"""Pack raw/kalshi_rows.tsv -> 64 hex-record bucket files (raw/bins/bNN.txt).
Record (18B, all big-endian): tid_idx u32 | day u16 | trade_hash u48 (crc32|adler32_hi16) |
                              c_x100 u32 | p_cent u8 | side u8
HEX lines keep lexicographic order == numeric record order (fields sorted tid,day first)
so after `sort -u`, equal (tid,day) are contiguous and full-line dedupe kills re-fetch dupes.
category is recovered at aggregate time from ticker via venue metadata (not stored)."""
import sys, os, json, zlib, datetime
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
TSV = os.path.join(R, "kalshi_rows.tsv"); BINS = os.path.join(R, "bins")
os.makedirs(BINS, exist_ok=True)
EPOCH = datetime.date(2021, 1, 1)

tickers = []; tidx = {}
out = [open(os.path.join(BINS, f"b{i:02d}.txt"), "w", buffering=1 << 20) for i in range(64)]
maxc = 0; n_over = 0; n_bad = 0; nrows = 0
for l in open(TSV, buffering=1 << 22):
    tk, day, tid, c, p, side = l.rstrip("\n").split("\t")
    i = tidx.get(tk)
    if i is None:
        i = len(tickers); tidx[tk] = i; tickers.append(tk)
        if len(tickers) % 2000000 == 0: print(f"{len(tickers):,} tickers {nrows:,} rows", flush=True)
    cx = int(round(float(c) * 100))
    if cx >= 2**32: n_over += 1; continue
    if cx > maxc: maxc = cx
    try: dv = (datetime.date.fromisoformat(day) - EPOCH).days
    except ValueError: n_bad += 1; dv = 0
    if dv < 0 or dv >= 2**16: n_bad += 1; dv = min(max(dv, 0), 2**16 - 1)
    rec = (i.to_bytes(4, "big") + dv.to_bytes(2, "big") +
           zlib.crc32(tid.encode()).to_bytes(4, "big") +
           (zlib.adler32(tid.encode()) >> 16).to_bytes(2, "big") +
           cx.to_bytes(4, "big") + int(round(float(p) * 100)).to_bytes(1, "big") +
           (1 if side == "yes" else 0).to_bytes(1, "big"))
    assert len(rec) == 18
    b = i & 63
    out[b].write(rec.hex()); out[b].write("\n")
    nrows += 1
for o in out: o.close()
open(os.path.join(BINS, "tickers.txt"), "w").write("\n".join(tickers))
json.dump({"rows": nrows, "tickers": len(tickers), "maxc_x100": maxc,
           "c_overflow_dropped": n_over, "bad_day": n_bad},
          open(os.path.join(BINS, "meta.json"), "w"), indent=1)
print("PACK_DONE", json.load(open(os.path.join(BINS, "meta.json"))))
