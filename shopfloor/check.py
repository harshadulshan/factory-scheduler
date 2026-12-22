"""
Checks of a schedule, step by step, written apart from the planner: every step once, on a machine of its own work
centre, for exactly its time; the steps of an order one after the other, not before the order's release; a machine
never doing two things at once, nor working while it is down; steps already running left where they are. Also the
numbers a plan is judged by, computed again from scratch.
"""

from __future__ import annotations

import numpy as np

from .model import merge_downtime


def problems(pb, start, mach):
    errs = []
    start, mach = np.asarray(start), np.asarray(mach)
    if len(start) != pb.O or len(mach) != pb.O:
        return ["not every step is scheduled"]
    if (start < 0).any():
        errs.append("a step starts before the plan does")
    for o in range(pb.O):
        if int(mach[o]) not in {int(k) for k in pb.wc_machines[pb.wc[o]]}:
            errs.append("a step is on a machine of another work centre")
            break
    end = start + pb.dur
    for j, ops in enumerate(pb.job_ops):
        if any(start[o] < pb.release[j] for o in ops if int(o) not in pb.frozen):
            errs.append(f"{pb.job_names[j]} starts before it is released")
        for a, b in zip(ops[:-1], ops[1:]):
            if start[b] < end[a]:
                errs.append(f"{pb.job_names[j]}: a step starts before the one before it ends")
                break
    for k in range(pb.n_machines):
        idx = np.flatnonzero(mach == k)
        iv = sorted([(int(start[o]), int(end[o])) for o in idx if pb.dur[o] > 0] +
                    [(int(a), int(b)) for (m, a, b) in merge_downtime(pb.downtime) if int(m) == k])
        for (a0, b0), (a1, b1) in zip(iv[:-1], iv[1:]):
            if a1 < b0:
                errs.append(f"{pb.machine_names[k]} does two things at once (or works while down)")
                break
    for o, (m, s) in pb.frozen.items():
        if int(mach[o]) != int(m) or int(start[o]) != int(s):
            errs.append("a step that is already running was moved")
            break
    return errs


def measures(pb, start):
    """Finish of everything, weighted lateness, number of late orders, total lateness, per-order finish."""
    start = np.asarray(start)
    end = start + pb.dur
    fin = np.array([int(end[ops].max()) if len(ops) else 0 for ops in pb.job_ops])
    late = np.maximum(fin - pb.due, 0)
    return {"makespan": int(fin.max(initial=0)), "weighted_lateness": int((pb.weight * late).sum()),
            "late_orders": int((late > 0).sum()), "total_lateness": int(late.sum()), "finish": fin, "lateness": late}

