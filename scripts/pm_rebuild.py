#!/usr/bin/env python3
"""Rebuild every Polymarket table used in the study from the full closed-event store.

usage: pm_rebuild.py <pm_events_merged.jsonl.gz> <data_dir>

Reads data_dir/monthly_totals.csv (Kalshi monthly) and writes to data_dir:
  pm_family_lifetime.csv      family, events, true_usd_est
  pm_monthly_family_true.csv  month, family, true_usd_est
  pm_monthly_true.csv         month, pm_true_usd_est, kalshi_usd, ratio (Kalshi / PM), grid_share
  pm_fees_monthly_true.csv    month, gross_fee_est, maker_rebate_est, net_fee_est
Volume is attributed to the month the event ends. Classifier and divisors: pm_classify.py.
Fee model: short crypto markets 1.05% of money traded from Jan 2026 (effective rate measured on-chain by
Vultax); other markets from Apr 2026 at rate x 0.15 (average p(1-p)) x 0.55 (fee-bearing share), rate 0.03,
0.05 from Jul 2026; 20% maker rebate assumed.
"""
import sys, os, gzip, json, csv, collections as C
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pm_classify import fam, true_usd

EV, D = sys.argv[1], sys.argv[2]
ft = C.defaultdict(lambda: [0, 0.0]); mt = C.defaultdict(lambda: C.defaultdict(float))
for l in gzip.open(EV, "rt"):
    d = json.loads(l); s = d.get("slug"); f = fam(s); t = true_usd(s, float(d.get("vol") or 0))
    ft[f][0] += 1; ft[f][1] += t
    mo = (d.get("end") or "")[:7]
    if mo: mt[mo][f] += t
with open(os.path.join(D, "pm_family_lifetime.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["family", "events", "true_usd_est"])
    for f in sorted(ft, key=lambda x: -ft[x][1]): w.writerow([f, ft[f][0], round(ft[f][1])])
with open(os.path.join(D, "pm_monthly_family_true.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["month", "family", "true_usd_est"])
    for mo in sorted(mt):
        for f in sorted(mt[mo]): w.writerow([mo, f, round(mt[mo][f])])
kal = {r["month"]: float(r["usd"]) for r in csv.DictReader(open(os.path.join(D, "monthly_totals.csv"))) if r["venue"] == "kalshi"}
with open(os.path.join(D, "pm_monthly_true.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["month", "pm_true_usd_est", "kalshi_usd", "ratio", "grid_share"])
    for mo in sorted(set(mt) | set(kal)):
        t = sum(mt[mo].values()); g = mt[mo].get("crypto-grid", 0); k = kal.get(mo, 0)
        w.writerow([mo, round(t), round(k), f"{k / t:.2f}" if t else "0.00", f"{g / t:.3f}" if t else "0.000"])
with open(os.path.join(D, "pm_fees_monthly_true.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["month", "gross_fee_est", "maker_rebate_est", "net_fee_est"])
    for mo in sorted(mt):
        g = mt[mo].get("crypto-grid", 0) * 0.0105 * (mo >= "2026-01")
        rest = sum(v for f, v in mt[mo].items() if f != "crypto-grid")
        gross = g + rest * (0.05 if mo >= "2026-07" else 0.03) * 0.15 * 0.55 * (mo >= "2026-04")
        w.writerow([mo, round(gross), round(gross * 0.2), round(gross * 0.8)])
T = sum(v[1] for v in ft.values())
print(f"lifetime ${T/1e9:.2f}B; " + "; ".join(f"{f} ${ft[f][1]/1e9:.2f}B" for f in sorted(ft, key=lambda x: -ft[x][1])), file=sys.stderr)
