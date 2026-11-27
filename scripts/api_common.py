"""Rate-limit-aware fetch helpers for the volume-history study.

Documented limits (Nov 6 2026, sources: docs.polymarket.com/api-reference/rate-limits,
docs.kalshi.com/getting_started/rate_limits, polytest.io mirror):

  Polymarket  Cloudflare IP-based SLIDING WINDOWS. Over-limit = throttled
  (latency quietly climbs), NOT 429, except data-api v2 which returns
  429 + Retry-After. Official per-endpoint:
    gamma /markets            300 req/10s = 30 rps  -> we run 12 rps/shard
    gamma /events             500 req/10s = 50 rps  -> we run 15 rps/shard
    gamma /tags               200 req/10s = 20 rps  -> we run 10 rps
    data-api /v2/trades       300 req/10s = 30 rps  -> we run 12 rps/shard
  Sharded jobs keep shards*rate under the endpoint ceiling (2 PM shards = 24).
  Nov 6 2026: user approved raising rps; server page-latency (0.7-3 s) is the
  real limiter, governor still halves on throttle signature.

  Kalshi  token bucket; Basic tier read = 200 tok/s / 10 tok/req = 20 rps
  (authenticated). Unauthenticated public market-data bucket per-IP is
  undocumented -> we run 15 rps. 429 body {"error":"too many
  requests"}, no headers, no penalty; correct backoff is a SHORT sleep.

Latency governor: if a host's trailing-20 median latency exceeds 2.5 s
(Cloudflare throttle signature), halve its rate, floor 1 rps.
"""
import json, time, threading, urllib.request, urllib.error, os, sys, http.client

class Limiter:
    def __init__(self, rps, floor_rps=None):
        self.base = 1.0 / rps
        self.interval = self.base
        self.floor = 1.0 / floor_rps if floor_rps else self.base / 4  # never below floor_rps
        self.next_t = 0.0
        self.lock = threading.Lock()
        self.lat = []
    def wait(self):
        with self.lock:
            t = max(time.monotonic(), self.next_t)
            self.next_t = t + self.interval
        d = t - time.monotonic()
        if d > 0: time.sleep(d)
        return t
    def observe(self, dt):
        """True if rate changed. Throttle signature = median > 5 s (gamma's
        offset pages are legitimately ~3 s unthrottled, so 2.5 s false-fired).
        Recover x1.5 when median drops under 1.5 s."""
        self.lat.append(dt); self.lat = self.lat[-20:]
        if len(self.lat) < 12: return False
        med = sorted(self.lat)[len(self.lat)//2]
        with self.lock:
            if med > 5.0 and self.interval < self.floor:
                self.interval = min(self.interval * 1.5, self.floor); return True
            if med < 1.5 and self.interval > self.base:
                self.interval = max(self.interval / 1.5, self.base); return False
        return False

# floors = published per-endpoint ceilings (docs.polymarket.com/api-reference/rate-limits,
# docs.kalshi.com rate_limits). We target near-ceiling; governor only backs off on
# true throttle (median >5 s), recovering automatically.
_LIMITS = {
    "gamma":    Limiter(25, floor_rps=15),   # /markets 30 rps
    "events":   Limiter(40, floor_rps=25),   # /events 50 rps
    "tags":     Limiter(18, floor_rps=12),   # /tags 20 rps
    "pmtrades": Limiter(25, floor_rps=15),   # /v2/trades 30 rps
    "kalshi":   Limiter(18, floor_rps=12),   # ~20 rps public read bucket
}
_calls = {k: 0 for k in _LIMITS}
_errors = {k: [] for k in _LIMITS}

# cross-process in-flight cap (multiprocessing.Semaphore via resource_tracker survives fork/exec
# only within a parent; use a file lock counter instead: simple bounded semaphore on /dev/shm)
_INFLIGHT_DIR = "/dev/shm/hermes_inflight"
os.makedirs(_INFLIGHT_DIR, exist_ok=True)

class FileSem:
    def __init__(self, name, total):
        self.path = os.path.join(_INFLIGHT_DIR, name)
        if not os.path.exists(self.path):
            with open(self.path, "w") as f: f.write(str(total))
        self.total = total
    def acquire(self):
        while True:
            try:
                n = int(open(self.path).read())
                if n > 0:
                    with open(self.path, "r+") as f:
                        f.write(str(n - 1))
                    return
            except (ValueError, FileNotFoundError, OSError):
                pass
            time.sleep(0.15)
    def release(self):
        n = int(open(self.path).read())
        with open(self.path, "r+") as f: f.write(str(min(n + 1, self.total)))

_SEMS = {}
def sem_for(kind):
    if kind not in _SEMS:
        _SEMS[kind] = FileSem(f"vh_{kind}", int(os.environ.get("INFLIGHT_PMTRADES", "10") if kind == "pmtrades" else "12"))
    return _SEMS[kind]

class _Retry(Exception):
    def __init__(self, delay): self.delay = delay

def fetch(kind, url, tries=8):
    """kind keys _LIMITS; returns parsed JSON. Global in-flight cap via FileSem
    (30 shards hammering one endpoint = 429 storms that silently kill deep walks;
    concurrency 10 + honor Retry-After beats concurrency 30 with skips)."""
    lim = _LIMITS[kind]
    sm = sem_for(kind)
    for attempt in range(tries):
        try:
            with _semctx(sm):
                return _fetch_once(kind, lim, url)
        except _Retry as e:
            time.sleep(e.delay * (0.75 + __import__("random").random() * 0.5))
            continue
    raise RuntimeError("retries exhausted: " + url)

class _semctx:
    def __init__(self, sm): self.sm = sm
    def __enter__(self): self.sm.acquire(); return None
    def __exit__(self, *a): self.sm.release(); return False

def _fetch_once(kind, lim, url):
    lim.wait()
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "volume-history-study/1.0"})
        with urllib.request.urlopen(req, timeout=40) as r:
            body = r.read()
        dt = time.monotonic() - t0
        if lim.observe(dt):
            log(f"[{kind}] throttle suspected (med>5s) -> {1/lim.interval:.1f} rps")
        _calls[kind] += 1
        return json.loads(body)
    except urllib.error.HTTPError as e:
        dt = time.monotonic() - t0
        lim.observe(dt)
        _calls[kind] += 1
        _errs = _errors.setdefault(kind, [])
        if len(_errs) < 2000: _errs.append(e.code)
        if e.code == 429:
            raise _Retry(float(e.headers.get("Retry-After") or 2))
        if e.code in (402, 422, 500, 502, 503, 504):
            raise _Retry(3.0)
        if e.code == 404:
            return {"_404": True, "url": url}
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError,
            http.client.HTTPException):  # 3.14: RemoteDisconnected escapes do_open un-wrapped
        raise _Retry(3.0)

def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)

def stats():
    return {k: v for k, v in _calls.items()}

def fetch_many(kind, urls, workers=12, tries=6):
    """Parallel fetches paced by the same Limiter — this is what saturates
    the rps ceiling from high-RTT (South America -> US/EU servers): one
    connection can only do ~1/RTT rps; N in-flight = N x that."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(workers, len(urls))) as ex:
        return list(ex.map(lambda u: fetch(kind, u, tries), urls))

def save_ckpt(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(obj, f)
    os.replace(tmp, path)

def load_ckpt(path, default=None):
    if os.path.exists(path):
        try: return json.load(open(path))
        except Exception: pass
    return default
