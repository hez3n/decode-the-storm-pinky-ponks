"""Decode the Storm controller: online vehicle routing with an exact step model.

Every drone keeps a plan (pick-ups, drops, charge stops). Plans are scored in final score points by a
simulator that copies the engine's movement, wind, storm, no-fly, battery and pad rules. New orders are
inserted where they add the most points; a bounded ruin-and-recreate search improves the plans each tick.
"""
from __future__ import annotations

import math
import random

from skyfleet.helpers import DRONE_SPECS, segment_intersects_circle

P = {
    "LAM": 0.06,        # points one drone-tick is worth (opportunity cost)
    "LAM_S": 0.8, "LAM_R": 1.1, "LAM_H": 1.6,
    "ETA": 0.0, "IDLE": 0.1, "LMIN": 0.02, "LMAX": 0.25,   # price of drone time adapts to how idle a class is
    "T1": 190, "T2": 230, "WE": 0.2,   # the price fades from 1 to WE between ticks T1 and T2 (few orders spawn late)
    "NXT": 1,           # 1: stop on the side of a drop/dock circle that faces the next stop
    "BATV": 0.8,        # share of LAM/9 that one unit of battery left at the end is worth
    "CB": 0.012,        # efficiency points lost per battery unit
    "CW": 0.0003,       # efficiency points gained per unit of useful work
    "MARGIN": 4.0,      # battery left on arrival at a hub
    "EJECT": 0.7,       # share of search rounds that push orders out for a better one
    "MSOFT": 1.0,       # the same margin once the trip is under way
    "MWIND": 0.4,       # extra battery per tick flown beyond the wind forecast
    "MEMO": 3,          # ticks for which a failed search move is not repeated
    "NEAR": 4,          # drones tried per order inside the local search
    "DISC": 0.0,        # discount per tick on value planned for later, because plans change
    "HYS": 0.0,         # points a re-plan must gain before it replaces the current plan
    "HUBV": 0.0,        # pull towards hubs with more demand than drones (ticks)
    "ITERS": 60,        # local-search rounds per tick
    "MAXLEN": 10,       # longest plan, in stops
    "RECON": 0.35,      # value of a hidden order relative to an average visible one
    "OUT": 0.5,         # cost of ending at a blacked-out hub, share of LAM per tick
    "PADQ": 1.0,        # cost of ending at a crowded hub
    "ZHUB": 1,        # never plan to land at, or leave from, a hub while a no-fly zone covers it
    "TRACK": 1,       # follow each storm tick by tick when estimating a leg
    "TRKM": 1.0, "TRKD": [1.25], "TRKS": 0.3,   # its storm margin, detour widths, and the smallest saving worth looking for
    "SURG": 2,        # a surge that outlives the usual 55 ticks is assumed to last this much longer
    "SAFEX": 1,       # point-of-no-return check with the step simulator
    "WTICK": 12000, "WBASE": 90000, "WRATE": 3000,   # search stops at these evaluation counts (per tick, per game)
    "TOPN": 10,         # unplanned orders retried per tick
    "SEED": 20261228,
    "FLEET": None,
    "MIX": [0.35, 0.5, 0.15],
}
CLS = ("SCOUT", "RUNNER", "HEAVY")
PW = {"STANDARD": 1.0, "URGENT": 2.0, "CRITICAL": 4.0}
END = 240
INF = float("inf")
CH = 100000             # item code of a charge stop is CH + hub index


class World:
    """Forecast of wind, storms, no-fly zones and power for every future tick."""

    def __init__(self, state, surge_start):
        t = state["tick"]
        self.t = t
        sched = [(t, state["wind"]["vx"], state["wind"]["vy"])]
        sched += sorted((w["tick"], w["vx"], w["vy"]) for w in state["wind_forecast"])
        n = END + 90
        self.wx = [0.0] * n
        self.wy = [0.0] * n
        k = 0
        for i in range(t, n):
            while k + 1 < len(sched) and sched[k + 1][0] <= i:
                k += 1
            self.wx[i] = 0.35 * sched[k][1]
            self.wy[i] = 0.35 * sched[k][2]
        self.cx = [0.0] * (n + 1)
        self.cy = [0.0] * (n + 1)
        self.wm = 0.0
        for i in range(n):
            self.cx[i + 1] = self.cx[i] + self.wx[i]
            self.cy[i + 1] = self.cy[i] + self.wy[i]
            self.wm = max(self.wm, math.hypot(self.wx[i], self.wy[i]))
        self.st = [()] * n
        cur = []
        for s in state["storms"]:
            cur.append([s["x"], s["y"], s["vx"], s["vy"], s["radius"], s["base_radius"], s["target_radius"],
                        s["surge_status"], surge_start.get(s["id"], (t, False))])
        self.st[t] = tuple((c[0], c[1], c[4]) for c in cur)
        for i in range(t + 1, n):
            row = []
            for c in cur:
                nx = c[0] + c[2] + self.wx[i] * (0.15 / 0.35)
                ny = c[1] + c[3] + self.wy[i] * (0.15 / 0.35)
                if nx < 0.0:
                    nx = -nx
                    c[2] = abs(c[2])
                elif nx > 1000.0:
                    nx = 2000.0 - nx
                    c[2] = -abs(c[2])
                if ny < 0.0:
                    ny = -ny
                    c[3] = abs(c[3])
                elif ny > 1000.0:
                    ny = 2000.0 - ny
                    c[3] = -abs(c[3])
                c[0] = max(0.0, min(1000.0, nx))
                c[1] = max(0.0, min(1000.0, ny))
                r = c[5]
                if c[7] != "CALM":
                    s0, falling = c[8][:2]
                    if falling:
                        r = max(c[5], c[4] - (c[6] - c[5]) / 5.0 * (i - t))
                    elif i <= max(s0 + 55, t + P["SURG"]):
                        r = c[5] + (c[6] - c[5]) * max(0.0, min(1.0, (i - s0) / 5.0))
                row.append((c[0], c[1], r))
            self.st[i] = tuple(row)
        self.nfz = [(z["x"], z["y"], z["radius"], z["start_tick"], z["end_tick"])
                    for z in sorted(state["no_fly_zones"], key=lambda z: z["id"])]


class Drone:
    __slots__ = ("id", "i", "c", "x", "y", "bat", "maxb", "cap", "w", "cargo", "hub", "node", "alive", "plan",
                 "score", "info", "ver", "status")


