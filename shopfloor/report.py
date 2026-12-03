"""
The plan on paper: a cover page with the numbers and the whole plan as a Gantt chart, the orders with their finish
and due dates, then one page per machine with its jobs in order (to pin up at the machine).
"""

from __future__ import annotations

import datetime as dt
import io
import os

import numpy as np
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .gantt import OTHER, PALETTE

INK, INK2, LINE, LATE = "#0b0b0b", "#52514e", "#dcdad4", "#d03b3b"
_FONTS = None


def _fonts():
    """A Unicode font if the computer has one; otherwise Helvetica."""
    global _FONTS
    if _FONTS:
        return _FONTS
    for reg, bold in [("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
                      ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                       "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                      ("/System/Library/Fonts/Supplemental/Arial.ttf",
                       "/System/Library/Fonts/Supplemental/Arial Bold.ttf")]:
        if os.path.exists(reg) and os.path.exists(bold):
            try:
                pdfmetrics.registerFont(TTFont("FS", reg))
                pdfmetrics.registerFont(TTFont("FS-Bold", bold))
                _FONTS = ("FS", "FS-Bold", True)
                return _FONTS
            except Exception:                                       # noqa: BLE001 - try the next one
                continue
    _FONTS = ("Helvetica", "Helvetica-Bold", False)
    return _FONTS


def _t(s):
    s = str(s)
    if _fonts()[2]:
        return s
    return s.replace("→", "->").replace("·", "-").encode("latin-1", "replace").decode("latin-1")


