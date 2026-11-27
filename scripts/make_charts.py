#!/usr/bin/env python3
"""Pure-stdlib SVG charts into data/ (from publish CSVs in data/)."""
import os, csv, collections
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
def rd(f):
    with open(os.path.join(D, f)) as fh: return list(csv.DictReader(fh))
def svg(name, w, h, body, title):
    open(os.path.join(D, name), "w").write(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Helvetica,Arial" font-size="12">'
        f'<rect width="{w}" height="{h}" fill="white"/><text x="14" y="20" font-size="15" font-weight="bold">{title}</text>{body}</svg>')

# 1 weekly lifetime
rows = rd("weekly_venue_category.csv")
wk = collections.defaultdict(lambda: [0.0, 0.0])
for r in rows:
    k = r["week"]; i = 0 if r["venue"] == "kalshi" else 1
    wk[k][i] += float(r["usd"])
ws = sorted(wk); W, H = 940, 340; PL, PB = 60, 290
mx = max(max(v) for v in wk.values()) or 1
def pt(i, v): return 60 + i*(W-90)/max(len(ws)-1,1), PB - v*(PB-50)/mx
for ci, col, lab in ((0,"#3b6fb6","Kalshi"),(1,"#c94f4f","Polymarket")):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x,y in (pt(i, wk[w][ci]) for i,w in enumerate(ws)))
    body_pts = pts
    svg_done = None
    d = "M " + " L ".join(pts.split()) 
    s = s if False else ""
    s += f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/>'
