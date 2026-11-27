#!/usr/bin/env python3
"""Classify every closed Polymarket event into a product and day, from the wave-2 event store.

usage: growth_pm.py <pm_events_merged.jsonl.gz> <outdir>

Each event row: id, slug, end (ISO), vol (API-stated volume, NOT divided).
Day assignment: the start timestamp in the slug for 5m/15m/1h/4h crypto ('btc-updown-15m-<unix>'),
the date in the slug for single-game sports ('nba-bos-nyk-2026-01-08'), else the event end date.
Stated volume is kept raw here: within one product the chain-inflation divisor is a constant, so
growth rates and before/after comparisons do not depend on it.

Outputs:
  pm_daily_products.csv  day, product, detail, events, stated_usd
  pm_moremarkets_check.csv  month, events, stated_usd   (slugs ending -more-markets)
"""
import sys, os, gzip, json, re, csv, collections, datetime as dt

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)

COINS = r"(btc|eth|sol|xrp|doge|bnb|hype|zec|bitcoin|ethereum|solana|dogecoin)"
TS = re.compile(rf"^{COINS}-(?:updown|up-or-down)-(5m|15m|1h|4h)-(\d{{9,10}})$")
HOURLY_ET = re.compile(rf"^{COINS}-up-or-down-[a-z]+-\d+(?:-\d{{4}})?-\d+(?:am|pm)-et$")
DAILY_UD = re.compile(rf"^{COINS}-up-or-down-on-")
STRIKE = re.compile(rf"^{COINS}-(?:above|price)-on-|^what-price-will-{COINS}-hit")
GAME = re.compile(r"^([a-z0-9]{2,6})-([a-z0-9]{2,5})-([a-z0-9]{2,5})-(\d{4}-\d{2}-\d{2})(-.*)?$")

agg = collections.defaultdict(lambda: [0, 0.0])
mm = collections.defaultdict(lambda: [0, 0.0])
for l in gzip.open(src, "rt"):
    d = json.loads(l)
    s = (d.get("slug") or "").lower(); v = float(d.get("vol") or 0)
    end = (d.get("end") or "")[:10]
    if s.endswith("-more-markets"):
        x = mm[end[:7]]; x[0] += 1; x[1] += v
    m = TS.match(s)
    if m:
        day = dt.datetime.fromtimestamp(int(m.group(3)), dt.timezone.utc).strftime("%Y-%m-%d")
        key = (day, f"crypto-{m.group(2)}", m.group(1))
    elif HOURLY_ET.match(s):
        key = (end, "crypto-hourly", s.split("-")[0])
    elif DAILY_UD.match(s):
        key = (end, "crypto-daily-updown", s.split("-")[0])
    elif STRIKE.search(s):
        key = (end, "crypto-strike", s.split("-")[0])
    else:
        g = GAME.match(s)
        if g:
            key = (g.group(4), "sports-game" if not g.group(5) else "sports-game-extra", g.group(1))
        else:
            key = (end, "other", "")
    a = agg[key]; a[0] += 1; a[1] += v

with open(os.path.join(out, "pm_daily_products.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["day", "product", "detail", "events", "stated_usd"])
    for (day, p, det), (n, v) in sorted(agg.items()):
        w.writerow([day, p, det, n, round(v, 2)])
with open(os.path.join(out, "pm_moremarkets_check.csv"), "w", newline="") as o:
    w = csv.writer(o); w.writerow(["month", "events", "stated_usd"])
    for m_, (n, v) in sorted(mm.items()):
        w.writerow([m_, n, round(v, 2)])
print("done", sum(a[0] for a in agg.values()), "events", file=sys.stderr)
