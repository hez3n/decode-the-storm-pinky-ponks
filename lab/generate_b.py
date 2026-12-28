"""Second, independent map generator. py lab/generate_b.py -> lab/maps/{tune_b,validation2,holdout2,storm}
Different design from generate.py: demand comes from towns that hubs serve, spawns come in waves, weights are log-normal,
priorities drift over time, storms cross on tracks between edges, no-fly zones may cover a hub, blackouts may overlap."""
from __future__ import annotations
import copy, json, math, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "lab"))
from skyfleet.engine import SimulationEngine
import generate as A
TAGS = ["spread", "heavy", "few_pads", "rot_blackout", "low_budget", "spokes", "big_recon", "plain"]
A_TAG = {"spread": "mixed", "heavy": "heavy_cargo", "few_pads": "pad_shortage", "rot_blackout": "rolling_blackouts", "low_budget": "tight_budget", "spokes": "relay_spokes", "big_recon": "big_recon", "plain": "everything"}


def clip(v, a=45, b=955): return max(a, min(b, v))


def hubs_b(r, tag):
    k = {"spread": r.choice([3, 4, 5]), "spokes": r.choice([4, 5]), "low_budget": r.choice([2, 3])}.get(tag, r.choice([2, 3, 3, 4, 4, 5, 6]))
    if tag == "spread":
        c = [(130, 130), (870, 130), (130, 870), (870, 870), (500, 500)]; r.shuffle(c); P = c[:k]
    elif tag == "spokes":
        a0 = r.uniform(0, 6.28); P = [(500, 500)] + [(500 + 340 * math.cos(a0 + i * 6.283 / (k - 1)), 500 + 340 * math.sin(a0 + i * 6.283 / (k - 1))) for i in range(k - 1)]
    else:
        style = r.choice(["line", "poisson", "poisson", "two_groups"])
        if style == "line":
            a = r.uniform(0, 3.14); P = [(500 + (i - (k - 1) / 2) * 720 / max(1, k - 1) * math.cos(a), 500 + (i - (k - 1) / 2) * 720 / max(1, k - 1) * math.sin(a)) for i in range(k)]
        elif style == "two_groups": P = [((250 if i % 2 else 750) + r.uniform(-110, 110), (200 + 600 * (i // 2) / max(1, (k - 1) // 2)) + r.uniform(-60, 60)) for i in range(k)]
        else:
            P = []; dmin = 330
            while len(P) < k:
                q = (r.uniform(110, 890), r.uniform(110, 890)); dmin *= .995
                if all(math.dist(q, p) > dmin for p in P): P.append(q)
    return [(round(clip(x + r.uniform(-35, 35), 90, 910)), round(clip(y + r.uniform(-35, 35), 90, 910))) for x, y in P]


def make(seed, tag, split, stormy=False):
    r = random.Random(f"B|{split}|{tag}|{seed}"); P = hubs_b(r, tag); n = len(P)
    pads = [r.choice([1, 2, 3, 3, 4]) for _ in P]
    if tag == "few_pads": pads = [1] * n if r.random() < .5 else [r.choice([1, 1, 2]) for _ in P]
    budget = r.choice([850, 950, 1000, 1100, 1200, 1300]);
    if tag == "low_budget": budget = r.choice([500, 600, 700, 750])
    size = r.choice([10, 12, 14, 14, 16])
    H = [{"id": f"H{i+1}", "name": f"Base {i+1}", "x": p[0], "y": p[1], "charge_pads": pads[i]} for i, p in enumerate(P)]
    # wind: smooth rotation with changing strength
    ang = r.uniform(0, 6.283); turn = r.choice([-1, 1]) * r.uniform(.2, .9); W = []; t = 0
    while t < 235:
        g = r.uniform(4, 22); W.append({"tick": t, "vx": round(g * math.cos(ang), 1), "vy": round(g * math.sin(ang), 1)}); ang += turn + r.uniform(-.3, .3); t += r.randint(18, 60)
    S = []
    for i in range(r.choice([3, 4, 5]) if stormy else r.choice([0, 1, 1, 2, 3])):
        side = r.randrange(4); u = r.uniform(150, 850); x, y = [(60, u), (940, u), (u, 60), (u, 940)][side]; tx, ty = r.uniform(300, 700), r.uniform(300, 700); d = math.dist((x, y), (tx, ty)); v = r.uniform(1.5, 5.0); rad = float(r.randint(55, 110)); su = []; s0 = r.randint(20, 90)
        while s0 < 200 and r.random() < (.9 if stormy else .5):
            L = r.randint(25, 60); su.append({"warn_tick": s0 - 10, "start_tick": s0, "end_tick": s0 + L, "surge_radius": rad + r.randint(20, 50)}); s0 += L + r.randint(25, 70)
        S.append({"id": f"S{i+1}", "x": round(x + (tx - x) * r.uniform(0, .8), 1), "y": round(y + (ty - y) * r.uniform(0, .8), 1), "vx": round((tx - x) / d * v, 1), "vy": round((ty - y) / d * v, 1), "radius": rad, "surges": su})
    Z = []
    for i in range(r.choice([0, 1, 1, 2, 2, 3])):
        s0 = r.randint(20, 185); rad = float(r.randint(55, 105)); cover = r.random() < .15
        for _ in range(200):
            h = r.choice(P); x, y = (h[0] + r.uniform(-40, 40), h[1] + r.uniform(-40, 40)) if cover else (r.uniform(150, 850), r.uniform(150, 850))
            if cover or min(math.dist((x, y), p) for p in P) > rad + 30: Z.append({"id": f"NFZ-{i+1}", "x": round(x), "y": round(y), "radius": rad, "warn_tick": s0 - 15, "start_tick": s0, "end_tick": min(238, s0 + r.randint(30, 90))}); break
    B = []; nb = r.choice([0, 0, 1, 2]) if tag != "rot_blackout" else r.choice([3, 4, 5]); s0 = r.randint(25, 60); start = r.randrange(n)
    for i in range(nb):
        B.append({"id": f"BO-{i+1}", "hub_id": f"H{(start + i) % n + 1}", "warn_tick": s0 - 15, "start_tick": s0, "end_tick": min(238, s0 + r.randint(20, 60))}); s0 += r.randint(20, 55)
        if s0 > 200: break
    # demand: towns with popularity, each order leaves from a hub that is near-ish the town
    towns = [(r.uniform(80, 920), r.uniform(80, 920), r.uniform(25, 110), r.expovariate(1) + .2) for _ in range(r.randint(4, 9))]
    waves = [(r.uniform(0, 200), r.uniform(8, 25)) for _ in range(r.randint(2, 4))]; back = r.uniform(.3, .8)
    mu = math.log(r.uniform(2.6, 4.2)); sg = r.uniform(.45, .75)
    if tag == "heavy": mu = math.log(r.uniform(6.2, 7.8)); sg = .4
    def weight(): return round(clip(r.lognormvariate(mu, sg), .8, 13.5), 1)
    pc, pu = r.uniform(.12, .3), r.uniform(.25, .45); trend = r.uniform(-.12, .12); per = r.uniform(.2, .8); far = tag == "spokes"; loose = r.uniform(.85, 1.3)
    base = {"STANDARD": 95, "URGENT": 115, "CRITICAL": 145}; span = {"STANDARD": (30, 55), "URGENT": (24, 42), "CRITICAL": (19, 32)}; grace = {"STANDARD": (18, 40), "URGENT": (16, 34), "CRITICAL": (14, 30)}
    def body(p, d):
        q = p != "STANDARD" and r.random() < per
        return {"weight": weight(), "priority": p, "base_reward": round(base[p] * r.uniform(.8, 1.25) + .05 * d, 1), "perishable": q, "decay_rate": round(r.uniform(.012, .04), 3) if q else 0.0}
    R = []; HO = []; nz = r.choice([0, 1, 1, 2]) if tag != "big_recon" else r.choice([2, 3])
    for z in range(nz):
        for _ in range(500):
            x, y = r.uniform(120, 880), r.uniform(120, 880)
            if min(math.dist((x, y), p) for p in P) > 190: break
        a = r.randint(5, 90); R.append({"id": f"R{z+1}", "x": round(x), "y": round(y), "radius": float(r.randint(70, 130)), "active_tick": a, "expire_tick": min(235, a + r.randint(80, 170))}); byd = sorted(range(n), key=lambda i: math.dist(P[i], (x, y)))[:2]
        for _ in range(r.randint(8, 14) if tag == "big_recon" else r.randint(4, 9)):
            i = r.choice(byd); ox, oy = clip(r.gauss(x, 45)), clip(r.gauss(y, 45)); p = r.choices(["CRITICAL", "URGENT", "STANDARD"], [4, 4, 2])[0]; rd = r.randint(24, 45)
            HO.append({"id": f"HO{len(HO)+1:03d}", "recon_zone_id": f"R{z+1}", "x": round(ox, 1), "y": round(oy, 1), "hub_id": f"H{i+1}", "origin_hub_id": f"H{i+1}", **body(p, math.dist(P[i], (ox, oy))), "rel_deadline": rd, "rel_expire": rd + r.randint(18, 35)})
    N = r.randint(105, 230) - len(HO); sp = sorted(int(r.uniform(0, 208)) if r.random() < back else int(clip(r.gauss(*r.choice(waves)), 0, 208)) for _ in range(N)); O = []
    for s0 in sp:
        for _ in range(300):
            T = r.choices(towns, [q[3] for q in towns])[0]; x, y = clip(r.gauss(T[0], T[2])), clip(r.gauss(T[1], T[2]))
            if r.random() < .2: x, y = r.uniform(45, 955), r.uniform(45, 955)
            i = r.choices(range(n), [math.exp(-math.dist(q, (x, y)) / (600 if far else 170)) + .02 for q in P])[0]; d = math.dist(P[i], (x, y))
            if d > (260 if far else 90) and d < 900: break
        f = clip((s0 / 208 - .5) * trend + pc, .03, .6); u = r.random(); p = "CRITICAL" if u < f else "URGENT" if u < f + pu else "STANDARD"
        dl = s0 + int(r.randint(*span[p]) * loose + .03 * max(0, d - 220)); O.append({"id": f"O{len(O)+1:03d}", "x": round(x, 1), "y": round(y, 1), "hub_id": f"H{i+1}", "origin_hub_id": f"H{i+1}", **body(p, d), "spawn_tick": s0, "deadline_tick": dl, "expire_tick": dl + r.randint(*grace[p])})
    cl = ["SCOUT", "RUNNER", "HEAVY"]; cost = [80, 110, 150]; df = []; c = 0
    while c + cost[len(df) % 3] <= budget and len(df) < size: c += cost[len(df) % 3]; df.append({"drone_class": cl[len(df) % 3], "home_hub": f"H{len(df) % n + 1}"})
    sid = f"B_{split}_{tag}_{seed}"
    return {"id": sid, "name": sid, "biome": r.choice(A.BIOMES), "description": tag, "seed": seed, "max_ticks": 240, "fleet_budget": budget, "max_fleet_size": size, "default_fleet": df, "hubs": H, "storms": S, "wind_schedule": W, "no_fly_zones": Z, "hub_blackouts": B, "recon_zones": R, "orders": O, "hidden_orders": HO}


def make_a(seed, tag, split):
    m = A.make(seed, A_TAG[tag], split); m["id"] = m["name"] = f"A_{split}_{tag}_{seed}"; m["description"] = tag; return m


def storm_a(seed, tag):
    m = A.make(seed, A_TAG[tag], "stormA"); r = random.Random(f"stormA{tag}{seed}"); b = make(seed, tag, "stormAx", True); m["storms"] = b["storms"]; m["wind_schedule"] = b["wind_schedule"]; m["id"] = m["name"] = f"A_storm_{tag}_{seed}"; return m


if __name__ == "__main__":
    J = [("tune_b", make(s, g, "tune")) for g in TAGS for s in range(1, 5)]
    J += [("validation2", make(s, g, "val2")) for g in TAGS for s in range(1, 5)] + [("validation2", make_a(s, g, "val2")) for g in TAGS for s in range(1, 5)]
    J += [("holdout2", make(s, g, "hold2")) for i, g in enumerate(TAGS) for s in range(1, 3 if i < 4 else 2)] + [("holdout2", make_a(s, g, "hold2")) for i, g in enumerate(TAGS) for s in range(1, 3 if i >= 4 else 2)]
    J += [("storm", make(s, TAGS[s % 8], "storm", True)) for s in range(1, 57)] + [("storm", storm_a(s, TAGS[s % 8])) for s in range(1, 57)]
    N = {}
    for d, m in J:
        e = SimulationEngine(copy.deepcopy(m), record_replay=False); e.get_init_config(); e.get_observation(); e.step([])
        q = ROOT / "lab" / "maps" / d; q.mkdir(parents=True, exist_ok=True); (q / f"{m['id']}.json").write_text(json.dumps(m), encoding="utf-8"); N[d] = N.get(d, 0) + 1
    print(N)
