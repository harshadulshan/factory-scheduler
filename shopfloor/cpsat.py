"""
The exact model, solved with Google OR-Tools CP-SAT: every step is an interval on one machine of its work centre,
steps of an order follow each other, machines do one thing at a time, downtime and running steps are fixed. The best
sequence from decode.py is given as a starting point (hint), so CP-SAT starts from a good plan and improves it.
After solving, every step is moved as early as its machine and order allow (nothing finishes later that way).
"""

from __future__ import annotations

import os
import time

import numpy as np
from ortools.sat.python import cp_model

from .decode import ON_TIME, Booker, score_of


def solve(pb, mode=ON_TIME, time_limit=10.0, hint=None, workers=None, seed=1, log=False, tidy=True):
    """Returns (start, machine, info). hint: (start, machine) of a schedule to start from.
    tidy: afterwards move every step as early as it can go (off only to test the model on its own)."""
    t0 = time.perf_counter()
    bk = Booker(pb, mode)
    H = bk.horizon + 1
    m = cp_model.CpModel()
    O = pb.O
    st, en, pres = [], [], {}
    by_machine = {k: [] for k in range(pb.n_machines)}
    for o in range(O):
        j = pb.job_of[o]
        d = int(pb.dur[o])
        if o in pb.frozen:
            mach, s = pb.frozen[o]
            s0 = m.NewConstant(int(s))
            e0 = m.NewConstant(int(s) + d)
            st.append(s0)
            en.append(e0)
            by_machine[int(mach)].append(m.NewIntervalVar(s0, d, e0, f"f{o}"))
            continue
        s = m.NewIntVar(int(pb.release[j]), H, f"s{o}")
        e = m.NewIntVar(int(pb.release[j]) + d, H + d, f"e{o}")
        m.NewIntervalVar(s, d, e, f"i{o}")
        st.append(s)
        en.append(e)
        machines = pb.wc_machines[pb.wc[o]]
        if len(machines) == 1:
            by_machine[int(machines[0])].append(m.NewIntervalVar(s, d, e, f"i{o}m"))
        else:
            lits = []
            for k in machines:
                lit = m.NewBoolVar(f"p{o}_{k}")
                by_machine[int(k)].append(m.NewOptionalIntervalVar(s, d, e, lit, f"i{o}_{k}"))
                pres[(o, int(k))] = lit
                lits.append(lit)
            m.AddExactlyOne(lits)
    for (k, a, b) in pb.downtime:
        by_machine[int(k)].append(m.NewIntervalVar(m.NewConstant(int(a)), int(b) - int(a), m.NewConstant(int(b)),
                                                   f"down{k}_{a}"))
    for k, ivs in by_machine.items():
        if len(ivs) > 1:
            m.AddNoOverlap(ivs)
    for ops in pb.job_ops:
        for a, b in zip(ops[:-1], ops[1:]):
            m.Add(st[b] >= en[a])
    ends = [en[ops[-1]] for ops in pb.job_ops if len(ops)]
    cmax = m.NewIntVar(0, H * 2, "cmax")
    m.AddMaxEquality(cmax, ends)
    tard = []
    for j, ops in enumerate(pb.job_ops):
        if not len(ops) or pb.due[j] >= (1 << 39):
            continue
        t = m.NewIntVar(0, H * 2, f"t{j}")
        m.Add(t >= en[ops[-1]] - int(pb.due[j]))
        tard.append((int(pb.weight[j]), t))
    wt = sum(w * t for w, t in tard) if tard else 0
    wmax = int(sum(w for w, _ in tard)) * (2 * H) + 1
    if mode == ON_TIME:
        m.Minimize(wt * (2 * H + 1) + cmax)
    else:
        m.Minimize(cmax * wmax + wt)
    if hint is not None:
        hs, hm = hint
        for o in range(O):
            if o in pb.frozen:
                continue
            m.AddHint(st[o], int(hs[o]))
            for k in pb.wc_machines[pb.wc[o]]:
                if (o, int(k)) in pres:
                    m.AddHint(pres[(o, int(k))], int(hm[o]) == int(k))
    sv = cp_model.CpSolver()
    sv.parameters.max_time_in_seconds = max(0.1, float(time_limit))
    sv.parameters.num_search_workers = workers or min(8, os.cpu_count() or 1)
    sv.parameters.random_seed = int(seed)
    sv.parameters.log_search_progress = bool(log)
    status = sv.Solve(m)
    info = {"status": sv.StatusName(status), "seconds": time.perf_counter() - t0, "bound": None}
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, None, info
    start = np.array([sv.Value(v) for v in st], np.int64)
    mach = np.zeros(O, np.int64)
    for o in range(O):
        if o in pb.frozen:
            mach[o] = pb.frozen[o][0]
        else:
            ms = pb.wc_machines[pb.wc[o]]
            mach[o] = int(ms[0]) if len(ms) == 1 else next(int(k) for k in ms if sv.Value(pres[(o, int(k))]))
    info["bound"] = sv.BestObjectiveBound()
    info["optimal"] = status == cp_model.OPTIMAL
    if tidy:
        start = compact(pb, start, mach)
    return start, mach, info


def compact(pb, start, mach):
    """Move every step as early as it can go, keeping each machine's order of work: nothing ends later."""
    O = pb.O
    start = start.copy()
    order = np.lexsort((np.arange(O), start))
    busy = {k: [] for k in range(pb.n_machines)}             # (start, end) placed so far, per machine
    for (k, a, b) in pb.downtime:
        busy[int(k)].append((int(a), int(b)))
    job_ready = {j: int(pb.release[j]) for j in range(pb.J)}
    pos_in_job = {}
    for j, ops in enumerate(pb.job_ops):
        for i, o in enumerate(ops):
            pos_in_job[int(o)] = (j, i)
    machine_last = {k: 0 for k in range(pb.n_machines)}
    done_end = {}
    for o in order:
        o = int(o)
        j, i = pos_in_job[o]
        d = int(pb.dur[o])
        if o in pb.frozen:
            s = int(pb.frozen[o][1])
        else:
            prev = int(pb.job_ops[j][i - 1]) if i > 0 else None
            t = max(job_ready[j], done_end[prev] if prev is not None else 0, machine_last[int(mach[o])])
            s = t
            for (a, b) in sorted(busy[int(mach[o])]):
                if b <= s:
                    continue
                if a >= s + d:
                    break
                s = b
        start[o] = s
        done_end[o] = s + d
        machine_last[int(mach[o])] = max(machine_last[int(mach[o])], s + d)
        busy[int(mach[o])].append((s, s + d))
    return start


def plan(pb, mode=ON_TIME, time_limit=10.0, seed=1, search_share=0.3, workers=None):
    """Sequence search first (a share of the time), then CP-SAT from the best sequence; the better plan is kept."""
    t0 = time.perf_counter()
    bk = Booker(pb, mode)
    seq, v, inf = bk.search(time_limit * search_share, seed=seed)
    hs, hm = bk.schedule(seq)
    left = max(0.2, time_limit - (time.perf_counter() - t0))
    s2, m2, info = solve(pb, mode, left, hint=(hs, hm), workers=workers, seed=seed)
    best = (hs, hm, "sequence search")
    if s2 is not None:
        v2 = score_of(s2, bk.jo, bk.jn, pb.dur, pb.due, pb.weight, mode, bk.big)[0]
        if v2 <= v:
            best = (s2, m2, "CP-SAT")
    info.update({"search": inf, "seconds": time.perf_counter() - t0, "chosen": best[2]})
    return best[0], best[1], info