gx = ""
for i in range(0, len(ws), max(len(ws)//10,1)):
    gx += f'<text x="{pt(i,0)[0]:.0f}" y="{PB+16}" transform="rotate(-40 {pt(i,0)[0]:.0f} {PB+16})" font-size="9">{ws[i]}</text>'
gy = "".join(f'<text x="54" y="{PB - v*(PB-50)/mx+4:.0f}" text-anchor="end" font-size="9">${v/mx*mx/1e9:.0f}B</text>' for v in [mx*j/4 for j in range(5)])
import math
gy = "".join(f'<text x="54" y="{PB - (PB-50)*j/4+4:.0f}" text-anchor="end" font-size="9">${mx*j/4/1e9:.1f}B</text>' for j in range(5))
svg("chart_weekly_volume.svg", W, H, gx+gy+s+f'<text x="{W-200}" y="40" fill="#3b6fb6">— Kalshi</text><text x="{W-110}" y="40" fill="#c94f4f">— Polymarket</text>', "Weekly traded dollars, both venues (log of the boom)")

# 2 kalshi sports share per quarter
rows = rd("topic_momentum.csv")
q = collections.defaultdict(lambda: [0.0, 0.0])
for r in rows:
    if r["venue"] != "kalshi": continue
    t = q[r["quarter"]]
    v = float(r["usd"])
    if r["category"] in ("Sports", "sport"): t[0] += v
    t[1] += v
qs = sorted(k for k in q if k >= "2024")
W, H = 700, 300
def pt2(i, v): return 60 + i*(W-90)/max(len(qs)-1,1), 260 - v*220
s = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x,y in (pt2(i, q[k][0]/q[k][1] if q[k][1] else 0) for i,k in enumerate(qs)))
lab = "".join(f'<text x="{pt2(i,0)[0]:.0f}" y="285" font-size="9" text-anchor="middle">{k}</text>'
              f'<text x="{pt2(i,0)[0]:.0f}" y="{pt2(i,q[k][0]/q[k][1] if q[k][1] else 0)[1]-8:.0f}" font-size="9" text-anchor="middle">{100*q[k][0]/q[k][1]:.0f}%</text>' for i,k in enumerate(qs) if q[k][1])
svg("chart_kalshi_sports_share.svg", W, H, s+lab+f'<text x="56" y="266" text-anchor="end" font-size="9">0%</text><text x="56" y="44" text-anchor="end" font-size="9">100%</text>', "Kalshi sports share of dollars, by quarter")

# 3 top leagues
rows = rd("weekly_sport_league.csv")
lg = collections.defaultdict(lambda: [0.0, 0.0])
for r in rows:
    i = 0 if r["venue"] == "kalshi" else 1
    lg[r["league"]][i] += float(r["usd"])
top = sorted(lg.items(), key=lambda kv: -(kv[1][0]+kv[1][1]))[:15]
W = 700; H = 30 + 22*len(top)
s = ""
mx = max(sum(v) for _, v in top)
for j,(k,v) in enumerate(top):
    y = 40+22*j
    s += f'<text x="150" y="{y+12}" text-anchor="end" font-size="11">{k}</text>'
    s += f'<rect x="155" y="{y}" width="{v[0]/mx*500:.0f}" height="8" fill="#3b6fb6"/>'
    s += f'<rect x="155" y="{y+9}" width="{v[1]/mx*500:.0f}" height="8" fill="#c94f4f"/>'
svg("chart_top_leagues.svg", W, H, s+'<text x="155" y="20" font-size="10" fill="#3b6fb6">Kalshi</text><text x="220" y="20" font-size="10" fill="#c94f4f">Polymarket</text>', "Lifetime sports dollars by league")

# 4 P&L bands
try: rows = rd("taker_pnl_bands.csv")
except Exception: rows = []
sp = [r for r in rows if r["category"] == "Sports" and r["pnl_pct"] not in ("", None)]
W, H = 700, 260
s = ""
if sp:
    mx = max(abs(float(r["pnl_pct"])) for r in sp) or 10
    order = ["0-5c","5-20c","20-40c","40-60c","60-80c","80-95c","95-100c"]
    m = {r["band_paid"]: float(r["pnl_pct"]) for r in sp}
    bw = (W-120)/7
    for i,b in enumerate(order):
        v = m.get(b, 0); y0 = 140
        s += f'<rect x="{70+i*bw+8:.0f}" y="{y0 - (v>0)*min(abs(v)/mx,1)*100:.0f}" width="{bw-16:.0f}" height="{min(abs(v)/mx,1)*100:.0f}" fill="{("#b0413e" if v<0 else "#2e8b57")}"/>'
        s += f'<text x="{70+i*bw+bw/2:.0f}" y="160" font-size="9" text-anchor="middle">{b}</text>'
        s += f'<text x="{70+i*bw+bw/2:.0f}" y="{y0 - (v>0)*min(abs(v)/mx,1)*100 - 4:.0f}" font-size="9" text-anchor="middle">{v:.1f}%</text>'
svg("chart_taker_pnl_bands.svg", W, H, s, "Kalshi sports taker P&L by price paid (lifetime, gross, before fees)")
print("CHARTS_DONE")
# 5 lifespan histogram (market factory)
try: rows = rd("../ResearchToPublishTensorSoftTech/kalshi-vs-polymarket/data/kalshi_market_lifespans.csv".replace("..",""),) if False else None
except Exception: rows = None
LP = os.path.join(os.path.expanduser("~/Documents/VAULT/Vault/RW/ResearchToPublishTensorSoftTech/kalshi-vs-polymarket/data"), "kalshi_market_lifespans.csv")
if os.path.exists(LP):
    rws = list(csv.DictReader(open(LP)))
    LB={"1 day","2 days","3-4 days","5-8 days","9-16 days","17-32 days","33-93 days","94-366 days",">1 year"}
    rws = [r for r in rws if r.get("lifetime") in LB and str(r.get("markets","")).isdigit()]
    mx = max(int(r["markets"]) for r in rws) or 1
    W, H = 700, 260; s = ""; bw = (W-120)/len(rws)
    for i, r in enumerate(rws):
        v = int(r["markets"]); hh = max(2, (v/mx)**.5 * 150)
        s += f'<rect x="{70+i*bw+6:.0f}" y="{170-hh:.0f}" width="{bw-12:.0f}" height="{hh:.0f}" fill="#4b6cb7"/>'
        s += f'<text x="{70+i*bw+bw/2:.0f}" y="185" font-size="8" text-anchor="middle" transform="rotate(30 {70+i*bw+bw/2:.0f} 185)">{r["lifetime"]}</text>'
        if i == 0: s += f'<text x="{70+i*bw+bw/2:.0f}" y="{165-hh:.0f}" font-size="10" text-anchor="middle">{v:,}</text>'
    svg("chart_market_lifespans.svg", W, H, s, "Kalshi markets by lifetime (log-scaled, all 52.7M markets ever traded)")
# 6 hour-of-day curve
HR = os.path.join(D, "hourly_curve.csv")
if os.path.exists(HR):
    rws = list(csv.DictReader(open(HR)))
    W, H = 700, 240; s = ""; bw = (W-100)/24
    mx = max(float(r["usd"]) for r in rws) or 1
    for i, r in enumerate(rws):
        hh = float(r["usd"])/mx * 130
        s += f'<rect x="{60+i*bw+3:.0f}" y="{170-hh:.0f}" width="{bw-6:.0f}" height="{hh:.0f}" fill="#c94f4f"/>'
        if i % 3 == 0: s += f'<text x="{60+i*bw+bw/2:.0f}" y="185" font-size="9" text-anchor="middle">{r["hour_et"]}e</text>'
    svg("chart_hour_of_day.svg", W, H, s, "Kalshi taker dollars by hour of day (ET, lifetime to Sep-16-2026)")
# 7 family growth lines
FG = os.path.join(D, "family_growth.csv")
if os.path.exists(FG):
    rd2 = csv.DictReader(open(FG)); cols = [c for c in rd2.fieldnames if c != "month"]
    data = {c: [] for c in cols}; months = []
    for r in rd2:
        months.append(r["month"])
        for c in cols: data[c].append(float(r[c] or 0))
    W, H = 720, 300; s = ""; top = sorted(cols, key=lambda c: -sum(data[c]))[:6]
    colors = ["#3b6fb6","#c94f4f","#2e8b57","#d9a441","#8a6fb6","#666"]
    mx = max(sum(data[c]) and max(data[c]) for c in top) or 1
    for j, c in enumerate(top):
        pts = " ".join(f"{60+i*(W-110)/(len(months)-1):.0f},{230-(v/mx)**.6*180:.0f}" for i, v in enumerate(data[c]))
        s += f'<polyline points="{pts}" fill="none" stroke="{colors[j]}" stroke-width="2"/><text x="{65+j*110:.0f}" y="30" font-size="10" fill="{colors[j]}">{c}</text>'
    svg("chart_family_growth.svg", W, H, s, "Kalshi monthly dollars by market family (2026, sqrt scale)")
print("CHARTS_DONE_V2")
