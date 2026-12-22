"""Excel's Range object (with Font, Interior, Borders) over a workbook
host — see :class:`excel.Host` for what a host provides.

Rows and columns are 0-based inside, 1-based in VBA.  A whole column
("E:E") reaches Excel's last row; reading or clearing it only touches
the used part of the sheet.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import re

from ..refs import col_index_to_letter, letter_to_col_index
from .objects import VbaObject
from .range_more import RangeMore
from .r1c1 import a1_to_r1c1, r1c1_to_a1
from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaCvErr, VbaError,
                     default_value, to_bool, to_double, to_long,
                     to_str)

MAXROW = 1048576
MAXCOL = 16384

XL_UP, XL_DOWN, XL_LEFT, XL_RIGHT = -4162, -4121, -4159, -4161

_CELL = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d{1,7})$")
_COLS = re.compile(r"^\$?([A-Za-z]{1,3})(?::\$?([A-Za-z]{1,3}))?$")
_ROWS = re.compile(r"^\$?(\d{1,7})(?::\$?(\d{1,7}))?$")


def parse_address(text):
    """'A1', 'A1:C5', 'E:E', '1:14', 'Sheet1!A1' → (sheet|None,
    [(r1, c1, r2, c2), …]) 0-based, inclusive.  None if not an address."""
    text = text.strip()
    sheet = None
    if "!" in text:
        sheet, text = text.rsplit("!", 1)
        sheet = sheet.strip("'")
    areas = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            return None
        ends = part.split(":")
        if len(ends) > 2:
            return None
        if all(_CELL.match(e) for e in ends):
            pts = []
            for e in ends:
                m = _CELL.match(e)
                pts.append((int(m.group(2)) - 1,
                            letter_to_col_index(m.group(1).upper())))
            (ra, ca), (rb, cb) = pts[0], pts[-1]
            areas.append((min(ra, rb), min(ca, cb), max(ra, rb),
                          max(ca, cb)))
            continue
        if ":" not in part:             # "Qty" is a name, not a column
            return None
        m = _COLS.match(part)
        if m and not part.isdigit():
            a = letter_to_col_index(m.group(1).upper())
            b = letter_to_col_index((m.group(2) or m.group(1)).upper())
            areas.append((0, min(a, b), MAXROW - 1, max(a, b)))
            continue
        m = _ROWS.match(part)
        if m:
            a, b = int(m.group(1)) - 1, int(m.group(2) or m.group(1)) - 1
            areas.append((min(a, b), 0, max(a, b), MAXCOL - 1))
            continue
        return None
    return sheet, areas


def address_of(r1, c1, r2, c2, row_abs=True, col_abs=True):
    def cell(r, c):
        return (("$" if col_abs else "") + col_index_to_letter(c) +
                ("$" if row_abs else "") + str(r + 1))
    if r1 == 0 and r2 == MAXROW - 1:
        a = ("$" if col_abs else "") + col_index_to_letter(c1)
        b = ("$" if col_abs else "") + col_index_to_letter(c2)
        return f"{a}:{b}"
    if c1 == 0 and c2 == MAXCOL - 1:
        a = ("$" if row_abs else "") + str(r1 + 1)
        b = ("$" if row_abs else "") + str(r2 + 1)
        return f"{a}:{b}"
    if (r1, c1) == (r2, c2):
        return cell(r1, c1)
    return cell(r1, c1) + ":" + cell(r2, c2)


# ── values ⇄ cell sources ─────────────────────────────────────────────
_ERRORS = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!",
           "#VALUE!", "#SPILL!", "#CALC!"}


def cell_to_vba(v):
    """A host cell value as VBA sees it."""
    if v is None or v == "" and isinstance(v, str):
        return EMPTY
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return float(v)
    if isinstance(v, float):
        if type(v) is not float:        # core BLANK
            return EMPTY if str(v) == "" else float(v)
        return v
    if isinstance(v, str) and v in _ERRORS:
        return VbaCvErr.from_text(v) or v
    return v


def vba_to_source(v) -> str:
    """What typing a VBA value into a cell amounts to."""
    v = default_value(v)
    if v is EMPTY or v is None or v is MISSING:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return repr(v)
    if isinstance(v, _dt.datetime):
        if (v.hour, v.minute, v.second) == (0, 0, 0):
            return v.strftime("%Y-%m-%d")
        if v.date() == _dt.date(1899, 12, 30):
            return v.strftime("%H:%M:%S")
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, VbaCvErr):
        return str(v)
    if isinstance(v, VbaArray):
        raise VbaError(13)
    s = to_str(v)
    if s.startswith("'"):
        return s[1:]
    return s


def color_to_hex(c) -> str:
    """VBA colour (&HBBGGRR) → '#RRGGBB'."""
    n = to_long(c) & 0xFFFFFF
    r, g, b = n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_color(h, default=0xFFFFFF) -> int:
    if not h or not isinstance(h, str) or not h.startswith("#") or \
            len(h) < 7:
        return default
    r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    return r + (g << 8) + (b << 16)


# Excel's default 56-colour palette, ColorIndex 1…56 (as RGB hex).
PALETTE = [
    "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF",
    "00FFFF", "800000", "008000", "000080", "808000", "800080", "008080",
    "C0C0C0", "808080", "9999FF", "993366", "FFFFCC", "CCFFFF", "660066",
    "FF8080", "0066CC", "CCCCFF", "000080", "FF00FF", "FFFF00", "00FFFF",
    "800080", "800000", "008080", "0000FF", "00CCFF", "CCFFFF", "CCFFCC",
    "FFFF99", "99CCFF", "FF99CC", "CC99FF", "FFCC99", "3366FF", "33CCCC",
    "99CC00", "FFCC00", "FF9900", "FF6600", "666699", "969696", "003366",
    "339966", "003300", "333300", "993300", "993366", "333399", "333333"]

_HALIGN = {-4131: "left", 1: None, -4108: "center", -4152: "right",
           7: "center", -4130: "left", 5: "left", -4117: "center"}
_HALIGN_BACK = {"left": -4131, "center": -4108, "right": -4152, None: 1}


def _check_formula(text):
    """Excel refuses a formula it cannot parse (run-time error 1004):
    an unclosed text in quotes, or brackets that do not pair up."""
    if not isinstance(text, str) or not text.startswith("="):
        return
    depth, in_str, i = 0, False, 1
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == '"':
                if text[i + 1:i + 2] == '"':
                    i += 1
                else:
                    in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                break
        i += 1
    if in_str or depth != 0:
        raise VbaError(1004, "Application-defined or object-defined error")


class Range(RangeMore, VbaObject):
    """One or more rectangular areas of one worksheet."""

    IGNORED_SETS = frozenset({
        "shrinktofit", "readingorder", "addindent", "locked",
        "formulahidden", "outlinelevel", "pagebreak", "allowedit",
        "id", "showdetail", "usestandardheight",
        "usestandardwidth"})

    def __init__(self, app, sheet, areas):
        self.app = app
        self.sheet = sheet
        self.areas = list(areas)

    # ── geometry ─────────────────────────────────────────────────────
    @property
    def host(self):
        return self.app.host

    @property
    def box(self):
        return self.areas[0]

    def type_name(self):
        return "Range"

    def same_as(self, other):
        return isinstance(other, Range) and other.sheet == self.sheet \
            and other.app is self.app and other.areas == self.areas

    def _sub(self, r1, c1, r2, c2):
        r1, c1 = max(0, r1), max(0, c1)
        if r1 >= MAXROW or c1 >= MAXCOL or r2 < 0 or c2 < 0:
            raise VbaError(1004)
        return Range(self.app, self.sheet,
                     [(r1, c1, min(r2, MAXROW - 1), min(c2, MAXCOL - 1))])

    def clipped(self, area=None):
        """The area cut to the sheet's used part (whole rows / columns
        would otherwise mean a million cells)."""
        r1, c1, r2, c2 = area or self.box
        if r2 - r1 > 5000 or c2 - c1 > 500:
            nr, nc = self.host.used_extent(self.sheet)
            r2 = min(r2, max(nr - 1, r1))
            c2 = min(c2, max(nc - 1, c1))
        return r1, c1, r2, c2

    def cells_iter(self):
        for area in self.areas:
            r1, c1, r2, c2 = self.clipped(area)
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    yield r, c

    # ── values ───────────────────────────────────────────────────────
    def _read(self, r, c):
        return cell_to_vba(self.host.value(self.sheet, r, c))

    def p_value(self, rangevaluedatatype=MISSING):
        r1, c1, r2, c2 = self.clipped()
        if (r1, c1) == (r2, c2):
            return self._read(r1, c1)
        return VbaArray.from_grid([[self._read(r, c)
                                    for c in range(c1, c2 + 1)]
                                   for r in range(r1, r2 + 1)])

    p_value2 = p_value

    def _relative(self, value):
        """One formula written to several cells is the first cell's; the
        others get it as Excel fills it, B2 → B3 → B4."""
        r0, c0 = self.areas[0][:2]
        if isinstance(value, VbaArray) or not isinstance(
                default_value(value), str):
            return lambda s, r, c: s
        from ..refs import shift_formula

        def shift(s, r, c):
            if (r, c) == (r0, c0) or not s.startswith("="):
                return s
            return shift_formula(s, r - r0, c - c0)
        return shift

    def s_value(self, value, *_):
        shift = self._relative(value)
        self._write(value, lambda v, r, c: shift(vba_to_source(v), r, c))

    s_value2 = s_value

    def _write(self, value, conv):
        value = default_value(value) if not isinstance(value, VbaArray) \
            else value
        writes = []
        for area in self.areas:
            r1, c1, r2, c2 = self.clipped(area)
            if isinstance(value, VbaArray):
                rows = value.rows()
                one_d = value.ndim == 1
                for i, r in enumerate(range(r1, r2 + 1)):
                    row = rows[0] if one_d else (
                        rows[i] if i < len(rows) else None)
                    for j, c in enumerate(range(c1, c2 + 1)):
                        if row is None or j >= len(row):
                            src = "#N/A"
                        else:
                            src = conv(row[j], r, c)
                        writes.append((r, c, src))
            else:
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        writes.append((r, c, conv(value, r, c)))
        self.host.set_sources(self.sheet, writes)

    def p_formula(self):
        r1, c1, r2, c2 = self.clipped()
        if (r1, c1) == (r2, c2):
            return self._formula_text(r1, c1)
        return VbaArray.from_grid([[self._formula_text(r, c)
                                    for c in range(c1, c2 + 1)]
                                   for r in range(r1, r2 + 1)])

    def _formula_text(self, r, c):
        src = self.host.source(self.sheet, r, c)
        return src if src is not None else ""

    def s_formula(self, value, *_):
        shift = self._relative(value)

        def conv(v, r, c):
            s = vba_to_source(v)
            _check_formula(s)
            return shift(self.app.formula_in(s), r, c)
        self._write(value, conv)

    def s_formulaarray(self, value, *_):
        """One array formula for the whole range: not adjusted."""
        def conv(v, r, c):
            s = vba_to_source(v)
            _check_formula(s)
            return self.app.formula_in(s)
        self._write(value, conv)

    p_formulalocal = p_formula2 = p_formulaarray = p_formula
    s_formulalocal = s_formula2 = s_formula

    def p_formular1c1(self):
        r1, c1, _r2, _c2 = self.clipped()
        f = self._formula_text(r1, c1)
        return a1_to_r1c1(f, r1, c1) if f.startswith("=") else f

    def s_formular1c1(self, value, *_):
        def conv(v, r, c):
            s = vba_to_source(v)
            _check_formula(s)
            if s.startswith("="):
                s = r1c1_to_a1(s, r, c)
            return self.app.formula_in(s)
        self._write(value, conv)

    p_formular1c1local = p_formular1c1
    s_formular1c1local = s_formular1c1

    def p_text(self):
        r1, c1, _r2, _c2 = self.box
        return self.host.text(self.sheet, r1, c1)

    def p_hasformula(self):
        return all(self._formula_text(r, c).startswith("=")
                   for r, c in self.cells_iter())

    def default_get(self, args=()):
        if args:
            return self.m_item(*args).p_value()
        return self.p_value()

    def default_set(self, args, value):
        if args:
            self.m_item(*args).s_value(value)
        else:
            self.s_value(value)

    # ── navigation ───────────────────────────────────────────────────
    def p_row(self):
        return self.box[0] + 1

    def p_column(self):
        return self.box[1] + 1

    def p_count(self):
        return sum((a[2] - a[0] + 1) * (a[3] - a[1] + 1) for a in self.areas)

    p_countlarge = p_count

    def p_address(self, rowabsolute=True, columnabsolute=True,
                  referencestyle=1, external=False, relativeto=MISSING):
        ra = to_bool(rowabsolute) if rowabsolute is not MISSING else True
        ca = to_bool(columnabsolute) if columnabsolute is not MISSING \
            else True
        text = ",".join(address_of(*a, row_abs=ra, col_abs=ca)
                        for a in self.areas)
        if external is not MISSING and to_bool(external):
            text = f"[{self.app.workbook_name()}]{self.sheet}!{text}"
        return text

    p_addresslocal = p_address

    def m_item(self, rowindex, columnindex=MISSING):
        r1, c1, r2, c2 = self.box
        if columnindex is MISSING:
            i = to_long(rowindex) - 1
            ncols = c2 - c1 + 1
            return self._sub(r1 + i // ncols, c1 + i % ncols,
                             r1 + i // ncols, c1 + i % ncols)
        ci = default_value(columnindex)
        c = (letter_to_col_index(ci.upper()) if isinstance(ci, str)
             and not ci.strip().lstrip("-").isdigit() else to_long(ci) - 1)
        r = to_long(rowindex) - 1
        return self._sub(r1 + r, c1 + c, r1 + r, c1 + c)

    def p_cells(self, rowindex=MISSING, columnindex=MISSING):
        if rowindex is MISSING:
            return self
        return self.m_item(rowindex, columnindex)

    def p_range(self, cell1, cell2=MISSING):
        """Range relative to this one's top-left corner."""
        sub = self.app.make_range(self.sheet, cell1, cell2)
        r0, c0 = self.box[0], self.box[1]
        return Range(self.app, self.sheet,
                     [(a[0] + r0, a[1] + c0, a[2] + r0, a[3] + c0)
                      for a in sub.areas])

    def p_offset(self, rowoffset=0, columnoffset=0):
        dr = to_long(rowoffset) if rowoffset is not MISSING else 0
        dc = to_long(columnoffset) if columnoffset is not MISSING else 0
        r1, c1, r2, c2 = self.box
        if r1 + dr < 0 or c1 + dc < 0:
            raise VbaError(1004)
        return self._sub(r1 + dr, c1 + dc, r2 + dr, c2 + dc)

    def p_resize(self, rowsize=MISSING, columnsize=MISSING):
        r1, c1, r2, c2 = self.box
        nr = to_long(rowsize) if rowsize is not MISSING else r2 - r1 + 1
        nc = to_long(columnsize) if columnsize is not MISSING \
            else c2 - c1 + 1
        if nr < 1 or nc < 1:
            raise VbaError(1004)
        return self._sub(r1, c1, r1 + nr - 1, c1 + nc - 1)

    def p_rows(self, index=MISSING):
        r1, c1, r2, c2 = self.box
        rng = _Lines(self.app, self.sheet, [self.box], "rows")
        if index is MISSING:
            return rng
        return rng.default_get([index])

    def p_columns(self, index=MISSING):
        rng = _Lines(self.app, self.sheet, [self.box], "columns")
        if index is MISSING:
            return rng
        return rng.default_get([index])

    def p_entirerow(self):
        return Range(self.app, self.sheet, _merge_spans(
            [(a[0], 0, a[2], MAXCOL - 1) for a in self.areas]))

    def p_entirecolumn(self):
        return Range(self.app, self.sheet, _merge_spans(
            [(0, a[1], MAXROW - 1, a[3]) for a in self.areas]))

    def p_areas(self, index=MISSING):
        areas = [Range(self.app, self.sheet, [a]) for a in self.areas]
        coll = _Areas(areas)
        return coll if index is MISSING else coll.default_get([index])

    def p_worksheet(self):
        return self.app.sheet_object(self.sheet)

    p_parent = p_worksheet

    def p_listobject(self):
        from .excel_tables import table_for_range
        return table_for_range(self.app, self.sheet, *self.box[:2])

    def s_mergecells(self, v, *_):
        if to_bool(v):
            self.m_merge()
        else:
            self.m_unmerge()

    def _filled(self, r, c):
        if r < 0 or c < 0 or r >= MAXROW or c >= MAXCOL:
            return False
        return self.host.source(self.sheet, r, c) not in (None, "")

    def p_end(self, direction):
        d = to_long(direction)
        dr, dc = {XL_UP: (-1, 0), XL_DOWN: (1, 0), XL_LEFT: (0, -1),
                  XL_RIGHT: (0, 1)}.get(d, (None, None))
        if dr is None:
            raise VbaError(1004)
        r, c = self.box[0], self.box[1]
        nr_used, nc_used = self.host.used_extent(self.sheet)
        last_r, last_c = MAXROW - 1, MAXCOL - 1

        def inside(rr, cc):
            return 0 <= rr <= last_r and 0 <= cc <= last_c

        nr, nc = r + dr, c + dc
        if not inside(nr, nc):
            return self._sub(r, c, r, c)
        if self._filled(r, c) and self._filled(nr, nc):
            while inside(nr + dr, nc + dc) and self._filled(nr + dr,
                                                              nc + dc):
                nr, nc = nr + dr, nc + dc
            return self._sub(nr, nc, nr, nc)
        # walk over blanks to the next filled cell, skipping the empty
        # space past the used part of the sheet in one jump
        while inside(nr, nc) and not self._filled(nr, nc):
            if dr > 0 and nr >= nr_used:
                nr = last_r
                break
            if dc > 0 and nc >= nc_used:
                nc = last_c
                break
            if dr < 0 and nr >= nr_used:
                nr = nr_used - 1 if nr_used > 0 else 0
                if nr < 0 or self._filled(nr, nc):
                    break
                continue
            if dc < 0 and nc >= nc_used:
                nc = nc_used - 1 if nc_used > 0 else 0
                if self._filled(nr, nc):
                    break
                continue
            nr, nc = nr + dr, nc + dc
        nr = min(max(nr, 0), last_r)
        nc = min(max(nc, 0), last_c)
        return self._sub(nr, nc, nr, nc)

    def p_currentregion(self):
        r1, c1, r2, c2 = self.box[0], self.box[1], self.box[0], self.box[1]
        nr_used, nc_used = self.host.used_extent(self.sheet)
        changed = True
        while changed:
            changed = False
            if r1 > 0 and any(self._filled(r1 - 1, c)
                              for c in range(max(c1 - 1, 0), c2 + 2)):
                r1 -= 1
                changed = True
            if r2 + 1 < nr_used and any(self._filled(r2 + 1, c)
                                        for c in range(max(c1 - 1, 0),
                                                       c2 + 2)):
                r2 += 1
                changed = True
            if c1 > 0 and any(self._filled(r, c1 - 1)
                              for r in range(max(r1 - 1, 0), r2 + 2)):
                c1 -= 1
                changed = True
            if c2 + 1 < nc_used and any(self._filled(r, c2 + 1)
                                        for r in range(max(r1 - 1, 0),
                                                       r2 + 2)):
                c2 += 1
                changed = True
        return self._sub(r1, c1, r2, c2)

    def iterate(self):
        out = []
        for area in self.areas:
            r1, c1, r2, c2 = self.clipped(area)
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    out.append(self._sub(r, c, r, c))
        return out

    # ── formatting ───────────────────────────────────────────────────
    def _fmt(self):
        r1, c1 = self.box[0], self.box[1]
        return self.host.get_format(self.sheet, r1, c1) or {}

    def set_format(self, **props):
        self.host.set_format(self.sheet, list(self.cells_iter()), props)

    def p_font(self):
        return Font(self)

    def p_interior(self):
        return Interior(self)

    def p_borders(self, index=MISSING):
        return Borders(self, None if index is MISSING else to_long(index))

    def p_numberformat(self):
        return self._fmt().get("excel_number_format", "General")

    def s_numberformat(self, v, *_):
        self.set_format(excel_number_format=to_str(v))

    p_numberformatlocal = p_numberformat
    s_numberformatlocal = s_numberformat

    def p_horizontalalignment(self):
        return _HALIGN_BACK.get(self._fmt().get("halign"), 1)

    def s_horizontalalignment(self, v, *_):
        self.set_format(halign=_HALIGN.get(to_long(v)))

    def p_wraptext(self):
        return bool(self._fmt().get("wrap_text"))

    def s_wraptext(self, v, *_):
        self.set_format(wrap_text=to_bool(v))

    def p_columnwidth(self):
        return self.host.column_width(self.sheet, self.box[1])

    def s_columnwidth(self, v, *_):
        for c in range(self.box[1], min(self.box[3], MAXCOL - 1) + 1):
            if c > 2000:
                break
            self.host.set_column_width(self.sheet, c, to_double(v))

    def p_rowheight(self):
        return self.host.row_height(self.sheet, self.box[0])

    def s_rowheight(self, v, *_):
        r1, _c1, r2, _c2 = self.clipped()
        for r in range(r1, r2 + 1):
            self.host.set_row_height(self.sheet, r, to_double(v))

    # ── actions ──────────────────────────────────────────────────────
    def m_clearcontents(self):
        self.host.set_sources(self.sheet, [(r, c, "")
                                           for r, c in self.cells_iter()
                                           if self._filled(r, c)])
        return True

    def m_clearformats(self):
        self.host.clear_formats(self.sheet, list(self.cells_iter()))
        return True

    def m_clear(self):
        self.m_clearcontents()
        self.m_clearformats()
        self.m_clearcomments()
        return True

    def m_select(self, replace=MISSING):
        self.app.activate_sheet(self.sheet)
        r1, c1, r2, c2 = self.box
        self.host.select(self.sheet, r1, c1, r2, c2, r1, c1)
        if self.app.has_events:
            from .excel_events import fire
            fire(self.app, self.sheet, "SelectionChange", [self])
        return True

    def m_activate(self):
        self.app.activate_sheet(self.sheet)
        sel = self.host.selection()
        r, c = self.box[0], self.box[1]
        if sel and sel[0] == self.sheet and \
                sel[1] <= r <= sel[3] and sel[2] <= c <= sel[4]:
            self.host.select(self.sheet, sel[1], sel[2], sel[3], sel[4],
                             r, c)
        else:
            self.host.select(self.sheet, r, c, r, c, r, c)
        return True

    def m_show(self):
        return True

    def m_calculate(self):
        self.host.recalc()
        return True

    def m_copy(self, destination=MISSING):
        if destination is MISSING:
            self.app.clipboard = (self, False)
            return True
        self.app.paste(self, destination, cut=False)
        return True

    def m_cut(self, destination=MISSING):
        if destination is MISSING:
            self.app.clipboard = (self, True)
            return True
        self.app.paste(self, destination, cut=True)
        return True

    def m_pastespecial(self, paste=-4104, operation=MISSING,
                       skipblanks=False, transpose=False):
        clip = self.app.clipboard
        if clip is None:
            raise VbaError(1004, "PasteSpecial method of Range class "
                                 "failed")
        kind = to_long(paste) if paste is not MISSING else -4104
        self.app.paste(clip[0], self, cut=clip[1], what=kind,
                       transpose=transpose is not MISSING
                       and to_bool(transpose))
        return True

    def m_insert(self, shift=MISSING, copyorigin=MISSING):
        r1, c1, r2, c2 = self.box
        whole_rows = c1 == 0 and c2 == MAXCOL - 1
        whole_cols = r1 == 0 and r2 == MAXROW - 1
        sh = to_long(shift) if shift is not MISSING else None
        if whole_rows or (sh == XL_DOWN and not whole_cols and False):
            self.host.insert_rows(self.sheet, r1, r2 - r1 + 1)
        elif whole_cols:
            self.host.insert_cols(self.sheet, c1, c2 - c1 + 1)
        elif sh == XL_RIGHT:
            self.host.insert_cells(self.sheet, r1, c1, r2, c2, "right")
        else:
            self.host.insert_cells(self.sheet, r1, c1, r2, c2, "down")
        return True

    def m_delete(self, shift=MISSING):
        if len(self.areas) > 1:               # last first: nothing moves
            for a in sorted(set(self.areas), reverse=True):
                Range(self.app, self.sheet, [a]).m_delete(shift)
            return True
        r1, c1, r2, c2 = self.box
        sh = to_long(shift) if shift is not MISSING else None
        if c1 == 0 and c2 == MAXCOL - 1:
            self.host.delete_rows(self.sheet, r1, r2 - r1 + 1)
        elif r1 == 0 and r2 == MAXROW - 1:
            self.host.delete_cols(self.sheet, c1, c2 - c1 + 1)
        elif sh == XL_LEFT:
            self.host.delete_cells(self.sheet, r1, c1, r2, c2, "left")
        else:
            self.host.delete_cells(self.sheet, r1, c1, r2, c2, "up")
        return True

    def m_merge(self, across=False):
        r1, c1, r2, c2 = self.clipped()
        self.host.merge(self.sheet, r1, c1, r2, c2)
        return True

    def m_unmerge(self):
        r1, c1, r2, c2 = self.clipped()
        self.host.unmerge(self.sheet, r1, c1, r2, c2)
        return True

    def m_autofill(self, destination, type=0):
        self.app.autofill(self, destination, to_long(type)
                          if type is not MISSING else 0)
        return True

    def m_filldown(self):
        r1, c1, r2, c2 = self.clipped()
        if r2 > r1:
            self.app.autofill(self._sub(r1, c1, r1, c2), self, 1)
        return True

    def m_fillright(self):
        r1, c1, r2, c2 = self.clipped()
        if c2 > c1:
            self.app.autofill(self._sub(r1, c1, r2, c1), self, 1)
        return True

    def m_find(self, what, after=MISSING, lookin=MISSING, lookat=MISSING,
               searchorder=MISSING, searchdirection=MISSING,
               matchcase=MISSING, matchbyte=MISSING, searchformat=MISSING):
        return self.app.find(self, what, after, lookin, lookat, searchorder,
                             searchdirection, matchcase)

    def m_findnext(self, after=MISSING):
        last = self.app.last_find
        if last is None:
            return NOTHING
        return self.app.find(self, *last[1:2], after if after is not
                             MISSING else last[0], *last[2:])

    def m_findprevious(self, after=MISSING):
        return self.m_findnext(after)

    def m_replace(self, what, replacement, lookat=MISSING,
                  searchorder=MISSING, matchcase=MISSING, *rest, **kw):
        w = to_str(what)
        rep = to_str(replacement)
        whole = lookat is not MISSING and to_long(lookat) == 1
        case = matchcase is not MISSING and to_bool(matchcase)
        writes = []
        for r, c in self.cells_iter():
            src = self.host.source(self.sheet, r, c) or ""
            if not src:
                continue
            if whole:
                hit = src == w if case else src.lower() == w.lower()
                if hit:
                    writes.append((r, c, rep))
                continue
            if case:
                new = src.replace(w, rep)
            else:
                new = re.sub(re.escape(w), lambda m: rep, src, flags=re.I)
            if new != src:
                writes.append((r, c, new))
        if writes:
            self.host.set_sources(self.sheet, writes)
        return True

    def m_sort(self, key1=MISSING, order1=1, key2=MISSING, type=MISSING,
               order2=1, key3=MISSING, order3=1, header=2, *rest, **kw):
        keys = []
        for k, o in ((key1, order1), (key2, order2), (key3, order3)):
            if k is MISSING:
                continue
            if isinstance(k, Range):
                col = k.box[1]
            else:
                col = self.app.make_range(self.sheet, k).box[1]
            keys.append((col, to_long(o) if o is not MISSING else 1))
        if not keys:
            keys = [(self.box[1], 1)]
        has_header = header is not MISSING and to_long(header) == 1
        self.app.sort_range(self, keys, has_header)
        return True

    def m_removeduplicates(self, columns=MISSING, header=2):
        r1, c1, r2, c2 = self.clipped()
        if header is not MISSING and to_long(header) == 1:
            r1 += 1
        if isinstance(columns, VbaArray):
            cols = [c1 + to_long(x) - 1 for x in columns.data]
        elif columns is MISSING:
            cols = list(range(c1, c2 + 1))
        else:
            cols = [c1 + to_long(columns) - 1]
        seen, keep = set(), []
        for r in range(r1, r2 + 1):
            key = tuple(self.host.text(self.sheet, r, c) for c in cols)
            if key in seen:
                continue
            seen.add(key)
            keep.append([self.host.source(self.sheet, r, c) or ""
                         for c in range(c1, c2 + 1)])
        writes = []
        for i, r in enumerate(range(r1, r2 + 1)):
            row = keep[i] if i < len(keep) else [""] * (c2 - c1 + 1)
            for j, c in enumerate(range(c1, c2 + 1)):
                writes.append((r, c, row[j]))
        self.host.set_sources(self.sheet, writes)
        return True

    def m_specialcells(self, type, value=MISSING):
        t = to_long(type)
        if t == 12:                           # xlCellTypeVisible
            return self._visible_cells()
        if t in (-4144, -4174, -4175, -4172, -4173):
            return self._special(t)
        kinds = 23 if value is MISSING else to_long(value)
        cells = []
        for r, c in self.cells_iter():
            if t in (2, -4123) and kinds != 23:
                v = self._read(r, c)
                k = 16 if isinstance(v, VbaCvErr) else 4 if \
                    isinstance(v, bool) else 2 if isinstance(v, str) else 1
                if not k & kinds:
                    continue
            src = self.host.source(self.sheet, r, c) or ""
            if t == 4 and not src:            # xlCellTypeBlanks
                cells.append((r, c))
            elif t == 2 and src and not src.startswith("="):
                cells.append((r, c))
            elif t == -4123 and src.startswith("="):
                cells.append((r, c))
            elif t == 11:
                nr, nc = self.host.used_extent(self.sheet)
                return self._sub(max(nr - 1, 0), max(nc - 1, 0),
                                 max(nr - 1, 0), max(nc - 1, 0))
        if not cells:
            raise VbaError(1004, "No cells were found.")
        return Range(self.app, self.sheet, _boxes(cells))

    def _visible_cells(self):
        host = self.host
        rows = set(host.hidden(self.sheet, "rows")) | \
            host.filtered_rows(self.sheet)
        cols = set(host.hidden(self.sheet, "cols"))
        out = []
        for area in self.areas:
            r1, c1, r2, c2 = self.clipped(area)
            for a, b in _runs(r1, r2, rows):
                out += [(a, x, b, y) for x, y in _runs(c1, c2, cols)]
        if not out:
            raise VbaError(1004, "No cells were found.")
        return Range(self.app, self.sheet, out)

    def _special(self, t):
        """Cells with notes, validation or conditional formats."""
        host = self.host
        if t == -4144:
            have = set(host.notes(self.sheet))
        elif t in (-4174, -4175):
            have = set(host.dropdowns(self.sheet))
            boxes = [v["box"] for v in host.validations(self.sheet)]
        else:
            have, boxes = set(), [(x["r1"], x["c1"], x["r2"], x["c2"])
                                  for x in host.cond_rules(self.sheet)]
        if t != -4144:
            have |= {(r, c) for r, c in self.cells_iter() if any(
                b[0] <= r <= b[2] and b[1] <= c <= b[3] for b in boxes)}
        cells = [rc for rc in self.cells_iter() if rc in have]
        if not cells:
            raise VbaError(1004, "No cells were found.")
        return Range(self.app, self.sheet, _boxes(cells))

    def m_printout(self, *a, **kw):
        return True

    def p_dependents(self):
        from ..refs import parse_cell_refs
        mine, hits = set(self.cells_iter()), []
        for r, c, f in self.host.formulas(self.sheet):
            if mine & set(parse_cell_refs(f)):
                hits.append((r, c))
        if hits:
            return Range(self.app, self.sheet, _boxes(hits))
        raise VbaError(1004, "No cells were found.")

    p_directdependents = p_dependents

    def m_calculaterowmajororder(self):
        return self.m_calculate()


