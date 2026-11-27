#!/usr/bin/env python3
"""P3-retry — re-walk the 161 markets that failed during the 429-storm window.
Writes pm_rollup_retry_s<i>.jsonl; merge handles dedup vs partial rows by key."""
import sys, os, json, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
import urllib.parse
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw")
DAY = 86400
SHARD = int(os.environ.get("SHARD", "0")); SHARDS = int(os.environ.get("SHARDS", "1"))
cids = [l.split("\t")[0] for l in open(os.path.join(R, "pm_trades_failed.txt")).read().splitlines()]
# map cid->slug via cohort tsv
slug_of = {}
for l in open(os.path.join(R, "cohort_pm.tsv")):
    a = l.split("\t"); slug_of[a[0]] = a[2]
mine = [c for i, c in enumerate(cids) if i % SHARDS == SHARD]
ckp = os.path.join(R, f"ckpt_pm_retry_s{SHARD}.json")
ck = json.load(open(ckp)) if os.path.exists(ckp) else {"i": 0}
p = Progress(f"pm_retry_s{SHARD}", of=len(mine))
roll = {}
while ck["i"] < len(mine):
    cid = mine[ck["i"]]
    cur = ck.get("cursor", ""); pages = 0
    try:
        while True:
            u = f"https://data-api.polymarket.com/v2/trades?condition_id={cid}&limit=1000" + (f"&cursor={urllib.parse.quote(cur, safe='')}" if cur else "")
            d = fetch("pmtrades", u)
            rows = d.get("data", [])
            for x in rows:
                k = (x.get("event_slug") or x.get("slug"), x["timestamp"] // DAY * DAY)
                usd = x["size"] * x["price"]
                r = roll.get(k)
                if r is None: roll[k] = [usd, usd if x["side"] == "BUY" else 0.0, 0.0 if x["side"] != "BUY" else usd, 1]
                else:
                    r[0] += usd; r[3] += 1
                    if x["side"] == "BUY": r[1] += usd
                    else: r[2] += usd
            pages += 1
            cur = (d.get("pagination") or {}).get("next_cursor") or ""
            if not rows or not cur: break
            if pages % 40 == 0:
                p.tick(rows=len(rows), market=slug_of.get(cid, cid)[:40], pages=pages)
                json.dump({**ck, "cursor": cur}, open(ckp + ".tmp", "w")); os.replace(ckp + ".tmp", ckp)
        ck.update(i=ck["i"] + 1, cursor="")
        json.dump(ck, open(ckp + ".tmp", "w")); os.replace(ckp + ".tmp", ckp)
        p.tick(rows=0, market="next")
    except Exception as e:
        log(f"ERR retry {slug_of.get(cid, cid)}: {str(e)[:120]}")
        with open(os.path.join(R, "pm_trades_failed2.txt"), "a") as f: f.write(cid + "\n")
        ck.update(i=ck["i"] + 1, cursor=""); json.dump(ck, open(ckp + ".tmp", "w")); os.replace(ckp + ".tmp", ckp)
    if len(roll) > 100_000:
        with open(os.path.join(R, f"pm_rollup_retry_s{SHARD}.jsonl"), "a") as f:
            for (k, dd), v in roll.items():
                f.write(json.dumps({"event": k, "day": dd, "usd": round(v[0], 2), "buy_usd": round(v[1], 2), "sell_usd": round(v[2], 2), "n": v[3]}) + "\n")
        roll.clear()
if roll:
    with open(os.path.join(R, f"pm_rollup_retry_s{SHARD}.jsonl"), "a") as f:
        for (k, dd), v in roll.items():
            f.write(json.dumps({"event": k, "day": dd, "usd": round(v[0], 2), "buy_usd": round(v[1], 2), "sell_usd": round(v[2], 2), "n": v[3]}) + "\n")
p.done("retry pass done")
