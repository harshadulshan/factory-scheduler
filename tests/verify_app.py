"""
App checks with Streamlit's test runner: the demo is planned on first visit and the numbers on screen match the
plan; the by-hand view; the other aim; a rush order and a breakdown; bad tables give a plain message; the benchmark
and how-it-works tabs; sessions do not share data.

    python tests/verify_app.py        # about 2 minutes
"""

from __future__ import annotations

import os
import sys

ROOT = os.environ.get("FS_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from streamlit.testing.v1 import AppTest  # noqa: E402

passed, failed = 0, []


def ok(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed.append(name)
        print(f"  FAIL  {name}  {detail}")


def metric(at, label):
    for m in at.metric:
        if m.label == label:
            return m.value
    return None


def no_errors(at, name):
    ok(f"{name}: no exceptions", len(at.exception) == 0, [e.value for e in at.exception][:1])


at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=300)
at.run()
no_errors(at, "first visit")
res = at.session_state["res"][at.session_state["last"]]
p, h = res["plan"], res["hand"]
ok("the demo is planned on first visit", metric(at, "Late orders") == f"{p.measures()['late_orders']} of 24",
   metric(at, "Late orders"))
ok("the plan on screen is valid", p.problems() == [])
ok("fewer late orders than booking by hand", p.measures()["late_orders"] < h.measures()["late_orders"])
ok("by hand shown for comparison", metric(at, "Booked by hand") == f"{h.measures()['late_orders']} late")
frames = [getattr(f.proto, "srcdoc", "") or "" for f in at.get("iframe")]
ok("the Gantt chart is on the page with every step", any('"steps":[' in f and f.count("],[") >= p.pb.O - 1
                                                         for f in frames))
ok("downloads for the shop floor", len(at.get("download_button")) >= 3)
ok("orders table with a status per order", len(at.dataframe) >= 1 and len(at.dataframe[0].value) == 24)

at.radio(key="which").set_value("By hand").run()
no_errors(at, "by-hand view")
at.radio(key="which").set_value("Planner").run()

at.radio(key="goal").set_value("Finish everything soonest").run()
ok("a changed aim asks for a new plan", any("changed" in i.value for i in at.info))
at.button(key="plan_btn").click().run()
no_errors(at, "finish soonest")
r2 = at.session_state["res"][at.session_state["last"]]
ok("finish soonest: valid, done no later than by hand",
   r2["plan"].problems() == [] and r2["plan"].measures()["makespan"] <= r2["hand"].measures()["makespan"])

at.radio(key="wi_kind").set_value("A rush order comes in").run()
at.button(key="wi_go").click().run()
no_errors(at, "rush order")
wi = at.session_state["wi"]
ok("rush order: new plan valid and the order is in it", wi and wi["plan"].problems() == [] and
   "RUSH" in wi["plan"].pb.job_names)
ok("rush order: what moved is listed", any(s.value == "What moved" for s in at.subheader))
at.radio(key="wi_kind").set_value("A machine breaks down").run()
at.selectbox(key="wi_m").set_value("Sewing 1").run()
at.button(key="wi_go").click().run()
no_errors(at, "breakdown")
wi = at.session_state["wi"]
ok("breakdown: new plan valid with the machine down", wi["plan"].problems() == [] and
   any(m == wi["plan"].pb.machine_names.index("Sewing 1") for m, _, _ in wi["plan"].pb.downtime))

bad = at.session_state["orders"].copy().astype(object)
bad.loc[0, "Product"] = "Scarf"
at.session_state["orders"] = bad
at.session_state["ver"] = at.session_state["ver"] + 1
at.run()
at.button(key="plan_btn").click().run()
no_errors(at, "bad tables")
ok("bad tables: a plain message", any("no route" in e.value for e in at.error), [e.value for e in at.error])

at2 = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=300)
at2.run()
no_errors(at2, "second session")
txt = " ".join(m.value for m in at2.markdown)
has = os.path.exists(os.path.join(ROOT, "benchmarks", "results_flowshop.json"))
ok("benchmark tab: results or a note on how to make them",
   ("Taillard" in txt) if has else any("run_flowshop.py" in i.value for i in at2.info))
ok("how-it-works tab explains the method", "iterated greedy" in txt and "CP-SAT" in txt)
ok("sessions do not share their orders", str(at2.session_state["orders"].loc[0, "Product"]) != "Scarf")

print(f"\n{passed} passed, {len(failed)} failed")
if failed:
    print("FAILED: " + "; ".join(failed))
sys.exit(1 if failed else 0)
