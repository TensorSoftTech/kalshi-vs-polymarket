#!/usr/bin/env python3
"""DELTA cohort — markets that exist on CLOB but never reached our tape:
 (a) null-endDate sports chains (WC/SB/NBA-2026 class)
 (b) sports-ish dated markets missed by tie-saturated windows.
Volumes come from gamma batch fetch (condition_ids x20 per call). Keep vol>=$250.
Output raw/cohort_delta.tsv (same schema as cohort_pm.tsv) -> crawl with COHORT env."""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
CKPT = os.path.join(R, "ckpt_delta.json")
incid = set()
for l in open(os.path.join(R, "clob_ids.jsonl")):
    pass  # universe of ALREADY-CRAWLED markets = cohort_pm.tsv cids
for l in open(os.path.join(R, "cohort_pm.tsv")):
    incid.add(l.split("\t")[0])
for l in open(os.path.join(R, "universe_pm_markets.jsonl")):
    try: incid.add(json.loads(l).get("conditionId"))
    except: continue
cand = {}
for l in open(os.path.join(R, "clob_sports.jsonl")):
    r = json.loads(l)
    c = r["condition_id"]
    if c in incid: continue
    cand[c] = r
log(f"delta candidates (not yet crawled): {len(cand):,}")
keys = sorted(cand)
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"i": 0, "rows": []}
p = Progress("delta_vol", i=ck["i"])
i = ck["i"]
while i < len(keys):
    batch = keys[i:i+20]
    url = "https://gamma-api.polymarket.com/markets?" + "&".join("condition_ids=" + b for b in batch)
    d = fetch("gamma", url)
    ms = d if isinstance(d, list) else d.get("data", [])
    for m in ms:
        cid = m.get("conditionId")
        v = float(m.get("volumeNum") or 0)
        if v >= 250 and cid in cand:
            ck["rows"].append([cid, m.get("slug",""), v])
    i += 20; ck["i"] = i
    p.tick(rows=len(ms), i=i, of=len(keys))
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
found = set(c for c, s, v in ck["rows"])
nog = [c for c in keys if c not in found]
open(os.path.join(R, "delta_no_gamma.txt"), "w").write("\n".join(nog))
log(f"candidates gamma never answered (tape-probe later): {len(nog):,}")
with open(os.path.join(R, "cohort_delta.tsv"), "w") as f:
    for cid, slug, v in ck["rows"]:
        f.write(f"{cid}\t{max(1, min(math.ceil(v/200000), 60000))}\t{slug}\t{v:.0f}\n")
log(f"delta cohort: {len(ck['rows']):,} markets, pages cap-sum {min(60000,1):d}...")
print("delta cohort markets:", len(ck["rows"]))
