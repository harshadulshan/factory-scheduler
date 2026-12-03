"""
Engine checks: the step-by-step checker catches every kind of bad schedule; the flow shop code reproduces the
published NEH and Taillard's instances; any order sequence books a valid schedule (parallel machines, releases,
downtime, started steps); CP-SAT plans are valid and solve small problems to the optimum; the planner never does
worse than booking by hand; what-ifs keep started steps and respect breakdowns; calendar, demo, workbook, chart, PDF.

    python tests/verify_engine.py      # about 3 minutes
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import sys

ROOT = os.environ.get("FS_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from shopfloor import (check, cpsat, decode, demo, flowshop, gantt, jsdata, model, planner, report,  # noqa: E402
                       whatif, workbook)
from shopfloor.model import Calendar, Problem  # noqa: E402

passed, failed = 0, []


def ok(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed.append(name)
        print(f"  FAIL  {name}  {detail}")


flowshop.warmup()
decode.warmup()


def random_problem(rng, J=None, frozen=False, down=True):
    """Orders with routes over work centres that have 1-3 machines, releases, due dates, downtime."""
    W = int(rng.integers(2, 5))
    wc_machines, k = [], 0
    for w in range(W):
        n = int(rng.integers(1, 4))
        wc_machines.append(list(range(k, k + n)))
        k += n
    J = J or int(rng.integers(3, 12))
    job_ops, wc, dur = [], [], []
    for j in range(J):
        steps = rng.choice(W, size=int(rng.integers(1, W + 1)), replace=False)
        ops = []
        for w in steps:
            ops.append(len(dur))
            wc.append(int(w))
            dur.append(int(rng.integers(0 if rng.random() < 0.05 else 1, 40)))
        job_ops.append(ops)
    release = rng.integers(0, 30, size=J)
    due = release + rng.integers(20, 160, size=J)
    weight = rng.choice([1, 3, 9], size=J)
    downtime = [(int(rng.integers(0, k)), int(a), int(a) + int(rng.integers(5, 30)))
                for a in rng.integers(0, 120, size=int(rng.integers(0, 3) if down else 0))]
    return Problem(job_ops, wc, dur, wc_machines, release, due, weight, downtime=downtime)


# ------------------------------------------------------------------------------------------------ the checker
print("The checker")
pb0 = Problem([[0, 1], [2, 3]], [0, 1, 0, 1], [10, 5, 4, 6], [[0], [1, 2]], [0, 2], [30, 30], [1, 1],
              downtime=[(1, 40, 50)])
good_s, good_m = np.array([0, 10, 10, 14]), np.array([0, 1, 0, 2])
ok("a valid schedule passes", check.problems(pb0, good_s, good_m) == [], check.problems(pb0, good_s, good_m))


def caught(name, s, m, word, pb=pb0):
    e = check.problems(pb, np.array(s), np.array(m))
    ok(f"caught: {name}", any(word in x for x in e), e)


caught("a machine doing two things at once", [0, 10, 5, 14], [0, 1, 0, 2], "two things")
caught("a step on another work centre's machine", [0, 10, 10, 14], [0, 1, 1, 2], "another work centre")
caught("a step before the previous step ends", [0, 8, 10, 14], [0, 1, 0, 2], "before the one before")
caught("a start before the release", [0, 10, 1, 14], [0, 1, 0, 2], "released")
caught("working while the machine is down", [0, 38, 10, 14], [0, 1, 0, 2], "two things")
pbf = Problem(pb0.job_ops, pb0.wc, pb0.dur, pb0.wc_machines, pb0.release, pb0.due, pb0.weight, frozen={0: (0, 0)})
caught("a started step that was moved", [1, 11, 11, 15], [0, 1, 0, 2], "moved", pbf)
ok("caught: a step missing", check.problems(pb0, np.array([0, 10, 10]), np.array([0, 1, 0])) != [])
ms = check.measures(pb0, good_s)
ok("measures: finish, lateness, late orders", ms["makespan"] == 20 and ms["late_orders"] == 0 and
   check.measures(Problem(pb0.job_ops, pb0.wc, pb0.dur, pb0.wc_machines, pb0.release, [12, 30], [3, 1]),
                  good_s)["weighted_lateness"] == 9)

# ------------------------------------------------------------------------------------------------ flow shop
print("Flow shop (Taillard)")
B = json.load(open(os.path.join(ROOT, "benchmarks", "taillard_flowshop.json")))["instances"]
P = json.load(open(os.path.join(ROOT, "benchmarks", "taillard_published.json")))
p1 = flowshop.taillard_instance(B[0]["seed"], 20, 5)
ok("Taillard's generator: ta001 as published", p1[:, 0].tolist() == [54, 79, 16, 66, 58] and int(p1.sum()) == 5153,
   (p1[:, 0].tolist(), int(p1.sum())))
rng = np.random.default_rng(0)
bad = 0
for _ in range(200):
    m, l = int(rng.integers(1, 6)), int(rng.integers(1, 9))
    p = rng.integers(1, 20, size=(m, l + 1))
    seq = np.zeros(l + 1, np.int64)
    seq[:l] = rng.permutation(l)
    e, q = np.empty((l + 2, m), np.int64), np.empty((l + 2, m), np.int64)
    pos, val = flowshop._best_insert(seq, l, l, p, e, q)
    vals = [flowshop.makespan(np.array(list(seq[:k]) + [l] + list(seq[k:l])), p) for k in range(l + 1)]
    bad += val != min(vals) or pos != int(np.argmin(vals))
ok("fast insertion = trying every position", bad == 0, bad)
neh = {}
for b in B:
    p = flowshop.taillard_instance(b["seed"], b["n"], b["m"])
    seq, c = flowshop.neh(p, np.argsort(-p.sum(axis=0), kind="stable").astype(np.int64))
    neh.setdefault(f"{b['n']}x{b['m']}", []).append(100 * (c - b["ub"]) / b["ub"])
same = ["20x5", "20x10", "20x20", "50x5", "50x10", "100x5", "100x10", "200x10"]          # bounds unchanged since
dev = max(abs(np.mean(neh[g]) - P["methods"]["NEH"]["arpd"][P["groups"].index(g)]) for g in same)
ok("NEH reproduces the published results (8 groups with unchanged bounds)", dev < 0.0006, dev)
sq, c, info = flowshop.iterated_greedy(p1, 1.5, seed=1)
ok("iterated greedy reaches the optimum of ta001 (1278)", c == 1278, c)
st_, mc_ = flowshop.schedule(sq, p1)
ok("flow shop schedule passes the checker", check.problems(model.from_flowshop(p1), st_, mc_) == [])
p41 = flowshop.taillard_instance(B[40]["seed"], 50, 10)
sq, c, info = flowshop.iterated_greedy(p41, 3.0, seed=2)
ok("iterated greedy: a permutation, never worse than NEH, near the best known",
   sorted(sq.tolist()) == list(range(50)) and c <= info["neh"] and c <= B[40]["ub"] * 1.02, (c, info["neh"]))

# ------------------------------------------------------------------------------------------------ booking
print("Booking orders and the search")
bad = 0
for it in range(60):
    pb = random_problem(rng)
    bk = decode.Booker(pb, it % 2)
    s, m = bk.schedule(rng.permutation(pb.J))
    bad += bool(check.problems(pb, s, m))
ok("any order sequence books a valid schedule (parallel machines, releases, downtime)", bad == 0, bad)
bad, worse = 0, 0
for it in range(10):
    pb = random_problem(rng, J=10)
    bk = decode.Booker(pb, decode.ON_TIME)
    seq, v, inf = bk.search(0.4, seed=it)
    s, m = bk.schedule(seq)
    bad += bool(check.problems(pb, s, m))
    starts = [bk.score(o)[0] for o in bk.orders().values()]
    worse += v > min(starts)
ok("the search: valid and never worse than its starting orders", bad == 0 and worse == 0, (bad, worse))
# the search may accept a worse sequence to move on (finish soonest), but must never report it as the best
pb = random_problem(rng, J=10)
bk = decode.Booker(pb, decode.SOONEST)
extra = (pb.due, pb.weight, decode.SOONEST, bk.big)
cur = np.arange(pb.J, dtype=np.int64)[::-1].copy()
vcur = bk.score(cur)[0]
best = cur.copy()
decode._seed(3)
_, vb = decode._rounds(cur, vcur, best, -1, *bk.args, *extra, 3, float(pb.dur.sum()), 200, 1)
ok("the search keeps the best it has seen (a worse sequence never replaces it)",
   vb == -1 and best.tolist() == np.arange(pb.J)[::-1].tolist(), vb)

# ------------------------------------------------------------------------------------------------ CP-SAT
print("CP-SAT")
ft06 = model.from_jobshop(jsdata.text("ft06"))
s, m, info = cpsat.solve(ft06, decode.SOONEST, 20.0)
ok("ft06 solved to its optimum (55)", check.measures(ft06, s)["makespan"] == 55 and info["optimal"], info)
la01 = model.from_jobshop(jsdata.text("la01"))
s, m, info = cpsat.plan(la01, decode.SOONEST, 10.0)
ok("la01: valid, optimum 666", not check.problems(la01, s, m) and check.measures(la01, s)["makespan"] == 666,
   check.measures(la01, s)["makespan"])
bad, worse = 0, 0
for it in range(8):
    pb = random_problem(rng, J=8)
    pl = planner.plan(pb, it % 2, 2.0)
    hd = planner.by_hand(pb, it % 2)
    bad += bool(pl.problems()) + bool(hd.problems())
    bk = decode.Booker(pb, it % 2)
    sv = lambda x: decode.score_of(x.start, bk.jo, bk.jn, pb.dur, pb.due, pb.weight, it % 2, bk.big)[0]  # noqa: E731
    worse += sv(pl) > sv(hd)
ok("planner and by-hand plans valid on random factories", bad == 0, bad)
ok("the planner never does worse than booking by hand", worse == 0, worse)
# the model on its own (without moving steps earlier afterwards): downtime and release dates must be in it
one = Problem([[0], [1], [2]], [0, 0, 0], [10, 10, 10], [[0]], [0, 0, 0], [500] * 3, [1] * 3, downtime=[(0, 5, 15)])
two = Problem([[0], [1]], [0, 0], [10, 10], [[0, 1]], [0, 0], [500] * 2, [1] * 2, downtime=[(0, 0, 50)])
rel = Problem([[0], [1]], [0, 0], [10, 10], [[0]], [0, 30], [500] * 2, [1] * 2)
bad = []
for name, x, best in (("downtime", one, 45), ("downtime, two machines", two, 20), ("release", rel, 40)):
    s, m, info = cpsat.solve(x, decode.SOONEST, 5.0, tidy=False)
    if check.problems(x, s, m) or check.measures(x, s)["makespan"] != best:
        bad.append((name, check.problems(x, s, m), check.measures(x, s)["makespan"]))
ok("CP-SAT model alone respects downtime and release dates (and finds the optimum)", not bad, bad)
pb = random_problem(rng, J=8)
s0, m0 = decode.Booker(pb).schedule(np.arange(pb.J))
s1 = cpsat.compact(pb, s0 + 0, m0)
ok("moving steps earlier keeps the schedule valid and ends nothing later",
   not check.problems(pb, s1, m0) and bool(((s1 + pb.dur) <= (s0 + pb.dur)).all()))
hb = planner.by_hand(pb)
bk = decode.Booker(pb)
two = [decode.score_of(bk.schedule(bk.orders()[k])[0], bk.jo, bk.jn, pb.dur, pb.due, pb.weight, 0, bk.big)[0]
       for k in ("as listed", "earliest due date")]
ok("by hand = the better of 'as listed' and 'earliest due date'",
   decode.score_of(hb.start, bk.jo, bk.jn, pb.dur, pb.due, pb.weight, 0, bk.big)[0] == min(two))

# ------------------------------------------------------------------------------------------------ what if
print("What if")
cal = demo.calendar(dt.date(2026, 11, 3))
dpb, rows = demo.build(demo.orders_table(cal), demo.routes_table(), demo.centres_table(), cal)
dp = planner.plan(dpb, planner.ON_TIME, 6.0)
dh = planner.by_hand(dpb, planner.ON_TIME)
ok("demo: 24 orders, plan valid", dpb.J == 24 and not dp.problems() and not dh.problems())
ok("demo: fewer late orders than booking by hand", dp.measures()["late_orders"] < dh.measures()["late_orders"],
   (dp.measures()["late_orders"], dh.measures()["late_orders"]))
now = 2 * cal.per_day
sew2 = dpb.machine_names.index("Sewing 2")
q = whatif.from_now(dpb, dp.start, dp.mach, now, [(sew2, now, now + 480)])
r2 = planner.plan(q, planner.ON_TIME, 4.0)
kept = all(int(r2.start[o]) == s and int(r2.mach[o]) == m for o, (m, s) in q.frozen.items())
ok("breakdown: started steps stay, new plan valid", kept and not r2.problems(), r2.problems())
ok("breakdown: nothing on the machine while it is down",
   not any(int(r2.mach[o]) == sew2 and r2.start[o] < now + 480 and r2.start[o] + dpb.dur[o] > now
           for o in range(dpb.O)))
ok("breakdown: nothing new starts before the moment it happens",
   all(r2.start[o] >= now for o in range(dpb.O) if o not in q.frozen))
hb2 = planner.by_hand(q)
ok("breakdown: booking by hand again keeps started steps and is valid", not hb2.problems() and
   all(int(hb2.start[o]) == s for o, (m, s) in q.frozen.items()), hb2.problems())
bad = 0
for it in range(20):
    rp = random_problem(rng, J=8)
    s0, m0 = decode.Booker(rp).schedule(np.arange(rp.J))
    cut = int(rng.integers(10, 60))
    rq = whatif.from_now(rp, s0, m0, cut, [(int(rng.integers(0, rp.n_machines)), cut, cut + 25)])
    s1, m1 = decode.Booker(rq, it % 2).schedule(rng.permutation(rp.J))
    bad += bool(check.problems(rq, s1, m1)) or any(s1[o] < cut for o in range(rp.O) if o not in rq.frozen)
ok("booking from a moment on: started steps stay, nothing else before it", bad == 0, bad)
bad = 0
for it in range(10):                                   # nothing started yet: machines idle until now, yet nothing
    rp = random_problem(rng, J=8, down=False)          # may be booked in the past
    s0, m0 = decode.Booker(rp).schedule(np.arange(rp.J))
    rq = whatif.from_now(rp, s0 + 200, m0, 100)
    s1, m1 = decode.Booker(rq, it % 2).schedule(rng.permutation(rp.J))
    bad += bool(rq.frozen) or bool(check.problems(rq, s1, m1)) or bool((s1 < 100).any())
ok("from a moment on with nothing started: everything starts from that moment", bad == 0, bad)
running = [o for o in range(dpb.O) if dp.mach[o] == sew2 and dp.start[o] < now < dp.start[o] + dpb.dur[o]]
ok("breakdown: a step running on the broken machine is planned again", all(o not in q.frozen for o in running))
steps = [(dpb.wc_names.index(w), int(np.ceil(s + r * 1500))) for w, s, r in demo.ROUTES["Polo shirt"]]
q2 = whatif.add_order(whatif.from_now(dpb, dp.start, dp.mach, now), steps, now + 3 * cal.per_day, 9, now, "RUSH")
r3 = planner.plan(q2, planner.ON_TIME, 4.0)
ok("rush order: planned after now, plan valid",
   not r3.problems() and all(r3.start[o] >= now for o in q2.job_ops[-1]), r3.problems())

# ------------------------------------------------------------------------------------------------ calendar
print("Calendar, demo tables, files")
c2 = Calendar(dt.date(2026, 11, 7), dt.time(8, 0), dt.time(17, 0), (0, 1, 2, 3, 4))       # a Saturday
ok("calendar: the plan starts on the next working day", c2.to_datetime(0) == dt.datetime(2026, 11, 9, 8, 0))
ok("calendar: minutes past a shift go to the next working day",
   c2.to_datetime(540 + 30) == dt.datetime(2026, 11, 10, 8, 30) and c2.to_datetime(540 * 5) ==
   dt.datetime(2026, 11, 16, 8, 0))
ok("calendar: a finish exactly at closing stays on that day",
   c2.to_datetime(540, closing=True) == dt.datetime(2026, 11, 9, 17, 0))
ok("calendar: due date = end of that working day", c2.minute_of(dt.date(2026, 11, 10)) == 1080 and
   c2.minute_of(dt.datetime(2026, 11, 10, 9, 0)) == 600)
r = demo.ROUTES["Denim jeans"][1]
o0 = [j for j, n in enumerate(dpb.job_names) if n == "PO-103"][0]
ok("step time = setup + minutes per piece x quantity",
   int(dpb.dur[dpb.job_ops[o0][1]]) == int(np.ceil(r[1] + r[2] * 1800)))
o, rr, cc, sset = workbook.read(io.BytesIO(workbook.template_bytes(cal)))
cal2 = workbook.calendar_from(sset, demo.calendar())
pb2, _ = demo.build(o, rr, cc, cal2)
ok("template reads back to the same factory", pb2.J == dpb.J and (pb2.dur == dpb.dur).all() and
   (pb2.due == dpb.due).all() and cal2.weekdays == cal.weekdays)
ok("working days: 'Mon-Sat', 'Mon, Wed, Fri'", workbook.parse_days("Mon-Sat") == (0, 1, 2, 3, 4, 5) and
   workbook.parse_days("Mon, Wed, Fri") == (0, 2, 4))
O, R, C = demo.orders_table(cal), demo.routes_table(), demo.centres_table()
for name, args, word in [
        ("a product without a route", (O.assign(Product=["Scarf"] + list(O["Product"][1:])), R, C), "no route"),
        ("an unknown work centre", (O, R.assign(**{"Work centre": ["Dyeing"] + list(R["Work centre"][1:])}), C),
         "not in Work centres"),
        ("text as a quantity", (O.astype(object).assign(Quantity=["many"] + list(O["Quantity"][1:])), R, C),
         "must be a number"),
        ("a date that is not a date", (O.astype(object).assign(**{"Due date": ["soon"] + list(O["Due date"][1:])}),
                                       R, C), "not a date"),
        ("a work centre without machines", (O, R, C.assign(Machines=[0] + list(C["Machines"][1:]))),
         "at least one machine"),
        ("an unknown priority", (O.assign(Priority=["urgent"] + list(O["Priority"][1:])), R, C), "priority")]:
    try:
        demo.build(*args, cal)
        ok(f"bad tables refused: {name}", False, "accepted")
    except ValueError as e:
        ok(f"bad tables refused: {name}", word in str(e), str(e))
evil = Problem([[0]], [0], [5], [[0]], [0], [10], [1], job_names=["</script><script>alert(1)</script>"])
page = gantt.html(evil, np.array([0]), np.array([0]), cal, ["x"])
ok("order names cannot break out of the chart page", "</script><script>alert" not in page and
   page.count("</script>") == 1)
page = gantt.html(dpb, dp.start, dp.mach, cal, list(rows["Customer"]))
ok("chart page carries every step", page.count('"steps":[') == 1 and len(json.loads(
    page.split("const D=")[1].split(";if(D.dark)")[0].replace("<\\/", "</"))["steps"]) == dpb.O)
pdf = report.pdf(dp, cal, rows, "Demo", hand=dh)
try:
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(pdf))
    ok("PDF: cover, orders, one page per machine", len(rd.pages) == 2 + dpb.n_machines, len(rd.pages))
    ok("PDF: a machine page lists its jobs in order", "in this order" in rd.pages[2].extract_text())
except ImportError:
    ok("PDF builds", pdf[:4] == b"%PDF")
x = pd.read_excel(io.BytesIO(workbook.plan_bytes(dp, cal, rows)), sheet_name=None)
ok("Excel plan: every order and every step", len(x["Orders"]) == dpb.J and len(x["Machines"]) == dpb.O)

print(f"\n{passed} passed, {len(failed)} failed")
if failed:
    print("FAILED: " + "; ".join(failed))
sys.exit(1 if failed else 0)
