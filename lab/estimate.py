"""py lab/estimate.py K=V..: error of the quick leg estimate against the step simulator, for legs near storms."""
import json, random, sys, math, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run as R
from skyfleet.engine import SimulationEngine
pr = {k: json.loads(v) for k, v in (x.split("=") for x in sys.argv[1:])}; rng = random.Random(3); E = []
for p in sorted(glob.glob("lab/maps/storm/*.json"))[::9]:
    cls, _, mod, _ = R._load_controller_class(Path("team_bot.py").resolve(), sandboxed=True); mod.P.update(pr)
    e = SimulationEngine(json.loads(Path(p).read_text(encoding="utf-8")), record_replay=False); c = cls(e.get_init_config())
    for t in range(200):
        if t % 20 == 10:
            c.t = t; c._sync(e.get_observation())
            for _ in range(60):
                x, y, b, k = rng.uniform(60, 940), rng.uniform(60, 940), rng.randrange(c.H), rng.randrange(3); q = c._true_leg(x, y, b, t, k)
                if q is None or q[0] > 60 or q[3]: continue
                f = c._fly(x, y, b, t, k); E.append((q[1] - f[1], q[1], q[0] - f[0]))
        e.step([])
E.sort(); n = len(E); print(sys.argv[1:], "legs", n, "| true minus planned battery: mean %.2f" % (sum(x[0] for x in E) / n), "p5 %.1f p50 %.1f p90 %.1f p95 %.1f p99 %.1f max %.1f" % tuple(E[min(n - 1, int(n * q))][0] for q in (.05, .5, .9, .95, .99, 1)), "| ticks mean %.2f" % (sum(x[2] for x in E) / n))
