"""py lab/pair.py --set a,b [--every N] [--tags] REF NEW..: paired comparison. Each bot is path or path@K=V,K2=V2 (or @K=V for team_bot.py). First one is the reference.
Accept: gain >= 2 standard errors, not negative on either generator, worst-25% average does not fall."""
import argparse, hashlib, json, pickle, re, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from evaluate import maps, one
def stats(d):
    n = len(d); m = sum(d) / n; return m, (sum((x - m) ** 2 for x in d) / max(1, n - 1) / n) ** .5
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("bots", nargs="+"); ap.add_argument("--set", default="validation2"); ap.add_argument("--every", type=int, default=1); ap.add_argument("--jobs", type=int, default=11); ap.add_argument("--tags", action="store_true"); ap.add_argument("--bad", action="store_true"); ap.add_argument("--no-strict", action="store_true")
    a = ap.parse_args(); ps = [p for s in a.set.split(",") for p in maps(s)[::a.every]]; t0 = time.time(); cd = Path(__file__).resolve().parent / ".cache"; J = []; K = []
    txt = {p: Path(p).read_text(encoding="utf-8") for p in ps}
    for b in a.bots:
        f, _, v = b.partition("@"); f = f or "team_bot.py"; pr = {k: json.loads(x) for k, x in re.findall(r"(\w+)=(\[.*?\]|[^,]+)", v)}; src = Path(f).read_text(encoding="utf-8")
        for p in ps: J.append((f, str(p), pr, not a.no_strict, None)); K.append(cd / (hashlib.sha1((src + json.dumps(pr, sort_keys=True) + txt[p] + str(a.no_strict)).encode()).hexdigest() + ".pkl"))
    todo = [i for i, k in enumerate(K) if not k.exists()]
    with ProcessPoolExecutor(a.jobs) as ex:
        for i, r in zip(todo, ex.map(one, [J[i] for i in todo])): K[i].write_bytes(pickle.dumps(r))
    R = [pickle.loads(k.read_bytes()) for k in K]; n = len(ps); base = R[:n]; isB = [Path(p).stem.startswith("B_") for p in ps]
    for i, b in enumerate(a.bots):
        r = R[i * n:(i + 1) * n]; T = [x["total"] for x in r]; d = [x - y["total"] for x, y in zip(T, base)]; w = sorted(T)[:max(1, n // 4)]; m = sum(T) / n; ok = [x for x in r if "error" not in x]; g = lambda k: sum(x[k] for x in ok) / max(1, len(ok))
        mu, se = stats(d); s = f"{b[-40:]:<41}mean {m:6.1f} w25 {sum(w)/len(w):6.1f} score {.7*m+.3*min(T):6.1f}"
        if i: s += f" | diff {mu:+5.1f} +/-{se:3.1f} ({mu/se if se else 0:+.1f}se) A {stats([x for x, q in zip(d, isB) if not q] or [0])[0]:+5.1f} B {stats([x for x, q in zip(d, isB) if q] or [0])[0]:+5.1f}"
        print(s + f" | val {g('val'):.0f} sla {g('sla'):.0f} eff {g('eff'):.0f} safe {g('safe'):.1f} early {g('early'):.0f} | crashes {sum(x['cr'] for x in ok)} nfz {sum(x['nfz'] for x in ok)} inv {sum(x['inv'] for x in ok)} err {n-len(ok)} | cpu {g('cpu'):.1f}/{max([x['cpu'] for x in ok] or [0]):.1f} tick {max([x['tick'] for x in ok] or [0]):.0f}")
        for x in r:
            if "error" in x: print("   ", x["map"], x["error"], x["tb"][-300:])
        if a.tags:
            G = {}
            for x, p, z in zip(r, ps, d): G.setdefault(json.loads(txt[p]).get("description", "")[:14], []).append((x["total"], z))
            print("     " + "  ".join(f"{k} {sum(q[0] for q in v)/len(v):.0f} ({sum(q[1] for q in v)/len(v):+.0f})" for k, v in sorted(G.items())))
        if a.bad: print("     bad:", " ".join(f"{x['map']}:c{x['cr']}n{x['nfz']}" for x in r if x.get("cr") or x.get("nfz")))
    print(f"{time.time()-t0:.0f}s, {n} maps")
