# KherveSheet — the Python editor (Developer ▸ Python)
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""All of a workbook's Python in one window, as the Visual Basic editor
shows its VBA: the Python modules (shared functions and macros) and
every =PY cell, sheet by sheet; the code; and a console that runs
Python in the shared namespace with Excel's objects at hand.

Module edits are undoable steps on the workbook (as VBA code edits
are); a cell's code is applied — and runs — with Run, or when another
item is opened.
"""

from __future__ import annotations

import re
from typing import Optional

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction, QDialog, QDialogButtonBox, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
    QSplitter, QToolBar, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import python_macros as PM

_HELP = """<h3>Python in this workbook</h3>
<p><b>Modules</b> hold code every =PY cell shares: a function defined
here can be called from any =PY cell and from ordinary formulas
(<code>=MYFUNC(A1)</code>).  Run (F5) loads the modules; a function with
no arguments is also a <b>macro</b>: put the cursor in it and press F5,
or pick it in Developer ▸ Macros.</p>
<p>A macro uses Excel's own objects, as VBA does, and the whole run is
one Undo step:</p>
<pre>def tidy():
    Range("A1:C1").Font.Bold = True
    for c in Range("B2:B20"):
        if c.Value &gt; 100:
            c.Interior.Color = RGB(255, 220, 220)
    last = Cells(Rows.Count, 1).End(xlUp).Row
    Range("D1").Value = f"{last - 1} rows"
    MsgBox("Done")</pre>
