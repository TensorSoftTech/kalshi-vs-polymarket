#!/usr/bin/env python3
"""P3 — crawl Polymarket trade tape per market (data-api /v2/trades cursors).
Sharded by cohort line index (SHARD/SHARDS). Per market: newest->oldest cursor walk,
limit=1000; stop at cursor end or at 3x est_pages safety cap (truncation logged).
Aggregation: (event_slug, day) -> {usd, buy_usd, sell_usd, n} streamed to
raw/pm_rollup_s<i>.jsonl (flush 200k keys). Raw tape NOT stored (reproducible;
documented in methodology — Kalshi has raw gz, PM keeps rollups + 1-in-1000 audit rows
in raw/pm_audit_s<i>.jsonl.gz to verify aggregation math).
Resume: ckpt idx (markets are disjoint per shard; partial-market resumes from cursor)."""
import sys, os, json, gzip, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
import datetime
UTC = datetime.timezone.utc
DAY = 86400

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..", "raw")
SHARD = int(os.environ.get("SHARD", "0")); SHARDS = int(os.environ.get("SHARDS", "1"))
SFX = os.environ.get("SFX", "")

COHORT = [l.rstrip("\n").split("\t") for l in open(os.path.join(R, os.environ.get("COHORT", "cohort_pm.tsv")))]
mine = [(c, int(p), s, float(v)) for i, (c, p, s, v) in enumerate(COHORT) if i % SHARDS == SHARD]
CKPT = os.path.join(R, f"ckpt_pm_trades_s{SHARD}{SFX}.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"idx": 0, "cursor": "", "rows": 0}
p = Progress(f"pm_trades_s{SHARD}{SFX}", of=len(mine))
roll = {}
audit_n = 0

import urllib.parse
def page_url(cid, cur):
    return ("https://data-api.polymarket.com/v2/trades?condition_id=" + cid + "&limit=1000" +
            ("&cursor=" + urllib.parse.quote(cur, safe="") if cur else ""))

def flush_roll():
    global roll
    if not roll: return
    with open(os.path.join(R, f"pm_rollup_s{SHARD}{SFX}.jsonl"), "a") as f:
        for (k, d), v in roll.items():
            f.write(json.dumps({"event": k, "day": d, "usd": round(v[0], 2),
                                "buy_usd": round(v[1], 2), "sell_usd": round(v[2], 2), "n": v[3]}) + "\n")
    roll = {}

def audit_write(x):
    global audit_n
    audit_n += 1
    if audit_n % 1000: return
    with gzip.open(os.path.join(R, f"pm_audit_s{SHARD}{SFX}.jsonl.gz"), "at", encoding="utf-8") as f:
        f.write(json.dumps(x) + "\n")

if __name__ != "__main__":
    raise SystemExit

while ck["idx"] < len(mine):
    i = ck["idx"]
    cid, est, slug, vol = mine[i]
    cur = ck.get("cursor", "")
    pages = 0
    try:
        while True:
            u = page_url(cid, cur)
            d = fetch("pmtrades", u)
            rows = d.get("data", [])
            for x in rows:
                es = x.get("event_slug") or x.get("slug")
                dd = x["timestamp"] // DAY * DAY
                k = (es, dd)
                usd = x["size"] * x["price"]
                r = roll.get(k)
                if r is None: roll[k] = [usd, usd if x["side"] == "BUY" else 0.0, 0.0 if x["side"] == "BUY" else usd, 1]
                else:
                    r[0] += usd; r[3] += 1
                    if x["side"] == "BUY": r[1] += usd
                    else: r[2] += usd
                audit_write(x)
            ck["rows"] = ck.get("rows", 0) + len(rows)
            pages += 1
            nxt = (d.get("pagination") or {}).get("next_cursor") or ""
            cur = nxt
            if not rows and nxt:
                log(f"WARN {cid} pg{pages}: empty data + live cursor -> retry once then skip")
                d = fetch("pmtrades", u)
                rows = d.get("data", [])
                if not rows: break
            if not rows or not nxt: break
            if pages > max(est * 3, 2000):
                log(f"WARN truncating {cid} at {pages} pages (est {est})")
                break
            if pages % 50 == 0:
                ck["cursor"] = cur
                json.dump(ck, open(CKPT + ".tmp", "w")); os.replace(CKPT + ".tmp", CKPT)
                p.tick(rows=len(rows), idx=i, market=slug)
    except Exception as e:
        log(f"ERR market {slug}: {str(e)[:150]}")
        with open(os.path.join(R, "pm_trades_failed.txt"), "a") as f: f.write(f"{cid}\t{slug}\n")
    ck.update(idx=i + 1, cursor="")
    json.dump(ck, open(CKPT + ".tmp", "w")); os.replace(CKPT + ".tmp", CKPT)
    p.tick(rows=0, idx=i + 1, market="next")
    if len(roll) > 200_000: flush_roll()

flush_roll()
p.done(f"pm trades shard done rows={ck.get('rows')}")
