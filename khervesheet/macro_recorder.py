# KherveSheet — Record Macro
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Developer ▸ Record Macro: what you do becomes a VBA macro.

Every change already goes through the undo stack, so the recorder
watches it: after each step it compares the sheets with how they were
and writes the statements that make the same change
(``core.vba.record``).  Values, formulas, formats, borders, widths,
heights, merges, inserted and deleted rows and columns, and added,
renamed and deleted sheets are recorded; a step it cannot express (a
chart, a picture) becomes a comment saying so.

*Use Relative References* writes ranges relative to the cell that was
selected when recording began (``ActiveCell.Offset(1, 0)``), so the
macro can be replayed from anywhere.  Stopping puts the Sub into a
module (one module per recording session, as Excel does) as one undo
step.  ``' Keyboard Shortcut: Ctrl+Shift+K`` under the Sub's name binds
the key: ``install_shortcuts`` reads it from the code.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from PyQt5.QtCore import QObject, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QShortcut, QToolButton,
    QVBoxLayout,
)

from .core.vba import record as R

_PX_PER_CHAR = 7.0            # vba_host's column-width conversion
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,79}$")


# ── what a sheet looks like, as the writer wants it ───────────────────
def props_of(cf) -> dict:
    """A CellFormat as recorder properties (see record.FORMAT_PROPS)."""
    from .vba_host import _halign
    out = {}
    for key, attr in (("bold", "bold"), ("italic", "italic"),
                      ("underline", "underline"), ("font_size", "font_size"),
                      ("font_family", "font_family"),
                      ("font_color", "font_color"), ("bg", "bg_color"),
                      ("wrap_text", "wrap_text")):
        v = getattr(cf, attr, None)
        if v is not None:
            out[key] = v.lower() if key in ("bg", "font_color") else v
    h = _halign(cf.alignment)
    if h:
        out["halign"] = h
    if cf.number_format:
        from .excel_export import xl_number_format
        out["nf"] = xl_number_format(cf.number_format)
    for side in R.SIDES:
        b = getattr(cf, f"border_{side}", None)
        if b is not None:
            out["b_" + side] = (float(b.width), (b.color or "").lower(),
                                int(b.style))
    return out


def width_chars(px: int) -> float:
    return round((px - 5) / _PX_PER_CHAR, 2)


def sheet_state(sheet) -> dict:
    from .collab.model import cell_source
    t = sheet.table
    keys = set(getattr(sheet, "_shadow", {})) | set(sheet._cell_formulas)
    cells = {}
    for (r, c) in keys:
        src = cell_source(sheet, r, c)
        if src:
            cells[(r, c)] = src
    fmt = {k: p for k, cf in sheet._cell_formats.items()
           if cf is not None and (p := props_of(cf))}
    hh, vh = t.horizontalHeader(), t.verticalHeader()
    dw, dh = hh.defaultSectionSize(), vh.defaultSectionSize()
    widths = {c: width_chars(hh.sectionSize(c))
              for c in range(t.columnCount())
              if not hh.isSectionHidden(c) and hh.sectionSize(c) != dw}
    heights = {r: round(vh.sectionSize(r) * 0.75, 2)
               for r in range(t.rowCount())
               if not vh.isSectionHidden(r) and vh.sectionSize(r) != dh}
    merges = {(r, c, r + rs - 1, c + cs - 1)
              for r, c, rs, cs in getattr(sheet, "_merged_ranges", [])}
    return {"cells": cells, "fmt": fmt, "widths": widths,
            "heights": heights, "merges": merges,
            "default_width": width_chars(dw),
            "default_height": round(dh * 0.75, 2)}


# ── structural steps: the sheet's own commands ────────────────────────
def _structural(cmd):
    """(kind, details) for a row/column insert or delete, else None."""
    from . import sheet as S
    if isinstance(cmd, S.InsertRowCmd):
        return ("rows", "Insert", cmd.row, cmd.row)
    if isinstance(cmd, S.DeleteRowsCmd):
        rows = [r for r, _cells in cmd.rows_data]
        return ("rows", "Delete", min(rows), max(rows)) if rows else None
    if isinstance(cmd, S.InsertColumnCmd):
        return ("cols", "Insert", cmd.col, cmd.col)
    if isinstance(cmd, S.DeleteColumnCmd):
        return ("cols", "Delete", cmd.col, cmd.col)
    return None