def _merge_spans(boxes):
    """Whole rows (or columns), each once, neighbours joined."""
    if len(boxes) == 1:
        return boxes
    rows = boxes[0][1] == 0 and boxes[0][3] == MAXCOL - 1
    i, j = (0, 2) if rows else (1, 3)
    out = []
    for b in sorted(boxes, key=lambda x: x[i]):
        if out and b[i] <= out[-1][j] + 1:
            out[-1][j] = max(out[-1][j], b[j])
        else:
            out.append(list(b))
    return [tuple(b) for b in out]


def _runs(a, b, gone):
    """The stretches of a … b left once *gone* is taken out."""
    out, start = [], None
    for i in range(a, b + 1):
        if i in gone:
            if start is not None:
                out.append((start, i - 1))
                start = None
        elif start is None:
            start = i
    if start is not None:
        out.append((start, b))
    return out


def _boxes(cells):
    """Cells as few rectangles: runs down a column, then side by side
    ones of the same height joined."""
    cols = {}
    for r, c in cells:
        cols.setdefault(c, []).append(r)
    open_, out = {}, []
    for c in sorted(cols):
        rows, now = sorted(set(cols[c])), {}
        start = prev = rows[0]
        runs = []
        for r in rows[1:]:
            if r != prev + 1:
                runs.append((start, prev))
                start = r
            prev = r
        runs.append((start, prev))
        for run in runs:
            box = open_.get(run)
            if box is not None and box[3] == c - 1:
                box[3] = c
            else:
                box = [run[0], c, run[1], c]
                out.append(box)
            now[run] = box
        open_ = now
    return sorted(tuple(b) for b in out)


