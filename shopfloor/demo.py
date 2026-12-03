"""
A made-up garment factory for trying the scheduler, and the tables the app reads (orders, routes, work centres).
Every name here is invented. Times are typical for such work, not measured in any real factory.
"""

from __future__ import annotations

import datetime as dt
import math

import pandas as pd

from .model import Calendar, Problem

COMPANY = "Kelvara Apparel (fictional)"

WORK_CENTRES = [("Cutting", 2), ("Sewing", 4), ("Embroidery", 1), ("Washing", 1), ("Finishing", 2), ("Packing", 1)]

# product: [(work centre, setup minutes, minutes per piece)]
ROUTES = {
    "Crew-neck T-shirt": [("Cutting", 30, 0.05), ("Sewing", 45, 0.22), ("Finishing", 20, 0.10), ("Packing", 15, 0.05)],
    "Polo shirt": [("Cutting", 30, 0.07), ("Sewing", 60, 0.38), ("Embroidery", 25, 0.20), ("Finishing", 20, 0.12),
                   ("Packing", 15, 0.05)],
    "Denim jeans": [("Cutting", 40, 0.09), ("Sewing", 75, 0.55), ("Washing", 40, 0.12), ("Finishing", 25, 0.15),
                    ("Packing", 15, 0.06)],
    "Hoodie": [("Cutting", 35, 0.08), ("Sewing", 60, 0.48), ("Embroidery", 25, 0.22), ("Finishing", 20, 0.14),
               ("Packing", 15, 0.06)],
    "Kids' dress": [("Cutting", 30, 0.06), ("Sewing", 50, 0.30), ("Embroidery", 20, 0.15), ("Finishing", 20, 0.10),
                    ("Packing", 15, 0.05)],
}

BUYERS = ["Norvale Retail", "Tamsin & Grey", "Brookfield Kids", "Oaksmere Outfitters", "Pelham Street"]

# order no, buyer, product, quantity, due (working days after the start), priority
ORDERS = [
    (101, 0, 'Crew-neck T-shirt', 3850, 4, 'normal'), (102, 1, 'Polo shirt', 2150, 5, 'high'),
    (103, 3, 'Denim jeans', 1800, 6, 'normal'), (104, 2, "Kids' dress", 2650, 4, 'normal'),
    (105, 4, 'Hoodie', 1450, 6, 'normal'), (106, 0, 'Crew-neck T-shirt', 4800, 5, 'normal'),
    (107, 1, 'Polo shirt', 1100, 4, 'rush'), (108, 3, 'Denim jeans', 2400, 7, 'normal'),
    (109, 2, "Kids' dress", 1900, 6, 'high'), (110, 4, 'Crew-neck T-shirt', 3000, 7, 'normal'),
    (111, 0, 'Hoodie', 1700, 8, 'normal'), (112, 1, 'Polo shirt', 2900, 8, 'normal'),
    (113, 3, 'Denim jeans', 1450, 8, 'high'), (114, 2, "Kids' dress", 2300, 8, 'normal'),
    (115, 4, 'Polo shirt', 1550, 9, 'normal'), (116, 0, 'Crew-neck T-shirt', 4300, 9, 'normal'),
    (117, 1, 'Hoodie', 1300, 8, 'normal'), (118, 3, 'Crew-neck T-shirt', 3350, 10, 'normal'),
    (119, 2, "Kids' dress", 1800, 9, 'normal'), (120, 4, 'Denim jeans', 2050, 10, 'normal'),
    (121, 0, 'Polo shirt', 2500, 10, 'high'), (122, 1, 'Crew-neck T-shirt', 3600, 10, 'normal'),
    (123, 3, 'Hoodie', 1900, 11, 'normal'), (124, 2, "Kids' dress", 1450, 10, 'normal'),
]

PRIORITY_WEIGHT = {"normal": 1, "high": 3, "rush": 9}


def first_working_day(today=None):
    d = (today or dt.date.today()) + dt.timedelta(days=1)
    while d.weekday() == 6:
        d += dt.timedelta(days=1)
    return d


def calendar(start=None):
    return Calendar(start or first_working_day(), dt.time(8, 0), dt.time(18, 0), (0, 1, 2, 3, 4, 5))


def orders_table(cal: Calendar) -> pd.DataFrame:
    return pd.DataFrame([{"Order": f"PO-{no}", "Customer": BUYERS[b], "Product": prod, "Quantity": q,
                          "Due date": cal.nth_day(due - 1), "Priority": pr} for no, b, prod, q, due, pr in ORDERS])


def routes_table() -> pd.DataFrame:
    return pd.DataFrame([{"Product": p, "Step": k + 1, "Work centre": w, "Setup (min)": s, "Minutes per piece": r}
                         for p, steps in ROUTES.items() for k, (w, s, r) in enumerate(steps)])


