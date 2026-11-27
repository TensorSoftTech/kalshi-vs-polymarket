#!/usr/bin/env python3
"""Replace truncated Kalshi days with the complete re-download from kalshi_refetch_days.py.

usage: kalshi_patch_days.py <refetch_dir> <old_market_day.tsv> <universe_kalshi_series.jsonl> <data_dir> <new_market_day.tsv>

1. Every day with all 288 windows in <refetch_dir> is replaced *whole*: its old rows are dropped from the
   per-market-day table and the re-downloaded rows are put in their place (new_market_day.tsv, sorted
   like the input, ready for growth_aggregate.py).
2. The study's summary tables in <data_dir> are patched by the difference (new - old) for those days,
   using the same series->category and ticker->league rules as the original table builder:
     monthly_totals.csv, weekly_venue_category.csv, weekly_sport_league.csv, topic_momentum.csv,
     taker_flow_monthly.csv, family_growth.csv, kalshi_top_series.csv, kalshi_fees_exact.csv,
     kalshi_lifetime.json
   Approximations, used only where the old per-day detail no longer exists:
     - old taker YES/NO split of a ticker-day = the new split of the same ticker-day;
     - old fee of a ticker-day = old $ x that quarter-category's take rate;
     - old contracts of a ticker-day = new contracts x old $ / new $.
3. Writes <data_dir>/kalshi_patched_days.csv: day, old/new $ and fills.
"""
import sys, os, json, csv, glob, subprocess, collections as C, datetime as dt

RF, OLD, SERIES, D, NEW = sys.argv[1:6]
SER = {}
for l in open(SERIES):
    s = json.loads(l); SER[s["series_ticker"].upper()] = s.get("category") or "?"
KPFX = [("NCAAF","college football"),("NCAAMB","college basketball"),("NCAAWB","wcollege basketball"),("NCAA","college"),
        ("NFL","football"),("NBA","basketball"),("WNBA","basketball"),("MLB","baseball"),("NHL","hockey"),
        ("EPL","soccer/epl"),("UCL","soccer/ucl"),("SERIEA","soccer/serie-a"),("DEUBUN","soccer/bundesliga"),
        ("LALIGA","soccer/laliga"),("FRALIG","soccer/ligue-1"),("MLS","soccer/mls"),
        ("ATP","tennis"),("WTA","tennis"),("F1","motorsport"),("NASCAR","motorsport"),("UFC","mma"),("BOXI","boxing"),
        ("GOLF","golf"),("CRICK","cricket"),("IPL","cricket"),("RUGBY","rugby"),("OLIM","olympics"),("CS2","esports"),
        ("LOL","esports"),("DOTA","esports"),("ESPORT","esports"),("TABLET","table tennis"),("BADMINT","badminton"),
        ("KXNASCAR","motorsport")]
def category(tk):   # same rule as make_study_tables.kalshi_series
    key = tk.split("-")[0].upper()
    while key and key not in SER: key = key[:-1]
    return SER.get(key, "?")
def league(tk):
    u = tk.upper()
    for k, v in KPFX:
        if k in u: return v
    return "other-sport"
