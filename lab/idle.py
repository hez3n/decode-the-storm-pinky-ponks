"""py lab/idle.py bot.py map ticks..: brute-force batches for idle docked drones, to see what the planner passes up."""
import itertools, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True); sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config()); T = set(map(int, sys.argv[3:]))
for t in range(max(T) + 1):
    A = c.decide(e.get_observation())
    if t in T:
        inpl = {abs(x): d.id for d in c.dl for x in d.plan if x < mod.CH}
        for d in c.dl:
            if d.hub < 0 or d.plan or not d.alive: continue
            L = [k for k in c.live if not c.od[k].get("rec") and not c.od[k]["on"] and c.od[k]["w"] <= d.cap]
            res = []
            for n in (1, 2, 3):
                for S in itertools.combinations([k for k in L if c.od[k]["hub"] == d.hub], n):
                    if sum(c.od[k]["w"] for k in S) > d.cap: continue
                    b = None
                    for q in itertools.permutations(S):
                        r = c._eval(d, list(S) + [-k for k in q])
                        if r and (b is None or r[0] > b[0]): b = (r[0], n, [(c.od[k]["id"], c.od[k]["w"], round(c.od[k]["val"] * c.K * 700, 1), c.od[k]["dl"] - t, c.od[k]["e"] - t, inpl.get(k)) for k in q], r[1][3] - t, r[1][1])
                    if b: res.append(b)
            res.sort(key=lambda x: -x[0]); here = [k for k in L if c.od[k]["hub"] == d.hub]
            print(f"t{t} idle {d.id} at hub {d.hub} bat {d.bat:.0f}: {len(here)} orders fit here, base {c._eval(d, [])[0]:.2f}, lam {c.lam[d.c]:.3f}")
            for n in (1, 2, 3):
                for x in [y for y in res if y[1] == n][:2]: print(f"    n{n} score {x[0]:.2f} ends in {x[3]} (charge {x[4]}) {x[2]}")
    e.step(A)
