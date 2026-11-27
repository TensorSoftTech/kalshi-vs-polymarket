#!/usr/bin/env python3
"""Shard runner: run N parallel instances of a fetch script with SHARD=i/total env.
Usage: sharded.py <total> <script> — spawns children, logs, restarts none (crash visible)."""
import subprocess, sys, os, time
total = int(sys.argv[1]); script = sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
LOGD = os.path.join(HERE, "..", "logs")
procs = []
for i in range(total):
    env = dict(os.environ, SHARD=str(i), SHARDS=str(total))
    f = open(os.path.join(LOGD, f"{os.path.basename(script)}.{i}.out"), "a")
    procs.append((subprocess.Popen(["python3", os.path.join(HERE, script)], env=env,
                                   stdout=f, stderr=f, cwd=HERE), f))
    print("shard", i, "pid", procs[-1][0].pid)
while any(p.poll() is None for p, _ in procs):
    time.sleep(30)
bad = [i for i, (p, _) in enumerate(procs) if p.returncode not in (0, None)]
print("all exited; crash shards:", bad)
sys.exit(1 if bad else 0)
