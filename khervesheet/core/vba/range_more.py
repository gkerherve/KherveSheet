"""The rest of Excel's Range: hiding, merging, sizes, notes, hyperlinks,
the filter, data validation, conditional formats, Text to Columns,
Advanced Filter — see :class:`host_store.HostStore` for what is behind.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import copy
import re

from .objects import VbaObject
from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaError,
                     default_value, parse_number, to_bool, to_double,
                     to_long, to_str)

_PT_PER_CHAR, _PT_PAD = 5.25, 3.75        # Excel's Calibri 11 column width
_VALIGN = {-4160: "top", -4108: "center", -4107: "bottom", -4130: "center",
           -4117: "center"}
_VALIGN_BACK = {"top": -4160, "center": -4108, "bottom": -4107}

#: Built-in cell styles: what they set.
_STYLES = {
    "normal": None,
    "good": {"bg": "#C6EFCE", "font_color": "#006100"},
    "bad": {"bg": "#FFC7CE", "font_color": "#9C0006"},
    "neutral": {"bg": "#FFEB9C", "font_color": "#9C5700"},
    "input": {"bg": "#FFCC99", "font_color": "#3F3F76"},
    "calculation": {"bg": "#F2F2F2", "font_color": "#FA7D00",
                    "bold": True},
    "note": {"bg": "#FFFFCC"},
    "title": {"font_size": 18.0},
    "total": {"bold": True},
    "heading 1": {"bold": True, "font_size": 15.0},
    "heading 2": {"bold": True, "font_size": 13.0},
    "heading 3": {"bold": True}, "heading 4": {"bold": True},
    "percent": {"excel_number_format": "0%"},
    "comma": {"excel_number_format": "#,##0.00"},
    "comma [0]": {"excel_number_format": "#,##0"},
    "currency": {"excel_number_format": "$#,##0.00"},
    "currency [0]": {"excel_number_format": "$#,##0"},
}


class RangeMore:
    # ── hidden rows and columns ──────────────────────────────────────
    def _line_axis(self):
        """("rows", first, last) or ("cols", …) this range stands for."""
        r1, c1, r2, c2 = self.box
        if getattr(self, "axis", None) == "columns" or \
                r1 == 0 and r2 >= 1048575:
            return "cols", c1, c2
        return "rows", r1, r2

    def p_hidden(self):
        axis, a, b = self._line_axis()
        h = set(self.host.hidden(self.sheet, axis))
        if axis == "rows":
            h |= self.host.filtered_rows(self.sheet)
        b = min(b, a + 100000)
        return all(i in h for i in range(a, b + 1))

    def s_hidden(self, v, *_):
        on = to_bool(v)
        axis, _a, _b = self._line_axis()
        limit = max(self.host.used_extent(self.sheet)) + 1000
        idx = []
        for area in self.areas:
            a, b = (area[1], area[3]) if axis == "cols" else \
                (area[0], area[2])
            idx += range(a, min(b, max(limit, a)) + 1)
        if not on:
            shown = set(self.host.hidden(self.sheet, axis))
            idx = [i for i in idx if i in shown]
        if idx:
            self.host.set_hidden(self.sheet, axis, idx, on)

    # ── merged cells ─────────────────────────────────────────────────
    def _merge_box(self):
        r, c = self.box[0], self.box[1]
        for b in self.host.merged(self.sheet):
            if b[0] <= r <= b[2] and b[1] <= c <= b[3]:
                return tuple(b)
        return None

    def p_mergecells(self):
        b = self._merge_box()
        if b is None:
            return False
        r1, c1, r2, c2 = self.box
        return b[0] <= r1 and b[1] <= c1 and b[2] >= r2 and b[3] >= c2

    def p_mergearea(self):
        b = self._merge_box()
        return self._sub(*b) if b else self

    # ── size and place, in points ────────────────────────────────────
    def _span(self, axis, upto):
        if axis == "cols":
            n = min(upto, 2000)
            extra = (upto - n) * (8.43 * _PT_PER_CHAR + _PT_PAD)
            return extra + sum(
                self.host.column_width(self.sheet, c) * _PT_PER_CHAR
                + _PT_PAD for c in range(n))
        n = min(upto, 5000)
        return (upto - n) * 15.0 + sum(self.host.row_height(self.sheet, r)
                                       for r in range(n))

    def p_left(self):
        return round(self._span("cols", self.box[1]), 2)

    def p_top(self):
        return round(self._span("rows", self.box[0]), 2)

    def p_width(self):
        return round(self._span("cols", self.box[3] + 1), 2) - self.p_left()

    def p_height(self):
        return round(self._span("rows", self.box[2] + 1), 2) - self.p_top()

    def m_autofit(self):
        axis, a, b = self._line_axis()
        for area in self.areas:
            a, b = (area[1], area[3]) if axis == "cols" else \
                (area[0], area[2])
            self.host.autofit(self.sheet, axis, a, b)
        return True

    # ── neighbours ───────────────────────────────────────────────────
    def p_next(self):
        r, c = self.box[0], self.box[1]
        return self._sub(r, c + 1, r, c + 1)

    def p_previous(self):
        r, c = self.box[0], self.box[1]
        if c == 0:
            raise VbaError(1004)
        return self._sub(r, c - 1, r, c - 1)

    def p_directprecedents(self):
        from ..refs import parse_cell_refs
        areas = []
        for r, c in self.cells_iter():
            f = self._formula_text(r, c)
            if f.startswith("="):
                areas += [(rr, cc, rr, cc) for rr, cc in
                          sorted(parse_cell_refs(f))]
        if not areas:
            raise VbaError(1004, "No cells were found.")
        return type(self.p_cells())(self.app, self.sheet, areas)

    p_precedents = p_directprecedents

    # ── look ─────────────────────────────────────────────────────────
    def p_verticalalignment(self):
        return _VALIGN_BACK.get(self._fmt().get("valign"), -4107)

    def s_verticalalignment(self, v, *_):
        self.set_format(valign=_VALIGN.get(to_long(v), "bottom"))

    def p_orientation(self):
        rot = self._fmt().get("rotation")
        return -4166 if rot == 255 else rot or -4128

    def s_orientation(self, v, *_):
        n = to_long(v)
        self.set_format(rotation={-4128: None, -4171: 90, -4170: -90,
                                  -4166: 255}.get(n, n or None))

    def p_indentlevel(self):
        return self._fmt().get("indent") or 0

    def s_indentlevel(self, v, *_):
        self.set_format(indent=to_long(v) or None)

    def p_displayformat(self):
        return self

    def p_style(self):
        return getattr(self.app, "_styles_set", {}).get(
            (self.sheet, self.box[0], self.box[1]), "Normal")

    def s_style(self, v, *_):
        name = to_str(v)
        props = _STYLES.get(name.lower(), {})
        if props is None:
            self.m_clearformats()
        elif props:
            self.set_format(**props)
        kept = self.app.__dict__.setdefault("_styles_set", {})
        for r, c in self.cells_iter():
            kept[(self.sheet, r, c)] = name

    def m_borderaround(self, linestyle=MISSING, weight=MISSING,
                       colorindex=MISSING, color=MISSING, themecolor=MISSING):
        for side in (7, 8, 9, 10):
            b = self.p_borders(side)
            b.s_linestyle(1 if linestyle is MISSING else linestyle)
            if weight is not MISSING:
                b.s_weight(weight)
            if color is not MISSING:
                b.s_color(color)
            elif colorindex is not MISSING:
                b.s_colorindex(colorindex)
        return True

    def p_characters(self, start=MISSING, length=MISSING):
        return Characters(self, start, length)

    def p_locked(self):
        return True

    def p_hasarray(self):
        return False

    def p_prefixcharacter(self):
        return ""

    def p_errors(self, index=MISSING):
        from .excel import _Sink
        return _Sink("Errors")

    def m_group(self, *a, **kw):
        return True

    m_ungroup = m_clearoutline = m_speak = m_checkspelling = m_group

    # ── notes ────────────────────────────────────────────────────────
    def m_addcomment(self, text=MISSING):
        r, c = self.box[0], self.box[1]
        if (r, c) in self.host.notes(self.sheet):
            raise VbaError(1004)
        self.host.set_note(self.sheet, r, c, "" if text is MISSING
                           else to_str(text))
        return Comment(self)

    m_addcommentthreaded = m_addcomment

    def p_comment(self):
        r, c = self.box[0], self.box[1]
        return Comment(self._sub(r, c, r, c)) \
            if (r, c) in self.host.notes(self.sheet) else NOTHING

    p_commentthreaded = p_comment

    def m_notetext(self, text=MISSING, start=MISSING, length=MISSING):
        r, c = self.box[0], self.box[1]
        if text is not MISSING:
            self.host.set_note(self.sheet, r, c, to_str(text))
        return self.host.notes(self.sheet).get((r, c), "")

    def m_clearcomments(self):
        inside = set(self.host.notes(self.sheet)) & set(self.cells_iter())
        for r, c in sorted(inside):
            self.host.set_note(self.sheet, r, c, None)
        return True

    m_clearnotes = m_clearcomments

    # ── hyperlinks ───────────────────────────────────────────────────
    def p_hyperlinks(self, index=MISSING):
        h = Hyperlinks(self.app, self.sheet, self)
        return h if index is MISSING else h.m_item(index)

    def m_clearhyperlinks(self):
        return self.p_hyperlinks().m_delete()

    # ── names ────────────────────────────────────────────────────────
    def refers_to(self):
        from ..refs import quote_sheet_name
        from .excel_range import address_of
        return "=" + ",".join(f"{quote_sheet_name(self.sheet)}!"
                              f"{address_of(*a)}" for a in self.areas)

    def p_name(self):
        from .excel_names import Name
        want = self.refers_to().lower()
        for name, ref in self.host.names().values():
            if ref.lower() == want:
                return Name(self.app, name)
        raise VbaError(1004)

    def s_name(self, v, *_):
        self.app.workbook.p_names().m_add(to_str(v), self)

    # ── the filter ───────────────────────────────────────────────────
    def m_autofilter(self, field=MISSING, criteria1=MISSING, operator=1,
                     criteria2=MISSING, visibledropdown=MISSING,
                     subfield=MISSING):
        host, sheet = self.host, self.sheet
        state = copy.deepcopy(host.filter(sheet))
        if field is MISSING:
            if state:
                host.set_filter(sheet, None)
                return True
        if not state:
            rng = self if self.p_count() > 1 else self.p_currentregion()
            r1, c1, r2, c2 = rng.clipped()
            nr, _nc = host.used_extent(sheet)
            state = {"r1": r1, "c1": c1, "r2": min(r2, max(nr - 1, r1)),
                     "c2": c2, "hidden": {}}
        if field is not MISSING:
            col = state["c1"] + to_long(field) - 1
            if not state["c1"] <= col <= state["c2"]:
                raise VbaError(1004, "AutoFilter method of Range class "
                                     "failed")
            state["hidden"].pop(str(col), None)
            if criteria1 is not MISSING:
                op = to_long(operator) if operator is not MISSING else 1
                gone = _filter_out(host, sheet, state, col, criteria1, op,
                                   criteria2)
                if gone:
                    state["hidden"][str(col)] = gone
        host.set_filter(sheet, state)
        return True

    def m_advancedfilter(self, action, criteriarange=MISSING,
                         copytorange=MISSING, unique=False):
        host = self.host
        r1, c1, r2, c2 = self.clipped()
        keep, seen = [], set()
        tests = _criteria_rows(criteriarange, host, self) \
            if criteriarange is not MISSING else None
        uniq = unique is not MISSING and to_bool(unique)
        for r in range(r1 + 1, r2 + 1):
            if tests is not None and not any(
                    all(t(r) for t in row) for row in tests):
                continue
            key = tuple(host.text(self.sheet, r, c)
                        for c in range(c1, c2 + 1))
            if uniq and key in seen:
                continue
            seen.add(key)
            keep.append(r)
        if to_long(action) == 2:                         # xlFilterCopy
            if copytorange is MISSING:
                raise VbaError(1004)
            dr, dc = copytorange.box[0], copytorange.box[1]
            writes = [(dr + i, dc + c - c1, _value_source(host, self.sheet,
                                                          r, c))
                      for i, r in enumerate([r1] + keep)
                      for c in range(c1, c2 + 1)]
            host.set_sources(copytorange.sheet, writes)
        else:
            gone = set(range(r1 + 1, r2 + 1)) - set(keep)
            host.set_hidden(self.sheet, "rows", range(r1 + 1, r2 + 1),
                            False)
            if gone:
                host.set_hidden(self.sheet, "rows", sorted(gone), True)
        return True

    # ── validation, conditional formats ──────────────────────────────
    def p_validation(self):
        return Validation(self)

    def p_formatconditions(self, index=MISSING):
        from .excel_cond import FormatConditions
        f = FormatConditions(self)
        return f if index is MISSING else f.m_item(index)

    # ── data tools ───────────────────────────────────────────────────
    def m_texttocolumns(self, destination=MISSING, datatype=1,
                        textqualifier=1, consecutivedelimiter=False,
                        tab=False, semicolon=False, comma=False, space=False,
                        other=False, otherchar=MISSING, fieldinfo=MISSING,
                        *rest, **kw):
        def on(x):
            return x is not MISSING and to_bool(x)
        seps = "".join(ch for flag, ch in (
            (tab, "\t"), (semicolon, ";"), (comma, ","), (space, " "))
            if on(flag))
        if on(other) and otherchar is not MISSING:
            seps += to_str(otherchar)[:1]
        fixed = datatype is not MISSING and to_long(datatype) == 2
        starts = []
        if fixed and isinstance(fieldinfo, VbaArray):
            starts = [to_long(x.data[0]) if isinstance(x, VbaArray) else
                      to_long(x) for x in fieldinfo.data]
        dest = self if destination is MISSING else destination
        r1, c1, r2, _c2 = self.clipped()
        quote = {1: '"', 2: "'"}.get(
            to_long(textqualifier) if textqualifier is not MISSING else 1)
        writes = []
        for i, r in enumerate(range(r1, r2 + 1)):
            text = self.host.text(self.sheet, r, c1) or ""
            if fixed:
                parts = [text[a:b].strip() for a, b in
                         zip(starts, starts[1:] + [None])] or [text]
            else:
                parts = split_fields(text, seps, quote,
                                     on(consecutivedelimiter))
            writes += [(dest.box[0] + i, dest.box[1] + k, p)
                       for k, p in enumerate(parts)]
        self.host.set_sources(dest.sheet, writes)
        return True

    def m_copyfromrecordset(self, *a, **kw):
        raise VbaError(1004, "Database recordsets (ADO) are not available "
                             "in kSheet")

    def m_exportasfixedformat(self, type, filename=MISSING, *a, **kw):
        return self.p_worksheet().m_exportasfixedformat(type, filename)


def split_fields(text, seps, quote='"', merge=False):
    """One line cut at any of *seps*, minding text in quotes."""
    if not seps:
        return [text]
    out, cur, i, quoted = [], "", 0, False
    while i < len(text):
        ch = text[i]
        if quote and ch == quote and (quoted or not cur):
            if quoted and text[i + 1:i + 2] == quote:
                cur += quote
                i += 1
            else:
                quoted = not quoted
        elif ch in seps and not quoted:
            if not (merge and not cur and out):
                out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


def _value_source(host, sheet, r, c):
    from .excel_range import cell_to_vba, vba_to_source
    src = host.source(sheet, r, c) or ""
    return vba_to_source(cell_to_vba(host.value(sheet, r, c))) \
        if src.startswith("=") else src


# ── criteria (AutoFilter, AdvancedFilter) ────────────────────────────
def criterion(text):
    """">=5", "<>x", "ab*" → a test of (value, text)."""
    m = re.match(r"(<=|>=|<>|=|<|>)?(.*)\Z", text, re.S)
    op, want = m.group(1) or "=", m.group(2)
    n = parse_number(want) if want.strip() else None
    if want and n is None and re.search(r"\d[/:-]\d", want):
        from .values import to_date
        try:
            n = to_double(to_date(want))
        except VbaError:
            n = None
    if op in ("=", "<>"):
        from .excel import _find_pattern
        rx = _find_pattern(want, True, False)

        def same(v, t):
            if n is not None and isinstance(v, (int, float)):
                return float(v) == n
            return bool(rx.fullmatch(t or ""))
        return same if op == "=" else lambda v, t: not same(v, t)
    cmp = {"<": lambda a, b: a < b, ">": lambda a, b: a > b,
           "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b}[op]

    def test(v, t):
        if n is not None:
            return isinstance(v, (int, float)) and \
                not isinstance(v, bool) and cmp(float(v), n)
        return isinstance(v, str) and v != "" and cmp(v.lower(),
                                                      want.lower())
    return test


def _filter_out(host, sheet, state, col, crit1, op, crit2):
    """The texts of column *col* that the criteria leave out."""
    from ..tables import BLANK
    cells = []
    for r in range(state["r1"] + 1, state["r2"] + 1):
        cells.append((host.value(sheet, r, col),
                      host.text(sheet, r, col) or ""))
    c1 = crit1 if isinstance(crit1, VbaArray) else default_value(crit1)
    if op in (3, 4, 5, 6):                    # top / bottom items, percent
        nums = sorted(float(v) for v, _t in cells
                      if isinstance(v, (int, float)))
        k = to_long(c1)
        if op in (5, 6):
            k = max(1, int(len(nums) * k / 100))
        k = min(max(k, 1), len(nums) or 1)
        pick = set(nums[-k:] if op in (3, 5) else nums[:k])

        def ok(v, t):
            return isinstance(v, (int, float)) and float(v) in pick
    elif op == 7 or isinstance(c1, VbaArray):               # xlFilterValues
        items = c1.data if isinstance(c1, VbaArray) else [c1]
        tests = [criterion(to_str(x)) for x in items]

        def ok(v, t):
            return any(f(v, t) for f in tests)
    elif op in (8, 9, 10, 11):
        raise VbaError(1004, "Filtering by colour, icon or date group is "
                             "not supported in kSheet")
    else:
        a = criterion(to_str(c1))
        b = criterion(to_str(crit2)) if crit2 is not MISSING else None

        def ok(v, t):
            if b is None:
                return a(v, t)
            return (a(v, t) or b(v, t)) if op == 2 else \
                (a(v, t) and b(v, t))
    out = []
    for v, t in cells:
        if not ok(v, t) and (t or BLANK) not in out:
            out.append(t or BLANK)
    return out


def _criteria_rows(crit, host, data):
    """An Advanced Filter criteria range: rows of tests, OR between the
    rows, AND inside one."""
    r1, c1, r2, c2 = crit.clipped()
    d = data.clipped()
    heads = {(host.text(data.sheet, d[0], c) or "").lower(): c
             for c in range(d[1], d[3] + 1)}
    rows = []
    for r in range(r1 + 1, r2 + 1):
        row = []
        for c in range(c1, c2 + 1):
            text = host.text(crit.sheet, r, c) or ""
            col = heads.get((host.text(crit.sheet, r1, c) or "").lower())
            if not text or col is None:
                continue
            if text[0] not in "<>=":
                text += "*" if parse_number(text) is None else ""
            t = criterion(text)
            row.append(lambda rr, t=t, col=col: t(
                host.value(data.sheet, rr, col),
                host.text(data.sheet, rr, col) or ""))
        rows.append(row)
    return rows


# ── small objects ────────────────────────────────────────────────────
class Characters(VbaObject):
    """Part of a cell's text.  Formatting applies to a whole cell only."""

    IGNORED_SETS = frozenset({"phoneticcharacters"})

    def __init__(self, rng, start, length):
        self.rng = rng
        self.start = 1 if start is MISSING else to_long(start)
        self.length = None if length is MISSING else to_long(length)

    def _cut(self):
        t = to_str(self.rng._read(*self.rng.box[:2]))
        a = max(self.start - 1, 0)
        b = len(t) if self.length is None else a + self.length
        return t, a, b

    def p_text(self):
        t, a, b = self._cut()
        return t[a:b]

    p_caption = p_text

    def s_text(self, v):
        t, a, b = self._cut()
        self.rng.s_value(t[:a] + to_str(v) + t[b:])

    s_caption = s_text

    def p_count(self):
        t, a, b = self._cut()
        return len(t[a:b])

    def p_font(self):
        from .excel import _Sink
        t, a, b = self._cut()
        return self.rng.p_font() if a == 0 and b >= len(t) \
            else _Sink("Font")


