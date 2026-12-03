"""
Flow shop sequencing: every order visits the same machines in the same order; the planner chooses the order in
which the orders go through.

NEH (Nawaz, Enscore & Ham 1983) builds a sequence by inserting the orders one at a time, longest first, each where
it delays the last finish least, with Taillard's (1990) acceleration so that trying every position costs as much as
one schedule evaluation. The iterated greedy of Ruiz & Stützle (2007) then repeats: take d orders out at random, put
each back where it fits best, improve by moving single orders, and keep the result if it is better (or, now and
then, slightly worse, so the search does not get stuck). Compiled with numba.

Processing times p[machine, job] in whole minutes.
"""

from __future__ import annotations

import time

import numba as nb
import numpy as np

# ------------------------------------------------------------------------------------------------ the generator
def taillard_instance(seed, n, m):
    """Taillard's (1993) instances from their published seeds: p[machine, job] uniform on 1..99."""
    M, a, b, c = 2147483647, 16807, 127773, 2836
    p = np.zeros((m, n), np.int64)
    for i in range(m):
        for j in range(n):
            k = seed // b
            seed = a * (seed % b) - k * c
            if seed < 0:
                seed += M
            p[i, j] = 1 + int(seed / M * 99)
    return p


# ------------------------------------------------------------------------------------------------ evaluation
@nb.njit(cache=True)
def makespan(seq, p):
    """When the last order leaves the last machine."""
    m = p.shape[0]
    c = np.zeros(m, np.int64)
    for j in seq:
        c[0] += p[0, j]
        for i in range(1, m):
            c[i] = max(c[i], c[i - 1]) + p[i, j]
    return c[m - 1]


@nb.njit(cache=True)
def completion_times(seq, p):
    """c[machine, position]: when each order leaves each machine."""
    m, n = p.shape[0], len(seq)
    c = np.zeros((m, n), np.int64)
    for k in range(n):
        j = seq[k]
        for i in range(m):
            a = c[i, k - 1] if k > 0 else 0
            b = c[i - 1, k] if i > 0 else 0
            c[i, k] = max(a, b) + p[i, j]
    return c


@nb.njit(cache=True)
def _best_insert(seq, l, job, p, e, q):
    """Best place to put `job` into seq[:l] (Taillard's acceleration). Returns (position, makespan); ties: the
    first position."""
    m = p.shape[0]
    for k in range(l):                                   # heads
        jk = seq[k]
        for i in range(m):
            a = e[k - 1, i] if k > 0 else 0
            b = e[k, i - 1] if i > 0 else 0
            e[k, i] = max(a, b) + p[i, jk]
    for k in range(l - 1, -1, -1):                       # tails
        jk = seq[k]
        for i in range(m - 1, -1, -1):
            a = q[k + 1, i] if k < l - 1 else 0
            b = q[k, i + 1] if i < m - 1 else 0
            q[k, i] = max(a, b) + p[i, jk]
    best, bpos = 1 << 62, 0
    for pos in range(l + 1):
        f = 0
        val = 0
        for i in range(m):
            a = e[pos - 1, i] if pos > 0 else 0
            f = max(f, a) + p[i, job]
            t = f + (q[pos, i] if pos < l else 0)
            if t > val:
                val = t
        if val < best:
            best, bpos = val, pos
    return bpos, best


@nb.njit(cache=True)
def _insert_at(seq, l, job, pos):
    for k in range(l, pos, -1):
        seq[k] = seq[k - 1]
    seq[pos] = job


@nb.njit(cache=True)
def _remove_at(seq, l, pos):
    job = seq[pos]
    for k in range(pos, l - 1):
        seq[k] = seq[k + 1]
    return job


@nb.njit(cache=True)
def neh(p, order):
    """NEH: insert the orders one by one in the given order (usually longest first) where they fit best."""
    m, n = p.shape
    seq = np.empty(n, np.int64)
    e = np.empty((n + 1, m), np.int64)
    q = np.empty((n + 1, m), np.int64)
    seq[0] = order[0]
    cmax = 0
    for k in range(1, n):
        pos, cmax = _best_insert(seq, k, order[k], p, e, q)
        _insert_at(seq, k, order[k], pos)
    if n == 1:
        cmax = makespan(seq, p)
    return seq, cmax


