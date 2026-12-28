"""py lab/why.py bot.py map tick: for idle docked drones, leg by leg numbers of each solo trip the evaluator refuses."""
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
print("nfz", c.world.nfz, "storm", c.world.st[T], "wind", c.world.wx[T], c.world.wy[T], "blackouts", c.blist)
for d in c.dl:
    if d.hub < 0 or d.plan or not d.alive: continue
    for k in sorted(c.live):
        o = c.od[k]
        if o.get("rec") or o["on"] or o["hub"] != d.hub or o["w"] > d.cap or c._eval(d, [k, -k]): continue
        g = c._leg(d.c, d.hub, k, T + 1); raw = math.dist((c.nx[d.hub], c.ny[d.hub]), (c.nx[k], c.ny[k])); ex = c._sim(c.nx[d.hub], c.ny[d.hub], [(c.nx[k], c.ny[k])], 19.9, T + 1, d.c, True)
        bk = min(((c._leg(d.c, k, h, T + 2 + g[0]), h) for h in range(c.H)), key=lambda z: z[0][1])
        f = g[1] + g[2] * o["w"] + bk[0][1]
        print(f"{d.id} bat {d.bat:.0f} -> {o['id']} at ({c.nx[k]:.0f},{c.ny[k]:.0f}) dist {raw:.0f} w {o['w']} val {o['val']*c.K*700:.1f} due {o['dl']-T} exp {o['e']-T}: out {g[0]} ticks fuel {g[1]+g[2]*o['w']:.0f} nfz hits {g[3]} (straight exact {ex[0]} ticks, fuel {ex[1]+ex[2]*o['w']:.0f}, hits {ex[3]}); back to hub {bk[1]} {bk[0][0]} ticks fuel {bk[0][1]:.0f} hits {bk[0][3]}; total {f:.0f} -> {'NFZ' if g[3] else 'LATE' if g[0]+1 > o['e']-T else 'BATTERY' if f + 4 > d.bat else '?'}")
