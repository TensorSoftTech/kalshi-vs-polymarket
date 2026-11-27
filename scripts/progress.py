"""Shared progress logging for background jobs.
Each job calls Progress(name) then p.tick(extra...) every page.
Writes logs/<name>.log (human lines, ~every 30s) and logs/status_<name>.json
(machine summary) so scripts/status.py can aggregate everything.
"""
import json, os, time
HERE = os.path.dirname(os.path.abspath(__file__))
LOGD = os.path.join(HERE, "..", "logs")
os.makedirs(LOGD, exist_ok=True)

class Progress:
    def __init__(self, name, **extra):
        self.name = name; self.t0 = time.time(); self.last = 0.0
        self.rows = 0; self.calls = 0; self.errors = 0; self.extra = dict(extra)
        self.path = os.path.join(LOGD, name + ".log")
    def tick(self, **kw):
        self.rows += kw.pop("rows", 0)
        self.calls += kw.pop("calls", 1)
        self.errors += kw.pop("errors", 0)
        self.extra.update(kw)
        now = time.time()
        if now - self.last >= 30:
            self.last = now
            el = now - self.t0
            rate = self.calls / max(el, 1)
            line = (f"{time.strftime('%F %T')} {self.name}: rows={self.rows} "
                    f"calls={self.calls} ({rate:.1f} rps) errs={self.errors} {self.extra}")
            with open(self.path, "a") as f: f.write(line + "\n")
            st = {"name": self.name, "ts": time.time(), "rows": self.rows,
                  "calls": self.calls, "rps": round(rate, 2), "errors": self.errors,
                  "elapsed_s": round(el), "extra": {k: str(v)[:200] for k, v in self.extra.items()}}
            tmp = os.path.join(LOGD, f"status_{self.name}.json.tmp")
            json.dump(st, open(tmp, "w"))
            os.replace(tmp, os.path.join(LOGD, f"status_{self.name}.json"))
    def done(self, msg=""):
        with open(self.path, "a") as f:
            f.write(f"{time.strftime('%F %T')} {self.name}: DONE rows={self.rows} "
                    f"calls={self.calls} errs={self.errors} {msg}\n")
        self.tick(rows=0, calls=0, done=True)
