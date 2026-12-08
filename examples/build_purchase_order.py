"""Build the "Purchase Order" Business template .ksheet.

Matches the Invoice template: buyer block, PO number / date /
required-by date, Vendor and Ship To blocks, shipping method / terms /
FOB row, a 12-row line-item table (blank rows stay blank), subtotal,
tax, shipping, other, total, signature lines and notes.  Yellow-shaded
cells are inputs; everything else is a formula.

Run:  python examples/build_purchase_order.py
Save: examples/templates/Business/Purchase Order.ksheet

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from examples.ksheet_author import Workbook  # noqa: E402

TEAL = "#1f7a6d"
TEAL_LIGHT = "#e0f2ef"
INPUT = "#fff6c2"
GREY = "#7f7f7f"
CUR = "Currency:$"
DATE = "Date:%d %b %Y"
PCT = "Percent:1"

N_ITEMS = 12
HDR = 17                      # 0-based item-table header row
FIRST_SHEET = HDR + 2
LAST_SHEET = HDR + 1 + N_ITEMS

ITEMS = [
    ("BRG-6204", "Deep groove ball bearing 6204-2RS", 200, 3.85),
    ("FST-M8X40", "Hex bolt M8 x 40 mm, zinc plated", 1000, 0.12),
    ("GSK-210", "Silicone gasket 210 mm", 150, 2.40),
    ("LUB-5L", "Industrial grease, 5 L pail", 6, 48.50),
    ("PPE-GLV", "Nitrile gloves, box of 100", 40, 9.75),
    ("TL-TQ200", "Torque wrench 20-200 Nm", 2, 129.00),
]


def build() -> str:
    wb = Workbook(min_rows=50, min_cols=8)
    s = wb.add_sheet("Purchase Order")
    s.explain(
        "A purchase order matching the invoice layout. Yellow cells are the inputs.\n"
        "Enter items, quantities and unit prices from row 19, the tax rate in E32, shipping in E34 and other fees in E35.\n"
        "Line totals, subtotal, tax and the order total recalculate.")
    s.equation(r"\mathrm{Total} = \left( \sum q\,p \right)(1 + t) + \mathrm{Shipping} + \mathrm{Other}", fontsize=18)
    for c, w in enumerate([115, 340, 80, 110, 130]):
        s.col_width(c, w)
    s.col_width(5, 30)

    def inp(r, c, v, **kw):
        s.set(r, c, v)
        s.fmt(r, c, bg=INPUT, **kw)

    def label(r, c, text, **kw):
        s.set(r, c, text)
        kw.setdefault("bold", True)
        s.fmt(r, c, **kw)

    def band(r, c0, c1, text, **kw):
        s.set(r, c0, text)
        s.fmt_range(r, c0, r, c1, bg=TEAL)
        s.fmt(r, c0, bold=True, font_color="#ffffff", bg=TEAL, **kw)
        s.merge(r, c0, 1, c1 - c0 + 1)

    # ── Title band ───────────────────────────────────────────────────
    s.fmt_range(0, 0, 0, 4, bg=TEAL)
    s.set(0, 0, "PURCHASE ORDER")
    s.fmt(0, 0, bold=True, font_size=28, font_color="#ffffff", bg=TEAL,
          align="center")
    s.merge(0, 0, 1, 5)

    # Buyer block + PO meta
    buyer = [("Harbor Light Manufacturing Inc.", True),
             ("200 Industrial Parkway, Portland, OR 97210", False),
             ("Phone: +1 (555) 010-7788", False),
             ("E-mail: purchasing@harborlight.com", False),
             ("Tax ID: US-98-7654321", False)]
    for i, (t, b) in enumerate(buyer):
        inp(1 + i, 0, t, align="left", bold=b, **({"font_size": 13} if b else {}))
        s.fmt(1 + i, 1, bg=INPUT)
        s.merge(1 + i, 0, 1, 2)
    meta = [("PO Number", "PO-2026-0187", None),
            ("PO Date", 46357, DATE),
            ("Required By", 46371, DATE),
            ("Department", "Maintenance", None),
            ("Buyer Ref.", "MNT-4471", None)]
    for i, (lbl, v, nf) in enumerate(meta):
        r = 1 + i
        label(r, 2, lbl, align="right", bg=TEAL_LIGHT)
        s.fmt(r, 3, bg=TEAL_LIGHT)
        s.merge(r, 2, 1, 2)
        inp(r, 4, v, align="center", **({"number_format": nf} if nf else {}))
    s.box(1, 2, 5, 4, color=TEAL, width=1.2, inner=True)
    s.box(1, 0, 5, 1, color=TEAL, width=1.2)

    # ── Vendor / Ship To ─────────────────────────────────────────────
    band(7, 0, 1, "VENDOR", align="left")
    band(7, 2, 4, "SHIP TO", align="left")
    vendor = ["Northwind Industrial Supply", "Attn: Sales Desk",
              "1500 Commerce Drive", "Chicago, IL 60607",
              "sales@northwindsupply.com"]
    ship = ["Harbor Light Manufacturing - Receiving", "Attn: Stores",
            "200 Industrial Parkway, Dock 3", "Portland, OR 97210",
            "Phone: +1 (555) 010-7790"]
    for i in range(5):
        r = 8 + i
        inp(r, 0, vendor[i], align="left")
        s.fmt(r, 1, bg=INPUT)
        s.merge(r, 0, 1, 2)
        inp(r, 2, ship[i], align="left")
        s.fmt_range(r, 3, r, 4, bg=INPUT)
        s.merge(r, 2, 1, 3)
    s.box(7, 0, 12, 1, color=TEAL, width=1.2)
    s.box(7, 2, 12, 4, color=TEAL, width=1.2)

    # ── Shipping / terms / FOB ───────────────────────────────────────
    for c0, c1, h, v in ((0, 0, "Shipping Method", "Ground freight"),
                         (1, 1, "Payment Terms", "Net 30 days after receipt"),
                         (2, 3, "FOB / Incoterm", "FOB Destination"),
                         (4, 4, "Delivery Date", 46371)):
        s.set(14, c0, h)
        s.fmt_range(14, c0, 14, c1, bg=TEAL)
        s.fmt(14, c0, bold=True, font_color="#ffffff", bg=TEAL, align="center")
        inp(15, c0, v, align="center",
            **({"number_format": DATE} if isinstance(v, int) else {}))
        s.fmt_range(15, c0, 15, c1, bg=INPUT)
        if c1 > c0:
            s.merge(14, c0, 1, c1 - c0 + 1)
            s.merge(15, c0, 1, c1 - c0 + 1)
    s.box(14, 0, 15, 4, color=TEAL, width=1.2, inner=True)

    # ── Line items ───────────────────────────────────────────────────
    for c, h in enumerate(["Item #", "Description", "Qty", "Unit Price", "Total"]):
        s.set(HDR, c, h)
        s.fmt(HDR, c, bold=True, font_color="#ffffff", bg=TEAL, align="center")
    for k in range(N_ITEMS):
        r = HDR + 1 + k
        sr = r + 1
        it = ITEMS[k] if k < len(ITEMS) else ("", "", "", "")
        inp(r, 0, it[0], align="left")
        inp(r, 1, it[1], align="left")
        inp(r, 2, it[2], align="center", number_format="0")
        inp(r, 3, it[3], align="right", number_format=CUR)
        s.formula(r, 4, f'=IF(C{sr}>0,ROUND(C{sr}*D{sr},2),"")')
        s.fmt(r, 4, bold=True, align="right", number_format=CUR)
    s.box(HDR, 0, HDR + N_ITEMS, 4, color="#8a8a8a", width=0.75, inner=True)

    # ── Totals ───────────────────────────────────────────────────────
    t0 = HDR + N_ITEMS + 1
    sub, rate, tax, shp, oth, tot = range(t0, t0 + 6)
    S = lambda r: r + 1  # noqa: E731
    rows = [
        (sub, "Subtotal", f"=SUM(E{FIRST_SHEET}:E{LAST_SHEET})", CUR, False),
        (rate, "Tax Rate", 0.08, PCT, True),
        (tax, "Tax", f"=ROUND(E{S(sub)}*E{S(rate)},2)", CUR, False),
        (shp, "Shipping", 45, CUR, True),
        (oth, "Other (handling, fees)", 15, CUR, True),
        (tot, "TOTAL", f"=E{S(sub)}+E{S(tax)}+E{S(shp)}+E{S(oth)}", CUR, False),
    ]
    for r, lbl, v, nf, is_inp in rows:
        big = lbl == "TOTAL"
        label(r, 2, lbl, align="right",
              **({"bg": TEAL, "font_color": "#ffffff", "font_size": 12}
                 if big else {"bg": TEAL_LIGHT}))
        s.fmt(r, 3, bg=TEAL if big else TEAL_LIGHT)
        s.merge(r, 2, 1, 2)
        if is_inp:
            inp(r, 4, v, align="right", number_format=nf)
        else:
            s.formula(r, 4, v)
            s.fmt(r, 4, bold=True, align="right", number_format=nf,
                  **({"bg": TEAL, "font_color": "#ffffff", "font_size": 12}
                     if big else {}))
    s.box(sub, 2, tot, 4, color=TEAL, width=1.2, inner=True)

    # Notes block (left of totals)
    band(t0, 0, 1, "NOTES / SPECIAL INSTRUCTIONS", align="left")
    s.set(t0 + 1, 0,
          "Please confirm receipt of this order. Quote the PO number on all "
          "invoices, packing slips and correspondence. Deliver Mon-Fri "
          "08:00-16:00 to Dock 3. Notify us before shipping if any item is "
          "back-ordered.")
    s.fmt_range(t0 + 1, 0, t0 + 5, 1, bg=INPUT)
    s.fmt(t0 + 1, 0, wrap=True, align="left")
    s.merge(t0 + 1, 0, 5, 2)
    s.box(t0, 0, t0 + 5, 1, color=TEAL, width=1.2)

    # ── Authorisation ────────────────────────────────────────────────
    a0 = tot + 2
    band(a0, 0, 4, "AUTHORISATION", align="left")
    for i, (lbl, v, nf) in enumerate([("Authorised by", "", None),
                                       ("Name / Title", "Dana Whitfield, Purchasing Manager", None)]):
        r = a0 + 1 + i
        label(r, 0, lbl, align="left", bg=TEAL_LIGHT)
        inp(r, 1, v, align="left")
        label(r, 2, "Date", align="right", bg=TEAL_LIGHT)
        s.fmt(r, 3, bg=TEAL_LIGHT)
        s.merge(r, 2, 1, 2)
        inp(r, 4, 46357 if i == 1 else "", align="center", number_format=DATE)
    s.box(a0, 0, a0 + 2, 4, color=TEAL, width=1.2, inner=True)

    s.set(a0 + 4, 0, "This purchase order is subject to the buyer's standard terms and conditions.")
    s.fmt(a0 + 4, 0, italic=True, font_color=GREY, align="center")
    s.merge(a0 + 4, 0, 1, 5)

    s.note(0, 6,
           "HOW TO USE: type over the yellow-shaded cells (buyer, vendor, "
           "ship-to, dates, items, quantities, unit prices, tax rate, "
           "shipping, other). Line totals, subtotal, tax and TOTAL "
           "recalculate. Leave unused item rows empty - totals stay blank.")
    s.note(HDR + 1, 4, "Total = Qty x Unit Price (blank until Qty is entered).")
    s.note(rate, 5, "Tax Rate is a percentage: 8% = 0.08.")
    wb.save(OUT)
    return OUT


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "templates", "Business", "Purchase Order.ksheet")

if __name__ == "__main__":
    print("Wrote", build())
