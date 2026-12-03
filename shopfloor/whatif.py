"""
Changing the plan part-way: a rush order comes in, or a machine breaks down. Steps that started before "now" stay
as they are (those running on a machine that breaks down are started again after the repair); everything else is
planned again from now on.
"""

from __future__ import annotations

import copy

import numpy as np

from .model import Problem, merge_downtime


def from_now(pb: Problem, start, mach, now, downtime=()):
    """The same problem with steps that started before `now` fixed and nothing else starting before `now`.
    downtime: extra (machine, from, to) windows; a step running on that machine when it goes down is planned again."""
    start, mach = np.asarray(start), np.asarray(mach)
    down = merge_downtime(list(pb.downtime) + [tuple(int(v) for v in d) for d in downtime])
    frozen = dict(pb.frozen)
    for o in range(pb.O):
        if o in frozen or start[o] >= now:
            continue
        s, e, k = int(start[o]), int(start[o] + pb.dur[o]), int(mach[o])
        hit = any(k == int(m) and s < int(b) and e > int(a) for (m, a, b) in downtime)
        if not hit:
            frozen[o] = (k, s)
    # a step after a re-planned step of the same order cannot stay fixed either
    for ops in pb.job_ops:
        free = False
        for o in ops:
            o = int(o)
            if o not in frozen:
                free = True
            elif free and o not in pb.frozen:
                del frozen[o]
    q = copy.copy(pb)
    q.frozen = frozen
    q.downtime = down
    q.release = np.maximum(pb.release, int(now))
    return q


def add_order(pb: Problem, steps, due, weight, release, name):
    """A new order: steps = [(work centre, minutes)]."""
    q = copy.copy(pb)
    first = pb.O
    ops = list(range(first, first + len(steps)))
    q.job_ops = list(pb.job_ops) + [np.array(ops, np.int64)]
    q.wc = np.concatenate([pb.wc, [w for w, _ in steps]]).astype(np.int64)
    q.dur = np.concatenate([pb.dur, [d for _, d in steps]]).astype(np.int64)
    q.release = np.concatenate([pb.release, [release]]).astype(np.int64)
    q.due = np.concatenate([pb.due, [due]]).astype(np.int64)
    q.weight = np.concatenate([pb.weight, [weight]]).astype(np.int64)
    q.job_names = list(pb.job_names) + [name]
    q.op_labels = list(pb.op_labels) + [pb.wc_names[w] for w, _ in steps]
    q.job_of = np.concatenate([pb.job_of, np.full(len(steps), pb.J)]).astype(np.int64)
    return q
