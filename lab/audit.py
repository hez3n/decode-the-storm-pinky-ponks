"""py lab/audit.py bot.py maps: wasted ticks, false refusals, crashes, no-fly hits."""
import json, sys, math, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); sc = json.loads(Path(p).read_text(encoding="utf-8")); CH = mod.CH
    m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    n = collections.Counter(); ex = collections.defaultdict(list); hist = collections.defaultdict(list)
    for t in range(240):
        A = {a["drone_id"]: a for a in c.decide(e.get_observation())}; v0 = e.nfz_violations; dead = {d["id"] for d in e.drones if d["crashed"]}
        for d in c.dl:
            if not d.alive: continue
            a = A[d.id]; pl = [('+' if x > 0 else '-') + c.od[abs(x)]['id'] if x < CH else 'CH%d' % (x - CH) for x in d.plan]
            line = f"t{t} {d.id} hub {d.hub} ({d.x:.0f},{d.y:.0f}) bat {d.bat:.1f} w {d.w} {a['type']} {a.get('debug_label')} plan {pl[:5]} info {d.info[1:]} score {d.score:.1f}"; hist[d.id].append(line)
            if a["type"] == "IDLE" and d.plan: k = "idle_with_plan_docked" if d.hub >= 0 else "idle_with_plan_air"; n[k] += 1; ex[k].append(line)
            if a["type"] == "IDLE" and not d.plan and d.hub < 0: n["hover_no_plan"] += 1; ex["hover_no_plan"].append(line)
            if a.get("debug_label") in ("divert", "hold"): n[a["debug_label"]] += 1; ex[a["debug_label"]].append(line)
            if a["type"] == "CHARGE" and d.plan and d.info[1] == 0: n["charge_without_need"] += 1; ex["charge_without_need"].append(line)
            if d.hub >= 0 and not d.plan and not d.cargo:
                n["docked_free"] += 1
                if t % 10 == 5:
                    for k in sorted(c.live):
                        o = c.od[k]
                        if o.get("rec") or o["on"] or o["hub"] != d.hub or o["w"] > d.cap or c._eval(d, [k, -k]): continue
                        g = c._leg(d.c, d.hub, k, t + 1); bk = min((c._leg(d.c, k, h, t + 2 + g[0])[1] for h in range(c.H)))
                        if not g[3] and t + 1 + g[0] <= o["e"] and g[1] + g[2] * o["w"] + bk + 5 < d.bat and t < 200: n["false_refusal"] += 1; ex["false_refusal"].append(f"t{t} {d.id} {o['id']}")
        e.step(list(A.values()))
        if e.nfz_violations > v0:
            for z in e.events[-12:]:
                if z["type"] == "NFZ_VIOLATION" and z["tick"] == t: n["nfz"] += 1; ex["nfz"] += hist[z["drone_id"]][-4:]
        for d in e.drones:
            if d["crashed"] and d["id"] not in dead: n["crash"] += 1; ex["crash"] += hist[d["id"]][-6:]
    return f"{Path(p).stem} {e.get_score()['total_score']} {dict(n)}\n" + "\n".join(f"   [{k}] {x}" for k, v in ex.items() for x in (v if k in ("crash", "nfz") else v[:: max(1, len(v) // 3)][:3]))
if __name__ == "__main__":
    with ProcessPoolExecutor(10) as ex: print("\n".join(ex.map(go, [(sys.argv[1], p) for p in sys.argv[2:]])))
