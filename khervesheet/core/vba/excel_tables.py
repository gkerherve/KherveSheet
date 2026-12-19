"""Excel tables for macros: Worksheet.ListObjects, ListObject,
ListColumns / ListColumn, ListRows / ListRow and Range.ListObject, over
the tables a :class:`Host` keeps (``core.tables.Table``).

Cells go through the host like every other macro write; the host's
``tables_changed`` then brings the column names, calculated columns and
structured-reference formulas up to date.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .. import tables as T
from .objects import VbaObject
from .values import (EMPTY, MISSING, NOTHING, VbaError, default_value,
                     to_bool, to_long, to_str)

XL_YES, XL_NO, XL_GUESS = 1, 2, 0
_FN_TO_XL = {v: k for k, v in T.XL_TOTALS.items()}


def _range(app, sheet, r1, c1, r2, c2):
    from .excel_range import Range
    return Range(app, sheet, [(r1, c1, r2, c2)])


def _overlap_error():
    return VbaError(1004, "A table cannot overlap a range that contains "
                          "a PivotTable report, query results, protected "
                          "cells or another table.")


def sheet_of(app, table) -> str:
    for name, t in app.host.all_tables():
        if t is table:
            return name
    raise VbaError(424, "The table no longer exists.")


def table_for_range(app, sheet, r, c):
    for t in app.host.tables(sheet):
        if t.contains(r, c):
            return ListObject(app, t)
    return NOTHING


# ── making, renaming and removing tables ─────────────────────────────
def create(app, sheet, r1, c1, r2, c2, has_headers=XL_GUESS, name=None,
           style=T.DEFAULT_STYLE):
    host = app.host
    sheet_tables = host.tables(sheet)
    if any(T.overlaps(t, r1, c1, r2, c2) for t in sheet_tables):
        raise _overlap_error()
    taken = [t.name for _n, t in host.all_tables()]
    if name is None:
        name = T.unique_name(taken)
    elif not T.valid_name(name) or name.lower() in {n.lower()
                                                     for n in taken}:
        raise VbaError(1004, "The name that you entered is not valid.")
    if has_headers == XL_GUESS:
        header = T.guess_header(lambda r, c: host.value(sheet, r, c),
                                r1, c1, r2, c2)
    else:
        header = has_headers == XL_YES
    if not header:                     # Excel inserts a header row above
        host.insert_cells(sheet, r1, c1, r1, c2, "down")
        r2 += 1
    t = T.Table(name, r1, c1, r2, c2, header=True, style=style or "")
    t.columns = T.unique_columns(host.text(sheet, r1, c)
                                 for c in range(c1, c2 + 1))
    host.set_sources(sheet, [(r1, c, t.columns[i])
                             for i, c in enumerate(range(c1, c2 + 1))
                             if host.text(sheet, r1, c) != t.columns[i]])
    sheet_tables.append(t)
    host.tables_changed(sheet)
    return ListObject(app, t)


def _all_formulas(host):
    for name in host.sheet_names():
        for r, c, f in host.formulas(name):
            yield name, r, c, f


def rename(app, t, new):
    host = app.host
    if new.lower() != t.name.lower() and (
            not T.valid_name(new) or any(o.name.lower() == new.lower()
                                         for _n, o in host.all_tables())):
        raise VbaError(1004, "The name that you entered is not valid.")
    old = t.name
    edits = {}
    for name, r, c, f in _all_formulas(host):
        g = T.rename_in_formula(f, old, new)
        if g != f:
            edits.setdefault(name, []).append((r, c, g))
    t.name = new
    for name, cells in edits.items():
        host.set_sources(name, cells)
    host.tables_changed(sheet_of(app, t))


def unlist(app, t, clear=False):
    """Convert to Range (*clear*: ListObject.Delete, cells cleared too):
    formulas naming the table get plain references, as in Excel."""
    host = app.host
    sheet = sheet_of(app, t)
    entry = (sheet, sheet, t)
    edits = {}
    for name, r, c, f in _all_formulas(host):
        here = sheet if name == sheet else name
        inside = here is sheet and t.contains(r, c)
        if inside and clear:
            continue
        if T.mentions(f, {t.name.lower()}) or (inside and "[" in f):
            g = T.expand(f, [entry], here, r, c)
            if g != f:
                edits.setdefault(name, []).append((r, c, g))
    host.tables(sheet).remove(t)
    for name, cells in edits.items():
        host.set_sources(name, cells)
    if clear:
        cells = [(r, c) for r in range(t.r1, t.r2 + 1)
                 for c in range(t.c1, t.c2 + 1)]
        host.set_sources(sheet, [(r, c, "") for r, c in cells
                                 if host.source(sheet, r, c)])
        host.clear_formats(sheet, cells)
    host.tables_changed(sheet, gone=[t.name])


# ── geometry ─────────────────────────────────────────────────────────
def _free(host, sheet, r1, c1, r2, c2):
    return not any(host.source(sheet, r, c) for r in range(r1, r2 + 1)
                   for c in range(c1, c2 + 1)) and \
        not any(T.overlaps(o, r1, c1, r2, c2) for o in host.tables(sheet))


def add_row(app, t, position=None, always_insert=False):
    """ListRows.Add: a blank data row at *position* (1-based; None: at
    the end).  Returns the new row's sheet row."""
    host = app.host
    sheet = sheet_of(app, t)
    n = t.row_count
    if position is None or position > n:
        at = t.body_r1 + n
        if position is not None and position > n + 1:
            raise VbaError(9)
    else:
        if position < 1:
            raise VbaError(9)
        at = t.body_r1 + position - 1
    below_free = _free(host, sheet, t.r2 + 1, t.c1, t.r2 + 1, t.c2)
    if at > t.body_r2 and not t.totals and below_free and \
            not always_insert:
        pass                            # the row below joins the table
    else:
        host.insert_cells(sheet, at, t.c1, at, t.c2, "down")
    t.r2 += 1
    fill = T.calculated_fill(t, lambda r, c: host.source(sheet, r, c), at)
    host.set_sources(sheet, [(r, c, s) for r, c, s in fill])
    host.tables_changed(sheet)
    return at


