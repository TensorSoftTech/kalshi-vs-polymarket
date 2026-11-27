# Kalshi vs Polymarket — historical volume study

**Study:** [tensorsoft.tech/research/kalshi-vs-polymarket](https://tensorsoft.tech/research/x402-open-book) · **Research index:** [tensorsoft.tech/research](https://tensorsoft.tech/research)

Fill-level census of the two largest prediction markets through **2026-09-16**.

- `study.md` — the article (starts digestible, gets technical, ends with honest limits)
- `methodology.md` — endpoints, rate limits, failure modes, validation pass
- `data/` — derived CSVs + SVG charts (small; GitHub-ready)
- `scripts/` — stdlib Python pipeline (public APIs only, keyless, no secrets)
- `review/` — local critic drafts (gitignored)

## Headline numbers (reproducible from `data/`)

| | Kalshi | Polymarket |
|---|---:|---:|
| Trades | 1,410,346,695 (every fill) | estimated from event volumes |
| Money traded, to Sep 2026 | $79.82B | about $32.7B |
| Fees | $1.906B computed from every fill (2.39%) | about $92M gross Jan–Sep 2026 (estimate) |

Kalshi figures include the Nov 26 2026 repair of 102 re-downloaded days (`data/kalshi_patched_days.csv`, methodology §1).

## What is *not* in git

Large compressed tapes stay local (see `.gitignore`):

- `data/kalshi_market_days_*.csv.gz` and `data/kalshi_series_days_2026.csv.gz` (~64 MB)
- `data/kalshi_fills_sample.csv.gz` (~75 MB)
- `data/polymarket_event_days.csv.gz` (~4 MB)
- Raw shards (~115 GB) and offline rollups used for re-derivation

Small derived tables (`monthly_totals.csv`, `topic_momentum.csv`, fees, PnL bands, charts, …) are what publish.

## Reproduce

```bash
# regenerate tables from local raw/ (offline vault path)
python3 scripts/make_study_tables.py
python3 scripts/make_charts.py
python3 scripts/growth_charts.py        # charts g1–g5 used in study.md

# Kalshi repair: re-download whole days, then patch tables and exports
python3 scripts/kalshi_refetch_days.py <outdir> 24 <day> ...
python3 scripts/kalshi_patch_days.py <outdir> <old_tsv> <universe_series.jsonl> data <new_tsv>
python3 scripts/kalshi_patch_exports.py <outdir> data
```

Status: tape window closed at 2026-09-16. No push prepared until you ask.

For research and informational purposes only. Not financial advice.
