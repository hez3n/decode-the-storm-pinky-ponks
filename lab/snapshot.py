"""py lab/snapshot.py bot.py map tick: is the plan a local optimum? Compare with long search and random restarts on one frozen state."""
import json, sys, random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p, tick, seed, its = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); sc = json.loads(Path(p).read_text(encoding="utf-8"))
    m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    for t in range(tick): e.step(c.decide(e.get_observation()))
    c.decide(e.get_observation()); base = sum(d.score for d in c.dl); act = [d for d in c.dl if d.alive]; n0 = sum(len({abs(x) for x in d.plan}) for d in act)
    if seed:
        c.rng = random.Random(seed)
        for d in act:
            c._mark(d, -1); d.info = None; r = c._eval(d, [], True) or (-5.0, ([], 0, 0, c.t, d.bat)); d.plan = []; d.score, d.info = r; d.ver += 1; c._mark(d, 1)
        c.ins = {}; pool = sorted(k for k in c.live if c.od[k]["own"] is None or c.drones[c.od[k]["own"]].alive); c._insert_all(pool, 0.6)
    ex = sum(d.score for d in act)
    for r in range(its // 50):
        inp = {abs(x) for d in act for x in d.plan if x < mod.CH}; pool = [k for k in sorted(c.live) if k not in inp and (c.od[k]["own"] is None or c.drones[c.od[k]["own"]].alive)]; c._improve(50, pool)
    return base, n0, ex, sum(d.score for d in act), sum(len({abs(x) for x in d.plan}) for d in act), [(d.id, d.hub, round(d.bat), [("+" if x > 0 else "-") + str(c.od[abs(x)]["w"]) + f"@{c.od[abs(x)]['val']*c.K*700:.0f}" if x < mod.CH else "CH" for x in d.plan], round(d.score, 1)) for d in act]
if __name__ == "__main__":
    J = [(sys.argv[1], sys.argv[2], int(sys.argv[3]), s, 1500) for s in range(6)]
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(go, J))
    print(f"live plan {R[0][0]:.1f} ({R[0][1]} orders)")
    for s, r in enumerate(R): print(f"  {'continue' if s == 0 else 'restart '+str(s)}: start {r[2]:.1f} -> {r[3]:.1f} ({r[4]} orders)")
    for x in max(R, key=lambda r: r[3])[5]: print("   ", x)