def delete_row(app, t, r):
    host = app.host
    sheet = sheet_of(app, t)
    host.delete_cells(sheet, r, t.c1, r, t.c2, "up")
    t.r2 -= 1
    host.tables_changed(sheet)


def add_column(app, t, position=None):
    host = app.host
    sheet = sheet_of(app, t)
    n = t.col_count
    at = t.c1 + (n if position is None else max(0, min(position - 1, n)))
    if at == t.c2 + 1 and _free(host, sheet, t.r1, at, t.r2, at):
        pass
    else:
        host.insert_cells(sheet, t.r1, at, t.r2, at, "right")
    k = at - t.c1
    t.columns[k:k] = [""]
    t.c2 += 1
    t.columns = T.unique_columns(t.columns)
    if t.header:
        host.set_sources(sheet, [(t.r1, at, t.columns[k])])
    host.tables_changed(sheet)
    return k


def delete_column(app, t, k):
    host = app.host
    sheet = sheet_of(app, t)
    if t.col_count == 1:
        unlist(app, t, clear=True)
        return
    c = t.c1 + k
    host.delete_cells(sheet, t.r1, c, t.r2, c, "left")
    del t.columns[k]
    t.c2 -= 1
    host.tables_changed(sheet)


def resize(app, t, rng):
    """ListObject.Resize: the header stays; a totals row moves to the
    new last row."""
    host = app.host
    sheet = sheet_of(app, t)
    r1, c1, r2, c2 = rng.box
    if t.totals:
        fns, labels = dict(t.totals_fn), dict(t.totals_label)
        show_totals(app, t, False)
        from .excel_range import Range
        resize(app, t, Range(app, rng.sheet, [(r1, c1, r2 - 1, c2)]))
        t.totals_fn, t.totals_label = fns, labels
        show_totals(app, t, True)
        return
    if rng.sheet != sheet or r1 != t.r1 or r2 < r1 + (1 if t.header
                                                        else 0):
        raise VbaError(1004, "The table's header row must stay where it "
                             "is and the table must keep a data row.")
    if any(o is not t and T.overlaps(o, r1, c1, r2, c2)
           for o in host.tables(sheet)):
        raise _overlap_error()
    old = {i + t.c1: n for i, n in enumerate(t.columns)}
    t.c1, t.c2, t.r2 = c1, c2, r2
    t.columns = T.unique_columns(old.get(c, host.text(sheet, r1, c)
                                         if t.header else "")
                                 for c in range(c1, c2 + 1))
    if t.header:
        host.set_sources(sheet, [(r1, c, t.columns[c - c1])
                                 for c in range(c1, c2 + 1)
                                 if host.text(sheet, r1, c) !=
                                 t.columns[c - c1]])
    host.tables_changed(sheet)


