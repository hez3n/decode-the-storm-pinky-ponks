"""py lab/timeline.py bot.py map DRONE t0 t1"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True); sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); a, b = int(sys.argv[4]), int(sys.argv[5])
m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
print([(h["id"], h["x"], h["y"], h["charge_pads"]) for h in e.hubs], "nfz", [(z["x"], z["y"], z["radius"], z["start_tick"], z["end_tick"]) for z in e.no_fly_zones], "bo", [(z["hub_id"], z["start_tick"], z["end_tick"]) for z in e.hub_blackouts])
for t in range(b):
    A = {x["drone_id"]: x for x in c.decide(e.get_observation())}
    if t >= a:
        for d in c.dl:
            if d.id.startswith(sys.argv[3]) and d.alive:
                x = A[d.id]; f = lambda q: ('+' if q > 0 else '-') + (c.od[abs(q)]['id'] + ('' if c.od[abs(q)].get('rec') else f"({c.od[abs(q)]['w']}k {c.od[abs(q)]['val']*c.K*700:.0f}p d{c.od[abs(q)]['dl']-t})")) if q < mod.CH else f'CH{q-mod.CH}'
                print(f"t{t} hub {d.hub} ({d.x:.0f},{d.y:.0f}) b{d.bat:.0f} w{d.w} {x['type']:<7} {x.get('debug_label'):<14} {[f(q) for q in d.plan]} chg {d.info[1]} endhub {d.info[2]} endt {d.info[3]} score {d.score:.1f}")
    e.step(list(A.values()))
