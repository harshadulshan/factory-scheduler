"""
Mutation test: do the engine checks notice when the code is wrong?

Each mutant copies the package, plants one bug (a machine booked twice, a step before the one before it, started
steps moved, a lenient checker, ...) and runs verify_engine.py against the copy. Every mutant must be caught.

    python tests/mutation_test.py            # about 40 minutes (each copy compiles the engine again)
    python tests/mutation_test.py cpsat      # only the mutants whose name contains "cpsat"
    python tests/mutation_test.py --check    # only check that every mutant still applies to the code
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MUTANTS = [
    # flow shop
    ("flowshop: tails read one place off", "flowshop.py",
     "            t = f + (q[pos, i] if pos < l else 0)", "            t = f + (q[pos + 1, i] if pos < l - 1 else 0)"),
    ("flowshop: an order lost when rebuilding", "flowshop.py",
     "        for k in range(d):                                # construction",
     "        for k in range(d - 1):                            # construction"),
    ("flowshop: generator off by one", "flowshop.py",
     "            p[i, j] = 1 + int(seed / M * 99)", "            p[i, j] = int(seed / M * 99)"),
    # booking
    ("booking: gaps too short are used", "decode.py",
     "        if a >= s + d:\n            break", "        if a >= s:\n            break"),
    ("booking: release dates ignored", "decode.py",
     "        t = release[j]\n", "        t = 0\n"),
    ("booking: started steps not kept", "decode.py",
     "            if fz_start[o] >= 0:\n", "            if fz_start[o] >= 1 << 62:\n"),
    ("booking: steps of an order may overlap", "decode.py",
     "            t = best_e\n", "            t = best_s\n"),
    ("search: keeps worse sequences as best", "decode.py",
     "            if v < vbest:\n", "            if True:\n"),
    # CP-SAT
    ("cpsat: steps of an order not in sequence", "cpsat.py",
     "            m.Add(st[b] >= en[a])", "            pass"),
    ("cpsat: downtime left out", "cpsat.py",
     "        by_machine[int(k)].append(m.NewIntervalVar(m.NewConstant(int(a)), int(b) - int(a), m.NewConstant(int(b)),",
     "        (m.NewIntervalVar(m.NewConstant(int(a)), int(b) - int(a), m.NewConstant(int(b)),"),
    ("cpsat: moving steps earlier ignores downtime", "cpsat.py",
     "    for (k, a, b) in pb.downtime:\n        busy[int(k)].append((int(a), int(b)))",
     "    for (k, a, b) in []:\n        busy[int(k)].append((int(a), int(b)))"),
    ("cpsat: release dates ignored", "cpsat.py",
     '        s = m.NewIntVar(int(pb.release[j]), H, f"s{o}")\n        e = m.NewIntVar(int(pb.release[j]) + d, H + d, f"e{o}")',
     '        s = m.NewIntVar(0, H, f"s{o}")\n        e = m.NewIntVar(d, H + d, f"e{o}")'),
    # planner and what-if
    ("by hand: not the better of the two rules", "planner.py",
     "        if best is None or v < best[0]:", "        if best is None or v > best[0]:"),
    ("what-if: steps running on a broken machine kept", "whatif.py",
     "        if not hit:\n            frozen[o] = (k, s)", "        if True:\n            frozen[o] = (k, s)"),
    ("what-if: new work may start before now", "whatif.py",
     "    q.release = np.maximum(pb.release, int(now))", "    q.release = pb.release"),
    # checker
    ("checker: machines may do two things at once", "check.py", "            if a1 < b0:", "            if a1 < b0 - 10**9:"),
    ("checker: route order not checked", "check.py",
     "            if start[b] < end[a]:", "            if start[b] < end[a] - 10**9:"),
    ("checker: moved started steps allowed", "check.py",
     "        if int(mach[o]) != int(m) or int(start[o]) != int(s):", "        if False:"),
    ("checker: weighted lateness without weights", "check.py",
     '"weighted_lateness": int((pb.weight * late).sum())', '"weighted_lateness": int(late.sum())'),
    # calendar, tables, files
    ("calendar: closing time goes to the next day", "model.py",
     "        if closing and r == 0 and d > 0:", "        if False:"),
    ("calendar: due date at the start of the day", "model.py",
     "        return (k + (1 if self.is_working(when) else 0)) * self.per_day", "        return k * self.per_day"),
    ("tables: setup time left out", "demo.py",
     "            dur.append(int(math.ceil(setup + per * q)))", "            dur.append(int(math.ceil(per * q)))"),
    ("tables: unknown products accepted", "demo.py",
     "        if prod not in route:\n", "        if prod not in route and False:\n"),
    ("chart: names can break out of the page", "gantt.py",
     '    js = json.dumps(data, separators=(",", ":")).replace("</", "<\\\\/")',
     '    js = json.dumps(data, separators=(",", ":"))'),
    ("PDF: machine pages missing", "report.py",
     "    for k in range(pb.n_machines):\n        ops =", "    for k in range(0):\n        ops ="),
]


def main():
    args = sys.argv[1:]
    only_check = "--check" in args
    only = [a for a in args if not a.startswith("--")]
    todo = [m for m in MUTANTS if not only or any(w in m[0] for w in only)]
    caught = 0
    for name, fname, old, new in todo:
        src = open(os.path.join(ROOT, "shopfloor", fname), encoding="utf-8").read()
        if src.count(old) != 1:
            print(f"  BROKEN  {name}: the text to mutate is found {src.count(old)} times")
            continue
        if only_check:
            caught += 1
            continue
        tmp = tempfile.mkdtemp(prefix="mutant_")
        try:
            shutil.copytree(os.path.join(ROOT, "shopfloor"), os.path.join(tmp, "shopfloor"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(os.path.join(ROOT, "benchmarks"), os.path.join(tmp, "benchmarks"),
                            ignore=shutil.ignore_patterns("results*"))
            if os.path.isdir(os.path.join(ROOT, "data_cache")):
                os.symlink(os.path.join(ROOT, "data_cache"), os.path.join(tmp, "data_cache"))
            open(os.path.join(tmp, "shopfloor", fname), "w", encoding="utf-8").write(src.replace(old, new))
            try:
                res = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tests", "verify_engine.py")],
                                     env=dict(os.environ, FS_ROOT=tmp), capture_output=True, text=True, timeout=1500)
            except subprocess.TimeoutExpired:
                print(f"  CAUGHT  {name:55s}  (checks did not finish: the code hangs)", flush=True)
                caught += 1
                continue
            fails = [ln.strip()[6:] for ln in res.stdout.splitlines() if ln.strip().startswith("FAIL")]
            hit = res.returncode != 0
            caught += hit
            why = fails[0] if fails else (res.stderr.strip().splitlines() or ["crash"])[-1]
            print(f"  {'CAUGHT' if hit else 'MISSED'}  {name:55s}  {why[:80] if hit else ''}", flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    word = "apply" if only_check else "caught"
    print(f"\n{caught} of {len(todo)} mutants {word}")
    sys.exit(0 if caught == len(todo) else 1)


if __name__ == "__main__":
    main()
