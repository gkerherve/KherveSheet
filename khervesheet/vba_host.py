"""The workbook window as a host for VBA macros (core.vba.excel.Host):
cell reads and writes, formats, sheets, the selection, MsgBox and
InputBox, all on the live grid.

Every change a macro makes goes on the undo stack inside one macro step
("Run macro X"), so a single Ctrl+Z takes the whole run back.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QApplication, QInputDialog, QMessageBox,
                             QTableWidgetItem, QTableWidgetSelectionRange)

from .core.values import BLANK
from .core.vba.excel import Host
from .core.vba.values import VbaError
from .vba_host_more import HostMore

_PX_PER_CHAR = 7.0          # Excel column width (characters) → pixels


def _qt_align(halign, valign=None):
    v = {"top": Qt.AlignTop, "bottom": Qt.AlignBottom}.get(
        valign, Qt.AlignVCenter)
    h = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter,
         "right": Qt.AlignRight}.get(halign)
    if h is None:
        return None if valign in (None, "center") else int(v)
    return int(h | v)


def _valign(flags):
    if flags is None:
        return None
    return "top" if int(flags) & Qt.AlignTop else \
        "bottom" if int(flags) & Qt.AlignBottom else None


def _halign(flags):
    if flags is None:
        return None
    flags = int(flags)
    if flags & Qt.AlignHCenter:
        return "center"
    if flags & Qt.AlignRight:
        return "right"
    if flags & Qt.AlignLeft:
        return "left"
    return None


class DesktopHost(HostMore, Host):
    def __init__(self, win):
        self.win = win
        self.wb = win._workbook
        self._pending = {}          # sheet widget → (old, new)
        self._charts = {}           # sheet widget → [[chart, was, spec]]
        self._label = None          # the undo step to open, if needed
        self._open = False
        self.started = False
        self._tables_before = {}    # sheet widget → tables at the start
        self._moving = False        # cells being shifted: no AutoExpansion

    # ── run bracket ──────────────────────────────────────────────────
    @property
    def undo(self):
        """The undo stack, with the macro's step open on it."""
        self.touch()
        return getattr(self.win, "_undo_stack", None)

    def touch(self):
        """The run is about to change something: open its undo step (one
        that changes nothing leaves none)."""
        stack = getattr(self.win, "_undo_stack", None)
        if self._label and not self._open and stack is not None:
            self._open = True
            stack.beginMacro(self._label)

    def begin(self, label):
        self._label = label
        self.started = True
        from .tables_ui import snapshot
        self._tables_before = {s: snapshot(s) for s in self.wb.all_sheets()}

    def end(self):
        self.flush()
        self._flush_tables()
        self.flush_charts()
        if self._open:
            self.win._undo_stack.endMacro()
        self._open = False
        self._label = None
        self._charts = {}
        self.started = False
        for s in self.wb.all_sheets():
            s.table.viewport().update()

    def flush(self):
        """Record the cell writes so far as one undo step per sheet."""
        if not self._pending:
            return
        from .ai_tools import _BulkWriteUndo
        for sheet, (old, new) in self._pending.items():
            if self.undo is not None and new:
                cmd = _BulkWriteUndo(sheet, old, new)
                cmd.setText("Macro: edit cells")
                self.undo.push(cmd)
        self._pending = {}

    def _flush_tables(self):
        """One undo step per sheet whose tables the run changed."""
        from .tables_ui import TablesCmd, rows, snapshot
        for s in self.wb.all_sheets():
            before = self._tables_before.get(s, [])
            after = snapshot(s)
            if after != before:
                rows(s)
                if self.undo is not None:
                    self.undo.push(TablesCmd(s, before, after,
                                             "Macro: table"))
        self._tables_before = {}

    # ── Excel tables ─────────────────────────────────────────────────
    def tables(self, sheet):
        return self._sheet(sheet)._tables

    def all_tables(self):
        return [(n, t) for _s, n, t in self.wb.all_tables()]

    def tables_changed(self, sheet, gone=()):
        from .tables_ui import refresh
        s = self._sheet(sheet)
        from .core.tables import sync_columns
        for t in s._tables:
            sync_columns(t, s.cell_text)
        refresh(s, gone)

    def formulas(self, sheet):
        s = self._sheet(sheet)
        return [(r, c, f) for (r, c), f in sorted(s._cell_formulas.items())]

    def insert_cells(self, sheet, r1, c1, r2, c2, shift):
        self._moving = True
        try:
            super().insert_cells(sheet, r1, c1, r2, c2, shift)
        finally:
            self._moving = False

    def delete_cells(self, sheet, r1, c1, r2, c2, shift):
        self._moving = True
        try:
            super().delete_cells(sheet, r1, c1, r2, c2, shift)
        finally:
            self._moving = False

    # ── sheets ───────────────────────────────────────────────────────
    def _sheet(self, name):
        s = self.wb.sheet_by_name(name)
        if s is None:
            raise VbaError(9)
        return s

    def sheet_names(self):
        return self.wb.sheet_names()

    def active_sheet(self):
        s = self.wb.current_sheet()
        return self.wb.name_of_sheet(s) if s is not None else \
            self.sheet_names()[0]

    def activate_sheet(self, name):
        self.wb.tabs.setCurrentWidget(self._sheet(name))

    def add_sheet(self, name=None, index=None):
        self.flush()
        names = self.sheet_names()
        n = len(names) + 1
        while name is None or name in names:
            name = f"Sheet{n}"
            n += 1
        s = self.wb.add_sheet(name)
        if index is not None:
            target = self.wb.all_sheets()
            if index < len(target) - 1:
                tabs = self.wb.tabs
                tabs.tabBar().moveTab(tabs.indexOf(s),
                                      tabs.indexOf(target[index]))
        if hasattr(self.win, "_wire_undo_to_sheets"):
            self.win._wire_undo_to_sheets()
        return name

    def delete_sheet(self, name):
        self.flush()
        s = self._sheet(name)
        if len(self.wb.all_sheets()) <= 1:
            raise VbaError(1004, "A workbook must contain at least one "
                                 "visible worksheet.")
        idx = self.wb.tabs.indexOf(s)
        self.wb.tabs.removeTab(idx)
        s.deleteLater()
        self.wb.refresh_cross_sheet()

    def rename_sheet(self, old, new):
        s = self._sheet(old)
        if new.lower() != old.lower() and self.wb.sheet_by_name(new):
            raise VbaError(1004, "That name is already taken.")
        self.wb.tabs.setTabText(self.wb.tabs.indexOf(s), new)
        from .core.names import rename_sheet
        rename_sheet(self.wb.defined_names, old, new)
        self.wb.refresh_cross_sheet()

    def move_sheet(self, name, index):
        s = self._sheet(name)
        others = self.wb.all_sheets()
        if index >= len(others):
            index = len(others) - 1
        tabs = self.wb.tabs
        tabs.tabBar().moveTab(tabs.indexOf(s), tabs.indexOf(others[index]))

    def codenames(self):
        from .macros import project
        return dict(project(self.win).codenames)

    # ── cells ────────────────────────────────────────────────────────
    def value(self, sheet, r, c):
        v = self._sheet(sheet)._value(r, c)
        return None if v is BLANK else v

    def text(self, sheet, r, c):
        return self._sheet(sheet).cell_text(r, c)

    def source(self, sheet, r, c):
        s = self._sheet(sheet)
        f = s._cell_formulas.get((r, c))
        if f is not None:
            return f
        t = s.cell_text(r, c)
        if not t:
            return ""
        v = s._value(r, c)
        if isinstance(v, float) and not isinstance(v, bool):
            return repr(v) if not v.is_integer() or abs(v) >= 1e15 \
                else str(int(v))
        return t

    def set_sources(self, sheet, cells):
        if not cells:
            return
        s = self._sheet(sheet)
        old, new = self._pending.setdefault(s, ({}, {}))
        need_r = max(r for r, _c, _t in cells) + 1
        need_c = max(c for _r, c, _t in cells) + 1
        self._grow(s, need_r, need_c)
        for r, c, text in cells:
            key = (r, c)
            if key not in old:
                old[key] = s._cell_formulas.get(key, s.cell_text(r, c))
            new[key] = text
        grew = None
        if s._tables and not self._moving:   # Excel's AutoExpansion
            from .core.tables import grow_for_entry
            for r, c, text in cells:
                grew = grow_for_entry(s._tables, r, c, text) or grew
        s._apply_cell_sources(cells)
        if grew is not None:
            self.tables_changed(sheet)
        if self.on_change is not None and not self._moving:
            self.on_change(sheet, cells)

    def _grow(self, s, rows, cols):
        t = s.table
        grew = False
        if rows > t.rowCount():
            t.setRowCount(rows)
            grew = True
        cap = getattr(s, "MAX_COLS", 16384)
        if cols > t.columnCount():
            t.setColumnCount(min(cols, cap))
            grew = True
        if grew:
            s._refresh_headers()

    def used_extent(self, sheet):
        s = self._sheet(sheet)
        cells = [k for k, v in s._shadow.items() if v] + \
            list(s._cell_formulas)
        if not cells:
            return 0, 0
        return (max(r for r, _c in cells) + 1,
                max(c for _r, c in cells) + 1)

    # ── formats ──────────────────────────────────────────────────────
    def get_format(self, sheet, r, c):
        cf = self._sheet(sheet)._cell_formats.get((r, c))
        if cf is None:
            return {}
        out = {}
        for key, attr in (("bold", "bold"), ("italic", "italic"),
                          ("underline", "underline"),
                          ("font_size", "font_size"),
                          ("font_family", "font_family"),
                          ("font_color", "font_color"), ("bg", "bg_color"),
                          ("wrap_text", "wrap_text"),
                          ("indent", "indent"), ("rotation", "rotation")):
            v = getattr(cf, attr, None)
            if v is not None:
                out[key] = v
        h = _halign(cf.alignment)
        if h:
            out["halign"] = h
        v = _valign(cf.alignment)
        if v:
            out["valign"] = v
        if cf.number_format:
            from .excel_export import xl_number_format
            out["excel_number_format"] = xl_number_format(cf.number_format)
            out["_nf"] = cf.number_format
        for side in ("top", "bottom", "left", "right"):
            b = getattr(cf, f"border_{side}", None)
            if b is not None:
                out["b_" + side] = {
                    "style": "thin" if b.width <= 1 else
                    ("medium" if b.width <= 2 else "thick"),
                    "color": b.color, "line": int(b.style)}
        return out

    def set_format(self, sheet, cells, props):
        from .cellformat import BorderSpec, CellFormat
        from .sheet import FormatCellsCmd, _snapshot_format
        if not cells:
            return
        s = self._sheet(sheet)
        self._grow(s, max(r for r, _c in cells) + 1,
                   max(c for _r, c in cells) + 1)
        old_fmts, new_fmts = {}, {}
        number = None
        if "excel_number_format" in props:
            from .core.xlsx import number_format_from_xl
            code = props["excel_number_format"]
            number = number_format_from_xl(code) if code else None
        for r, c in cells:
            existing = s._cell_formats.get((r, c))
            old_fmts[(r, c)] = _snapshot_format(existing)
            cf = _snapshot_format(existing) or CellFormat()
            for key, attr in (("bold", "bold"), ("italic", "italic"),
                              ("underline", "underline"),
                              ("font_size", "font_size"),
                              ("font_family", "font_family"),
                              ("font_color", "font_color"),
                              ("bg", "bg_color"), ("wrap_text", "wrap_text"),
                              ("indent", "indent"),
                              ("rotation", "rotation")):
                if key in props:
                    setattr(cf, attr, props[key])
            if "halign" in props or "valign" in props:
                cf.alignment = _qt_align(
                    props.get("halign", _halign(cf.alignment)),
                    props.get("valign", _valign(cf.alignment)))
            if "_nf" in props:
                cf.number_format = props["_nf"]
            elif "excel_number_format" in props:
                cf.number_format = number
            b = props.get("borders")
            if b:
                for side in b["sides"]:
                    setattr(cf, f"border_{side}", None if b["style"] is None
                            else BorderSpec(int(b.get("line") or Qt.SolidLine),
                                            b.get("color") or "#000000",
                                            {"thin": 1.0, "medium": 2.0,
                                             "thick": 3.0}.get(b["style"],
                                                               1.0)))
            new_fmts[(r, c)] = None if cf.is_empty() else cf
        cmd = FormatCellsCmd(s, old_fmts, new_fmts, "Macro: format cells")
        if self.undo is not None:
            self.undo.push(cmd)
        cmd._apply(new_fmts)
        if "excel_number_format" in props or "_nf" in props:
            self._redisplay(s, cells)

    def _redisplay(self, s, cells):
        t = s.table
        t.blockSignals(True)
        try:
            for r, c in cells:
                it = t.item(r, c)
                if it is None or not it.text():
                    continue
                v = s._value(r, c)
                if not isinstance(v, float):
                    continue
                disp = s._apply_cell_number_format(repr(v), r, c, exact=v)
                if disp != it.text():
                    it.setText(disp)
                    s._shadow[(r, c)] = disp
                s._remember_value(r, c, disp, v)
        finally:
            t.blockSignals(False)

    def clear_formats(self, sheet, cells):
        from .sheet import FormatCellsCmd, _snapshot_format
        s = self._sheet(sheet)
        cells = [rc for rc in cells if rc in s._cell_formats]
        if not cells:
            return
        old = {rc: _snapshot_format(s._cell_formats.get(rc)) for rc in cells}
        new = {rc: None for rc in cells}
        cmd = FormatCellsCmd(s, old, new, "Macro: clear formats")
        if self.undo is not None:
            self.undo.push(cmd)
        cmd._apply(new)
        self._redisplay(s, cells)

    def column_width(self, sheet, c):
        return round(self._sheet(sheet).table.columnWidth(c) /
                     _PX_PER_CHAR, 2)

    def set_column_width(self, sheet, c, width):
        self._resize(sheet, c, int(round(width * _PX_PER_CHAR + 5)), "col")

    def row_height(self, sheet, r):
        return self._sheet(sheet).table.rowHeight(r) * 0.75

    def set_row_height(self, sheet, r, height):
        self._resize(sheet, r, int(round(height / 0.75)), "row")

    def _resize(self, sheet, idx, px, axis):
        from .sheet import ResizeSectionsCmd
        s = self._sheet(sheet)
        t = s.table
        if axis == "col":
            self._grow(s, 1, idx + 1)
            old = {idx: t.columnWidth(idx)}
        else:
            self._grow(s, idx + 1, 1)
            old = {idx: t.rowHeight(idx)}
        cmd = ResizeSectionsCmd(s, old, {idx: px}, axis, "Macro: resize")
        self.push(cmd)

    # ── rows and columns: the sheet's own commands ───────────────────
    def insert_rows(self, sheet, r, n):
        self.flush()
        self.touch()
        s = self._sheet(sheet)
        self._grow(s, r + 1, 1)
        self.select(sheet, r, 0, r + n - 1, 0, r, 0)
        s._insert_rows_from_selection()

    def delete_rows(self, sheet, r, n):
        self.flush()
        self.touch()
        s = self._sheet(sheet)
        t = s.table
        if r >= t.rowCount():
            return
        last = min(r + n, t.rowCount()) - 1
        t.clearSelection()
        t.setRangeSelected(QTableWidgetSelectionRange(r, 0, last, 0), True)
        s._delete_selected_rows()

    def insert_cols(self, sheet, c, n):
        self.flush()
        self.touch()
        s = self._sheet(sheet)
        self._grow(s, 1, c + 1)
        for _ in range(n):
            s._insert_column(c)

    def delete_cols(self, sheet, c, n):
        self.flush()
        self.touch()
        s = self._sheet(sheet)
        for _ in range(n):
            if c < s.table.columnCount():
                s._delete_column(c)

    # ── selection ────────────────────────────────────────────────────
    def selection(self):
        name = self.active_sheet()
        s = self._sheet(name)
        t = s.table
        ar, ac = max(t.currentRow(), 0), max(t.currentColumn(), 0)
        ranges = t.selectedRanges()
        if ranges:
            g = ranges[0]
            r1, c1, r2, c2 = (g.topRow(), g.leftColumn(), g.bottomRow(),
                              g.rightColumn())
            if r1 == 0 and r2 >= t.rowCount() - 1 and t.rowCount() > 100:
                r2 = 1048575
            if c1 == 0 and c2 >= t.columnCount() - 1 and \
                    t.columnCount() > 50:
                c2 = 16383
            return (name, r1, c1, r2, c2, ar, ac)
        return (name, ar, ac, ar, ac, ar, ac)

    def select(self, sheet, r1, c1, r2, c2, ar, ac):
        s = self._sheet(sheet)
        if self.wb.current_sheet() is not s:
            self.wb.tabs.setCurrentWidget(s)
        t = s.table
        self._grow(s, min(r1, 1048575) + 1, min(c1, 16383) + 1)
        r2 = min(r2, t.rowCount() - 1)
        c2 = min(c2, t.columnCount() - 1)
        t.blockSignals(True)
        try:
            t.clearSelection()
            t.setCurrentCell(ar, ac)
            t.setRangeSelected(QTableWidgetSelectionRange(r1, c1, r2, c2),
                               True)
        finally:
            t.blockSignals(False)

    # ── interaction ──────────────────────────────────────────────────
    def msgbox(self, text, buttons, title):
        icon = {16: QMessageBox.Critical, 32: QMessageBox.Question,
                48: QMessageBox.Warning,
                64: QMessageBox.Information}.get(buttons & 0x70,
                                                 QMessageBox.NoIcon)
        kinds = {
            0: [(QMessageBox.Ok, 1)],
            1: [(QMessageBox.Ok, 1), (QMessageBox.Cancel, 2)],
            2: [(QMessageBox.Abort, 3), (QMessageBox.Retry, 4),
                (QMessageBox.Ignore, 5)],
            3: [(QMessageBox.Yes, 6), (QMessageBox.No, 7),
                (QMessageBox.Cancel, 2)],
            4: [(QMessageBox.Yes, 6), (QMessageBox.No, 7)],
            5: [(QMessageBox.Retry, 4), (QMessageBox.Cancel, 2)],
        }.get(buttons & 7, [(QMessageBox.Ok, 1)])
        from .vba_forms import dialog_parent
        box = QMessageBox(icon, title, text, parent=dialog_parent(self.win))
        std = 0
        for b, _code in kinds:
            std |= b
        box.setStandardButtons(QMessageBox.StandardButtons(std))
        default = (buttons >> 8) & 3
        if default < len(kinds):
            box.setDefaultButton(kinds[default][0])
        ans = box.exec_()
        for b, code in kinds:
            if ans == b:
                return code
        return 2 if any(c == 2 for _b, c in kinds) else kinds[0][1]

    def inputbox(self, prompt, title, default):
        from .vba_forms import dialog_parent
        text, ok = QInputDialog.getText(dialog_parent(self.win), title,
                                        prompt,
                                        text=default)
        return text if ok else None

    def status(self, text):
        if hasattr(self.win, "_status_msg"):
            self.win._status_msg(text or "Ready")

    def recalc(self):
        for s in self.wb.all_sheets():
            cells = list(s._cell_formulas)
            for r, c in cells:
                try:
                    s._reeval_formula_cell(r, c)
                except Exception:
                    pass
        self.wb.refresh_cross_sheet()

    def doevents(self):
        from .vba_forms import raise_failure
        QApplication.processEvents()
        raise_failure(self.win)         # an error in a form's handler

    def form_view(self, form):
        from .vba_forms import QtFormView
        return QtFormView(self.win, form)

    def window_box(self):
        g = self.win.frameGeometry()
        return (g.x() * 0.75, g.y() * 0.75, g.width() * 0.75,
                g.height() * 0.75)

    def evaluate(self, sheet, formula):
        from .core.compiler import run_formula
        return run_formula(self._sheet(sheet), formula)

    def function(self, name):
        s = self.wb.current_sheet() or self.wb.all_sheets()[0]
        ns = s._build_eval_ns()
        fn = ns.get(name) or ns.get(name.upper())
        return fn if callable(fn) else None

    def workbook_name(self):
        path = getattr(self.win, "_current_file", None)
        return os.path.basename(path) if path else "Book1"

    def workbook_path(self):
        return getattr(self.win, "_current_file", None) or ""

    def save(self):
        self.flush()
        self.flush_charts()
        if hasattr(self.win, "_save_file"):
            self.win._save_file()

    def username(self):
        return os.environ.get("USER") or os.environ.get("USERNAME", "")


__all__ = ["DesktopHost", "QTableWidgetItem"]
