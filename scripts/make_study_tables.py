#!/usr/bin/env python3
"""STUDY TABLES — the ONLY source of numbers for the article. Every figure derives
from the raw fill tapes (never from venue-reported volume fields).
Outputs small CSVs in data/:
  weekly_venue_category.csv  week, venue, category, usd, fills
  weekly_sport_league.csv    week, league, venue, usd, fills
  monthly_totals.csv         month, venue, usd, fills
  taker_flow_monthly.csv     month, venue, category, usd_up_side, usd_down_side
  topic_momentum.csv         quarter, venue, category, usd
Dedup rules (documented in methodology):
  Kalshi: per shard-file keep MAX per (ticker,day) [restart dupes], sum across shards.
  Polymarket: rows are per-market aggregates keyed (event,day); sum all; retry-vs-main
  overlap <= $1M error bar (retry pass yielded $1M, markets verified already-complete).
Convention:
  Kalshi taker notional = contracts x taker's outcome price ($1 face contracts).
  PM fill usd = shares x price. Every tape row IS an aggressive (taker) fill; the
  passive maker side of each fill has equal dollars by construction — 'taker vs maker'
  therefore reported as aggressive-flow DIRECTION (up-bet vs down-bet), plus the
  all-fills total.
"""
import json, glob, os, re, csv, collections, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, ".."); R = os.path.join(ROOT, "raw"); D = os.path.join(ROOT, "data")
os.makedirs(D, exist_ok=True)
UTC = datetime.timezone.utc

def iso(ts): return datetime.datetime.fromtimestamp(int(ts), UTC)
def week(ts): d = iso(ts); y, w, _ = d.isocalendar(); return (y, w)
def month(ts): return iso(ts).strftime("%Y-%m")
def qtr(ts): d = iso(ts); return f"{d.year}Q{(d.month-1)//3+1}"

SER = {}
for l in open(os.path.join(R, "universe_kalshi_series.jsonl")):
    s = json.loads(l); SER[s["series_ticker"].upper()] = s.get("category") or "?"
KPFX = [("NCAAF","college football"),("NCAAMB","college basketball"),("NCAAWB","wcollege basketball"),("NCAA","college"),
        ("NFL","football"),("NBA","basketball"),("WNBA","basketball"),("MLB","baseball"),("NHL","hockey"),
        ("EPL","soccer/epl"),("UCL","soccer/ucl"),("SERIEA","soccer/serie-a"),("DEUBUN","soccer/bundesliga"),
        ("LALIGA","soccer/laliga"),("FRALIG","soccer/ligue-1"),("MLS","soccer/mls"),
        ("ATP","tennis"),("WTA","tennis"),("F1","motorsport"),("NASCAR","motorsport"),("UFC","mma"),("BOXI","boxing"),
        ("GOLF","golf"),("CRICK","cricket"),("IPL","cricket"),("RUGBY","rugby"),("OLIM","olympics"),("CS2","esports"),
        ("LOL","esports"),("DOTA","esports"),("ESPORT","esports"),("TABLET","table tennis"),("BADMINT","badminton"),
        ("KXNASCAR","motorsport")]
def kalshi_series(tk):
    pre = tk.split("-")[0].upper()
    key = pre
    while key and key not in SER: key = key[:-1]
    return SER.get(key, "?")
def kalshi_league(tk):
    u = tk.upper()
    for k, v in KPFX:
        if k in u: return v
    return "other-sport"

PM_TAGS_SPORT = {"Sports","Games"}
PMLEAG = [("nba","basketball"),("wnba","basketball"),("ncaa","college"),("nfl","football"),("super-bowl","football"),
          ("superbowl","football"),("mlb","baseball"),("nhl","hockey"),("hockey","hockey"),("baseball","baseball"),
          ("world-cup","soccer/world cup"),("champions-league","soccer/ucl"),("ucl","soccer/ucl"),
          ("premier-league","soccer/epl"),("epl","soccer/epl"),("serie-a","soccer/serie-a"),("bundesliga","soccer/bundesliga"),
          ("laliga","soccer/laliga"),("la-liga","soccer/laliga"),("ligue-1","soccer/ligue-1"),("mls","soccer/mls"),
          ("soccer","soccer/other"),("football","soccer/other"),("tennis","tennis"),("atp","tennis"),("wta","tennis"),
          ("golf","golf"),("f1","motorsport"),("formula","motorsport"),("nascar","motorsport"),("ufc","mma"),
          ("boxing","mma"),("cricket","cricket"),("rugby","rugby"),("esports","esports"),("olymp","olympics"),
          ("table-tennis","table tennis"),("badminton","badminton"),("basketball","basketball")]
