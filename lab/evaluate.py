"""py lab/evaluate.py botA.py [botB.py] --set dev[,public] [--jobs 10] [--param K=V ...] [--strict/--no-strict]"""
from __future__ import annotations
import argparse, sys, json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def maps(names):
    out = []
    for n in names.split(","):
        out += sorted((ROOT / "scenarios").glob("*.json")) if n == "public" else sorted((ROOT / "lab" / "maps" / n).glob("*.json")) if (ROOT / "lab" / "maps" / n).is_dir() else [Path(n)]
    return out


def one(job):
    bot, path, params, strict, replay = job
    import run as R
    try:
        cls, _, mod, load = R._load_controller_class(Path(bot).resolve(), sandboxed=True)
        if strict and hasattr(cls, "STRICT"): cls.STRICT = True
        if params: mod.__dict__["P"].update(params)
        res = R._run_single_scenario(cls, Path(path), record_replay=bool(replay), bot_mod=mod, load_cpu_ms=load)
    except Exception as e:
        import traceback
        return {"map": Path(path).stem, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-900:], "total": 0.0}
    if replay: Path(replay).write_text(json.dumps(res["replay"]), encoding="utf-8")
    c = res["score"]["components"]; s = res["score"]["stats"]; f = res["fleet_summary"]
    return {"map": Path(path).stem, "total": res["score"]["total_score"], "val": c["delivery_value"], "sla": c["ontime_sla"], "eff": c["energy_efficiency"], "safe": c["fleet_safety"], "early": c["early_bonus"],
            "del": s["delivered_orders"], "late": s["late_orders"], "n": s["total_orders"], "rec": f"{s['recon_scanned']}/{s['recon_total']}", "cr": s["crashed_drones"], "nfz": s["nfz_violations"], "inv": s["invalid_actions"],
            "cpu": res["cpu_total_ms"] / 1000, "tick": res["max_tick_ms"], "init": res["init_cpu_ms"], "fleet": f"{f['SCOUT']}/{f['RUNNER']}/{f['HEAVY']}"}


def agg(rs):
    t = [r["total"] for r in rs]; return .7 * sum(t) / len(t) + .3 * min(t), sum(t) / len(t), min(t)


def evaluate(bot, paths, params=None, jobs=10, strict=True, ex=None):
    J = [(str(bot), str(p), params or {}, strict, None) for p in paths]
    if ex is not None: return list(ex.map(one, J))
    with ProcessPoolExecutor(jobs) as e: return list(e.map(one, J))


def table(rs):
    print(f"{'map':<34}{'total':>8}{'val':>7}{'sla':>7}{'eff':>7}{'safe':>7}{'early':>6}{'del/n':>9}{'late':>5}{'rec':>5}{'cr':>3}{'nfz':>4}{'inv':>4}{'cpu s':>7}{'tick ms':>8}  fleet")
    for r in rs:
        if "error" in r: print(f"{r['map']:<34} ERROR {r['error']}\n{r['tb']}"); continue
        print(f"{r['map']:<34}{r['total']:>8.1f}{r['val']:>7.1f}{r['sla']:>7.1f}{r['eff']:>7.1f}{r['safe']:>7.1f}{r['early']:>6.1f}{str(r['del'])+'/'+str(r['n']):>9}{r['late']:>5}{r['rec']:>5}{r['cr']:>3}{r['nfz']:>4}{r['inv']:>4}{r['cpu']:>7.1f}{r['tick']:>8.0f}  {r['fleet']}")


def summary(name, rs):
    a = agg(rs); ok = [r for r in rs if "error" not in r]
    print(f"{name}: score {a[0]:.2f}  mean {a[1]:.2f}  worst {a[2]:.2f} | crashes {sum(r['cr'] for r in ok)} nfz {sum(r['nfz'] for r in ok)} invalid {sum(r['inv'] for r in ok)} errors {len(rs)-len(ok)} | max cpu {max([r['cpu'] for r in ok] or [0]):.1f}s max tick {max([r['tick'] for r in ok] or [0]):.0f}ms")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("bots", nargs="+"); ap.add_argument("--set", default="dev"); ap.add_argument("--jobs", type=int, default=10); ap.add_argument("--param", nargs="*", default=[]); ap.add_argument("--no-strict", action="store_true"); ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(); ps = maps(a.set); pr = {k: json.loads(v) for k, v in (x.split("=") for x in a.param)}
    R = [evaluate(b, ps, pr if i == len(a.bots) - 1 else {}, a.jobs, not a.no_strict) for i, b in enumerate(a.bots)]
    if len(R) == 1:
        if not a.quiet: table(R[0])
    else:
        for x, y in zip(*R[:2]): print(f"{x['map']:<34}{x['total']:>8.1f}{y['total']:>8.1f}{y['total']-x['total']:>+8.1f}")
        d = [y["total"] - x["total"] for x, y in zip(*R[:2])]; print(f"wins {sum(v > 0 for v in d)}/{len(d)}  mean diff {sum(d)/len(d):+.2f}  median {sorted(d)[len(d)//2]:+.2f}")
    for b, rs in zip(a.bots, R): summary(Path(b).name, rs)
