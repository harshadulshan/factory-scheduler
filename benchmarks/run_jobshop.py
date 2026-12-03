"""
Benchmark of the app's full model (sequence search, then CP-SAT) on 162 classic job shop problems, against the best
known makespans. Every schedule is checked step by step before it counts.

    python benchmarks/run_jobshop.py --seconds 30
    python benchmarks/run_jobshop.py --summary
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from shopfloor import check, cpsat, decode, jsdata, model  # noqa: E402

RUNS = os.path.join(HERE, "results", "jobshop_runs.jsonl")
SUMMARY = os.path.join(HERE, "results_jobshop.json")


def one(meta, seconds, workers):
    pb = model.from_jobshop(jsdata.text(meta["name"]))
    t0 = time.perf_counter()
    s, m, info = cpsat.plan(pb, decode.SOONEST, seconds, search_share=0.1, workers=workers)
    took = time.perf_counter() - t0
    errs = check.problems(pb, s, m)
    mk = check.measures(pb, s)["makespan"]
    return {"name": meta["name"], "jobs": meta["jobs"], "machines": meta["machines"], "ub": meta["ub"],
            "lb": meta["lb"], "makespan": int(mk), "gap": round(100 * (mk - meta["ub"]) / meta["ub"], 4),
            "valid": not errs, "seconds": round(took, 2), "status": info.get("status"),
            "proved_optimal": bool(info.get("optimal")) and info.get("chosen") == "CP-SAT",
            "seconds_limit": seconds, "workers": workers}


def family(name):
    return "".join(c for c in name if c.isalpha())


def summary():
    rows = [json.loads(x) for x in open(RUNS) if x.strip()]
    names = {"ft": "Fisher & Thompson (ft)", "la": "Lawrence (la)", "abz": "Adams, Balas & Zawack (abz)",
             "orb": "Applegate & Cook (orb)", "swv": "Storer, Wu & Vaccari (swv)", "yn": "Yamada & Nakano (yn)",
             "ta": "Taillard (ta)"}
    fam = {}
    for f, label in names.items():
        rs = [r for r in rows if family(r["name"]) == f]
        if rs:
            fam[label] = {"problems": len(rs), "gap": round(float(np.mean([r["gap"] for r in rs])), 2),
                          "hit": int(sum(r["makespan"] <= r["ub"] for r in rs)),
                          "invalid": int(sum(not r["valid"] for r in rs)),
                          "proved_optimal": int(sum(r["proved_optimal"] for r in rs))}
    out = {"seconds_limit": rows[0]["seconds_limit"], "workers": rows[0]["workers"], "problems": len(rows),
           "gap": round(float(np.mean([r["gap"] for r in rows])), 2),
           "hit": int(sum(r["makespan"] <= r["ub"] for r in rows)), "invalid": int(sum(not r["valid"] for r in rows)),
           "families": fam, "machine": {"python": platform.python_version(), "cpus": os.cpu_count()}}
    json.dump(out, open(SUMMARY, "w"), indent=1)
    for k, v in fam.items():
        print(f"{k:32s} {v['problems']:3d}  gap {v['gap']:.2f}%  best known {v['hit']}  invalid {v['invalid']}")
    print("all", out["problems"], "gap", out["gap"], "best known", out["hit"], "invalid", out["invalid"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--workers", type=int, default=0, help="CP-SAT workers (0: one per CPU core, up to 8)")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    if a.summary:
        summary()
        return
    workers = a.workers or min(8, os.cpu_count() or 1)
    os.makedirs(os.path.dirname(RUNS), exist_ok=True)
    have = set()
    if os.path.exists(RUNS):
        have = {r["name"] for r in map(json.loads, open(RUNS)) if r}
    todo = [m for m in jsdata.instances() if m["name"] not in have and (not a.only or m["name"] in a.only)]
    print(f"{len(todo)} problems, {a.seconds:.0f} s each, {workers} CP-SAT workers", flush=True)
    decode.warmup()
    t0 = time.time()
    with open(RUNS, "a") as f:
        for k, meta in enumerate(todo, 1):
            row = one(meta, a.seconds, workers)
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"{k}/{len(todo)} {row['name']}: {row['makespan']} (best {row['ub']}, {row['gap']:+.2f}%) "
                  f"{'ok' if row['valid'] else 'INVALID'}  {time.time() - t0:.0f} s", flush=True)
    summary()


if __name__ == "__main__":
    main()