def pm_event_class(slug, tags):
    sl = (slug or "").lower(); tl = " ".join(sorted(tags)).lower()
    if ("Sports" in tags or "Games" in tags) or any(k in sl for k, _ in PMLEAG):
        lg = "other-sport"
        for k, v in PMLEAG:
            if k in sl: lg = v; break
        return "sport", lg
    if tags & {"Politics","US-current-affairs","Elections","Mentions","World","Middle East","Ukraine & Russia","Global Politics","US Election","World Politics","Election Results"}: return "politics", ""
    if tags & {"Finance","Equities","Stocks","Business","Economy","Economics","Fed","Fed Rates","Interest Rates","Inflation","GDP","Financial Values","Macro"}: return "finance/economics", ""
    if tags & {"Crypto","Bitcoin","Ethereum","Solana","XRP","BNB","Dogecoin","Hype","Crypto Prices","Stablecoins","Blockchain"}: return "crypto", ""
    if tags & {"Technology","AI","Science","Tech"}: return "tech/science", ""
    if tags & {"Culture","Art","Pop-Culture","Entertainment","Movies","Music","Celebrities","Media"}: return "culture/media", ""
    if tags & {"Weather","Climate"}: return "weather/climate", ""
    if tags & {"Geopolitics","War","Peace Deal","Ceasefire","Iran","Israel","Russia","NATO"}: return "geopolitics", ""
    if not tags:  # slug fallback for gamma-deleted events
        if re.search(r"(ceasefire|iran|israel|russia|ukraine|strikes|nato|nuclear|sanction)", sl): return "geopolitics", ""
        if re.search(r"(pokemon|logan-paul|trailer|movie|album|oscar)", sl): return "culture/media", ""
    return "other", ""

# ---------------- Kalshi ----------------
KW = collections.defaultdict(lambda: [0.0, 0])       # (week,cat)->usd,fills
KL = collections.defaultdict(lambda: [0.0, 0])       # (week,league)->usd,fills
KMON = collections.defaultdict(lambda: [0.0, 0])
KF = collections.defaultdict(lambda: [0.0, 0.0])     # (month,cat)->up,down
# STUDY CUT: every number in the study ends 2026-09-16 (both venues). Kalshi
# fill tape beyond that lives only behind an auth archive; keep the window honest.
CUT = int(datetime.datetime(2026, 9, 17, tzinfo=UTC).timestamp())
def norm_day(d):
    if isinstance(d, str):
        if len(d) == 10: d += "T00:00"
        return int(datetime.datetime.fromisoformat(d.replace("Z", "+00:00")).timestamp())
    return int(d)
def past(day):
    return norm_day(day) >= CUT
_kfinal = os.path.join(R, "kalshi_rollup_final.jsonl")
KSRC = [_kfinal] if os.path.exists(_kfinal) else sorted(glob.glob(os.path.join(R, "kalshi_rollup_s*.jsonl")))
print("kalshi source:", "FINAL (deduped)" if os.path.exists(_kfinal) else f"shards x{len(KSRC)}")
for f in KSRC:
    dedup = f != _kfinal          # FINAL rows are unique per (ticker,day) by construction
    seen = {} if dedup else None
    for l in open(f):
        r = json.loads(l)
        if past(r["day"]): continue
        r["day"] = norm_day(r["day"])
        nt = r["taker_yes_usd"] + r["taker_no_usd"]
        if dedup:
            k = (r["ticker"], r["day"])
            if nt <= seen.get(k, -1): continue
            seen[k] = nt
        cat = kalshi_series(r["ticker"]); w = week(r["day"]); m = month(r["day"])
        KW[(w, cat)][0] += nt; KW[(w, cat)][1] += r["n"]
        KMON[m][0] += nt; KMON[m][1] += r["n"]
        KF[(m, cat)][0] += r["taker_yes_usd"]; KF[(m, cat)][1] += r["taker_no_usd"]
        if cat == "Sports":
            lg = kalshi_league(r["ticker"])
            KL[(w, lg)][0] += nt; KL[(w, lg)][1] += r["n"]

# ---------------- Polymarket ----------------
tag_map = {}
for l in open(os.path.join(R, "extra_events.jsonl")):
    try: e = json.loads(l)
    except Exception: continue
    tag_map[e["slug"]] = {(t.get("slug") if isinstance(t, dict) else str(t)) for t in (e.get("tags") or [])}
for l in open(os.path.join(R, "universe_pm_events.jsonl")):
    try: e = json.loads(l)
    except Exception: continue
    if e.get("slug"): tag_map[e["slug"]] = set(e.get("tags") or [])
