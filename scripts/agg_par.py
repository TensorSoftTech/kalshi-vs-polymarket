#!/usr/bin/env python3
"""Parallel bin miner. Env SHARD/SHARDS over 64 buckets; self-contained per worker:
pass1 -> raw/bins/out/rollup_bXX.jsonl + cells; pass2 -> pnl cells. Resume: done buckets skipped.
Collector: collect_mine.py."""
import os, json, csv, datetime, struct, collections, mmap, array
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
BINS = os.path.join(R, "bins"); OUTD = os.path.join(BINS, "out")
SHARD = int(os.environ.get("SHARD", 0)); SHARDS = int(os.environ.get("SHARDS", 8))
EPOCH = datetime.date(2021, 1, 1)
CUT_D = (datetime.date(2026, 9, 17) - EPOCH).days
MAKER_D = (datetime.date(2025, 7, 1) - EPOCH).days
EDAY_D = (datetime.date(2024, 11, 5) - EPOCH).days
os.makedirs(OUTD, exist_ok=True)

tf = open(os.path.join(BINS, "tickers.txt"), "rb"); tm = mmap.mmap(tf.fileno(), 0, access=mmap.ACCESS_READ)
offs = array.array("q", [0]); i = tm.find(b"\n")
while i != -1: offs.append(i + 1); i = tm.find(b"\n", i + 1)
if tm[tm.size()-1:tm.size()] != b"\n": offs.append(tm.size() + 1)
NT = len(offs) - 1
def tname(k):
    b = offs[k+1] - 1 if offs[k+1] <= tm.size() else tm.size()
    return tm[offs[k]:b]

SER = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); SER[s["series_ticker"].split("-")[0].upper()] = s.get("category") or "?"
CATS = sorted({v for v in SER.values()} | {"?"}); CI = {c: n for n, c in enumerate(CATS)}
FC = os.path.join(R, "series_fee_type.json")
SF = json.load(open(FC)) if os.path.exists(FC) else {}
def cat_pre(tk):
    pre = tk.split(b"-")[0].decode("ascii", "ignore").upper()
    kk = pre if pre in SER else (("KX" + pre) if pre in SER else ("KX" + pre))
    while kk and kk not in SER: kk = kk[:-1]
    return SER.get(kk, "?"), pre
TC = array.array("h", bytes(2 * NT)); TS = array.array("b", bytes(NT))
for k in range(NT):
    c, pre = cat_pre(tname(k))
    TC[k] = CI[c]
    TS[k] = 1 if ("maker" in SF.get(pre, "") or "maker" in SF.get(("KX" + pre) if not pre.startswith("KX") else pre, "")) else 0
LAB = array.array("b", bytes(NT))

BANDS = [(0,.05),(.05,.20),(.20,.40),(.40,.60),(.60,.80),(.80,.95),(.95,1.01)]
band = lambda p: next(n for n,(lo,hi) in enumerate(BANDS) if lo <= p < hi)
def szb(u): return 0 if u<10 else 1 if u<100 else 2 if u<1000 else 3 if u<10000 else 4
DAYC = {}
def diso(dv):
    v = DAYC.get(dv)
    if v is None: v = DAYC[dv] = (EPOCH + datetime.timedelta(days=dv)).isoformat()
    return v

