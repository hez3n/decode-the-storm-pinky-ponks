"""py lab/fleets.py bot.py map[,map] [K=V..]: score of every sensible fleet, averaged over seeds."""
import json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from evaluate import one, ROOT
if __name__ == "__main__":
    pr = {k: json.loads(v) for k, v in (x.split("=") for x in sys.argv[3:] if "=" in x)}; t0 = time.time(); SEEDS = (1, 2)
    for p in sys.argv[2].split(","):
        b = json.loads(Path(p).read_text(encoding="utf-8"))["fleet_budget"]; F = []
        for h in range(0, 4):
            for r in range(0, 10):
                s = (b - 150 * h - 110 * r) // 80
                if s >= 0 and s + r + h <= 14 and (r % 2 == h % 2 or r <= 1): F.append([s, r, h])
        J = [(sys.argv[1], p, {**pr, "FLEET": f, "SEED": s}, True, None) for f in F for s in SEEDS]
        with ProcessPoolExecutor(11) as ex: R = list(ex.map(one, J))
        n = len(SEEDS); r = sorted(((sum(x["total"] for x in R[i * n:i * n + n]) / n, F[i]) for i in range(len(F))), reverse=True)
        print(Path(p).stem, b, "  ".join(f"{f[0]}/{f[1]}/{f[2]} {v:.0f}" for v, f in r))
    print(f"{time.time()-t0:.0f}s")
