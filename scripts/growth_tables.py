#!/usr/bin/env python3
"""Build the publishable growth tables from growth_aggregate.py and growth_pm.py outputs.

usage: growth_tables.py <kalshi_outdir> <pm_outdir> <pm_events_merged.jsonl.gz> <publish_dir>

Writes to publish_dir:
  kalshi_monthly_markets.csv  month: markets traded (parlay / other), $ (parlay / other), fills,
                              median $ per market, top-1% market share
  kalshi_market_size.csv      copied from growth_aggregate.py
  kalshi_series_monthly.csv   copied from growth_aggregate.py
  kalshi_series_launches.csv  series with lifetime >= $50M: first month, first $1M month,
                              month cumulative $ passed $100M, months to $100M
  kalshi_launch_cohorts.csv   share of each year's $ by the year a series first reached $1M/month
  pm_weekly_products.csv      week x product: events, stated $ (raw API volume, undivided)
  fee_tests_weekly.csv        weekly series used for the three Polymarket fee-change comparisons
  pm_reporting_gap.csv        share of events reporting zero volume, by 10-day window, 2026-02..04
  pm_grid_reclass.csv         what the family 'crypto-grid' regex actually captures
"""
import sys, os, csv, gzip, json, re, shutil, collections as C, datetime as dt

K, P, EV, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
rd = lambda p: list(csv.DictReader(open(p)))
def wk(d):
    d = dt.date.fromisoformat(d); return str(d - dt.timedelta(days=d.weekday()))
def months_between(a, b):
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:]) - int(a[5:])
is_parlay = lambda s: s.startswith("KXMVE")

shutil.copy(os.path.join(K, "kalshi_market_size.csv"), OUT)
shutil.copy(os.path.join(K, "kalshi_series_monthly.csv"), OUT)

# --- monthly markets, parlay split
sm = rd(os.path.join(K, "kalshi_series_monthly.csv"))
par = C.defaultdict(lambda: [0, 0.0])
for x in sm:
    if is_parlay(x["series"]):
        a = par[x["month"]]; a[0] += int(x["markets_traded"]); a[1] += float(x["usd"])
with open(os.path.join(OUT, "kalshi_monthly_markets.csv"), "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["month", "markets_traded", "parlay_markets", "other_markets", "usd", "parlay_usd",
                "other_usd", "fills", "median_usd_per_market", "top1pct_market_share"])
    for x in rd(os.path.join(K, "kalshi_monthly_markets.csv")):
        pm_, pu = par[x["month"]]
        w.writerow([x["month"], x["markets_traded"], pm_, int(x["markets_traded"]) - pm_, x["usd"],
                    round(pu), round(float(x["usd"]) - pu), x["fills"],
                    x["median_usd_per_market"], x["top1pct_market_share"]])

# --- series launches and cohorts
S = C.defaultdict(dict); cat = {}
for x in sm:
    S[x["series"]][x["month"]] = float(x["usd"]); cat[x["series"]] = x["category"]
with open(os.path.join(OUT, "kalshi_series_launches.csv"), "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["series", "category", "first_month", "first_1m_month", "month_cum_100m",
                "months_to_100m", "lifetime_usd"])
    rows = []
    for s, v in S.items():
        life = sum(v.values())
        if life < 5e7:
            continue
        ms = sorted(v); real = next((m for m in ms if v[m] >= 1e6), ms[0])
        cum = 0; hit = ""
        for m in ms:
            cum += v[m]
            if cum >= 1e8:
                hit = m; break
        rows.append([s, cat[s], ms[0], real, hit, months_between(real, hit) if hit else "", round(life)])
    for r in sorted(rows, key=lambda r: -r[-1]):
        w.writerow(r)
Y = C.defaultdict(float)
for s, v in S.items():
    ms = sorted(v); launch = next((m for m in ms if v[m] >= 1e6), ms[0])[:4]
    for m, u in v.items():
        Y[(m[:4], launch)] += u
