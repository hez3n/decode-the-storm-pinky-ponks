"""py lab/cycle.py bot.py map: print the ticks around every UNLOAD."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True); sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config()); L = {}; U = []
for t in range(240):
    A = {a["drone_id"]: a for a in c.decide(e.get_observation())}
    for d in c.dl:
        if d.alive:
            a = A[d.id]; L[(d.id, t)] = f"   t{t} {d.id} hub {d.hub} bat {d.bat:.0f} w {d.w} {a['type']} {a.get('order_ids') or a.get('debug_label')} plan {[('+' if x>0 else '-')+c.od[abs(x)]['id'] if x < mod.CH else 'CH%d'%(x-mod.CH) for x in d.plan]} score {d.score:.2f} info {d.info[1:]}"
            if a["type"] == "UNLOAD": U.append((d.id, t))
    e.step(list(A.values()))
print(len(U), "unloads", e.get_score()["total_score"]); last = {}
for i, t in U[:40]:
    if last.get(i, -9) > t - 6 or len(last) > 5: continue
    last[i] = t; print("\n".join(L[(i, q)] for q in range(max(0, t - 3), min(240, t + 5)) if (i, q) in L), "\n")
