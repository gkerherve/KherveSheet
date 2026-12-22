"""Excel's object model for macros: Application, Workbook, Worksheets,
Worksheet, WorksheetFunction — over a :class:`Host`, the workbook the
macro runs against (the desktop window, or the Qt-free engine).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

from ..refs import shift_formula
from .excel_more import (AppMore, Loose as _Loose, SheetMore,  # noqa: F401
                         apply_look)
from .excel_range import (MAXCOL, MAXROW, Range, _Lines,
                          cell_to_vba, parse_address, vba_to_source)
from .host_store import HostStore
from .objects import VbaObject
from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaCvErr, VbaError,
                     default_value, to_bool, to_long, to_str)


class Host(HostStore):
    """What a workbook offers the macro engine.  Rows and columns are
    0-based; *sheet* is a sheet's name.  Formats are dicts with the keys
    bold italic underline font_size font_family font_color bg halign
    valign wrap_text excel_number_format, and ``borders`` when setting."""

    # sheets
    def sheet_names(self): raise NotImplementedError
    def active_sheet(self): raise NotImplementedError
    def activate_sheet(self, name): pass
    def add_sheet(self, name=None, index=None): raise VbaError(1004)
    def delete_sheet(self, name): raise VbaError(1004)
    def rename_sheet(self, old, new): raise VbaError(1004)
    def move_sheet(self, name, index): pass
    def codenames(self): return {}

    # cells
    def value(self, sheet, r, c): raise NotImplementedError
    def text(self, sheet, r, c): raise NotImplementedError
    def source(self, sheet, r, c): raise NotImplementedError

    def set_sources(self, sheet, cells):
        """Type each ``(r, c, text)`` in, then recalculate."""
        raise NotImplementedError

    def used_extent(self, sheet):
        """(rows, columns) holding anything: last used row/col + 1."""
        raise NotImplementedError

    def get_format(self, sheet, r, c): return {}
    def set_format(self, sheet, cells, props): pass
    def clear_formats(self, sheet, cells): pass
    def column_width(self, sheet, c): return 8.43
    def set_column_width(self, sheet, c, width): pass
    def row_height(self, sheet, r): return 15.0
    def set_row_height(self, sheet, r, height): pass

    def insert_rows(self, sheet, r, n): raise VbaError(1004)
    def delete_rows(self, sheet, r, n): raise VbaError(1004)
    def insert_cols(self, sheet, c, n): raise VbaError(1004)
    def delete_cols(self, sheet, c, n): raise VbaError(1004)

    def insert_cells(self, sheet, r1, c1, r2, c2, shift):
        """Insert blank cells, pushing the others down / right."""
        self._shift_cells(sheet, r1, c1, r2, c2, shift, insert=True)

    def delete_cells(self, sheet, r1, c1, r2, c2, shift):
        self._shift_cells(sheet, r1, c1, r2, c2, shift, insert=False)

    def _shift_cells(self, sheet, r1, c1, r2, c2, shift, insert):
        nr, nc = self.used_extent(sheet)
        h, w = r2 - r1 + 1, c2 - c1 + 1
        writes = {}
        if shift in ("down", "up"):
            last = max(nr + h, r2 + 1)
            for c in range(c1, c2 + 1):
                col = [self.source(sheet, r, c) or ""
                       for r in range(r1, last)]
                new = ([""] * h + col) if insert else (col[h:] + [""] * h)
                for i, r in enumerate(range(r1, last)):
                    writes[(r, c)] = new[i]
        else:
            last = max(nc + w, c2 + 1)
            for r in range(r1, r2 + 1):
                row = [self.source(sheet, r, c) or ""
                       for c in range(c1, last)]
                new = ([""] * w + row) if insert else (row[w:] + [""] * w)
                for i, c in enumerate(range(c1, last)):
                    writes[(r, c)] = new[i]
        self.set_sources(sheet, [(r, c, t) for (r, c), t in writes.items()
                                 if (self.source(sheet, r, c) or "") != t])

    # Excel tables: core.tables.Table objects, a list per sheet
    def tables(self, sheet): return []

    def all_tables(self):
        """``[(sheet name, table)]``"""
        return [(n, t) for n in self.sheet_names() for t in self.tables(n)]

    def tables_changed(self, sheet, gone=()):
        """A table on *sheet* was made, resized, renamed or removed."""

    def formulas(self, sheet):
        """``(r, c, source)`` of every formula cell on *sheet*."""
        nr, nc = self.used_extent(sheet)
        for r in range(nr):
            for c in range(nc):
                src = self.source(sheet, r, c) or ""
                if src.startswith("=") and len(src) > 1:
                    yield r, c, src

    # selection
    def selection(self):
        """(sheet, r1, c1, r2, c2, active_r, active_c)"""
        return (self.active_sheet(), 0, 0, 0, 0, 0, 0)

    def select(self, sheet, r1, c1, r2, c2, ar, ac): pass

    # the rest
    def msgbox(self, text, buttons, title): return 1
    def inputbox(self, prompt, title, default): return default
    def status(self, text): pass
    def recalc(self): pass
    def doevents(self): pass
    def evaluate(self, sheet, formula): raise VbaError(1004)
    def function(self, name): return None
    def workbook_name(self): return "Book1"
    def workbook_path(self): return ""
    def save(self): pass
    def screen_updating(self, on): pass
    def username(self): return ""

    def window_box(self):
        """(left, top, width, height) of the window, in points."""
        return 0.0, 0.0, 1000.0, 600.0

    def form_view(self, form):
        """What puts a UserForm on screen (see forms.FormView)."""
        from .forms import FormView
        return FormView(form)


def _to_core_arg(v):
    """A VBA argument as a worksheet function wants it."""
    from ..values import BLANK, Range as CoreRange
    if isinstance(v, Range):
        r1, c1, r2, c2 = v.clipped()
        grid = []
        for r in range(r1, r2 + 1):
            row = []
            for c in range(c1, c2 + 1):
                x = v.host.value(v.sheet, r, c)
                row.append(BLANK if x is None or x == "" and
                           isinstance(x, str) else x)
            grid.append(row)
        if (r1, c1) == (r2, c2) and False:
            return grid[0][0]
        return CoreRange(grid)
    if isinstance(v, VbaArray):
        rows = v.rows()
        return CoreRange([[_plain(x) for x in row] for row in rows])
    return _plain(v)


def _plain(v):
    from ..values import BLANK
    v = default_value(v)
    if v is EMPTY or v is MISSING:
        return BLANK
    if isinstance(v, VbaCvErr):
        return str(v)
    if isinstance(v, int) and not isinstance(v, bool):
        return float(v)
    return v


def _from_core(v):
    """A worksheet function's result as a VBA value."""
    try:
        import numpy as np
        if isinstance(v, np.generic):
            v = v.item()
        elif isinstance(v, np.ndarray):
            v = v.tolist()
    except ImportError:
        pass
    grid = getattr(v, "grid", None)
    if grid is not None:
        return VbaArray.from_grid([[cell_to_vba(x) for x in row]
                                   for row in grid])
    if isinstance(v, (list, tuple)):
        if v and isinstance(v[0], (list, tuple)):
            return VbaArray.from_grid([[cell_to_vba(x) for x in row]
                                       for row in v])
        return VbaArray.from_list([cell_to_vba(x) for x in v], 1)
    return cell_to_vba(v)