<p>VBA's functions and constants work too (<code>Left</code>,
<code>Format</code>, <code>InStr</code>, <code>xlUp</code>,
<code>vbCrLf</code> …), and <code>ks("A1:B9")</code> /
<code>ks_set("D2", values)</code> read and write as in =PY cells.</p>
<p><b>=PY cells</b> are listed by sheet: edit one here and Run applies
it to its cell.</p>
<p><b>From VBA</b> turns VBA modules into Python ones; <b>To VBA</b>
does the reverse for code VBA can express.  What cannot be converted is
kept as a TODO comment holding the original line.</p>
<p>The <b>console</b> runs a line in the shared namespace; an
expression shows its value: <code>Range("A1").Value</code>,
<code>[ws.Name for ws in Worksheets]</code>.</p>"""


class PythonEditor(QMainWindow):
    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setWindowTitle("Python — kSheet")
        self.resize(1040, 720)
        self.current = None             # ("module", name) | ("cell", s, r, c)
        self._loaded_code = ""
        self._history, self._hist_at = [], 0

        tb = QToolBar("Python", self)
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)
        from . import icons

        def act(text, icon, slot, key=None, tip=None):
            a = QAction(icons.themed_icon(icon), text, self)
            a.triggered.connect(lambda _=False: slot())
            if key:
                a.setShortcut(QKeySequence(key))
            a.setToolTip(tip or text + (f" ({key})" if key else ""))
            tb.addAction(a)
            return a

        act("Run", "mdi.play", self.run, "F5",
            "Module: load it and run the macro the cursor is in.  "
            "Cell: apply the code and run it (F5)")
        tb.addSeparator()
        act("Module", "mdi.language-python", self.add_module, None,
            "Insert a Python module")
        act("Rename", "mdi.rename-box", self.rename_module)
        act("Remove", "mdi.delete-outline", self.remove_module)
        act("=PY Cell", "mdi.table-plus", self.add_cell, None,
            "Make the selected cell a =PY cell and edit it here")
        tb.addSeparator()
        act("From VBA", "mdi.file-import-outline", self.from_vba, None,
            "Convert VBA modules into Python modules")
        act("To VBA", "mdi.file-export-outline", self.to_vba, None,
            "Convert this Python module into a VBA module")
        tb.addSeparator()
        act("Recalculate", "mdi.refresh", self.recalc, None,
            "Run every =PY cell again")
        act("Macros", "mdi.format-list-bulleted", self.macros_dialog,
            None, "The Macros dialog (Alt+F8)")
        act("Help", "mdi.help-circle-outline", self.help)

        split = QSplitter(Qt.Horizontal, self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("Python — this workbook")
        self.tree.itemClicked.connect(self._tree_clicked)
        split.addWidget(self.tree)
        right = QSplitter(Qt.Vertical)
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(2)
        self.where = QLabel("")
        self.where.setStyleSheet("color: palette(mid); padding: 2px 4px;")
        tv.addWidget(self.where)
        from .python_engine import _DialogCodeEditor
        self.code = _DialogCodeEditor()
        self.code.runRequested.connect(self.run)
        tv.addWidget(self.code, 1)
        right.addWidget(top)
        con = QWidget()
        cv = QVBoxLayout(con)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(QLabel("Console"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(self.code.font())
        cv.addWidget(self.output, 1)
        self.input = QLineEdit()
        self.input.setFont(self.code.font())
        self.input.setPlaceholderText(
            ">>> Python — Enter runs it (Range, Cells, ks() … work here)")
        self.input.returnPressed.connect(self.console)
        self.input.installEventFilter(self)
        cv.addWidget(self.input)
        right.addWidget(con)
        right.setSizes([500, 190])
        split.addWidget(right)
        split.setSizes([250, 790])
        self.setCentralWidget(split)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self._autosave)
        self.code.textChanged.connect(self._edited)
        stack = getattr(win, "_undo_stack", None)
        if stack is not None:
            stack.indexChanged.connect(self._stack_moved)
        self.reload()

    # ── the tree ─────────────────────────────────────────────────────
    def _cells(self):
        """[(sheet name, [(row, col, code)])] for the =PY cells."""
        from .python_engine import is_python_source, strip_marker
        wb = getattr(self.win, "_workbook", None)
        out = []
        if wb is None:
            return out
        for s in wb.all_sheets():
            cells = sorted((r, c, strip_marker(src))
                           for (r, c), src in s._cell_formulas.items()
                           if is_python_source(src))
            if cells:
                out.append((wb.name_of_sheet(s), cells))
        return out

    def reload(self):
        proj = PM.project(self.win)
        if self._print not in proj.listeners:
            proj.listeners.append(self._print)
        try:
            rt, _g = PM.namespace(self.win)
            self._py_runtime_ref = rt
        except Exception:
            pass
        self.tree.clear()
        mods = QTreeWidgetItem(self.tree, ["Modules"])
        mods.setExpanded(True)
        for m in proj.modules:
            it = QTreeWidgetItem(mods, [m.name])
            it.setData(0, Qt.UserRole, ("module", m.name))
            macros = [f for f, mod in proj.macros() if mod == m.name]
            if macros:
                it.setToolTip(0, "Macros: " + ", ".join(macros))
        if not proj.modules:
            hint = QTreeWidgetItem(mods, ["(Module button adds one)"])
            hint.setDisabled(True)
        cells = QTreeWidgetItem(self.tree, ["=PY cells"])
        cells.setExpanded(True)
        from .core.refs import col_index_to_letter
        for sname, items in self._cells():
            sh = QTreeWidgetItem(cells, [sname])
            sh.setExpanded(True)
            for r, c, code in items:
                first = next((ln.strip() for ln in code.split("\n")
                              if ln.strip()), "")
                ref = f"{col_index_to_letter(c)}{r + 1}"
                it = QTreeWidgetItem(sh, [f"{ref}   {first[:36]}"])
                it.setData(0, Qt.UserRole, ("cell", sname, r, c))
                it.setToolTip(0, code[:400])
        cur = self.current
        if cur and cur[0] == "module" and proj.module(cur[1]) is None:
            cur = None
        if cur is None and proj.modules:
            cur = ("module", proj.modules[0].name)
        if cur is None:
            first = next(((s, r, c) for s, items in self._cells()
                          for r, c, _x in items[:1]), None)
            cur = ("cell",) + first if first else None
        self._select(cur, reload_text=self.current != cur or
                     not self._dirty())

    def _select(self, cur, reload_text=True, line=None):
        self.current = cur
        if reload_text:
            text = self._text_of(cur)
            self.code.blockSignals(True)
            self.code.setPlainText(text if text is not None else "")
            self.code.blockSignals(False)
            self._loaded_code = text or ""
            self.code.setReadOnly(cur is None)
        self.code.clear_error_line()
        self._mark_tree(cur)
        self._update_where()
        if line:
            self._goto(line)

    def _text_of(self, cur):
        if cur is None:
            return None
        if cur[0] == "module":
            m = PM.project(self.win).module(cur[1])
            return m.code if m else None
        sheet = self._sheet(cur[1])
        if sheet is None:
            return None
        from .python_engine import is_python_source, strip_marker
        src = sheet._cell_formulas.get((cur[2], cur[3]), "")
        return strip_marker(src) if is_python_source(src) else ""

    def _mark_tree(self, cur):
        def walk(item):
            for i in range(item.childCount()):
                ch = item.child(i)
                if ch.data(0, Qt.UserRole) == cur:
                    self.tree.setCurrentItem(ch)
                walk(ch)
        walk(self.tree.invisibleRootItem())

    def _update_where(self):
        cur = self.current
        if cur is None:
            self.where.setText("Add a module, or make a cell a =PY cell.")
        elif cur[0] == "module":
            macros = [f for f, m in PM.project(self.win).macros()
                      if m == cur[1]]
            extra = f" — macros: {', '.join(macros)}" if macros else ""
            self.where.setText(f"Module {cur[1]} — shared by every =PY "
                               f"cell{extra}")
        else:
            from .core.refs import col_index_to_letter
            ref = f"{col_index_to_letter(cur[3])}{cur[2] + 1}"
            mark = "  •  edited — Run applies it" if self._dirty() else ""
            self.where.setText(f"{cur[1]}!{ref} — a =PY cell{mark}")

    def _sheet(self, name):
        wb = getattr(self.win, "_workbook", None)
        return wb.sheet_by_name(name) if wb is not None else None

    def _tree_clicked(self, item, _col):
        cur = item.data(0, Qt.UserRole)
        if cur and cur != self.current:
            self.commit()
            self._select(tuple(cur))

    def show_module(self, mod, line=None):
        if mod is None:
            return
        self.commit()
        self._select(("module", mod.name), line=line)

    def show_cell(self, sheet_name, row, col):
        self.commit()
        self.reload()
        self._select(("cell", sheet_name, row, col))

    def _goto(self, line):
        from PyQt5.QtGui import QTextCursor
        block = self.code.document().findBlockByNumber(max(0, line - 1))
        cur = QTextCursor(block)
        self.code.setTextCursor(cur)
        self.code.centerCursor()

    # ── saving ───────────────────────────────────────────────────────
    def _dirty(self):
        return self.current is not None and \
            self.code.toPlainText() != self._loaded_code

    def _edited(self):
        if self.current and self.current[0] == "module":
            self._timer.start()
        self._update_where()

    def _autosave(self):
        if self.current and self.current[0] == "module":
            self.commit()

    def commit(self):
        """Store what is being edited: a module's code as an undo step;
        a cell's code applied to its cell (which runs it)."""
        self._timer.stop()
        cur = self.current
        if cur is None or not self._dirty():
            return
        text = self.code.toPlainText()
        if cur[0] == "module":
            proj = PM.project(self.win)
            mod = proj.module(cur[1])
            if mod is None or text == mod.code:
                return
            before = PM.snapshot(proj)
            mod.code = text
            self._loaded_code = text
            proj.trusted = True
            PM.push_change(self.win, before, f"Edit Python ({mod.name})")
            return
        self._apply_cell(text)

    def _apply_cell(self, text):
        cur = self.current
        sheet = self._sheet(cur[1])
        if sheet is None:
            return None
        self._loaded_code = text
        out = sheet._run_python_from_dialog(cur[2], cur[3], text)
        self._update_where()
        return out

    def _stack_moved(self, _i):
        if not self.isVisible() or self._dirty():
            return
        QTimer.singleShot(0, self._refresh_after_undo)

    def _refresh_after_undo(self):
        if self._dirty():
            return
        text = self._text_of(self.current)
        if text is not None and text != self._loaded_code:
            self._select(self.current)
        self.reload()

    # ── running ──────────────────────────────────────────────────────
    def run(self):
        cur = self.current
        self.code.clear_error_line()
        if cur is None:
            return
        if cur[0] == "cell":
            out = self._apply_cell(self.code.toPlainText()) or {}
            if out.get("stdout"):
                self._print(out["stdout"].rstrip())
            if out.get("error"):
                self._print(out["error"].rstrip())
                m = None
                for m in re.finditer(r'"<py-cell>", line (\d+)',
                                     out["error"]):
                    pass
                if m:
                    self.code.mark_error_line(int(m.group(1)))
            else:
                res = out.get("result", "")
                self._print(f"{self._cell_ref()} → {res}" if res not in
                            ("", None) else f"{self._cell_ref()} ran")
            self.reload()
            return
        self.commit()
        proj = PM.project(self.win)
        proj.trusted = True
        errors = PM.ensure_loaded(self.win, force=True)
        if errors:
            line = PM.error_line("\n".join(errors), cur[1])
            if line:
                self.code.mark_error_line(line)
            return
        macro = self._macro_at_cursor()
        if macro:
            PM.run_macro(self.win, macro)
        else:
            names = [f for f, m in proj.macros() if m == cur[1]]
            self._print(f"{cur[1]} loaded" + (
                f" — put the cursor in a macro ({', '.join(names)}) and "
                f"press F5 to run it" if names else ""))
        self._update_where()

    def _cell_ref(self):
        from .core.refs import col_index_to_letter
        cur = self.current
        return f"{cur[1]}!{col_index_to_letter(cur[3])}{cur[2] + 1}"

    def _macro_at_cursor(self) -> Optional[str]:
        from .core.vba.pyxl import defined_functions
        line = self.code.textCursor().blockNumber()
        lines = self.code.toPlainText().split("\n")
        macros = set(defined_functions(self.code.toPlainText()))
        for i in range(min(line, len(lines) - 1), -1, -1):
            m = re.match(r"(\s*)def\s+(\w+)", lines[i])
            if m and not m.group(1):
                return m.group(2) if m.group(2) in macros else None
            if lines[i] and not lines[i][0].isspace() and i != line and \
                    not lines[i].startswith(("#", "@")):
                return None
        return None

    def console(self):
        text = self.input.text()
        if not text.strip():
            return
        self._history.append(text)
        self._hist_at = len(self._history)
        self.input.clear()
        self._print(">>> " + text)
        self.commit()
        PM.project(self.win).trusted = True
        PM.run_statement(self.win, text)
        self.reload()

    def eventFilter(self, obj, ev):
        from PyQt5.QtCore import QEvent
        if obj is self.input and ev.type() == QEvent.KeyPress and \
                ev.key() in (Qt.Key_Up, Qt.Key_Down) and self._history:
            step = -1 if ev.key() == Qt.Key_Up else 1
            self._hist_at = max(0, min(len(self._history),
                                       self._hist_at + step))
            self.input.setText(self._history[self._hist_at]
                               if self._hist_at < len(self._history) else "")
            return True
        return super().eventFilter(obj, ev)

    def recalc(self):
        from .vba_host import DesktopHost
        PM.ensure_loaded(self.win)
        DesktopHost(self.win).recalc()
        self._print("=PY cells recalculated")
        self.reload()

    def _print(self, text):
        self.output.appendPlainText(text)

    # ── modules ──────────────────────────────────────────────────────
    def add_module(self, name=None, code=None):
        self.commit()
        proj = PM.project(self.win)
        before = PM.snapshot(proj)
        name = name or proj.unique_name("Module")
        if code is None:
            code = ('"""Shared by every =PY cell.  A function with no '
                    'arguments is also a macro."""\n\n\n'
                    'def my_macro():\n'
                    '    Range("A1").Value = "Hello from Python"\n')
        proj.modules.append(PM.PyModule(name, code))
        proj.trusted = True
        PM.push_change(self.win, before, f"Insert Python {name}")
        self.current = ("module", name)
        self.reload()
        self._select(("module", name))

    def rename_module(self):
        cur = self.current
        if not cur or cur[0] != "module":
            return
        name, ok = QInputDialog.getText(self, "Rename module", "Name:",
                                        text=cur[1])
        name = name.strip()
        if not ok or not name or name == cur[1]:
            return
        proj = PM.project(self.win)
        if not PM.NAME_RE.match(name) or proj.module(name):
            QMessageBox.warning(self, "Rename", f"'{name}' cannot be used.")
            return
        self.commit()
        before = PM.snapshot(proj)
        proj.module(cur[1]).name = name
        PM.push_change(self.win, before, f"Rename Python module {name}")
        self.current = ("module", name)
        self.reload()

    def remove_module(self):
        cur = self.current
        if not cur or cur[0] != "module":
            return
        if QMessageBox.question(self, "Remove module",
                                f"Remove {cur[1]}?  Ctrl+Z in the workbook "
                                f"brings it back.") != QMessageBox.Yes:
            return
        self.commit()
        proj = PM.project(self.win)
        before = PM.snapshot(proj)
        proj.modules = [m for m in proj.modules if m.name != cur[1]]
        PM.push_change(self.win, before, f"Remove Python {cur[1]}")
        self.current = None
        self.reload()

    def add_cell(self):
        s = self.win._active_sheet()
        if s is None:
            return
        idx = s.table.currentIndex()
        if not idx.isValid():
            return
        r, c = idx.row(), idx.column()
        wb = self.win._workbook
        name = wb.name_of_sheet(s)
        self.commit()
        from .python_engine import is_python_source
        if not is_python_source(s._cell_formulas.get((r, c), "")):
            existing = s.table.item(r, c)
            if existing is not None and existing.text().strip():
                if QMessageBox.question(
                        self, "=PY cell", "The selected cell is not "
                        "empty.  Replace it with a =PY cell?") != \
                        QMessageBox.Yes:
                    return
            s._run_python_from_dialog(r, c, '"Python"')
        self.reload()
        self._select(("cell", name, r, c))

    # ── conversions ──────────────────────────────────────────────────
    def from_vba(self):
        from . import macros
        vp = macros.project(self.win)
        mods = [m for m in vp.modules if m.code.strip()]
        if not mods:
            QMessageBox.information(self, "From VBA",
                                    "This workbook has no VBA modules.")
            return
        dlg = _PickModules(self, mods)
        if dlg.exec_() != QDialog.Accepted:
            return
        chosen = dlg.chosen()
        if not chosen:
            return
        self.commit()
        made = PM.from_vba(self.win, vp.modules, only=chosen)
        for (new, todos), old in zip(made, chosen):
            self._print(f"VBA {old} → Python {new}" + (
                f" ({todos} place{'s' if todos != 1 else ''} marked TODO)"
                if todos else ""))
        self.reload()
        if made:
            self._select(("module", made[0][0]))

    def to_vba(self):
        cur = self.current
        if not cur or cur[0] != "module":
            QMessageBox.information(self, "To VBA",
                                    "Open a Python module to convert it.")
            return
        self.commit()
        mod = PM.project(self.win).module(cur[1])
        name, todos = PM.to_vba(self.win, mod)
        msg = f"Python {mod.name} → VBA {name}" + (
            f" ({todos} place{'s' if todos != 1 else ''} marked TODO)"
            if todos else "")
        self._print(msg)
        if QMessageBox.question(self, "To VBA", msg + "\n\nOpen it in the "
                                "Visual Basic editor?") == QMessageBox.Yes:
            from . import macros
            macros.open_editor(self.win, name)

    def macros_dialog(self):
        self.commit()
        from . import macros
        macros.open_macros_dialog(self.win)

    def help(self):
        box = QMessageBox(self)
        box.setWindowTitle("Python in kSheet")
        box.setTextFormat(Qt.RichText)
        box.setText(_HELP)
        box.exec_()

    def closeEvent(self, e):
        self.commit()
        super().closeEvent(e)


class _PickModules(QDialog):
    def __init__(self, parent, mods):
        super().__init__(parent)
        self.setWindowTitle("Convert VBA to Python")
        v = QVBoxLayout(self)
        v.addWidget(QLabel("VBA modules to convert (each becomes a new "
                           "Python module; the VBA stays):"))
        self.list = QListWidget()
        for m in mods:
            it = QListWidgetItem(m.name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if m.kind == "standard"
                             else Qt.Unchecked)
            self.list.addItem(it)
        v.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def chosen(self):
        return [self.list.item(i).text() for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]


__all__ = ["PythonEditor"]
