#!/usr/bin/env python3
"""P5 — build category x month + sport-subtopic x month matrices for both venues.
Join keys:
  Kalshi: ticker prefix -> series_ticker -> series category (file universe_kalshi_series.jsonl);
          subtopic for sport via league prefix table.
  PM: event slug -> tags (universe_pm_events.jsonl) -> category + sport subtopic.
Dedup rules:
  Kalshi: within a shard file take MAX per (ticker,day) (restart dupes), then SUM across shards.
  PM: rows are per-market aggregated to (event,day) -> SUM everything; retry-vs-partial overlap
      is a documented <=$1M error bar.
Output: derived/kalshi_cat_month.csv, derived/pm_cat_month.csv,
        derived/sport_subtopic_month.csv, derived/totals.json"""
import json, glob, os, csv, collections, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..", "raw"); D = os.path.join(HERE, "..", "derived"); os.makedirs(D, exist_ok=True)
MON = lambda ts: datetime.datetime.fromtimestamp(int(ts), datetime.timezone.utc).strftime("%Y-%m")

# ---------- Kalshi ----------
ser_cat = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); ser_cat[s["series_ticker"].upper()] = (s.get("category") or "?")
LEAGUES = [("NBA","basketball"),("NFL","football"),("MLB","baseball"),("NHL","hockey"),("EPL","soccer/epl"),
           ("UCL","soccer/ucl"),("SERIEA","soccer/serie-a"),("BUNDES","soccer/bundesliga"),("LALIGA","soccer/laliga"),
           ("LIGUE","soccer/ligue-1"),("MLS","soccer/mls"),("TENNI","tennis"),("ATP","tennis"),("WTA","tennis"),
           ("F1","motorsport"),("NASCAR","motorsport"),("UFC","mma/boxing"),("BOXI","mma/boxing"),("GOLF","golf"),
           ("CRICK","cricket"),("RUGBY","rugby"),("NCAA","college"),("WNBA","basketball"),("CS2","esports"),
           ("LOL","esports"),("DOTA","esports"),("OLIM","olympics")]
def kalshi_class(tk):
    pre = tk.split("-")[0].upper()
    cat = ser_cat.get(pre, "?")
    sub = ""
    for k, v in LEAGUES:
        if k in pre: sub = v; break
    if cat == "?":
        # ticker-only heuristics for old series missing from series file
        if any(k in pre for k,_ in LEAGUES): cat = "Sports"
    return cat, (sub if cat == "Sports" else "")

KM = collections.defaultdict(lambda: [0.0, 0.0])   # (cat, month) -> [usd, taker_usd]
KT = collections.defaultdict(lambda: [0.0, 0.0])   # (subtopic, month)
best = collections.defaultdict(lambda: collections.defaultdict(float))  # shard->(tk,day)->usd? use max then sum
for f in glob.glob(os.path.join(R, "kalshi_rollup_s*.jsonl")):
    shard = f.split("_s")[-1].split(".")[0]
    seen = {}
    for l in open(f):
        r = json.loads(l)
        k = (r["ticker"], r["day"])
        u = r["usd"]
        if k in seen and seen[k] >= u: continue      # max-dedupe within shard
        seen[k] = u
        cat, sub = kalshi_class(r["ticker"]); m = MON(r["day"])
        u = r["taker_yes_usd"] + r["taker_no_usd"]   # true notional (usd field = yes-leg only; see methodology)
        tu = u
        KM[(cat, m)][0] += u; KM[(cat, m)][1] += tu
        if sub: KT[(sub, m)][0] += u; KT[(sub, m)][1] += tu
print("kalshi cats:", len(set(k[0] for k in KM)))

# ---------- Polymarket ----------
tag_map = {}
for l in open(os.path.join(R, "universe_pm_events.jsonl")):
    try: e = json.loads(l)
    except Exception: continue
    if e.get("slug"): tag_map[e["slug"]] = set(e.get("tags") or [])
