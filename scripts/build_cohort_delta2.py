#!/usr/bin/env python3
"""Delta cohort v2 (event-driven): 1,376 sports events (claim>=$5M, end>=2025-12 or null)
-> all their markets; exclude already-crawled cids; est_pages=ceil(vol/200k) (measured
$/fill=200); PRIORITY = claim desc; HARD CAP 600k pages (budget derivation in methodology).
Also merges null-end cohort. Output raw/cohort_delta.tsv."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
import math
PAGE_BUDGET = 600_000
done = set()
for l in open(os.path.join(R, "cohort_pm.tsv")): done.add(l.split("\t")[0])
for l in open(os.path.join(R, "universe_pm_markets.jsonl")):
    try: done.add(json.loads(l).get("conditionId"))
    except: continue
events = json.load(open(os.path.join(R, "delta_events.json")))
CKPT = os.path.join(R, "ckpt_delta_ev.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"i": 0}
p = Progress("delta_ev", i=ck["i"])
rows = []
out = open(os.path.join(R, "cohort_delta.tsv"), "w")
# null-end first (cheap, headline chains)
for l in open(os.path.join(R, "cohort_nullend.tsv")):
    out.write(l)
n_ne = sum(1 for _ in open(os.path.join(R, "cohort_nullend.tsv")))
budget = PAGE_BUDGET - n_ne * 2
i = ck["i"]
while i < len(events) and budget > 0:
    slug, ed, claim = events[i]
    try:
        e = fetch("events", "https://gamma-api.polymarket.com/events?slug=" + slug)
    except Exception as ex:
        log(f"event fail {slug}: {ex}"); i += 1; continue
    ev = e[0] if isinstance(e, list) and e else e
    mks = (ev or {}).get("markets") or []
    for m in mks:
        cid = m.get("conditionId")
        if not cid or cid in done: continue
        v = float(m.get("volumeNum") or 0)
        if v < 2000: continue
        ep = min(30000, max(1, math.ceil(v / 200000)))
        if ep > budget: continue
        budget -= ep
        out.write(f"{cid}\t{ep}\t{m.get('slug','')}\t{v:.0f}\n")
    i += 1; ck["i"] = i; p.tick(rows=i, of=len(events), pages_left=budget)
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
out.close()
log(f"delta cohort: {n_ne} null-end + {i} events processed, pages budget left {budget:,}")
print("done events:", i, "of", len(events))
