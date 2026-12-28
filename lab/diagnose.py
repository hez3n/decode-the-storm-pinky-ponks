"""py lab/diagnose.py bot.py map.json [more maps] [--param K=V]: where the points and drone time went."""
import collections, json, math, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))


def go(job):
    bot, path, params = job
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, load = R._load_controller_class(Path(bot).resolve(), sandboxed=True); mod.__dict__.get("P", {}).update(params)
    if hasattr(cls, "STRICT"): cls.STRICT = True
    sc = json.loads(Path(path).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    T = {k: collections.Counter() for k in ("SCOUT", "RUNNER", "HEAVY")}; bat = collections.Counter(); pads = collections.Counter(); dist = 0
    for t in range(240):
        b0 = {d["id"]: d["battery"] for d in e.drones}; e.step(c.decide(e.get_observation()))
        for d in e.drones:
            st = d["status"]; k = ("fly_loaded" if d["cargo"] else "fly_empty") if st == "MOVING" else st.lower(); T[d["drone_class"]][k] += 1
            if st == "MOVING": bat[k] += b0[d["id"]] - d["battery"]
        for h in e.hubs: pads[h["id"]] += h["occupied_pads"]
    s = e.get_score(); O = e._all_orders; pw = {"STANDARD": 1, "URGENT": 2, "CRITICAL": 4}; tot = sum(o["base_reward"] * pw[o["priority"]] for o in O)
    L = [f"\n### {Path(path).stem}: {s['total_score']}  {s['components']}  fleet {e.fleet_summary['SCOUT']}/{e.fleet_summary['RUNNER']}/{e.fleet_summary['HEAVY']} eff_raw {s['stats']['efficiency_raw']} battery {s['stats']['total_battery_used']:.0f} crashes {s['stats']['crashed_drones']} nfz {s['stats']['nfz_violations']}"]
    for k, v in T.items():
        n = sum(v.values())
        if n: L.append(f"  time {k:<7} " + "  ".join(f"{a} {b/n:.0%}" for a, b in v.most_common()))
    L.append("  pad use " + "  ".join(f"{h['id']} {pads[h['id']]/240/h['charge_pads']:.0%} of {h['charge_pads']}" for h in e.hubs))
    H = {h["id"]: h for h in e.hubs}
    for nm, f in (("priority", lambda o: o["priority"]), ("weight", lambda o: "<=4" if o["weight"] <= 4 else "<=7.5" if o["weight"] <= 7.5 else ">7.5"), ("distance", lambda o: "<220" if math.dist((H[o['origin_hub_id']]['x'], H[o['origin_hub_id']]['y']), (o['x'], o['y'])) < 220 else "220-350" if math.dist((H[o['origin_hub_id']]['x'], H[o['origin_hub_id']]['y']), (o['x'], o['y'])) < 350 else ">350"), ("hub", lambda o: o["origin_hub_id"]), ("spawn", lambda o: "hidden" if o["spawn_tick"] is None else f"{o['spawn_tick']//60*60:03d}+")):
        g = collections.defaultdict(list)
        for o in O: g[f(o)].append(o)
        L.append(f"  {nm:<9}" + " | ".join(f"{k}: {len(v)} worth {700*sum(o['base_reward']*pw[o['priority']] for o in v)/tot:.0f}p, on time {sum(o['status']=='DELIVERED' and o['delivered_tick']<=o['deadline_tick'] for o in v)}, late {sum(o['status']=='DELIVERED' and o['delivered_tick']>o['deadline_tick'] for o in v)}, never loaded {sum(o['first_loaded_tick'] is None for o in v)}" for k, v in sorted(g.items())))
    return "\n".join(L)


if __name__ == "__main__":
    A = sys.argv[1:]; pr = {}
    if "--param" in A: i = A.index("--param"); pr = {k: json.loads(v) for k, v in (x.split("=") for x in A[i + 1:])}; A = A[:i]
    with ProcessPoolExecutor(8) as ex: print("\n".join(ex.map(go, [(A[0], p, pr) for p in A[1:]])))
