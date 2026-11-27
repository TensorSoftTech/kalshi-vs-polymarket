#!/usr/bin/env python3
"""COMPLETENESS — CLOB /markets cursor walk gives EVERY condition_id ever created
(4,400 pages x100), independent of gamma endDate windows. Diff vs our universe to
catch null/far-future-endDate markets (WC-2026 class). Then batch-fetch their gamma
rows and append to universe (src=clob_delta)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
from urllib.parse import quote
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
CKPT = os.path.join(R, "ckpt_clob_ids.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"cursor": "", "seen": 0}
p = Progress("clob_ids", seen=ck["seen"])
out = open(os.path.join(R, "clob_ids.jsonl"), "a", buffering=64)
cur = ck["cursor"]
while True:
    d = fetch("gamma", "https://clob.polymarket.com/markets?next_cursor=" + quote(cur))
    ms = d.get("data", [])
    for m in ms:
        out.write(json.dumps({"condition_id": m["condition_id"], "closed": m.get("closed"),
                              "end_date_iso": m.get("end_date_iso"), "accepting_orders": m.get("accepting_orders")}) + "\n")
    ck["seen"] += len(ms); p.tick(rows=len(ms), seen=ck["seen"])
    cur = d.get("next_cursor", "")
    ck["cursor"] = cur
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
    if not cur or cur == "LTE=" or not ms: break
p.done("clob ids complete")