def show_totals(app, t, on):
    host = app.host
    sheet = sheet_of(app, t)
    if on == t.totals:
        return
    if on:
        r = t.r2 + 1
        if not _free(host, sheet, r, t.c1, r, t.c2):
            host.insert_cells(sheet, r, t.c1, r, t.c2, "down")
        t.totals = True
        t.r2 = r
        if not t.totals_fn and not t.totals_label:
            t.totals_label[t.columns[0].lower()] = "Total"
            if t.col_count > 1:
                t.totals_fn[t.columns[-1].lower()] = "sum"
        write_totals(app, t)
    else:
        host.set_sources(sheet, [(t.r2, c, "")
                                 for c in range(t.c1, t.c2 + 1)
                                 if host.source(sheet, t.r2, c)])
        t.totals = False
        t.r2 -= 1
    host.tables_changed(sheet)


def write_totals(app, t):
    if not t.totals:
        return
    host = app.host
    sheet = sheet_of(app, t)
    cells = []
    for i, c in enumerate(range(t.c1, t.c2 + 1)):
        key = t.columns[i].lower()
        f = T.totals_formula(t, i)
        if f is None and key in t.totals_label:
            f = t.totals_label[key]
        if f is not None and host.source(sheet, t.r2, c) != f:
            cells.append((t.r2, c, f))
    host.set_sources(sheet, cells)


def show_headers(app, t, on):
    host = app.host
    sheet = sheet_of(app, t)
    if on == t.header:
        return
    if on:
        r = t.r1 - 1
        if r < 0 or not _free(host, sheet, r, t.c1, r, t.c2):
            host.insert_cells(sheet, t.r1, t.c1, t.r1, t.c2, "down")
            t.r2 += 1
            r = t.r1
        t.r1 = r
        t.header = True
        host.set_sources(sheet, [(r, c, t.columns[c - t.c1])
                                 for c in range(t.c1, t.c2 + 1)])
    else:
        host.set_sources(sheet, [(t.r1, c, "")
                                 for c in range(t.c1, t.c2 + 1)])
        t.r1 += 1
        t.header = False
    host.tables_changed(sheet)


