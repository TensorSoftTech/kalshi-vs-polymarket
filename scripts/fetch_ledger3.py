#!/usr/bin/env python3
"""UNIVERSE v3 — complete gamma markets ledger via 2D recursive window split.
Fixes offset-2100 cap AND endDate-tie saturation (3.7M 2026 sports in-game markets).
start_date_min/max AND end_date_min/max are honored on /markets (verified).
Null-startDate markets are recovered later by diffing CLOB ids vs this ledger.
SHARD env splits top-level startDate windows. Output raw/ledger_markets_s{SH}.jsonl."""
import sys, os, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, log
from progress import Progress
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(HERE, "..", "raw")
SH = os.environ.get("SHARD", "0"); N = int(os.environ.get("SHARDS", "8"))
LEAF_CAP = 1900
BASE = "https://gamma-api.polymarket.com/markets"
def iso(t): return t.strftime("%Y-%m-%dT%H:%M:%SZ")
def parse(s):
    return dt.datetime.strptime(s.replace(".999Z", "Z").rstrip("Z"), "%Y-%m-%dT%H:%M:%S")
T0, T1 = dt.datetime(2020, 1, 1), dt.datetime(2027, 12, 31)
D0, D1 = dt.datetime(2020, 1, 1), dt.datetime(2028, 1, 1)
step = (D1 - D0) // N
emin = D0 + step * int(SH); emax = D1 if int(SH) == N - 1 else emin + step
CKPT = os.path.join(R, f"ckpt_ledger3_s{SH}.json")
ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {"queue": [[None, None, iso(emin), iso(emax)]], "leaves": 0, "rows": 0}
p = Progress(f"ledger3_s{SH}", leaves=ck["leaves"], rows=ck["rows"], queue=len(ck["queue"]))
out = open(os.path.join(R, f"ledger_markets_s{SH}.jsonl"), "a", buffering=4096)
PAGE = 100  # gamma silently clamps /markets limit to 100
def wurl(w, extra=""):
    s0, s1, e0, e1 = w
    u = (f"{BASE}?closed=true&limit={PAGE}&order=endDate&ascending=true"
         f"&end_date_min={e0}&end_date_max={e1}")
    # start filters only when endDate window is narrow (wide+wide => HTTP 500)
    if s0 and (parse(e1) - parse(e0)).total_seconds() <= 6 * 3600:
        u += f"&start_date_min={s0}&start_date_max={s1}"
    return u + extra
def count(w):
    d = fetch("gamma", wurl(w))
    rows = d if isinstance(d, list) else []
    if len(rows) < PAGE: return len(rows)
    if len(rows) == PAGE:  # may exceed LEAF_CAP; probe the cap boundary directly
        dd = fetch("gamma", wurl(w) + f"&offset={LEAF_CAP - 1}&limit=1")
        if (dd if isinstance(dd, list) else []):
            return LEAF_CAP + 1  # "too dense": just split
    lo, hi = PAGE, LEAF_CAP - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        dd = fetch("gamma", wurl(w) + f"&offset={mid-1}&limit=1")
        if (dd if isinstance(dd, list) else []): lo = mid
        else: hi = mid - 1
    return lo
SEEN = set(json.load(open(CKPT.replace(".json", "_seen.json")))) if os.path.exists(CKPT.replace(".json", "_seen.json")) else set()
def emit(w):
    global SEEN
    n = 0; seen = SEEN
    for off in range(0, LEAF_CAP, PAGE):
        d = fetch("gamma", wurl(w) + f"&offset={off}")
        rows = d if isinstance(d, list) else []
        if not rows: break
        new = 0
        for m in rows:
            k = m.get("id")
            if k in seen: continue
            seen.add(k); new += 1
            out.write(json.dumps({"id": k, "cid": m.get("conditionId"), "slug": m.get("slug"),
                "question": (m.get("question") or "")[:100], "startDate": m.get("startDate"),
                "endDate": m.get("endDate"), "closed": m.get("closed"),
                "vol": float(m.get("volumeNum") or 0), "liq": float(m.get("liquidityNum") or 0),
                "eventSlug": (m.get("events") or [{}])[0].get("slug") if m.get("events") else None}) + "\n")
        n += new
        if len(rows) < PAGE: break
    return n
while ck["queue"]:
    w = ck["queue"].pop()
    try:
        c = count(w)
        if c == 0:
            continue
        if c <= LEAF_CAP:
            n = emit(w); ck["leaves"] += 1; ck["rows"] += n
        else:
            s0, s1, e0, e1 = w
            ed, en2 = parse(e0), parse(e1)
            if (en2 - ed).total_seconds() > 1:
                mid_e = iso(ed + (en2 - ed) / 2)
                kids = [[s0, s1, e0, mid_e], [s0, s1, mid_e, e1]]
            elif s0 is None:
                FS = iso(dt.datetime(2018, 1, 1)); FE = iso(T1 + dt.timedelta(days=400))
                mid_s = iso(parse(FS) + (parse(FE) - parse(FS)) / 2)
                kids = [[FS, mid_s, e0, e1], [mid_s, FE, e0, e1]]
            else:
                st, en = parse(s0), parse(s1)
                if (en - st).total_seconds() <= 1:
                    n = emit(w); ck["leaves"] += 1; ck["rows"] += n
                    log(f"WARN unsplittable window {w} count={c} emitted best-effort")
                    kids = None
                else:
                    mid_s = iso(st + (en - st) / 2)
                    kids = [[s0, mid_s, e0, e1], [mid_s, s1, e0, e1]]
            if kids: ck["queue"].extend(kids)
    except Exception as e:
        log(f"window failed, requeue: {type(e).__name__} {str(e)[:120]}")
        import time as _t; _t.sleep(15); ck["queue"].insert(0, w)
    p.tick(rows=ck["rows"], leaves=ck["leaves"], queue=len(ck["queue"]))
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)
    if ck["leaves"] % 50 == 0:
        s_tmp = CKPT.replace(".json", "_seen.json.tmp"); json.dump(sorted(SEEN), open(s_tmp, "w")); os.replace(s_tmp, CKPT.replace(".json", "_seen.json"))
out.close(); p.done(f"ledger3 shard {SH} complete rows={ck['rows']}")