class WorksheetFunction(VbaObject):
    """Application.WorksheetFunction.Sum(…) and friends: kSheet's own
    formula functions.  ``raising`` False is Application.Sum(…), which
    returns an error value instead of failing."""

    def __init__(self, app, raising=True):
        self.app = app
        self.raising = raising

    def type_name(self):
        return "WorksheetFunction"

    def has_member(self, name):
        return self.app.host.function(name.upper()) is not None

    def get_member(self, name, args=(), kwargs=None):
        fn = self.app.host.function(name.upper())
        if fn is None:
            raise VbaError(438, f"Object doesn't support this property or "
                                f"method (WorksheetFunction.{name})")
        args = list(args)
        while args and args[-1] is MISSING:
            args.pop()
        try:
            out = fn(*[_to_core_arg(a) for a in args])
        except Exception as exc:
            out = "#VALUE!"
            if self.raising:
                raise VbaError(1004, f"Unable to get the {name} property "
                                     f"of the WorksheetFunction class "
                                     f"({exc})")
        if isinstance(out, str) and out.startswith("#") and \
                VbaCvErr.from_text(out) is not None:
            if self.raising:
                raise VbaError(1004, f"Unable to get the {name} property "
                                     f"of the WorksheetFunction class")
            return VbaCvErr.from_text(out)
        return _from_core(out)