class _Lines(Range):
    """Range.Rows / Range.Columns: the same cells, counted and indexed
    by row or by column."""

    def __init__(self, app, sheet, areas, axis):
        super().__init__(app, sheet, areas)
        self.axis = axis

    def p_count(self):
        r1, c1, r2, c2 = self.box
        return r2 - r1 + 1 if self.axis == "rows" else c2 - c1 + 1

    def default_get(self, args=()):
        if not args:
            return self
        r1, c1, r2, c2 = self.box
        a = default_value(args[0])
        if isinstance(a, str):
            sub = self.app.make_range(self.sheet, a if ":" in a else
                                      f"{a}:{a}")
            return sub
        i = to_long(a) - 1
        if self.axis == "rows":
            return Range(self.app, self.sheet, [(r1 + i, c1, r1 + i, c2)])
        return Range(self.app, self.sheet, [(r1, c1 + i, r2, c1 + i)])

    def m_item(self, rowindex, columnindex=MISSING):
        return self.default_get([rowindex])

    def iterate(self):
        r1, c1, r2, c2 = self.clipped()
        if self.axis == "rows":
            return [Range(self.app, self.sheet, [(r, self.box[1], r,
                                                  self.box[3])])
                    for r in range(r1, r2 + 1)]
        return [Range(self.app, self.sheet, [(self.box[0], c, self.box[2],
                                              c)])
                for c in range(c1, c2 + 1)]


