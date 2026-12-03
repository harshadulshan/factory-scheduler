"""
Benchmark on Taillard's 120 flow shop instances (makespan), against the best known values and published results.

Instances are generated from Taillard's published seeds (checked against his files); every schedule is checked step
by step before it counts. Time limit as in the literature: n x (m/2) x t milliseconds.

    python benchmarks/run_flowshop.py --t 30 --procs 2
    python benchmarks/run_flowshop.py --summary
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import platform
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from shopfloor import check, flowshop, model  # noqa: E402

DATA = os.path.join(HERE, "taillard_flowshop.json")
RUNS = os.path.join(HERE, "results", "flowshop_runs.jsonl")
SUMMARY = os.path.join(HERE, "results_flowshop.json")


def one(args):
    inst, t, seed = args
    p = flowshop.taillard_instance(inst["seed"], inst["n"], inst["m"])
    pb = model.from_flowshop(p)
    order = np.argsort(-p.sum(axis=0), kind="stable").astype(np.int64)
    seq_neh, c_neh = flowshop.neh(p, order)
    limit = inst["n"] * inst["m"] / 2 * t / 1000
    seq, c, info = flowshop.iterated_greedy(p, limit, seed=seed)
    row = {"name": inst["name"], "n": inst["n"], "m": inst["m"], "t": t, "seed": seed, "limit": round(limit, 3),
           "ub": inst["ub"], "lb": inst["lb"]}
    for key, sq, cm in (("neh", seq_neh, c_neh), ("ig", seq, c)):
        s, mch = flowshop.schedule(sq, p)
        errs = check.problems(pb, s, mch)
        mk = check.measures(pb, s)["makespan"]
        row[key] = {"makespan": int(mk), "rpd": round(100 * (mk - inst["ub"]) / inst["ub"], 4),
                    "valid": not errs and mk == cm and sorted(sq.tolist()) == list(range(inst["n"])) and mk >= inst["lb"]}
    row["ig"]["iterations"] = info["iterations"]
    row["ig"]["seconds"] = round(info["seconds"], 3)
    return row


def summary():
    rows = [json.loads(x) for x in open(RUNS) if x.strip()]
    pub = json.load(open(os.path.join(HERE, "taillard_published.json")))
    groups = pub["groups"]
    out = {"machine": {"python": platform.python_version(), "cpus": os.cpu_count(),
                       "processor": platform.processor() or platform.machine()}, "runs": {}}
    for t in sorted({r["t"] for r in rows}):
        rs = [r for r in rows if r["t"] == t]
        g = {}
        for name in groups:
            n, m = (int(x) for x in name.split("x"))
            sel = [r for r in rs if r["n"] == n and r["m"] == m]
            if sel:
                g[name] = {"ig": round(float(np.mean([r["ig"]["rpd"] for r in sel])), 3),
                           "neh": round(float(np.mean([r["neh"]["rpd"] for r in sel])), 3),
                           "best_known_hit": int(sum(r["ig"]["makespan"] <= r["ub"] for r in sel)),
                           "instances": len(sel)}
        out["runs"][str(t)] = {
            "groups": g, "instances": len(rs),
            "ig_average": round(float(np.mean([r["ig"]["rpd"] for r in rs])), 3),
            "neh_average": round(float(np.mean([r["neh"]["rpd"] for r in rs])), 3),
            "invalid": int(sum(not r["ig"]["valid"] or not r["neh"]["valid"] for r in rs)),
            "best_known_hit": int(sum(r["ig"]["makespan"] <= r["ub"] for r in rs)),
            "seconds_total": round(float(sum(r["ig"]["seconds"] for r in rs)), 1)}
    out["published"] = pub
    json.dump(out, open(SUMMARY, "w"), indent=1)
    for t, s in out["runs"].items():
        print(f"t={t}: IG {s['ig_average']:.3f}%  NEH {s['neh_average']:.3f}%  best known reached {s['best_known_hit']}"
              f"/{s['instances']}  invalid {s['invalid']}")
        for name, v in s["groups"].items():
            print(f"   {name:7s} IG {v['ig']:.3f}  NEH {v['neh']:.3f}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--t", type=int, nargs="*", default=[30])
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--first", type=int, default=120)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.summary:
        summary()
        return
    inst = json.load(open(DATA))["instances"][:a.first]
    os.makedirs(os.path.dirname(RUNS), exist_ok=True)
    have = set()
    if os.path.exists(RUNS):
        have = {(r["name"], r["t"]) for r in map(json.loads, open(RUNS)) if r}
    todo = [(i, t, a.seed) for t in a.t for i in inst if (i["name"], t) not in have]
    todo.sort(key=lambda x: -x[0]["n"] * x[0]["m"])                 # longest first, for even load
    print(f"{len(todo)} runs", flush=True)
    flowshop.warmup()                                                # compile before timing anything
    method = "fork" if "fork" in mp.get_all_start_methods() else "spawn"
    t0 = time.time()
    with mp.get_context(method).Pool(a.procs) as pool, open(RUNS, "a") as f:
        for k, row in enumerate(pool.imap_unordered(one, todo), 1):
            f.write(json.dumps(row) + "\n")
            f.flush()
            if k % 10 == 0 or k == len(todo):
                print(f"{k}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
    summary()


if __name__ == "__main__":
    main()
