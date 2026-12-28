"""Fluid capacity bound: fractional knapsack of solo trips per class, no deadlines. py lab/fluid.py  (batch = share of solo time per order)"""
import json, math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
C = {"S": (42, 4, .9, 85), "R": (32, 7.5, 1.1, 115), "H": (22, 16, 1.5, 155)}; PWT = {"STANDARD": 1, "URGENT": 2, "CRITICAL": 4}
def times(sc):
    H = {h["id"]: h for h in sc["hubs"]}; O = sc["orders"] + sc["hidden_orders"]; V = np.array([o["base_reward"] * PWT[o["priority"]] for o in O]); V /= V.sum(); T = np.full((len(O), 3), 1e9)
    for j, o in enumerate(O):
        d = max(5, math.dist((H[o["hub_id"]]["x"], H[o["hub_id"]]["y"]), (o["x"], o["y"])) - 20); back = min(max(5, math.dist((h["x"], h["y"]), (o["x"], o["y"])) - 25) for h in sc["hubs"])
        for c, (s, cap, b, _) in enumerate(C.values()):
            if o["weight"] <= cap:
                n1, n2 = math.ceil(d / s), math.ceil(back / s); fuel = (n1 + n2) * b + .035 * (d + back) + .12 * o["weight"] * n1; T[j, c] = n1 + n2 + 2 + fuel / 9
    return V, T
def bound(V, T, fleet, batch=1.0):
    cap = np.array(fleet) * 236.0 / batch; best = 1e9; lam = np.array([.0004] * 3)
    for it in range(400):
        g = V[:, None] - T * lam; k = g.argmax(1); x = g[np.arange(len(V)), k]; on = x > 0
        best = min(best, x[on].sum() + (lam * cap).sum()); use = np.array([T[on & (k == c), c].sum() for c in range(3)]); lam = np.maximum(0, lam + 3e-8 / (1 + it / 60) * (use - cap))
    return best
if __name__ == "__main__":
    F = lambda b: [(b - 110 * r - 150 * h) // 80 for r in range(11) for h in range(6)] and [((b - 110 * r - 150 * h) // 80, r, h) for r in range(11) for h in range(6) if b - 110 * r - 150 * h >= 0 and (b - 110 * r - 150 * h) // 80 + r + h <= 14]
    for p in sorted((ROOT / "lab/maps/dev").glob("*.json"))[::3] + sorted((ROOT / "scenarios").glob("*.json")):
        sc = json.loads(p.read_text(encoding="utf-8")); V, T = times(sc); r = sorted(((bound(V, T, f), f) for f in F(sc["fleet_budget"])), reverse=True)
        print(f"{p.stem:<28} budget {sc['fleet_budget']} best fluid value: " + "  ".join(f"{f} {b:.2f}" for b, f in r[:4]) + f" | batch .75: {bound(V, T, r[0][1], .75):.2f} | worst fleet {r[-1][1]} {r[-1][0]:.2f}")
