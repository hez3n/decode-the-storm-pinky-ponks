"""py lab/moments.py replay.json: list detours, blackout reactions, recon, batches, late/missed orders."""
import json, math, sys, os
sys.path.insert(0, '.')
from skyfleet.helpers import segment_intersects_circle as X
R = json.load(open(sys.argv[1], encoding="utf-8")); F = R["frames"]; name = os.path.basename(sys.argv[1])[:-5]
print("=====", name, {k: v for k, v in F[-1].items() if k in ("score", "components", "stats")})
print("top keys", list(R.keys())); H = {h["id"]: h for h in R.get("hubs", R.get("static", {}).get("hubs", []))}
last = {}; b = {}
for f in F:
    for o in f["orders"]: last[o["id"]] = dict(o, seen=f["tick"])
prev = None
for f in F:
    for x in f["hub_blackouts"]: b.setdefault(x["id"], (f["tick"], x))
print("blackouts:", [(t, x["hub_id"], x["start_tick"], x["end_tick"]) for t, x in b.values()])
z = {}
for f in F:
    for x in f["no_fly_zones"]: z.setdefault(x["id"], (f["tick"], x["start_tick"], x["end_tick"], round(x["x"]), round(x["y"]), round(x["radius"])))
print("nfz (seen, start, end, x, y, r):", z)
D = {}
for f in F:
    for d in f["drones"]: D.setdefault(d["id"], []).append((f["tick"], d, f))
det = []; bat = []
for i, S in D.items():
    k = 0
    while k < len(S):
        lab = S[k][1]["debug_label"] or ""
        if lab.startswith("load_") and int(lab[5:]) >= 3: bat.append((int(lab[5:]), S[k][0], i, S[k][1]["cargo"]))
        if lab.startswith(("to_", "fetch_", "scan_")):
            j = k
            while j + 1 < len(S) and S[j + 1][1]["debug_label"] == lab: j += 1
            if j - k >= 4:
                a = S[k - 1][1] if k else S[k][1]; e = S[j][1]; path = 0; p = a; hit = set()
                straight = math.hypot(e["x"] - a["x"], e["y"] - a["y"])
                for q in range(k, j + 1):
                    d = S[q][1]; path += math.hypot(d["x"] - p["x"], d["y"] - p["y"]); p = d; f = S[q][2]
                    for s in f["storms"]:
                        if X(a["x"], a["y"], e["x"], e["y"], s["x"], s["y"], s["radius"]): hit.add("storm " + s["id"])
                    for n in f["no_fly_zones"]:
                        if n["start_tick"] <= f["tick"] <= n["end_tick"] and X(a["x"], a["y"], e["x"], e["y"], n["x"], n["y"], n["radius"]): hit.add("NFZ " + n["id"])
                if hit: det.append((round(path / max(1, straight), 2), S[k][0], S[j][0], i, lab, sorted(hit), f"bat {a['battery']}->{e['battery']}"))
            k = j
        k += 1
print("detours:"); [print("  ", x) for x in sorted(det, key=lambda x: (-any('NFZ' in h for h in x[5]), -x[0]))[:9]]
print("batches:"); [print("  ", x) for x in sorted(bat, reverse=True)[:5]]
rz = {}
for f in F:
    for x in f["recon_zones"]: rz.setdefault(x["id"], [f["tick"], None, x]); rz[x["id"]][1] = rz[x["id"]][1] or (f["tick"] if x.get("scanned") or x.get("status") in ("SCANNED", "COMPLETE", "DISCOVERED") else None)
print("recon:", [(k, v[0], v[1], {q: w for q, w in v[2].items() if q not in ("x", "y")}) for k, v in rz.items()])
ev = [e for e in R.get("events", []) or [x for f in F for x in f.get("events", [])]]
kinds = {}
for e in ev: kinds.setdefault(e["type"], []).append(e)
print("events:", {k: len(v) for k, v in kinds.items()})
for k in kinds:
    if "RECON" in k or "SCAN" in k or "REVEAL" in k: print("  ", kinds[k][:3])
print("critical/urgent lost:", [(o["id"], o["priority"], o["weight"], o["hub_id"], o["spawn_tick"], o["deadline_tick"], o["status"]) for o in last.values() if o["priority"] == "CRITICAL" and o["seen"] < 239 and not any(o["id"] == e.get("order_id") and "DELIVER" in e["type"] for e in ev)][:12])
HO = [e for e in ev if "DELIVER" in e["type"] and str(e.get("order_id", "")).startswith("HO")]; print("hidden orders delivered:", len(HO), "of", sum(1 for o in last if o.startswith("HO")), HO[:3])
w = [(t, i, d["debug_label"], round(d["battery"], 1)) for i, S in D.items() for t, d, _ in S if d["debug_label"] in ("wait_power", "divert")]; print("wait/divert:", w[:14], len(w))
