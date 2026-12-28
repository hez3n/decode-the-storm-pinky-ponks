"""py lab/profile_bot.py bot.py map.json [ticks]: where the bot spends CPU."""
import cProfile, pstats, sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
import run as R
from skyfleet.engine import SimulationEngine
cls, _, mod, _ = R._load_controller_class(Path(sys.argv[1]).resolve(), sandboxed=True)
sc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config()))
c = cls(e.get_init_config()); p = cProfile.Profile()
for _ in range(int(sys.argv[3]) if len(sys.argv) > 3 else 80):
    o = e.get_observation(); p.enable(); a = c.decide(o); p.disable(); e.step(a)
pstats.Stats(p).sort_stats("tottime").print_stats(16)
print("cache sizes", [len(x) for x in c.cache])
