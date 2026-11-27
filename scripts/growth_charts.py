#!/usr/bin/env python3
"""Charts for the growth study, drawn from the published tables only.

usage: growth_charts.py <data_dir>     (writes <data_dir>/charts/g1-g5 *.svg)
"""
import sys, os, csv, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

D = sys.argv[1]; OUT = os.path.join(D, "charts"); os.makedirs(OUT, exist_ok=True)
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID, SURF, GAP = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb", "#ecebe7"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.facecolor": SURF, "figure.facecolor": SURF, "svg.fonttype": "none"})
rd = lambda f: list(csv.DictReader(open(os.path.join(D, f))))
day = lambda s: dt.date.fromisoformat(s if len(s) == 10 else s + "-15")


def style(ax, ylabel=None):
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.tick_params(length=0)
    if ylabel: ax.set_ylabel(ylabel)


def shade(ax, a, b, text, y):
    ax.axvspan(day(a), day(b), color=GAP, lw=0, zorder=0)
    ax.text(day(a), y, text, color=INK2, fontsize=8, va="top")


def save(fig, name):
    fig.tight_layout(); fig.savefig(os.path.join(OUT, name)); plt.close(fig)


# g1: monthly money, both venues, 2024 -> Sep 2026
m = [r for r in rd("pm_monthly_true.csv") if "2024-01" <= r["month"] <= "2026-09"]
x = [day(r["month"]) for r in m]
fig, ax = plt.subplots(figsize=(8, 4.2))
k = [float(r["kalshi_usd"]) / 1e9 for r in m]; p = [float(r["pm_true_usd_est"]) / 1e9 for r in m]
ax.plot(x[:-1], k[:-1], color=BLUE, lw=2); ax.plot(x[-2:], k[-2:], color=BLUE, lw=2, ls=(0, (2, 2)))
ax.plot(x, p, color=ORANGE, lw=2)
ax.text(day("2026-01-20"), 4.9, "Kalshi", color=INK, fontsize=10, ha="right")
ax.text(x[-1], k[-1] - 1.2, "Sep: 1–16\nonly", color=INK2, fontsize=8, ha="center")
ax.text(x[-1], p[-1] + 0.9, "Polymarket\n(estimate)", color=INK, fontsize=10, ha="center")
ax.annotate("US election", (day("2024-11"), 2.07), (day("2024-04"), 3.3), color=INK2, fontsize=8,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
ax.annotate("Kalshi sports launch", (day("2025-09"), 1.39), (day("2025-02"), 4.6), color=INK2, fontsize=8,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
ax.annotate("World Cup", (day("2026-07"), 13.04), (day("2026-01"), 12.6), color=INK2, fontsize=8,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
ax.annotate("Polymarket data gap", (day("2026-03"), 1.25), (day("2026-04-10"), 0.35), color=INK2, fontsize=8,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
ax.set_ylim(0, 14.5); ax.set_xlim(day("2024-01"), day("2026-10-20")); style(ax, "Money traded per month ($ billion)")
ax.xaxis.set_major_locator(mdates.MonthLocator([1, 7])); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
ax.set_title("Money traded per month", loc="left", color=INK, fontsize=12)
save(fig, "g1_monthly_money.svg")

# g2: Kalshi markets traded per month and $ per non-parlay market (two panels, one axis each)
km = [r for r in rd("growth/kalshi_monthly_markets.csv") if "2024-01" <= r["month"] <= "2026-08"]
x = [day(r["month"]) for r in km]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.8))
par = [int(r["parlay_markets"]) for r in km]; oth = [int(r["other_markets"]) for r in km]
a1.plot(x, oth, color=BLUE, lw=2); a1.plot([xx for xx, v in zip(x, par) if v], [v for v in par if v], color=ORANGE, lw=2)
a1.set_yscale("log"); style(a1, "Markets traded in the month (log scale)")
a1.text(day("2025-03"), 9e4, "Single markets", ha="center", fontsize=9, color=INK)
a1.text(day("2025-12"), 4e6, "Parlays", ha="right", fontsize=9, color=INK)
a1.set_title("Markets traded per month", loc="left", color=INK, fontsize=11)
a1.xaxis.set_major_locator(mdates.YearLocator()); a1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
x2 = [xx for xx, r in zip(x, km) if r["month"] >= "2025-01"]
per = [float(r["other_usd"]) / int(r["other_markets"]) / 1e3 for r in km if r["month"] >= "2025-01"]
a2.plot(x2, per, color=BLUE, lw=2); style(a2, "$ thousand per market")
a2.set_ylim(0, 42)
a2.set_title("Money per single market, per month", loc="left", color=INK, fontsize=11)
a2.annotate(f"${per[8]:.0f}K", (x2[8], per[8]), (x2[8] + dt.timedelta(40), per[8] + 1), fontsize=9, color=INK)
a2.annotate(f"${per[-1]:.0f}K", (x2[-1], per[-1]), (x2[-1] - dt.timedelta(30), per[-1] - 7), fontsize=9, color=INK)
a2.xaxis.set_major_locator(mdates.MonthLocator([1, 5, 9])); a2.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
save(fig, "g2_kalshi_markets.svg")

# g3: launch cohorts, share of each year's money
co = rd("growth/kalshi_launch_cohorts.csv")
years = ["2024", "2025", "2026"]
def share(y, test): return 100 * sum(float(r["share_of_year"]) for r in co if r["year"] == y and test(r["series_launch_year"], y))
same = [share(y, lambda l, y: l == y) for y in years]
prev = [share(y, lambda l, y: int(l) == int(y) - 1) for y in years]
older = [share(y, lambda l, y: int(l) < int(y) - 1) for y in years]
later = [share(y, lambda l, y: int(l) > int(y)) for y in years]
older = [o + l for o, l in zip(older, later)]
fig, ax = plt.subplots(figsize=(7, 3.2))
yy = range(len(years))
ax.barh(yy, same, color=BLUE, height=0.55, edgecolor=SURF, lw=2, label="Products that took off that year")
ax.barh(yy, prev, left=same, color=ORANGE, height=0.55, edgecolor=SURF, lw=2, label="…the year before")
ax.barh(yy, older, left=[a + b for a, b in zip(same, prev)], color=AQUA, height=0.55, edgecolor=SURF, lw=2, label="…earlier")
for i in yy:
    ax.text(same[i] / 2, i, f"{same[i]:.0f}%", color="white", ha="center", va="center", fontsize=9)
    if prev[i] > 8: ax.text(same[i] + prev[i] / 2, i, f"{prev[i]:.0f}%", color="white", ha="center", va="center", fontsize=9)
ax.set_yticks(list(yy), [f"{y}{' (to Sep 16)' if y == '2026' else ''}" for y in years]); ax.invert_yaxis()
ax.set_xlim(0, 100); ax.set_xlabel("Share of Kalshi's money traded that year (%)")
for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
ax.tick_params(length=0)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=3, frameon=False, fontsize=8)
ax.set_title("Where each year's Kalshi money came from", loc="left", color=INK, fontsize=12)
save(fig, "g3_launch_cohorts.svg")

# g4: fee tests, weekly
ft = [r for r in rd("growth/fee_tests_weekly.csv") if "2025-11-03" <= r["week"] <= "2026-08-24"]
x = [day(r["week"]) for r in ft]
n5 = sum(r["week"] <= "2026-05-25" for r in ft)  # after May Kalshi crypto (to ~$0.9B/week) would flatten the fee-test period
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.9))
c15 = [float(r["pm_crypto_15m"]) / 1.88 / 1e6 for r in ft]; c5 = [float(r["pm_crypto_5m"]) / 1.88 / 1e6 for r in ft]
kc = [(float(r["kalshi_crypto_15m"]) + float(r["kalshi_crypto_other"])) / 1e6 for r in ft]
a1.plot(x[:n5], c15[:n5], color=ORANGE, lw=2); a1.plot(x[:n5], c5[:n5], color=AQUA, lw=2); a1.plot(x[:n5], kc[:n5], color=BLUE, lw=2)
a1.text(day("2025-12-01"), 135, "Polymarket\n15-minute", fontsize=8, color=INK)
a1.text(day("2026-04-27"), 75, "Polymarket\n5-minute", fontsize=8, color=INK)
a1.text(day("2026-04-20"), 205, "Kalshi, all crypto", fontsize=8, color=INK, ha="center")
for d_, lab in [("2026-01-05", "fees on 15-min"), ("2026-02-12", "5-min launch")]:
    a1.axvline(day(d_), color=INK2, lw=0.8, ls=":"); a1.text(day(d_), 255, " " + lab, fontsize=7, color=INK2, rotation=90, va="top")
