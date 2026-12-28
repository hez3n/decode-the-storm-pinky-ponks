"""py lab/sweep.py bot.py --set dev --every 2 A=1,B=2 A=3 ...  : one variant per argument ('base' = no change)."""
import argparse, hashlib, json, pickle, re, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from evaluate import maps, one, agg
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("bot"); ap.add_argument("variants", nargs="+"); ap.add_argument("--set", default="dev"); ap.add_argument("--every", type=int, default=1); ap.add_argument("--jobs", type=int, default=11); ap.add_argument("--detail", action="store_true")
    a = ap.parse_args(); ps = maps(a.set)[::a.every]; t0 = time.time()
    V = [{} if v == "base" else {k: json.loads(x) for k, x in re.findall(r"(\w+)=(\[.*?\]|[^,]+)", v)} for v in a.variants]
    J = [(a.bot if not v.get("BOT") else v["BOT"], str(p), {k: x for k, x in v.items() if k != "BOT"}, True, None) for v in V for p in ps]
    # results are deterministic, so cache them by bot source + parameters + map
    cd = Path(__file__).resolve().parent / ".cache"; cd.mkdir(exist_ok=True)
    key = lambda j: cd / (hashlib.sha1((Path(j[0]).read_text(encoding="utf-8") + json.dumps(j[2], sort_keys=True) + Path(j[1]).read_text(encoding="utf-8")).encode()).hexdigest() + ".pkl")
    K = [key(j) for j in J]; todo = [i for i, k in enumerate(K) if not k.exists()]
    with ProcessPoolExecutor(a.jobs) as ex:
        for i, r in zip(todo, ex.map(one, [J[i] for i in todo])): K[i].write_bytes(pickle.dumps(r))
    R = [pickle.loads(k.read_bytes()) for k in K]
    n = len(ps); base = R[:n]
    for i, v in enumerate(a.variants):
        r = R[i * n:(i + 1) * n]; g = agg(r); ok = [x for x in r if "error" not in x]; d = [x["total"] - y["total"] for x, y in zip(r, base)]
        mu = sum(d) / n; se = (sum((z - mu) ** 2 for z in d) / max(1, n - 1) / n) ** 0.5
        m = lambda k: sum(x[k] for x in ok) / max(1, len(ok))
        print(f"{v:<44} score {g[0]:7.2f} mean {g[1]:7.2f} worst {g[2]:7.2f} | diff {mu:+5.1f} +/-{se:4.1f} | wins {sum(z > 0 for z in d):>2}/{n} | val {m('val'):.0f} sla {m('sla'):.0f} eff {m('eff'):.1f} early {m('early'):.1f} del {m('del'):.1f} late {m('late'):.1f} | cr {sum(x['cr'] for x in ok)} nfz {sum(x['nfz'] for x in ok)} inv {sum(x['inv'] for x in ok)} err {n-len(ok)} | cpu {m('cpu'):.1f}/{max([x['cpu'] for x in ok] or [0]):.1f}")
        for x in r:
            if "error" in x: print("   ", x["map"], x["error"], x["tb"][-300:])
        if a.detail: print("    " + " ".join(f"{x['map'].split('_',1)[1]}:{x['total']:.0f}" for x in r))
    print(f"{time.time()-t0:.0f}s")