class Comment(VbaObject):
    IGNORED_SETS = frozenset({"visible"})

    def __init__(self, rng):
        self.rng = rng

    @property
    def _key(self):
        return self.rng.box[0], self.rng.box[1]

    def m_text(self, text=MISSING, start=MISSING, overwrite=MISSING):
        host, sheet = self.rng.host, self.rng.sheet
        old = host.notes(sheet).get(self._key, "")
        if text is not MISSING:
            new = to_str(text)
            if start is not MISSING:
                i = to_long(start) - 1
                over = overwrite is MISSING or to_bool(overwrite)
                new = old[:i] + new + ("" if over else old[i:])
            host.set_note(sheet, *self._key, new)
            return new
        return old

    def default_get(self, args=()):
        return self.m_text()

    def m_delete(self):
        self.rng.host.set_note(self.rng.sheet, *self._key, None)
        return True

    def p_author(self):
        return self.rng.app.p_username()

    def p_visible(self):
        return False

    def p_parent(self):
        return self.rng

    def p_shape(self):
        from .excel import _Loose
        return _Loose("Shape")

    def _step(self, d):
        keys = sorted(self.rng.host.notes(self.rng.sheet))
        i = keys.index(self._key) + d
        if not 0 <= i < len(keys):
            return NOTHING
        r, c = keys[i]
        return Comment(self.rng._sub(r, c, r, c))

    def m_next(self):
        return self._step(1)

    def m_previous(self):
        return self._step(-1)