shade(a1, "2026-03-02", "2026-03-26", " data\n gap", 255)
style(a1, "$ million per week (estimate)"); a1.set_ylim(0, 260)
a1.set_title("Short crypto markets", loc="left", color=INK, fontsize=11)
a1.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
xs = [xx for xx, r in zip(x, ft) if float(r["kalshi_sports_ex_worldcup"]) > 4e8]
rs = [float(r["pm_sports_games_ex_worldcup"]) / float(r["kalshi_sports_ex_worldcup"]) for r in ft if float(r["kalshi_sports_ex_worldcup"]) > 4e8]
a2.plot(xs, rs, color=INK, lw=2, marker="o", ms=4)
for d_, lab in [("2026-03-30", "sports fees"), ("2026-07-10", "sports rate raised")]:
    a2.axvline(day(d_), color=INK2, lw=0.8, ls=":"); a2.text(day(d_), 1.0, " " + lab, fontsize=7, color=INK2, rotation=90, va="top")
shade(a2, "2026-03-02", "2026-03-26", " data\n gap", 0.98)
style(a2, "Polymarket ÷ Kalshi (stated volume)"); a2.set_ylim(0, 1.0)
a2.set_title("Single-game sports, World Cup excluded", loc="left", color=INK, fontsize=11)
a2.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
save(fig, "g4_fee_tests.svg")
# g5: Kalshi's mix of categories by year (100% bars, from topic_momentum.csv)
GROUPS = [("Sports", {"Sports"}, BLUE), ("Crypto", {"Crypto"}, ORANGE), ("Parlays and exotics", {"Exotics"}, AQUA),
          ("Elections and politics", {"Elections", "Politics", "World"}, "#eda100"),
          ("Economics and finance", {"Economics", "Financials", "Companies", "Commodities"}, "#e87ba4"),
          ("Weather", {"Climate and Weather"}, "#008300")]
