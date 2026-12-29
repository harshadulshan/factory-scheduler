"""
From an order sequence to a schedule, and a search over sequences.

The orders are booked one after the other: each step of an order goes into the earliest gap, after the previous
step, on the machine of its work centre where it finishes soonest (machine downtime and steps already running are
booked first). Any sequence gives a valid schedule this way; iterated greedy (as in flowshop.py, after Ruiz &
Stützle 2007) searches for the sequence whose schedule scores best.

Scores: "on time" counts weighted lateness first, then when everything is done; "soonest" the other way round.
"""

from __future__ import annotations

import time

import numba as nb
import numpy as np

ON_TIME, SOONEST = 0, 1


@nb.njit(cache=True)
def _gap(bs, be, cnt, m, t, d):
    """Earliest start >= t of a free stretch of length d on machine m (busy intervals sorted by start)."""
    s = t
    for k in range(cnt[m]):
        a, b = bs[m, k], be[m, k]
        if b <= s:
            continue
        if a >= s + d:
            break
        s = b
    return s


@nb.njit(cache=True)
def _book(bs, be, cnt, m, s, e):
    k = cnt[m]
    while k > 0 and bs[m, k - 1] > s:
        bs[m, k] = bs[m, k - 1]
        be[m, k] = be[m, k - 1]
        k -= 1
    bs[m, k] = s
    be[m, k] = e
    cnt[m] += 1


@nb.njit(cache=True)
def decode(perm, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0):
    """Book the orders in the order `perm`. Returns start and machine of every step."""
    O = len(dur)
    bs, be, cnt = bs0.copy(), be0.copy(), cnt0.copy()
    start = np.zeros(O, np.int64)
    mach = np.zeros(O, np.int64)
    for j in perm:
        t = release[j]
        for k in range(jn[j]):
            o = jo[j, k]
            if fz_start[o] >= 0:
                start[o], mach[o] = fz_start[o], fz_mach[o]
                t = max(t, fz_start[o] + dur[o])
                continue
            w = wc[o]
            best_e, best_s, best_m = 1 << 62, 0, -1
            for i in range(wn[w]):
                m = wm[w, i]
                s = _gap(bs, be, cnt, m, t, dur[o])
                if s + dur[o] < best_e:
                    best_e, best_s, best_m = s + dur[o], s, m
            _book(bs, be, cnt, best_m, best_s, best_e)
            start[o], mach[o] = best_s, best_m
            t = best_e
    return start, mach


@nb.njit(cache=True)
def score_of(start, jo, jn, dur, due, weight, mode, big):
    """(score, weighted lateness, finish of everything)."""
    wt, cmax = 0, 0
    for j in range(jo.shape[0]):
        c = 0
        for k in range(jn[j]):
            o = jo[j, k]
            c = max(c, start[o] + dur[o])
        if c > cmax:
            cmax = c
        if c > due[j]:
            wt += weight[j] * (c - due[j])
    if mode == ON_TIME:
        return wt * big + cmax, wt, cmax
    return cmax * big + wt, wt, cmax


@nb.njit(cache=True)
def _eval(perm, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode, big):
    start, _ = decode(perm, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0)
    return score_of(start, jo, jn, dur, due, weight, mode, big)[0]


@nb.njit(cache=True)
def _best_insert(seq, l, job, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight,
                 mode, big):
    """Best position for `job` in seq[:l] (each position decoded in full). Returns (position, score)."""
    trial = np.empty(l + 1, np.int64)
    best, bpos = 1 << 62, 0
    for pos in range(l + 1):
        trial[:pos] = seq[:pos]
        trial[pos] = job
        trial[pos + 1:] = seq[pos:l]
        v = _eval(trial, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode, big)
        if v < best:
            best, bpos = v, pos
    return bpos, best


@nb.njit(cache=True)
def _ins(seq, l, job, pos):
    for k in range(l, pos, -1):
        seq[k] = seq[k - 1]
    seq[pos] = job


@nb.njit(cache=True)
def _rem(seq, l, pos):
    job = seq[pos]
    for k in range(pos, l - 1):
        seq[k] = seq[k + 1]
    return job


@nb.njit(cache=True)
def construct(order, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode, big):
    """NEH-style: insert the orders one by one (in `order`) where the score is best."""
    n = len(order)
    seq = np.empty(n, np.int64)
    seq[0] = order[0]
    v = 0
    for k in range(1, n):
        pos, v = _best_insert(seq, k, order[k], jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0,
                              due, weight, mode, big)
        _ins(seq, k, order[k], pos)
    if n == 1:
        v = _eval(seq, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode, big)
    return seq, v


@nb.njit(cache=True)
def _local(seq, v, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode, big,
           passes):
    n = len(seq)
    for _ in range(passes):
        improved = False
        for r in np.random.permutation(n):
            job = seq[r]
            pos0 = 0
            for k in range(n):
                if seq[k] == job:
                    pos0 = k
                    break
            _rem(seq, n, pos0)
            pos, nv = _best_insert(seq, n - 1, job, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0,
                                   cnt0, due, weight, mode, big)
            if nv < v:
                _ins(seq, n - 1, job, pos)
                v = nv
                improved = True
            else:
                _ins(seq, n - 1, job, pos0)
        if not improved:
            break
    return v


@nb.njit(cache=True)
def _seed(s):
    np.random.seed(s)


