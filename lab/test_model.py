"""The bot's movement model must match the engine step by step. py lab/test_model.py [bot]"""
import json, math, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
bot = sys.argv[1] if len(sys.argv) > 1 else "team_bot.py"
cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True)
steps = bad = env = 0; worst = 0.0; rng = random.Random(5); hits = storms = 0
for p in sorted((ROOT / "scenarios").glob("*.json")) + sorted((ROOT / "lab/maps/dev").glob("*_1.json")):
    sc = json.loads(p.read_text(encoding="utf-8")); e = SimulationEngine(sc, record_replay=False, fleet_draft=[{"drone_class": c, "home_hub": sc["hubs"][0]["id"]} for c in ("SCOUT", "RUNNER", "HEAVY")] * 2)
    c = cls(e.get_init_config()); goal = {}
    for t in range(240):
        c._sync(e.get_observation()); acts = []; pred = {}
        w = c.world
        for a, b in zip(e.storms, w.st[t]): env += abs(a["x"] - b[0]) > .01 or abs(a["radius"] - b[2]) > .01
        for d in c.dl:
            ed = e._drone_map[d.id]; ed["battery"] = d.bat = 80.0; ed["payload_weight"] = d.w = rng.choice([0.0, 2.5])
            if d.id not in goal or math.dist((d.x, d.y), goal[d.id]) < 20: goal[d.id] = (rng.uniform(20, 980), rng.uniform(20, 980))
            r = c._sim(d.x, d.y, [goal[d.id]], 19.9, t, d.c, False); aim = r[4]
            if aim is None: continue
            pred[d.id] = c._step(d, *aim); acts.append({"type": "MOVE", "drone_id": d.id, "x": aim[0], "y": aim[1]})
        n0 = e.nfz_violations; e.step(acts); hits += e.nfz_violations - n0
        if e.nfz_violations - n0 != sum(v[3] for v in pred.values()): bad += 1
        for k, v in pred.items():
            ed = e._drone_map[k]; err = max(abs(ed["x"] - v[0]), abs(ed["y"] - v[1]), abs(80.0 - ed["battery"] - v[2])); worst = max(worst, err); steps += 1; bad += err > .01; storms += v[2] > 6
print(f"steps {steps}, storm/nfz steps {storms}, nfz hits {hits}, mismatches {bad}, storm forecast misses {env}, worst error {worst:.5f}")
sys.exit(bad > 0)