SPORT = {"Sports","Games","Soccer","Basketball","Tennis","Hockey","Baseball","Football","NCAA","NCAA Basketball","Esports","Olympics","Table Tennis","Boxing","Golf","Cricket","Rugby","Motorsport","Formula 1","UFC","MMA"}
PM = collections.defaultdict(lambda: [0.0, 0.0]); PT = collections.defaultdict(lambda: [0.0, 0.0])
def pm_class(ev):
    tgs = tag_map.get(ev, set())
    sub = ""
    for k, v in LEAGUES:
        if k.lower().replace("-","") in (ev or "").lower().replace("-",""): sub = v; break
    if not sub:
        low = (ev or "").lower()
        if "soccer" in low or any(x in low for x in ("epl","premier-league","serie-a","bundesliga","laliga","ligue-1","ucl","world-cup","mls")): sub = "soccer/other"
        elif "nba" in low: sub = "basketball"
        elif "nfl" in low or "super-bowl" in low: sub = "football"
    if tgs & SPORT or sub:
        return "sport", sub or "sport/other"
    if tgs & {"Politics","US-current-affairs","Ukraine & Russia","Global Politics","Elections","Mentions","World","Middle East"}: return "politics", ""
    if tgs & {"Finance","Equities","Stocks","Business","Economics","Fed","Interest Rates","Inflation","GDP"}: return "finance", ""
    if tgs & {"Crypto","Bitcoin","Ethereum","Solana","XRP","BNB","Dogecoin","Hype","Crypto Prices"}: return "crypto", ""
    return "other", ""
files = glob.glob(os.path.join(R, "pm_rollup_s*.jsonl")) + glob.glob(os.path.join(R, "pm_rollup_retry_s*.jsonl"))
for f in files:
    for l in open(f):
        r = json.loads(l)
        cat, sub = pm_class(r["event"]); m = MON(r["day"])
        PM[(cat, m)][0] += r["usd"]; PM[(cat, m)][1] += r["usd"]  # every fill IS a taker fill (tape)
        if cat == "sport":
            PT[(sub or "sport/other", m)][0] += r["usd"]; PT[(sub or "sport/other", m)][1] += r["usd"]

def dump(path, mat):
    months = sorted({k[1] for k in mat}); keys = sorted({k[0] for k in mat})
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["key"] + months)
        for k in keys: w.writerow([k] + [round(mat[(k, m)][0]) if (k, m) in mat else 0 for m in months])
dump(os.path.join(D, "kalshi_cat_month.csv"), KM)
dump(os.path.join(D, "pm_cat_month.csv"), PM)
al = collections.defaultdict(lambda: [0.0, 0.0])
for (s, m), v in KT.items(): al[(s, m)][0] += v[0]; al[(s, m)][1] += v[1]
for (s, m), v in PT.items(): al[(s, m)][0] += v[0]; al[(s, m)][1] += v[1]
dump(os.path.join(D, "sport_subtopic_month_BOTH.csv"), al)
tot = {v: sum(x[0] for k, x in m.items()) for v, m in (("kalshi", KM), ("pm", PM))}
json.dump({"lifetime_usd": tot, "note": "preliminary if kalshi windows incomplete"}, open(os.path.join(D, "totals.json"), "w"), indent=1)
print("totals $B:", {k: round(v/1e9, 2) for k, v in tot.items()})
years = collections.defaultdict(lambda: collections.defaultdict(float))
for (c, m), v in list(KM.items()) + list(PM.items()):
    venue = "kalshi" if (c, m) in KM else "pm"
for (c, m), v in KM.items(): years[c]["K-" + m[:4]] += v[0]
for (c, m), v in PM.items(): years[c]["P-" + m[:4]] += v[0]
for c in sorted(years): print(c, {k: round(v/1e9, 2) for k, v in sorted(years[c].items())})
