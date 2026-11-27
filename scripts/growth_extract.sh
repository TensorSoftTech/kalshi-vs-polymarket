#!/usr/bin/env bash
# Slim the Kalshi day x market rollup (JSONL) to TSV: ticker, day, usd (taker yes+no), fills
# and sort by ticker, day so growth_aggregate.py can stream it one market at a time.
# usage: growth_extract.sh <kalshi_rollup_final.jsonl> <out.tsv> <tmpdir>
set -euo pipefail
IN=$1; OUT=$2; TMP=$3
LC_ALL=C awk -F'"' '{
  n=$11; gsub(/[:,]/,"",n); y=$15; gsub(/[:,]/,"",y); o=$17; gsub(/[:,}]/,"",o);
  printf "%s\t%s\t%.2f\t%s\n", $4, $8, y+o, n }' "$IN" \
| LC_ALL=C sort -t "$(printf '\t')" -k1,1 -k2,2 -S 12G --parallel=8 -T "$TMP" -o "$OUT"
