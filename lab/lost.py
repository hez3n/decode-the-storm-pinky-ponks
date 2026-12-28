"""py lab/lost.py bot.py maps: outcome of every order by smallest class that can carry it and by solo feasibility from its hub."""
import json, sys, math, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p = j
    import run as R
    from skyfleet.scoring import PRIORITY_WEIGHTS as PW
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); cls.STRICT = True
    sc = json.loads(Path(p).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    seen = {}
    for t in range(240):
        ob = e.get_observation()
        for o in ob["orders"]: seen.setdefault(o["id"], t)
        e.step(c.decide(ob))
    H = {h["id"]: h for h in e.hubs}; sp = (42, 32, 22); T = collections.Counter(); C = collections.Counter()
    tot = sum(o["base_reward"] * PW[o["priority"]] for o in e._all_orders)
    for o in e._all_orders:
        w = o["weight"]; v = 1000 * o["base_reward"] * PW[o["priority"]] / tot
        k = 0 if w <= 4 else 1 if w <= 7.5 else 2; h = H[o["hub_id"]]; D = math.hypot(o["x"] - h["x"], o["y"] - h["y"])
        if o["spawn_tick"] is None or o["id"] not in seen: f, st = "hidden", "never seen"
        else:
            slack = min(o["deadline_tick"], 239) - seen[o["id"]] - D / sp[k] - 2
            f = "impossible" if slack < 0 else "tight<8" if slack < 8 else "ok"
            st = o["status"]
            if st == "DELIVERED" and o["delivered_tick"] > o["deadline_tick"]: st = "LATE"
        T[("SRH"[k], f, st)] += v; C[("SRH"[k], f, st)] += 1
    return T, C
if __name__ == "__main__":
    with ProcessPoolExecutor(11) as ex: Z = list(ex.map(go, [(sys.argv[1], p) for p in sys.argv[2:]]))
    n = len(Z)
    for q, name in ((0, "value, 1000 = everything on the map"), (1, "orders per map")):
        S = collections.Counter()
        for z in Z: S.update(z[q])
        ks = sorted({k[2] for k in S}); print(name); print(f"{'':16}" + "".join(f"{k:>12}" for k in ks))
        for c in "SRH":
            for f in ("ok", "tight<8", "impossible", "hidden"):
                r = [S[(c, f, k)] / n for k in ks]
                if sum(r): print(f"{c} {f:14}" + "".join(f"{x:12.1f}" for x in r))
