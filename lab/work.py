"""py lab/work.py bot.py maps: step simulations and evaluations per game against CPU."""
import json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab"))
def go(j):
    import run as R; from stress import mutate; import random
    from skyfleet.engine import SimulationEngine
    bot, p, kind = j; cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True)
    sc = mutate(json.loads(Path(p).read_text(encoding="utf-8")), kind, random.Random(7)); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config()); n = {}
    for f in ("_eval", "_around", "_sim", "_segment"):
        def w(g, f):
            def h(*a, **k): n[f] = n.get(f, 0) + 1; return g(*a, **k)
            return h
        setattr(c, f, w(getattr(c, f), f))
    hist = []; a0 = time.process_time()
    for t in range(240):
        e.step(c.decide(e.get_observation()))
        if t % 40 == 39: hist.append(n["_eval"] // 1000)
    return f"{kind:20}{Path(p).stem:26} cpu {time.process_time()-a0:5.1f} {n} evals(k) by t=40.. {hist}"
if __name__ == "__main__":
    J = [(sys.argv[1], p, k) for k in ("none", "triple_orders_rich") for p in sys.argv[2:]]
    with ProcessPoolExecutor(6) as ex: print("\n".join(ex.map(go, J)))
