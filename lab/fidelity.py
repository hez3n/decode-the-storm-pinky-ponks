"""py lab/fidelity.py bot.py K=V.. -- maps: do plans come true? Predicted vs actual drop tick, target switches, critical losses."""
import json, sys, math, collections
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
def go(j):
    bot, p, pr = j
    import run as R
    from skyfleet.engine import SimulationEngine
    cls, _, mod, _ = R._load_controller_class(Path(bot).resolve(), sandboxed=True); mod.P.update(pr); cls.STRICT = True
    sc = json.loads(Path(p).read_text(encoding="utf-8")); m = SimulationEngine(sc, record_replay=False)
    e = SimulationEngine(sc, record_replay=False, fleet_draft=cls(m.get_init_config()).select_fleet(m.get_init_config())); c = cls(e.get_init_config())
    pred = {}; err = []; sw = legs = 0; last = {}; seen = {}; holds = collections.Counter(); unl = []
    for t in range(240):
        A = c.decide(e.get_observation())
        for a in A: holds[(a.get("debug_label") or "").split("_")[0]] += 1
        for d in c.dl:
            if not d.alive: continue
            tgt = d.plan[0] if d.plan else None
            if d.hub < 0:
                if last.get(d.id) is not None and tgt != last[d.id] and tgt is not None: sw += 1
            last[d.id] = tgt
            tt = t; node = d.hub if d.hub >= 0 else None; x, y = d.x, d.y; T = {}
            tt += d.info[1] if d.info else 0
            i = 0; pl = d.plan
            while i < len(pl):
                it = pl[i]
                if it >= mod.CH: break
                k = abs(it); b = k if it < 0 else c.od[k]["hub"]; f = c._fly(x, y, b, min(tt, 260), d.c); tt += f[0]; x, y = c.nx[b], c.ny[b]
                if it < 0: T[k] = tt; tt += 1; i += 1
                else:
                    if i > 0: break
                    while i < len(pl) and 0 < pl[i] < mod.CH and c.od[pl[i]]["hub"] == b: i += 1
                    tt += 1
            for k, v in T.items():
                if c.od[k] and not c.od[k].get("rec"): pred.setdefault(c.od[k]["id"], (t, v))
        for a in A:
            if a["type"] == "LOAD":
                for o in a["order_ids"]:
                    if o in pred: seen[o] = (t, None)
        inpl = {abs(x) for d in c.dl for x in d.plan if x < mod.CH}
        for oid, k in c.onode.items():
            o = c.od[k]
            if o and t == int(o["dl"] - o["span"]) and o["pw"] == 4: unl.append((oid, k in inpl))
        # prediction at the moment of loading
        for d in c.dl:
            for a in A:
                if a["type"] == "LOAD" and a["drone_id"] == d.id:
                    tt = t + 1; x, y = c.nx[d.hub], c.ny[d.hub]
                    for it in d.plan:
                        if it > 0 and it < mod.CH and c.od[it]["hub"] == d.hub: continue
                        if it > 0: break
                        f = c._fly(x, y, -it, tt, d.c); tt += f[0]; x, y = c.nx[-it], c.ny[-it]
                        if not c.od[-it].get("rec"): seen[c.od[-it]["id"]] = (t, tt); tt += 1
        e.step(A)
    n = collections.Counter(); late = 0
    for oid, (t, v) in seen.items():
        o = e._order_map[oid]
        if v is None: continue
        if o["delivered_tick"] is None: n["lost"] += 1
        else: n[max(-3, min(6, o["delivered_tick"] - v))] += 1
    cr = [o for o in e._all_orders if o["priority"] == "CRITICAL" and o["spawn_tick"] is not None]
    miss = [o for o in cr if not (o["delivered_tick"] is not None and o["delivered_tick"] <= o["deadline_tick"])]
    H = {h["id"]: h for h in e.hubs}
    return f"{Path(p).stem} {e.get_score()['total_score']}: actual-minus-predicted ticks after load {dict(sorted((str(k), v) for k, v in n.items()))} | airborne target switches {sw} | labels {dict(holds.most_common(14))}\n   critical planned at spawn {sum(b for _, b in unl)}/{len(unl)}; missed {len(miss)}/{len(cr)}: " + "; ".join(f"{o['id']} w{o['weight']} d{math.dist((H[o['origin_hub_id']]['x'],H[o['origin_hub_id']]['y']),(o['x'],o['y'])):.0f} t{o['spawn_tick']}-{o['deadline_tick']} load{o['first_loaded_tick']} del{o['delivered_tick']}" for o in miss[:14])
if __name__ == "__main__":
    A = sys.argv[1:]; i = A.index("--"); pr = {k: json.loads(v) for k, v in (x.split("=") for x in A[1:i])}
    with ProcessPoolExecutor(8) as ex: print("\n".join(ex.map(go, [(A[0], p, pr) for p in A[i + 1:]])))