class _Areas(VbaObject):
    def __init__(self, items):
        self.items = items

    def p_count(self):
        return len(self.items)

    def default_get(self, args=()):
        return self.items[to_long(args[0]) - 1]

    m_item = lambda self, i: self.default_get([i])  # noqa: E731

    def iterate(self):
        return list(self.items)


class Font(VbaObject):
    IGNORED_SETS = frozenset({
        "strikethrough", "superscript", "subscript", "outlinefont",
        "shadow", "themecolor", "tintandshade", "themefont",
        "background"})

    def __init__(self, rng):
        self.rng = rng

    def _f(self):
        return self.rng._fmt()

    def p_bold(self):
        return bool(self._f().get("bold"))

    def s_bold(self, v):
        self.rng.set_format(bold=to_bool(v))

    def p_italic(self):
        return bool(self._f().get("italic"))

    def s_italic(self, v):
        self.rng.set_format(italic=to_bool(v))

    def p_underline(self):
        return 2 if self._f().get("underline") else -4142

    def s_underline(self, v):
        v = default_value(v)
        on = to_bool(v) if isinstance(v, bool) else to_long(v) not in (
            -4142, 0)
        self.rng.set_format(underline=on)

    def p_size(self):
        return self._f().get("font_size") or 11

    def s_size(self, v):
        self.rng.set_format(font_size=to_double(v))

    def p_name(self):
        return self._f().get("font_family") or "Calibri"

    def s_name(self, v):
        self.rng.set_format(font_family=to_str(v))

    def p_color(self):
        return hex_to_color(self._f().get("font_color"), 0)

    def s_color(self, v):
        self.rng.set_format(font_color=color_to_hex(v))

    def p_colorindex(self):
        h = (self._f().get("font_color") or "").lstrip("#").upper()
        return PALETTE.index(h) + 1 if h in PALETTE else 1

    def s_fontstyle(self, v):
        t = to_str(v).lower()
        self.rng.set_format(bold="bold" in t, italic="italic" in t)

    def p_fontstyle(self):
        return " ".join(n for n, on in (("Bold", self.p_bold()),
                                        ("Italic", self.p_italic()))
                        if on) or "Regular"

    def p_strikethrough(self):
        return False

    p_superscript = p_subscript = p_strikethrough

    def s_colorindex(self, v):
        i = to_long(v)
        if 1 <= i <= 56:
            self.rng.set_format(font_color="#" + PALETTE[i - 1])
        else:
            self.rng.set_format(font_color=None)

    def p_parent(self):
        return self.rng