_PLAIN = {"CellEditCmd", "BulkCellEditCmd", "FormatCellsCmd",
          "SetNumberFormatCmd", "ResizeSectionsCmd", "MergeCellsCmd",
          "UnmergeCellsCmd", "_BulkWriteUndo", "ClearFormatCmd",
          "InsertCellsCmd", "DeleteCellsCmd", "SortColumnCmd"}


def _plain(cmd) -> bool:
    """A step of a kind the recorder sees in full: when it changed
    nothing it was a no-op, not something left out."""
    kids = _children(cmd)
    return all(type(c).__name__ in _PLAIN for c in kids
               if c.childCount() == 0)


def _children(cmd):
    out = [cmd]
    for i in range(cmd.childCount()):
        out += _children(cmd.child(i))
    return out


class Recorder(QObject):
    """One recording: watches the window's undo stack until stopped."""

    def __init__(self, win, name, description="", shortcut="",
                 store="workbook"):
        super().__init__(win)
        self.win = win
        self.name = name
        self.description = description
        self.shortcut = shortcut
        self.store = store
        self.lines: List[str] = []
        self.stack = win._undo_stack
        self.index = self.stack.index()
        s = self._wb().current_sheet()
        t = s.table
        self.base = (max(t.currentRow(), 0), max(t.currentColumn(), 0))
        self.sheet = s
        self.states: Dict[int, dict] = {}
        self.names: Dict[int, str] = {}
        self._snap_all()
        self.stack.indexChanged.connect(self._moved)

    # state ---------------------------------------------------------------
    def _wb(self):
        return self.win._workbook

    def _sheets(self):
        wb = self._wb()
        return [(s, wb.name_of_sheet(s)) for s in wb.all_sheets()]

    def _snap_all(self):
        self.states = {id(s): sheet_state(s) for s, _n in self._sheets()}
        self.names = {id(s): n for s, n in self._sheets()}
        self._objs = {id(s): s for s, _n in self._sheets()}

    def relative(self) -> bool:
        act = getattr(self.win, "_relative_refs_act", None)
        return bool(act is not None and act.isChecked())

    def ref(self):
        return R.Ref(self.base if self.relative() else None)

    # watching ------------------------------------------------------------
    def _moved(self, index):
        try:
            if index > self.index:
                cmds = [self.stack.command(i)
                        for i in range(self.index, index)]
                self._steps(cmds, undo=False)
            elif index < self.index:
                cmds = [self.stack.command(i)
                        for i in range(index, self.index)][::-1]
                self._steps(cmds, undo=True)
        finally:
            self.index = index

    def _steps(self, cmds, undo):
        for cmd in cmds:
            if cmd is None:
                continue
            struct = [x for c in _children(cmd)
                      if (x := _structural(c)) is not None]
            if struct:
                sheet = getattr(_children(cmd)[-1], "sheet", None)
                self._goto(sheet)
                for kind, verb, a, b in (struct[::-1] if undo else struct):
                    if undo:
                        verb = "Delete" if verb == "Insert" else "Insert"
                    ref = self.ref()
                    target = ref.rows(a, b) if kind == "rows" else \
                        ref.columns(a, b)
                    self.lines.append(f"{target}.{verb}")
                self._snap_all()
                continue
            before = len(self.lines)
            self._diff()
            if len(self.lines) == before and not undo and \
                    not _plain(cmd):
                text = cmd.text() or type(cmd).__name__
                self.lines.append(f"' (not recorded: {text})")

    def _goto(self, sheet):
        if sheet is None or sheet is self.sheet:
            return
        name = self._wb().name_of_sheet(sheet)
        self.lines.append(f"Sheets({R.text_literal(name)}).Select")
        self.sheet = sheet

    def _diff(self):
        now = self._sheets()
        ids = {id(s) for s, _n in now}
        # sheets that went away, came, or were renamed
        for sid, name in list(self.names.items()):
            if sid not in ids:
                self.lines += ["Application.DisplayAlerts = False",
                               f"Sheets({R.text_literal(name)}).Delete",
                               "Application.DisplayAlerts = True"]
                if self._objs.get(sid) is self.sheet:
                    self.sheet = None
        for s, name in now:
            sid = id(s)
            if sid not in self.names:
                self.lines.append(
                    "Sheets.Add(After:=Sheets(Sheets.Count)).Name = "
                    + R.text_literal(name))
                self.sheet = s
                self.states[sid] = {}
            elif self.names[sid] != name:
                self.lines.append(
                    f"Sheets({R.text_literal(self.names[sid])}).Name = "
                    + R.text_literal(name))
        for s, name in now:
            new = sheet_state(s)
            lines = R.sheet_lines(self.states.get(id(s), {}), new,
                                  self.ref())
            if lines:
                self._goto(s)
                self.lines += lines
            self.states[id(s)] = new
        self.names = {id(s): n for s, n in now}
        self._objs = {id(s): s for s, _n in now}

    # finishing -----------------------------------------------------------
    def stop(self) -> str:
        """Stop watching; returns the Sub's code."""
        try:
            self.stack.indexChanged.disconnect(self._moved)
        except TypeError:
            pass
        self._moved(self.stack.index())
        return R.procedure(self.name, self.lines, self.description,
                           self.shortcut)


