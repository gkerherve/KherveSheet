"""More of Worksheet and Application: charts, notes, links, visibility,
page setup, other workbooks, dialogs, timers.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import copy
import datetime as _dt
import os
import time

from .objects import VbaObject
from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaError,
                     default_value, to_bool, to_date, to_long, to_str)


class Loose(VbaObject):
    """Settings with nothing behind them here (a chart area's format, a
    window's zoom): what is set can be read back, anything else is
    another such object.  Nothing happens, and nothing fails."""

    def __init__(self, kind, **values):
        self.kind = kind
        self.values = values

    def type_name(self):
        return self.kind

    def set_member(self, name, args, value):
        self.values[name] = value

    def get_member(self, name, args=(), kwargs=None):
        if name not in self.values:
            if name == "count":
                return 0
            self.values[name] = Loose(name.capitalize())
        return self.values[name]

    def has_member(self, name):
        return True

    def default_get(self, args=()):
        return self if args else EMPTY

    def default_set(self, args, value):
        pass

    def iterate(self):
        return []


class SheetMore:
    def same_as(self, other):
        return type(other) is type(self) and other.name == self.name and \
            other.app is self.app

    def p_visible(self):
        return self.host.sheet_visible(self.name)

    def s_visible(self, v):
        v = default_value(v)
        state = to_long(v) if not isinstance(v, bool) else -1 if v else 0
        if state != -1 and sum(self.host.sheet_visible(n) == -1 for n in
                               self.host.sheet_names()
                               if n != self.name) == 0:
            raise VbaError(1004, "A workbook must contain at least one "
                                 "visible worksheet.")
        self.host.set_sheet_visible(self.name, state)

    def p_type(self):
        return -4167

    def p_parent(self):
        return self.app.workbook

    def p_comments(self, index=MISSING):
        from .range_more import Comments
        c = Comments(self.app, self.name)
        return c if index is MISSING else c.m_item(index)

    p_commentsthreaded = p_comments

    def p_hyperlinks(self, index=MISSING):
        from .range_more import Hyperlinks
        h = Hyperlinks(self.app, self.name)
        return h if index is MISSING else h.m_item(index)

    def p_names(self, index=MISSING):
        return self.app.workbook.p_names(index)

    def m_chartobjects(self, index=MISSING):
        from .excel_charts import ChartObjects
        c = ChartObjects(self.app, self.name)
        return c if index is MISSING else c.m_item(index)

    p_chartobjects = m_chartobjects

    def p_shapes(self, index=MISSING):
        from .excel_charts import Shapes
        s = Shapes(self.app, self.name)
        return s if index is MISSING else s.m_item(index)

    def p_pagesetup(self):
        store = self.host.store_of(self.name)
        if "page" not in store:
            store["page"] = Loose("PageSetup")
        return store["page"]

    def p_tab(self):
        store = self.host.store_of(self.name)
        if "tab" not in store:
            store["tab"] = Loose("Tab")
        return store["tab"]

    def p_outline(self):
        return Loose("Outline")

    p_protection = p_customproperties = p_outline

    def p_querytables(self, index=MISSING):
        q = QueryTables(self)
        return q if index is MISSING else q.default_get([index])

    # the filter
    def p_autofiltermode(self):
        return self.host.filter(self.name) is not None

    def s_autofiltermode(self, v):
        if not to_bool(v) and self.host.filter(self.name):
            self.host.set_filter(self.name, None)

    def p_filtermode(self):
        f = self.host.filter(self.name)
        return bool(f and any(f.get("hidden", {}).values()))

    def p_autofilter(self):
        return AutoFilter(self) if self.host.filter(self.name) else NOTHING

    def m_showalldata(self):
        f = copy.deepcopy(self.host.filter(self.name))
        if not self.p_filtermode():
            raise VbaError(1004, "ShowAllData method of Worksheet class "
                                 "failed")
        f["hidden"] = {}
        self.host.set_filter(self.name, f)
        return True

    # copying
    def m_copy(self, before=MISSING, after=MISSING):
        where = before if before is not MISSING else after
        if where is MISSING:
            book = self.app.p_workbooks().m_add().app
            old = book.host.sheet_names()[0]
            new = self._copy_into(book, 0, fresh=True)
            book.host.delete_sheet(old)
            if new != self.name:
                book.sheet_object(new).s_name(self.name)
            book.host.dirty = True
            book.activate_sheet(self.name)
            return True
        target = where.app
        names = target.host.sheet_names()
        idx = names.index(where.name) + (before is MISSING)
        target.activate_sheet(self._copy_into(target, idx))
        return True

    def _copy_into(self, target, idx, fresh=False):
        names = [n.lower() for n in target.host.sheet_names()]
        new, n = self.name, 1
        while new.lower() in names:
            n += 1
            new = f"{self.name} ({n})"
        src, dst = self.host, target.host
        dst.add_sheet(new, idx)
        nr, nc = src.used_extent(self.name)
        dst.set_sources(new, [
            (r, c, src.source(self.name, r, c)) for r in range(nr)
            for c in range(nc) if src.source(self.name, r, c)])
        looks = {}
        for r in range(nr):
            for c in range(nc):
                f = src.get_format(self.name, r, c)
                if f:
                    looks.setdefault(repr(sorted(f.items(), key=str)),
                                     (f, []))[1].append((r, c))
        for f, cells in looks.values():
            apply_look(dst, new, cells, f)
        for c in range(nc):
            w = src.column_width(self.name, c)
            if abs(w - dst.column_width(new, c)) > 0.2:
                dst.set_column_width(new, c, w)
        for b in list(src.merged(self.name)):
            dst.merge(new, *b)
        return new

    def m_move(self, before=MISSING, after=MISSING):
        where = before if before is not MISSING else after
        if where is MISSING or where.app is not self.app:
            self.m_copy(before, after)
            self.host.delete_sheet(self.name)
            return True
        names = self.host.sheet_names()
        i, j = names.index(self.name), names.index(where.name)
        j += before is MISSING
        self.host.move_sheet(self.name, j - (i < j))
        return True

    def m_exportasfixedformat(self, type, filename=MISSING, *a, **kw):
        name = self.name if filename is MISSING else to_str(filename)
        path = self.app.path(name)
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            self.host.export_pdf(self.name, path)
        except NotImplementedError:
            raise VbaError(1004, "Saving as PDF from a macro needs the "
                                 "kSheet window")
        return True

    def m_saveas(self, filename, *a, **kw):
        return self.app.workbook.m_saveas(filename, *a)

    def m_cleararrows(self, *a, **kw):
        return True

    m_resetallpagebreaks = m_printpreview = m_setbackgroundpicture = \
        m_circleinvalid = m_clearcircles = m_checkspelling = m_cleararrows


def apply_look(host, sheet, cells, f):
    """Give *cells* the look *f* that get_format returned."""
    props = {k: v for k, v in f.items() if not k.startswith("b_")}
    if props:
        host.set_format(sheet, cells, props)
    looks = {}
    for k, v in f.items():
        if k.startswith("b_"):
            looks.setdefault(repr(v), (v, []))[1].append(k[2:])
    for v, sides in looks.values():
        host.set_format(sheet, cells, {"borders": {"sides": tuple(sides),
                                                   **v}})


class AutoFilter(VbaObject):
    def __init__(self, ws):
        self.ws = ws

    def p_range(self):
        f = self.ws.host.filter(self.ws.name)
        return self.ws.p_cells()._sub(f["r1"], f["c1"], f["r2"], f["c2"])

    def p_filters(self, index=MISSING):
        f = self.ws.host.filter(self.ws.name)
        fl = [Loose("Filter", on=bool(f["hidden"].get(str(c))))
              for c in range(f["c1"], f["c2"] + 1)]
        if index is not MISSING:
            return fl[to_long(index) - 1]
        from .objects import Collection
        out = Collection()
        for x in fl:
            out.m_add(x)
        return out

    def p_filtermode(self):
        return self.ws.p_filtermode()

    def m_showalldata(self):
        return self.ws.m_showalldata()

    def m_applyfilter(self):
        return True

    def p_sort(self):
        return self.ws.p_sort()


class QueryTables(VbaObject):
    """QueryTables.Add("TEXT;path", cell).Refresh: a text file read into
    the sheet.  Web and database queries are not supported."""

    def __init__(self, ws):
        self.ws = ws

    def p_count(self):
        return 0

    def iterate(self):
        return []

    def default_get(self, args=()):
        raise VbaError(9)

    def m_add(self, connection, destination, sql=MISSING):
        text = to_str(connection)
        if not text.upper().startswith("TEXT;"):
            raise VbaError(1004, "Web and database queries are not "
                                 "supported in kSheet; text files are")
        return QueryTable(self.ws, text[5:], destination)


class QueryTable(Loose):
    def __init__(self, ws, path, dest):
        super().__init__("QueryTable")
        self.ws, self.path, self.dest = ws, path, dest

    def get_member(self, name, args=(), kwargs=None):
        if name == "refresh":
            return self._refresh()
        if name == "delete":
            return True
        if name in ("resultrange", "destination"):
            return self.dest
        return super().get_member(name, args, kwargs)

    def _refresh(self):
        from .excel_books import read_text
        sep = next((ch for key, ch in (
            ("textfiletabdelimiter", "\t"),
            ("textfilesemicolondelimiter", ";"),
            ("textfilecommadelimiter", ","),
            ("textfilespacedelimiter", " "))
            if to_bool(self.values.get(key, False) or False)), None)
        other = self.values.get("textfileotherdelimiter")
        if other:
            sep = to_str(other)[:1]
        path = self.ws.app.path(self.path)
        if not os.path.isfile(path):
            raise VbaError(1004, f"Excel cannot find the text file "
                                 f"{path}")
        cells = read_text(path, sep)
        r0, c0 = self.dest.box[:2]
        self.dest.host.set_sources(self.dest.sheet, [
            (r + r0, c + c0, t) for (r, c), t in sorted(cells.items())])
        return True


# ── Application ──────────────────────────────────────────────────────
def _shared(name):
    """An Application setting all the open workbooks have in common."""
    return property(lambda self: self.root._state[name],
                    lambda self, v: self.root._state.__setitem__(name, v))


class AppMore:
    clipboard = _shared("clipboard")
    last_find = _shared("last_find")
    active_chart = _shared("active_chart")
    display_alerts = _shared("display_alerts")
    enable_events = _shared("enable_events")

    def start(self, root=None):
        self.root = root or self
        self.books = [self]
        self.current = self             # the active workbook's application
        self.made = 0
        self._state = {"clipboard": None, "last_find": None,
                       "active_chart": None, "display_alerts": True,
                       "enable_events": True}
        self._window = Loose("Window", zoom=100, displaygridlines=True,
                             displayheadings=True, freezepanes=False,
                             splitrow=0, splitcolumn=0, scrollrow=1,
                             scrollcolumn=1, windowstate=-4137, view=1,
                             displayworkbooktabs=True, visible=True)
        self._files = None
        self.has_events = False

    # other workbooks
    def add_book(self, host):
        app = type(self)(host, self.root)
        app.interp = self.root.interp
        self.root.books.append(app)
        self.root.current = app
        self.root.host.book_opened(app)
        return app

    def close_book(self, app):
        if app in self.books:
            self.books.remove(app)
        if self.current is app:
            self.current = self.books[-1]

    # files
    @property
    def files(self):
        it = self.root.interp
        if it is not None and getattr(it, "files", None) is not None:
            return it.files
        if self.root._files is None:
            from .fileio import FileTable
            self.root._files = FileTable()
        return self.root._files

    def path(self, p):
        return self.files.path(p)

    def new_object(self, typ):
        from .filesystem import create
        return create(self, typ)

    def p_filedialog(self, filedialogtype):
        from .filesystem import FileDialog
        return FileDialog(self, to_long(filedialogtype))

    def m_getopenfilename(self, filefilter=MISSING, filterindex=MISSING,
                          title=MISSING, buttontext=MISSING,
                          multiselect=False):
        from .filesystem import parse_filter
        multi = multiselect is not MISSING and to_bool(multiselect)
        got = self.root.host.pick_files(
            "open", "Open" if title is MISSING else to_str(title),
            [] if filefilter is MISSING else parse_filter(filefilter), "",
            multi)
        if not got:
            return False
        return VbaArray.from_list(list(got), 1) if multi else got[0]

    def m_getsaveasfilename(self, initialfilename=MISSING,
                            filefilter=MISSING, filterindex=MISSING,
                            title=MISSING, buttontext=MISSING):
        from .filesystem import parse_filter
        got = self.root.host.pick_files(
            "save", "Save As" if title is MISSING else to_str(title),
            [] if filefilter is MISSING else parse_filter(filefilter),
            "" if initialfilename is MISSING else to_str(initialfilename),
            False)
        return got[0] if got else False

    def follow(self, address, sub):
        """Follow a hyperlink: to a place in the workbook only."""
        if address:
            raise VbaError(1004, "Opening web pages and files from a "
                                 "macro is not allowed in kSheet")
        self.make_range(self.host.active_sheet(), sub).m_select()
        return True

    # timers
    def m_ontime(self, earliesttime, procedure, latesttime=MISSING,
                 schedule=True):
        name = to_str(procedure).rpartition("!")[2].strip("'")
        if schedule is not MISSING and not to_bool(schedule):
            self.root.host.ontime(0, name, cancel=True)
            return True
        when = to_date(earliesttime)
        now = _dt.datetime.now()
        if when.year < 1901:                    # a time of day
            when = now.replace(hour=when.hour, minute=when.minute,
                               second=when.second, microsecond=0)
            if when < now - _dt.timedelta(minutes=1):
                when += _dt.timedelta(days=1)
        self.root.host.ontime(max((when - now).total_seconds(), 0.0), name)
        return True

    def m_wait(self, time_):
        """Pause until *time_*, a minute at most."""
        when = to_date(time_)
        end = time.monotonic() + min(max(
            (when - _dt.datetime.now()).total_seconds(), 0.0), 60.0)
        it = self.root.interp
        check = getattr(it, "abort_check", None)
        while time.monotonic() < end:
            self.root.host.doevents()
            if check is not None and check():
                break
            time.sleep(min(0.02, max(end - time.monotonic(), 0)))
        return True

    # windows and bars
    def p_activewindow(self):
        return self.root._window

    def p_windows(self, index=MISSING):
        return self.root._window

    def p_commandbars(self, *a):
        return Loose("CommandBars")

    def p_vbe(self):
        raise VbaError(1004, "Programmatic access to Visual Basic Project "
                             "is not trusted")

    def p_addins(self, *a):
        return Loose("AddIns")

    p_comaddins = p_autocorrect = p_errorcheckingoptions = p_speech = \
        p_recentfiles = p_defaultwebOptions = p_assistant = p_dialogs = \
        p_languagesettings = p_addins

    def p_activechart(self):
        return self.active_chart or NOTHING

    def p_charts(self, *a):
        c = _Charts(self)
        return c if not a else c.default_get(a)

    def p_names(self, index=MISSING):
        return self.current.workbook.p_names(index)

    def p_ready(self):
        return True

    def p_hwnd(self):
        return 0

    def p_build(self):
        return 16000

    def p_defaultfilepath(self):
        return self.files.cwd

    def p_calculationstate(self):
        return 0

    def p_interactive(self):
        return True

    def p_left(self):
        return self.root.host.window_box()[0]

    def p_top(self):
        return self.root.host.window_box()[1]

    def p_width(self):
        return self.root.host.window_box()[2]

    def p_height(self):
        return self.root.host.window_box()[3]

    p_usablewidth, p_usableheight = p_width, p_height

    def p_displayformulabar(self):
        return True

    p_displaystatusbar = p_displayscrollbars = p_displayformulabar

    def p_sheetsinnewworkbook(self):
        return 1

    def p_mailsystem(self):
        return 0

    def p_libraryPath(self):
        return ""

    p_librarypath = p_startuppath = p_templatespath = p_libraryPath

    def m_undo(self, *a, **kw):
        return True

    def p_activeprinter(self):
        return ""

    def p_findformat(self):
        return Loose("CellFormat")

    p_replaceformat = p_spellingoptions = p_findformat

    m_repeat = m_sendkeys = m_macrooptions = m_registerxll = \
        m_onundo = m_onrepeat = m_checkabort = m_help = \
        m_registerfunction = m_undo

    def m_cleancopy(self):
        return True

    def m_centimeterstopoints(self, x):
        return float(default_value(x)) * 72 / 2.54

    def m_inchestopoints(self, x):
        return float(default_value(x)) * 72


class _Charts(VbaObject):
    """Charts.Add: kSheet has no chart sheets, so the chart goes on the
    active sheet (where .Location usually puts it anyway)."""

    def __init__(self, app):
        self.app = app

    def p_count(self):
        return 0

    def iterate(self):
        return []

    def default_get(self, args=()):
        raise VbaError(9)

    def m_add(self, *a, **kw):
        from .excel_charts import Shapes
        app = self.app.current
        return Shapes(app, app.host.active_sheet()).m_addchart2().p_chart()

    m_add2 = m_add
