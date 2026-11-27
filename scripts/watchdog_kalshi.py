#!/usr/bin/env python3
"""Watchdog: every 10 min, if a kalshi shard's ckpt rows haven't moved in 25 min
while its process is dead or wedged, restart that shard (SHARD env correct, fresh
session). Logs to logs/watchdog.log."""
import json, glob, os, re, subprocess, time, datetime
R = "/home/oktogen/Documents/VAULT/Vault/RW/data/sports-betting/volume-history"
def log(m):
    print(datetime.datetime.now().strftime("%H:%M"), m, flush=True)
last = {}
while True:
    ks = glob.glob(R + "/raw/ckpt_kalshi_trades_s*.json")
    if not ks: break
    alldone = True
    for f in ks:
        n = int(re.search(r"_s(\d+)\.json", f).group(1))
        try: c = json.load(open(f))
        except Exception: continue
        if c["queue"]: alldone = False
        r = c["rows"]
        now = time.time()
        if last.get(n, (0, 0))[0] != r:
            last[n] = (r, now)
        elif c["queue"] and now - last.get(n, (0, now))[1] > 1500:
            # no progress 25 min: is child alive & ticking?
            sf = R + f"/logs/status_kalshi_trades_s{n}.json"
            try: alive = now - json.load(open(sf))["ts"] < 600
            except Exception: alive = False
            if not alive:
                log(f"shard {n} wedged at {r:,} rows q{len(c['queue'])} -> restart")
                e = dict(os.environ, SHARD=str(n), SHARDS="8")
                subprocess.Popen(["python3", "fetch_kalshi_trades.py"], env=e,
                    stdout=open(R + f"/logs/kalshi_s{n}_wd.out", "a"),
                    stderr=subprocess.STDOUT, cwd=R + "/scripts", start_new_session=True)
                last[n] = (r, now + 1500)  # grace 25 min before next restart
    if alldone:
        log("kalshi queue empty everywhere; watchdog exit")
        break
    time.sleep(600)
