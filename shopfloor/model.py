"""
The factory as the planner sees it: orders, each made by a route of steps; each step runs on one machine of a work
centre (a work centre may have several identical machines); release and due times; priorities; machines down for
repair; steps already running that must stay where they are.

All times are working minutes from the start of the plan; the calendar turns them into dates and clock times.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np


def merge_downtime(windows):
    """Downtime windows (machine, start, end), overlapping or touching windows of a machine joined into one."""
    out = []
    by = {}
    for (k, a, b) in windows:
        if int(b) > int(a):
            by.setdefault(int(k), []).append((int(a), int(b)))
    for k in sorted(by):
        cur = None
        for a, b in sorted(by[k]):
            if cur and a <= cur[1]:
                cur[1] = max(cur[1], b)
            else:
                if cur:
                    out.append((k, cur[0], cur[1]))
                cur = [a, b]
        out.append((k, cur[0], cur[1]))
    return out


@dataclass
class Problem:
    job_ops: list                      # per order: array of its step ids in route order
    wc: np.ndarray                     # (O,) work centre of each step
    dur: np.ndarray                    # (O,) minutes
    wc_machines: list                  # per work centre: array of machine ids
    release: np.ndarray                # (J,) earliest start, minutes
    due: np.ndarray                    # (J,) due, minutes (a large number if none)
    weight: np.ndarray                 # (J,) priority weight for lateness
    downtime: list = field(default_factory=list)       # (machine, start, end)
    frozen: dict = field(default_factory=dict)         # step id -> (machine, start): already running or done
    job_names: list = None
    wc_names: list = None
    machine_names: list = None
    op_labels: list = None             # per step: text (e.g. "Sewing")

    def __post_init__(self):
        self.job_ops = [np.asarray(o, np.int64) for o in self.job_ops]
        self.wc = np.asarray(self.wc, np.int64)
        self.dur = np.asarray(self.dur, np.int64)
        self.wc_machines = [np.asarray(m, np.int64) for m in self.wc_machines]
        J = len(self.job_ops)
        self.release = np.zeros(J, np.int64) if self.release is None else np.asarray(self.release, np.int64)
        self.due = np.full(J, 1 << 40, np.int64) if self.due is None else np.asarray(self.due, np.int64)
        self.weight = np.ones(J, np.int64) if self.weight is None else np.asarray(self.weight, np.int64)
        self.downtime = merge_downtime(self.downtime)
        self.job_of = np.empty(len(self.dur), np.int64)
        for j, ops in enumerate(self.job_ops):
            self.job_of[ops] = j
        n_m = int(max((int(m.max()) for m in self.wc_machines if len(m)), default=-1)) + 1
        self.n_machines = n_m
        self.job_names = self.job_names or [f"Order {j + 1}" for j in range(J)]
        self.wc_names = self.wc_names or [f"Work centre {k + 1}" for k in range(len(self.wc_machines))]
        self.machine_names = self.machine_names or [f"Machine {k + 1}" for k in range(n_m)]
        self.op_labels = self.op_labels or [self.wc_names[w] for w in self.wc]

    @property
    def J(self):
        return len(self.job_ops)

    @property
    def O(self):
        return len(self.dur)

    def flat(self):
        """Arrays for the compiled code: ops of each job (padded), counts, machine lists (padded)."""
        J = self.J
        L = max((len(o) for o in self.job_ops), default=0)
        jo = np.full((J, max(L, 1)), -1, np.int64)
        jn = np.zeros(J, np.int64)
        for j, o in enumerate(self.job_ops):
            jo[j, :len(o)] = o
            jn[j] = len(o)
        K = max((len(m) for m in self.wc_machines), default=1)
        wm = np.full((len(self.wc_machines), max(K, 1)), -1, np.int64)
        wn = np.zeros(len(self.wc_machines), np.int64)
        for w, m in enumerate(self.wc_machines):
            wm[w, :len(m)] = m
            wn[w] = len(m)
        return jo, jn, wm, wn


def from_jobshop(text):
    """A job shop instance in the standard format (jobs machines, then per job: machine time pairs)."""
    nums = [int(t) for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
            for t in line.split()]
    J, M = nums[0], nums[1]
    k = 2
    job_ops, wc, dur = [], [], []
    for j in range(J):
        ops = []
        for _ in range(M):
            m, t = nums[k], nums[k + 1]
            k += 2
            ops.append(len(dur))
            wc.append(m)
            dur.append(t)
        job_ops.append(ops)
    return Problem(job_ops, wc, dur, [[m] for m in range(M)], None, None, None,
                   machine_names=[f"M{m + 1}" for m in range(M)], wc_names=[f"M{m + 1}" for m in range(M)])


def from_flowshop(p):
    """A flow shop: p[machine, job]; every job visits machines 0, 1, ..., m-1."""
    m, n = p.shape
    job_ops, wc, dur = [], [], []
    for j in range(n):
        job_ops.append(list(range(len(dur), len(dur) + m)))
        wc += list(range(m))
        dur += [int(p[i, j]) for i in range(m)]
    return Problem(job_ops, wc, dur, [[i] for i in range(m)], None, None, None)


# ------------------------------------------------------------------------------------------------ calendar
@dataclass
class Calendar:
    """Working time: a shift from `start` to `end` o'clock on the working weekdays (0 = Monday)."""
    first_day: dt.date
    start: dt.time = dt.time(8, 0)
    end: dt.time = dt.time(17, 0)
    weekdays: tuple = (0, 1, 2, 3, 4, 5)

    @property
    def per_day(self):
        return (self.end.hour * 60 + self.end.minute) - (self.start.hour * 60 + self.start.minute)

    def is_working(self, d):
        return d.weekday() in self.weekdays

    def day_index(self, d):
        """Working days before date d (d itself not counted)."""
        n, x = 0, self.first_day
        while x < d:
            n += self.is_working(x)
            x += dt.timedelta(days=1)
        return n

    def nth_day(self, k):
        """The date of working day k (0 = first working day on or after first_day)."""
        x = self.first_day
        while not self.is_working(x):
            x += dt.timedelta(days=1)
        while k > 0:
            x += dt.timedelta(days=1)
            if self.is_working(x):
                k -= 1
        return x

    def to_datetime(self, minute, closing=False):
        """Working minute -> date and clock time. closing: a time exactly at the end of a shift stays on that day."""
        minute = int(minute)
        d, r = divmod(minute, self.per_day)
        if closing and r == 0 and d > 0:
            d, r = d - 1, self.per_day
        base = dt.datetime.combine(self.nth_day(d), self.start)
        return base + dt.timedelta(minutes=r)

    def minute_of(self, when):
        """Date (end of that working day) or datetime -> working minute."""
        if isinstance(when, dt.datetime):
            d = when.date()
            k = self.day_index(d)
            if not self.is_working(d):
                return k * self.per_day
            t = when.hour * 60 + when.minute - (self.start.hour * 60 + self.start.minute)
            return k * self.per_day + int(min(max(t, 0), self.per_day))
        k = self.day_index(when)
        return (k + (1 if self.is_working(when) else 0)) * self.per_day
