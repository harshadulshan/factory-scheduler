"""
Excel in and out: the template to fill in (orders, routes, work centres, settings), reading it back, and the plan as
a workbook (orders with finish and status, every step, and each machine's list).
"""

from __future__ import annotations

import datetime as dt
import io

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import demo
from .report import lateness_text

HELP = [
    ("Orders", ""),
    ("Order", "Order number or name (each once)."),
    ("Customer", "Who it is for (optional)."),
    ("Product", "Must match a product in Routes."),
    ("Quantity", "Pieces to make."),
    ("Due date", "The day it must be finished (end of that working day)."),
    ("Priority", "normal, high or rush: lateness of a high order counts 3 times, a rush order 9 times."),
    ("Earliest start", "Optional: the day the material arrives; nothing starts before it."),
    ("", ""),
    ("Routes", ""),
    ("Product, Step", "One row per step of a product, steps numbered in the order they are done."),
    ("Work centre", "Where the step is done; must match a name in Work centres."),
    ("Setup (min)", "Minutes to get ready for an order (once per order)."),
    ("Minutes per piece", "Time per piece on one machine of that work centre."),
    ("", ""),
    ("Work centres", ""),
    ("Machines", "How many identical machines or lines it has; a step uses one of them."),
    ("", ""),
    ("Settings", ""),
    ("Plan start", "The first day of the plan."),
    ("Shift start, Shift end", "Working hours, e.g. 08:00 and 18:00."),
    ("Working days", "e.g. Mon-Sat."),
]

HEAD = PatternFill("solid", fgColor="F3F2EF")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _style(ws, widths=None):
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = HEAD
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for i, col in enumerate(ws.columns, 1):
        w = (widths or {}).get(i) or min(44, max(10, max(len(str(c.value or "")) for c in col) + 2))
        ws.column_dimensions[get_column_letter(i)].width = w


def days_text(weekdays):
    w = sorted(weekdays)
    if w == list(range(w[0], w[-1] + 1)) and len(w) > 2:
        return f"{DAYS[w[0]]}-{DAYS[w[-1]]}"
    return ", ".join(DAYS[k] for k in w)


def parse_days(text):
    t = str(text).strip()
    if "-" in t:
        a, b = (x.strip()[:3].title() for x in t.split("-", 1))
        if a in DAYS and b in DAYS:
            i, j = DAYS.index(a), DAYS.index(b)
            return tuple(range(i, j + 1)) if i <= j else tuple(list(range(i, 7)) + list(range(0, j + 1)))
    out = tuple(sorted({DAYS.index(x.strip()[:3].title()) for x in t.replace(";", ",").split(",")
                        if x.strip()[:3].title() in DAYS}))
    if not out:
        raise ValueError(f"Settings: working days '{text}' not understood (use e.g. Mon-Sat)")
    return out


def template_bytes(cal=None) -> bytes:
    cal = cal or demo.calendar()
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl", date_format="YYYY-MM-DD") as xw:
        demo.orders_table(cal).to_excel(xw, sheet_name="Orders", index=False)
        demo.routes_table().to_excel(xw, sheet_name="Routes", index=False)
        demo.centres_table().to_excel(xw, sheet_name="Work centres", index=False)
        pd.DataFrame([{"Setting": "Plan start", "Value": cal.first_day},
                      {"Setting": "Shift start", "Value": cal.start.strftime("%H:%M")},
                      {"Setting": "Shift end", "Value": cal.end.strftime("%H:%M")},
                      {"Setting": "Working days", "Value": days_text(cal.weekdays)}]).to_excel(
            xw, sheet_name="Settings", index=False)
        pd.DataFrame(HELP, columns=["Column", "What to put in it"]).to_excel(xw, sheet_name="How to fill", index=False)
        for name in ("Orders", "Routes", "Work centres", "Settings"):
            _style(xw.sheets[name])
        ws = xw.sheets["How to fill"]
        _style(ws, {1: 26, 2: 100})
        for row in ws.iter_rows(min_row=2):
            if row[0].value and not row[1].value:
                row[0].font = Font(bold=True)
    return buf.getvalue()


def read(file):
    """(orders, routes, centres, settings dict or None) from the workbook. Raises ValueError in plain words."""
    try:
        sheets = pd.read_excel(file, sheet_name=None)
    except Exception as e:                                          # noqa: BLE001 - shown to the user
        raise ValueError(f"could not read the file ({type(e).__name__}); use the template saved as .xlsx")
    norm = {k.strip().lower(): v.dropna(how="all") for k, v in sheets.items()}
    for need in ("orders", "routes", "work centres"):
        if need not in norm:
            raise ValueError(f"the workbook has no '{need.title()}' sheet")
    settings = None
    if "settings" in norm:
        s = norm["settings"]
        if {"Setting", "Value"} <= set(s.columns):
            settings = {str(a).strip().lower(): b for a, b in zip(s["Setting"], s["Value"])}
    return norm["orders"], norm["routes"], norm["work centres"], settings


def calendar_from(settings, default):
    if not settings:
        return default
    from .model import Calendar

    def tm(v, d):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return d
        if isinstance(v, dt.time):
            return v
        try:
            h, m = str(v).strip().split(":")[:2]
            return dt.time(int(h), int(m))
        except ValueError:
            raise ValueError(f"Settings: '{v}' is not a time like 08:00") from None
    start = settings.get("plan start")
    day = pd.to_datetime(start).date() if start is not None and not pd.isna(start) else default.first_day
    cal = Calendar(day, tm(settings.get("shift start"), default.start), tm(settings.get("shift end"), default.end),
                   parse_days(settings.get("working days", days_text(default.weekdays))))
    if cal.per_day <= 0:
        raise ValueError("Settings: the shift must end after it starts")
    return cal


def plan_bytes(plan, cal, orders) -> bytes:
    pb = plan.pb
    ms = plan.measures()
    fmt = "%Y-%m-%d %H:%M"
    o_rows = []
    for j in range(pb.J):
        r = orders.iloc[j]
        o_rows.append({"Order": pb.job_names[j], "Customer": r.get("Customer", ""), "Product": r.get("Product", ""),
                       "Quantity": int(r.get("Quantity", 0)),
                       "Due": cal.to_datetime(pb.due[j], closing=True).strftime("%Y-%m-%d"),
                       "Finishes": cal.to_datetime(ms["finish"][j], closing=True).strftime(fmt),
                       "Status": lateness_text(int(ms["lateness"][j]), cal.per_day)})
    s_rows = []
    for o in sorted(range(pb.O), key=lambda o: (int(plan.mach[o]), int(plan.start[o]))):
        j = int(pb.job_of[o])
        s_rows.append({"Machine": pb.machine_names[int(plan.mach[o])], "Order": pb.job_names[j],
                       "Step": pb.op_labels[o], "Minutes": int(pb.dur[o]),
                       "Start": cal.to_datetime(plan.start[o]).strftime(fmt),
                       "Finish": cal.to_datetime(plan.start[o] + pb.dur[o], closing=True).strftime(fmt)})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(o_rows).to_excel(xw, sheet_name="Orders", index=False)
        pd.DataFrame(s_rows).to_excel(xw, sheet_name="Machines", index=False)
        _style(xw.sheets["Orders"])
        _style(xw.sheets["Machines"])
    return buf.getvalue()