# ── the objects ──────────────────────────────────────────────────────
class ListObjects(VbaObject):
    def __init__(self, app, sheet):
        self.app = app
        self.sheet = sheet

    def type_name(self):
        return "ListObjects"

    def _items(self):
        return self.app.host.tables(self.sheet)

    def p_count(self):
        return len(self._items())

    def default_get(self, args=()):
        if len(args) != 1:
            raise VbaError(450)
        return self.m_item(args[0])

    def m_item(self, index):
        index = default_value(index)
        items = self._items()
        if isinstance(index, str):
            for t in items:
                if t.name.lower() == index.lower():
                    return ListObject(self.app, t)
            raise VbaError(9)
        i = to_long(index)
        if not 1 <= i <= len(items):
            raise VbaError(9)
        return ListObject(self.app, items[i - 1])

    def iterate(self):
        return [ListObject(self.app, t) for t in self._items()]

    def m_add(self, sourcetype=1, source=MISSING, linksource=MISSING,
              xllistobjecthasheaders=XL_GUESS, destination=MISSING,
              tablestylename=MISSING):
        from .excel_range import Range
        if sourcetype is not MISSING and to_long(sourcetype) != 1:
            raise VbaError(1004, "kSheet tables come from a range of "
                                 "cells (xlSrcRange).")
        if source is MISSING or source is NOTHING:
            sel = self.app.host.selection()
            src = _range(self.app, sel[0], sel[5], sel[6], sel[5],
                         sel[6]).p_currentregion()
        elif isinstance(source, Range):
            src = source
        else:
            src = self.app.make_range(self.sheet, to_str(source))
        if src.sheet != self.sheet:
            raise VbaError(1004, "The range is on another sheet.")
        r1, c1, r2, c2 = src.clipped()
        hh = XL_GUESS if xllistobjecthasheaders is MISSING else \
            to_long(xllistobjecthasheaders)
        style = T.DEFAULT_STYLE if tablestylename is MISSING else \
            to_str(default_value(tablestylename))
        return create(self.app, self.sheet, r1, c1, r2, c2, hh, None,
                      style)


class TableStyle(VbaObject):
    def __init__(self, name):
        self.name = name

    def type_name(self):
        return "TableStyle"

    def p_name(self):
        return self.name

    p_namelocal = p_name

    def default_get(self, args=()):
        return self.name


class ListObject(VbaObject):
    IGNORED_SETS = frozenset({"showautofilterdropdown", "alternativetext",
                              "summary", "displayrightoleft"})

    def __init__(self, app, table):
        self.app = app
        self.t = table

    def type_name(self):
        return "ListObject"

    def same_as(self, other):
        return isinstance(other, ListObject) and other.t is self.t

    @property
    def sheet(self):
        return sheet_of(self.app, self.t)

    def _rng(self, r1, c1, r2, c2):
        return _range(self.app, self.sheet, r1, c1, r2, c2)

    def default_get(self, args=()):
        if args:
            raise VbaError(450)
        return self.t.name

    # names
    def p_name(self):
        return self.t.name

    def s_name(self, v):
        rename(self.app, self.t, to_str(v))

    p_displayname, s_displayname = p_name, s_name

    def p_comment(self):
        return self.t.comment

    def s_comment(self, v):
        self.t.comment = to_str(v)

    # ranges
    def p_range(self):
        t = self.t
        return self._rng(t.r1, t.c1, t.r2, t.c2)

    def p_databodyrange(self):
        t = self.t
        if t.row_count == 0:
            return NOTHING
        return self._rng(t.body_r1, t.c1, t.body_r2, t.c2)

    def p_headerrowrange(self):
        t = self.t
        return self._rng(t.r1, t.c1, t.r1, t.c2) if t.header else NOTHING

    def p_totalsrowrange(self):
        t = self.t
        return self._rng(t.r2, t.c1, t.r2, t.c2) if t.totals else NOTHING

    def p_insertrowrange(self):
        t = self.t
        if t.row_count:
            return NOTHING
        return self._rng(t.body_r1, t.c1, t.body_r1, t.c2)

    def p_listcolumns(self, index=MISSING):
        coll = ListColumns(self)
        return coll if index is MISSING else coll.default_get([index])

    def p_listrows(self, index=MISSING):
        coll = ListRows(self)
        return coll if index is MISSING else coll.default_get([index])

    def p_parent(self):
        return self.app.sheet_object(self.sheet)

    def p_application(self):
        return self.app

    def p_sourcetype(self):
        return 1

    def p_active(self):
        return False

    # options
    def p_showheaders(self):
        return self.t.header

    def s_showheaders(self, v):
        show_headers(self.app, self.t, to_bool(v))

    def p_showtotals(self):
        return self.t.totals

    def s_showtotals(self, v):
        show_totals(self.app, self.t, to_bool(v))

    def p_tablestyle(self):
        return TableStyle(self.t.style)

    def s_tablestyle(self, v):
        v = default_value(v)
        self.t.style = "" if v is EMPTY else to_str(v)
        self.app.host.tables_changed(self.sheet)

    def _flag(attr):
        def get(self):
            return getattr(self.t, attr)

        def put(self, v):
            setattr(self.t, attr, to_bool(v))
            self.app.host.tables_changed(self.sheet)
        return get, put

    p_showtablestylerowstripes, s_showtablestylerowstripes = \
        _flag("banded_rows")
    p_showtablestylecolumnstripes, s_showtablestylecolumnstripes = \
        _flag("banded_cols")
    p_showtablestylefirstcolumn, s_showtablestylefirstcolumn = \
        _flag("first_col")
    p_showtablestylelastcolumn, s_showtablestylelastcolumn = \
        _flag("last_col")
    p_showautofilter, s_showautofilter = _flag("filter_button")
    del _flag

    # actions
    def m_resize(self, rng):
        resize(self.app, self.t, rng)
        return True

    def m_unlist(self):
        unlist(self.app, self.t)
        return True

    def m_delete(self):
        unlist(self.app, self.t, clear=True)
        return True

    def m_refresh(self):
        return True

    def p_sort(self):
        from .excel import SortObject
        s = SortObject(self.app, self.sheet)
        t = self.t
        s.range = self._rng(t.r1 if t.header else t.body_r1, t.c1,
                            t.body_r2, t.c2)
        s.header = 1 if t.header else 2
        return s

    def p_autofilter(self):
        return _AutoFilter()

    def p_querytable(self):
        raise VbaError(1004, "This table is not linked to a query.")

    def m_converttorange(self):
        return self.m_unlist()


