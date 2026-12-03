"""
Factory Scheduler: which order goes on which machine, and when, so orders finish on time; with an animated Gantt
chart, what-ifs for rush orders and breakdowns, and dispatch lists for every machine.  Run:  streamlit run app.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from shopfloor import decode, demo, flowshop, gantt, planner, report, whatif, workbook
from shopfloor.model import Calendar

HERE = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="Factory Scheduler", page_icon="🏭", layout="wide")

DARK = getattr(getattr(st.context, "theme", None), "type", None) == "dark"
INK2 = "#c3c2b7" if DARK else "#52514e"
GRID = "#3a3936" if DARK else "#e6e4df"
SERIES = [c[1] if DARK else c[0] for c in gantt.PALETTE]
NEUTRAL = "#8f8e88" if DARK else "#9b9a95"
ss = st.session_state

st.markdown("""<style>
.block-container{padding-top:2.2rem;max-width:1280px}
div[data-testid="stMetricValue"]{font-size:1.5rem}
.fs-sub{opacity:.75;margin-top:-.6rem;margin-bottom:.4rem}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def _warm():
    flowshop.warmup()
    decode.warmup()
    return True


def show_html(page, height):
    if hasattr(st, "iframe"):
        st.iframe(page, height=height)
    else:
        components.html(page, height=height)


def key_of(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p.to_csv(index=False).encode() if isinstance(p, pd.DataFrame) else json.dumps(p, default=str).encode())
    return h.hexdigest()[:16]


def init():
    if "orders" not in ss:
        cal = demo.calendar()
        ss.cal = cal
        ss.orders, ss.routes, ss.centres = demo.orders_table(cal), demo.routes_table(), demo.centres_table()
        ss.source = "demo"
        ss.res = {}
        ss.last = None
        ss.wi = {}
        ss.ver = 0


init()
st.title("🏭 Factory Scheduler")
st.markdown('<div class="fs-sub">Which order goes on which machine, and when, so that orders finish on time. With '
            'an animated plan, what-ifs for rush orders and breakdowns, and a work list for every machine.</div>',
            unsafe_allow_html=True)
tab_plan, tab_what, tab_bench, tab_how = st.tabs(["📅 Plan", "⚡ What if", "🧪 Benchmark", "ℹ️ How it works"])


def wdays(minutes, cal):
    return minutes / cal.per_day


def duration(minutes, cal):
    """Working time in plain words: minutes, hours or working days."""
    if minutes <= 0:
        return "none"
    if minutes < 60:
        return f"{minutes:.0f} min"
    if minutes < cal.per_day:
        return f"{minutes / 60:.1f} h"
    return f"{minutes / cal.per_day:.1f} working days"