class Interior(VbaObject):
    IGNORED_SETS = frozenset({
        "patterncolorindex", "themecolor", "tintandshade",
        "patterntintandshade", "patterncolor", "patternthemecolor",
        "gradient"})

    def __init__(self, rng):
        self.rng = rng

    def p_color(self):
        return hex_to_color(self.rng._fmt().get("bg"), 0xFFFFFF)

    def s_color(self, v):
        n = to_long(v)
        self.rng.set_format(bg=None if n in (-4142, 0xFFFFFF + 1)
                            else color_to_hex(n))

    def p_colorindex(self):
        bg = self.rng._fmt().get("bg")
        if not bg:
            return -4142
        h = bg.lstrip("#").upper()
        return PALETTE.index(h) + 1 if h in PALETTE else 1

    def s_colorindex(self, v):
        i = to_long(v)
        if 1 <= i <= 56:
            self.rng.set_format(bg="#" + PALETTE[i - 1])
        else:
            self.rng.set_format(bg=None)

    def p_pattern(self):
        return 1 if self.rng._fmt().get("bg") else -4142

    def s_pattern(self, v):
        if to_long(v) in (-4142, 0):            # xlNone: no fill
            self.rng.set_format(bg=None)


class Borders(VbaObject):
    """Borders(xlEdgeBottom).LineStyle = xlContinuous and friends."""

    _SIDES = {7: ("left",), 8: ("top",), 9: ("bottom",), 10: ("right",),
              11: ("right",), 12: ("bottom",),
              None: ("left", "top", "bottom", "right")}

    def __init__(self, rng, index=None):
        self.rng = rng
        self.index = index

    def default_get(self, args=()):
        return Borders(self.rng, to_long(args[0]) if args else None)

    m_item = lambda self, i: self.default_get([i])  # noqa: E731

    _LINE_IN = {1: 1, -4115: 2, -4118: 3, 4: 4, 5: 5, -4119: 1, 13: 4}
    _LINE_OUT = {1: 1, 2: -4115, 3: -4118, 4: 4, 5: 5}
    _WEIGHT_IN = {2: "thin", 1: "thin", -4138: "medium", 4: "thick"}
    _WEIGHT_OUT = {"thin": 2, "medium": -4138, "thick": 4}

    def _sides(self):
        return self._SIDES.get(self.index) or ()

    def _current(self):
        sides = self._sides()
        return (self._target()._fmt().get("b_" + sides[0]) or {}) if sides \
            else {}

    def _apply(self, **change):
        """Change one aspect of each side's border, keeping the rest:
        .Weight after .Color must not lose the colour."""
        fmt = self._target()._fmt()
        for side in self._sides():
            if change.get("style", "") is None:
                self._draw({"sides": (side,), "style": None})
                continue
            cur = fmt.get("b_" + side) or {}
            new = {"style": cur.get("style") or "thin",
                   "color": cur.get("color"), "line": cur.get("line", 1)}
            new.update(change)
            self._draw({"sides": (side,), **new})

    def _target(self):
        """The cells the border is on: an edge is the outer row or
        column only, xlInside… all but the last."""
        return Range(self.rng.app, self.rng.sheet,
                     [b for b in map(self._part, self.rng.areas)
                      if b[0] <= b[2] and b[1] <= b[3]] or
                     [self.rng.box])

    def _part(self, a):
        r1, c1, r2, c2 = a
        return {7: (r1, c1, r2, c1), 8: (r1, c1, r1, c2),
                9: (r2, c1, r2, c2), 10: (r1, c2, r2, c2),
                11: (r1, c1, r2, c2 - 1), 12: (r1, c1, r2 - 1, c2)}.get(
                    self.index, a)

    def _draw(self, borders):
        if self.index == 11 and self.rng.box[1] == self.rng.box[3] or \
                self.index == 12 and self.rng.box[0] == self.rng.box[2]:
            return                       # one column / row: no inside
        self._target().set_format(borders=borders)

    def s_linestyle(self, v):
        n = to_long(v)
        if n in (-4142, 0):
            self._apply(style=None)
        else:
            self._apply(line=self._LINE_IN.get(n, 1))

    def s_weight(self, v):
        self._apply(style=self._WEIGHT_IN.get(to_long(v), "thin"))

    def s_color(self, v):
        self._apply(color=color_to_hex(v))

    def s_colorindex(self, v):
        i = to_long(v)
        if 1 <= i <= 56:
            self._apply(color="#" + PALETTE[i - 1])
        elif i == -4142:
            self._apply(style=None)

    IGNORED_SETS = frozenset({"themecolor", "tintandshade"})

    def p_linestyle(self):
        cur = self._current()
        return self._LINE_OUT.get(cur.get("line", 1), 1) if cur else -4142

    def p_weight(self):
        return self._WEIGHT_OUT.get(self._current().get("style"), 2)

    def p_color(self):
        return hex_to_color(self._current().get("color"), 0)

    def p_count(self):
        return 6

    def s_value(self, v):
        self.s_linestyle(v)