class ItemList(VbaObject):
    """A 1-based collection over ``self.items()``."""

    def items(self):
        raise NotImplementedError

    def p_count(self):
        return len(self.items())

    def m_item(self, index):
        items = self.items()
        index = default_value(index)
        if isinstance(index, str):
            for it in items:
                if self.key_of(it).lower() == index.lower():
                    return it
            raise VbaError(1004 if not items else 9)
        i = to_long(index)
        if not 1 <= i <= len(items):
            raise VbaError(1004 if not items else 9)
        return items[i - 1]

    def key_of(self, item):
        return to_str(item.get_member("name"))

    def default_get(self, args=()):
        return self.m_item(args[0]) if args else self

    def iterate(self):
        return list(self.items())


class Comments(ItemList):
    def __init__(self, app, sheet):
        self.app, self.sheet = app, sheet

    def items(self):
        ws = self.app.sheet_object(self.sheet)
        return [Comment(ws.p_cells(r + 1, c + 1))
                for r, c in sorted(self.app.host.notes(self.sheet))]


class Hyperlinks(ItemList):
    def __init__(self, app, sheet, rng=None):
        self.app, self.sheet, self.rng = app, sheet, rng

    def items(self):
        keys = sorted(self.app.host.links(self.sheet))
        if self.rng is not None:
            keys = [k for k in keys if any(
                a[0] <= k[0] <= a[2] and a[1] <= k[1] <= a[3]
                for a in self.rng.areas)]
        ws = self.app.sheet_object(self.sheet)
        return [Hyperlink(ws.p_cells(r + 1, c + 1)) for r, c in keys]

    def m_add(self, anchor, address, subaddress=MISSING, screentip=MISSING,
              texttodisplay=MISSING):
        from .excel_range import Range
        if not isinstance(anchor, Range):
            raise VbaError(1004, "A link on a shape is not supported in "
                                 "kSheet")
        url = to_str(address)
        if subaddress is not MISSING and to_str(subaddress):
            url += "#" + to_str(subaddress)
        r, c = anchor.box[0], anchor.box[1]
        host = self.app.host
        if texttodisplay is not MISSING:
            host.set_sources(anchor.sheet, [(r, c, to_str(texttodisplay))])
        elif not host.source(anchor.sheet, r, c):
            host.set_sources(anchor.sheet, [(r, c, url.lstrip("#"))])
        host.set_link(anchor.sheet, r, c, url)
        return Hyperlink(anchor)

    def m_delete(self):
        for h in self.items():
            h.m_delete()
        return True


