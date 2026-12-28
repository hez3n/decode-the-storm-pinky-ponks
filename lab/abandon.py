"""py lab/abandon.py bot.py maps: when does a drone drop a loaded order from its plan, and what replaced it?"""
import json, sys, math, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); sc = json.loads(Path(p).read_text(encoding="utf-8"))
    m = SimulationEngine(sc, record_replay=False); e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    prev = {}; out = []; n = collections.Counter(); stray = 0; empt = 0
    for t in range(240):
        A = {a["drone_id"]: a for a in c.decide(e.get_observation())}
        for d in c.dl:
            if not d.alive: continue
            on = [k for k in d.cargo if c.od[k]]; s = [k for k in on if -k not in d.plan]; stray += bool(s)
            for k in s:
                if k in prev.get(d.id, ()):
                    r = c._eval(d, d.plan + [-k]); r0 = c._eval(d, [-k] + d.plan)
                    out.append(f"  t{t} {d.id} hub {d.hub} bat {d.bat:.0f} drops {c.od[k]['id']} val {c.od[k]['val']*c.K*700:.1f} due {c.od[k]['dl']-t} exp {c.od[k]['e']-t} dist {math.dist((d.x,d.y),(c.nx[k],c.ny[k])):.0f}; plan now {[('+' if x>0 else '-')+c.od[abs(x)]['id'] if x < mod.CH else 'CH' for x in d.plan]} score {d.score:.1f}; if kept last {r and round(r[0],1)} first {r0 and round(r0[0],1)}")
            prev[d.id] = [k for k in on if -k in d.plan]
            n[(A[d.id].get("debug_label") or "").split("_")[0]] += 1
        e.step(list(A.values()))
    return f"{Path(p).stem} {e.get_score()['total_score']}: {len(out)} abandonments, {stray} drone-ticks with stray cargo, labels {dict(n)}\n" + "\n".join(out[:9])
if __name__ == "__main__":
    with ProcessPoolExecutor(8) as ex: print("\n".join(ex.map(go, [(sys.argv[1], p) for p in sys.argv[2:]])))
