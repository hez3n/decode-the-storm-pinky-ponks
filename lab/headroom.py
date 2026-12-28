"""py lab/headroom.py bot.py set [every]: points won/lost per component, lost value by cause, drone time use, per stressor tag."""
import json, math, sys, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab"))
def go(j):
    import run as R
    from skyfleet.engine import SimulationEngine
    from skyfleet.scoring import PRIORITY_WEIGHTS as PW
    bot, p = j; cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); sc = json.loads(Path(p).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config()); T = collections.Counter(); H = [(h["x"], h["y"]) for h in e.hubs]; seen = {}
    fb = 0; real = c._fallback
    def wrap(s):
        T["fallback"] += 1; return real(s)
    c._fallback = wrap
    for t in range(240):
        o = e.get_observation()
        for q in o["orders"]: seen.setdefault(q["id"], t)
        A = {a["drone_id"]: a for a in c.decide(o)}; e.step(list(A.values()))
        for d in e.drones:
            a = A.get(d["id"], {"type": "IDLE"}); hub = any(math.hypot(d["x"] - x, d["y"] - y) <= 25 for x, y in H)
            T["dead" if d["crashed"] else "loaded" if a["type"] in ("MOVE", "DELIVER") and d["cargo"] else "empty" if a["type"] == "MOVE" else "charging" if d["status"] == "CHARGING" else "waiting" if d["status"] in ("WAITING_PAD", "NO_POWER") or a["type"] == "IDLE" and c.dl and any(q.id == d["id"] and q.plan for q in c.dl) else "loading" if a["type"] in ("LOAD", "UNLOAD") else "idle"] += 1
    s = e.get_score()["components"]; tot = sum(o["base_reward"] * PW[o["priority"]] for o in e._all_orders); L = collections.Counter(); caps = sorted({d["max_payload"] for d in e.drones})
    for o in e._all_orders:
        v = 100 * o["base_reward"] * PW[o["priority"]] / tot
        if o["status"] == "DELIVERED": L["late" if o["delivered_tick"] > o["deadline_tick"] else "on time"] += v
        elif o["id"] not in seen: L["hidden"] += v
        elif o["weight"] > caps[-1]: L["no drone can lift"] += v
        elif o["deadline_tick"] >= 240: L["end of game"] += v
        elif o["weight"] > 7.5: L["heavy, not taken"] += v
        elif o["status"] == "FAILED": L["lost in crash"] += v
        elif o.get("first_loaded_tick") is not None: L["loaded, not delivered"] += v
        else: L["light/mid, never picked"] += v
    n = sum(v for k, v in T.items() if k != "fallback"); F = T.pop("fallback", 0); return sc.get("description", "?")[:14], s, {k: v / n * 100 for k, v in T.items()}, L, F
if __name__ == "__main__":
    from evaluate import maps
    ps = maps(sys.argv[2])[::int(sys.argv[3]) if len(sys.argv) > 3 else 1]
    with ProcessPoolExecutor(int(sys.argv[4]) if len(sys.argv) > 4 else 11) as ex: Z = list(ex.map(go, [(sys.argv[1], str(p)) for p in ps]))
    G = collections.defaultdict(list)
    for z in Z: G[z[0]].append(z); G["ALL"].append(z)
    print("fallbacks:", sum(z[4] for z in Z))
    for title, i in (("points per component (max 450/250/175/125/60)", 1), ("share of drone time %", 2), ("share of map value %", 3)):
        ks = sorted({k for z in Z for k in z[i]}, key=lambda k: -sum(z[i].get(k, 0) for z in Z)); print("\n" + title + "\n" + f"{'':14}" + "".join(f"{k[:13]:>14}" for k in ks))
        for g in sorted(G, key=lambda x: (x != "ALL", x)): print(f"{g:14}" + "".join(f"{sum(z[i].get(k, 0) for z in G[g]) / len(G[g]):14.1f}" for k in ks))