def centres_table() -> pd.DataFrame:
    return pd.DataFrame([{"Work centre": w, "Machines": k} for w, k in WORK_CENTRES])


# ------------------------------------------------------------------------------------------------ tables -> problem
def _date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    t = pd.to_datetime(v, errors="coerce", dayfirst=False)
    if pd.isna(t):
        raise ValueError(f"'{v}' is not a date")
    return t.date()


def build(orders: pd.DataFrame, routes: pd.DataFrame, centres: pd.DataFrame, cal: Calendar):
    """Problem and a description of every step, from the three tables. Raises ValueError with a plain message."""
    for name, df, cols in [("Orders", orders, ["Order", "Product", "Quantity", "Due date"]),
                           ("Routes", routes, ["Product", "Step", "Work centre", "Minutes per piece"]),
                           ("Work centres", centres, ["Work centre", "Machines"])]:
        miss = [c for c in cols if c not in df.columns]
        if miss:
            raise ValueError(f"{name}: missing column(s) " + ", ".join(miss))
    centres = centres.dropna(subset=["Work centre"])
    wc_names, wc_machines, machine_names = [], [], []
    for _, r in centres.iterrows():
        try:
            k = int(float(r["Machines"]))
        except (TypeError, ValueError):
            raise ValueError(f"Work centres: '{r['Machines']}' machines for {r['Work centre']} is not a number") from None
        if k < 1:
            raise ValueError(f"Work centres: {r['Work centre']} needs at least one machine")
        name = str(r["Work centre"]).strip()
        ids = list(range(len(machine_names), len(machine_names) + k))
        machine_names += [name if k == 1 else f"{name} {i + 1}" for i in range(k)]
        wc_names.append(name)
        wc_machines.append(ids)
    wc_index = {n.lower(): i for i, n in enumerate(wc_names)}
    route = {}
    for _, r in routes.dropna(subset=["Product"]).iterrows():
        w = str(r["Work centre"]).strip().lower()
        if w not in wc_index:
            raise ValueError(f"Routes: work centre '{r['Work centre']}' (for {r['Product']}) is not in Work centres")
        try:
            step = float(r["Step"])
            setup = float(r.get("Setup (min)", 0) or 0)
            per = float(r["Minutes per piece"])
        except (TypeError, ValueError):
            raise ValueError(f"Routes: step, setup and minutes per piece for {r['Product']} must be numbers") from None
        if setup < 0 or per < 0:
            raise ValueError(f"Routes: times for {r['Product']} cannot be negative")
        route.setdefault(str(r["Product"]).strip().lower(), []).append((step, wc_index[w], setup, per))
    job_ops, wc, dur, labels, names, due, release, weight, rows = [], [], [], [], [], [], [], [], []
    for i, r in orders.dropna(subset=["Order"]).reset_index(drop=True).iterrows():
        prod = str(r["Product"]).strip().lower()
        if prod not in route:
            raise ValueError(f"Orders: {r['Order']}: product '{r['Product']}' has no route")
        try:
            q = float(r["Quantity"])
        except (TypeError, ValueError):
            raise ValueError(f"Orders: {r['Order']}: quantity must be a number") from None
        if q <= 0:
            continue
        try:
            d = _date(r["Due date"])
        except ValueError:
            raise ValueError(f"Orders: {r['Order']}: due date '{r['Due date']}' is not a date") from None
        pr = str(r.get("Priority", "normal") or "normal").strip().lower()
        if pr not in PRIORITY_WEIGHT:
            raise ValueError(f"Orders: {r['Order']}: priority must be normal, high or rush")
        rel = 0
        if "Earliest start" in orders.columns and not pd.isna(r.get("Earliest start")) and \
                str(r.get("Earliest start")).strip():
            rel = cal.minute_of(dt.datetime.combine(_date(r["Earliest start"]), cal.start))
        ops = []
        for step, w, setup, per in sorted(route[prod]):
            ops.append(len(dur))
            wc.append(w)
            dur.append(int(math.ceil(setup + per * q)))
            labels.append(wc_names[w])
        job_ops.append(ops)
        names.append(str(r["Order"]))
        due.append(cal.minute_of(d))
        release.append(rel)
        weight.append(PRIORITY_WEIGHT[pr])
        rows.append({"Order": str(r["Order"]), "Customer": str(r.get("Customer", "") or ""),
                     "Product": str(r["Product"]), "Quantity": int(q), "Due date": d, "Priority": pr})
    if not job_ops:
        raise ValueError("Orders: nothing to make (no order with a quantity above zero)")
    pb = Problem(job_ops, wc, dur, wc_machines, release, due, weight, job_names=names, wc_names=wc_names,
                 machine_names=machine_names, op_labels=labels)
    return pb, pd.DataFrame(rows)
