#!/usr/bin/env python3
"""P2+P4 — Kalshi FULL trade history via /historical/trades global walk,
time-sliced windows (min_ts/max_ts ARE honored here — verified Nov 2023/2024) with
subdivision if a window exceeds MAX_PAGES. Every row has taker side -> gives both
total AND taker volume; candles endpoint not needed.
Raw: gzipped shards raw/trades/kalshi_trades.<n>.jsonl.gz (5M rows/shard).
Rollup: raw/kalshi_rollup.jsonl (ticker,day -> contracts,usd,taker-usd by side),
flushed and re-merged periodically. Resume: raw/ckpt_kalshi_trades.json (queue)."""
import sys, os, json, gzip, time, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress

HERE = os.path.dirname(os.path.abspath(__file__))
RAWD = os.path.join(HERE, "..", "raw"); TD = os.path.join(RAWD, "trades"); os.makedirs(TD, exist_ok=True)
CKPT = os.path.join(RAWD, "ckpt_kalshi_trades.json")
BASE = "https://api.elections.kalshi.com/trade-api/v2"
HIST = "2026-09-07T00:00:00Z"  # trades_created cutoff from /historical/cutoff (verify/update)
MAX_PAGES = 1500
DAY = 86400
UTC = datetime.timezone.utc
T0 = int(datetime.datetime(2021, 8, 1, tzinfo=UTC).timestamp())
TCUT = int(datetime.datetime.fromisoformat(HIST).timestamp())

SHARD = int(os.environ.get("SHARD", "0")); SHARDS = int(os.environ.get("SHARDS", "1"))
ck = json.load(open(CKPT.replace(".json", f"_s{SHARD}.json"))) if os.path.exists(CKPT.replace(".json", f"_s{SHARD}.json")) else {}
if not ck.get("queue"):
    if ck:  # existing checkpoint, drained queue -> nothing to do. NEVER re-seed 2021 months.
        print(f"shard {SHARD}: queue empty, done", flush=True)
        raise SystemExit(0)
    months = []
    t = T0
    y, m = 2021, 8
    while t < TCUT:
        y2, m2 = (y + (m // 12), m % 12 + 1)
        t2 = int(datetime.datetime(y2, m2, 1, tzinfo=UTC).timestamp())
        months.append([t, min(t2, TCUT)])
        y, m, t = y2, m2, t2
    ck["queue"] = [w for i, w in enumerate(months) if i % SHARDS == SHARD]
    ck.setdefault("rows", 0)
SFX = f"_s{SHARD}" if SHARDS > 1 else ""
CKPT = CKPT.replace(".json", f"_s{SHARD}.json")
queue = ck["queue"]
p = Progress("kalshi_trades" + SFX, qlen=len(queue))
SHARD_N = ck.get("shard", 0)
roll = {}                       # (ticker, day_ts) -> [contracts, usd, taker-usd yes/no, n]
shard = None
shard_rows = 0

def open_shard():
    global shard, shard_rows
    if shard:
        try: shard.close()
        except Exception: pass
    shard = gzip.open(os.path.join(TD, f"kalshi_trades{SFX}.{SHARD_N:04d}.jsonl.gz"), "at", encoding="utf-8")
    shard_rows = 0

def flush_roll():
    if not roll: return
    with open(os.path.join(RAWD, "kalshi_rollup" + SFX + ".jsonl"), "a") as f:
        for (tk, d), v in roll.items():
            f.write(json.dumps({"ticker": tk, "day": d, "contracts": round(v[0], 2),
                                "usd": round(v[1], 2), "taker_yes_usd": round(v[2], 2),
                                "taker_no_usd": round(v[3], 2), "n": v[4]}) + "\n")
    roll.clear()

def day_of(iso):
    return int(datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()) // DAY * DAY

def walk_window(lo, hi):
    global SHARD_N, shard_rows
    pages, cur = 0, ""
    while True:
        u = f"{BASE}/historical/trades?min_ts={lo}&max_ts={hi}&limit=1000" + (f"&cursor={cur}" if cur else "")
        d = fetch("kalshi", u)
        if not isinstance(d, dict): return None
        rows = d.get("trades", [])
        for x in rows:
            dd = day_of(x["created_time"])
            k = (x["ticker"], dd)
            cnt = float(x["count_fp"]); yp = float(x["yes_price_dollars"])
            yes_side = x.get("taker_outcome_side") == "yes"
            usd = cnt * (yp if yes_side else 1 - yp)   # $ traded at taker's outcome price
            r = roll.get(k)
            if r is None: roll[k] = [cnt, cnt * yp, 0.0, 0.0, 1]
            else: r[0] += cnt; r[1] += cnt * yp; r[4] += 1
            if yes_side: roll[k][2] += usd
            else: roll[k][3] += usd
            if shard:
                shard.write(json.dumps(x) + "\n")
                shard_rows += 1
        ck["rows"] = ck.get("rows", 0) + len(rows)
        pages += 1
        cur = d.get("cursor", "")
        p.tick(rows=len(rows), window=f"{time.strftime('%F',time.gmtime(lo))}..{time.strftime('%F',time.gmtime(hi))}", qlen=len(queue))
        if shard_rows >= 5_000_000:
            SHARD_N += 1; ck["shard"] = SHARD_N; open_shard()
        if len(roll) > 150_000: flush_roll()
        if not cur or not rows: return "ok"
        if pages >= MAX_PAGES: return "split"

def safe_walk(lo, hi):
    try:
        return walk_window(lo, hi)
    except Exception as e:
        log(f"WALK-EXC {lo}..{hi} {type(e).__name__}: {str(e)[:120]}")
        return None

def main():
    open_shard()
    while queue:
        lo, hi = queue.pop(0)
        res = safe_walk(lo, hi)
        while res is None and hi - lo > 900:   # retry-exhausted (500) -> split & retry
            mid = (lo + hi) // 2
            queue.insert(0, [mid, hi]); queue.insert(0, [lo, mid])
            log(f"SPLIT-FAIL {lo}..{hi}")
            lo, hi = queue.pop(0)
            res = safe_walk(lo, hi)
        if res is None:                        # unsplittable: park for later pass
            import json as _j
            pf = os.path.join(RAWD, "kalshi_failed_windows.json")
            fw = _j.load(open(pf)) if os.path.exists(pf) else []
            fw.append([lo, hi]); tmp = pf + ".tmp"; _j.dump(fw, open(tmp, "w")); os.replace(tmp, pf)
            log(f"FAILED window {lo}..{hi} -> parked")
        if res == "split":
            mid = (lo + hi) // 2
            queue.insert(0, [mid, hi]); queue.insert(0, [lo, mid])
            log(f"split window {lo}..{hi}")
        flush_roll()
        ck["queue"] = queue
        tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
    flush_roll()
    try: shard.close()
    except Exception: pass
    p.done(f"kalshi trades complete rows={ck.get('rows')}")

if __name__ == "__main__":
    main()
