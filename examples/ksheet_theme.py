"""ksheet_theme — the house style every shipped example is saved in.

Builders write their sheets with the semantic colours in
``ksheet_author.PALETTE`` (header, band, warn for inputs, good for
results, accent for section titles…).  Just before a workbook is saved,
:func:`apply_house_style` turns those tokens into one modern look:

- a full-width title banner in the example's accent colour, with a
  tinted subtitle strip underneath;
- dark-accent table headers with white bold text, soft banded rows and
  thin cool-grey borders;
- input cells as pale amber fields with blue text, results as green
  "cards" with bold dark text;
- roomier rows and columns, and charts / equations moved clear of the
  data they sit beside.

Each example gets one :data:`THEMES` entry (picked from its file name,
or forced with ``Workbook(theme=…)``), so a workbook is coherent while
the gallery as a whole stays colourful.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import json
import os
import zlib
from typing import Dict

#: name → (primary, primary_dark, tint, band, secondary)
THEMES: Dict[str, tuple] = {
    "ocean":   ("#2563eb", "#1e3a8a", "#dbeafe", "#f3f7fe", "#f59e0b"),
    "teal":    ("#0f766e", "#134e4a", "#ccfbf1", "#f0fbf9", "#ea580c"),
    "indigo":  ("#4f46e5", "#312e81", "#e0e7ff", "#f5f6ff", "#db2777"),
    "emerald": ("#059669", "#064e3b", "#d1fae5", "#f0fbf6", "#7c3aed"),
    "plum":    ("#7e22ce", "#4c1d95", "#f3e8ff", "#faf6ff", "#0891b2"),
    "slate":   ("#334155", "#0f172a", "#e2e8f0", "#f6f8fb", "#ea580c"),
    "crimson": ("#be123c", "#881337", "#ffe4e6", "#fff6f7", "#0369a1"),
    "cyan":    ("#0e7490", "#164e63", "#cffafe", "#f0fbfd", "#c2410c"),
}

# The legacy token values builders pass (see ksheet_author.PALETTE).
_HEADER = {"#4472c4", "#1f4e79", "#2f5597"}
_BAND = {"#d9e1f2", "#d0d7e8"}
_BAND_ALT = {"#eef3fb", "#f0f4ff", "#f2f2f2", "#f5f5f5", "#f8f8f8"}
_WARN = {"#ffeb9c", "#fff0d0"}
_GOOD = {"#c6efce", "#e8f5e9"}
_BAD = {"#ffc7ce"}
_NOTE = {"#fff2a8"}
_ACCENT = {"#ed7d31", "#e05c00"}
_GREYS = {"#000000", "#bfbfbf", "#222222", "#1a1a1a", "#808080",
          "#a6a6a6", "#d9d9d9"}

INPUT_BG, INPUT_FG, INPUT_LINE = "#fffbeb", "#1d4ed8", "#f6d58a"
GOOD_BG, GOOD_FG = "#dcfce7", "#14532d"
BAD_BG, BAD_FG = "#ffe4e6", "#9f1239"
NOTE_BG = "#fefce8"
LINE = "#d5dce6"
MUTED = "#64748b"
TEXT = "#1f2937"

TITLE_H, SUB_H, HEAD_H, ROW_H = 46, 26, 28, 24
DEFAULT_COL = 90
MAX_AUTO_COL = 280


def pick_theme(key: str) -> str:
    names = sorted(THEMES)
    return names[zlib.crc32(key.encode("utf-8")) % len(names)]


def _lc(c):
    return c.lower() if isinstance(c, str) else c


def _border(cf, side):
    return getattr(cf, f"border_{side}")


def apply_house_style(sheet, theme: str) -> None:
    """Restyle *sheet* (a ``ksheet_author.Sheet``) in place."""
    from khervesheet.cellformat import BorderSpec, CellFormat
    primary, dark, tint, band, secondary = THEMES[theme]
    cells, fmts = sheet._cells, sheet._formats

    # 1. Colours: legacy tokens → theme.
    header_rows = set()
    for (r, c), cf in fmts.items():
        bg, fg = _lc(cf.bg_color), _lc(cf.font_color)
        if bg in _HEADER:
            cf.bg_color, cf.font_color, cf.bold = primary, "#ffffff", True
            header_rows.add(r)
        elif bg in _BAND:
            cf.bg_color = tint
        elif bg in _BAND_ALT:
            cf.bg_color = band
        elif bg in _WARN:
            cf.bg_color, cf.font_color = INPUT_BG, INPUT_FG
            cf.bold = True
        elif bg in _GOOD:
            cf.bg_color, cf.font_color, cf.bold = GOOD_BG, GOOD_FG, True
        elif bg in _BAD:
            cf.bg_color, cf.font_color = BAD_BG, BAD_FG
        elif bg in _NOTE:
            cf.bg_color = NOTE_BG
        elif bg in _ACCENT:
            cf.bg_color, cf.font_color, cf.bold = secondary, "#ffffff", True
            header_rows.add(r)
        if bg not in _HEADER | _ACCENT | _WARN | _GOOD | _BAD:
            if fg in _HEADER:
                cf.font_color = primary
            elif fg in _ACCENT:
                cf.font_color = secondary
            elif fg in {"#555555", "#888888", "#666666"}:
                cf.font_color = MUTED
        for side in ("top", "bottom", "left", "right"):
            b = _border(cf, side)
            if b is None:
                continue
            col = _lc(b.color)
            if bg in _WARN:
                b.color, b.width = INPUT_LINE, 1.0
            elif col in _HEADER:
                b.color = primary
            elif col in _ACCENT:
                b.color = secondary
            elif col in _GREYS:
                b.color = LINE
                b.width = min(b.width, 1.0)

    # Inputs and results read as fields / cards: a full thin outline.
    for (r, c), cf in list(fmts.items()):
        bg = _lc(cf.bg_color)
        if bg in (INPUT_BG, GOOD_BG):
            line = INPUT_LINE if bg == INPUT_BG else "#86efac"
            for side in ("top", "bottom", "left", "right"):
                if _border(cf, side) is None:
                    setattr(cf, f"border_{side}",
                            BorderSpec(color=line, width=1.0))

    # 2. Title banner across the used width.
    title = getattr(sheet, "_title", None)
    used_cols = 1 + max((c for (r, c), v in cells.items()
                         if v != "" and (not title or r > title[0] + 1)),
                        default=5)
    heights = sheet._row_heights
    if title:
        tr, tc, span, has_sub = title
        width = max(span, min(used_cols - tc, 12))
        sheet._merges = [m for m in sheet._merges
                         if not (m[0] in (tr, tr + 1) and m[1] == tc)]
        rows = [(tr, TITLE_H)] + ([(tr + 1, SUB_H)] if has_sub else [])
        for rr, h in rows:
            sheet.merge(rr, tc, 1, width)
            heights.setdefault(rr, h)
            for cc in range(tc, tc + width):
                cf = fmts.setdefault((rr, cc), CellFormat())
                cf.bg_color = primary if rr == tr else tint
                for side in ("top", "bottom", "left", "right"):
                    setattr(cf, f"border_{side}", None)
        t = fmts[(tr, tc)]
        t.bold, t.italic, t.font_size, t.font_color = True, False, 20, "#ffffff"
        if has_sub:
            s = fmts[(tr + 1, tc)]
            s.italic, s.bold, s.font_color = False, False, dark
            s.font_size = 11

    # 3. Row heights: roomy body rows, taller header rows.
    # Rows the app sizes itself (several lines, wrapped text, =PY
    # figures) keep that; big fonts get room to breathe.
    free = set()
    big: Dict[int, float] = {}
    for (r, c), v in cells.items():
        cf = fmts.get((r, c))
        if "\n" in v or v.upper().startswith("=PY") or (cf and cf.wrap_text):
            free.add(r)
        if cf and cf.font_size:
            big[r] = max(big.get(r, 0), cf.font_size)
    for (r, c), cf in fmts.items():
        if cf.wrap_text:
            free.add(r)
    # A wrapped text merged across one row: the app would size the row
    # for the anchor column alone, so give it the height its full width
    # needs (and nothing else in the row asks for more).
    for (mr, mc, rs, cs) in sheet._merges:
        v = cells.get((mr, mc), "")
        cf = fmts.get((mr, mc))
        if rs != 1 or not v or not (cf and cf.wrap_text) or mr in heights:
            continue
        if any(cells.get((mr, c), "").upper().startswith("=PY")
               or "\n" in cells.get((mr, c), "")
               for c in range(sheet._max_col + 1)):
            continue
        width = sum(sheet._col_widths.get(c, DEFAULT_COL)
                    for c in range(mc, mc + cs))
        lines = max(1, -(-int(len(v) * 7.6) // max(40, width - 12)))
        heights[mr] = max(ROW_H, lines * 20 + 8)
        free.discard(mr)
    for r in range(sheet._max_row + 1):
        if r in free:
            continue
        h = HEAD_H if r in header_rows else ROW_H
        if big.get(r, 0) > 13:
            h = max(h, int(big[r] * 2.2))
        heights.setdefault(r, h)

    # 4. Column widths: room for headers and labels that would be cut.
    merged = set()
    for (mr, mc, rs, cs) in sheet._merges:
        for rr in range(mr, mr + rs):
            for cc in range(mc, mc + cs):
                merged.add((rr, cc))
    need: Dict[int, int] = {}
    for (r, c), v in cells.items():
        if not v or v.startswith("=") or (r, c) in merged:
            continue
        cf = fmts.get((r, c))
        if cf is not None and cf.wrap_text:
            continue
        neighbour = cells.get((r, c + 1), "") != "" or r in header_rows
        if not neighbour:
            continue
        size = (cf.font_size if cf and cf.font_size else 12) / 12.0
        px = int(len(v) * 7.6 * size * (1.08 if cf and cf.bold else 1)) + 20
        need[c] = max(need.get(c, 0), min(px, MAX_AUTO_COL))
    # A column set narrower than 60 px is a deliberate grid (a periodic
    # table, a calendar): leave it alone.
    for c, px in need.items():
        cur = sheet._col_widths.get(c, DEFAULT_COL)
        if 60 <= cur < px:
            sheet._col_widths[c] = px
    for c in range(sheet._max_col + 1):
        if 60 <= sheet._col_widths.get(c, DEFAULT_COL) < 96 and \
                any(cells.get((r, c)) for r in range(sheet._max_row + 1)):
            sheet._col_widths[c] = 96

    for eq in sheet._equations:
        if _lc(eq.get("border_color")) in _HEADER:
            eq["border_color"] = primary
        if _lc(eq.get("bg_color")) in _NOTE | _BAND_ALT | _BAND:
            eq["bg_color"] = band

    # 5. Explanation panel, equations and charts clear of the data.
    layout(sheet, primary, tint)


GAP = 24
MIN_COL = 40           # the app never draws a column narrower
PANEL_W = 380          # explanation panel width, px
DEFAULT_ROW = 24       # what the app shows for an unsized row


def _grid(sheet):
    ncol = max(sheet._max_col + 40, 60)
    nrow = max(sheet._max_row + 80, 120)
    xs, x = [], 0
    for c in range(ncol + 1):
        xs.append(x)
        x += max(MIN_COL, sheet._col_widths.get(c, DEFAULT_COL))
    ys, y = [], 0
    for r in range(nrow + 1):
        ys.append(y)
        y += sheet._row_heights.get(r, DEFAULT_ROW)
    return xs, ys


def py_figure_size(code: str):
    """Rough on-screen size of the plot a =PY cell embeds (see
    ``SheetWidget._embed_py_figure``): about 70 px per inch, capped at
    560 x 420.  ``None`` when the code returns no figure."""
    import re
    body = code[3:] if code.upper().startswith("=PY") else code
    last = [ln.strip() for ln in body.strip().splitlines()
            if ln.strip() and not ln.strip().startswith("#")]
    if not last or not re.search(r"plt|fig|Figure|ax\b|ax\.", last[-1]):
        return None
    w, h = 6.4, 4.8
    m = re.search(r"figsize\s*=\s*\(\s*([\d.]+)\s*,\s*([\d.]+)", body)
    if m:
        w, h = float(m.group(1)), float(m.group(2))
    w, h = w * 70, h * 70
    k = min(1.0, 560 / w, 420 / h)
    return int(w * k) + 4, int(h * k) + 4


def obstacles(sheet):
    """Rectangles (x, y, w, h, label) nothing may cover: every non-empty
    cell (merged blocks whole) and every =PY plot."""
    xs, ys = _grid(sheet)
    span = {(m[0], m[1]): (m[2], m[3]) for m in sheet._merges}
    rects, plots = [], []
    for (r, c), v in sheet._cells.items():
        if v == "":
            continue
        rs, cs = span.get((r, c), (1, 1))
        rects.append((xs[c], ys[r], xs[c + cs] - xs[c],
                      ys[r + rs] - ys[r], f"cell {_a1(r, c)}"))
        if v.upper().startswith("=PY"):
            size = py_figure_size(v)
            if size:
                plots.append((xs[c + 1] + 4, ys[r], size[0], size[1],
                              f"=PY plot of {_a1(r, c)}"))
    return rects, plots


def _a1(r, c):
    s, n = "", c + 1
    while n:
        n, m = divmod(n - 1, 26)
        s = chr(65 + m) + s
    return f"{s}{r + 1}"


def _hit(a, b, pad=0):
    return (a[0] < b[0] + b[2] + pad and b[0] < a[0] + a[2] + pad and
            a[1] < b[1] + b[3] + pad and b[1] < a[1] + a[3] + pad)


def eq_size(eq):
    if eq.get("width") and eq.get("height"):
        return int(eq["width"]), int(eq["height"])
    try:
        from matplotlib.mathtext import MathTextParser
        w, h, d = MathTextParser("path").parse(
            f"${eq['latex']}$", prop=None)[:3]
        k = eq.get("fontsize", 20) / 12.0 * 96 / 72
        return int(w * k * 1.15) + 48, int((h + d) * k * 1.15) + 36
    except Exception:
        return 320, 90


def _box(o):
    if "latex" in o:
        w, h = eq_size(o)
        return (o["pos_x"], o["pos_y"], w, h)
    return (o["pos_x"], o["pos_y"], o["width"], o["height"])


def layout(sheet, primary="#2563eb", tint="#dbeafe") -> None:
    """Place the explanation panel, auto-placed equations and every chart
    so none covers a filled cell or a =PY plot."""
    from khervesheet.cellformat import BorderSpec, CellFormat
    title = getattr(sheet, "_title", None)
    top = (title[0] + (3 if title[3] else 2)) if title else 1
    rects, plots = obstacles(sheet)
    xs, ys = _grid(sheet)
    title_rows = {title[0], title[0] + 1} if title else set()
    body = [r for r in rects
            if not any(ys[t] <= r[1] < ys[t + 1] for t in title_rows)]
    # The panel (and the equations under it) only needs free space in
    # its own rows: a long table further down does not push it away.
    explain = getattr(sheet, "_explain", None)
    band_h = 0
    if explain:
        band_h = (len(explain[1]) // 30 + 6) * DEFAULT_ROW
    band_h += sum(int(eq_size(e)[1] * 1.3) + 24 for e in sheet._equations
                  if e.get("auto")) + 4 * DEFAULT_ROW
    y0, y1 = ys[top], ys[top] + band_h
    right = max([x + w for x, y, w, h, _ in body + plots
                 if y < y1 and y + h > y0] + [0])

    # Explanation panel: merged, wrapped cells right of its rows' data.
    panel_bottom = ys[top]
    col = next(c for c in range(len(xs)) if xs[c] >= right + GAP - 4)
    if explain:
        head, text = explain
        if sheet._col_widths.get(col, DEFAULT_COL) == DEFAULT_COL:
            sheet._col_widths[col] = MIN_COL      # a gutter column
            col += 1
        ncols = 4
        for k in range(ncols):
            sheet._col_widths.setdefault(col + k, PANEL_W // ncols)
        xs, ys = _grid(sheet)
        width = xs[col + ncols] - xs[col]
        chars = max(20, int((width - 24) / 8.4))
        lines = sum(max(1, -(-len(p) // chars)) for p in text.split("\n"))
        nrows = max(2, -(-lines * 21 // DEFAULT_ROW) + 2)
        sheet._cells[(top, col)] = head
        sheet._cells[(top + 1, col)] = text
        sheet.merge(top, col, 1, ncols)
        sheet.merge(top + 1, col, nrows, ncols)
        for r in range(top, top + 1 + nrows):
            for c in range(col, col + ncols):
                cf = sheet._formats.setdefault((r, c), CellFormat())
                cf.bg_color = primary if r == top else NOTE_BG
                if r == top:
                    cf.font_color, cf.bold = "#ffffff", True
                else:
                    cf.font_color = TEXT
                    cf.wrap_text = True
                    cf.alignment = 0x0001 | 0x0020      # left | top
                if c == col:
                    cf.border_left = BorderSpec(color=primary, width=3.0)
                if r == top + nrows:
                    cf.border_bottom = BorderSpec(color=LINE, width=1.0)
        for r in range(top, top + 1 + nrows):     # the app must not
            sheet._row_heights.setdefault(r, DEFAULT_ROW)  # auto-grow them
        sheet._max_row = max(sheet._max_row, top + nrows)
        sheet._max_col = max(sheet._max_col, col + ncols - 1)
        xs, ys = _grid(sheet)
        panel_bottom = ys[top + 1 + nrows]
        rects, plots = obstacles(sheet)

    # Auto-placed equations stack under the panel.
    y = panel_bottom + 16
    panel_ids = set()
    for eq in sheet._equations:
        if eq.get("auto"):
            panel_ids.add(id(eq))
            w, h = eq_size(eq)
            eq["width"], eq["height"] = w, h
            eq["pos_x"], eq["pos_y"] = xs[col], y
            eq.setdefault("bg_color", "#ffffff")
            if not eq.get("border_color"):
                eq["border_color"] = primary
                eq["border_width"] = 1.5
            y += h + 12
            eq.pop("auto")
    fixed = [eq for eq in sheet._equations if "pos_x" in eq]
    rects, plots = obstacles(sheet)

    # Builder-placed charts / equations keep their arrangement; the
    # group moves right until it covers nothing.
    placed_auto = [_box(e) + ("equation",) for e in fixed
                   if id(e) in panel_ids]
    group = [o for o in list(sheet._charts) + fixed
             if id(o) not in panel_ids]
    blockers = rects + plots + placed_auto
    for _ in range(60):
        hit = [(o, b) for o in group for b in blockers
               if _hit(_box(o), b[:4], GAP // 2)]
        if not hit:
            break
        shift = max(b[0] + b[2] + GAP - o["pos_x"] for o, b in hit)
        for o in group:
            o["pos_x"] += max(shift, 8)


def audit(sheet):
    """Problems a reader would see: an overlay covering a filled cell, a
    =PY plot, or another overlay; no explanation; no equation."""
    rects, plots = obstacles(sheet)
    boxes = [(_box(o), "chart " + (o.get("title") or "?"))
             for o in sheet._charts]
    boxes += [(_box(e), "equation " + e["latex"][:30])
              for e in sheet._equations]
    out = []
    for b, name in boxes:
        for r in rects + plots:
            if _hit(b, r[:4]):
                out.append(f"{name} covers {r[4]}")
                break
    for p in plots:
        for r in rects:
            if _hit(p[:4], r[:4]):
                out.append(f"{p[4]} covers {r[4]}")
                break
    for i, (a, na) in enumerate(boxes):
        for b, nb in boxes[i + 1:]:
            if _hit(a, b):
                out.append(f"{na} overlaps {nb}")
    if not getattr(sheet, "_explain", None):
        out.append("no explanation panel (Sheet.explain)")
    return out


class _FileSheet:
    """Just enough of ``ksheet_author.Sheet`` to restyle a saved sheet."""

    def __init__(self, sg):
        from khervesheet.cellformat import CellFormat, formats_from_json
        self._CellFormat = CellFormat
        rows, cols = int(sg.attrs["rows"]), int(sg.attrs["cols"])
        flat = sg["cells"][:]
        self._cells = {}
        for i, v in enumerate(flat):
            v = v.decode("utf-8") if isinstance(v, bytes) else str(v)
            if v:
                self._cells[(i // cols, i % cols)] = v
        self._formats = formats_from_json(_attr(sg, "cell_formats") or "{}")
        self._merges = [tuple(m) for m in
                        json.loads(_attr(sg, "merged_ranges") or "[]")]
        self._row_heights = {int(k): int(v) for k, v in json.loads(
            _attr(sg, "row_heights") or "{}").items()}
        self._col_widths = {c: int(w) for c, w in
                            enumerate(sg["col_widths"][:])} \
            if "col_widths" in sg else {}
        self._charts = []
        for i in range(int(sg.attrs.get("chart_count", 0))):
            cg = sg[f"chart_{i}"]
            self._charts.append({k: int(cg.attrs[k]) for k in
                                 ("pos_x", "pos_y", "width", "height")})
        self._equations = []
        for i in range(int(sg.attrs.get("equation_count", 0))):
            self._equations.append(json.loads(
                _attr(sg[f"equation_{i}"], "data")))
        self._max_row = max([r for r, _ in self._cells] + [0])
        self._max_col = max([c for _, c in self._cells] + [0])
        self._title = None
        t = self._formats.get((0, 0))
        if self._cells.get((0, 0)) and t is not None and \
                (t.font_size or 0) >= 16:
            span = next((m[3] for m in self._merges
                         if m[0] == 0 and m[1] == 0), 6)
            self._title = (0, 0, span, bool(self._cells.get((1, 0)))
                           and not self._cells.get((1, 1)))

    def merge(self, row, col, row_span, col_span):
        self._merges.append((row, col, row_span, col_span))


def _attr(node, key):
    v = node.attrs.get(key, "")
    return v.decode("utf-8") if isinstance(v, bytes) else v


def restyle_file(path: str, theme: str = "") -> None:
    """Apply the house style to an already saved ``.ksheet`` in place
    (for workbooks edited in the app since their builder last ran)."""
    import h5py
    import numpy as np
    from khervesheet.cellformat import formats_to_json
    theme = theme or pick_theme(os.path.basename(path))
    side = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "inplace_extras",
                        os.path.basename(path).replace(".ksheet", ".json"))
    extras = json.load(open(side, encoding="utf-8")) \
        if os.path.exists(side) else {}
    problems = []
    with h5py.File(path, "r+") as f:
        for i in range(int(f.attrs["sheet_count"])):
            sg = f[f"sheet_{i}"]
            sh = _FileSheet(sg)
            if i == 0 and extras.get("explain"):
                sh._explain = (extras.get("heading", "About this example"),
                               extras["explain"])
            if i == 0 and extras.get("equations"):
                sh._equations = [e for e in sh._equations
                                 if not e.get("_extra")]
                for latex in extras["equations"]:
                    sh._equations.append({
                        "latex": latex, "fontsize": 18, "color": "#000000",
                        "bg_color": None, "border_color": None,
                        "border_width": 1.0, "group_id": None,
                        "auto": True})
            apply_house_style(sh, theme)
            problems += [f"{sg.attrs['name']}: {p}" for p in audit(sh)]
            rows = max(int(sg.attrs["rows"]), sh._max_row + 1)
            cols = max(int(sg.attrs["cols"]), sh._max_col + 1)
            del sg["cells"]
            sg.create_dataset("cells", data=[
                sh._cells.get((r, c), "") for r in range(rows)
                for c in range(cols)], dtype=h5py.string_dtype())
            sg.attrs["rows"], sg.attrs["cols"] = rows, cols
            n_eq = int(sg.attrs.get("equation_count", 0))
            for ei in range(n_eq, len(sh._equations)):
                sg.create_group(f"equation_{ei}")
            sg.attrs["equation_count"] = len(sh._equations)
            sg.attrs["cell_formats"] = formats_to_json(sh._formats)
            sg.attrs["merged_ranges"] = json.dumps(
                [list(m) for m in sh._merges])
            sg.attrs["row_heights"] = json.dumps(
                {str(r): h for r, h in sh._row_heights.items() if r < rows})
            if "col_widths" in sg:
                n = cols
                del sg["col_widths"]
                sg.create_dataset("col_widths", data=np.array(
                    [sh._col_widths.get(c, DEFAULT_COL) for c in range(n)]))
            for ci, ch in enumerate(sh._charts):
                sg[f"chart_{ci}"].attrs["pos_x"] = ch["pos_x"]
            for ei, eq in enumerate(sh._equations):
                sg[f"equation_{ei}"].attrs["data"] = json.dumps(eq)
        if not any(int(f[k].attrs.get("equation_count", 0))
                   for k in f if k.startswith("sheet_")):
            problems.append("no equation anywhere")
    for p in problems:
        print(f"LAYOUT {os.path.basename(path)}: {p}")
    return problems


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    for p in sys.argv[1:]:
        restyle_file(p)
        print("restyled", p)