class Worksheet(SheetMore, VbaObject):
    IGNORED_SETS = frozenset({"enablecalculation", "displaypagebreaks",
                              "scrollarea", "enableselection",
                              "standardwidth", "enableoutlining",
                              "enableautofilter", "codename",
                              "displayrighttoleft", "transitionexpeval",
                              "enablepivottable", "enableformatconditionscalculation"})

    def __init__(self, app, name):
        self.app = app
        self.name = name

    @property
    def host(self):
        return self.app.host

    def type_name(self):
        return "Worksheet"

    def _check(self):
        if self.name not in self.host.sheet_names():
            raise VbaError(424, "Object required (the sheet was deleted)")

    def p_name(self):
        return self.name

    def s_name(self, v):
        new = to_str(v)
        if new != self.name:
            self.host.rename_sheet(self.name, new)
            self.app.renamed(self.name, new)
            self.name = new

    def p_index(self):
        return self.host.sheet_names().index(self.name) + 1

    def p_codename(self):
        for code, name in self.host.codenames().items():
            if name == self.name:
                return code
        return self.name

    def p_range(self, cell1, cell2=MISSING):
        self._check()
        return self.app.make_range(self.name, cell1, cell2)

    def p_cells(self, rowindex=MISSING, columnindex=MISSING):
        self._check()
        whole = Range(self.app, self.name, [(0, 0, MAXROW - 1, MAXCOL - 1)])
        if rowindex is MISSING:
            return whole
        return whole.m_item(rowindex, columnindex)

    def p_rows(self, index=MISSING):
        rows = _Lines(self.app, self.name,
                      [(0, 0, MAXROW - 1, MAXCOL - 1)], "rows")
        return rows if index is MISSING else rows.default_get([index])

    def p_columns(self, index=MISSING):
        cols = _Lines(self.app, self.name,
                      [(0, 0, MAXROW - 1, MAXCOL - 1)], "columns")
        return cols if index is MISSING else cols.default_get([index])

    def p_usedrange(self):
        nr, nc = self.host.used_extent(self.name)
        return Range(self.app, self.name,
                     [(0, 0, max(nr - 1, 0), max(nc - 1, 0))])

    def m_activate(self):
        self.app.activate_sheet(self.name)
        return True

    m_select = m_activate

    def m_delete(self):
        if self.app.display_alerts:
            ans = self.host.msgbox(
                "Microsoft Excel will permanently delete this sheet. "
                "Do you want to continue?", 1 | 48, "Microsoft Excel")
            if ans != 1:
                return False
        self.host.delete_sheet(self.name)
        return True

    def m_calculate(self):
        self.host.recalc()
        return True

    def m_paste(self, destination=MISSING, link=MISSING):
        clip = self.app.clipboard
        if clip is None:
            raise VbaError(1004, "Paste method of Worksheet class failed")
        dest = destination if destination is not MISSING else \
            self.app.p_selection()
        self.app.paste(clip[0], dest, cut=clip[1])
        if clip[1]:
            self.app.clipboard = None
        return True

    def m_protect(self, *a, **kw):
        return True

    m_unprotect = m_protect

    def p_protectcontents(self):
        return False

    def p_next(self):
        names = self.host.sheet_names()
        i = names.index(self.name) + 1
        if i >= len(names):
            return NOTHING
        return self.app.sheet_object(names[i])

    def p_previous(self):
        names = self.host.sheet_names()
        i = names.index(self.name) - 1
        if i < 0:
            return NOTHING
        return self.app.sheet_object(names[i])

    def p_sort(self):
        return self.app.sort_object(self.name)

    def p_pivottables(self, index=MISSING):
        coll = _Empty("PivotTables")
        return coll if index is MISSING else coll.default_get([index])

    def p_listobjects(self, index=MISSING):
        from .excel_tables import ListObjects
        coll = ListObjects(self.app, self.name)
        return coll if index is MISSING else coll.default_get([index])

    def m_printout(self, *a, **kw):
        return True

    def m_evaluate(self, name):
        return self.app.evaluate(to_str(name), self.name)

    def p_application(self):
        return self.app

    def has_member(self, name):
        return super().has_member(name)


class _Empty(VbaObject):
    """A collection kSheet does not model (charts, shapes …): empty."""

    def __init__(self, kind):
        self.kind = kind

    def type_name(self):
        return self.kind

    def p_count(self):
        return 0

    def default_get(self, args=()):
        raise VbaError(1004, f"{self.kind}: item not found (kSheet "
                             f"macros do not reach {self.kind})")

    m_item = lambda self, *a: self.default_get(a)  # noqa: E731

    def iterate(self):
        return []

    def m_range(self, *a):
        return self

    def m_selectall(self, *a, **kw):
        return True

    def m_select(self, *a, **kw):
        return True

    def m_delete(self, *a, **kw):
        return True


class _Sink(VbaObject):
    """Settings kSheet keeps no equivalent of (PageSetup …): accepted."""

    def __init__(self, kind):
        self.kind = kind

    def type_name(self):
        return self.kind

    def set_member(self, name, args, value):
        pass

    def get_member(self, name, args=(), kwargs=None):
        return EMPTY


class Sheets(VbaObject):
    """Worksheets / Sheets."""

    def __init__(self, app):
        self.app = app

    def type_name(self):
        return "Sheets"

    def p_count(self):
        return len(self.app.host.sheet_names())

    def default_get(self, args=()):
        if not args:
            return self
        return self.m_item(args[0])

    def m_item(self, index):
        names = self.app.host.sheet_names()
        index = default_value(index)
        if isinstance(index, str):
            for n in names:
                if n.lower() == index.lower():
                    return self.app.sheet_object(n)
            raise VbaError(9)
        i = to_long(index)
        if not 1 <= i <= len(names):
            raise VbaError(9)
        return self.app.sheet_object(names[i - 1])

    def m_add(self, before=MISSING, after=MISSING, count=1, type=MISSING):
        names = self.app.host.sheet_names()
        if before is not MISSING:
            idx = names.index(before.name)
        elif after is not MISSING:
            idx = names.index(after.name) + 1
        else:
            idx = names.index(self.app.host.active_sheet())
        n = to_long(count) if count is not MISSING else 1
        made = None
        for _ in range(max(n, 1)):
            name = self.app.host.add_sheet(None, idx)
            made = self.app.sheet_object(name)
        self.app.activate_sheet(made.name)
        return made

    m_add2 = m_add

    def iterate(self):
        return [self.app.sheet_object(n) for n in self.app.host.sheet_names()]

    def m_select(self, replace=MISSING):
        return True

    def p_visible(self):
        return -1