@nb.njit(cache=True)
def _rounds(cur, vcur, best, vbest, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due,
            weight, mode, big, d, temp, iters, passes):
    n = len(cur)
    work = np.empty(n, np.int64)
    removed = np.empty(d, np.int64)
    for _ in range(iters):
        work[:] = cur
        l = n
        for k in range(d):
            removed[k] = _rem(work, l, np.random.randint(0, l))
            l -= 1
        for k in range(d):
            pos, v = _best_insert(work, l, removed[k], jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0,
                                  cnt0, due, weight, mode, big)
            _ins(work, l, removed[k], pos)
            l += 1
        v = _local(work, v, jo, jn, wc, dur, wm, wn, release, fz_start, fz_mach, bs0, be0, cnt0, due, weight, mode,
                   big, passes)
        if v < vcur:
            cur[:] = work
            vcur = v
            if v < vbest:
                best[:] = work
                vbest = v
        elif temp > 0 and np.random.random() < np.exp(-(v - vcur) / temp):
            cur[:] = work
            vcur = v
    return vcur, vbest


class Booker:
    """The compiled pieces for one problem."""

    def __init__(self, pb, mode=ON_TIME):
        self.pb, self.mode = pb, mode
        self.jo, self.jn, self.wm, self.wn = pb.flat()
        O, M = pb.O, max(pb.n_machines, 1)
        cap = O + len(pb.downtime) + 2
        self.bs0 = np.zeros((M, cap), np.int64)
        self.be0 = np.zeros((M, cap), np.int64)
        self.cnt0 = np.zeros(M, np.int64)
        self.fz_start = np.full(O, -1, np.int64)
        self.fz_mach = np.full(O, -1, np.int64)
        for (m, s, e) in pb.downtime:
            _book(self.bs0, self.be0, self.cnt0, int(m), int(s), int(e))
        for o, (m, s) in pb.frozen.items():
            self.fz_start[o], self.fz_mach[o] = int(s), int(m)
            _book(self.bs0, self.be0, self.cnt0, int(m), int(s), int(s) + int(pb.dur[o]))
        horizon = int(pb.dur.sum()) + int(pb.release.max(initial=0)) + sum(int(e) - int(s) for _, s, e in pb.downtime)
        horizon += max((int(s) + int(pb.dur[o]) for o, (_, s) in pb.frozen.items()), default=0)
        self.horizon = horizon
        self.big = horizon + 1 if mode == ON_TIME else int((pb.weight.sum()) * (horizon + 1)) + 1
        self.args = (self.jo, self.jn, pb.wc, pb.dur, self.wm, self.wn, pb.release, self.fz_start, self.fz_mach,
                     self.bs0, self.be0, self.cnt0)

    def schedule(self, perm):
        return decode(np.asarray(perm, np.int64), *self.args)

    def score(self, perm):
        start, _ = self.schedule(perm)
        return score_of(start, self.jo, self.jn, self.pb.dur, self.pb.due, self.pb.weight, self.mode, self.big)

    def orders(self):
        """Starting sequences people use: as listed, earliest due date, longest work first."""
        pb = self.pb
        work = np.array([pb.dur[o].sum() for o in pb.job_ops])
        return {"as listed": np.arange(pb.J), "earliest due date": np.lexsort((np.arange(pb.J), pb.due)),
                "longest first": np.argsort(-work, kind="stable")}

    def search(self, time_limit, seed=1, d=4, T=0.4, passes=2):
        """Iterated greedy over order sequences. Returns (sequence, score, info)."""
        t0 = time.perf_counter()
        pb = self.pb
        n = pb.J
        extra = (pb.due, pb.weight, self.mode, self.big)
        starts = self.orders()
        firsts = {k: self.score(v)[0] for k, v in starts.items()}
        key = min(firsts, key=firsts.get)
        if n <= 1:
            return starts[key], firsts[key], {"start": key, "iterations": 0, "seconds": time.perf_counter() - t0}
        seq, v = construct(starts["earliest due date" if self.mode == ON_TIME else "longest first"].astype(np.int64),
                           *self.args, *extra)
        if firsts[key] < v:
            seq, v = starts[key].astype(np.int64).copy(), firsts[key]
        _seed(int(seed))
        cur, vcur = seq.copy(), v
        best, vbest = seq.copy(), v
        temp = T * float(pb.dur.sum()) / (max(n, 1) * 10) if self.mode == SOONEST else 0.0
        d = min(d, n - 1)
        deadline = t0 + time_limit
        iters, chunk = 0, 1
        while time.perf_counter() < deadline:
            s = time.perf_counter()
            vcur, vbest = _rounds(cur, vcur, best, vbest, *self.args, *extra, d, temp, chunk, passes)
            iters += chunk
            took = time.perf_counter() - s
            if took < 0.02:
                chunk *= 2
            elif took > 0.15 and chunk > 1:
                chunk //= 2
        return best, int(vbest), {"start": key, "iterations": iters, "seconds": time.perf_counter() - t0}


def warmup():
    """Compile (or load from the cache) the compiled routines once."""
    from .model import Problem
    pb = Problem([[0, 1], [2, 3], [4]], [0, 1, 1, 0, 1], [3, 2, 4, 1, 2], [[0], [1, 2]], [0, 0, 0], [5, 9, 4],
                 [1, 2, 1], downtime=[(1, 6, 8)])
    for mode in (ON_TIME, SOONEST):
        bk = Booker(pb, mode)
        extra = (pb.due, pb.weight, mode, bk.big)
        seq, v = construct(np.arange(3, dtype=np.int64), *bk.args, *extra)
        _seed(0)
        _rounds(seq.copy(), v, seq.copy(), v, *bk.args, *extra, 1, 0.0, 1, 1)
