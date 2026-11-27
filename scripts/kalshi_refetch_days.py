#!/usr/bin/env python3
"""Re-download every Kalshi trade for whole UTC days, to repair days the original download truncated.

usage: kalshi_refetch_days.py <outdir> <workers> <day> [<day> ...]      (day = YYYY-MM-DD)

Each day is split into 288 five-minute windows. Every window is walked to the end of its cursor
(no page cap: the original download stopped at 1,500 pages per window, which is what truncated
the summer 2026 days). Rows are kept only if created_time falls inside [window start, window end),
so windows never overlap, and are de-duplicated by trade_id inside the window.

Per finished window, one file <outdir>/<day>/<start_ts>.json holds per-ticker aggregates:
  ticker -> [fills, contracts, taker_yes_usd, taker_no_usd, taker_fee]
taker_fee = 0.07 * contracts * yes_price * (1 - yes_price), the same formula as the fee census.
Finished windows are skipped on restart, so the script can be stopped and resumed safely.
Progress goes to <outdir>/progress.log; windows that still fail after retries to failed.txt.
"""
import sys, os, json, time, random, threading, datetime as dt, urllib.request, urllib.error
import concurrent.futures as cf

B = "https://api.elections.kalshi.com/trade-api/v2/historical/trades"
OUT, W, DAYS = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
os.makedirs(OUT, exist_ok=True)
lock = threading.Lock()
stats = {"pages": 0, "rows": 0, "windows": 0, "errors": 0}
T0 = time.time()


def log(msg):
    with lock, open(os.path.join(OUT, "progress.log"), "a") as f:
        f.write(time.strftime("%F %T ") + msg + "\n")


def get(url):
    for attempt in range(12):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-client/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            wait = 5 * (attempt + 1) if e.code == 429 else 2 * (attempt + 1)
        except Exception:
            wait = 3 * (attempt + 1)
        with lock: stats["errors"] += 1
        time.sleep(wait + random.random())
    raise RuntimeError("retries exhausted")


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def window(day, lo):
    path = os.path.join(OUT, day, f"{lo}.json")
    if os.path.exists(path):
        return 0
    hi = lo + 300
    agg, seen, cur, pages = {}, set(), "", 0
    while True:
        d = get(f"{B}?min_ts={lo}&max_ts={hi}&limit=1000" + (f"&cursor={cur}" if cur else ""))
        rows = d.get("trades", []); pages += 1
        for x in rows:
            t = ts(x["created_time"])
            if not (lo <= t < hi) or x["trade_id"] in seen:
                continue
            seen.add(x["trade_id"])
            c = float(x["count_fp"]); p = float(x["yes_price_dollars"])
            a = agg.setdefault(x["ticker"], [0, 0.0, 0.0, 0.0, 0.0])
            a[0] += 1; a[1] += c; a[4] += 0.07 * c * p * (1 - p)
            if x.get("taker_outcome_side") == "yes": a[2] += c * p
            else: a[3] += c * (1 - p)
        cur = d.get("cursor") or ""
        if not cur or not rows:
            break
    tmp = path + ".tmp"
    json.dump({k: [v[0], round(v[1], 4), round(v[2], 4), round(v[3], 4), round(v[4], 6)] for k, v in agg.items()}, open(tmp, "w"))
    os.replace(tmp, path)
    with lock:
        stats["pages"] += pages; stats["rows"] += len(seen); stats["windows"] += 1
    return len(seen)


jobs = []
for day in DAYS:
    os.makedirs(os.path.join(OUT, day), exist_ok=True)
    start = int(dt.datetime.fromisoformat(day + "T00:00:00+00:00").timestamp())
    jobs += [(day, start + 300 * i) for i in range(288)]
todo = [j for j in jobs if not os.path.exists(os.path.join(OUT, j[0], f"{j[1]}.json"))]
log(f"start: {len(DAYS)} days, {len(jobs)} windows, {len(todo)} to do, {W} workers")
failed = []
with cf.ThreadPoolExecutor(W) as ex:
    futs = {ex.submit(window, *j): j for j in todo}
    for i, f in enumerate(cf.as_completed(futs), 1):
        try:
            f.result()
        except Exception as e:
            failed.append(futs[f]); log(f"FAILED {futs[f]} {e}")
        if i % 50 == 0 or i == len(todo):
            el = time.time() - T0
            log(f"{i}/{len(todo)} windows | {stats['rows']:,} trades | {stats['pages']/el:.1f} pages/s | errors {stats['errors']}")
with open(os.path.join(OUT, "failed.txt"), "w") as f:
    for d_, lo in failed: f.write(f"{d_}\t{lo}\n")
log(f"done: {len(failed)} failed windows")
print(f"done: {stats['rows']:,} trades, {len(failed)} failed windows", flush=True)