class Application(AppMore, VbaObject):
    """The Application object; its members are also VBA's globals
    (Range, Cells, ActiveSheet …)."""

    IGNORED_SETS = frozenset({
        "cursor", "enablecancelkey", "interactive",
        "displayformulabar", "displaystatusbar", "windowstate", "visible",
        "printcommunication", "asktoupdatelinks", "calculatebeforesave",
        "iteration", "maxiterations", "maxchange", "referencestyle",
        "displayfullscreen", "caption", "enableanimations",
        "automationsecurity", "sheetsinnewworkbook", "width", "height",
        "left", "top", "username", "onentry", "ondata", "onsheetactivate",
        "displayclipboardwindow", "displaycommentindicator",
        "moveafterreturn", "moveafterreturndirection", "celldraganddrop",
        "fixeddecimal", "standardfont", "standardfontsize",
        "copyobjectswithcells", "enablesound", "editdirectlyincell",
        "extendlist", "usesystemseparators", "decimalseparator",
        "thousandsseparator", "showtooltips", "defaultfilepath",
        "alertbeforeoverwriting", "displayscrollbars",
        "displayalertsrecentfiles", "displayrecentfiles", "ondoubleclick",
        "enableautocomplete", "genetatetabledata", "largebuttons",
        "enablelargeoperationalert", "displaynoteindicator",
        "showwindowsintaskbar", "displayexcel4menus", "defaultsaveformat",
        "multithreadedcalculation", "userlibrarypath"})

    def __init__(self, host, root=None):
        from .excel_books import Workbook
        self.host = host
        self.interp = None
        self.start(root)
        self.workbook = Workbook(self)
        self.screen_updating = True
        self.calculation = -4105
        self.status_bar = False
        self._sheets = {}
        self._sorts = {}

    def bind(self, interp):
        self.interp = interp
        self.listen()

    def listen(self):
        """Tell the host to report writes when a sheet listens."""
        from .excel_events import changed
        it = self.interp
        self.has_events = it is not None and any(
            n.startswith(("worksheet_", "workbook_sheet"))
            for m in it.modules.values() if m.kind == "document"
            for n in m.procs)
        self.host.on_change = (
            lambda sheet, cells: changed(self, sheet, cells)) \
            if self.has_events else None

    def reset(self, host):
        """The same workbook through a new host (another run)."""
        self.host = host
        self._sheets.clear()
        self.current = self
        self.enable_events = self.display_alerts = True
        self.screen_updating = True
        self.listen()

    def type_name(self):
        return "Application"

    # ── helpers for Range ────────────────────────────────────────────
    def sheet_object(self, name):
        ws = self._sheets.get(name)
        if ws is None:
            ws = self._sheets[name] = Worksheet(self, name)
        return ws

    def renamed(self, old, new):
        ws = self._sheets.pop(old, None)
        if ws is not None:
            self._sheets[new] = ws

    def document_object(self, module_name):
        """The object behind a document module: ThisWorkbook, or the
        worksheet whose code name is *module_name*."""
        if module_name.lower() == "thisworkbook":
            return self.workbook
        codes = {k.lower(): v for k, v in self.host.codenames().items()}
        name = codes.get(module_name.lower())
        if name is None:
            names = self.host.sheet_names()
            m = re.match(r"^sheet(\d+)$", module_name, re.I)
            if module_name in names:
                name = module_name
            elif m and 1 <= int(m.group(1)) <= len(names):
                name = names[int(m.group(1)) - 1]
        if name is None or name not in self.host.sheet_names():
            return None
        return self.sheet_object(name)

    def activate_sheet(self, name):
        self.root.current = self
        was = self.host.active_sheet()
        if name != was:
            self.host.activate_sheet(name)
            if self.root is self and self.has_events:
                from .excel_events import fire
                fire(self, was, "Deactivate")
                fire(self, name, "Activate")

    def workbook_name(self):
        return self.host.workbook_name()

    def formula_in(self, text):
        """A formula a macro writes, as kSheet types it."""
        if text.startswith("="):
            from ..xlsx import formula_from_excel
            return formula_from_excel(text)
        return text

    def make_range(self, sheet, cell1, cell2=MISSING):
        """Range("A1"), Range("A1:B2"), Range(cell, cell), Range("Name")."""
        if isinstance(cell1, Range) and cell2 is MISSING:
            return cell1
        if isinstance(cell1, Range) or isinstance(cell2, Range):
            a = cell1 if isinstance(cell1, Range) else \
                self.make_range(sheet, cell1)
            b = cell2 if isinstance(cell2, Range) else \
                self.make_range(sheet, cell2)
            boxes = a.areas + b.areas
            return Range(self, a.sheet, [(min(x[0] for x in boxes),
                                          min(x[1] for x in boxes),
                                          max(x[2] for x in boxes),
                                          max(x[3] for x in boxes))])
        text = to_str(cell1)
        if cell2 is not MISSING:
            text = f"{text}:{to_str(cell2)}"
        parsed = parse_address(text)
        if parsed is None:
            named = self._named_range(sheet, text)
            if named is not None:
                return named
            raise VbaError(1004, f"Method 'Range' of object '_Global' "
                                 f"failed ({text})")
        s, areas = parsed
        if s is not None:
            if s.startswith("["):              # [Book2.xlsx]Sheet1!A1
                book, _, s = s[1:].partition("]")
                return self.p_workbooks(book).app.make_range(
                    s, text.rpartition("!")[2])
            s = next((n for n in self.host.sheet_names()
                      if n.lower() == s.lower()), None)
            if s is None:
                raise VbaError(1004)
            sheet = s
        return Range(self, sheet, areas)

    def _named_range(self, sheet, text):
        """Range("Prices"), Range("Sales[Qty]"): a defined name, a table
        or part of one; or None."""
        names = self.host.names()
        key = text.strip().rpartition("!")[2].lower()
        if key in names:
            ref = names[key][1][1:]
            if parse_address(ref) is None:
                raise VbaError(1004)
            return self.make_range(sheet, ref)
        from ..tables import expand
        for home, t in self.host.all_tables():
            if key.partition("[")[0] == t.name.lower():
                if "[" not in key:
                    return Range(self, home, [(t.body_r1, t.c1, t.body_r1
                                               + max(t.row_count, 1) - 1,
                                               t.c2)])
                got = expand("=" + text.strip(), self._table_entries(),
                             None, 0, 0)
                if parse_address(got[1:]) is not None:
                    return self.make_range(home, got[1:])
        return None

    def _table_entries(self):
        wb = getattr(self.host, "wb", None)
        return wb.all_tables() if wb is not None else []

    def paste(self, src, dest, cut=False, what=-4104, transpose=False):
        """Copy *src* onto *dest*'s top-left (formulas shifted), or move
        it when *cut*."""
        if not isinstance(dest, Range):
            raise VbaError(424)
        host, home = dest.app.host, src.app.host
        r1, c1, r2, c2 = src.clipped()
        d1r, d1c = dest.box[0], dest.box[1]
        nrow, ncol = r2 - r1 + 1, c2 - c1 + 1
        # a single cell copied onto a bigger range fills it
        if (nrow, ncol) == (1, 1):
            dr1, dc1, dr2, dc2 = dest.clipped()
        else:
            dr1, dc1 = d1r, d1c
            dr2, dc2 = (d1r + (ncol if transpose else nrow) - 1,
                        d1c + (nrow if transpose else ncol) - 1)
        writes, fmts = [], []
        values_only = what in (-4163, 12)
        for tr in range(dr1, dr2 + 1):
            for tc in range(dc1, dc2 + 1):
                if transpose:
                    sr, sc = r1 + (tc - dc1) % ncol, c1 + (tr - dr1) % nrow
                else:
                    sr, sc = r1 + (tr - dr1) % nrow, c1 + (tc - dc1) % ncol
                if what == -4122:                    # formats only
                    fmts.append(((tr, tc), (sr, sc)))
                    continue
                srcs = home.source(src.sheet, sr, sc) or ""
                if values_only and srcs.startswith("="):
                    srcs = vba_to_source(cell_to_vba(
                        home.value(src.sheet, sr, sc)))
                elif srcs.startswith("=") and not cut:
                    srcs = shift_formula(srcs, tr - sr, tc - sc)
                writes.append((tr, tc, srcs))
                if what == -4104:
                    fmts.append(((tr, tc), (sr, sc)))
        sources_before = {}
        if cut:
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    sources_before[(r, c)] = True
        if writes:
            host.set_sources(dest.sheet, writes)
        for (tr, tc), (sr, sc) in fmts:
            f = home.get_format(src.sheet, sr, sc)
            if f:
                apply_look(host, dest.sheet, [(tr, tc)], f)
        if cut:
            targets = {(r, c) for r, c, _t in writes} \
                if dest.sheet == src.sheet and home is host else set()
            home.set_sources(src.sheet, [
                (r, c, "") for (r, c) in sources_before
                if (r, c) not in targets])

    def autofill(self, src, dest, kind=0):
        if not isinstance(dest, Range):
            raise VbaError(424)
        host = self.host
        s1r, s1c, s2r, s2c = src.clipped()
        d1r, d1c, d2r, d2c = dest.clipped()
        if not (d1r <= s1r and d1c <= s1c):
            raise VbaError(1004, "AutoFill method of Range class failed")
        down = (d2c - d1c) == (s2c - s1c)
        writes = []
        if down:
            for c in range(s1c, s2c + 1):
                seed = [host.source(src.sheet, r, c) or ""
                        for r in range(s1r, s2r + 1)]
                writes += [(r, c, t) for r, t in zip(
                    range(s2r + 1, d2r + 1),
                    _series(seed, d2r - s2r, kind, True))]
        else:
            for r in range(s1r, s2r + 1):
                seed = [host.source(src.sheet, r, c) or ""
                        for c in range(s1c, s2c + 1)]
                writes += [(r, c, t) for c, t in zip(
                    range(s2c + 1, d2c + 1),
                    _series(seed, d2c - s2c, kind, False))]
        if writes:
            host.set_sources(dest.sheet, writes)
            f = host.get_format(src.sheet, s1r, s1c)
            if f:
                apply_look(host, dest.sheet,
                           [(r, c) for r, c, _t in writes], f)

    def find(self, rng, what, after=MISSING, lookin=MISSING, lookat=MISSING,
             searchorder=MISSING, searchdirection=MISSING,
             matchcase=MISSING):
        host = self.host
        w = to_str(what)
        whole = lookat is not MISSING and to_long(lookat) == 1
        case = matchcase is not MISSING and to_bool(matchcase)
        by_cols = searchorder is not MISSING and to_long(searchorder) == 2
        backwards = searchdirection is not MISSING and \
            to_long(searchdirection) == 2
        formulas = lookin is not MISSING and to_long(lookin) == -4123
        r1, c1, r2, c2 = rng.clipped()
        if by_cols:
            cells = [(r, c) for c in range(c1, c2 + 1)
                     for r in range(r1, r2 + 1)]
        else:
            cells = [(r, c) for r in range(r1, r2 + 1)
                     for c in range(c1, c2 + 1)]
        if backwards:
            cells.reverse()
        # start just after *after* (by default the first cell, which is
        # then looked at last), wrapping round
        start_cell = (after.box[0], after.box[1]) \
            if isinstance(after, Range) else (r1, c1)
        try:
            k = cells.index(start_cell)
        except ValueError:
            k = -1
        order = cells[k + 1:] + cells[:k + 1]
        rx = _find_pattern(w, whole, case)
        self.last_find = (None, what, lookin, lookat, searchorder,
                          searchdirection, matchcase)
        for r, c in order:
            text = (host.source(rng.sheet, r, c) if formulas
                    else host.text(rng.sheet, r, c)) or ""
            if not text:
                continue
            if rx.search(text) if not whole else rx.fullmatch(text):
                hit = Range(self, rng.sheet, [(r, c, r, c)])
                self.last_find = (hit,) + self.last_find[1:]
                return hit
        return NOTHING

    def sort_range(self, rng, keys, has_header):
        host = self.host
        r1, c1, r2, c2 = rng.clipped()
        if has_header:
            r1 += 1
        rows = []
        for r in range(r1, r2 + 1):
            rows.append(([host.source(rng.sheet, r, c) or ""
                          for c in range(c1, c2 + 1)], r,
                         [cell_to_vba(host.value(rng.sheet, r, k))
                          for k, _o in keys]))

        def key_of(item):
            out = []
            for (k, order), v in zip(keys, item[2]):
                if v is EMPTY:
                    out.append((2, 0))
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    t = (0, v if order == 1 else -v)
                else:
                    s = str(v).lower()
                    t = (1, s if order == 1 else _Rev(s))
                out.append(t)
            return out
        rows.sort(key=key_of)
        writes = []
        for i, r in enumerate(range(r1, r2 + 1)):
            for j, c in enumerate(range(c1, c2 + 1)):
                src, old = rows[i][0][j], rows[i][1]
                if src.startswith("=") and old != r:
                    # a row's formulas move with it, as in Excel
                    src = shift_formula(src, r - old, 0)
                writes.append((r, c, src))
        host.set_sources(rng.sheet, writes)

    def sort_object(self, sheet):
        s = self._sorts.get(sheet)
        if s is None:
            s = self._sorts[sheet] = SortObject(self, sheet)
        return s

    def evaluate(self, text, sheet=None):
        sheet = sheet or self.host.active_sheet()
        t = text.strip()
        parsed = parse_address(t) if not t.startswith("=") else None
        if parsed is not None:
            return self.make_range(sheet, t)
        if not t.startswith("="):
            named = self._named_range(sheet, t)      # [Prices]
            if named is not None:
                return named
        formula = t if t.startswith("=") else "=" + t
        return _from_core(self.host.evaluate(sheet, self.formula_in(
            formula)))

    # ── members ──────────────────────────────────────────────────────
    def has_member(self, name):
        if super().has_member(name):
            return True
        return False

    def get_member(self, name, args=(), kwargs=None):
        if super().has_member(name):
            return super().get_member(name, args, kwargs)
        # Application.Sum(…) etc.: a worksheet function that returns an
        # error value instead of raising
        wf = WorksheetFunction(self, raising=False)
        if wf.has_member(name):
            return wf.get_member(name, args, kwargs)
        return super().get_member(name, args, kwargs)

    def p_application(self):
        return self

    def p_name(self):
        return "Microsoft Excel"

    def p_version(self):
        return "16.0"

    def p_operatingsystem(self):
        import platform
        return platform.platform()

    def p_username(self):
        return self.host.username()

    def p_pathseparator(self):
        import os
        return os.sep

    def p_activeworkbook(self):
        return self.root.current.workbook

    def p_thisworkbook(self):
        return self.root.workbook

    def p_workbooks(self, index=MISSING):
        from .excel_books import Workbooks
        wbs = Workbooks(self)
        return wbs if index is MISSING else wbs.m_item(index)

    def p_worksheets(self, index=MISSING):
        s = Sheets(self.root.current)
        return s if index is MISSING else s.m_item(index)

    p_sheets = p_worksheets

    def p_activesheet(self):
        app = self.root.current
        return app.sheet_object(app.host.active_sheet())

    def p_range(self, cell1, cell2=MISSING):
        app = self.root.current
        return app.make_range(app.host.active_sheet(), cell1, cell2)

    def p_cells(self, rowindex=MISSING, columnindex=MISSING):
        return self.p_activesheet().p_cells(rowindex, columnindex)

    def p_rows(self, index=MISSING):
        return self.p_activesheet().p_rows(index)

    def p_columns(self, index=MISSING):
        return self.p_activesheet().p_columns(index)

    def p_activecell(self):
        self = self.root.current
        sel = self.host.selection()
        return Range(self, sel[0], [(sel[5], sel[6], sel[5], sel[6])])

    def p_selection(self):
        self = self.root.current
        sel = self.host.selection()
        return Range(self, sel[0], [sel[1:5]])

    def p_worksheetfunction(self):
        return WorksheetFunction(self)

    def p_screenupdating(self):
        return self.screen_updating

    def s_screenupdating(self, v):
        self.screen_updating = to_bool(v)
        self.host.screen_updating(self.screen_updating)

    def p_displayalerts(self):
        return self.display_alerts

    def s_displayalerts(self, v):
        self.display_alerts = to_bool(v)

    def p_enableevents(self):
        return self.enable_events

    def s_enableevents(self, v):
        self.enable_events = to_bool(v)

    def p_calculation(self):
        return self.calculation

    def s_calculation(self, v):
        self.calculation = to_long(v)

    def p_statusbar(self):
        return self.status_bar

    def s_statusbar(self, v):
        v = default_value(v)
        self.status_bar = v
        self.host.status("" if v is False else to_str(v))

    def p_cutcopymode(self):
        return 1 if self.clipboard else 0

    def s_cutcopymode(self, v):
        if not to_bool(v):
            self.clipboard = None

    def m_calculate(self):
        self.host.recalc()
        return True

    m_calculatefull = m_calculatefullrebuild = m_calculate

    def m_run(self, macro, *args):
        name = to_str(macro)
        if self.interp is None:
            raise VbaError(1004)
        return self.interp.run(name, *args)

    def m_inputbox(self, prompt, title=MISSING, default=MISSING,
                   left=MISSING, top=MISSING, helpfile=MISSING,
                   helpcontextid=MISSING, type=MISSING):
        t = "Input" if title is MISSING else to_str(title)
        d = "" if default is MISSING else to_str(default)
        ans = self.host.inputbox(to_str(prompt), t, d)
        if ans is None:
            return False
        kind = to_long(type) if type is not MISSING else 2
        if kind == 8:
            return self.make_range(self.host.active_sheet(), ans)
        if kind == 1:
            try:
                return float(ans)
            except ValueError:
                raise VbaError(13)
        if kind == 4:
            return ans.strip().lower() in ("true", "1", "yes")
        return ans

    def m_onkey(self, *a, **kw):
        return True

    def m_volatile(self, volatile=True):
        return True

    def m_quit(self):
        return True

    def m_goto(self, reference=MISSING, scroll=MISSING):
        if reference is not MISSING:
            if not isinstance(reference, Range):
                from .r1c1 import r1c1_to_a1
                ref = to_str(reference)
                if parse_address(ref) is None and ref[:1] in "Rr=":
                    ref = r1c1_to_a1("=" + ref.lstrip("="), 0, 0)[1:]
                reference = self.p_range(ref)
            reference.m_select()
        return True

    def m_evaluate(self, name):
        return self.evaluate(to_str(name))

    def m_intersect(self, arg1, arg2, *more):
        rngs = [m for m in (arg1, arg2) + more if m is not MISSING]
        areas = list(rngs[0].areas) if isinstance(rngs[0], Range) else []
        for r in rngs[1:]:
            if not isinstance(r, Range) or r.sheet != rngs[0].sheet or \
                    r.app is not rngs[0].app:
                return NOTHING
            areas = [(max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]),
                      min(a[3], b[3])) for a in areas for b in r.areas
                     if a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3]
                     and b[1] <= a[3]]
        if not areas:
            return NOTHING
        return Range(rngs[0].app, rngs[0].sheet, areas)

    def m_union(self, arg1, arg2, *more):
        rngs = [m for m in (arg1, arg2) + more if m is not MISSING]
        if any(not isinstance(m, Range) for m in rngs):
            raise VbaError(5)
        areas = []
        for r in rngs:
            areas.extend(r.areas)
        return Range(rngs[0].app, rngs[0].sheet, areas)

    def m_convertformula(self, formula, fromreferencestyle,
                         toreferencestyle=MISSING, toabsolute=MISSING,
                         relativeto=MISSING):
        from .r1c1 import a1_to_r1c1, r1c1_to_a1
        f = to_str(formula)
        rel = relativeto if isinstance(relativeto, Range) else None
        r, c = (rel.box[0], rel.box[1]) if rel else (0, 0)
        if to_long(fromreferencestyle) == -4150:
            return r1c1_to_a1(f, r, c)
        return a1_to_r1c1(f, r, c)

    def m_doevents(self):
        self.host.doevents()
        return True

    def p_caller(self):
        return EMPTY

    def p_international(self, index=MISSING):
        return {3: ".", 4: ",", 5: ","}.get(
            to_long(index) if index is not MISSING else 0, "")

    def p_decimalseparator(self):
        return "."

    def p_thousandsseparator(self):
        return ","

    def m_transpose(self, arr):
        v = default_value(arr) if not isinstance(arr, VbaArray) else arr
        if not isinstance(v, VbaArray):
            return v
        rows = v.rows()
        if v.ndim == 1:
            return VbaArray.from_grid([[x] for x in rows[0]])
        return VbaArray.from_grid([list(col) for col in zip(*rows)])


