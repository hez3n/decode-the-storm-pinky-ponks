"""py lab/refused.py bot.py map tick: every live unplanned order with its best drone at the live price and at price ~0."""
import json, sys, math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True); sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); T = int(sys.argv[3])
m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
for t in range(T + 1):
    A = c.decide(e.get_observation())
    if t < T: e.step(A)
print("drones", [(d.id, d.hub, round(d.x), round(d.y), round(d.bat), len(d.plan)) for d in c.dl]); print("hubs", [(h["id"], h["x"], h["y"]) for h in e.hubs], "blackouts", c.blist, "nfz", c.world.nfz, "storms", c.world.st[T])
inp = {abs(x) for d in c.dl for x in d.plan if x < mod.CH}
for k in sorted(c.live - inp, key=lambda k: -c.od[k]["val"]):
    o = c.od[k]
    if o.get("rec"): continue
    best = None
    for d in c.dl:
        if d.cap < o["w"] or not d.alive: continue
        r = c._eval(d, d.plan + [k, -k])
        if r is None: r = c._eval(d, [k, -k]) if not d.cargo else None
        if r is None: continue
        tm = r[1][3] - T; raw = r[0] + c.lam[d.c] * tm
        if best is None or r[0] - d.score > best[0]: best = (round(r[0] - d.score, 2), d.id, "ends in", tm, "wait/charge", r[1][1], "gain without time price", round(raw - d.score, 2))
    h = o["hub"]; print(f"{o['id']} hub {h} dist {math.dist((c.nx[h], c.ny[h]), (c.nx[k], c.ny[k])):.0f} w {o['w']} value {o['val']*c.K*700:.1f} due in {o['dl']-T} expires in {o['e']-T}: {best or 'NO FEASIBLE DRONE'}")