# ------------------------------------------------------------------------------------------------ inputs
def data_panel():
    a, b = st.columns([1.1, 1])
    with a:
        src = st.radio("Orders and routes", ["Demo: Kelvara Apparel (fictional)", "My own workbook"], horizontal=True,
                       key="src")
        if src.startswith("Demo") and ss.source != "demo":
            cal = demo.calendar()
            ss.cal, ss.source = cal, "demo"
            ss.orders, ss.routes, ss.centres = demo.orders_table(cal), demo.routes_table(), demo.centres_table()
            ss.ver += 1
        if not src.startswith("Demo"):
            up = st.file_uploader("Excel workbook made from the template", type=["xlsx"], key="upload")
            if up is not None and ss.source != up.name + str(up.size):
                try:
                    o, r, c, s = workbook.read(up)
                    cal = workbook.calendar_from(s, demo.calendar())
                    demo.build(o, r, c, cal)                         # check it now, with a plain message
                except ValueError as e:
                    st.error(f"That workbook could not be used: {e}")
                else:
                    ss.orders, ss.routes, ss.centres, ss.cal = o.reset_index(drop=True), r, c, cal
                    ss.source = up.name + str(up.size)
                    ss.ver += 1
                    st.success(f"Read {len(o)} orders from {up.name}.")
        st.download_button("⬇ Excel template (with the demo filled in)", workbook.template_bytes(ss.cal),
                           "factory-scheduler-template.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with b:
        c1, c2, c3 = st.columns(3)
        day = c1.date_input("Plan starts", ss.cal.first_day, key=f"day_{ss.ver}")
        times = [dt.time(h, m) for h in range(24) for m in (0, 30)]
        fmt = lambda t: t.strftime("%H:%M")                              # noqa: E731
        t1 = c2.selectbox("Shift starts", times, times.index(ss.cal.start) if ss.cal.start in times else 16,
                          format_func=fmt, key=f"t1_{ss.ver}")
        t2 = c3.selectbox("Shift ends", times, times.index(ss.cal.end) if ss.cal.end in times else 36,
                          format_func=fmt, key=f"t2_{ss.ver}")
        days = st.multiselect("Working days", workbook.DAYS, [workbook.DAYS[k] for k in ss.cal.weekdays],
                              key=f"wd_{ss.ver}")
        goal = st.radio("Aim", ["On time first (then finish soonest)", "Finish everything soonest"], horizontal=True,
                        key="goal")
        secs = st.slider("Thinking time (seconds)", 2, 60, 10, key="secs",
                         help="More time lets the planner try more plans.")
    cal = Calendar(day, t1, t2, tuple(sorted(workbook.DAYS.index(d) for d in days)) or (0,))
    with st.expander(f"Orders ({len(ss.orders)}), routes and work centres: edit here or upload a workbook"):
        o = st.data_editor(ss.orders, num_rows="dynamic", key=f"ed_o_{ss.ver}",
                           column_config={"Priority": st.column_config.SelectboxColumn(options=["normal", "high",
                                                                                                "rush"]),
                                          "Due date": st.column_config.DateColumn(),
                                          "Quantity": st.column_config.NumberColumn(min_value=0, step=50)})
        r1, r2 = st.columns([2, 1])
        r = r1.data_editor(ss.routes, num_rows="dynamic", key=f"ed_r_{ss.ver}")
        c = r2.data_editor(ss.centres, num_rows="dynamic", key=f"ed_c_{ss.ver}",
                           column_config={"Machines": st.column_config.NumberColumn(min_value=1, step=1)})
    mode = planner.ON_TIME if goal.startswith("On time") else planner.SOONEST
    return o, r, c, cal, mode, float(secs)


def run(o, r, c, cal, mode, secs):
    pb, rows = demo.build(o, r, c, cal)
    _warm()
    p = planner.plan(pb, mode, secs)
    h = planner.by_hand(pb, mode)
    return {"pb": pb, "rows": rows, "plan": p, "hand": h, "cal": cal, "mode": mode}


def metric(col, label, value, delta=None, color="normal", help=None):
    kw = dict(delta_color=color, border=True, help=help)
    if color == "off" and delta is not None:
        try:
            return col.metric(label, value, delta, delta_arrow="off", **kw)
        except TypeError:                                   # Streamlit without delta_arrow
            pass
    return col.metric(label, value, delta, **kw)


def kpis(p, h, cal, label_hand="Booked by hand"):
    mp, mh = p.measures(), h.measures()
    J = p.pb.J
    m = st.columns(5)
    d = mp["late_orders"] - mh["late_orders"]
    metric(m[0], "Late orders", f"{mp['late_orders']} of {J}", f"{d:+d} vs by hand" if d else None, "inverse")
    lt, lh = mp["total_lateness"], mh["total_lateness"]
    metric(m[1], "Time late, all orders", duration(lt, cal), f"by hand: {duration(lh, cal)}" if lt != lh else None,
           "off", "How late the late orders are, added up (working time)")
    done = cal.to_datetime(mp["makespan"], closing=True)
    gain = wdays(mh["makespan"] - mp["makespan"], cal)
    metric(m[2], "All done by", done.strftime("%a %d %b"),
           f"{done.strftime('%H:%M')}, {abs(gain):.1f} d {'sooner' if gain > 0 else 'later'}" if abs(gain) >= 0.05
           else done.strftime("%H:%M"), "normal" if gain >= 0.05 else ("inverse" if gain <= -0.05 else "off"),
           "Compared with booking by hand, in working days")
    u = p.utilisation()
    k = int(np.argmax(u))
    metric(m[3], "Busiest machine", p.pb.machine_names[k], f"busy {u[k] * 100:.0f}%", "off",
           "Share of the time up to the last finish that it works")
    metric(m[4], label_hand, f"{mh['late_orders']} late",
           f"done {cal.to_datetime(mh['makespan'], closing=True).strftime('%a %d %b')}", "off",
           "A planning board: orders one by one (as listed or by due date, whichever is better), each step on the "
           "first free slot.")


def orders_view(p, rows, cal):
    ms = p.measures()
    out = []
    for j in range(p.pb.J):
        late = int(ms["lateness"][j])
        out.append({"Order": p.pb.job_names[j], "Customer": rows.iloc[j]["Customer"],
                    "Product": rows.iloc[j]["Product"], "Quantity": int(rows.iloc[j]["Quantity"]),
                    "Priority": rows.iloc[j]["Priority"],
                    "Due": cal.to_datetime(p.pb.due[j], closing=True).strftime("%a %d %b"),
                    "Finishes": cal.to_datetime(ms["finish"][j], closing=True).strftime("%a %d %b %H:%M"),
                    "Status": ("✅ " if late == 0 else "⚠️ ") + report.lateness_text(late, cal.per_day)})
    return pd.DataFrame(out)


def show_plan(res):
    p, h, cal, rows = res["plan"], res["hand"], res["cal"], res["rows"]
    kpis(p, h, cal)
    which = st.radio("Show", ["Planner", "By hand"], horizontal=True, key="which", label_visibility="collapsed")
    shown = p if which == "Planner" else h
    show_html(gantt.html(shown.pb, shown.start, shown.mach, cal, list(rows["Customer"]), height=560, dark=DARK),
              566)
    st.caption("The line sweeps through the working days and each machine's bars grow as it works. Hover a bar for "
               "the order and its times; switch rows to orders to see each order's steps and due date (grey mark).")
    st.subheader("Orders")
    st.dataframe(orders_view(shown, rows, cal), hide_index=True, height=320)
    st.subheader("For the shop floor")
    d1, d2, _ = st.columns([1, 1, 2])
    k = f"files_{which}"
    if k not in res:
        title = "Production plan" + (": Kelvara Apparel (fictional)" if ss.source == "demo" else "")
        res[k] = (report.pdf(shown, cal, rows, title, hand=h if shown is p else None),
                  workbook.plan_bytes(shown, cal, rows))
    d1.download_button("⬇ Machine work lists (PDF)", res[k][0], "production-plan.pdf", "application/pdf",
                       type="primary")
    d2.download_button("⬇ Plan (Excel)", res[k][1], "production-plan.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


with tab_plan:
    o, r, c, cal, mode, secs = data_panel()
    k = key_of(o, r, c, [str(cal), mode, secs])
    go_now = st.button("Plan", type="primary", key="plan_btn")
    if go_now or (not ss.res and ss.source == "demo"):
        try:
            with st.spinner(f"Planning… (up to {secs:.0f} s; the very first plan on a computer also prepares the "
                            "engine, about 20 s)"):
                ss.res = {k: run(o, r, c, cal, mode, secs)}
                ss.last = k
                ss.wi = {}
        except ValueError as e:
            st.error(f"The orders or routes have a problem: {e}")
    if ss.last in ss.res:
        if ss.last != k:
            st.info("The orders, routes or settings changed. Press **Plan** to update the plan below.")
        show_plan(ss.res[ss.last])


# ------------------------------------------------------------------------------------------------ what if
with tab_what:
    res = ss.res.get(ss.last) if ss.last else None
    if not res:
        st.info("Make a plan first (📅 Plan).")
    else:
        pb, p, cal = res["pb"], res["plan"], res["cal"]
        days_in_plan = max(2, int(np.ceil(p.measures()["makespan"] / cal.per_day)))
        st.markdown("Things change after the plan is made. Pick the moment it happens: steps that started before "
                    "then stay where they are, and the rest is planned again.")
        kind = st.radio("What happens", ["A rush order comes in", "A machine breaks down"], horizontal=True,
                        key="wi_kind")
        a, b, c3 = st.columns(3)
        day = a.slider("At the end of working day", 1, days_in_plan, min(2, days_in_plan), key="wi_day")
        now = day * cal.per_day
        a.caption(f"= {cal.to_datetime(now, closing=True).strftime('%a %d %b, %H:%M')}")
        if kind.startswith("A rush"):
            prods = list(dict.fromkeys(str(x) for x in ss.routes["Product"]))
            prod = b.selectbox("Product", prods, key="wi_prod")
            qty = b.number_input("Quantity", 50, 100000, 1500, step=50, key="wi_qty")
            due_in = c3.slider("Due after (working days)", 1, 10, 3, key="wi_due")
            pr = c3.selectbox("Priority", ["rush", "high", "normal"], key="wi_pr")
        else:
            mname = b.selectbox("Machine", list(pb.machine_names), key="wi_m")
            hours = c3.slider("Down for (hours)", 1, 40, 8, key="wi_h")
        if st.button("Plan again", type="primary", key="wi_go"):
            with st.spinner("Planning again…"):
                if kind.startswith("A rush"):
                    steps = []
                    rt = ss.routes[ss.routes["Product"].astype(str).str.strip().str.lower() == prod.strip().lower()]
                    for _, rr in rt.sort_values("Step").iterrows():
                        w = [n.lower() for n in pb.wc_names].index(str(rr["Work centre"]).strip().lower())
                        steps.append((w, int(np.ceil(float(rr.get("Setup (min)", 0) or 0) +
                                                     float(rr["Minutes per piece"]) * qty))))
                    q = whatif.add_order(whatif.from_now(pb, p.start, p.mach, now), steps,
                                         now + due_in * cal.per_day, demo.PRIORITY_WEIGHT[pr], now, "RUSH")
                    extra = pd.DataFrame([{"Order": "RUSH", "Customer": "Rush order", "Product": prod,
                                           "Quantity": int(qty), "Due date": cal.nth_day(day + due_in - 1),
                                           "Priority": pr}])
                    rows2 = pd.concat([res["rows"], extra], ignore_index=True)
                    label = f"{int(qty):,} × {prod}, due in {due_in} working days"
                else:
                    k_m = list(pb.machine_names).index(mname)
                    q = whatif.from_now(pb, p.start, p.mach, now, [(k_m, now, now + hours * 60)])
                    rows2 = res["rows"]
                    label = f"{mname} down for {hours} h"
                p2 = planner.plan(q, res["mode"], max(4.0, ss.get("secs", 10)))
                ss.wi = {"plan": p2, "rows": rows2, "label": label, "hand": planner.by_hand(q, res["mode"]),
                         "before": p, "kind": kind}
        wi = ss.wi
        if wi:
            p2, rows2 = wi["plan"], wi["rows"]
            st.subheader(f"After: {wi['label']}")
            if p2.problems():
                st.error("The new plan breaks a rule: " + "; ".join(p2.problems()))
            kpis(p2, wi["hand"], cal, "Re-booked by hand")
            show_html(gantt.html(p2.pb, p2.start, p2.mach, cal, list(rows2["Customer"]), height=520, dark=DARK),
                      526)
            st.caption("Bars with an outline had already started and stayed where they were; grey = machine down.")
            before = wi["before"].measures()["finish"]
            after = p2.measures()["finish"]
            moved = []
            for j in range(len(before)):
                dlt = wdays(after[j] - before[j], cal)
                if abs(dlt) >= 0.05:
                    moved.append({"Order": p2.pb.job_names[j],
                                  "Was": cal.to_datetime(before[j], closing=True).strftime("%a %d %b %H:%M"),
                                  "Now": cal.to_datetime(after[j], closing=True).strftime("%a %d %b %H:%M"),
                                  "Change (working days)": round(dlt, 1),
                                  "Status": report.lateness_text(int(p2.measures()["lateness"][j]), cal.per_day)})
            st.subheader("What moved")
            if moved:
                st.dataframe(pd.DataFrame(moved).sort_values("Change (working days)", ascending=False),
                             hide_index=True)
            else:
                st.success("No other order finishes at a different time.")


# ------------------------------------------------------------------------------------------------ benchmark
with tab_bench:
    fpath = os.path.join(HERE, "benchmarks", "results_flowshop.json")
    jpath = os.path.join(HERE, "benchmarks", "results_jobshop.json")
    if not os.path.exists(fpath) and not os.path.exists(jpath):
        st.info("No benchmark results yet. Run `python benchmarks/run_flowshop.py` and `python benchmarks/run_jobshop.py`.")
    if os.path.exists(fpath):
        R = json.load(open(fpath))
        pub = R["published"]
        run30 = R["runs"].get("30")
        st.subheader("Same route for every order (flow shop): Taillard's 120 test problems")
        st.markdown("The standard test for sequencing orders through machines (Taillard 1993): 20 to 500 orders on 5 "
                    "to 20 machines, measured as the % above the best schedule anyone has found (finish of the "
                    "last order). Published results: Fernandez-Viagas & Framinan (2014), time limit n × m/2 × 30 ms "
                    "per problem. Every schedule here was checked step by step.")
        if run30:
            c = st.columns(4)
            c[0].metric("This app (iterated greedy)", f"{run30['ig_average']:.3f}% above best", border=True)
            c[1].metric("Published iterated greedy", f"{pub['methods']['IG_RS_30']['average']:.3f}%", border=True,
                        help="Ruiz & Stützle (2007), run by Fernandez-Viagas & Framinan (2014) on a 2010 computer, "
                             "against the best values known in 2014")
            c[2].metric("Best known reached", f"{run30['best_known_hit']} of {run30['instances']}", border=True)
            c[3].metric("NEH, the classic rule", f"{run30['neh_average']:.3f}%", border=True,
                        help=f"published {pub['methods']['NEH']['average']:.3f}% against 2014 bounds")
            g = pub["groups"]
            fig = go.Figure()
            fig.add_trace(go.Bar(x=g, y=[pub["methods"]["IG_RS_30"]["arpd"][i] for i in range(len(g))],
                                 name="Published iterated greedy (2014 bounds)", marker_color=SERIES[1]))
            fig.add_trace(go.Bar(x=g, y=[pub["methods"]["IG_FF_30"]["arpd"][i] for i in range(len(g))],
                                 name="Published, with better tie-breaking (2014 bounds)", marker_color=SERIES[2]))
            fig.add_trace(go.Bar(x=g, y=[run30["groups"].get(x, {}).get("ig") for x in g],
                                 name="This app (today's bounds)", marker_color=SERIES[0]))
            fig.update_layout(barmode="group", height=380, margin=dict(l=10, r=10, t=60, b=10),
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=INK2),
                              legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
                              yaxis=dict(title="% above the best known", gridcolor=GRID),
                              xaxis=dict(title="orders × machines"))
            st.plotly_chart(fig)
            st.caption(pub["bounds_note"] + " The published methods ran on a 2010 computer (C#); times as reported.")
    if os.path.exists(jpath):
        Jr = json.load(open(jpath))
        st.subheader("Different routes (job shop): 162 classic test problems")
        st.markdown("Each order has its own route through the machines. The app's full model (sequence search, then "
                    f"Google OR-Tools CP-SAT) with {Jr['seconds_limit']:.0f} s per problem, against the best known "
                    "makespans.")
        st.dataframe(pd.DataFrame([{"Set": k, "Problems": v["problems"], "Average % above best": v["gap"],
                                    "Best known reached": v["hit"], "Invalid": v["invalid"]}
                                   for k, v in Jr["families"].items()]), hide_index=True)


# ------------------------------------------------------------------------------------------------ how it works
with tab_how:
    st.markdown("""
**What it does.** You list the orders (product, quantity, due date, priority), the route of each product (which
work centre does each step, set-up time and minutes per piece) and how many machines each work centre has. The
planner decides which machine does each step and when, inside your working hours.

**How it decides.**

1. **A good order first.** Orders are booked one after the other, each step on the machine where it finishes
   soonest. The order of booking is searched with iterated greedy (Ruiz & Stützle 2007): take a few orders out, put
   each back where the plan scores best, move single orders while that helps, repeat.
2. **Then the exact model.** Google OR-Tools CP-SAT starts from that plan and improves it: every step is a block of
   time on one machine, steps of an order follow each other, a machine does one thing at a time.
3. **What counts.** "On time first" weighs lateness (rush orders 9 times, high 3 times) and then how soon
   everything is done; "Finish soonest" the other way round.
4. **Checked.** Every plan is checked step by step: every step once, on a machine that can do it, for its full
   time, in route order, machines never doing two things at once or working while down, started steps unchanged.

**What if.** From a moment you choose, steps that already started stay put and everything else is planned again,
with the rush order added or the machine down.

**Compared with booking by hand.** A planning board: orders taken one by one (as they came in, or by due date) and
each step booked on the first free slot. The better of the two is shown.

**Limits.** A step runs on one machine from start to end (an order is not split over two sewing lines); set-up time
does not depend on what ran before; the chart shows working time only (nights and days off are left out).
""")


def sidebar():
    with st.sidebar:
        st.markdown("### 🏭 Factory Scheduler")
        st.caption("Which order goes on which machine, and when.")
        st.divider()
        st.markdown(f"✅ Orders: **{len(ss.orders)}**" + (" (demo)" if ss.source == "demo" else ""))
        res = ss.res.get(ss.last) if ss.last else None
        if res:
            m = res["plan"].measures()
            st.markdown(f"{'✅' if m['late_orders'] == 0 else '⚠️'} Plan: **{m['late_orders']} late** of "
                        f"{res['pb'].J}")
            st.markdown(f"🕒 Planned in {res['plan'].seconds:.1f} s")
        st.divider()
        st.caption("Demo names are fictional. Times are working minutes inside the shift.")


sidebar()
