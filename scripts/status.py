#!/usr/bin/env python3
"""One-screen status of all volume-history jobs. Run any time."""
import json, os, glob, time
HERE = os.path.dirname(os.path.abspath(__file__))
LOGD = os.path.join(HERE, "..", "logs")
RAWD = os.path.join(HERE, "..", "raw")
print(f"# volume-history status — {time.strftime('%F %T %z')}")
sts = []
for f in sorted(glob.glob(os.path.join(LOGD, "status_*.json"))):
    try: sts.append(json.load(open(f)))
    except Exception: pass
if not sts: print("(no jobs reported yet)")
for s in sts:
    age = time.time() - s["ts"]
    hb = "LIVE" if age < 90 else f"idle {age/60:.0f}m"
    print(f"\n[{s['name']}] {hb}  rows={s['rows']:,} calls={s['calls']:,} "
          f"rps={s['rps']} errs={s['errors']} elapsed={s['elapsed_s']/60:.0f}m")
    for k, v in s.get("extra", {}).items():
        print(f"   {k}: {v}")
print("\nraw files:")
for f in sorted(glob.glob(os.path.join(RAWD, "*.jsonl"))):
    print(f"   {os.path.basename(f)}  {os.path.getsize(f)/1e6:.1f} MB")
for f in sorted(glob.glob(os.path.join(LOGD, "*.log"))):
    last = open(f).read().strip().splitlines()
    print(f"last[{os.path.basename(f)}]: {last[-1] if last else ''}")
