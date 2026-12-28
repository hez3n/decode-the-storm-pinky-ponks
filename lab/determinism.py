"""py lab/determinism.py bot.py maps..: same action log under different PYTHONHASHSEED values, in separate processes."""
import hashlib, json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
if sys.argv[1] == "--child":
    sys.path.insert(0, str(ROOT))
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(sys.argv[2]).resolve(), sandboxed=True)
    sc = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False); f = cls(m.get_init_config()).select_fleet(m.get_init_config())
    e = SimulationEngine(sc, record_replay=False, fleet_draft=f); c = cls(e.get_init_config()); H = hashlib.sha1(json.dumps(f).encode())
    for t in range(240):
        a = c.decide(e.get_observation()); H.update(json.dumps(a, sort_keys=True).encode()); e.step(a)
    print(H.hexdigest()[:16], round(e.get_score()["total_score"], 2) if "total_score" in e.get_score() else "")
else:
    P = [(m, s, subprocess.Popen([sys.executable, __file__, "--child", sys.argv[1], m], env={**os.environ, "PYTHONHASHSEED": s}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)) for m in sys.argv[2:] for s in ("0", "1", "4242")]
    G = {}
    for m, s, p in P:
        o, e = p.communicate(); G.setdefault(m, []).append(o.strip() or "ERR " + e[-300:])
    for m, r in G.items(): print("SAME" if len(set(r)) == 1 and "ERR" not in r[0] else "DIFFERENT", Path(m).stem, *sorted(set(r)))
