"""Shared Polymarket slug classifier.

Short crypto markets ("crypto-grid"): up/down, above/below/between and price-ladder slugs that name a coin.
Slugs ending in '-more-markets' are sports prop bundles (mostly soccer: World Cup, EPL, La Liga, UCL), not
crypto; earlier versions of this pipeline counted them as crypto grids. Grid-pattern slugs that do not name a
coin (e.g. 'price-of-dozen-eggs-in-march') fall through to the topic families.
"""
import re

GRID = re.compile(r"up-or-down|updown|-above-|-below-|-between-|multi-strikes|-5m-|-15m-|-hourly|-hour-|price-of")
COIN = re.compile(r"btc|bitcoin|eth|ethereum|sol|solana|xrp|ripple|doge|bnb|hype|zec|crypto|coin|token")
SPORTS = re.compile(r"nba|nfl|mlb|nhl|epl|premier-league|serie-a|laliga|la-liga|liga|ucl|champions-league|bundesliga|mls|world-cup|fifwc|fifa|tennis|atp|wta|itf|cricket|golf|ufc|boxing|mma|esports|f1-|grand-prix|olympics|ncaa|college|wimbledon|roland|australian-open|french-open|wbcs|super[-]?bowl|stanley|playoff|vs[-.]|champion|winner|masters-winner|world-series|afc-|nfc-|open-|cup-|knockout|derby|f1-drivers")
POLITICS = re.compile(r"election|president|trump|biden|senate|congress|mayor|poll|nominee|parliament|party|vote|midterm|governor|prime-minist|shutdown|margin-of-victory|-out-in|impeach|cabinet|confirmation|supreme-court-justice")
GEO = re.compile(r"strike|ceasefire|khamenei|zelenskyy|military|sanctions|nuclear|normaliz|peace-talks|embassy|recogni|iran|x-venezuela|hezbollah|nato|border|invasion|hostage|diplomat|taiwan|israel|ukraine|russia|putin|xi-jinping|erdogan|netanyahu")
CRYPTO = re.compile(r"bitcoin|btc|ethereum|eth\b|solana|xrp|doge|crypto|token|coin|airdrop|halving|stablecoin|hyperliquid|pump|memecoin")
WEATHER = re.compile(r"weather|temperature|rain|snow|hurricane|heat-|cold|degrees|°")
ECON = re.compile(r"fed-|interest-rate|cpi|inflation|gdp|recession|unemployment|economy|economic|crude-oil|brent|gold-price|commodit")
TECH = re.compile(r"ai\b|gpt|openai|model|agi|apple|tesla|spacex|starship|launch|nvidia|chip|robot|falcon")
CULTURE = re.compile(r"movie|oscar|grammy|box-office|billboard|album|song|eurovision|entertain|celeb|stranger-things|die-in|spotify|tiktok|banned|netflix|gta-|game-of-the-year")

GRID_DIV, DEST_DIV = 1.88, 3.17   # stated volume / money actually paid (see methodology)


def is_grid(slug):
    s = (slug or "").lower()
    return not s.endswith("-more-markets") and bool(GRID.search(s)) and bool(COIN.search(s))


def fam(slug):
    s = (slug or "").lower()
    if is_grid(s): return "crypto-grid"
    if s.endswith("-more-markets") or SPORTS.search(s): return "sports"
    if GEO.search(s): return "geopolitics"
    if POLITICS.search(s): return "politics"
    if CRYPTO.search(s): return "crypto-price"
    if WEATHER.search(s): return "weather"
    if ECON.search(s): return "economics"
    if CULTURE.search(s): return "entertainment-culture"
    if TECH.search(s): return "tech-science"
    return "other"


def true_usd(slug, stated):
    return stated / (GRID_DIV if is_grid(slug) else DEST_DIV)
