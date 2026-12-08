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

    # 5. Charts and equations clear of the data.
    _clear_overlays(sheet)


def _clear_overlays(sheet) -> None:
    overlays = list(sheet._charts) + list(sheet._equations)
    if not overlays:
        return
    xs, x = [], 0
    for c in range(sheet._max_col + 2):
        xs.append(x)
        x += sheet._col_widths.get(c, DEFAULT_COL)
    ys, y = [], 0
    for r in range(sheet._max_row + 2):
        ys.append(y)
        y += sheet._row_heights.get(r, 20)
    title = getattr(sheet, "_title", None)
    skip = {title[0], title[0] + 1} if title else set()
    occupied = {}
    merged_ext = {(m[0], m[1]): m[1] + m[3] for m in sheet._merges}
    for (r, c), v in sheet._cells.items():
        if v == "" or r in skip:
            continue
        right = merged_ext.get((r, c), c + 1)
        occupied[r] = max(occupied.get(r, 0), right)
    for (r, c), cf in sheet._formats.items():
        if r in skip or not cf.bg_color:
            continue
        occupied[r] = max(occupied.get(r, 0), c + 1)

    def box(o):
        return (o["pos_x"], o["pos_y"], o.get("width", 320),
                o.get("height", 90))

    shift = 0
    for o in overlays:
        ox, oy, ow, oh = box(o)
        for r, right in occupied.items():
            if r + 1 >= len(ys):
                continue
            if ys[r] < oy + oh and ys[r + 1] > oy:
                edge = xs[min(right, len(xs) - 1)] + 24
                shift = max(shift, edge - ox)
    if shift <= 0:
        return
    for o in overlays:
        o["pos_x"] += shift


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
            self._title = (0, 0, span, bool(self._cells.get((1, 0))))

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
    with h5py.File(path, "r+") as f:
        for i in range(int(f.attrs["sheet_count"])):
            sg = f[f"sheet_{i}"]
            sh = _FileSheet(sg)
            apply_house_style(sh, theme)
            sg.attrs["cell_formats"] = formats_to_json(sh._formats)
            sg.attrs["merged_ranges"] = json.dumps(
                [list(m) for m in sh._merges])
            rows = int(sg.attrs["rows"])
            sg.attrs["row_heights"] = json.dumps(
                {str(r): h for r, h in sh._row_heights.items() if r < rows})
            if "col_widths" in sg:
                n = len(sg["col_widths"])
                del sg["col_widths"]
                sg.create_dataset("col_widths", data=np.array(
                    [sh._col_widths.get(c, DEFAULT_COL) for c in range(n)]))
            for ci, ch in enumerate(sh._charts):
                sg[f"chart_{ci}"].attrs["pos_x"] = ch["pos_x"]
            for ei, eq in enumerate(sh._equations):
                sg[f"equation_{ei}"].attrs["data"] = json.dumps(eq)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    for p in sys.argv[1:]:
        restyle_file(p)
        print("restyled", p)