PW = collections.defaultdict(lambda: [0.0, 0])
PL = collections.defaultdict(lambda: [0.0, 0])
PMON = collections.defaultdict(lambda: [0.0, 0])
PF = collections.defaultdict(lambda: [0.0, 0.0])
for f in glob.glob(os.path.join(R, "pm_rollup_s*.jsonl")) + glob.glob(os.path.join(R, "pm_rollup_retry_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if past(r["day"]): continue
        cat, lg = pm_event_class(r["event"], tag_map.get(r["event"], set()))
        w = week(r["day"]); m = month(r["day"])
        PW[(w, cat)][0] += r["usd"]; PW[(w, cat)][1] += r["n"]
        PMON[m][0] += r["usd"]; PMON[m][1] += r["n"]
        PF[(m, cat)][0] += r["buy_usd"]; PF[(m, cat)][1] += r["sell_usd"]
        if cat == "sport": PL[(w, lg)][0] += r["usd"]; PL[(w, lg)][1] += r["n"]

# ---------------- write ----------------
def wcsv(name, header, rows):
    with open(os.path.join(D, name), "w", newline="") as fh:
        c = csv.writer(fh); c.writerow(header); c.writerows(rows)
    print(name, len(rows), "rows")
wk = lambda w: f"{w[0]}-W{w[1]:02d}"
wcsv("weekly_venue_category.csv", ["week","venue","category","usd","fills"],
     [[wk(w), "kalshi", cat, round(v[0]), v[1]] for (w, cat), v in sorted(KW.items())] +
     [[wk(w), "polymarket", cat, round(v[0]), v[1]] for (w, cat), v in sorted(PW.items())])
wcsv("weekly_sport_league.csv", ["week","league","venue","usd","fills"],
     [[wk(w), lg, "kalshi", round(v[0]), v[1]] for (w, lg), v in sorted(KL.items())] +
     [[wk(w), lg, "polymarket", round(v[0]), v[1]] for (w, lg), v in sorted(PL.items())])
wcsv("monthly_totals.csv", ["month","venue","usd","fills"],
     [[m, "kalshi", round(v[0]), v[1]] for m, v in sorted(KMON.items())] +
     [[m, "polymarket", round(v[0]), v[1]] for m, v in sorted(PMON.items())])
wcsv("taker_flow_monthly.csv", ["month","venue","category","usd_on_yes_side","usd_on_no_side"],
     [[m, "kalshi", cat, round(v[0]), round(v[1])] for (m, cat), v in sorted(KF.items())] +
     [[m, "polymarket", cat, round(v[0]), round(v[1])] for (m, cat), v in sorted(PF.items())])
kq = collections.defaultdict(float); pq = collections.defaultdict(float)
for (w, cat), v in KW.items(): kq[(qtr(w[0]*1000 + w[1]*0), cat)] += 0  # placeholder no
# correct quarter mapping from a representative day: use month->quarter via week->date fallback
def w2date(w):
    return datetime.date.fromisocalendar(w[0], w[1], 1)
kq = collections.defaultdict(float); pq = collections.defaultdict(float)
for (w, cat), v in KW.items(): kq[(f"{w2date(w).year}Q{(w2date(w).month-1)//3+1}", "kalshi", cat)] += v[0]
for (w, cat), v in PW.items(): pq[(f"{w2date(w).year}Q{(w2date(w).month-1)//3+1}", "polymarket", cat)] += v[0]
wcsv("topic_momentum.csv", ["quarter","venue","category","usd"],
     [[a, b, c, round(v)] for (a, b, c), v in sorted({**kq, **pq}.items())])
# top PM events by tape + top Kalshi series by tape (dedup applied)
pev = collections.defaultdict(float)
for f in glob.glob(os.path.join(R, "pm_rollup_s*.jsonl")) + glob.glob(os.path.join(R, "pm_rollup_retry_s*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if past(r["day"]): continue
        pev[r["event"]] += r["usd"]
wcsv("pm_top_events.csv", ["event_slug","usd"], [[k, round(v)] for k, v in sorted(pev.items(), key=lambda x: -x[1])[:500]])
kev = collections.defaultdict(float)
for f in KSRC:
    dedup = f != _kfinal
    seen = {} if dedup else None
    for l in open(f):
        r = json.loads(l)
        if past(r["day"]): continue
        nt = r["taker_yes_usd"] + r["taker_no_usd"]
        if dedup:
            k = (r["ticker"], r["day"])
            if nt <= seen.get(k, -1): continue
            seen[k] = nt
        kev[r["ticker"].split("-")[0]] += nt
wcsv("kalshi_top_series.csv", ["series_prefix","usd"], [[k, round(v)] for k, v in sorted(kev.items(), key=lambda x: -x[1])[:500]])
print("\n== TOTALS (tape) ==")
kt = sum(v[0] for v in KW.values()); pt = sum(v[0] for v in PW.values())
print(f"Kalshi  ${kt/1e9:.2f}B / {sum(v[1] for v in KW.values()):,} fills")
print(f"Poly    ${pt/1e9:.2f}B / {sum(v[1] for v in PW.values()):,} fills")
tot = collections.Counter()
for (w, cat), v in KW.items(): tot["kalshi|"+cat] += v[0]
for (w, cat), v in PW.items(): tot["pm|"+cat] += v[0]
for k, v in tot.most_common(40): print(f"  {k:38s} ${v/1e9:7.2f}B")
lg = collections.Counter()
for (w, l), v in KL.items(): lg["kalshi|"+l] += v[0]
for (w, l), v in PL.items(): lg["pm|"+l] += v[0]
print("\n== SPORT LEAGUES ==")
for k, v in lg.most_common(40): print(f"  {k:30s} ${v/1e6:9,.0f}M")