class Hyperlink(VbaObject):
    IGNORED_SETS = frozenset({"screentip", "emailsubject"})

    def __init__(self, rng):
        self.rng = rng

    def _url(self):
        return self.rng.host.links(self.rng.sheet).get(
            (self.rng.box[0], self.rng.box[1]), "")

    def _put(self, url):
        self.rng.host.set_link(self.rng.sheet, self.rng.box[0],
                               self.rng.box[1], url)

    def p_address(self):
        return self._url().partition("#")[0]

    def s_address(self, v):
        self._put(to_str(v))

    def p_subaddress(self):
        return self._url().partition("#")[2]

    def s_subaddress(self, v):
        self._put(self.p_address() + "#" + to_str(v))

    def p_texttodisplay(self):
        return self.rng.p_text()

    def s_texttodisplay(self, v):
        self.rng.s_value(to_str(v))

    p_name = p_texttodisplay

    def p_range(self):
        return self.rng

    p_parent = p_range

    def p_type(self):
        return 0

    def m_delete(self):
        self._put(None)
        return True

    def m_follow(self, *a, **kw):
        app = self.rng.app
        return app.follow(self.p_address(), self.p_subaddress())


class Validation(VbaObject):
    """Data validation.  A list becomes the cell's dropdown; the other
    kinds are kept for the macro but not enforced."""

    IGNORED_SETS = frozenset({
        "ignoreblank", "incelldropdown", "inputtitle", "errortitle",
        "inputmessage", "errormessage", "showinput", "showerror",
        "imemode"})

    def __init__(self, rng):
        self.rng = rng

    def _rule(self):
        key = (self.rng.box[0], self.rng.box[1])
        for v in self.rng.host.validations(self.rng.sheet):
            b = v["box"]
            if b[0] <= key[0] <= b[2] and b[1] <= key[1] <= b[3]:
                return v
        items = self.rng.host.dropdowns(self.rng.sheet).get(key)
        if items is not None:
            return {"type": 3, "alert": 1, "operator": 1,
                    "formula1": ",".join(items), "formula2": ""}
        raise VbaError(1004)

    def m_add(self, type, alertstyle=1, operator=1, formula1="",
              formula2=""):
        kind = to_long(type)
        f1 = "" if formula1 is MISSING else to_str(formula1)
        host, sheet = self.rng.host, self.rng.sheet
        try:
            self._rule()
        except VbaError:
            pass
        else:
            raise VbaError(1004)          # Excel: .Delete it first
        if kind == 3:
            host.set_dropdown(sheet, list(self.rng.cells_iter()),
                              self._items(f1))
        for a in self.rng.areas:
            host.validations(sheet).append({
                "box": tuple(a), "type": kind, "formula1": f1,
                "alert": 1 if alertstyle is MISSING else to_long(alertstyle),
                "operator": 1 if operator is MISSING else to_long(operator),
                "formula2": "" if formula2 is MISSING else
                to_str(formula2)})
        return True

    def _items(self, f):
        if not f.startswith("="):
            return [x.strip() for x in f.split(",")]
        app = self.rng.app
        got = app.evaluate(f[1:], self.rng.sheet)
        from .excel_range import Range
        if isinstance(got, Range):
            texts = [got.host.text(got.sheet, r, c)
                     for r, c in got.cells_iter()]
        elif isinstance(got, VbaArray):
            texts = [to_str(x) for x in got.data if x is not EMPTY]
        else:
            texts = [to_str(got)]
        return [t for t in texts if t]

    def m_modify(self, type=MISSING, alertstyle=1, operator=1, formula1="",
                 formula2=""):
        kind = self._rule()["type"] if type is MISSING else type
        self.m_delete()
        return self.m_add(kind, alertstyle, operator, formula1, formula2)

    def m_delete(self):
        host, sheet = self.rng.host, self.rng.sheet
        here = [rc for rc in self.rng.cells_iter()
                if rc in host.dropdowns(sheet)]
        if here:
            host.set_dropdown(sheet, here, None)
        v = host.validations(sheet)
        v[:] = [x for x in v if not any(
            x["box"][0] <= a[2] and x["box"][2] >= a[0] and
            x["box"][1] <= a[3] and x["box"][3] >= a[1]
            for a in self.rng.areas)]
        return True

    def p_type(self):
        return self._rule()["type"]

    def p_formula1(self):
        return self._rule()["formula1"]

    def p_formula2(self):
        return self._rule()["formula2"]

    def p_operator(self):
        return self._rule()["operator"]

    def p_alertstyle(self):
        return self._rule()["alert"]

    def p_value(self):
        try:
            rule = self._rule()
        except VbaError:
            return True
        return _valid(self.rng, rule)

    def p_incelldropdown(self):
        return self._rule()["type"] == 3


