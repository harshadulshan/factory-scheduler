"""
The plans the app shows: the planner's (sequence search, then CP-SAT), and planning by hand for comparison.

By hand means what a planner does with a planning board: take the orders one by one (as they came in, or by due
date) and book each step on the first free slot of a machine that can do it. The better of those two is shown.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from . import check, cpsat
from .decode import ON_TIME, SOONEST, Booker, score_of

__all__ = ["Plan", "plan", "by_hand", "ON_TIME", "SOONEST"]


@dataclass
class Plan:
    pb: object
    start: np.ndarray
    mach: np.ndarray
    method: str
    seconds: float = 0.0
    info: dict = field(default_factory=dict)

    @property
    def end(self):
        return self.start + self.pb.dur

    def measures(self):
        return check.measures(self.pb, self.start)

    def problems(self):
        return check.problems(self.pb, self.start, self.mach)

    def utilisation(self):
        """Share of the time up to the last finish that each machine works."""
        mk = max(self.measures()["makespan"], 1)
        busy = np.zeros(self.pb.n_machines)
        for o in range(self.pb.O):
            busy[self.mach[o]] += self.pb.dur[o]
        return busy / mk


def plan(pb, mode=ON_TIME, time_limit=10.0, seed=1, workers=None) -> Plan:
    t0 = time.perf_counter()
    s, m, info = cpsat.plan(pb, mode, time_limit, seed=seed, search_share=0.1, workers=workers)
    return Plan(pb, s, m, "planner", time.perf_counter() - t0, info)


def by_hand(pb, mode=ON_TIME) -> Plan:
    t0 = time.perf_counter()
    bk = Booker(pb, mode)
    orders = bk.orders()
    best = None
    for name in ("as listed", "earliest due date"):
        s, m = bk.schedule(orders[name])
        v = score_of(s, bk.jo, bk.jn, pb.dur, pb.due, pb.weight, mode, bk.big)[0]
        if best is None or v < best[0]:
            best = (v, s, m, name)
    return Plan(pb, best[1], best[2], "by hand", time.perf_counter() - t0, {"rule": best[3]})