class SkyFleetController:
    STRICT = False

    # ------------------------------------------------------------------ draft
    def select_fleet(self, config):
        try:
            d = self._draft(config)
            cost = sum(int(config["drone_specs"][e["drone_class"]]["cost"]) for e in d)
            if d and len(d) <= int(config["max_fleet_size"]) and cost <= int(config["fleet_budget"]):
                return d
        except Exception:
            if self.STRICT:
                raise
        return None

    def _draft(self, config):
        budget = int(config["fleet_budget"])
        mx = int(config["max_fleet_size"])
        cost = [int(config["drone_specs"][c]["cost"]) for c in CLS]
        if P["FLEET"]:
            cnt = list(P["FLEET"])
        else:
            mix = P["MIX"]
            best = None
            for h in range(0, 8):
                for r in range(0, 12):
                    left = budget - h * cost[2] - r * cost[1]
                    if left < 0:
                        break
                    s = min(left // cost[0], mx - h - r)
                    if s < 0:
                        continue
                    spent = s * cost[0] + r * cost[1] + h * cost[2]
                    dev = sum(abs(n * c / budget - m) for n, c, m in zip((s, r, h), cost, mix))
                    key = (dev + 3.0 * (budget - spent) / budget, h, r)
                    if best is None or key < best[0]:
                        best = (key, [s, r, h])
            cnt = best[1]
        while sum(a * b for a, b in zip(cnt, cost)) > budget or sum(cnt) > mx:
            k = max(range(3), key=lambda j: (cnt[j], -j))
            cnt[k] -= 1
        hubs = config["hubs"]
        load = {h["id"]: 0.0 for h in hubs}
        out = []
        for k in (2, 1, 0):
            for _ in range(cnt[k]):
                h = min(hubs, key=lambda q: ((load[q["id"]] + 1.0) / (1.0 + 0.35 * q["charge_pads"]), q["id"]))
                load[h["id"]] += 1.0
                out.append({"drone_class": CLS[k], "home_hub": h["id"]})
        return out

    # ------------------------------------------------------------------- init
    def __init__(self, config):
        self.rng = random.Random(P["SEED"])
        self.hubs = config["hubs"]
        self.H = len(self.hubs)
        self.hidx = {h["id"]: i for i, h in enumerate(self.hubs)}
        self.pads = [int(h["charge_pads"]) for h in self.hubs]
        self.nx = [float(h["x"]) for h in self.hubs]
        self.ny = [float(h["y"]) for h in self.hubs]
        self.sp = [float(DRONE_SPECS[c]["max_speed"]) for c in CLS]
        self.bd = [float(DRONE_SPECS[c]["base_drain"]) for c in CLS]
        self.sr = [float(DRONE_SPECS[c]["sensor_radius"]) - 1.0 for c in CLS]
        self.mb = [float(DRONE_SPECS[c]["max_battery"]) for c in CLS]
        self.rad = [[24.9] * self.H for _ in CLS]
        self.work = 0
        self.steps = 0
        self.lam = [P["LAM"] * P["LAM_S"], P["LAM"] * P["LAM_R"], P["LAM"] * P["LAM_H"]]
        self.cum = [0.0]
        for i in range(END + 90):
            f = max(0.0, min(1.0, (i - P["T1"]) / float(max(1, P["T2"] - P["T1"]))))
            self.cum.append(self.cum[-1] + 1.0 + (P["WE"] - 1.0) * f)
        self.tried = {}
        self.onode = {}
        self.pull = [0.0] * self.H
        self.spawnhub = [-1] * self.H
        self.od = [None] * self.H
        self.recon = {}
        self.drones = {}
        self.world = None
        self.sig = None
        self.cache = [{}, {}, {}]
        self.surge = {}
        self.black = {}
        for b in config["initial_hub_blackouts"]:
            self.black[b["id"]] = (self.hidx[b["hub_id"]], b["start_tick"], b["end_tick"])
        self.nhid = sum(z["hidden_order_count"] for z in config["initial_recon_zones"])
        for z in config["initial_recon_zones"]:
            k = len(self.nx)
            self.recon[z["id"]] = k
            self.nx.append(float(z["x"]))
            self.ny.append(float(z["y"]))
            self.spawnhub.append(-1)
            for c in range(3):
                self.rad[c].append(self.sr[c])
            self.od.append({"id": z["id"], "rec": True, "a": z["active_tick"], "e": z["expire_tick"],
                            "n": z["hidden_order_count"], "w": 0.0, "hub": -1, "own": None, "on": True, "val": 0.0})
        self.seen_val = 0.0
        self.seen_n = 0
        self.t = 0
        self.K = 1.0 / 44000.0
        self.occ = [[0] * (END + 90) for _ in range(self.H)]
        self.ins = {}

    # --------------------------------------------------------------- movement
    def _sim(self, x, y, pts, R, t0, c, stay, lim=INF, lam=0.0, cb=0.0, nxt=None):
        """Fly through pts exactly as the engine would. Returns ticks, fuel, fuel per kg, no-fly hits, first aim.
        Gives up once the cost lam*ticks + cb*fuel + 7*hits passes lim."""
        W = self.world
        wx, wy, cx, cy, st, nfz = W.wx, W.wy, W.cx, W.cy, W.st, W.nfz
        s = self.sp[c]
        smax = s + W.wm
        reach = smax + 1.0
        base = self.bd[c]
        t = t0
        fb = fw = 0.0
        hits = 0
        aim = None
        k = 0
        last = len(pts) - 1
        sqrt = math.sqrt
        gx, gy = pts[0]
        r = R if last == 0 else 5.0
        while True:
            dx = gx - x
            dy = gy - y
            d = sqrt(dx * dx + dy * dy)
            if d <= r:
                if k == last:
                    break
                k += 1
                gx, gy = pts[k]
                r = R if k == last else 5.0
                continue
            if (t - t0 + (d - r) / smax) * lam + fb * cb + hits * 7.0 > lim or t - t0 > 70 or t > END + 40:
                return (99, INF, 0.0, 99, aim)
            n = int((d - r) / smax)
            if n < 1:
                n = 1
            x0 = dx + cx[t]
            y0 = dy + cy[t]
            while True:
                ex = x0 - cx[t + n]
                ey = y0 - cy[t + n]
                m = ex * ex + ey * ey
                q = n * s + r
                if m <= q * q or n > 60:
                    break
                n += 1
            m = sqrt(m)
            f = (m - r + 0.15) / (m * n) if m > r - 0.15 and m > 1e-9 else 0.0
            ax = ex * f
            ay = ey * f
            if nxt is not None and k == last:
                qx = nxt[0] - gx
                qy = nxt[1] - gy
                q = sqrt(qx * qx + qy * qy)
                if q > 1.0:
                    top = min(q, r - 0.3)
                    for j in (1.0, 0.75, 0.5, 0.25, 0.0, -0.3):
                        ux = ex + qx / q * top * j
                        uy = ey + qy / q * top * j
                        if ux * ux + uy * uy <= (n * s - 0.05) ** 2:
                            ax = ux / n
                            ay = uy / n
                            break
            sl = s
            near = None
            for q in st[t]:
                hx = q[0] - x
                hy = q[1] - y
                dd = hx * hx + hy * hy
                rr = q[2] + reach
                if dd <= rr * rr:
                    if near is None:
                        near = []
                    near.append((hx, hy, q[2] + 0.02))
                    if dd <= q[2] * q[2]:
                        sl = s * 0.55
            nz = None
            for z in nfz:
                if z[3] <= t <= z[4]:
                    hx = z[0] - x
                    hy = z[1] - y
                    dd = hx * hx + hy * hy
                    rr = z[2] + reach
                    if dd <= rr * rr:
                        if nz is None:
                            nz = [1.0]
                        nz.append((hx, hy, z[2] + 0.02))
                        if dd <= z[2] * z[2]:
                            nz[0] = 0.5
            if nz is not None:
                sl *= nz[0]
            al = sqrt(ax * ax + ay * ay)
            if al > sl:
                ax *= sl / al
                ay *= sl / al
            if aim is None:
                aim = (max(0.0, min(1000.0, x + ax)), max(0.0, min(1000.0, y + ay)))
            nx = x + ax + wx[t]
            ny = y + ay + wy[t]
            if nx < 0.0:
                nx = 0.0
            elif nx > 1000.0:
                nx = 1000.0
            if ny < 0.0:
                ny = 0.0
            elif ny > 1000.0:
                ny = 1000.0
            vx = nx - x
            vy = ny - y
            v2 = vx * vx + vy * vy
            mult = 1.0
            if near is not None:
                for hx, hy, rr in near:
                    u = (hx * vx + hy * vy) / v2 if v2 > 1e-12 else 0.0
                    u = 0.0 if u < 0.0 else 1.0 if u > 1.0 else u
                    hx -= u * vx
                    hy -= u * vy
                    if hx * hx + hy * hy <= rr * rr:
                        mult = 2.4
                        break
            fb += mult * (base + 0.035 * sqrt(v2))
            fw += mult * 0.12
            if nz is not None:
                for j in range(1, len(nz)):
                    hx, hy, rr = nz[j]
                    u = (hx * vx + hy * vy) / v2 if v2 > 1e-12 else 0.0
                    u = 0.0 if u < 0.0 else 1.0 if u > 1.0 else u
                    hx -= u * vx
                    hy -= u * vy
                    if hx * hx + hy * hy <= rr * rr:
                        fb += 6.0
                        hits += 1
                        break
            x = nx
            y = ny
            t += 1
        if stay:
            for z in nfz:
                if z[3] <= t <= z[4] and math.hypot(x - z[0], y - z[1]) <= z[2] + 0.02:
                    hits += 1
                    break
        return (t - t0, fb, fw, hits, aim)

    def _near(self, x, y, ex, ey, t0, n):
        """Hazards that may touch the straight flight."""
        W = self.world
        out = []
        for z in W.nfz:
            if z[3] <= t0 + n + 1 and z[4] >= t0 and segment_intersects_circle(x, y, ex, ey, z[0], z[1], z[2] + 6.0):
                out.append((z[0], z[1], z[2] + 5.0, 1))
        a = W.st[t0]
        b = W.st[min(t0 + n, END + 80)]
        for p, q in zip(a, b):
            mx = 0.5 * (p[0] + q[0])
            my = 0.5 * (p[1] + q[1])
            rr = max(p[2], q[2])
            sp = 0.5 * math.hypot(p[0] - q[0], p[1] - q[1])
            if segment_intersects_circle(x, y, ex, ey, mx, my, rr + sp + 4.0):
                out.append((mx, my, rr + 5.0, 0))
        return out

    def _path(self, x, y, bx, by, R, t0, c, stay, haz, tries=6):
        """Best way round or through hazards: straight, or via one waypoint on a ring round a hazard."""
        lam = self.lam[c]
        cb = P["CB"] + lam * 0.6 / 9.0
        s = self.sp[c] + self.world.wm
        r0 = self._sim(x, y, [(bx, by)], R, t0, c, stay)
        best = r0
        bc = r0[0] * lam + r0[1] * cb + r0[3] * 7.0
        if r0[3] == 0 and r0[2] <= 0.121 * r0[0]:
            return best
        cand = []
        for hx, hy, hr, _ in haz:
            dirs = [(bx - x, by - y), (hx - x, hy - y)]
            for dx, dy in dirs:
                m = math.hypot(dx, dy)
                if m < 1e-6:
                    continue
                for g in (1.04, 1.12, 1.25, 1.45, 1.8):
                    for sg in (1.0, -1.0):
                        wx = hx - dy / m * hr * g * sg
                        wy = hy + dx / m * hr * g * sg
                        if 2.0 < wx < 998.0 and 2.0 < wy < 998.0:
                            cand.append((math.hypot(wx - x, wy - y) + math.hypot(bx - wx, by - wy), wx, wy))
        cand.sort()
        done = 0
        for ln, wx, wy in cand:
            lb = (ln - R) / s
            if lb * lam + lb * (self.bd[c] + 0.035 * self.sp[c]) * cb >= bc or done >= tries:
                break
            done += 1
            r = self._sim(x, y, [(wx, wy), (bx, by)], R, t0, c, stay, bc, lam, cb)
            cc = r[0] * lam + r[1] * cb + r[3] * 7.0
            if cc < bc - 1e-9:
                bc = cc
                best = r
        return best

    def _fly(self, x, y, b, t0, c):
        """(ticks, fuel, fuel per kg, hits) from a point to node b."""
        W = self.world
        bx = self.nx[b]
        by = self.ny[b]
        R = self.rad[c][b]
        dx = bx - x
        dy = by - y
        d = math.hypot(dx, dy)
        if d <= R:
            return (0, 0.0, 0.0, 0)
        s = self.sp[c]
        cx = W.cx
        cy = W.cy
        n = max(1, int((d - R) / (s + W.wm)))
        x0 = dx + cx[t0]
        y0 = dy + cy[t0]
        while n < 80:
            ex = x0 - cx[t0 + n]
            ey = y0 - cy[t0 + n]
            q = n * s + R
            if ex * ex + ey * ey <= q * q:
                break
            n += 1
        f = 1.0 - R / d
        L = d - R
        base = self.bd[c]
        fb = n * base + 0.035 * L
        fw = 0.12 * n
        if not W.nfz and not W.st[t0]:
            return (n, fb, fw, 0)
        return self._around(x, y, x + dx * f, y + dy * f, L, n, fb, fw, t0, c, b)

    def _around(self, x, y, ex, ey, L, n, fb, fw, t0, c, b):
        """Closed-form cost of hazards on a straight flight: go round (tangent path) or cross."""
        W = self.world
        ux = (ex - x) / L if L > 1e-9 else 0.0
        uy = (ey - y) / L if L > 1e-9 else 0.0
        extra = 0.0
        hits = 0
        for z in W.nfz:
            if z[3] > t0 + n + 1 or z[4] < t0:
                continue
            hx = z[0] - x
            hy = z[1] - y
            rr = z[2] + 3.0
            u = hx * ux + hy * uy
            p2 = hx * hx + hy * hy - u * u
            if P["ZHUB"] and p2 + u * u <= (z[2] + 0.02) ** 2:
                out = u + math.sqrt(max(0.0, z[2] * z[2] - p2))
                if z[4] >= t0 and z[3] <= t0 + min(n, int(out / max(1.0, L / n) + 1.0)):
                    hits += 1
                continue
            if p2 >= rr * rr:
                continue
            half = math.sqrt(rr * rr - p2)
            a = u - half
            e = u + half
            if e < 0.0 or a > L:
                continue
            if t0 + max(0.0, a) / L * n - 1 > z[4] or t0 + min(L, e) / L * n + 1 < z[3]:
                continue
            if e > L and math.hypot(ex - z[0], ey - z[1]) <= z[2]:
                if z[3] <= t0 + n + 1 and t0 + n <= z[4]:
                    hits += 1
                continue
            extra += self._tangent(hx, hy, ex - z[0], ey - z[1], rr + 2.0) - L
        lam = self.lam[c]
        cb = P["CB"] + lam * 0.6 / 9.0
        s = L / n if n else 1.0
        xt = 0.0
        tr = t0 + n
        if P["TRACK"] and W.st[t0]:
            q = self._ride_storms(x, y, ex, ey, L, n, s, t0, c, lam, cb)
            if q is not None:
                xt = q[0]
                fb += q[1]
                fw += q[2]
        for j, q in enumerate(W.st[t0]) if not P["TRACK"] else ():
            m = W.st[t0 + n // 2][j]
            hx = m[0] - x
            hy = m[1] - y
            u = hx * ux + hy * uy
            u = 0.0 if u < 0.0 else L if u > L else u
            if (hx - u * ux) ** 2 + (hy - u * uy) ** 2 > (m[2] + 6.0 * n + 5.0) ** 2:
                continue
            m = W.st[min(tr, t0 + int(u / L * n + 0.5))][j]
            hx = m[0] - x
            hy = m[1] - y
            rr = m[2] + 2.0
            u = hx * ux + hy * uy
            p2 = hx * hx + hy * hy - u * u
            if p2 >= rr * rr:
                continue
            half = math.sqrt(rr * rr - p2)
            a = max(0.0, u - half)
            e = min(L, u + half)
            if e <= a:
                continue
            tin = (e - a) / s
            dt = tin * 0.818
            per = self.bd[c] + 0.12
            df = (tin + dt) * per * 2.4 - tin * per + 1.4 * 0.035 * (e - a) + 2.0
            din = hx * hx + hy * hy <= rr * rr
            eout = math.hypot(ex - m[0], ey - m[1]) > rr
            if not din and eout:
                g = max(0.0, self._tangent(hx, hy, ex - m[0], ey - m[1], rr + 3.0) - L)
                if g / s * (lam + cb * self.bd[c]) + 0.035 * g * cb < dt * lam + df * cb:
                    extra += g
                    continue
            xt += dt
            fb += df
            fw += 0.12 * (tin * 1.4 + dt * 2.4)
        if extra > 0.0:
            xt += extra / s
            fb += 0.035 * extra
        if xt > 0.0:
            k = int(xt + 0.6)
            n += k
            if extra > 0.0:
                fb += extra / s * self.bd[c]
                fw += 0.12 * extra / s
        return (n, fb, fw, hits)

    def _ride(self, x, y, pts, s, t0, c, lim, lam, cb, js):
        """Fly straight lines through pts at ground speed s among the moving storms: (ticks, fuel, fuel per kg, first storm hit)."""
        st = self.world.st
        self.steps += 1
        base = self.bd[c]
        slow = max(3.0, s - 0.45 * self.sp[c])
        mg = P["TRKM"]
        ex, ey = pts[-1]
        i = 0
        fb = fw = 0.0
        hit = None
        gx, gy = pts[0]
        k = 0
        while i < 60:
            dx = gx - x
            dy = gy - y
            d = math.sqrt(dx * dx + dy * dy)
            if d < 0.5:
                k += 1
                if k == len(pts):
                    break
                gx, gy = pts[k]
                continue
            v = s
            near = None
            row = st[t0 + i]
            for j in js:
                m = row[j]
                hx = m[0] - x
                hy = m[1] - y
                q = hx * hx + hy * hy
                u = m[2] + s + mg
                if q <= u * u:
                    if near is None:
                        near = [(hx, hy, m)]
                    else:
                        near.append((hx, hy, m))
                    if q <= m[2] * m[2]:
                        v = slow
            if v > d:
                v = d
            ux = dx / d
            uy = dy / d
            mult = 1.0
            for hx, hy, m in near or ():
                u = hx * ux + hy * uy
                u = 0.0 if u < 0.0 else v if u > v else u
                if (hx - u * ux) ** 2 + (hy - u * uy) ** 2 <= (m[2] + mg) ** 2:
                    mult = 2.4
                    if hit is None:
                        hit = m
                    break
            fb += mult * (base + 0.035 * v)
            fw += 0.12 * mult
            x += ux * v
            y += uy * v
            i += 1
            if i * lam + fb * cb > lim:
                break
        return i, fb, fw, hit

    def _ride_storms(self, x, y, ex, ey, L, n, s, t0, c, lam, cb):
        """Extra (ticks, fuel, fuel per kg) that moving storms add to a straight leg, by the best of crossing and four detours."""
        st = self.world.st
        a = st[t0]
        b = st[t0 + n]
        js = []
        for j in range(len(a)):
            p = a[j]
            q = b[j]
            rr = max(p[2], q[2]) + 0.5 * math.hypot(p[0] - q[0], p[1] - q[1]) + 6.0
            mx = 0.5 * (p[0] + q[0]) - x
            my = 0.5 * (p[1] + q[1]) - y
            u = (mx * (ex - x) + my * (ey - y)) / (L * L) if L > 1e-6 else 0.0
            u = 0.0 if u < 0.0 else 1.0 if u > 1.0 else u
            if (mx - u * (ex - x)) ** 2 + (my - u * (ey - y)) ** 2 <= rr * rr:
                js.append(j)
        if not js:
            return None
        best = self._ride(x, y, ((ex, ey),), s, t0, c, INF, lam, cb, js)
        if best[3] is None:
            return None
        m = best[3]
        bc = best[0] * lam + best[1] * cb
        ux = (ex - x) / L if L > 1e-6 else 1.0
        uy = (ey - y) / L if L > 1e-6 else 0.0
        if bc - n * lam - (n * self.bd[c] + 0.035 * L) * cb < P["TRKS"]:
            sides = ()
        else:
            sides = (1.0, -1.0) if (m[1] - y) * ux - (m[0] - x) * uy < 0.0 else (-1.0, 1.0)
        for g in P["TRKD"]:
            for sg in sides:
                wx = m[0] - uy * (m[2] + 4.0) * g * sg
                wy = m[1] + ux * (m[2] + 4.0) * g * sg
                if 2.0 < wx < 998.0 and 2.0 < wy < 998.0:
                    q = self._ride(x, y, ((wx, wy), (ex, ey)), s, t0, c, bc, lam, cb, js)
                    qc = q[0] * lam + q[1] * cb
                    if qc < bc - 1e-9:
                        bc = qc
                        best = q
        return max(0, best[0] - n), max(0.0, best[1] - n * self.bd[c] - 0.035 * L), max(0.0, best[2] - 0.12 * n)

    @staticmethod
    def _tangent(hx, hy, gx, gy, r):
        """Length of the shortest path round a circle of radius r. (hx, hy): start to centre, (gx, gy): centre to end."""
        da = math.hypot(hx, hy)
        db = math.hypot(gx, gy)
        if da < 1e-6 or db < 1e-6:
            return 2.0 * r
        co = -(hx * gx + hy * gy) / (da * db)
        th = math.acos(max(-1.0, min(1.0, co)))
        if da > r:
            th -= math.acos(r / da)
        if db > r:
            th -= math.acos(r / db)
        return (math.sqrt(da * da - r * r) if da > r else 0.0) + (math.sqrt(db * db - r * r) if db > r else 0.0) + r * max(0.0, th)

    def _leg(self, c, a, b, t):
        if a == b:
            return (0, 0.0, 0.0, 0)
        key = (a * 1024 + b) * 512 + t
        r = self.cache[c].get(key)
        if r is None:
            r = self._fly(self.nx[a], self.ny[a], b, t, c)
            self.cache[c][key] = r
        return r

    # ------------------------------------------------------------------ value
    def _pts(self, o, t, first):
        """Points for delivering order o at tick t when it was first loaded at tick `first`."""
        if t >= END or t > o["e"]:
            return 0.0
        v = o["val"] * self.K
        if o["dec"] > 0.0 and t > first:
            v *= max(0.35, 1.0 - o["dec"] * (t - first))
        if t <= o["dl"]:
            return v * (700.0 + (60.0 * (o["dl"] - t) / o["span"] if o["pw"] > 1.0 else 0.0)) + o["work"]
        return v * 225.0 + o["work"]

    # -------------------------------------------------------------- evaluator
    def _segment(self, dr, items, i, node, t, bat, w, pos, first):
        """Fly drops from items[i] until the next hub stop. Returns None if impossible, else
        (t, bat, w, value, hub, next index, fuel, slack battery)."""
        c = dr.c
        od = self.od
        lam = self.lam[c]
        val = 0.0
        n = len(items)
        fuel = 0.0
        mg = P["MARGIN"] if pos is None else P["MSOFT"]
        cache = self.cache[c]
        disc = P["DISC"]
        now = self.t
        while i < n and items[i] < 0:
            if t >= END:
                return None
            k = -items[i]
            o = od[k]
            if pos is not None:
                r = pos[k] if k in pos else None
                if r is None:
                    r = self._fly(dr.x, dr.y, k, t, c)
                    pos[k] = r
            else:
                r = cache.get((node * 1024 + k) * 512 + t)
                if r is None:
                    r = self._leg(c, node, k, t)
            if r[3]:
                return None
            pos = None
            t += r[0]
            fuel += r[1] + r[2] * w
            node = k
            if o.get("rec"):
                if t - 1 < o["a"] or t - 1 > o["e"]:
                    return None
                val += o["val"] * (0.4 + 0.6 * max(0.0, min(1.0, (215 - t) / 150.0)))
            else:
                if t > o["e"] or t >= END:
                    return None
                f0 = o["fl"]
                val += self._pts(o, t, first if f0 is None else f0) * (1.0 - disc * (t - now))
                fuel += 0.3
                w -= o["w"]
                t += 1
            i += 1
        if i < n:
            it = items[i]
            hub = it - CH if it >= CH else od[it]["hub"]
            r = (pos.get(hub) or self._fly(dr.x, dr.y, hub, t, c)) if pos is not None else self._leg(c, node, hub, t)
            if pos is not None:
                pos[hub] = r
            if r[3]:
                return None
            fu = fuel + r[1] + r[2] * w
            return (t + r[0], bat - fu, w, val, hub, i, fu, bat - fu - mg - (P["MWIND"] * max(0, t + r[0] - self.t - 20) if mg > 2.0 else 0.0))
        best = None
        cum = self.cum
        fc = P["CB"] + lam * P["BATV"] / 9.0
        for hub in range(self.H):
            if pos is not None:
                r = pos.get(hub)
                if r is None:
                    r = self._fly(dr.x, dr.y, hub, t, c)
                    pos[hub] = r
            else:
                r = cache.get((node * 1024 + hub) * 512 + t)
                if r is None:
                    r = self._leg(c, node, hub, t)
            f = fuel + r[1] + r[2] * w
            ta = t + r[0]
            sl = bat - f - mg - (P["MWIND"] * max(0, ta - self.t - 20) if mg > 2.0 else 0.0)
            if r[3] and P["ZHUB"]:
                sl = min(sl, -30.0)
            cost = lam * (cum[ta if ta < END else END] - cum[t if t < END else END]) + f * fc + r[3] * 7.0
            if best is not None and sl >= 0.0 and cost >= best[0] + 1.0:
                continue
            cost += self._hubcost(hub, ta) * lam
            if sl < 0.0:
                cost += 1000.0 - sl
            if best is None or cost < best[0]:
                best = (cost, hub, ta, f, sl)
        cost, hub, ta, f, sl = best
        if ta >= END - 1:
            hov = bat - fuel - 0.6 * max(0, END - t) - 1.5
            if hov > sl:
                return (min(ta, END), bat - fuel, w, val, hub, i, fuel, hov)
        return (ta, bat - f, w, val, hub, i, f, sl)

    def _hubcost(self, h, t):
        if t >= END:
            return 0.0
        e = self.outage(h, t)
        c = self.pull[h] + (P["OUT"] * min(15, e - t + 1) if e >= t else 0.0)
        q = self.occ[h][t] - self.pads[h]
        if q >= 0:
            c += P["PADQ"] * (q + 1)
        return c

    def outage(self, h, t):
        for b in self.blist:
            if b[0] == h and b[1] <= t <= b[2]:
                return b[2]
        return -1

    def _eval(self, dr, items, full=False):
        """Score a plan in points. Returns (score, info) or None when it is infeasible."""
        self.work += 1 + 3 * self.steps
        self.steps = 0
        c = dr.c
        od = self.od
        t = self.t
        bat = dr.bat
        w = dr.w
        lam = self.lam[c]
        n = len(items)
        i = 0
        val = 0.0
        fuel = 0.0
        chg = []
        node = dr.hub
        kfirst = 0
        t0 = t
        end_hub = node
        first_seg = True
        # cargo that is on board but not in the plan is dropped at the first hub (one UNLOAD tick)
        sw = 0.0
        for k in dr.cargo:
            if od[k] is not None and -k not in items:
                sw += od[k]["w"]
        if node >= 0 and sw > 0.0 and n:
            t += 1
            w = max(0.0, w - sw)
            sw = 0.0
        if node < 0:
            r = self._segment(dr, items, 0, -1, t, bat, w, dr.node, 0)
            if r is None or r[7] < 0.0:
                if not (full and n == 0 and r is not None):
                    return None
            t, bat, w, v, node, i, f, sl = r
            val += v
            fuel += f
            end_hub = node
            first_seg = False
            if i >= n:
                return self._close(dr, val, fuel, t, t0, bat, chg, kfirst, end_hub)
            if sw > 0.0:
                t += 1
                w = max(0.0, w - sw)
        while i < n:
            it = items[i]
            load = 0
            add = 0.0
            if it >= CH and it - CH == node:
                i += 1
            while i < n and 0 < items[i] < CH and od[items[i]]["hub"] == node:
                add += od[items[i]]["w"]
                if od[items[i]]["rel"] > t:
                    t = od[items[i]]["rel"]
                i += 1
                load = 1
            if load == 0 and it > 0 and not (it >= CH and it - CH == node):
                node2 = it - CH if it >= CH else od[it]["hub"]
                r = self._leg(c, node, node2, t)
                seg = None
                need = r[1] + r[2] * w
                if r[3]:
                    return None
                if node2 == node:
                    return None
                short = need + P["MARGIN"] - bat
                if short > 0.0:
                    q = self._charge(node, t, short, bat, dr.maxb, chg)
                    if q is None:
                        return None
                    if first_seg:
                        kfirst = q[0] - t
                    t, bat = q
                    r = self._leg(c, node, node2, t)
                    if r[3]:
                        return None
                t += r[0]
                bat -= r[1] + r[2] * w
                fuel += r[1] + r[2] * w
                node = node2
                end_hub = node
                first_seg = False
                if t >= END:
                    return None
                continue
            w += add
            if w > dr.cap + 1e-6:
                return None
            r = self._segment(dr, items, i, node, t + load, bat, w, None, t)
            if r is None:
                return None
            if r[7] < 0.0:
                tries = 0
                nc = len(chg)
                tt = t
                bb = bat
                sh = -r[7]
                while True:
                    q = self._charge(node, tt, sh, bb, dr.maxb, chg)
                    if q is None:
                        return None
                    tt, bb = q
                    r = self._segment(dr, items, i, node, tt + load, bb, w, None, tt)
                    if r is None:
                        return None
                    if r[7] >= 0.0:
                        break
                    tries += 1
                    sh = -r[7]
                    if tries > 3:
                        return None
                if first_seg:
                    kfirst = tt - t
                t = tt
            first_seg = False
            t, bat, w, v, node, i, f, sl = r
            val += v
            fuel += f
            end_hub = node
        return self._close(dr, val, fuel, t, t0, bat, chg, kfirst, end_hub)

    def _close(self, dr, val, fuel, t, t0, bat, chg, kfirst, hub):
        lam = self.lam[dr.c]
        te = min(t, END)
        # battery at the end is only worth something while there is time left to use it
        bv = lam * P["BATV"] / 9.0 * min(1.0, max(0.0, (END - te) / 25.0))
        sc = val - lam * (self.cum[te] - self.cum[t0]) - fuel * P["CB"] + bv * (bat - dr.bat) - lam * self._hubcost(hub, min(t, END))
        return (sc, (chg, kfirst, hub, t, bat))

    def _charge(self, h, t, short, bat, maxb, chg):
        """Charge until `short` more units are in the battery, respecting power and pads. Returns (tick, battery)."""
        if bat + short > maxb + 1e-9:
            return None
        need = bat + short
        occ = self.occ[h]
        pads = self.pads[h]
        lim = t + 45
        while bat < need - 1e-9:
            if t >= END or t > lim:
                return None
            e = self.outage(h, t)
            if e >= 0:
                t = e + 1
                continue
            if occ[t] < pads:
                bat = min(maxb, bat + 9.0)
                chg.append((h, t))
            t += 1
        return (t, bat)

    # ------------------------------------------------------------ plan search
    def _mark(self, dr, sign):
        if dr.info is not None:
            for h, t in dr.info[0]:
                self.occ[h][t] += sign

    def _set(self, dr, plan, res):
        self._mark(dr, -1)
        dr.plan = plan
        dr.score, dr.info = res
        dr.ver += 1
        self._mark(dr, 1)

    def _best_insert(self, dr, k):
        """Cheapest place for order k in the plan of dr: (gain, plan, result) or None."""
        o = self.od[k]
        if o["own"] is not None and o["own"] != dr.id:
            return None
        plan = dr.plan
        n = len(plan)
        if n + 2 > P["MAXLEN"] or o["w"] > dr.cap:
            return None
        if not o.get("rec"):
            v = self.sp[dr.c] + self.world.wm
            if o["on"]:
                q = (math.hypot(self.nx[k] - dr.x, self.ny[k] - dr.y) - 20.0) / v
            else:
                h = o["hub"]
                q = (max(0.0, math.hypot(self.nx[h] - dr.x, self.ny[h] - dr.y) - 25.0) + math.hypot(self.nx[k] - self.nx[h], self.ny[k] - self.ny[h]) - 45.0) / v + 1.0
            if self.t + q > o["e"] or self.t + q >= END:
                return None
        self._mark(dr, -1)
        best = None
        bs = dr.score + 1e-6
        ev = self._eval
        if o["on"]:
            for j in range(n + 1):
                p = plan[:j] + [-k] + plan[j:]
                r = ev(dr, p)
                if r is not None and r[0] > bs:
                    bs = r[0]
                    best = (p, r)
        else:
            hub = o["hub"]
            od = self.od
            for i in range(n + 1):
                # a pick-up only makes sense next to one at the same hub, at the start, or once cargo is out
                if i < n and i > 0 and plan[i] < 0 and 0 < plan[i - 1] < CH and od[plan[i - 1]]["hub"] != hub:
                    continue
                if i < n and 0 < plan[i] < CH and i > 0 and 0 < plan[i - 1] < CH and od[plan[i]]["hub"] == od[plan[i - 1]]["hub"]:
                    continue
                m = i
                while m < n and plan[m] > 0:
                    m += 1
                for j in range(i, min(n, max(m, i) + 3) + 1):
                    p = plan[:i] + [k] + plan[i:j] + [-k] + plan[j:]
                    r = ev(dr, p)
                    if r is not None and r[0] > bs:
                        bs = r[0]
                        best = (p, r)
        if best is None and (o["on"] or n <= 3) and not o.get("rec"):
            # long haul: try a charge stop on the way
            for h in range(self.H):
                for p in ([[CH + h, -k] + plan] if o["on"] else [[k, CH + h, -k] + plan, plan + [k, CH + h, -k]]):
                    r = ev(dr, p)
                    if r is not None and r[0] > bs:
                        bs = r[0]
                        best = (p, r)
        self._mark(dr, 1)
        if best is None:
            return None
        return (bs - dr.score, best[0], best[1])

    def _close_drones(self, k, act, m):
        """The m drones whose position or plan passes nearest to where order k starts."""
        o = self.od[k]
        b = k if o["on"] or o.get("rec") else o["hub"]
        x, y = self.nx[b], self.ny[b]
        nx, ny, od = self.nx, self.ny, self.od
        r = []
        for d in act:
            if d.cap < o["w"] or (o["own"] is not None and o["own"] != d.id):
                continue
            v = self.sp[d.c]
            q = math.hypot(d.x - x, d.y - y) / v + (0.0 if not d.plan else 4.0)
            u = 0.0
            for e in d.plan:
                u += 2.0
                p = -e if e < 0 else e - CH if e >= CH else od[e]["hub"]
                z = math.hypot(nx[p] - x, ny[p] - y) / v + u
                if z < q:
                    q = z
            r.append((q, d.i, d))
        r.sort()
        return [e[2] for e in r[:m]]

    def _insert_all(self, ks, noise=0.0, near=0):
        """Greedy insertion of orders, best gain first. Returns the orders that found no place."""
        act = [d for d in self.dl if d.alive]
        left = list(ks)
        who = {k: self._close_drones(k, act, near) if near else act for k in left}
        table = {}
        ins = self.ins
        while left:
            best = None
            for k in left:
                for d in who[k]:
                    key = (k, d.i)
                    e = table.get(key)
                    if e is None or e[0] != d.ver:
                        g = ins.get(key)
                        if g is not None and g[0] == d.ver and g[1] is None and g[2] > self.t:
                            e = (d.ver, None)
                        else:
                            e = (d.ver, self._best_insert(d, k))
                            if e[1] is None:
                                ins[key] = (d.ver, None, self.t + 4)
                        table[key] = e
                    if e[1] is not None:
                        g = e[1][0]
                        if noise:
                            g *= 1.0 + noise * (self.rng.random() - 0.5)
                        if best is None or g > best[0]:
                            best = (g, k, d, e[1])
            if best is None:
                break
            _, k, d, e = best
            self._set(d, e[1], e[2])
            left.remove(k)
        return left

    def _strip(self, plan, ks):
        out = [x for x in plan if x >= CH or abs(x) not in ks]
        res = []
        for j, x in enumerate(out):
            if x >= CH and not (j + 1 < len(out)):
                continue
            res.append(x)
        return res

    def _improve(self, iters, pool):
        rng = self.rng
        act = [d for d in self.dl if d.alive]
        if not act:
            return
        # work limits are counted in plan evaluations, never in seconds, so replays stay identical
        stop = min(self.work + P["WTICK"], max(P["WBASE"] + P["WRATE"] * (self.t + 1), self.work + 300))
        for _ in range(iters):
            if self.work >= stop:
                return
            used = sorted({abs(x) for d in act for x in d.plan if x < 0 or x < CH})
            if not used:
                return
            free = [k for k in pool if self.od[k] is not None]
            if free and rng.random() < P["EJECT"]:
                k = free[int(rng.random() ** 2 * len(free))]
                o = self.od[k]
                cand = [d for d in act if d.cap >= o["w"] and d.plan and (o["own"] is None or o["own"] == d.id)]
                if not cand:
                    continue
                d = cand[int(rng.random() * len(cand))]
                mine = sorted({abs(x) for x in d.plan if x < CH and (x < 0 or x > 0)})
                if not mine:
                    continue
                if len(mine) > 1 and rng.random() < 0.6:
                    j = int(rng.random() * len(mine))
                    mine = [mine[j]] if rng.random() < 0.6 else mine[:j] + mine[j + 1:]
                self._attempt(act, mine, [k], pool, d)
                continue
            seed = used[int(rng.random() * len(used))]
            q = 1 + int(rng.random() * 4)
            sx, sy = self.nx[seed], self.ny[seed]
            oh = self.od[seed]["hub"]
            rel = sorted((math.hypot(self.nx[k] - sx, self.ny[k] - sy) * (0.6 if self.od[k]["hub"] == oh else 1.0) * (0.5 + rng.random()), k)
                         for k in used if k != seed)
            out = [seed] + [k for _, k in rel[:q - 1]]
            if rng.random() < 0.25:
                d = act[int(rng.random() * len(act))]
                out = sorted({abs(x) for x in d.plan if x < CH})
                if not out:
                    continue
            extra = []
            if free:
                for _k in range(min(2, len(free))):
                    e = free[int(rng.random() * len(free))]
                    if e not in out and e not in extra:
                        extra.append(e)
            self._attempt(act, out, extra, pool, None)

    def _attempt(self, act, out, extra, pool, force):
        """Remove orders `out`, reinsert them with `extra`, keep the result only if the fleet total rises."""
        noisy = force is None and self.rng.random() < 0.4
        so = set(out)
        key = (tuple(sorted(so)), tuple(sorted(extra)), -1 if force is None else force.i, noisy)
        if self.tried.get(key, -1) >= self.t:
            return
        self.tried[key] = self.t + (P["MEMO"] if not noisy else 0)
        snap = [(d, d.plan, d.score, d.info) for d in act]
        before = sum(d.score for d in act)
        ok = True
        for d in act:
            if any(x < CH and abs(x) in so for x in d.plan):
                p = self._strip(d.plan, so)
                self._mark(d, -1)
                r = self._eval(d, p, True)
                self._mark(d, 1)
                if r is None:
                    ok = False
                    break
                self._set(d, p, r)
        if ok:
            if force is not None:
                e = self._best_insert(force, extra[0])
                if e is None:
                    ok = False
                else:
                    self._set(force, e[1], e[2])
                    self._insert_all(out, 0.0, P["NEAR"])
            else:
                self._insert_all(out + extra, 0.25 if noisy else 0.0, P["NEAR"])
        if not ok or sum(d.score for d in act) < before + 1e-7 + P["HYS"]:
            for d, p, sc, inf in snap:
                if d.plan is not p:
                    self._mark(d, -1)
                    d.plan, d.score, d.info = p, sc, inf
                    d.ver += 1
                    self._mark(d, 1)
        else:
            self.tried = {}
            now = {abs(x) for d in act for x in d.plan if x < CH}
            pool[:] = sorted((k for k in set(pool) | so if k not in now), key=lambda k: (-self.od[k]["val"], k))

    # ------------------------------------------------------------------- tick
    def decide(self, state):
        try:
            return self._filter(state, self._decide(state))
        except Exception:
            if self.STRICT:
                raise
            for d in self.drones.values():
                d.plan = []
                d.info = None
            self.sig = None
            try:
                return self._filter(state, self._fallback(state))
            except Exception:
                return []

    def _sync(self, state):
        t = self.t = state["tick"]
        for b in state["hub_blackouts"]:
            self.black[b["id"]] = (self.hidx[b["hub_id"]], b["start_tick"], b["end_tick"])
        self.blist = sorted(self.black.values())
        for s in state["storms"]:
            if s["surge_status"] == "CALM":
                self.surge.pop(s["id"], None)
            else:
                e = self.surge.get(s["id"])
                if P["SURG"] and e is not None and s["surge_status"] == "WARNING" and e[3] == "SURGE":
                    e = None
                if e is None:
                    e = (t + 10 if s["surge_status"] == "WARNING" else t, False, s["radius"], "")
                fall = s["surge_status"] == "SURGE" and s["radius"] < e[2] - 0.5
                if s["surge_status"] == "WARNING":
                    fall = False
                self.surge[s["id"]] = (e[0], e[1] or fall, s["radius"], s["surge_status"])
        sig = (tuple((w["tick"], w["vx"], w["vy"]) for w in state["wind_forecast"]),
               tuple(sorted(z["id"] for z in state["no_fly_zones"])),
               tuple((s["id"], s["surge_status"], self.surge.get(s["id"], (0, 0))[1]) for s in state["storms"]))
        stale = self.world is None or sig != self.sig
        if not stale:
            for s, q in zip(state["storms"], self.world.st[t]):
                if abs(s["x"] - q[0]) + abs(s["y"] - q[1]) > 1.0 or abs(s["radius"] - q[2]) > 1.0:
                    stale = True
        if stale:
            self.world = World(state, self.surge)
            self.sig = sig
            self.cache = [{}, {}, {}]
            self.ins = {}
        live = set()
        for o in state["orders"]:
            oid = o["id"]
            k = self.onode.get(oid)
            if k is None:
                k = len(self.nx)
                self.tried = {}
                self.onode[oid] = k
                self.nx.append(float(o["x"]))
                self.ny.append(float(o["y"]))
                for c in range(3):
                    self.rad[c].append(19.9)
                h = self.hidx[o["origin_hub_id"]]
                self.spawnhub.append(h)
                pw = PW.get(o["priority"], 1.0)
                val = float(o["base_reward"]) * pw
                self.seen_val += val
                self.seen_n += 1
                work = (o["weight"] + 2.0) * math.hypot(o["x"] - self.nx[h], o["y"] - self.ny[h])
                self.od.append({"id": oid, "w": float(o["weight"]), "pw": pw, "val": val, "dl": o["deadline_tick"],
                                "e": o["expire_tick"], "span": float(max(1, o["deadline_tick"] - o["spawn_tick"])),
                                "dec": float(o["decay_rate"]) if o["perishable"] else 0.0, "work": work * P["CW"],
                                "hub": h, "fl": None, "on": False, "own": None, "rel": o["spawn_tick"]})
            q = self.od[k]
            q["hub"] = self.hidx[o["hub_id"]]
            q["fl"] = o["first_loaded_tick"]
            q["on"] = o["status"] == "LOADED"
            q["own"] = o["assigned_drone"] if q["on"] else None
            live.add(k)
        # expected total of all order values on this map, for turning rewards into points
        frac = min(1.0, (t + 1) / 206.0)
        avg = (self.seen_val + 270.0 * 12) / (self.seen_n + 12)
        tot = max(130.0, min(215.0, (self.seen_n + 165.0 * 0.15) / (frac + 0.15))) + self.nhid * 0.5
        self.K = 1.0 / (avg * tot)
        self.avgp = avg * self.K * 700.0
        vis = {z["id"] for z in state["recon_zones"]}
        for zid, k in sorted(self.recon.items()):
            q = self.od[k]
            if q is None:
                continue
            if (q["a"] <= t and zid not in vis) or t > q["e"]:
                self.od[k] = None
                continue
            q["val"] = P["RECON"] * self.avgp * q["n"]
            if t >= q["a"] - 12:
                live.add(k)
        for oid, k in self.onode.items():
            if k not in live and self.od[k] is not None:
                self.od[k] = None
        self.live = live
        self.dl = []
        for i, d in enumerate(state["drones"]):
            q = self.drones.get(d["id"])
            if q is None:
                q = Drone()
                q.id = d["id"]
                q.i = i
                q.c = CLS.index(d["drone_class"])
                q.maxb = float(d["max_battery"])
                q.cap = float(d["max_payload"])
                q.plan = []
                q.info = None
                q.score = 0.0
                q.ver = 0
                self.drones[d["id"]] = q
            q.alive = not d["crashed"]
            q.x, q.y, q.bat, q.w = d["x"], d["y"], d["battery"] - 0.001, d["payload_weight"]
            q.cargo = [self.onode[a] for a in d["cargo"] if a in self.onode]
            q.hub = -1
            for h in range(self.H):
                if math.hypot(q.x - self.nx[h], q.y - self.ny[h]) <= 24.99:
                    q.hub = h
                    break
            q.node = {}
            self.dl.append(q)

    def _decide(self, state):
        self._sync(state)
        od = self.od
        if P["ETA"] > 0.0 and self.t > 5:
            for c in range(3):
                g = [d for d in self.dl if d.alive and d.c == c]
                if g:
                    u = sum(1 for d in g if d.hub >= 0 and not d.plan) / len(g)
                    self.lam[c] = max(P["LMIN"], min(P["LMAX"], self.lam[c] * math.exp(P["ETA"] * (P["IDLE"] - u))))
        for h in range(self.H):
            self.occ[h] = [0] * (END + 90)
        self.pull = [0.0] * self.H
        if P["HUBV"] > 0.0:
            dem = [1.0] * self.H
            for k in range(self.H, len(od)):
                if self.spawnhub[k] >= 0:
                    dem[self.spawnhub[k]] += 1.0
            here = [0.0] * self.H
            m = 0
            for d in self.dl:
                if d.alive:
                    m += 1
                    h = d.hub if d.info is None else d.info[2]
                    if h is not None and h >= 0:
                        here[h] += 1.0
            for h in range(self.H):
                self.pull[h] = P["HUBV"] * (here[h] / max(1, m) - dem[h] / sum(dem)) * self.H
        planned = set()
        for d in self.dl:
            d.info = None
            if not d.alive:
                d.plan = []
                continue
            car = set(d.cargo)
            p = []
            for x in d.plan:
                if x >= CH:
                    p.append(x)
                    continue
                k = abs(x)
                o = od[k]
                if o is None or k in planned and x > 0:
                    continue
                if o.get("rec"):
                    p.append(x)
                elif x > 0:
                    if not o["on"]:
                        p.append(x)
                elif k in car or not o["on"]:
                    p.append(x)
            d.plan = self._strip(p, ())
            planned |= {abs(x) for x in d.plan if x < CH}
        for d in self.dl:
            if not d.alive:
                continue
            plan = d.plan
            r = self._eval(d, plan, True)
            if r is None and plan:
                for h in range(self.H):
                    q = self._eval(d, [CH + h] + plan, True)
                    if q is not None and (r is None or q[0] > r[0]):
                        r = q
                        d.plan = [CH + h] + plan
                plan = d.plan
            while r is None and plan:
                # drop the least valuable order until the plan works again
                ks = sorted({abs(x) for x in plan if x < CH}, key=lambda k: (od[k]["val"] * (3.0 if od[k]["on"] else 1.0), k))
                if not ks:
                    plan = []
                else:
                    plan = self._strip(plan, {ks[0]})
                r = self._eval(d, plan, True)
            if r is None:
                r = (-5.0, ([], 0, self._nearest(d), self.t, d.bat))
                plan = []
            d.plan = plan
            d.ver += 1
            d.score, d.info = r
            self._mark(d, 1)
        inplan = {abs(x) for d in self.dl for x in d.plan if x < CH}
        pool = []
        for k in sorted(self.live - inplan):
            o = od[k]
            if o["own"] is not None and not self.drones[o["own"]].alive:
                continue
            pool.append(k)
        pool.sort(key=lambda k: (not od[k]["on"], -od[k]["val"], k))
        head = pool[:P["TOPN"]]
        rest = pool[P["TOPN"]:]
        if rest:
            a = self.t % 3
            head = head + rest[a::3]
        left = self._insert_all(head)
        inplan = {abs(x) for d in self.dl for x in d.plan if x < CH}
        pool = [k for k in pool if k not in inplan]
        self._improve(P["ITERS"], pool)
        return self._act(state)

    def _nearest(self, d):
        return min(range(self.H), key=lambda h: (math.hypot(d.x - self.nx[h], d.y - self.ny[h]), h))

    # -------------------------------------------------------------- execution
    def _step(self, d, ax, ay):
        """Exact result of MOVE(ax, ay) this tick: x, y, drain, no-fly hit."""
        W = self.world
        t = self.t
        s = self.sp[d.c]
        if any(math.hypot(d.x - q[0], d.y - q[1]) <= q[2] for q in W.st[t]):
            s *= 0.55
        act = [z for z in W.nfz if z[3] <= t <= z[4]]
        if any(math.hypot(d.x - z[0], d.y - z[1]) <= z[2] for z in act):
            s *= 0.5
        dx, dy = ax - d.x, ay - d.y
        m = math.hypot(dx, dy)
        f = min(m, s) / m if m > 1e-6 else 0.0
        nx = max(0.0, min(1000.0, d.x + dx * f + W.wx[t]))
        ny = max(0.0, min(1000.0, d.y + dy * f + W.wy[t]))
        mult = 2.4 if any(segment_intersects_circle(d.x, d.y, nx, ny, q[0], q[1], q[2] + 0.02) for q in W.st[t]) else 1.0
        dr = (self.bd[d.c] + 0.035 * math.hypot(nx - d.x, ny - d.y) + 0.12 * d.w) * mult
        hit = any(segment_intersects_circle(d.x, d.y, nx, ny, z[0], z[1], z[2] + 0.02) for z in act)
        return nx, ny, dr + (6.0 if hit else 0.0), hit

    def _next_stop(self, d, b):
        """Where the drone goes after node b, or None."""
        for x in d.plan:
            q = -x if x < 0 else x - CH if x >= CH else (self.od[x]["hub"] if self.od[x] else b)
            if q != b:
                return (self.nx[q], self.ny[q])
        if b >= self.H and d.info is not None and d.info[2] is not None and d.info[2] >= 0:
            return (self.nx[d.info[2]], self.ny[d.info[2]])
        return None

    def _aim(self, d, b):
        """First MOVE target on the best path to node b, or None when it needs a no-fly hit."""
        c = d.c
        R = self.rad[c][b]
        bx, by = self.nx[b], self.ny[b]
        dd = math.hypot(bx - d.x, by - d.y)
        n = int(dd / self.sp[c]) + 2
        haz = self._near(d.x, d.y, bx, by, self.t, n)
        stay = b >= self.H and not self.od[b].get("rec")
        if haz:
            r = self._path(d.x, d.y, bx, by, R, self.t, c, stay, haz, 16)
        else:
            r = self._sim(d.x, d.y, [(bx, by)], R, self.t, c, stay, nxt=self._next_stop(d, b) if P["NXT"] and not self.od_rec(b) else None)
        return r

    def _true_leg(self, x, y, b, t, c):
        """Step-by-step cost of a leg that passes near a hazard, or None when the way is clear."""
        bx, by = self.nx[b], self.ny[b]
        n = int(math.hypot(bx - x, by - y) / self.sp[c]) + 2
        haz = self._near(x, y, bx, by, t, n)
        if not haz:
            return None
        return self._path(x, y, bx, by, self.rad[c][b], t, c, b >= self.H and not self.od[b].get("rec"), haz, 6)

    def od_rec(self, b):
        return b >= self.H and bool(self.od[b].get("rec"))

    def _hover(self, x, y, t):
        """Battery needed to hover at (x, y) from tick t to the end, storms included."""
        need = 0.0
        for u in range(t, END):
            near = any(math.hypot(x - q[0], y - q[1]) <= q[2] + 0.02 for q in self.world.st[u])
            need += 1.44 if near else 0.6
        return need

    def _safe_after(self, d, x, y, bat, w, t):
        """Can the drone still reach a hub from (x, y), or hover to the end?"""
        if bat - self._hover(x, y, t) > 1.0:
            return True
        for h in range(self.H):
            r = self._fly(x, y, h, t, d.c)
            if r[1] + r[2] * w + 1.0 <= bat and not (r[3] and P["ZHUB"]):
                q = self._true_leg(x, y, h, t, d.c) if P["SAFEX"] else None
                if q is None or q[3] == 0 and q[1] + q[2] * w + 0.5 <= bat:
                    return True
        return False

    def _home(self, d, label):
        best = None
        for h in range(self.H):
            r = self._aim(d, h)
            if r[4] is None:
                return self._dock(d, h, label)
            f = r[1] + r[2] * d.w
            key = (f + 0.02 > d.bat, r[3], r[0] * self.lam[d.c] + self._hubcost(h, min(END, self.t + r[0])) * self.lam[d.c], h)
            if best is None or key < best[0]:
                best = (key, r[4])
        if best[0][0]:
            nx, ny, dr, hit = self._step(d, best[1][0], best[1][1])
            if d.bat - self._hover(d.x, d.y, self.t) > 0.05 or dr >= d.bat - 0.7:
                return {"type": "IDLE", "drone_id": d.id, "debug_label": "hover_end"}
        return {"type": "MOVE", "drone_id": d.id, "x": best[1][0], "y": best[1][1], "debug_label": label}

    def _dock(self, d, h, label):
        if d.bat < d.maxb - 0.01 and self.outage(h, self.t) < 0:
            return {"type": "CHARGE", "drone_id": d.id, "hub_id": self.hubs[h]["id"], "debug_label": label}
        return {"type": "IDLE", "drone_id": d.id, "debug_label": "wait_power" if self.outage(h, self.t) >= 0 else "ready"}

    def _go(self, d, b, label):
        r = self._aim(d, b)
        if r[4] is not None:
            nx, ny, dr, hit = self._step(d, r[4][0], r[4][1])
            if not hit and dr + 0.01 < d.bat and self._safe_after(d, nx, ny, d.bat - dr, d.w, self.t + 1):
                return {"type": "MOVE", "drone_id": d.id, "x": r[4][0], "y": r[4][1], "debug_label": label}
        if d.hub >= 0:
            return self._dock(d, d.hub, "hold")
        return self._home(d, "divert")

    def _act(self, state):
        od = self.od
        out = []
        for d in self.dl:
            if not d.alive:
                continue
            plan = d.plan
            if d.hub >= 0:
                stray = [k for k in d.cargo if od[k] is not None and -k not in plan]
                if stray:
                    out.append({"type": "UNLOAD", "drone_id": d.id, "hub_id": self.hubs[d.hub]["id"],
                                "order_ids": [od[k]["id"] for k in stray], "debug_label": "unload_%d" % len(stray)})
                    continue
            if not plan:
                if d.hub >= 0:
                    out.append(self._dock(d, d.hub, "top_up"))
                else:
                    out.append(self._home(d, "to_hub"))
                continue
            it = plan[0]
            if it < 0:
                k = -it
                o = od[k]
                if o.get("rec"):
                    out.append(self._go(d, k, "scan_" + o["id"]))
                elif math.hypot(d.x - self.nx[k], d.y - self.ny[k]) <= 19.999:
                    out.append({"type": "DELIVER", "drone_id": d.id, "order_id": o["id"], "debug_label": "drop_" + o["id"]})
                elif d.hub >= 0 and d.info[1] > 0:
                    out.append(self._dock(d, d.hub, "charge_for_" + o["id"]))
                else:
                    out.append(self._go(d, k, "to_" + o["id"]))
                continue
            h = it - CH if it >= CH else od[it]["hub"]
            if d.hub == h:
                if d.info[1] > 0:
                    out.append(self._dock(d, h, "charge"))
                    continue
                ids = []
                for x in plan[1 if it >= CH else 0:]:
                    if not 0 < x < CH or od[x]["hub"] != h:
                        break
                    ids.append(x)
                if ids:
                    out.append({"type": "LOAD", "drone_id": d.id, "hub_id": self.hubs[h]["id"],
                                "order_ids": [od[x]["id"] for x in ids], "debug_label": "load_%d" % len(ids)})
                    continue
                d.plan = plan[1:]
                nxt = d.plan[0] if d.plan else 0
                if nxt < 0:
                    out.append(self._go(d, -nxt, "to_" + od[-nxt]["id"]))
                else:
                    out.append(self._dock(d, h, "top_up"))
                continue
            if d.hub >= 0 and d.info[1] > 0:
                out.append(self._dock(d, d.hub, "charge"))
                continue
            out.append(self._go(d, h, "fetch_" + self.hubs[h]["id"]))
        return out

    # ----------------------------------------------------------------- safety
    def _fallback(self, state):
        """Simple policy used only if the planner fails: go home, charge."""
        if self.world is None or self.world.t > state["tick"] or not self.drones:
            self._sync(state)
        out = []
        for d in self.dl:
            if not d.alive:
                continue
            near = [k for k in d.cargo if self.od[k] is not None and math.hypot(d.x - self.nx[k], d.y - self.ny[k]) <= 19.9]
            if near:
                out.append({"type": "DELIVER", "drone_id": d.id, "order_id": self.od[near[0]]["id"], "debug_label": "fb_drop"})
            elif d.hub >= 0:
                go = [k for k in d.cargo if self.od[k] is not None]
                out.append(self._go(d, go[0], "fb_go") if go and d.bat > 0.9 * d.maxb else self._dock(d, d.hub, "fb_charge"))
            else:
                out.append(self._home(d, "fb_home"))
        return out

    def _filter(self, state, acts):
        """Last check of every action against the engine's rules. Illegal ones become IDLE."""
        dr = {d["id"]: d for d in state["drones"]}
        orders = {o["id"]: o for o in state["orders"]}
        hubs = {h["id"]: h for h in state["hubs"]}
        out = []
        used = set()
        taken = set()
        for a in acts:
            d = dr.get(a["drone_id"])
            if d is None or d["crashed"] or a["drone_id"] in used:
                if self.STRICT and d is not None and not d["crashed"]:
                    raise ValueError("duplicate action %r" % (a,))
                continue
            used.add(a["drone_id"])
            ok = True
            ty = a["type"]
            if ty == "MOVE":
                a["x"] = float(a["x"])
                a["y"] = float(a["y"])
                ok = math.isfinite(a["x"]) and math.isfinite(a["y"]) and 0.0 <= a["x"] <= 1000.0 and 0.0 <= a["y"] <= 1000.0
            elif ty in ("LOAD", "CHARGE"):
                h = hubs[a["hub_id"]]
                ok = math.hypot(d["x"] - h["x"], d["y"] - h["y"]) <= 24.998
                if ok and ty == "LOAD":
                    w = d["payload_weight"]
                    ids = []
                    for oid in a["order_ids"]:
                        o = orders.get(oid)
                        if o and o["status"] == "AVAILABLE" and o["hub_id"] == a["hub_id"] and oid not in taken and w + o["weight"] <= d["max_payload"] + 1e-7:
                            ids.append(oid)
                            taken.add(oid)
                            w += o["weight"]
                    if self.STRICT and len(ids) != len(a["order_ids"]):
                        raise ValueError("bad load %r" % (a,))
                    a["order_ids"] = ids
                    ok = bool(ids)
            elif ty == "UNLOAD":
                h = hubs[a["hub_id"]]
                ok = math.hypot(d["x"] - h["x"], d["y"] - h["y"]) <= 24.998 and bool(a["order_ids"]) and all(o in d["cargo"] and o in orders for o in a["order_ids"])
            elif ty == "DELIVER":
                o = orders.get(a["order_id"])
                ok = bool(o) and a["order_id"] in d["cargo"] and math.hypot(d["x"] - o["x"], d["y"] - o["y"]) <= 19.9995
            if not ok:
                if self.STRICT:
                    raise ValueError("illegal action %r" % (a,))
                a = {"type": "IDLE", "drone_id": a["drone_id"], "debug_label": "blocked"}
            out.append(a)
        return out