def _valid(rng, rule):
    """Does the cell's value meet *rule*?"""
    v = rng._read(*rng.box[:2])
    if v is EMPTY or rule["type"] == 0:
        return True
    if rule["type"] == 3:
        items = rng.host.dropdowns(rng.sheet).get(rng.box[:2]) or []
        return to_str(v).lower() in [i.lower() for i in items]

    def num(f):
        return to_double(rng.app.evaluate(f, rng.sheet) if f.startswith("=")
                         else f)
    if rule["type"] == 7:
        return to_bool(rng.app.evaluate(rule["formula1"], rng.sheet))
    if rule["type"] == 6:
        x = float(len(to_str(v)))
    elif isinstance(v, (int, float)):
        x = float(v)
    else:
        return False
    if rule["type"] == 1 and not x.is_integer():
        return False
    return compare(rule["operator"], x, num(rule["formula1"]),
                   lambda: num(rule["formula2"]))


def compare(op, x, a, b):
    """Excel's xlBetween … xlLessEqual (1 … 8); *b* is called if needed."""
    if op in (1, 2):
        inside = min(a, b()) <= x <= max(a, b())
        return inside if op == 1 else not inside
    return {3: x == a, 4: x != a, 5: x > a, 6: x < a, 7: x >= a,
            8: x <= a}.get(op, True)
