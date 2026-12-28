"""Lab-only probe: score if orders were known A ticks early (they still cannot be loaded before spawn). py lab/oracle.py bot.py A budget_multiplier"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p, adv, mul, pr = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); mod.P.update(pr); sc = json.loads(Path(p).read_text(encoding="utf-8")); sc["fleet_budget"] = int(sc["fleet_budget"] * mul)
    m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    for t in range(240):
        ob = e.get_observation()
        for o in e._all_orders:
            if o["status"] == "PENDING" and t < o["spawn_tick"] <= t + adv: ob["orders"].append({k: o[k] for k in ("id", "x", "y", "hub_id", "origin_hub_id", "weight", "priority", "spawn_tick", "deadline_tick", "expire_tick", "base_reward", "perishable", "decay_rate", "first_loaded_tick", "assigned_drone")} | {"status": "AVAILABLE"})
        A = c.decide(ob); wait = {o["id"] for o in e._all_orders if o["status"] == "PENDING"}
        for a in A:
            if a["type"] == "LOAD": a["order_ids"] = [o for o in a["order_ids"] if e._order_map[o]["status"] == "AVAILABLE"]
        e.step([a for a in A if a["type"] != "LOAD" or a["order_ids"]])
    return e.get_score()["total_score"]
if __name__ == "__main__":
    P = sorted((ROOT / "lab/maps/dev").glob("*.json"))[::3] if "--few" not in sys.argv else [ROOT / "lab/maps/dev" / f"dev_{x}.json" for x in ("mixed_1", "tight_budget_1", "rolling_blackouts_1", "mixed_2")]; pr = {k: json.loads(v) for k, v in (x.split("=") for x in sys.argv[4:] if "=" in x)}
    with ProcessPoolExecutor(4) as ex: r = list(ex.map(go, [(sys.argv[1], str(p), int(sys.argv[2]), float(sys.argv[3]), pr) for p in P]))
    print(f"orders known {sys.argv[2]} ticks early, budget x{sys.argv[3]} {pr}: mean {sum(r)/len(r):.1f} worst {min(r):.1f} {r}")
