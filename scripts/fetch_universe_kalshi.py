#!/usr/bin/env python3
"""P1a-v2 — Kalshi markets universe via per-series walks (time-window params on
/historical/markets are SILENTLY IGNORED, but series_ticker is honored -> the series
file (1 call, 15,883 rows) is the shard key). For each series: cursor-walk
/markets?series_ticker=S (live) AND /historical/markets?series_ticker=S (settled).
Threaded (10 workers). Resume: ckpt index into series list. Output: raw/universe_kalshi_markets.jsonl"""
import sys, os, json, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, fetch_many, log
from progress import Progress
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
RAWD = os.path.join(HERE, "..", "raw")
BASE = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = [json.loads(l)["series_ticker"] for l in open(os.path.join(RAWD, "universe_kalshi_series.jsonl"))]
CKPT = os.path.join(RAWD, "ckpt_kalshi_markets.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"idx": 0}
lock = threading.Lock()
p = Progress("kalshi_markets", series=len(SERIES))
OUT = open(os.path.join(RAWD, "universe_kalshi_markets.jsonl"), "a", buffering=8192)

F = lambda m, src: {"src": src, "ticker": m["ticker"], "event_ticker": m.get("event_ticker"),
    "status": m.get("status"), "created_time": m.get("created_time"), "close_time": m.get("close_time"),
    "settled_time": m.get("settled_time"), "volume_fp": m.get("volume_fp"),
    "volume_24h_fp": m.get("volume_24h_fp"), "open_interest_fp": m.get("open_interest_fp"),
    "result": m.get("result"), "notional_value_dollars": m.get("notional_value_dollars")}

def walk_series(i, s):
    n = 0
    try:
        for path, src in (("markets", "live"), ("historical/markets", "historical")):
            cur = ""
            while True:
                d = fetch("kalshi", f"{BASE}/{path}?series_ticker={s}&limit=1000&cursor={cur}")
                if not isinstance(d, dict): break
                ms = d.get("markets", [])
                with lock:
                    for m in ms: OUT.write(json.dumps(F(m, src)) + "\n")
                n += len(ms)
                cur = d.get("cursor", "")
                if not cur or not ms: break
    except Exception as e:
        with lock:
            log(f"ERR series {s}: {str(e)[:140]} (skipped; audit re-lists failures)")
        with open(os.path.join(RAWD, "kalshi_markets_failed.txt"), "a") as f:
            f.write(s + "\n")
    return n

def main():
    i = ck["idx"]
    while i < len(SERIES):
        batch = list(range(i, min(i + 200, len(SERIES))))
        with ThreadPoolExecutor(max_workers=10) as ex:
            results = list(ex.map(lambda j: (j, walk_series(j, SERIES[j])), batch))
        for j, rows in results:
            p.tick(rows=rows, idx=j, series=SERIES[j])
        i = batch[-1] + 1
        ck["idx"] = i
        tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
    p.done("all series walked")

if __name__ == "__main__":
    main()
