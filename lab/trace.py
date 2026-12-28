"""py lab/trace.py bot.py map ORDER [every]: life of one order: every capable drone's position, plan and best insertion."""
import json, sys, math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True); sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); oid = sys.argv[3]; ev = int(sys.argv[4]) if len(sys.argv) > 4 else 4
m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
o = e._order_map[oid]; print({k: o[k] for k in ("x", "y", "hub_id", "weight", "priority", "spawn_tick", "deadline_tick", "expire_tick", "base_reward", "decay_rate")}, [(h["id"], h["x"], h["y"], h["charge_pads"]) for h in e.hubs])
for t in range(min(240, o["expire_tick"] + 1)):
    A = {a["drone_id"]: a for a in c.decide(e.get_observation())}
    if t >= o["spawn_tick"] and (t - o["spawn_tick"]) % ev == 0 and oid in c.onode and c.od[c.onode[oid]]:
        k = c.onode[oid]; print(f"t{t} value {c.od[k]['val']*c.K*700:.1f} status {o['status']} in plan of {[d.id for d in c.dl if k in map(abs, d.plan)]} black {c.blist}")
        for d in c.dl:
            if d.cap < o["weight"] or not d.alive: continue
            save = (d.plan, d.score, d.info); r = None if k in map(abs, d.plan) else c._best_insert(d, k); s = [ (c.od[abs(x)]["id"] if x < mod.CH else f"CH{x-mod.CH}") + ("+" if x > 0 else "-") for x in d.plan]
            solo = c._eval(d, [k, -k]) if not d.cargo and not o["status"] == "LOADED" else None
            print(f"   {d.id} hub {d.hub} ({d.x:.0f},{d.y:.0f}) bat {d.bat:.0f} cargo {d.w} plan {s} score {d.score:.1f} end {d.info[3]} act {A[d.id].get('debug_label')} | insert gain {r and round(r[0],2)} solo {solo and (round(solo[0],2), 'end', solo[1][3], 'chg', solo[1][1])}")
    e.step(list(A.values()))
print("final", o["status"], o["first_loaded_tick"], o["delivered_tick"])