# ── starting and stopping, from the window ────────────────────────────
def recording(win) -> Optional[Recorder]:
    return getattr(win, "_recorder", None)


def next_name(win) -> str:
    from . import macros
    from . import python_macros
    taken = {m.split(".")[-1].lower() for m in macros.project(win).macros()}
    taken |= {n.lower() for n, _m in python_macros.project(win).macros()}
    n = 1
    while f"macro{n}" in taken:
        n += 1
    return f"Macro{n}"


class RecordMacroDialog(QDialog):
    """Excel's Record Macro box: name, shortcut, where, description."""

    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Record Macro")
        self.win = win
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.name = QLineEdit(next_name(win))
        form.addRow("Macro name:", self.name)
        self.key = QLineEdit()
        self.key.setMaxLength(1)
        self.key.setFixedWidth(32)
        self.key.setToolTip("A letter: the macro then runs on "
                            "Ctrl+Shift+that letter")
        form.addRow("Shortcut key:  Ctrl+Shift+", self.key)
        self.store = QComboBox()
        self.store.addItem("This Workbook", "workbook")
        self.store.addItem("Personal Macro Workbook", "personal")
        self.store.addItem("This Workbook, as Python", "python")
        self.store.setToolTip(
            "The Personal Macro Workbook is kept with kSheet, so its "
            "macros are there in every workbook (Developer ▸ Add-ins)")
        form.addRow("Store macro in:", self.store)
        self.desc = QPlainTextEdit()
        self.desc.setFixedHeight(60)
        form.addRow("Description:", self.desc)
        self.error = QLabel("")
        self.error.setStyleSheet("color: #c00000")
        lay.addWidget(self.error)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        name = self.name.text().strip()
        if not _NAME.match(name) or re.match(r"^[A-Za-z]{1,3}\d+$", name):
            self.error.setText(
                "A macro name starts with a letter, holds only letters, "
                "digits and _, and cannot look like a cell (A1).")
            return
        key = self.key.text().strip()
        if key and not key.isalpha():
            self.error.setText("The shortcut key must be a letter.")
            return
        self.accept()

    def values(self):
        key = self.key.text().strip()
        return (self.name.text().strip(), self.desc.toPlainText().strip(),
                f"Ctrl+Shift+{key.upper()}" if key else "",
                self.store.currentData())


def start(win, name=None, description="", shortcut="", store="workbook"):
    """Begin recording (asks for the name when *name* is None)."""
    if recording(win) is not None:
        return recording(win)
    if win._workbook.current_sheet() is None:
        return None
    if name is None:
        dlg = RecordMacroDialog(win)
        if dlg.exec_() != QDialog.Accepted:
            return None
        name, description, shortcut, store = dlg.values()
    rec = win._recorder = Recorder(win, name, description, shortcut, store)
    _indicate(win, True)
    win._status_msg(f"Recording {name}: what you do now becomes the "
                    f"macro. Stop Recording when done.", 6000)
    return rec


def stop(win) -> Optional[str]:
    """Stop recording and store the macro.  Returns its code."""
    rec = recording(win)
    if rec is None:
        return None
    win._recorder = None
    code = rec.stop()
    _indicate(win, False)
    if rec.store == "python":
        _store_python(win, rec.name, code)
        win._status_msg(f"Recorded {rec.name} as Python "
                        f"({len(rec.lines)} statements). Alt+F8 runs it, "
                        f"Developer ▸ Python shows the code.", 8000)
        return code
    if rec.store == "personal":
        from . import addins
        addins.append_personal(code)
        addins.changed(win)
        win._status_msg(f"{rec.name} saved in the Personal Macro "
                        f"Workbook", 5000)
    else:
        _store(win, rec.name, code)
        win._status_msg(f"Recorded {rec.name} "
                        f"({len(rec.lines)} statements). Alt+F8 runs it, "
                        f"Alt+F11 shows the code.", 8000)
    install_shortcuts(win)
    return code


