#!/usr/bin/env python3
"""v6b SUB-SEGMENT ATLAS: drill Financials/Companies/Economics/Exotics on Kalshi via
official series category+title; mirror sub-families on PM via deep slug rules."""
import json, gzip, re, csv, collections, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pm_classify import is_grid  # -more-markets sports bundles are NOT grids
VH=os.path.expanduser("~/Documents/VAULT/Vault/RW/data/sports-betting/volume-history/")
PUB=os.path.expanduser("~/Documents/VAULT/Vault/RW/ResearchToPublishTensorSoftTech/kalshi-vs-polymarket/data/")
meta={}
for l in open(VH+"raw/universe_kalshi_series.jsonl"):
    s=json.loads(l); pre=s["series_ticker"].split("-")[0].upper()
    meta[pre]=(s.get("category") or "?", s.get("title") or "")
rows=[(r["series_prefix"].upper(),float(r["usd"])) for r in csv.DictReader(open(PUB+"kalshi_top_series.csv"))]
def ksub(pref,title):
    t=title.lower(); p=pref.lower()
    if re.search(r"fed|interest.?rate|fomc",t+p): return "Finance/Fed-rates"
    if re.search(r"cpi|inflation|payroll|gdp|unemployment|economy",t+p): return "Economics indicators"
    if re.search(r"bitcoin|btc|ethereum|\beth\b|solana|xrp|doge",t): 
        return "Crypto price (non-grid)" if not re.search(r"15m|5m|hour|daily|1d|weekly",p) else "Crypto grids"
    if re.search(r"stock|shares|equit|s&p|sp500|nasdaq|dow|spy|qqq|\bprice of\b",t+p): return "Equities & indices"
    if re.search(r"oil|gas|gold|silver|commodit|opec|barrel",t+p): return "Commodities"
    if re.search(r"eur|gbp|usd|yen|currency|\bfx\b",t+p) and "crypto" not in t: return "FX"
    return None
kc=collections.defaultdict(float); hero=[]
for pre,u in rows:
    cat,title=meta.get(pre,("?",""))
    if cat=="Companies": sub="Single stocks (Companies)"
    elif cat=="Crypto": sub="Crypto grids" if re.search(r"15M|5M|1H|HOURLY|DAILY|PRICE",(pre+title).upper()) else "Crypto price (non-grid)"
    elif cat=="Financials": sub=ksub(pre,title) or "Finance other"
    elif cat=="Economics": sub=ksub(pre,title) or "Economics indicators"
    elif cat=="Exotics": sub="Exotics/props"
    elif cat=="Mentions": sub="Mention markets (prop)"
    elif cat in("Elections","Politics"): sub="US elections & politics"
    elif cat in("Climate and Weather",): sub="Weather"
    elif cat in ("Entertainment","Science and Technology","Culture","Education","Health","Transportation","World","Commodities"): sub=cat
    else: sub=None
    if sub: kc[sub]+=u
    hero.append((u,pre,cat,title))
print("kalshi sub $ (top-500 series):", {k:f"${v/1e9:.2f}B" for k,v in sorted(kc.items(),key=lambda x:-x[1])})
# PM sub rules over non-grid events
DD,GD=3.17,1.88
CUT="2026-09-16"  # same window as the Kalshi tape
def pmsub(s):
    if re.search(r"fed-decision|fed-interest|fomc|rate-hike|rate-cut",s): return "Finance/Fed-rates"
    if re.search(r"cpi|inflation|gdp|payroll|unemployment",s): return "Economics indicators"
    if re.search(r"strike|ceasefire|military|sanctions|nuclear|normaliz|recogni|hezbollah|iran|ukraine|russia|israel|nato|hostage|border",s): return "Geopolitics"
    if re.search(r"election|president|prime-minist|senate|congress|mayor|governor|midterm|parliament|nominee",s):
        return "US elections & politics" if re.search(r"u\.s\.|us-|american|trump|biden|harris|congress|senate|presidential-election\b|mayor|governor",s) and not re.search(r"brazil|romania|korea|ireland|india|france|germany|mexico|canada|uk\b|poland|hungary|argentina|turkey|egypt|nigeria|colombia|peru|ecuador|denmark|spain|italy|pakistan|israel",s) else "World elections"
    if re.search(r"stock|nvidia|nvda|tesla|apple|microsoft|meta\b|amazon|googl|sp500|s-p-500|nasdaq|dow-jones|\bspy\b|shares",s): return "Equities & indices"
    if re.search(r"crude|oil|gold|silver|commodit|opec",s): return "Commodities"
    if re.search(r"bitcoin|btc|ethereum|solana|crypto|doge|token|stablecoin",s): return "Crypto price (non-grid)"
    if re.search(r"in-game-trading|in-game",s): return "Sports in-game"
    if re.search(r"temperature|weather|snow|rain|hurricane|heat|degrees",s): return "Weather"
    if re.search(r"oscar|grammy|movie|box-office|album|song|spotify|tiktok|netflix|stranger|celeb|eurovision|trailer|gta",s): return "Pop culture"
    return None
pc=collections.defaultdict(float); pev=collections.Counter(); tops=collections.defaultdict(dict)
for l in gzip.open(VH+"raw/pm_events_merged.jsonl.gz","rt"):
    d=json.loads(l); s=(d.get("slug") or "").lower()
    if (d.get("end") or "")[:10]>CUT: continue
    if is_grid(s): pc["Crypto grids"]+=d["vol"]/GD; pev["Crypto grids"]+=1; continue
    f=pmsub(s)
    if f:
        pc[f]+=d["vol"]/DD; pev[f]+=1; tops[f][d.get("slug","?")]=tops[f].get(d.get("slug","?"),0)+d["vol"]/DD
with open(PUB+"segments_sub_h2h.csv","w") as o:
    o.write("subsegment,kalshi_top500_usd,pm_true_usd,pm_events\n")
    for k in sorted(set(list(pc)+list(kc))):
        o.write(f"\"{k}\",{kc.get(k,0):.0f},{pc.get(k,0):.0f},{pev.get(k,0)}\n")
    print("\nSUB-SEGMENT ATLAS:")
    for k in sorted(set(list(pc)+list(kc)),key=lambda x:-(pc.get(x,0)+kc.get(x,0))):
        print(f"  {k:26s} K ${kc.get(k,0)/1e9:6.2f}B   PM ${pc.get(k,0)/1e9:6.2f}B ({pev.get(k,0):,} ev)")
with open(PUB+"segments_sub_topitems.csv","w") as o:
    o.write("subsegment,item,side,true_usd\n")
    for f,sl in tops.items():
        for s_,v in sorted(sl.items(),key=lambda x:-x[1])[:8]: o.write(f"\"{f}\",\"{s_}\",pm,{v:.0f}\n")
    for u,pre,cat,title in sorted(hero,key=lambda x:-x[0])[:12]:
        if cat in("Financials","Economics","Companies"): o.write(f"\"{cat}\",\"{pre} ({title})\",kalshi,{u:.0f}\n")
print("wrote segments_sub_h2h.csv, segments_sub_topitems.csv")