@nb.njit(cache=True)
def _local_search(seq, cmax, p, e, q):
    """Take each order out in turn (random order) and put it back where it fits best; repeat while it helps."""
    n = len(seq)
    improved = True
    while improved:
        improved = False
        perm = np.random.permutation(n)
        for r in perm:
            job = seq[r]
            pos0 = -1
            for k in range(n):
                if seq[k] == job:
                    pos0 = k
                    break
            _remove_at(seq, n, pos0)
            pos, val = _best_insert(seq, n - 1, job, p, e, q)
            if val < cmax:
                _insert_at(seq, n - 1, job, pos)
                cmax = val
                improved = True
            else:
                _insert_at(seq, n - 1, job, pos0)
    return cmax


@nb.njit(cache=True)
def _seed(s):
    np.random.seed(s)


@nb.njit(cache=True)
def _ig_iterations(cur, ccur, best, cbest, p, d, temp, iters):
    """A number of iterated-greedy rounds (Ruiz & Stützle 2007, with local search)."""
    m, n = p.shape
    e = np.empty((n + 1, m), np.int64)
    q = np.empty((n + 1, m), np.int64)
    work = np.empty(n, np.int64)
    removed = np.empty(d, np.int64)
    for _ in range(iters):
        work[:] = cur
        l = n
        for k in range(d):                                # destruction
            pos = np.random.randint(0, l)
            removed[k] = _remove_at(work, l, pos)
            l -= 1
        for k in range(d):                                # construction
            pos, val = _best_insert(work, l, removed[k], p, e, q)
            _insert_at(work, l, removed[k], pos)
            l += 1
        val = _local_search(work, makespan(work, p), p, e, q)
        if val < ccur:
            cur[:] = work
            ccur = val
            if val < cbest:
                best[:] = work
                cbest = val
        elif np.random.random() < np.exp(-(val - ccur) / temp):
            cur[:] = work
            ccur = val
    return ccur, cbest


def iterated_greedy(p, time_limit, seed=1, d=4, T=0.4, target=None):
    """Best sequence found within time_limit seconds: (sequence, makespan, info). target: stop when reached."""
    t0 = time.perf_counter()
    m, n = p.shape
    p = np.ascontiguousarray(p, np.int64)
    order = np.argsort(-p.sum(axis=0), kind="stable").astype(np.int64)
    seq, c_neh = neh(p, order)
    _seed(int(seed))
    e = np.empty((n + 1, m), np.int64)
    q = np.empty((n + 1, m), np.int64)
    cur = seq.copy()
    ccur = _local_search(cur, c_neh, p, e, q) if n > 1 else c_neh
    best, cbest = cur.copy(), ccur
    temp = T * p.sum() / (n * m * 10)
    d = min(d, max(n - 1, 1))
    deadline = t0 + time_limit
    iters, chunk = 0, 1
    while time.perf_counter() < deadline and n > 1 and (target is None or cbest > target):
        s = time.perf_counter()
        ccur, cbest = _ig_iterations(cur, ccur, best, cbest, p, d, temp, chunk)
        iters += chunk
        took = time.perf_counter() - s
        if took < 0.02:
            chunk *= 2
        elif took > 0.1 and chunk > 1:
            chunk //= 2
    return best, int(cbest), {"neh": int(c_neh), "iterations": iters, "seconds": time.perf_counter() - t0}


def schedule(seq, p):
    """Start times as a general schedule: (start, machine) for step j*m + i (order j on machine i)."""
    m, n = p.shape
    c = completion_times(np.asarray(seq, np.int64), p)
    start = np.zeros(m * n, np.int64)
    mach = np.zeros(m * n, np.int64)
    for k, j in enumerate(seq):
        for i in range(m):
            start[j * m + i] = c[i, k] - p[i, j]
            mach[j * m + i] = i
    return start, mach


def warmup():
    """Compile (or load from the cache) every compiled routine once, so nothing timed pays for it."""
    p = np.array([[3, 2, 4, 1, 5, 2], [2, 4, 1, 3, 2, 5]], np.int64)
    m, n = p.shape
    seq, c = neh(p, np.arange(n, dtype=np.int64))
    e = np.empty((n + 1, m), np.int64)
    q = np.empty((n + 1, m), np.int64)
    _seed(0)
    c = _local_search(seq, c, p, e, q)
    _ig_iterations(seq.copy(), c, seq.copy(), c, p, 2, 1.0, 1)
    completion_times(seq, p)