class _AutoFilter(VbaObject):
    def type_name(self):
        return "AutoFilter"

    def m_showalldata(self):
        return True

    def m_applyfilter(self):
        return True

    def p_filtermode(self):
        return False


class ListColumns(VbaObject):
    def __init__(self, lo):
        self.lo = lo

    def type_name(self):
        return "ListColumns"

    def p_count(self):
        return self.lo.t.col_count

    def default_get(self, args=()):
        if len(args) != 1:
            raise VbaError(450)
        return self.m_item(args[0])

    def m_item(self, index):
        index = default_value(index)
        t = self.lo.t
        if isinstance(index, str):
            k = t.column_index(index)
            if k is None:
                raise VbaError(9)
        else:
            k = to_long(index) - 1
            if not 0 <= k < t.col_count:
                raise VbaError(9)
        return ListColumn(self.lo, t.columns[k])

    def iterate(self):
        return [ListColumn(self.lo, n) for n in self.lo.t.columns]

    def m_add(self, position=MISSING):
        k = add_column(self.lo.app, self.lo.t, None if position is MISSING
                       else to_long(position))
        return ListColumn(self.lo, self.lo.t.columns[k])

    def p_parent(self):
        return self.lo


class ListColumn(VbaObject):
    """A column, followed by its name as long as it keeps it, else by
    its position (Excel follows the column itself)."""

    def __init__(self, lo, name):
        self.lo = lo
        self.key = name
        self.pos = lo.t.column_index(name)

    def type_name(self):
        return "ListColumn"

    def same_as(self, other):
        return isinstance(other, ListColumn) and other.lo.t is self.lo.t \
            and other._k() == self._k()

    def _k(self):
        k = self.lo.t.column_index(self.key)
        if k is None:
            k = self.pos
            if k is None or k >= self.lo.t.col_count:
                raise VbaError(424, "The column no longer exists.")
            self.key = self.lo.t.columns[k]
        self.pos = k
        return k

    def default_get(self, args=()):
        return self.p_name()

    def p_name(self):
        return self.lo.t.columns[self._k()]

    def s_name(self, v):
        t = self.lo.t
        k = self._k()
        new = to_str(v)
        if t.header:
            self.lo.app.host.set_sources(self.lo.sheet,
                                         [(t.r1, t.c1 + k, new)])
        else:
            t.columns[k] = new
        self.key = new
        self.lo.app.host.tables_changed(self.lo.sheet)

    def p_index(self):
        return self._k() + 1

    def p_range(self):
        t = self.lo.t
        c = t.c1 + self._k()
        return self.lo._rng(t.r1, c, t.r2, c)

    def p_databodyrange(self):
        t = self.lo.t
        if t.row_count == 0:
            return NOTHING
        c = t.c1 + self._k()
        return self.lo._rng(t.body_r1, c, t.body_r2, c)

    def p_total(self):
        t = self.lo.t
        if not t.totals:
            return NOTHING
        c = t.c1 + self._k()
        return self.lo._rng(t.r2, c, t.r2, c)

    def p_totalscalculation(self):
        fn = self.lo.t.totals_fn.get(self.p_name().lower(), "none")
        return _FN_TO_XL.get(fn, 0)

    def s_totalscalculation(self, v):
        t = self.lo.t
        fn = T.XL_TOTALS.get(to_long(v), "none")
        key = self.p_name().lower()
        t.totals_fn[key] = fn
        t.totals_label.pop(key, None)
        if fn == "none" and t.totals:
            self.lo.app.host.set_sources(
                self.lo.sheet, [(t.r2, t.c1 + self._k(), "")])
        write_totals(self.lo.app, t)
        self.lo.app.host.tables_changed(self.lo.sheet)

    def m_delete(self):
        delete_column(self.lo.app, self.lo.t, self._k())
        return True

    def p_parent(self):
        return self.lo

    def p_datafeedformat(self):
        return EMPTY


