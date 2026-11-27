#!/usr/bin/env python3
"""v6 SEGMENTS: league-level head-to-head (both venues), crypto-grid duel,
category momentum rebuilt from wave-2, and 'other' residue census."""
import json, gzip, re, collections, csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pm_classify import is_grid  # -more-markets sports bundles are NOT grids
VH=os.path.expanduser("~/Documents/VAULT/Vault/RW/data/sports-betting/volume-history/")
PUB=os.path.expanduser("~/Documents/VAULT/Vault/RW/ResearchToPublishTensorSoftTech/kalshi-vs-polymarket/data/")
DD,GD=3.17,1.88
CUT="2026-09-16"  # Kalshi tape ends here; Polymarket events ending later are left out so both columns cover the same window
LEAGUES=[  # (name, pm-slug regex, kalshi-series-prefix regex)
 ("NBA",        r"\bnba\b|nba-",                 r"^KX(NBA|BKN|NBD|NBASERIES)"),
 ("NFL",        r"\bnfl\b|nfl-|super[ -]?bowl|superbowl", r"^KX(NFL|PROBOWL|NFLE?MVP|NSB)"),
 ("MLB",        r"\bmlb\b|world-series",         r"^KX(MLB|WS|NLCS|ALCS)"),
 ("NHL",        r"\bnhl\b|stanley",              r"^KX(NHL|SC)"),
 ("EPL",        r"epl-|premier-league",          r"^KX(EPL|PL|MCFC|LIVFC|ARSENAL|EPLGAM)"),
 ("Champions League", r"ucl-|champions-league",  r"^KX(UCL)"),
 ("La Liga",    r"la-liga|laliga",               r"^KX(LALIGA)"),
 ("Serie A",    r"serie-a",                      r"^KX(SERIA)"),
 ("Bundesliga", r"bundesliga",                   r"^KX(BUNDES)"),
 ("Ligue 1",    r"ligue-?1|lig1",                r"^KX(LIGUE1)"),
 ("Soccer other", r"\bfifwc|world-cup|copa|europa-league|uel\b|\bvs\b.*\b(soccer|football)|mls-", r"^KX(MLS|FIFWC|WC|COPA|UEL)"),
 ("Tennis",     r"\batp|\bwta|\bitf|tennis|wimbledon|roland|australian-open|french-open|us-open-tennis", r"^KX(ATP|WTA|ITF|TENNIS|USOPEN)"),
 ("Golf",       r"\bgolf|the-?masters|pga|the-open|ryder", r"^KX(GOLF|MASTERS|PGA)"),
 ("F1/Motorsport", r"\bf1\b|formula-1|grand-prix|monaco-gp|nascar|indy", r"^KX(F1|GP|MONACOGP|NASCAR|INDY)"),
 ("UFC/MMA",    r"\bufc\b|mma\b|boxing|\bnox\b", r"^KX(UFC|BOX|MMA|NOX)"),
 ("Cricket",    r"cricket|\bipl\b|t20|ashes",    r"^KX(CRICKET|IPL)"),
 ("Esports",    r"esports|cs2|counter-strike|valorant|\blol\b|league-of-legends|dota", r"^KX(ESPORTS|CS|LOL|VALORANT|DOTA)"),
 ("NCAA/College", r"ncaa|college",               r"^KX(NCAA|CBB|MBB)"),
 ("Other sports", r"sport|\bsuper-bowl|\bsuper bowl|knockout|derby|\bcup\b", r""),
]
def pm_league(slug):
    s=" "+(slug or "").lower()+" "
    for name,rx,_ in LEAGUES:
        if name!="Other sports" and re.search(rx,s): return name
    for name,rx,_ in LEAGUES:
        if name=="Other sports" and re.search(rx,s): return name
    return None
def k_league(pref):
    for name,_,rx in LEAGUES:
        if rx and re.search(rx,pref): return name
    return None
# Kalshi side
k_usd=collections.defaultdict(float); kunmapped=0.0
for r in csv.DictReader(open(PUB+"kalshi_top_series.csv")):
    u=float(r["usd"]); L=k_league(r["series_prefix"].upper())
    if L: k_usd[L]+=u
    else: kunmapped+=u
print(f"Kalshi lifetime by league (top-series coverage; ${kunmapped/1e9:.1f}B not league-mapped):")
# PM side
p_usd=collections.defaultdict(float); p_ev=collections.Counter(); p26=collections.defaultdict(float)
k26=collections.defaultdict(float)
other=collections.defaultdict(float)
grid_pm=0.0
for l in gzip.open(VH+"raw/pm_events_merged.jsonl.gz","rt"):
    d=json.loads(l); s=(d.get("slug") or "").lower()
    if (d.get("end") or "")[:10]>CUT: continue
    true=d["vol"]/(GD if is_grid(s) else DD)
    mo=(d.get("end") or "")[:7]
    if is_grid(s): grid_pm+=true; continue
    L=pm_league(s)
    if L:
        p_usd[L]+=true; p_ev[L]+=1
        if "2026-01"<=mo: p26[L]+=true
    elif re.search(r"nba|nfl|mlb|nhl|epl|liga|tennis|golf|f1|ufc|boxing|cricket|esports|cup|champion|winner|olympic|vs", s):
        p_usd["Other sports"]+=true; p_ev["Other sports"]+=1
    else: other[d.get("slug","?")]+=true
# grid duel (grid_pm summed above, same window)
grid_k=sum(u for pref,u in [(r["series_prefix"].upper(),float(r["usd"])) for r in csv.DictReader(open(PUB+"kalshi_top_series.csv"))] if re.search(r"BTC|ETH|SOL|XRP|COIN|CRYPTO",pref) and re.search(r"15M|5M|1H|HOURLY|DAILY|PRICE|ABOVE|BELOW",pref))
with open(PUB+"segments_league_h2h.csv","w") as o:
    o.write("league,kalshi_usd,pm_usd,pm_events,ratio_pm_x_kalshi\n")
    for name,_,_ in LEAGUES+[("CRYPTO GRIDS","",""),("All other/unmapped","","")]:
        if name=="CRYPTO GRIDS": K,g=grid_k,grid_pm
        elif name=="All other/unmapped": K,g=kunmapped-grid_k,sum(other.values())  # grid series are counted in their own row
        else: K,g=k_usd.get(name,0),p_usd.get(name,0)
        if K or g: o.write(f"\"{name}\",{K:.0f},{g:.0f},{p_ev.get(name,0)},{(g/K if K else float('nan')):.2f}\n")
        print(f"{name:18s} K ${K/1e9:6.2f}B  PM ${g/1e9:6.2f}B  ({len(p_ev) and ''})")
# other census
with open(PUB+"pm_other_top_slugs.csv","w") as o:
    o.write("slug,true_usd\n")
    for s,v in sorted(other.items(),key=lambda x:-x[1])[:200]: o.write(f"\"{s}\",{v:.0f}\n")
print(f"\nPM 'other' census: {len(other):,} slugs, ${sum(other.values())/1e9:.1f}B — top in pm_other_top_slugs.csv")
