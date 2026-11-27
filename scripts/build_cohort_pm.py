#!/usr/bin/env python3
"""P3-cohort — select Polymarket markets whose trade tape we will crawl.
Selection derivation (documented for methodology):
  Budget = 800,000 trade pages total (12 shards x ~0.55 pages/s x 20h ~= 475k/s... see
  ESTIMATE.md) — pages_m = min(ceil(vol_m / $25 per fill / 1000 rows * 1.5 safety), cap_m).
  Priority A (user decision: sports full): every market on an event tagged Sports/Games.
  Priority B (top-N per other category by lifetime volume until budget): politics,
  finance/equities, crypto-daily (hourly 'Up or Down'/'Recurring' crypto EXCLUDED —
  they are a distinct time-series source measured separately, and per-market crawling
  1.4M of them is neither affordable nor informative).
  Markets with vol<$250: skipped (<= $0.25M pages total across ALL of them; immaterial).
Output raw/cohort_pm.tsv: condition_id \t est_pages \t event_slug \t vol.
"""
import json, os, math, collections
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "..", "raw")
SPORT_TAGS = {"Sports","Games","Soccer","Basketball","Tennis","Hockey","Baseball","Football","NCAA","NCAA Basketball","Esports","Olympics","Table Tennis","Boxing","Golf","Cricket","Rugby","Motorsport","Formula 1","UFC","MMA"}
POLIT_TAGS = {"Politics","US政","Ukraine & Russia","Global Politics","Elections","US-current-affairs","Middle East","World","Trump","Georgia 2026","Mentions"}
FIN_TAGS = {"Finance","Equities","Stocks","Business","Economics","Fed","Interest Rates","Inflation","GDP"}
CRYPTO_TAGS = {"Crypto","Bitcoin","Ethereum","Solana","XRP","BNB","Dogecoin","Hype","Crypto Prices"}
HOURLY = {"Up or Down","5M","15M","1H","4H","Recurring","Setka","Setka Cup Ukraine Men","CWBB","Multi Strikes","Daily","Hide From New","1S","30M","1D"}
BUDGET_PAGES = 800_000
MIN_VOL = 250.0

def load():
    tags_by_slug = {}
    for l in open(os.path.join(R, "universe_pm_events.jsonl")):
        try: e = json.loads(l)
        except Exception: continue
        if e.get("slug"): tags_by_slug.setdefault(e["slug"], set()).update(e.get("tags") or [])
    mk = {}
    for l in open(os.path.join(R, "universe_pm_markets.jsonl")):
        try: m = json.loads(l)
        except Exception: continue
        cid = m.get("conditionId") or m.get("condition_id")
        v = float(m.get("volumeNum") or m.get("volume") or 0)
        if cid and v > mk.get(cid, (0,))[0]:
            mk[cid] = (v, m.get("slug") or "", m.get("question") or "")
    return mk, tags_by_slug

def classify(v, slug, question, tags_by_slug):
    tgs = tags_by_slug.get(slug, set())
    q = (question or "").lower(); s = (slug or "").lower(); cat_field = ""
    def has(st): return bool(tgs & st)
    if has(SPORT_TAGS) or any(k in s for k in ("nba","nfl","mlb","nhl","epl","ucl","serie-a","bundesliga","laliga","premier-league","vs-","at-","world-cup","f1","ufc","-open","super-bowl","stanley")):
        return "sport"
    if has(POLIT_TAGS) or any(k in q for k in ("election","president","senate","congress","mayor","parliament","minister","trump","biden","approval")):
        return "politics"
    if has(FIN_TAGS) or any(k in s for k in ("spx","ndq","stock","shares","ipo","rate-cut","fed","cpi","gdp")):
        return "finance"
    if has(CRYPTO_TAGS) and not (tgs & HOURLY):
        return "crypto"
    if tgs & HOURLY and has(CRYPTO_TAGS):
        return "crypto-hourly"
    return "other"

def main():
    mk, tbs = load()
    prio = collections.defaultdict(list)
    for cid, (v, slug, q) in mk.items():
        if v < MIN_VOL: continue
        prio[classify(v, slug, q, tbs)].append((v, cid, slug))
    def pages(v): return max(1, min(math.ceil(v/25000*1.5), 60_000))
    chosen = []
    used = 0
    for cat in ("sport","politics","finance","crypto","other"):
        lst = sorted(prio[cat], reverse=True)
        for v, cid, slug in lst:
            pm = pages(v)
            if cat != "sport" and used + pm > BUDGET_PAGES: break
            chosen.append((cid, pm, slug, v)); used += pm
        if cat == "sport":
            print("sport budget consumed:", used)
    with open(os.path.join(R, "cohort_pm.tsv"), "w") as f:
        for cid, pm, slug, v in chosen: f.write(f"{cid}\t{pm}\t{slug}\t{v:.0f}\n")
    cnt = collections.Counter()
    for cid, pm, slug, v in chosen:
        cnt["all"] += 1
    print(f"cohort: {len(chosen)} markets, est pages {used:,}")

if __name__ == "__main__":
    main()
