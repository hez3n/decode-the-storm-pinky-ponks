"""py lab/stress.py bot.py: oversized and odd maps plus injected faults. Wants 0 errors, 0 invalid actions, CPU well below 30 s."""
import copy, json, random, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def mutate(sc, kind, rng):
    sc = copy.deepcopy(sc); O = sc["orders"]
    if kind == "double_orders":
        for o in list(O): q = dict(o); q["id"] = o["id"] + "b"; q["x"] = min(990, o["x"] + 30); O.append(q)
    elif kind == "triple_orders_rich":
        for i in range(2):
            for o in list(O)[:len(sc["orders"]) // (i + 1)]: q = dict(o); q["id"] = o["id"] + "xy"[i]; q["y"] = max(10, o["y"] - 25 * (i + 1)); O.append(q)
        sc["fleet_budget"] = 1600; sc["max_fleet_size"] = 20
    elif kind == "no_orders": sc["orders"] = O[:1]
    elif kind == "burst_t0":
        for o in O[:80]: d = o["deadline_tick"] - o["spawn_tick"]; o["spawn_tick"] = 0; o["deadline_tick"] = d
    elif kind == "one_hub":
        keep = sc["hubs"][0]["id"]; gone = [h["id"] for h in sc["hubs"][1:]]; sc["hubs"] = sc["hubs"][:1]; sc["hub_blackouts"] = [b for b in sc.get("hub_blackouts", []) if b["hub_id"] == keep]
        s = json.dumps(sc)
        for g in gone: s = s.replace(json.dumps(g), json.dumps(keep))
        sc = json.loads(s)
    elif kind == "storms_x3":
        for i, s in enumerate(list(sc["storms"]) * 2): q = copy.deepcopy(s); q["id"] = f"X{i}"; q["x"] = rng.uniform(100, 900); q["y"] = rng.uniform(100, 900); sc["storms"].append(q)
    elif kind == "tiny_budget": sc["fleet_budget"] = 240
    elif kind == "odd_ids":
        M = {h["id"]: "hüb-" + h["id"][::-1] + " z" for h in sc["hubs"]}
        s = json.dumps(sc)
        for a, b in M.items(): s = s.replace(json.dumps(a), json.dumps(b))
        sc = json.loads(s)
    return sc
KINDS = ["double_orders", "triple_orders_rich", "no_orders", "burst_t0", "one_hub", "storms_x3", "tiny_budget", "odd_ids", "faults"]
def go(j):
    bot, p, kind = j
    import run as R
    from skyfleet.engine import SimulationEngine
    rng = random.Random(7); tag = f"{kind:20}{Path(p).stem:26}"
    try:
        cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); cls.STRICT = kind != "faults"
        sc = mutate(json.loads(Path(p).read_text(encoding="utf-8")), kind, rng)
        m = SimulationEngine(sc, record_replay=False); f = cls(m.get_init_config()).select_fleet(m.get_init_config())
        e = SimulationEngine(sc, record_replay=False, fleet_draft=f)
    except Exception as x: return False, f"{tag} SETUP {type(x).__name__}: {x}"
    try:
        c = cls(e.get_init_config()); fired = [0]
        if kind == "faults":
            for name, pr in (("_eval", 2e-5), ("_act", .05), ("_sync", .05), ("_filter", .02)):
                def wrap(g, pr):
                    def h(*a, **k):
                        if rng.random() < pr: fired[0] += 1; raise RuntimeError("injected")
                        return g(*a, **k)
                    return h
                setattr(c, name, wrap(getattr(c, name), pr))
        mx = 0.0; tot = 0.0
        for t in range(240):
            ob = e.get_observation(); a0 = time.process_time(); a = c.decide(ob); d = time.process_time() - a0; mx = max(mx, d); tot += d
            if type(a) is not list: return False, tag + "NOT A LIST"
            e.step(a)
        s = e.get_score(); inv = e.invalid_actions if isinstance(e.invalid_actions, int) else len(e.invalid_actions)
        return inv == 0 and tot < 25 and mx < 1.5, f"{tag} score {s['total_score']:6.1f} crashes {sum(d['crashed'] for d in e.drones)} nfz {e.nfz_violations} invalid {inv} cpu {tot:5.1f}s max tick {mx*1000:4.0f}ms" + (f" faults {fired[0]}" if kind == "faults" else "")
    except Exception as x:
        import traceback; return False, tag + "ERROR " + traceback.format_exc()[-400:]
if __name__ == "__main__":
    ps = sys.argv[2:] or [str(ROOT / "lab/maps/dev" / f"dev_{n}_1.json") for n in ("everything", "big_recon", "rolling_blackouts")]
    with ProcessPoolExecutor(6) as ex: Z = list(ex.map(go, [(sys.argv[1], p, k) for k in KINDS for p in ps]))
    for ok, s in Z: print("ok  " if ok else "FAIL", s)
