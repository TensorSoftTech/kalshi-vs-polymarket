#!/usr/bin/env python3
"""P1b — Polymarket universe crawl (closed markets 2020->now + far future, then events w/ tags).
Queue-based endDate-window walk with remainder scheme (no re-fetch of covered prefix):
 - gamma /{markets|events}?closed=true&end_date_min&end_date_max&limit=100&order=endDate&ascending=true
 - offset paging (cap 2100); on saturation push remainder window (last_seen_endDate, hi];
   if a single-ts tie group >= 2100 (sports exact-score), finish that window descending
   (asc 2000 + desc 2100 covers up to ~4100 ties; warns beyond).
 - ISO-Z dates; only end_date_* filters reliable (polymarket-market-catalog skill).
Resume: raw/ckpt_pm_universe.json {phase, queue:[[lo,hi]| [lo,hi,"desc"]]}.
Seeds once from Oct-2026 running catalog (markets_future.json)."""
import sys, os, json, time, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_common import fetch, fetch_many, log
from progress import Progress

HERE = os.path.dirname(os.path.abspath(__file__))
RAWD = os.path.join(HERE, "..", "raw"); os.makedirs(RAWD, exist_ok=True)
SHARD = int(os.environ.get("SHARD", "0")); SHARDS = int(os.environ.get("SHARDS", "1"))
GAMMA = "https://gamma-api.polymarket.com"
SEED = os.path.expanduser("~/Documents/VAULT/Vault/RW/data/polymarket/sources/markets_future.json")
UTC = datetime.timezone.utc
ISO = lambda ts: datetime.datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
TS = lambda s: None if not s else datetime.datetime.fromisoformat(s.rstrip("Z").split(".")[0]).replace(tzinfo=UTC).timestamp()
T0 = datetime.datetime(2020, 1, 1, tzinfo=UTC).timestamp()
T1 = time.time() + 86400 * 400
PAGE, OFF_CAP = 100, 2000
RNG = (T0 + (T1 - T0) * SHARD / SHARDS, T0 + (T1 - T0) * (SHARD + 1) / SHARDS)
SFX = f"_s{SHARD}" if SHARDS > 1 else ""
CKPT = os.path.join(RAWD, f"ckpt_pm_universe{SFX}.json")
PATHS = {"markets": os.path.join(RAWD, "universe_pm_markets.jsonl"),
         "events": os.path.join(RAWD, "universe_pm_events.jsonl")}

ck = json.load(open(CKPT)) if os.path.exists(CKPT) else {}
ck.setdefault("phase", "markets"); ck.setdefault("queue", [list(RNG)])
phase = ck["phase"]
p = Progress("pm_universe" + SFX, phase=phase)

def flush():
    tmp = CKPT + ".tmp"; json.dump(ck, open(tmp, "w")); os.replace(tmp, CKPT)

def url_for(kind, lo, hi, asc):
    return (f"{GAMMA}/{kind}?closed=true&end_date_min={ISO(lo)}&end_date_max={ISO(hi)}"
            f"&limit={PAGE}&order=endDate&ascending={'true' if asc else 'false'}")

def page(url, kind):
    d = fetch("gamma" if kind == "markets" else "events", url)
    return d if isinstance(d, list) else d.get("data", [])

BATCH = 10

def _walk_pages(u0, kind, fout, fields, start_off=0):
    """parallel-batched offset walk; returns (rows_written, last_end_ts, exhausted)"""
    k = "gamma" if kind == "markets" else "events"
    rows, last_end, off = 0, None, start_off
    while True:
        offs = list(range(off, min(off + BATCH * PAGE, OFF_CAP + 1), PAGE))
        pages = fetch_many(k, [u0 + f"&offset={o}" for o in offs])
        exhausted = False
        for items in pages:
            for r in items: fout.write(json.dumps(fields(r)) + "\n")
            rows += len(items)
            if items: last_end = TS(items[-1].get("endDate")) or last_end
            if len(items) < PAGE: exhausted = True; break
        if exhausted: return rows, last_end, True
        off = offs[-1] + PAGE
        if off > OFF_CAP: return rows, last_end, False

def process_window(lo, hi, fout, fields, kind, desc=False):
    if desc:
        rows, _, exhausted = _walk_pages(url_for(kind, lo, hi, False), kind, fout, fields)
        if not exhausted:
            log(f"WARN tie group >{OFF_CAP+PAGE} in [{ISO(lo)}..{ISO(hi)}] — possible truncation")
        return rows, None
    rows, last_end, exhausted = _walk_pages(url_for(kind, lo, hi, True), kind, fout, fields)
    if exhausted: return rows, None
    if last_end is None or last_end <= lo: return rows, [lo, hi, "desc"]
    return rows, [last_end, hi]

F_MARKET = lambda m: {"src": "closed_walk", "id": m.get("id"), "conditionId": m.get("conditionId"),
    "question": m.get("question"), "slug": m.get("slug"), "startDate": m.get("startDate"),
    "endDate": m.get("endDate"), "volumeNum": m.get("volumeNum"), "volume24hr": m.get("volume24hr"),
    "liquidityNum": m.get("liquidityNum"), "category": m.get("category"), "closed": m.get("closed")}
F_EVENT = lambda e: {"src": "closed_walk", "id": e.get("id"), "ticker": e.get("ticker"),
    "slug": e.get("slug"), "title": e.get("title"), "startDate": e.get("startDate"),
    "endDate": e.get("endDate"), "volume": e.get("volume"), "closed": e.get("closed"),
    "tags": [t.get("label") for t in (e.get("tags") or [])]}
FIELDS = {"markets": F_MARKET, "events": F_EVENT}

if __name__ != "__main__":
    raise SystemExit  # importable for testing without launching the walk

if phase == "markets" and SHARD == 0 and not ck.get("seeded") and (
        not os.path.exists(PATHS["markets"]) or os.path.getsize(PATHS["markets"]) < 10_000):
    with open(PATHS["markets"], "a") as f:
        n = 0
        for m in json.load(open(SEED)):
            m2 = dict(m); m2["src"] = "catalog_2026-10"
            f.write(json.dumps(m2) + "\n"); n += 1
    ck["seeded"] = True; flush()
    log(f"seeded {n} running markets from Oct-2026 catalog")

while True:
    if not ck["queue"]:
        if phase == "markets":
            phase = "events"; ck["phase"] = phase; ck["queue"] = [list(RNG)]
            ck["done_windows"] = 0; flush()
            p = Progress("pm_universe_events" + SFX, phase="events")
            log("phase -> events")
            continue
        break
    w = ck["queue"].pop(0)
    lo, hi, desc = (w[0], w[1], len(w) > 2)
    try:
        with open(PATHS[phase], "a", buffering=1) as fout:
            rows, remainder = process_window(lo, hi, fout, FIELDS[phase], phase, desc)
    except Exception as e:
        log(f"ERR window {ISO(lo)}..{ISO(hi)}: {str(e)[:160]} -> requeue tail")
        ck["queue"].append(w + (["desc"] if desc else []))
        rows, remainder = 0, None
        p.tick(rows=0, errors=1)
        flush()
        continue
    if remainder: ck["queue"].insert(0, remainder)
    ck["done_windows"] = ck.get("done_windows", 0) + 1
    p.tick(rows=rows, windows=ck["done_windows"], qlen=len(ck["queue"]),
           window=f"{ISO(lo)}..{ISO(hi)}{' desc' if desc else ''}")
    flush()

p.done("pm universe complete")
log(f"DONE rows={p.rows}")