class ListRows(VbaObject):
    def __init__(self, lo):
        self.lo = lo

    def type_name(self):
        return "ListRows"

    def p_count(self):
        return self.lo.t.row_count

    def default_get(self, args=()):
        if len(args) != 1:
            raise VbaError(450)
        return self.m_item(args[0])

    def m_item(self, index):
        i = to_long(default_value(index))
        if not 1 <= i <= self.lo.t.row_count:
            raise VbaError(9)
        return ListRow(self.lo, i)

    def iterate(self):
        return [ListRow(self.lo, i)
                for i in range(1, self.lo.t.row_count + 1)]

    def m_add(self, position=MISSING, alwaysinsert=MISSING):
        t = self.lo.t
        r = add_row(self.lo.app, t,
                    None if position is MISSING else to_long(position),
                    alwaysinsert is not MISSING and to_bool(alwaysinsert))
        return ListRow(self.lo, r - t.body_r1 + 1)

    def p_parent(self):
        return self.lo


class ListRow(VbaObject):
    def __init__(self, lo, index):
        self.lo = lo
        self.index = index

    def type_name(self):
        return "ListRow"

    def same_as(self, other):
        return isinstance(other, ListRow) and other.lo.t is self.lo.t \
            and other.index == self.index

    def _r(self):
        t = self.lo.t
        if not 1 <= self.index <= t.row_count:
            raise VbaError(1004, "The row is no longer in the table.")
        return t.body_r1 + self.index - 1

    def p_index(self):
        return self.index

    def p_range(self):
        r = self._r()
        return self.lo._rng(r, self.lo.t.c1, r, self.lo.t.c2)

    def m_delete(self):
        delete_row(self.lo.app, self.lo.t, self._r())
        return True

    def p_parent(self):
        return self.lo
