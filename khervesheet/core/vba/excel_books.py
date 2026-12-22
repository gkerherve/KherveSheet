"""Workbooks for macros: the one the macro lives in, and others it opens
or makes (Workbooks.Open / Add), each an ``Application`` of its own over
an in-memory engine workbook, so its sheets and ranges just work.

An opened file is saved by writing the cells and formats that changed
into the original, so what kSheet does not model stays in it.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os

from .engine_host import EngineHost
from .objects import VbaObject
from .values import (MISSING, NOTHING, VbaArray, VbaError, default_value, to_bool,
                     to_long, to_str)

_FORMATS = {6: ".csv", 22: ".csv", 24: ".csv", 23: ".csv", 62: ".csv",
            51: ".xlsx", 52: ".xlsm", 56: ".xls", 50: ".xlsb",
            -4158: ".txt", 20: ".txt", 21: ".txt", 42: ".txt",
            -4143: ".xlsx", 61: ".xlsx"}


class BookHost(EngineHost):
    """A workbook a macro opened or made."""

    def __init__(self, workbook, name, path="", layout=None, sep=None):
        super().__init__(workbook, name)
        self.path = path
        self.sep = sep                          # a .csv / .txt file
        self.dirty = False
        self.loaded = {}                        # sheet object → sources
        self.given = {}                         # (sheet, r, c) → format
        self.touched = set()                    # (sheet, r, c) reformatted
        for s in (layout or {}).get("sheets", []):
            for r, c, fmt in s.get("formats") or []:
                self.given[(s["name"], r, c)] = fmt
        for s in workbook.sheets:
            s._file_name = s.name
            self.loaded[s] = dict(s.sources)

    def get_format(self, sheet, r, c):
        out = from_cell_format(self.given.get((sheet, r, c)) or {})
        out.update(self.formats.get((sheet, r, c), {}))
        return out

    def set_format(self, sheet, cells, props):
        self.dirty = True
        self.touched.update((sheet, r, c) for r, c in cells)
        super().set_format(sheet, cells, props)

    def clear_formats(self, sheet, cells):
        self.touched.update((sheet, r, c) for r, c in cells)
        for r, c in cells:
            self.given.pop((sheet, r, c), None)
        super().clear_formats(sheet, cells)

    def set_sources(self, sheet, cells):
        self.dirty = True
        super().set_sources(sheet, cells)

    def workbook_path(self):
        return self.path

    def rename_sheet(self, old, new):
        super().rename_sheet(old, new)
        for d in (self.formats, self.given):
            for k in [k for k in d if k[0] == old]:
                d[(new,) + k[1:]] = d.pop(k)
        self.touched = {((new,) + k[1:]) if k[0] == old else k
                        for k in self.touched}

    # ── writing ──────────────────────────────────────────────────────
    def save(self):
        if not self.path:
            raise VbaError(1004, "This workbook has no file yet: use "
                                 "SaveAs")
        self.write(self.path, self.path)
        self.dirty = False

    def saved_as(self, path, copy=False):
        self.write(path, self.path)
        if not copy:
            self.path, self.name = path, os.path.basename(path)
            self.dirty = False

    def write(self, path, original=""):
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".csv", ".txt", ".tsv", ".prn"):
                write_text(self, self.active_sheet(), path,
                           "," if ext == ".csv" else "\t")
                return
            data = self.to_xlsx(original if ext in (".xlsx", ".xlsm") else
                                "", ext)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
        except FileNotFoundError:
            raise VbaError(1004, f"The folder of '{path}' does not exist.")
        except PermissionError:
            raise VbaError(1004, f"Cannot write to '{path}'.")

    def to_xlsx(self, original="", ext=".xlsx") -> bytes:
        import io

        import openpyxl
        from ..xlsx import apply_format, write_xlsx
        same = os.path.splitext(original)[1].lower() == ext and \
            os.path.isfile(original)
        if not same:
            sheets = {}
            for s in self.wb.sheets:
                keys = {k for k in list(self.formats) + list(self.given)
                        if k[0] == s.name}
                sheets[s.name] = {
                    "formats": [[r, c, to_cell_format(
                        self.get_format(s.name, r, c))]
                        for _s, r, c in sorted(keys)],
                    "widths": [[c, w * 7.0 + 5] for (n, c), w in
                               self.widths.items() if n == s.name]}
            return write_xlsx(self.wb, {"sheets": sheets, "charts": [
                {**spec, "sheet": s.name} for s in self.wb.sheets
                for spec in self.charts(s.name)]})
        book = openpyxl.load_workbook(original, keep_vba=ext == ".xlsm")
        kept = {getattr(s, "_file_name", None) for s in self.wb.sheets}
        for title in list(book.sheetnames):
            if title not in kept:
                del book[title]
        for i, s in enumerate(self.wb.sheets):
            old_name = getattr(s, "_file_name", None)
            ws = book[old_name] if old_name in book.sheetnames else \
                book.create_sheet(s.name)
            if ws.title != s.name:
                ws.title = s.name
            was = self.loaded.get(s, {})
            for key in set(was) | set(s.sources):
                new = s.sources.get(key, "")
                if new != was.get(key, ""):
                    _put(ws, s, key, new, self.wb)
            for n, r, c in self.touched:
                if n == s.name:
                    apply_format(ws.cell(r + 1, c + 1), to_cell_format(
                        self.get_format(n, r, c)))
            book.move_sheet(ws, i - book.index(ws))
        from ..names import from_openpyxl, into_openpyxl
        if from_openpyxl(book) != self.wb.defined_names:
            for n in list(book.defined_names):
                if not n.startswith("_xlnm"):
                    del book.defined_names[n]
            into_openpyxl(self.wb.defined_names, book)
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()


def _put(ws, sheet, key, source, wb):
    """One changed cell into an openpyxl sheet."""
    from openpyxl.cell.cell import MergedCell

    from ..tables import file_form
    from ..xlsx import (_formula_for_excel, _is_excel_compatible,
                        _typed_value)
    cell = ws.cell(key[0] + 1, key[1] + 1)
    if isinstance(cell, MergedCell):
        return
    if source.startswith("=") and _is_excel_compatible(source):
        cell.value = _formula_for_excel(file_form(
            source, wb.all_tables(), sheet, *key))
    elif source.startswith("="):
        cell.value = _typed_value(sheet.texts.get(key, "")) or None
    else:
        cell.value = _typed_value(source) if source else None


_PLAIN = ("bold", "italic", "underline", "font_size", "font_family",
          "font_color", "bg", "wrap_text", "indent", "rotation")
_WIDTH = {"thin": 1.0, "medium": 2.0, "thick": 3.0}


def to_cell_format(f: dict) -> dict:
    """A host format → the shared one (CellFormat.to_dict keys)."""
    out = {k: f[k] for k in _PLAIN if f.get(k) is not None}
    if f.get("halign") or f.get("valign"):
        out["alignment"] = {"left": 1, "right": 2, "center": 4}.get(
            f.get("halign"), 1) | {"top": 32, "bottom": 64}.get(
            f.get("valign"), 128)
    code = f.get("excel_number_format")
    if code:
        from ..xlsx import number_format_from_xl
        nf = number_format_from_xl(code)
        if nf:
            out["number_format"] = nf
    for side in ("top", "bottom", "left", "right"):
        b = f.get("b_" + side)
        if b:
            out["b_" + side] = {"style": b.get("line", 1),
                                "color": b.get("color") or "#000000",
                                "width": _WIDTH.get(b.get("style"), 1.0)}
    return out


def from_cell_format(d: dict) -> dict:
    out = {k: d[k] for k in _PLAIN if d.get(k) is not None}
    a = d.get("alignment")
    if isinstance(a, int):
        h = {1: "left", 2: "right", 4: "center"}.get(a & 7)
        if h:
            out["halign"] = h
        if a & 96:
            out["valign"] = "top" if a & 32 else "bottom"
    if d.get("number_format"):
        from ..xlsx import _convert_number_format
        out["excel_number_format"] = _convert_number_format(
            d["number_format"])
    for side in ("top", "bottom", "left", "right"):
        b = d.get("b_" + side)
        if isinstance(b, dict):
            w = float(b.get("width") or 1)
            out["b_" + side] = {
                "style": "thin" if w <= 1 else "medium" if w <= 2
                else "thick", "color": b.get("color"),
                "line": int(b.get("style") or 1)}
    return out


def write_text(host, sheet, path, sep):
    import csv
    nr, nc = host.used_extent(sheet)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=sep)
        for r in range(nr):
            w.writerow([host.text(sheet, r, c) or "" for c in range(nc)])


def read_text(path, sep=None):
    """A delimited text file as {(r, c): text}."""
    import csv
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
    if sep is None:
        head = text[:4000]
        sep = max(",;\t", key=head.count) if not path.lower().endswith(
            ".csv") or head.count(",") == 0 else ","
    rows = csv.reader(text.splitlines(), delimiter=sep)
    return {(r, c): v for r, row in enumerate(rows)
            for c, v in enumerate(row) if v != ""}


def open_book(path, delimiter=None) -> BookHost:
    from ..engine import Workbook as Engine
    ext = os.path.splitext(path)[1].lower()
    name = os.path.basename(path)
    wb = Engine()
    if ext in (".csv", ".txt", ".tsv", ".prn"):
        title = os.path.splitext(name)[0][:31] or "Sheet1"
        wb.add_sheet(title)
        wb.load({title: read_text(path, delimiter)})
        return BookHost(wb, name, path, sep=delimiter or ",")
    if ext not in (".xlsx", ".xlsm", ".xltx", ".xltm", ".xlam"):
        raise VbaError(1004, f"Workbooks.Open: kSheet macros open .xlsx, "
                             f".xlsm, .csv and .txt files, not "
                             f"'{ext or name}'")
    from ..names import from_list
    from ..xlsx import read_xlsx
    with open(path, "rb") as fh:
        try:
            data = read_xlsx(fh.read())
        except Exception as exc:
            raise VbaError(1004, f"'{name}' could not be read: {exc}")
    for s in data["sheets"]:
        wb.add_sheet(s["name"])
    wb.defined_names.update(from_list(data.get("names")))
    wb.load({s["name"]: {(r, c): t for r, c, t in s["cells"]}
             for s in data["sheets"]},
            {s["name"]: s.get("tables") or [] for s in data["sheets"]})
    return BookHost(wb, name, path, data)


# ── the objects ──────────────────────────────────────────────────────
class Workbook(VbaObject):
    IGNORED_SETS = frozenset({
        "checkcompatibility", "updatelinks", "precisionasdisplayed",
        "date1904", "conflictresolution", "title", "author", "keepchangehistory",
        "showpivottablefieldlist", "removepersonalinformation",
        "forcefullcalculation", "defaulttablestyle", "readonlyrecommended",
        "password", "writepassword", "displaydrawingobjects",
        "enableautorecover", "saveLinkvalues", "savelinkvalues"})

    def __init__(self, app):
        self.app = app

    def type_name(self):
        return "Workbook"

    def same_as(self, other):
        return isinstance(other, Workbook) and other.app is self.app

    def p_name(self):
        return self.app.host.workbook_name()

    default_name = p_name

    def default_get(self, args=()):
        return self.p_name()

    def p_codename(self):
        return "ThisWorkbook"

    def p_fullname(self):
        path = self.app.host.workbook_path()
        return path or self.p_name()

    p_fullnameurlencoded = p_fullname

    def p_path(self):
        path = self.app.host.workbook_path()
        return os.path.dirname(path) if path else ""

    def p_worksheets(self, index=MISSING):
        from .excel import Sheets
        s = Sheets(self.app)
        return s if index is MISSING else s.m_item(index)

    p_sheets = p_worksheets

    def p_charts(self, index=MISSING):
        from .excel import _Empty
        c = _Empty("Charts")
        return c if index is MISSING else c.default_get([index])

    def p_activesheet(self):
        return self.app.sheet_object(self.app.host.active_sheet())

    def p_activechart(self):
        return self.app.active_chart or NOTHING

    def p_names(self, index=MISSING):
        from .excel_names import Names
        n = Names(self.app)
        return n if index is MISSING else n.m_item(index)

    def p_application(self):
        return self.app.root

    p_parent = p_application

    def p_saved(self):
        return not getattr(self.app.host, "dirty", True)

    def s_saved(self, v):
        if hasattr(self.app.host, "dirty"):
            self.app.host.dirty = not to_bool(v)

    def p_readonly(self):
        return False

    p_hasvbproject = p_protectstructure = p_isaddin = p_readonly

    def p_fileformat(self):
        return {".csv": 6, ".xlsm": 52}.get(
            os.path.splitext(self.p_name())[1].lower(), 51)

    def p_vbproject(self):
        raise VbaError(1004, "Programmatic access to Visual Basic Project "
                             "is not trusted")

    def p_styles(self, *a):
        from .excel import _Loose
        return _Loose("Style" if a else "Styles")

    def p_builtindocumentproperties(self, *a):
        from .excel import _Loose
        return _Loose("DocumentProperty")

    p_customdocumentproperties = p_builtindocumentproperties
    p_theme = p_tablestyles = p_customviews = p_builtindocumentproperties

    def p_windows(self, *a):
        return self.app.root.p_activewindow()

    def p_connections(self, *a):
        from .excel import _Empty
        return _Empty("Connections")

    def p_excel8compatibilitymode(self):
        return False

    p_protectwindows = p_hasroutingslip = p_multiuserediting = \
        p_excel8compatibilitymode

    def p_colors(self, index=MISSING):
        from .excel_range import PALETTE, hex_to_color
        if index is MISSING:
            return VbaArray.from_list([hex_to_color("#" + h)
                                       for h in PALETTE], 1)
        i = to_long(index)
        if not 1 <= i <= len(PALETTE):
            raise VbaError(9)
        return hex_to_color("#" + PALETTE[i - 1])

    def m_pivotcaches(self, *a):
        raise VbaError(1004, "Pivot tables are not supported in kSheet")

    def m_linksources(self, *a):
        from .values import EMPTY
        return EMPTY

    def m_save(self):
        self.app.host.save()
        return True

    def m_saveas(self, filename=MISSING, fileformat=MISSING, *a, **kw):
        self._save_to(filename, fileformat, copy=False)

    def m_savecopyas(self, filename=MISSING):
        self._save_to(filename, MISSING, copy=True)

    def _save_to(self, filename, fileformat, copy):
        app = self.app
        name = self.p_name() if filename is MISSING else to_str(filename)
        path = app.path(name)
        ext = os.path.splitext(path)[1].lower()
        want = _FORMATS.get(to_long(fileformat)) \
            if fileformat is not MISSING else None
        if ext not in (".xlsx", ".xlsm", ".csv", ".txt", ".ksheet", ".tsv",
                       ".xls", ".xlsb", ".prn"):
            path += want or ".xlsx"
            ext = os.path.splitext(path)[1].lower()
        if ext in (".xls", ".xlsb"):
            raise VbaError(1004, "kSheet cannot write .xls or .xlsb files: "
                                 "save as .xlsx or .xlsm")
        if os.path.exists(path) and not copy and \
                app.display_alerts and app.root.host.msgbox(
                    f"A file named '{os.path.basename(path)}' already "
                    f"exists in this location. Do you want to replace it?",
                    4 | 48, "Microsoft Excel") != 6:
            raise VbaError(1004, "Method 'SaveAs' of object '_Workbook' "
                                 "failed")
        try:
            app.host.saved_as(path, copy)
        except NotImplementedError:
            raise VbaError(1004, "This workbook cannot be saved from a "
                                 "macro here")
        except OSError as exc:
            raise VbaError(1004, str(exc))

    def m_close(self, savechanges=MISSING, filename=MISSING, *a):
        app = self.app
        if app is app.root:
            return True             # its window stays: the macro is in it
        if savechanges is not MISSING and to_bool(savechanges):
            if filename is not MISSING:
                self.m_saveas(filename)
            elif app.host.path:
                app.host.save()
            else:
                raise VbaError(1004, "This workbook has no file yet: use "
                                     "SaveAs")
        app.root.close_book(app)
        return True

    def m_activate(self):
        self.app.root.current = self.app
        return True

    def m_exportasfixedformat(self, type, filename=MISSING, *a, **kw):
        return self.p_activesheet().m_exportasfixedformat(type, filename)

    def m_protect(self, *a, **kw):
        return True

    m_unprotect = m_refreshall = m_printout = m_changefileaccess = \
        m_updatelink = m_breaklink = m_printpreview = m_newwindow = \
        m_runautomacros = m_protect


class Workbooks(VbaObject):
    def __init__(self, app):
        self.app = app.root

    def p_count(self):
        return len(self.app.books)

    def default_get(self, args=()):
        return self.m_item(args[0]) if args else self

    def m_item(self, index):
        index = default_value(index)
        books = self.app.books
        if isinstance(index, str):
            for a in books:
                n = a.host.workbook_name().lower()
                if index.lower() in (n, os.path.splitext(n)[0]):
                    return a.workbook
            raise VbaError(9)
        i = to_long(index)
        if not 1 <= i <= len(books):
            raise VbaError(9)
        return books[i - 1].workbook

    def iterate(self):
        return [a.workbook for a in self.app.books]

    def m_open(self, filename, updatelinks=MISSING, readonly=MISSING,
               format=MISSING, password=MISSING, *a, **kw):
        return self._open(filename, None)

    def _open(self, filename, delimiter):
        path = self.app.path(filename)
        for a in self.app.books:
            if a.host.workbook_path() and os.path.abspath(
                    a.host.workbook_path()) == path:
                self.app.current = a
                return a.workbook
        if not os.path.isfile(path):
            raise VbaError(1004, f"Sorry, we couldn't find {path}. Is it "
                                 f"possible it was moved, renamed or "
                                 f"deleted?")
        return self.app.add_book(open_book(path, delimiter)).workbook

    def m_opentext(self, filename, origin=MISSING, startrow=MISSING,
                   datatype=MISSING, textqualifier=MISSING,
                   consecutivedelimiter=MISSING, tab=False, semicolon=False,
                   comma=False, space=False, other=False,
                   otherchar=MISSING, *a, **kw):
        for flag, ch in ((tab, "\t"), (semicolon, ";"), (comma, ","),
                         (space, " ")):
            if flag is not MISSING and to_bool(flag):
                return self._open(filename, ch)
        if other is not MISSING and to_bool(other):
            return self._open(filename, to_str(otherchar)[:1])
        return self._open(filename, None)

    def m_add(self, template=MISSING):
        from ..engine import Workbook as Engine
        wb = Engine()
        wb.add_sheet("Sheet1")
        self.app.made += 1
        return self.app.add_book(BookHost(
            wb, f"Book{self.app.made + 1}")).workbook

    def m_close(self):
        for a in list(self.app.books[1:]):
            a.workbook.m_close()
        return True
