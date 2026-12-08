"""Build the "Invoice" Business template .ksheet.

A printable small-business invoice: company block, invoice number /
date / due date (= date + payment terms), Bill To / Ship To, a 12-row
line-item table (blank rows stay blank), subtotal, tax, shipping,
total due, amount paid, balance due, bank details and a thank-you.
Yellow-shaded cells are the inputs; everything else is a formula.

Run:  python examples/build_invoice.py
Save: examples/templates/Business/Invoice.ksheet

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
INPUT = "#fff6c2"      # yellow-shaded input cells
GREY = "#7f7f7f"
CUR = "Currency:$"
DATE = "Date:%d %b %Y"
PCT = "Percent:1"

N_ITEMS = 12
FIRST = 13                    # 0-based header row of the item table
FIRST_SHEET = FIRST + 2       # 1-based sheet row of first item
LAST_SHEET = FIRST + 1 + N_ITEMS

ITEMS = [
    ("WD-100", "Website design - homepage and 4 inner pages", 1, "project", 2400.00, 0.00),
    ("HS-012", "Managed hosting plan (12 months)", 12, "month", 29.99, 0.10),
    ("DM-210", "Domain registration (.com)", 2, "year", 15.00, 0.00),
    ("SEO-01", "SEO audit and keyword report", 1, "report", 750.00, 0.05),
    ("CW-005", "Copywriting - 5 pages", 5, "page", 95.00, 0.00),
    ("PM-HRS", "Project management", 20, "hour", 75.00, 0.10),
    ("SSL-WC", "Wildcard SSL certificate", 1, "year", 89.00, 0.00),
]


def build() -> str:
    wb = Workbook(min_rows=48, min_cols=10)
    s = wb.add_sheet("Invoice")
    s.explain(
        "A printable invoice. Yellow cells are the inputs.\n"
        "Fill in the line items (quantity, unit price, discount %), the tax rate in G28, shipping in G30 and the amount paid in G32.\n"
        "Line totals, subtotal, tax, total due and balance due recalculate. Blank rows stay blank.")
    s.equation(r"\mathrm{Total} = \left( \sum q\,p\,(1 - d) \right)(1 + t) + \mathrm{Shipping}", fontsize=18)
    for c, w in enumerate([100, 290, 60, 75, 100, 85, 120]):
        s.col_width(c, w)
    s.col_width(7, 30)

    def inp(r, c, v, **kw):
        s.set(r, c, v)
        s.fmt(r, c, bg=INPUT, **kw)

    def label(r, c, text, **kw):
        s.set(r, c, text)
        kw.setdefault("bold", True)
        s.fmt(r, c, **kw)

    # ── Header band ──────────────────────────────────────────────────
    s.fmt_range(0, 0, 0, 6, bg=TEAL)
    s.set(0, 0, "Your Company Name")
    s.fmt(0, 0, bold=True, font_size=20, font_color="#ffffff", bg=TEAL,
          align="left")
    s.merge(0, 0, 1, 4)
    s.set(0, 4, "INVOICE")
    s.fmt(0, 4, bold=True, font_size=28, font_color="#ffffff", bg=TEAL,
          align="right")
    s.merge(0, 4, 1, 3)

    # Company block (A2:D6) and invoice meta (E2:G6)
    company = ["12 Harbour Street, Portland, OR 97201",
               "Phone: +1 (555) 010-2345",
               "E-mail: billing@yourcompany.com",
               "VAT / Tax No: US-123456789"]
    for i, t in enumerate(company):
        inp(1 + i, 0, t, align="left")
        s.merge(1 + i, 0, 1, 4)

    meta = [("Invoice No.", "INV-2026-0042", None),
            ("Invoice Date", 46357, DATE),
            ("Payment Terms (days)", 30, "0")]
    for i, (lbl, val, nf) in enumerate(meta):
        r = 1 + i
        label(r, 4, lbl, align="right", bg=TEAL_LIGHT)
        s.merge(r, 4, 1, 2)
        inp(r, 6, val, align="center", **({"number_format": nf} if nf else {}))
    label(4, 4, "Due Date", align="right", bg=TEAL_LIGHT)
    s.merge(4, 4, 1, 2)
    s.formula(4, 6, "=G3+G4")
    s.fmt(4, 6, bold=True, align="center", number_format=DATE, bg=TEAL_LIGHT)
    s.box(1, 4, 4, 6, color=TEAL, width=1.2, inner=True)

    # ── Bill To / Ship To ────────────────────────────────────────────
    for c0, span, title in ((0, 3, "BILL TO"), (3, 4, "SHIP TO")):
        s.set(6, c0, title)
        s.fmt(6, c0, bold=True, font_color="#ffffff", bg=TEAL, align="left")
        s.fmt_range(6, c0, 6, c0 + span - 1, bg=TEAL)
        s.merge(6, c0, 1, span)
    bill = ["Acme Retail Ltd.", "456 Market Avenue", "Seattle, WA 98101",
            "accounts@acmeretail.com"]
    ship = ["Acme Retail Ltd. - Warehouse", "88 Dockside Road", "Tacoma, WA 98421",
            "Attn: Receiving"]
    for i in range(4):
        inp(7 + i, 0, bill[i], align="left")
        s.fmt_range(7 + i, 1, 7 + i, 2, bg=INPUT)
        s.merge(7 + i, 0, 1, 3)
        inp(7 + i, 3, ship[i], align="left")
        s.fmt_range(7 + i, 4, 7 + i, 6, bg=INPUT)
        s.merge(7 + i, 3, 1, 4)
    s.box(6, 0, 10, 2, color=TEAL, width=1.2)
    s.box(6, 3, 10, 6, color=TEAL, width=1.2)

    # ── Line items ───────────────────────────────────────────────────
    heads = ["Item / SKU", "Description", "Qty", "Unit", "Unit Price",
             "Discount %", "Line Total"]
    for c, h in enumerate(heads):
        s.set(FIRST, c, h)
        s.fmt(FIRST, c, bold=True, font_color="#ffffff", bg=TEAL,
              align="center")
    for k in range(N_ITEMS):
        r = FIRST + 1 + k
        sr = r + 1
        it = ITEMS[k] if k < len(ITEMS) else None
        vals = it if it else ("", "", "", "", "", "")
        inp(r, 0, vals[0], align="left")
        inp(r, 1, vals[1], align="left")
        inp(r, 2, vals[2], align="center", number_format="0")
        inp(r, 3, vals[3], align="center")
        inp(r, 4, vals[4], align="right", number_format=CUR)
        inp(r, 5, vals[5], align="center", number_format=PCT)
        s.formula(r, 6, f'=IF(C{sr}>0,ROUND(C{sr}*E{sr}*(1-F{sr}),2),"")')
        s.fmt(r, 6, align="right", number_format=CUR, bold=True)
    s.box(FIRST, 0, FIRST + N_ITEMS, 6, color="#8a8a8a", width=0.75,
          inner=True)

    # ── Totals (E:F labels, G values) ────────────────────────────────
    t0 = FIRST + N_ITEMS + 1          # 0-based first totals row
    sub, rate, tax, ship_r, total, paid, bal = range(t0, t0 + 7)
    S = lambda r: r + 1               # noqa: E731  1-based
    rows = [
        (sub, "Subtotal", f"=SUM(G{FIRST_SHEET}:G{LAST_SHEET})", CUR, False),
        (rate, "Tax Rate", 0.08, PCT, True),
        (tax, "Tax Amount", f"=ROUND(G{S(sub)}*G{S(rate)},2)", CUR, False),
        (ship_r, "Shipping / Handling", 25, CUR, True),
        (total, "TOTAL DUE", f"=G{S(sub)}+G{S(tax)}+G{S(ship_r)}", CUR, False),
        (paid, "Amount Paid", 2000, CUR, True),
        (bal, "BALANCE DUE", f"=G{S(total)}-G{S(paid)}", CUR, False),
    ]
    for r, lbl, v, nf, is_inp in rows:
        big = lbl in ("TOTAL DUE", "BALANCE DUE")
        label(r, 4, lbl, align="right",
              **({"bg": TEAL, "font_color": "#ffffff", "font_size": 12}
                 if big else {"bg": TEAL_LIGHT}))
        s.fmt(r, 5, bg=TEAL if big else TEAL_LIGHT)
        s.merge(r, 4, 1, 2)
        if is_inp:
            inp(r, 6, v, align="right", number_format=nf)
        else:
            s.formula(r, 6, v)
            s.fmt(r, 6, bold=True, align="right", number_format=nf,
                  **({"bg": TEAL, "font_color": "#ffffff", "font_size": 12}
                     if big else {}))
    s.box(sub, 4, bal, 6, color=TEAL, width=1.2, inner=True)

    # ── Payment details (left of totals) ─────────────────────────────
    s.set(t0, 0, "PAYMENT DETAILS")
    s.fmt_range(t0, 0, t0, 3, bg=TEAL)
    s.fmt(t0, 0, bold=True, font_color="#ffffff", bg=TEAL, align="left")
    s.merge(t0, 0, 1, 4)
    pay = ["Payment terms: net 30 days from invoice date",
           "Bank: First Harbour Bank",
           "Account name: Your Company Name",
           "IBAN / Account: US00 0000 0000 0000",
           "SWIFT / Routing: FHBKUS00",
           "Reference: quote the invoice number"]
    for i, t in enumerate(pay):
        inp(t0 + 1 + i, 0, t, align="left")
        s.fmt_range(t0 + 1 + i, 1, t0 + 1 + i, 3, bg=INPUT)
        s.merge(t0 + 1 + i, 0, 1, 4)
    s.box(t0, 0, t0 + 6, 3, color=TEAL, width=1.2)

    # ── Thank-you ────────────────────────────────────────────────────
    ty = bal + 2
    s.set(ty, 0, "Thank you for your business!")
    s.fmt(ty, 0, bold=True, font_size=16, font_color=TEAL, align="center")
    s.merge(ty, 0, 1, 7)
    s.set(ty + 1, 0, "Questions about this invoice? Contact billing@yourcompany.com")
    s.fmt(ty + 1, 0, italic=True, font_color=GREY, align="center")
    s.merge(ty + 1, 0, 1, 7)

    # ── Notes ────────────────────────────────────────────────────────
    s.note(0, 8,
           "HOW TO USE: type over the yellow-shaded cells (company, "
           "customer, items, quantities, prices, discount %, tax rate, "
           "shipping, amount paid). Due date, line totals, subtotal, tax, "
           "total and balance recalculate. Leave unused item rows empty - "
           "their totals stay blank.")
    s.note(3, 7, "Due Date = Invoice Date + Payment Terms (days).")
    s.note(FIRST + 1, 5,
           "Discount is a percentage per line, e.g. 10% = 0.10.")
    wb.save(OUT)
    return OUT


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "templates", "Business", "Invoice.ksheet")

if __name__ == "__main__":
    print("Wrote", build())