OTHER = "#bdbcb6"
tm = [r for r in rd("topic_momentum.csv") if r["venue"] == "kalshi"]
yrs = ["2021", "2022", "2023", "2024", "2025", "2026"]
tot = {y: sum(float(r["usd"]) for r in tm if r["quarter"][:4] == y) for y in yrs}
sh = {g: [100 * sum(float(r["usd"]) for r in tm if r["quarter"][:4] == y and r["category"] in cats) / tot[y] for y in yrs]
      for g, cats, _ in GROUPS}
sh["Other"] = [100 - sum(sh[g][i] for g, _, _ in GROUPS) for i in range(len(yrs))]
fig, ax = plt.subplots(figsize=(8, 3.9))
left = [0.0] * len(yrs)
for g, col in [(g, c) for g, _, c in GROUPS] + [("Other", OTHER)]:
    v = sh[g]
    ax.barh(range(len(yrs)), v, left=left, color=col, height=0.6, edgecolor=SURF, lw=2, label=g)
    for i, x in enumerate(v):
        if x >= 9:
            ax.text(left[i] + x / 2, i, f"{x:.0f}%", ha="center", va="center", fontsize=8,
                    color="white" if col in (BLUE, ORANGE, "#008300") else INK)
    left = [a + b for a, b in zip(left, v)]
ax.set_yticks(range(len(yrs)), [y + (" (to Sep 16)" if y == "2026" else "") for y in yrs]); ax.invert_yaxis()
ax.set_xlim(0, 100); ax.set_xlabel("Share of Kalshi's money traded that year (%)")
for s_ in ("top", "right", "left"): ax.spines[s_].set_visible(False)
ax.tick_params(length=0)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, frameon=False, fontsize=8)
ax.set_title("What Kalshi's money was traded on, by year", loc="left", color=INK, fontsize=12)
save(fig, "g5_kalshi_categories.svg")
print("wrote g1-g5 to", OUT, file=sys.stderr)
