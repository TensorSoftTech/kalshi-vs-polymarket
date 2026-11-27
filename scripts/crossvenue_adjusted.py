#!/usr/bin/env python3
"""Adjusted same-game comparison used in study.md section 12.

usage: crossvenue_adjusted.py <data_dir>

Reads <data_dir>/crossvenue_same_game.csv (2,408 paired NBA prices, 1,211 games) and adds the adjusted
figures to <data_dir>/crossvenue_summary.json:
  - drop games with only one team priced;
  - drop games where either venue's two prices sum outside [0.90, 1.10];
  - scale Kalshi's two prices to sum to 1 (Polymarket prices are used as they are);
  - Brier score per venue, median and mean absolute gap on what is left.
"""
import sys, os, csv, json, statistics as st, collections as C

D = sys.argv[1]
TOL = 0.10
games = C.defaultdict(list)
for r in csv.DictReader(open(os.path.join(D, "crossvenue_same_game.csv"))):
    games[(r["date"], r["game"])].append(r)
one_sided = broken = 0
bk, bp, gap = [], [], []
for rows in games.values():
    if len(rows) != 2:
        one_sided += 1; continue
    sk = sum(float(r["kalshi_price"]) for r in rows); sp = sum(float(r["pm_price"]) for r in rows)
    if abs(sk - 1) > TOL or abs(sp - 1) > TOL:
        broken += 1; continue
    for r in rows:
        k = float(r["kalshi_price"]) / sk; p = float(r["pm_price"]); w = int(r["won"])
        bk.append((k - w) ** 2); bp.append((p - w) ** 2); gap.append(abs(k - p))
p = os.path.join(D, "crossvenue_summary.json"); J = json.load(open(p))
J["adjusted"] = {
    "rule": f"drop one-sided games and games where either venue's pair sums outside 1±{TOL}; Kalshi pair scaled to sum to 1",
    "games_total": len(games), "games_dropped_one_sided": one_sided, "games_dropped_pair_sum": broken,
    "prices_used": len(bk), "brier_kalshi": round(st.mean(bk), 5), "brier_pm": round(st.mean(bp), 5),
    "median_abs_gap": round(st.median(gap), 4), "mean_abs_gap": round(st.mean(gap), 4),
}
J["median_abs_gap"] = round(st.median(abs(float(r["gap_k_minus_pm"])) for g in games.values() for r in g), 4)
json.dump(J, open(p, "w"), indent=1)
print(json.dumps(J["adjusted"], indent=1))
