"""Seeded synthetic maps in the real schema. py lab/generate.py  -> lab/maps/{dev,validation,holdout}/*.json"""
from __future__ import annotations
import json, math, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from skyfleet.engine import SimulationEngine

THEMES = ["mixed", "tight_budget", "heavy_cargo", "pad_shortage", "rolling_blackouts", "relay_spokes", "big_recon", "everything"]
BIOMES = ["valley", "coastal_gale", "urban_night", "mountain_frontier", "archipelago"]


def layout(r, theme, n):
    if theme == "relay_spokes":
        flip = r.random() < .5; vert = r.random() < .4
        pts = [(r.uniform(110, 220), 1000 * (i + .5) / (n - 1) + r.uniform(-90, 90)) for i in range(n - 1)]
        pts.append((r.uniform(470, 620), r.uniform(400, 600)))
        pts = [((1000 - x if flip else x), max(110, min(890, y))) for x, y in pts]
        return [((y, x) if vert else (x, y)) for x, y in pts]
    while True:
        pts = [(r.uniform(140, 860), r.uniform(140, 860)) for _ in range(n)]
        if min(math.dist(a, b) for i, a in enumerate(pts) for b in pts[:i]) > (330 if n < 5 else 270):
            return pts


def make(seed, theme, split):
    r = random.Random(f"{split}-{theme}-{seed}")
    ev = theme == "everything"
    n = r.choice([3, 3, 4, 4, 5]) if theme != "relay_spokes" else r.choice([3, 4])
    pts = [(round(x, 0), round(y, 0)) for x, y in layout(r, theme, n)]
    pads = [r.choice([2, 2, 3, 3]) for _ in range(n)]
    if theme == "pad_shortage" or ev:
        pads = [r.choice([1, 1, 2]) for _ in range(n)]
    budget = r.choice([900, 950, 1000, 1050, 1100])
    if theme == "tight_budget" or ev:
        budget = r.choice([700, 750, 800, 850])
    hubs = [{"id": f"H{i+1}", "name": f"Hub {i+1}", "x": p[0], "y": p[1], "charge_pads": pads[i]} for i, p in enumerate(pts)]
    gust = r.uniform(8, 21); wind = []; t = 0; ang = r.uniform(0, 2 * math.pi)
    while t < 230:
        g = gust * r.uniform(.8, 1.1)
        wind.append({"tick": t, "vx": round(g * math.cos(ang), 1), "vy": round(g * math.sin(ang), 1)})
        ang += math.pi + r.uniform(-1.1, 1.1); t += r.randint(45, 85)
    storms = []
    for i in range(r.choice([1, 1, 2, 2, 3])):
        a = r.uniform(0, 2 * math.pi); v = r.uniform(2.2, 3.8); rad = float(r.randint(70, 90)); su = []
        if r.random() < .65:
            s0 = r.randint(50, 140); su = [{"warn_tick": s0 - 10, "start_tick": s0, "end_tick": s0 + r.randint(40, 55), "surge_radius": rad + r.randint(28, 40)}]
        storms.append({"id": f"S{i+1}", "x": float(r.randint(300, 700)), "y": float(r.randint(300, 700)), "vx": round(v * math.cos(a), 1), "vy": round(v * math.sin(a), 1), "radius": rad, "surges": su})
    nfz = []; t = r.randint(35, 80)
    for i in range(r.choice([1, 1, 2, 2, 3])):
        while True:
            x, y = r.uniform(250, 750), r.uniform(250, 750); rad = r.randint(68, 95)
            if min(math.dist((x, y), p) for p in pts) > rad + 45: break
        e = t + r.randint(55, 75); nfz.append({"id": f"NFZ-{i+1}", "x": round(x), "y": round(y), "radius": float(rad), "warn_tick": t - 15, "start_tick": t, "end_tick": e})
        t = e + r.randint(-25, 35)
        if t > 200: break
    bo = []; k = r.choice([0, 1, 1])
    if theme == "rolling_blackouts" or ev: k = r.choice([3, 4])
    t = r.randint(30, 60) if k > 2 else r.randint(60, 120); order = list(range(n)); r.shuffle(order)
    for i in range(k):
        e = t + r.randint(35, 50); bo.append({"id": f"BO-{i+1}", "hub_id": f"H{order[i % n]+1}", "warn_tick": t - 15, "start_tick": t, "end_tick": e}); t = e + r.randint(-12, 12)
        if t > 215: break
    N = r.randint(145, 205)
    heavy = r.uniform(.12, .28); mid = r.uniform(.22, .38)
    if theme == "heavy_cargo" or (ev and r.random() < .5): heavy = r.uniform(.38, .55); mid = r.uniform(.25, .32)
    def weight():
        u = r.random()
        return round(r.uniform(7.8, 11.5) if u < heavy else r.uniform(4.2, 7.0) if u < heavy + mid else r.uniform(1.0, 4.0), 1)
    pc = r.uniform(.17, .36); pu = r.uniform(.31, .44); per = r.uniform(.4, .75)
    def pri():
        u = r.random(); return "CRITICAL" if u < pc else "URGENT" if u < pc + pu else "STANDARD"
    recon = []; hidden = []; nz = r.choice([0, 1, 1])
    if theme == "big_recon" or ev: nz = r.choice([1, 2, 2])
    long_haul = theme == "relay_spokes" or (ev and r.random() < .4)
    base = {"STANDARD": (97, 10), "URGENT": (113, 14), "CRITICAL": (150, 17)}
    span = {"STANDARD": (32, 50), "URGENT": (25, 38), "CRITICAL": (21, 30)}; grace = {"STANDARD": (22, 36), "URGENT": (20, 32), "CRITICAL": (18, 28)}
    if per > .65: span = {"STANDARD": (28, 44), "URGENT": (22, 32), "CRITICAL": (18, 26)}
    def body(p, d):
        b, sd = base[p]; pe = p != "STANDARD" and r.random() < per
        return {"weight": weight(), "priority": p, "base_reward": round(b + .06 * d + max(-2, min(2, r.gauss(0, 1))) * sd, 1), "perishable": pe, "decay_rate": round(r.uniform(.02, .035), 3) if pe else 0.0}
    for z in range(nz):
        while True:
            x, y = r.uniform(130, 870), r.uniform(130, 870)
            if min(math.dist((x, y), p) for p in pts) > 230: break
        cnt = r.randint(6, 8) if theme not in ("big_recon", "everything") else r.randint(8, 13)
        a = r.randint(20, 45); recon.append({"id": f"R{z+1}", "x": round(x), "y": round(y), "radius": float(r.randint(85, 120)), "active_tick": a, "expire_tick": a + r.randint(145, 170)})
        near = min(range(n), key=lambda i: math.dist(pts[i], (x, y)))
        for _ in range(cnt):
            ox, oy = (max(45, min(955, c + r.uniform(-70, 70))) for c in (x, y)); p = r.choices(["CRITICAL", "URGENT", "STANDARD"], [5, 3, 2])[0]
            hidden.append({"id": f"HO{len(hidden)+1:03d}", "recon_zone_id": f"R{z+1}", "x": round(ox, 1), "y": round(oy, 1), "hub_id": f"H{near+1}", "origin_hub_id": f"H{near+1}", **body(p, math.dist(pts[near], (ox, oy))), "rel_deadline": r.randint(24, 38), "rel_expire": 0})
            hidden[-1]["rel_expire"] = hidden[-1]["rel_deadline"] + r.randint(22, 33)
    orders = []; ww = [r.uniform(.7, 1.3) for _ in range(n)]
    if long_haul: ww[-1] *= .3
    for sp in sorted(r.randint(0, 205) for _ in range(N - len(hidden))):
        i = r.choices(range(n), ww)[0]; h = pts[i]
        while True:
            if long_haul and r.random() < .75:
                far = pts[-1]; x = 2 * far[0] - h[0] + r.uniform(-260, 260); y = 2 * far[1] - h[1] + r.uniform(-330, 330)
            else:
                a = r.uniform(0, 2 * math.pi); q = 125 + 315 * r.random() ** 1.35; x = h[0] + q * math.cos(a); y = h[1] + q * math.sin(a)
            if not long_haul: x = max(45, min(955, x)); y = max(45, min(955, y))
            if 45 <= x <= 955 and 45 <= y <= 955 and 120 < math.dist(h, (x, y)) < 910: break
        d = math.dist(h, (x, y)); p = pri(); sc = 1.0
        dl = sp + int(r.randint(*span[p]) + (.022 * max(0, d - 250)))
        orders.append({"id": f"O{len(orders)+1:03d}", "x": round(x, 1), "y": round(y, 1), "hub_id": f"H{i+1}", "origin_hub_id": f"H{i+1}", **body(p, d), "spawn_tick": sp, "deadline_tick": dl, "expire_tick": dl + r.randint(*grace[p])})
    cl = ["SCOUT", "RUNNER", "HEAVY"]; df = []; c = 0; cost = [80, 110, 150]
    while c + cost[len(df) % 3] <= budget and len(df) < 14: c += cost[len(df) % 3]; df.append({"drone_class": cl[len(df) % 3], "home_hub": f"H{len(df) % n + 1}"})
    sid = f"{split}_{theme}_{seed}"
    return {"id": sid, "name": sid, "biome": r.choice(BIOMES), "description": theme, "seed": seed, "max_ticks": 240, "fleet_budget": budget, "max_fleet_size": 14, "default_fleet": df, "hubs": hubs, "storms": storms, "wind_schedule": wind, "no_fly_zones": nfz, "hub_blackouts": bo, "recon_zones": recon, "orders": orders, "hidden_orders": hidden}


if __name__ == "__main__":
    for split, reps in (("dev", 3), ("dev2", 3), ("validation", 3), ("holdout", 2)):
        d = ROOT / "lab" / "maps" / split; d.mkdir(parents=True, exist_ok=True)
        for theme in THEMES:
            for s in range(1, reps + 1):
                m = make(s, theme, split); e = SimulationEngine(m, record_replay=False); e.get_init_config(); e.get_observation(); e.step([])
                (d / f"{m['id']}.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
        print(split, len(list(d.glob("*.json"))))