class _Rev(str):
    """Reverses string order for descending sorts."""

    def __lt__(self, other):
        return str.__gt__(self, other)

    def __gt__(self, other):
        return str.__lt__(self, other)


def _find_pattern(w, whole, case):
    out = []
    for ch in w:
        if ch == "*":
            out.append(".*")
        elif ch == "?":
            out.append(".")
        else:
            out.append(re.escape(ch))
    return re.compile("".join(out), 0 if case else re.I)


def _series(seed, n, kind, down):
    """The next *n* values after *seed*, as AutoFill makes them."""
    if n <= 0:
        return []
    from .values import parse_number
    nums = [parse_number(s) if s and not s.startswith("=") else None
            for s in seed]
    formulas = all(s.startswith("=") for s in seed if s)
    out = []
    if seed and all(x is not None for x in nums) and \
            (len(seed) > 1 or kind == 2):
        if len(seed) > 1:
            k = len(nums)
            xs = list(range(k))
            mx = sum(xs) / k
            my = sum(nums) / k
            den = sum((x - mx) ** 2 for x in xs) or 1
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, nums)) / den
            icpt = my - slope * mx
        else:
            slope, icpt, k = 1.0, nums[0], 1
        for i in range(n):
            v = icpt + slope * (k + i)
            out.append(vba_to_source(float(v)))
        return out
    for i in range(n):
        j = i % len(seed)
        s = seed[j]
        if s.startswith("="):
            d = (i // len(seed) + 1) * len(seed)
            out.append(shift_formula(s, d, 0) if down
                       else shift_formula(s, 0, d))
        else:
            m = re.match(r"^(.*?)(\d+)$", s)
            if m and kind != 1 and not formulas and len(seed) == 1 and \
                    m.group(1):
                out.append(f"{m.group(1)}{int(m.group(2)) + i + 1}")
            else:
                out.append(s)
    return out


class SortObject(VbaObject):
    """Worksheet.Sort, as the macro recorder writes it."""

    IGNORED_SETS = frozenset({"matchcase", "orientation", "sortmethod"})

    def __init__(self, app, sheet):
        self.app = app
        self.sheet = sheet
        self.fields = SortFields()
        self.range = None
        self.header = 2

    def type_name(self):
        return "Sort"

    def p_sortfields(self):
        return self.fields

    def m_setrange(self, rng):
        self.range = rng
        return True

    def p_header(self):
        return self.header

    def s_header(self, v):
        self.header = to_long(v)

    def m_apply(self):
        if self.range is None:
            raise VbaError(1004, "The sort reference is not valid.")
        keys = [(k.box[1], o) for k, o in self.fields.items]
        if not keys:
            keys = [(self.range.box[1], 1)]
        self.app.sort_range(self.range, keys, self.header == 1)
        return True


class SortFields(VbaObject):
    def __init__(self):
        self.items = []

    def m_clear(self):
        self.items = []
        return True

    def m_add(self, key, sorton=MISSING, order=1, customorder=MISSING,
              dataoption=MISSING):
        self.items.append((key, to_long(order) if order is not MISSING
                           else 1))
        return _Sink("SortField")

    m_add2 = m_add

    def p_count(self):
        return len(self.items)
