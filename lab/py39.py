"""py -3.9 lab/py39.py bot.py maps..: run the bot on this Python without the kit's sandbox (its checker needs 3.10+). Prints score and action hash."""
import hashlib, importlib.util, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skyfleet.engine import SimulationEngine
s = importlib.util.spec_from_file_location("b", sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); C = m.SkyFleetController; C.STRICT = True
for p in sys.argv[2:]:
    sc = json.loads(Path(p).read_text(encoding="utf-8")); q = SimulationEngine(sc, record_replay=False); f = C(q.get_init_config()).select_fleet(q.get_init_config())
    e = SimulationEngine(sc, record_replay=False, fleet_draft=f); c = C(e.get_init_config()); H = hashlib.sha1(json.dumps(f).encode())
    for t in range(240):
        a = c.decide(e.get_observation()); H.update(json.dumps(a, sort_keys=True).encode()); e.step(a)
    print(sys.version.split()[0], Path(p).stem, round(e.get_score()["total_score"], 2), H.hexdigest()[:16])
