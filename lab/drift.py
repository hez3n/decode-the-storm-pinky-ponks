"""py lab/drift.py bot.py map DRONE t0 t1: planned (closed form) against exact cost of the current leg and of the nearest hubs."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
bot, p, i, a, b = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); sc = json.loads(Path(p).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
for t in range(b + 1):
    o = e.get_observation(); acts = c.decide(o)
    if t >= a:
        d = [x for x in c.dl if x.id == i][0]; w = [(q["tick"], round(q["vx"]), round(q["vy"])) for q in o["wind_forecast"]]
        print(t, "bat", round(d.bat, 1), "at", (round(d.x), round(d.y)), [x["debug_label"] for x in acts if x["drone_id"] == i], "plan", d.plan, "end bat", round(d.info[4], 1) if d.info else None, "wind", (round(o["wind"]["vx"]), round(o["wind"]["vy"])), "fc", w[-2:])
        nodes = list(range(c.H)) + sorted({abs(x) for x in d.plan if x < 0})
        for n in nodes:
            f = c._fly(d.x, d.y, n, c.t, d.c); x = c._aim(d, n)
            print("     node", n, "planned ticks/fuel", (f[0], round(f[1] + f[2] * d.w, 1)), "exact", (x[0], round(x[1] + x[2] * d.w, 1)))
    e.step(acts)
