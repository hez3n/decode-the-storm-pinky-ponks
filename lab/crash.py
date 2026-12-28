"""py lab/crash.py bot.py K=V.. -- maps: trace the last ticks before every crash."""
import json, sys, math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p, pr = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); mod.P.update(pr); cls.STRICT = True
    sc = json.loads(Path(p).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config()); H = {}; out = []
    for t in range(240):
        pre = {d["id"]: (round(d["x"]), round(d["y"]), round(d["battery"], 1), d["payload_weight"]) for d in e.drones}; dead = {d["id"] for d in e.drones if d["crashed"]}
        a = {x["drone_id"]: x for x in c.decide(e.get_observation())}; pl = {d.id: list(d.plan) for d in c.dl}; e.step(list(a.values()))
        for d in e.drones:
            H.setdefault(d["id"], []).append((t, pre[d["id"]], a.get(d["id"], {}).get("type"), a.get(d["id"], {}).get("debug_label"), pl[d["id"]][:4]))
            if d["crashed"] and d["id"] not in dead: out.append(f"{Path(p).stem} {d['id']} crash t{t} wind {e.wind}\n" + "\n".join("   " + str(x) for x in H[d["id"]][-14:]))
    return "\n".join(out)
if __name__ == "__main__":
    A = sys.argv[1:]; i = A.index("--"); pr = {k: json.loads(v) for k, v in (x.split("=") for x in A[1:i])}
    with ProcessPoolExecutor(11) as ex: print("\n".join(x for x in ex.map(go, [(A[0], p, pr) for p in A[i + 1:]]) if x))