def keys(day):
    d = dt.date.fromisoformat(day); y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}", day[:7], f"{d.year}Q{(d.month-1)//3+1}", f"{d.year}-Q{(d.month-1)//3+1}"

# 1. load the re-download, complete days only
new = {}; days = []
for dd in sorted(glob.glob(os.path.join(RF, "20*"))):
    day = os.path.basename(dd); fs = glob.glob(os.path.join(dd, "*.json"))
    if len(fs) != 288:
        print(f"skip {day}: {len(fs)}/288 windows", file=sys.stderr); continue
    days.append(day)
    for f in fs:
        for tk, v in json.load(open(f)).items():
            a = new.setdefault((tk, day), [0, 0.0, 0.0, 0.0, 0.0])
            for i in range(5): a[i] += v[i]
DAYS = set(days)
print(f"patching {len(days)} days, {len(new):,} ticker-days", file=sys.stderr)

old = {}
tmp = NEW + ".unsorted"
with open(OLD) as fi, open(tmp, "w") as fo:
    for line in fi:
        t, day, usd, fills = line.rstrip("\n").split("\t")
        if day in DAYS:
            old[(t, day)] = (float(usd), int(fills)); continue
        fo.write(line)
    for (t, day), v in new.items():
        fo.write(f"{t}\t{day}\t{v[2] + v[3]:.2f}\t{v[0]}\n")
subprocess.run(["sort", "-t", "\t", "-k1,1", "-k2,2", "-S", "8G", "-T", os.path.dirname(os.path.abspath(NEW)),
                "-o", NEW, tmp], check=True, env={**os.environ, "LC_ALL": "C"})
os.remove(tmp)

# 2. deltas per ticker-day
fee_tab = {(r["quarter"], r["category"]): r for r in csv.DictReader(open(os.path.join(D, "kalshi_fees_exact.csv")))}
def rate(q, cat):
    r = fee_tab.get((q, cat))
    return float(r["fee_usd"]) / float(r["notional_usd"]) if r and float(r["notional_usd"]) else 0.0
dM = C.defaultdict(lambda: [0.0, 0]); dW = C.defaultdict(lambda: [0.0, 0]); dL = C.defaultdict(lambda: [0.0, 0])
dQ = C.defaultdict(float); dF = C.defaultdict(lambda: [0.0, 0.0]); dS = C.defaultdict(float)
dFee = C.defaultdict(lambda: [0.0, 0.0]); dayrep = C.defaultdict(lambda: [0.0, 0.0, 0, 0])
tot = {"usd": 0.0, "fills": 0, "fee": 0.0, "contracts": 0.0}
for k in set(new) | set(old):
    t, day = k
    n = new.get(k, [0, 0.0, 0.0, 0.0, 0.0]); ou, of = old.get(k, (0.0, 0))
    nu = n[2] + n[3]; du = nu - ou; df = n[0] - of
    cat = category(t); wk, mo, q, qd = keys(day)
    dM[mo][0] += du; dM[mo][1] += df
    dW[(wk, cat)][0] += du; dW[(wk, cat)][1] += df
    if cat == "Sports":
        lg = league(t); dL[(wk, lg)][0] += du; dL[(wk, lg)][1] += df
    dQ[(q, cat)] += du
    ys = n[2] / nu if nu else 0.5
    dF[(mo, cat)][0] += du * ys; dF[(mo, cat)][1] += du * (1 - ys)
    dS[t.split("-")[0]] += du
    dfee = n[4] - ou * rate(qd, cat)
    dFee[(qd, cat)][0] += dfee; dFee[(qd, cat)][1] += du
    tot["usd"] += du; tot["fills"] += df; tot["fee"] += dfee
    tot["contracts"] += n[1] - (n[1] * ou / nu if nu else 0.0)
    r = dayrep[day]; r[0] += ou; r[1] += nu; r[2] += of; r[3] += n[0]

# 3. patch the tables
def patch(fname, keycols, valcols, delta, venue=True):
    p = os.path.join(D, fname); rows = list(csv.DictReader(open(p))); hdr = list(rows[0].keys())
    idx = {}
    for r in rows:
        if venue and r.get("venue", "kalshi") != "kalshi": continue
        idx[tuple(r[c] for c in keycols)] = r
    for k, v in delta.items():
        k = k if isinstance(k, tuple) else (k,)
        r = idx.get(k)
        if r is None:
            r = {h: "0" for h in hdr}; r.update(dict(zip(keycols, k)))
            if "venue" in hdr: r["venue"] = "kalshi"
            rows.append(r); idx[k] = r
        vv = v if isinstance(v, (list, tuple)) else [v]
        for c, x in zip(valcols, vv):
            r[c] = str(round(float(r[c] or 0) + x))
    with open(p, "w", newline="") as o:
        w = csv.DictWriter(o, hdr); w.writeheader(); w.writerows(rows)

patch("monthly_totals.csv", ["month"], ["usd", "fills"], dM)
patch("weekly_venue_category.csv", ["week", "category"], ["usd", "fills"], dW)
patch("weekly_sport_league.csv", ["week", "league"], ["usd", "fills"], dL)
patch("topic_momentum.csv", ["quarter", "category"], ["usd"], dQ)
patch("taker_flow_monthly.csv", ["month", "category"], ["usd_on_yes_side", "usd_on_no_side"], dF)
p = os.path.join(D, "family_growth.csv"); rows = list(csv.DictReader(open(p))); hdr = list(rows[0].keys())
by = {r["month"]: r for r in rows}
for (mo, cat), v in dF.items():
    r = by.get(mo)
    if r is None or cat not in hdr: continue
    r[cat] = str(round(float(r[cat] or 0) + v[0] + v[1]))
with open(p, "w", newline="") as o:
    w = csv.DictWriter(o, hdr); w.writeheader(); w.writerows(rows)
p = os.path.join(D, "kalshi_top_series.csv")
ser = {r["series_prefix"]: float(r["usd"]) for r in csv.DictReader(open(p))}
full = C.defaultdict(float)
with open(NEW) as fh:          # lifetime $ per series from the patched table, then keep the top 500
    for line in fh:
        t, _, usd, _ = line.split("\t"); full[t.split("-")[0]] += float(usd)
with open(p, "w", newline="") as o:
    w = csv.writer(o); w.writerow(["series_prefix", "usd"])
    for s, u in sorted(full.items(), key=lambda x: -x[1])[:500]: w.writerow([s, round(u)])
p = os.path.join(D, "kalshi_fees_exact.csv"); rows = list(csv.DictReader(open(p)))
for r in rows:
    d_ = dFee.pop((r["quarter"], r["category"]), None)
    if d_:
        r["fee_usd"] = str(round(float(r["fee_usd"]) + d_[0])); r["notional_usd"] = str(round(float(r["notional_usd"]) + d_[1]))
        r["take_pct"] = f"{100 * float(r['fee_usd']) / float(r['notional_usd']):.2f}" if float(r["notional_usd"]) else ""
for (q, cat), d_ in dFee.items():
    rows.append({"quarter": q, "category": cat, "fee_usd": str(round(d_[0])), "notional_usd": str(round(d_[1])), "take_pct": ""})
with open(p, "w", newline="") as o:
    w = csv.DictWriter(o, ["quarter", "category", "fee_usd", "notional_usd", "take_pct"]); w.writeheader(); w.writerows(rows)
p = os.path.join(D, "kalshi_lifetime.json"); J = json.load(open(p))
J["tape_baseline_unique_fills"] = int(J["tape_baseline_unique_fills"] + tot["fills"])
J["tape_baseline_notional_usd"] = round(J["tape_baseline_notional_usd"] + tot["usd"])
J["fees_usd"] = round(J["fees_usd"] + tot["fee"]); J["contracts"] = round(J["contracts"] + tot["contracts"])
J["patched_days"] = days
J["patch_note"] = ("Days in patched_days were truncated in the original download (1,500-page window cap, corrupt "
                   "shards) and were re-downloaded whole (scripts/kalshi_refetch_days.py, kalshi_patch_days.py).")
json.dump(J, open(p, "w"), indent=1)
with open(os.path.join(D, "kalshi_patched_days.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["day", "old_usd", "new_usd", "old_fills", "new_fills"])
    for day in sorted(dayrep):
        r = dayrep[day]; w.writerow([day, round(r[0]), round(r[1]), r[2], r[3]])
print(f"added ${tot['usd']/1e9:.2f}B, {tot['fills']:,} fills, fees ${tot['fee']/1e6:.1f}M", file=sys.stderr)