def _e(s):
    return _t(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def lateness_text(minutes, per_day):
    if minutes <= 0:
        return "on time"
    if minutes < 60:
        return f"late {minutes:.0f} min"
    return f"late {minutes / 60:.1f} h" if minutes < per_day else f"late {minutes / per_day:.1f} working days"


def gantt_drawing(plan, cal, customers, width, height):
    pb = plan.pb
    end = plan.end
    horizon = max(int(end.max(initial=1)), 1)
    font, bold, _ = _fonts()
    left, top = 78, 16
    n = pb.n_machines
    rh = (height - top - 4) / max(n, 1)
    d = Drawing(width, height)

    def x(t):
        return left + (width - left - 4) * t / horizon
    days = int(np.ceil(horizon / cal.per_day))
    for k in range(days):
        x0, x1 = x(k * cal.per_day), x(min((k + 1) * cal.per_day, horizon))
        if k % 2:
            d.add(Rect(x0, 4, x1 - x0, height - top - 4, fillColor=colors.HexColor("#f3f2ef"), strokeColor=None))
        if x1 - x0 > 26:
            d.add(String(x0 + 2, height - 11, cal.nth_day(k).strftime("%a %d"), fontName=font, fontSize=6.5,
                         fillColor=colors.HexColor(INK2)))
    order = list(dict.fromkeys(customers))
    col = {c: (PALETTE[i][0] if i < 8 else OTHER[0]) for i, c in enumerate(order)}
    for i in range(n):
        y = height - top - (i + 1) * rh
        d.add(String(left - 4, y + rh / 2 - 2.5, _t(pb.machine_names[i])[:16], fontName=font, fontSize=7,
                     fillColor=colors.HexColor(INK2), textAnchor="end"))
        d.add(Line(left, y, width - 4, y, strokeColor=colors.HexColor(LINE), strokeWidth=0.3))
    for (m, a, b) in pb.downtime:
        y = height - top - (int(m) + 1) * rh
        d.add(Rect(x(a), y + 1, max(0.8, x(b) - x(a)), rh - 2, fillColor=colors.HexColor("#c9c6be"), strokeColor=None))
    for o in range(pb.O):
        if pb.dur[o] <= 0:
            continue
        j = int(pb.job_of[o])
        y = height - top - (int(plan.mach[o]) + 1) * rh
        x0, x1 = x(plan.start[o]), x(end[o])
        d.add(Rect(x0, y + 1.2, max(0.8, x1 - x0), rh - 2.4, fillColor=colors.HexColor(col[customers[j]]),
                   strokeColor=colors.white, strokeWidth=0.3))
        if x1 - x0 > 30 and rh > 9:
            d.add(String(x0 + 2, y + rh / 2 - 2.3, _t(pb.job_names[j]), fontName=bold, fontSize=6,
                         fillColor=colors.white))
    return d, [(c, col[c]) for c in order if c]


def pdf(plan, cal, orders, title="Production plan", hand=None) -> bytes:
    """orders: table with Order, Customer, Product, Quantity, Due date (row j = order j of the plan)."""
    font, bold, _ = _fonts()
    pb = plan.pb
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=11 * mm,
                            bottomMargin=11 * mm, title=_t(title), author="Factory Scheduler")
    st = {"h1": ParagraphStyle("h1", fontName=bold, fontSize=17, leading=21, textColor=colors.HexColor(INK)),
          "h2": ParagraphStyle("h2", fontName=bold, fontSize=12.5, leading=16, textColor=colors.HexColor(INK)),
          "p": ParagraphStyle("p", fontName=font, fontSize=9, leading=12, textColor=colors.HexColor(INK2)),
          "s": ParagraphStyle("s", fontName=font, fontSize=7.5, leading=9.5, textColor=colors.HexColor(INK2)),
          "k": ParagraphStyle("k", fontName=bold, fontSize=15, leading=18, textColor=colors.HexColor(INK))}
    W_ = doc.width
    ms = plan.measures()
    cust = [str(c) for c in orders["Customer"]] if "Customer" in orders.columns else [""] * pb.J
    fmt = "%a %d %b %H:%M"
    first = cal.to_datetime(0)
    story = [Paragraph(_e(title), st["h1"]),
             Paragraph(_e(f"Plan from {first.strftime('%a %d %b %Y %H:%M')} · working hours "
                          f"{cal.start.strftime('%H:%M')}–{cal.end.strftime('%H:%M')} · printed "
                          f"{dt.date.today().isoformat()}"), st["p"]), Spacer(1, 3 * mm)]
    kp = [("Orders", f"{pb.J}"), ("Late orders", f"{ms['late_orders']}"),
          ("All done by", cal.to_datetime(ms["makespan"], closing=True).strftime("%a %d %b %H:%M"))]
    if hand is not None:
        kp.append(("Late orders if booked by hand", f"{hand.measures()['late_orders']}"))
    cells = [[Paragraph(_e(a), st["s"]) for a, _ in kp], [Paragraph(_e(b), st["k"]) for _, b in kp]]
    t = Table(cells, colWidths=[W_ / len(kp)] * len(kp))
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(LINE)),
                           ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor(LINE)),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f6f3"))]))
    story += [t, Spacer(1, 3 * mm)]
    g, legend = gantt_drawing(plan, cal, cust, W_, 112 * mm)
    story.append(g)
    if legend:
        story.append(Paragraph("  ".join(f'<font color="{c}">■</font> {_e(n)}' for n, c in legend), st["s"]))
    # orders
    story += [PageBreak(), Paragraph("Orders", st["h2"]), Spacer(1, 2 * mm)]
    fin = ms["finish"]
    head = ["Order", "Customer", "Product", "Quantity", "Due", "Finishes", "Status"]
    rows = [head]
    for j in range(pb.J):
        r = orders.iloc[j]
        late = int(ms["lateness"][j])
        rows.append([_t(pb.job_names[j]), Paragraph(_e(cust[j]), st["s"]), Paragraph(_e(r.get("Product", "")), st["s"]),
                     f"{int(r.get('Quantity', 0)):,}", cal.to_datetime(pb.due[j], closing=True).strftime("%a %d %b"),
                     cal.to_datetime(fin[j], closing=True).strftime(fmt), lateness_text(late, cal.per_day)])
    tb = Table(rows, colWidths=[22 * mm, 45 * mm, 45 * mm, 20 * mm, 26 * mm, 34 * mm, 38 * mm], repeatRows=1)
    style = [("FONT", (0, 0), (-1, 0), bold, 8), ("FONT", (0, 1), (-1, -1), font, 8),
             ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK2)),
             ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("ALIGN", (3, 1), (3, -1), "RIGHT")]
    style += [("TEXTCOLOR", (6, j + 1), (6, j + 1), colors.HexColor(LATE)) for j in range(pb.J) if ms["lateness"][j] > 0]
    tb.setStyle(TableStyle(style))
    story.append(tb)
    # one page per machine
    for k in range(pb.n_machines):
        ops = [o for o in np.argsort(plan.start, kind="stable") if int(plan.mach[o]) == k and pb.dur[o] > 0]
        story += [PageBreak(), Paragraph(_e(f"{pb.machine_names[k]}: {len(ops)} jobs, in this order"), st["h2"]),
                  Spacer(1, 2 * mm)]
        downs = [(a, b) for (m, a, b) in pb.downtime if int(m) == k]
        if downs:
            story.append(Paragraph(_e("Down: " + "; ".join(
                f"{cal.to_datetime(a).strftime(fmt)} to {cal.to_datetime(b, closing=True).strftime(fmt)}"
                for a, b in downs)), st["p"]))
        rows = [["#", "Order", "Customer", "Product", "Quantity", "Step", "Start", "Finish", "Order due"]]
        for i, o in enumerate(ops, 1):
            j = int(pb.job_of[o])
            r = orders.iloc[j]
            rows.append([i, _t(pb.job_names[j]), Paragraph(_e(cust[j]), st["s"]), Paragraph(_e(r.get("Product", "")),
                                                                                             st["s"]),
                         f"{int(r.get('Quantity', 0)):,}", _t(pb.op_labels[o]),
                         cal.to_datetime(plan.start[o]).strftime(fmt),
                         cal.to_datetime(plan.start[o] + pb.dur[o], closing=True).strftime(fmt),
                         cal.to_datetime(pb.due[j], closing=True).strftime("%a %d %b")])
        tb = Table(rows, colWidths=[9 * mm, 21 * mm, 40 * mm, 38 * mm, 18 * mm, 24 * mm, 32 * mm, 32 * mm, 24 * mm],
                   repeatRows=1)
        tb.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), bold, 8), ("FONT", (0, 1), (-1, -1), font, 8),
                                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor(INK2)),
                                ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor(LINE)),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (4, 1), (4, -1), "RIGHT")]))
        story.append(tb)
    doc.build(story)
    return buf.getvalue()