mine = [b for b in range(64) if b % SHARDS == SHARD]
for b in mine:
    cf = os.path.join(OUTD, f"cells_{b:02d}.json")
    if os.path.exists(cf): continue
    fee_q = collections.defaultdict(float); nol_q = collections.defaultdict(float)
    bd_u = [0.0]*7; bd_n = [0]*7; sz_u = [0.0]*5; sz_n = [0]*5; ok_u = [0.0, 0.0]
    tot_n = tot_c = 0; tot_usd = 0.0; eday = 0
    OUT = open(os.path.join(OUTD, f"rollup_b{b:02d}.jsonl"), "w", buffering=1 << 21)
    prev = None; acc = None; gmax = 0.0
    with open(os.path.join(BINS, f"b{b:02d}.txt.s")) as fh:
        for l in fh:
            r = bytes.fromhex(l)
            k = struct.unpack_from(">I", r, 0)[0]; dv = struct.unpack_from(">H", r, 4)[0]
            c = struct.unpack_from(">I", r, 12)[0] / 100.0; p = r[16] / 100.0; isyes = r[17]
            if prev is not None and (k, dv) != prev:
                OUT.write('{"ticker":"%s","day":"%s","n":%d,"contracts":%.2f,"taker_yes_usd":%.2f,"taker_no_usd":%.2f,"lp":%.2f}\n'
                          % (tname(acc[0]).decode("ascii"), diso(acc[1]), acc[2], acc[3], acc[4], acc[5], gmax))
                LAB[acc[0]] = 1 if gmax >= 0.95 else (2 if gmax <= 0.05 else 0)
                acc = None
            if acc is None: acc = [k, dv, 0, 0.0, 0.0, 0.0]; gmax = 0.0
            if p > gmax: gmax = p
            acc[2] += 1; acc[3] += c; prev = (k, dv)
            if dv <= CUT_D:
                if isyes: acc[4] += c * p
                else: acc[5] += c * (1 - p)
                if dv == EDAY_D: eday += 1
                if c > 0 and 0 < p < 1:
                    tot_n += 1; tot_c += c
                    usd = c * (p if isyes else 1 - p); tot_usd += usd
                    d_iso = diso(dv)
                    q = f"{d_iso[:4]}-Q{(int(d_iso[5:7])-1)//3+1}"
                    ci = TC[k]
                    fee_q[(q, ci)] += 0.07 * c * p * (1 - p) * (1 + (0.25 if dv >= MAKER_D and TS[k] else 0))
                    nol_q[(q, ci)] += usd
                    bn = band(p); bd_u[bn] += usd; bd_n[bn] += 1
                    sn = szb(usd); sz_u[sn] += usd; sz_n[sn] += 1
                    ok_u[isyes] += usd
    if acc is not None:
        OUT.write('{"ticker":"%s","day":"%s","n":%d,"contracts":%.2f,"taker_yes_usd":%.2f,"taker_no_usd":%.2f,"lp":%.2f}\n'
                  % (tname(acc[0]).decode("ascii"), diso(acc[1]), acc[2], acc[3], acc[4], acc[5], gmax))
        LAB[acc[0]] = 1 if gmax >= 0.95 else (2 if gmax <= 0.05 else 0)
    OUT.close()
    # pass2 over the same bucket, labels complete for its own tickers
    pl = collections.defaultdict(lambda: [0.0, 0.0]); n2 = 0
    with open(os.path.join(BINS, f"b{b:02d}.txt.s")) as fh:
        for l in fh:
            r = bytes.fromhex(l)
            k = struct.unpack_from(">I", r, 0)[0]; dv = struct.unpack_from(">H", r, 4)[0]
            if dv > CUT_D: continue
            c = struct.unpack_from(">I", r, 12)[0] / 100.0; p = r[16] / 100.0; isyes = r[17]
            lb = LAB[k]
            if lb == 0 or c <= 0 or not (0 < p < 1): continue
            stake = c * (p if isyes else 1 - p)
            won = (lb == 1) == (isyes == 1)
            pnl = (c - stake) if won else -stake
            pl[(TC[k], band(p if isyes else 1 - p))][0] += stake
            pl[(TC[k], band(p if isyes else 1 - p))][1] += pnl
            n2 += 1
    payload = {"bucket": b, "fee_q": {f"{q}|{ci}": [v, nol_q.pop((q, ci), 0.0)] for (q, ci), v in list(fee_q.items())},
               "bd_u": bd_u, "bd_n": bd_n, "sz_u": sz_u, "sz_n": sz_n, "ok_u": ok_u,
               "tot_n": tot_n, "tot_c": tot_c, "tot_usd": tot_usd, "eday": eday, "n2": n2,
               "pl": {f"{ci}|{bn}": v for (ci, bn), v in pl.items()}}
    json.dump(payload, open(cf, "w"))
    fee_q.clear(); nol_q.clear()
    open(os.path.join(OUTD, f"lab_{b:02d}.bin"), "wb").write(LAB.tobytes())
    LAB = array.array("b", bytes(NT))
    print(f"w{SHARD} bucket {b} uniq={tot_n:,}", flush=True)
print("WORKER_DONE", flush=True)