with open(os.path.join(OUT, "kalshi_launch_cohorts.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["year", "series_launch_year", "usd", "share_of_year"])
    for y in sorted({k[0] for k in Y}):
        T = sum(u for (yy, _), u in Y.items() if yy == y)
        for (yy, ly), u in sorted(Y.items()):
            if yy == y:
                w.writerow([y, ly, round(u), round(u / T, 4) if T else 0])

# --- Polymarket weekly products
pd_ = rd(os.path.join(P, "pm_daily_products.csv"))
pw = C.defaultdict(lambda: [0, 0.0])
for x in pd_:
    if x["day"] >= "2020-01-01":
        a = pw[(wk(x["day"]), x["product"])]; a[0] += int(x["events"]); a[1] += float(x["stated_usd"])
with open(os.path.join(OUT, "pm_weekly_products.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["week", "product", "events", "stated_usd"])
    for (k, p), (n, v) in sorted(pw.items()):
        w.writerow([k, p, n, round(v)])

# --- fee tests: weekly series
F = C.defaultdict(float)
for x in rd(os.path.join(K, "kalshi_series_daily.csv")):
    if not ("2025-11-01" <= x["day"] <= "2026-08-31"):
        continue
    k = wk(x["day"]); s = x["series"]; u = float(x["usd"])
    if x["category"] == "Crypto":
        F[(k, "kalshi_crypto_15m" if s.endswith("15M") else "kalshi_crypto_other")] += u
    if x["category"] == "Sports" and not is_parlay(s):
        F[(k, "kalshi_sports")] += u
        if not s.startswith(("KXWC", "KXFIFA")):
            F[(k, "kalshi_sports_ex_worldcup")] += u
for x in pd_:
    if not ("2025-11-01" <= x["day"] <= "2026-08-31"):
        continue
    k = wk(x["day"]); p = x["product"]; v = float(x["stated_usd"])
    if p in ("crypto-15m", "crypto-5m"):
        F[(k, "pm_" + p.replace("-", "_"))] += v
    if p in ("sports-game", "sports-game-extra"):
        F[(k, "pm_sports_games")] += v
        if x["detail"] != "fifwc":
            F[(k, "pm_sports_games_ex_worldcup")] += v
cols = ["pm_crypto_15m", "pm_crypto_5m", "kalshi_crypto_15m", "kalshi_crypto_other", "pm_sports_games",
        "kalshi_sports", "pm_sports_games_ex_worldcup", "kalshi_sports_ex_worldcup"]
with open(os.path.join(OUT, "fee_tests_weekly.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["week"] + cols)
    for k in sorted({k for k, _ in F}):
        w.writerow([k] + [round(F[(k, c)]) for c in cols])

# --- reporting gap + grid regex audit (one pass over the event store)
GRID = re.compile(r"up-or-down|updown|-above-|-below-|-between-|multi-strikes|-5m-|-15m-|-hourly|-hour-|price-of|more-markets")
COIN = re.compile(r"btc|bitcoin|eth|ethereum|sol|solana|xrp|doge|bnb|hype|zec|crypto|coin|token")
gap = C.defaultdict(lambda: [0, 0, 0.0]); gr = C.defaultdict(lambda: [0, 0.0])
for l in gzip.open(EV, "rt"):
    d = json.loads(l); s = (d.get("slug") or "").lower(); v = float(d.get("vol") or 0)
    e = (d.get("end") or "")[:10]
    if "2026-02-01" <= e <= "2026-04-30":
        b = e[:8] + ("01-10" if e[8:] < "11" else "11-20" if e[8:] < "21" else "21-31")
        a = gap[b]; a[0] += 1; a[1] += (v == 0); a[2] += v
    if GRID.search(s):
        k = "sports bundle (-more-markets)" if s.endswith("-more-markets") else ("crypto" if COIN.search(s) else "other non-crypto")
        a = gr[k]; a[0] += 1; a[1] += v
with open(os.path.join(OUT, "pm_reporting_gap.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["window_end_date", "events", "zero_volume_events", "zero_share", "stated_usd"])
    for b, (n, z, v) in sorted(gap.items()):
        w.writerow([b, n, z, round(z / n, 3), round(v)])
with open(os.path.join(OUT, "pm_grid_reclass.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["captured_as", "events", "stated_usd", "true_usd_at_1.88"])
    for k, (n, v) in sorted(gr.items(), key=lambda z: -z[1][1]):
        w.writerow([k, n, round(v), round(v / 1.88)])
print("wrote", sorted(os.listdir(OUT)), file=sys.stderr)