def toggle(win):
    if recording(win) is None:
        start(win)
    else:
        stop(win)
    _indicate(win, recording(win) is not None)   # a cancelled dialog


def cancel(win, why=""):
    """Drop the recording without storing it (the workbook went)."""
    rec = recording(win)
    if rec is None:
        return
    win._recorder = None
    try:
        rec.stack.indexChanged.disconnect(rec._moved)
    except TypeError:
        pass
    _indicate(win, False)
    if why:
        win._status_msg(why, 6000)


def _store(win, name, code):
    """Append *code* to this session's recording module, one undo step."""
    from . import macros
    from .core.vba import VbaModule
    macros._commit_editor(win)          # keep what is typed in the editor
    proj = macros.project(win)
    before = macros._snapshot(proj)
    mod_name = getattr(win, "_record_module", None)
    mod = proj.module(mod_name) if mod_name else None
    if mod is None:
        mod = VbaModule(proj.unique_name("Module"), "", "standard")
        proj.modules.append(mod)
        win._record_module = mod.name
    text = mod.code.rstrip("\n")
    mod.code = (text + "\n\n" if text else "") + code
    macros._push_change(win, before, f"Record macro {name}")
    ed = getattr(win, "_vba_editor", None)
    if ed is not None:
        ed.reload()


def _store_python(win, name, code):
    """The recorded Sub converted to Python, appended to the Python
    module "Recorded" (one undo step)."""
    from . import python_macros as PM
    from .core.vba.to_python import convert
    py = convert(code, name).code
    body = "\n".join(ln for ln in py.split("\n")
                     if not (ln.startswith("# ") and not ln.startswith(
                         "# Keyboard")) or ln.startswith("    ")).strip()
    PM.commit_editor(win)
    proj = PM.project(win)
    before = PM.snapshot(proj)
    mod = proj.module("Recorded")
    if mod is None:
        mod = PM.PyModule("Recorded", '"""Macros recorded with Developer '
                          '▸ Record Macro."""\n')
        proj.modules.append(mod)
    mod.code = mod.code.rstrip("\n") + "\n\n\n" + body + "\n"
    proj.trusted = True
    PM.push_change(win, before, f"Record macro {name}")


def _indicate(win, on):
    """The ribbon button's text and the status-bar Stop square."""
    act = getattr(win, "_record_act", None)
    if act is not None:
        act.setText("Stop Recording" if on else "Record Macro")
        act.setIconText("Stop Recording" if on else "Record Macro")
        act.setChecked(on)
        from .excel_icons_dev import record_macro, stop_recording
        act.setIcon(stop_recording() if on else record_macro())
    btn = getattr(win, "_record_status", None)
    if btn is None and on:
        btn = win._record_status = QToolButton()
        btn.setText("■  Recording")
        btn.setToolTip("A macro is being recorded: click to stop")
        btn.setStyleSheet("QToolButton { color: #c00000; border: none; "
                          "font-weight: bold; padding: 0 6px; }")
        btn.clicked.connect(lambda: stop(win))
        win.statusBar().addPermanentWidget(btn)
    if btn is not None:
        btn.setVisible(on)


# ── keyboard shortcuts written in the code ────────────────────────────
def install_shortcuts(win):
    """Bind every ``' Keyboard Shortcut: Ctrl+Shift+X`` in the macros
    (this workbook's and the add-ins') to its Sub."""
    from . import macros
    for sc in getattr(win, "_macro_shortcuts", []):
        sc.setEnabled(False)
        sc.deleteLater()
    win._macro_shortcuts = []
    codes = [m.code for m in macros.project(win).modules]
    try:
        from . import addins
        codes += [m.code for m in addins.loaded_modules()]
    except Exception:
        pass
    taken = {a.shortcut().toString() for a in win.findChildren(QAction)
             if not a.shortcut().isEmpty()}
    for code in codes:
        for key, sub in R.shortcuts(code).items():
            seq = QKeySequence(key)
            if seq.toString() in taken:
                continue
            sc = QShortcut(seq, win)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(
                lambda s=sub: macros.run_macro(win, s))
            win._macro_shortcuts.append(sc)


def explain_relative(win):
    on = getattr(win, "_relative_refs_act", None)
    on = on is not None and on.isChecked()
    win._status_msg(
        "Relative references: cells are recorded from the cell selected "
        "when recording started, so the macro works wherever you run it"
        if on else "Absolute references: the macro always changes the "
        "same cells", 6000)


__all__ = ["Recorder", "start", "stop", "toggle", "recording",
           "install_shortcuts", "RecordMacroDialog", "sheet_state",
           "QMessageBox"]
