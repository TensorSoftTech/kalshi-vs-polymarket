#!/usr/bin/env python3
"""CLOB re-walk (v2): same 4,400-page cursor walk but STORE sports/null-end rows with
tags/slug/question so we can build the sports delta cohort without 5M gamma batch calls.
Output raw/clob_sports.jsonl (one row per sports-ish market)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
from urllib.parse import quote
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
CKPT = os.path.join(R, "ckpt_clob2.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"cursor": "", "kept": 0}
p = Progress("clob2", kept=ck["kept"])
SPORTWORDS = ("nba","nfl","mlb","nhl","epl","ucl","serie","bundes","laliga","liga","mls","super-bowl","superbowl",
 "world-cup","fifa","tennis","atp","wta","ufc","boxing","golf","cricket","ipl","rugby","olympic","esports",
 "cs2","league-of-legends","dota","college","ncaa","grand-prix","f1","nascar","vs-","-vs"," sp-"," moneyline",
 "halftime","quarter","o/u","spread","cup","open","champion","winner","tournament","wins-the","team")
def sporty(m):
    s = (m.get("market_slug") or "").lower(); q = (m.get("question") or "").lower()
    tg = " ".join(str(x).lower() for x in (m.get("tags") or []))
    return any(w in s or w in q for w in SPORTWORDS) or "sport" in tg
out = open(os.path.join(R, "clob_sports.jsonl"), "a", buffering=1024)
cur = ck["cursor"]
while True:
    d = fetch("gamma", "https://clob.polymarket.com/markets?next_cursor=" + quote(cur))
    ms = d.get("data", [])
    kept = 0
    for m in ms:
        ed = m.get("end_date_iso") or ""
        if (not ed) or sporty(m):
            out.write(json.dumps({"condition_id": m["condition_id"], "slug": m.get("market_slug"),
                                  "question": (m.get("question") or "")[:120], "end": ed,
                                  "closed": m.get("closed"), "neg_risk": m.get("neg_risk"),
                                  "tags": [t for t in (m.get("tags") or []) if isinstance(t, str)][:8]}) + "\n")
            kept += 1
    ck["kept"] = ck.get("kept", 0) + kept
    p.tick(rows=len(ms), kept=ck["kept"])
    cur = d.get("next_cursor", "")
    ck["cursor"] = cur
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
    if not cur or cur == "LTE=" or not ms: break
p.done("clob sports walk done")
