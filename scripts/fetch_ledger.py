#!/usr/bin/env python3
"""MASTER LEDGER — gamma /markets keyset walk by numeric id (id__gt), immune to the
offset-2100 cap AND endDate-tie saturation that hid 3.7M 2026 sports markets from the
date-window universe. Sharded by id range: env LO/HI. Output raw/ledger_markets_s{i}.jsonl
with slim fields incl. volumeNum + liquidityNum + endDate + closed."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
SH = os.environ.get("SHARD", "0"); N = int(os.environ.get("SHARDS", "6"))
MAXID = int(os.environ.get("MAXID", "6832000"))
step = MAXID // N + 1
LO = int(os.environ.get("LO", SH)) * step if not os.environ.get("LO") else int(os.environ["LO"])
HI = min(LO + step, MAXID + 1) if not os.environ.get("HI") else int(os.environ["HI"])
CKPT = os.path.join(R, f"ckpt_ledger_s{SH}.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"lo": LO}
p = Progress(f"ledger_s{SH}", lo=ck["lo"], hi=HI)
out = open(os.path.join(R, f"ledger_markets_s{SH}.jsonl"), "a", buffering=4096)
lo = ck["lo"]
while lo < HI:
    d = fetch("gamma", f"https://gamma-api.polymarket.com/markets?id__gt={lo}&id__lt={HI}&limit=100&order=id&ascending=true")
    ms = d if isinstance(d, list) else d.get("data", [])
    if not ms:
        # sparse region: exponential probe
        nh = min(HI, lo + max(1000, (HI - LO) // 50))
        d2 = fetch("gamma", f"https://gamma-api.polymarket.com/markets?id__gt={lo}&id__lt={nh}&limit=1&order=id&ascending=true")
        if (d2 if isinstance(d2, list) else d2.get("data", [])):
            lo = int((d2 if isinstance(d2, list) else d2["data"])[0].get("id") or lo) - 1
            continue
        lo = nh
        continue
    for m in ms:
        out.write(json.dumps({"id": m.get("id"), "cid": m.get("conditionId"),
            "slug": m.get("slug"), "question": (m.get("question") or "")[:100],
            "endDate": m.get("endDate"), "closed": m.get("closed"),
            "vol": float(m.get("volumeNum") or 0), "liq": float(m.get("liquidityNum") or 0),
            "eventSlug": (m.get("events") or [{}])[0].get("slug") if m.get("events") else None}) + "\n")
    last = int(ms[-1].get("id") or lo)
    if last <= lo: break
    lo = last
    p.tick(rows=len(ms), lo=lo)
    tmp = CKPT + ".tmp"; json.dump({"lo": lo}, open(tmp, "w")); os.replace(tmp, CKPT)
out.close(); p.done("ledger shard complete")
