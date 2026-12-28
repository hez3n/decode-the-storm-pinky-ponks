"""py lab/surgecheck.py K=V..: storm radius forecast 1, 5 and 10 ticks ahead against the engine, on storm maps (hidden future surges excluded by using only WARNING/SURGE storms)."""
import json, sys, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run as R
from skyfleet.engine import SimulationEngine
pr = {k: json.loads(v) for k, v in (x.split("=") for x in sys.argv[1:])}; E = {1: [], 5: [], 10: []}
for p in sorted(glob.glob("lab/maps/storm/*.json"))[::8]:
    cls, _, mod, _ = R._load_controller_class(Path("team_bot.py").resolve(), sandboxed=True); mod.P.update(pr); e = SimulationEngine(json.loads(Path(p).read_text(encoding="utf-8")), record_replay=False); c = cls(e.get_init_config()); F = {}
    for t in range(228):
        o = e.get_observation(); c._sync(o)
        for j, s in enumerate(o["storms"]):
            for k in E:
                if (t, k, j) in F: E[k].append(abs(F[t, k, j] - s["radius"]))
                if s["surge_status"] != "CALM": F[t + k, k, j] = c.world.st[t + k][j][2]
        e.step([])
print(sys.argv[1:], {k: f"n {len(v)} mean {sum(v)/len(v):.2f} over 2 units: {sum(x > 2 for x in v)}" for k, v in E.items()})
