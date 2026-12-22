"""VBA macros in the window: the workbook's macro project, the Macros
dialog (Alt+F8), the Visual Basic editor (Alt+F11) with its Immediate
window, and running a macro as one undoable step.

The language and Excel's object model live in ``core.vba`` (no Qt);
``vba_host.DesktopHost`` connects them to the grid.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re
import time
from typing import List, Optional

from PyQt5.QtCore import QEvent, QRect, QSize, Qt, QTimer
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QKeySequence,
                         QPainter, QSyntaxHighlighter, QTextCharFormat,
                         QTextCursor, QTextFormat)
from PyQt5.QtWidgets import (QAction, QDialog, QDialogButtonBox,
                             QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                             QListWidget, QMainWindow, QMessageBox,
                             QPlainTextEdit, QPushButton, QSplitter,
                             QTextEdit, QToolBar, QTreeWidget,
                             QTreeWidgetItem, QUndoCommand, QVBoxLayout,
                             QWidget)

from .core.vba import VbaModule
from .core.vba.lexer import VbaSyntaxError
from .core.vba.values import VbaError

_KIND_TITLES = {"document": "Excel Objects", "standard": "Modules",
                "class": "Class Modules", "form": "Forms"}


# ── the project ──────────────────────────────────────────────────────
class MacroProject:
    """A workbook's VBA modules, and the interpreter that runs them."""

    def __init__(self, modules: Optional[List[VbaModule]] = None):
        self.modules: List[VbaModule] = list(modules or [])
        #: the vbaProject.bin the file came with, and the code it held
        self.original_bin: Optional[bytes] = None
        self.original_code: Optional[dict] = None
        #: sheet code names (Sheet1 → "Raw Data") the macros refer to
        self.codenames: dict = {}
        self._interp = None
        self.listeners = []         # called with a line of Debug.Print

    def __bool__(self):
        return any(m.code.strip() for m in self.modules)

    def module(self, name) -> Optional[VbaModule]:
        for m in self.modules:
            if m.name.lower() == name.lower():
                return m
        return None

    def code_map(self):
        return {m.name: m.code for m in self.modules}

    def unchanged(self) -> bool:
        """True while the code is what the file came with."""
        return self.original_code is not None and \
            self.original_code == self.code_map()

    def invalidate(self):
        """The code changed: a new interpreter next time, no form of the
        old one left on screen."""
        old, self._interp = self._interp, None
        if old is not None:
            old.forms.end()

    def print_line(self, text):
        for fn in list(self.listeners):
            try:
                fn(text)
            except RuntimeError:
                self.listeners.remove(fn)

    def all_modules(self):
        """This workbook's modules, then the loaded add-ins'."""
        try:
            from .addins import loaded_modules
            extra = loaded_modules([m.name for m in self.modules])
        except Exception:
            extra = []
        return list(self.modules) + extra

    def interpreter(self, host, abort_check=None):
        from .core.vba import make_interpreter
        if self._interp is None:
            self._interp = make_interpreter(self.all_modules(), host,
                                            debug_print=self.print_line,
                                            abort_check=abort_check)
        else:
            self._interp.app.reset(host)
            self._interp.abort_check = abort_check
        return self._interp

    def macros(self):
        from .core.vba import macro_names
        return macro_names(self.modules)

    def unique_name(self, base):
        n = 1
        while self.module(f"{base}{n}") is not None:
            n += 1
        return f"{base}{n}"

    # persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {"modules": [m.to_dict() for m in self.modules],
                "codenames": dict(self.codenames)}

    @classmethod
    def from_dict(cls, d) -> "MacroProject":
        p = cls([VbaModule.from_dict(m) for m in d.get("modules", [])])
        p.codenames = dict(d.get("codenames") or {})
        return p


def _udf_interp(win):
    """The interpreter a VBA Function in a formula runs in: the running
    one when a macro is under way, so its host stays in place."""
    from .vba_host import DesktopHost
    proj = project(win)
    if proj._interp is not None:
        return proj._interp
    return proj.interpreter(DesktopHost(win))


def udf_names(win):
    """Public Functions of the standard modules (cached per code)."""
    proj = project(win)
    mods = proj.all_modules()
    if getattr(win, "_macros_blocked", False):     # Macro Security
        own = {m.name for m in proj.modules}
        mods = [m for m in mods if m.name not in own]
    key = tuple((m.name, m.code) for m in mods if m.kind == "standard")
    cached = getattr(proj, "_udf_cache", None)
    if cached is not None and cached[0] == key:
        return cached[1]
    from .core.vba.parser import parse_module
    names = []
    for m in mods:
        if m.kind != "standard":
            continue
        try:
            mod = parse_module(m.code, m.name, m.kind)
        except Exception:
            continue
        names += [p.name for p in mod.procs.values()
                  if p.kind == "function" and not p.private]
    proj._udf_cache = (key, names)
    return names


def install_on(win, sheet):
    """Put the VBA Functions into one sheet's formula namespace."""
    from .core.vba import install_udfs
    names = udf_names(win)
    prev = getattr(sheet, "_vba_udf_names", set())
    if not prev and not names:
        return False
    sheet._vba_udf_names = install_udfs(
        sheet._eval_ns, sheet._eval_ns_lower, names,
        lambda: _udf_interp(win), prev)
    cache = getattr(sheet, "_compiled_cache", None)
    if cache is not None:
        cache.clear()
    return True


def sync_udfs(win, recalc=True):
    """Make the workbook's public VBA Functions callable from formulas
    on every sheet, then recompute (cells that showed #NAME? come
    right)."""
    wb = getattr(win, "_workbook", None)
    if wb is None:
        return
    changed = False
    for sheet in wb.all_sheets():
        sheet._build_eval_ns()
        changed = install_on(win, sheet) or changed
    if changed and recalc:
        from .vba_host import DesktopHost
        DesktopHost(win).recalc()


def name_error(win, formula) -> bool:
    """A formula just typed shows #NAME?.  True when it is worth another
    try: the function was still being typed in the editor.  A function
    of disabled macros brings the security warning back instead."""
    proj = getattr(win, "_macro_project", None)
    if not proj:
        return False
    ed = getattr(win, "_vba_editor", None)
    if ed is not None and ed.pending():
        ed.commit()
        if not getattr(win, "_macros_blocked", False):
            return True
    if getattr(win, "_macros_blocked", False):
        words = {w.lower() for w in re.findall(r"[^\W\d]\w*(?=\s*\()",
                                               formula)}
        mine = {m.group(2).lower() for mod in proj.modules
                for m in map(_PROC.match, mod.code.split("\n")) if m}
        if words & mine:
            from .macro_security import remind
            remind(win)
    return False


def project(win) -> MacroProject:
    p = getattr(win, "_macro_project", None)
    if p is None:
        p = win._macro_project = MacroProject()
    return p


def set_project(win, proj: Optional[MacroProject]):
    from .macro_recorder import cancel
    from .vba_forms import close_all
    cancel(win, "Macro recording stopped: another workbook was opened")
    close_all(win)
    win._macro_project = proj or MacroProject()
    win._macros_blocked = False         # macro_security.after_open decides
    for t in win.__dict__.pop("_vba_timers", {}).values():
        t.stop()                        # Application.OnTime of the old one
    from .macro_security import _hide_bar
    _hide_bar(win)                      # the old workbook's warning
    if proj is None:                    # a new or another workbook
        from . import python_macros
        python_macros.set_project(win, None)
    sync_udfs(win, recalc=proj is not None)
    ed = getattr(win, "_vba_editor", None)
    if ed is not None:
        ed.reload()


def load_from_excel(win, path, codenames=None) -> int:
    """Read the macros of the Excel file at *path* into the window (none
    of them run).  Returns how many macros it holds."""
    from .core.vba import VbaFormatError, read_macros
    from .core.vba.extract import vba_bin_from_package
    try:
        modules = read_macros(path)
    except (VbaFormatError, OSError) as exc:
        set_project(win, MacroProject())
        win._status_msg(f"The macros in this file could not be read: "
                        f"{exc}", 8000)
        return 0
    proj = MacroProject(modules)
    proj.codenames = dict(codenames or {})
    if modules:
        try:
            proj.original_bin = vba_bin_from_package(path)
        except Exception:
            proj.original_bin = None
        proj.original_code = proj.code_map()
    set_project(win, proj)
    n = len(proj.macros())
    if modules:
        win._status_msg(
            f"This workbook has {n} macro{'s' if n != 1 else ''} — "
            f"View ▸ Macros (Alt+F8) to run them", 10000)
    return n


def write_to_xlsm(win, path):
    """Put the workbook's macros into the .xlsm just written at *path*:
    the file's own vbaProject.bin while the code is unchanged, a new one
    (compiled by Excel when it opens it) otherwise."""
    from .core.vba.package import add_vba
    from .core.vba.project_writer import build_vba_project
    proj = project(win)
    with open(path, "rb") as fh:
        data = fh.read()
    if proj.unchanged() and proj.original_bin:
        vba_bin = proj.original_bin
    else:
        vba_bin = build_vba_project(proj.modules, proj.original_bin)
    data = add_vba(data, vba_bin, proj.codenames)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    import os
    os.replace(tmp, path)


# ── running ──────────────────────────────────────────────────────────
class _Watchdog:
    """Lets the user stop a macro that runs for long (Excel's Esc)."""

    FIRST, AGAIN = 10.0, 20.0

    def __init__(self, win):
        self.win = win
        self.restart()

    def restart(self):
        """The user is at work in a form: start counting afresh."""
        self.start = time.monotonic()
        self.next_ask = self.start + self.FIRST

    def __call__(self):
        from PyQt5.QtCore import QEventLoop
        from PyQt5.QtWidgets import QApplication
        from .vba_forms import raise_failure, showing
        # a click on a form waits for DoEvents, or the macro's end
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents
                                   if showing(self.win)
                                   else QEventLoop.AllEvents)
        raise_failure(self.win)
        now = time.monotonic()
        if now < self.next_ask:
            return False
        ans = QMessageBox.question(
            self.win, "Macro still running",
            f"The macro has been running for {int(now - self.start)} s.\n"
            f"Stop it?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        self.next_ask = time.monotonic() + self.AGAIN
        return ans == QMessageBox.Yes


def run_macro(win, name: str) -> bool:
    """Run macro *name* on the window's workbook.  Every change it makes
    is one undo step."""
    from .macro_security import refuse
    from . import python_macros
    if not find_proc(project(win), name)[0] and \
            python_macros.has_macro(win, name):
        return python_macros.run_macro(win, name)
    if refuse(win):
        return False
    _commit_editor(win)
    ok = run_in_window(win, f"Run macro {name}",
                       lambda interp: interp.run(name))
    if ok is not None:
        win._status_msg(f"Macro {name} {'finished' if ok else 'stopped'}",
                        4000 if ok else 6000)
    return bool(ok)


def show_form(win, name: str) -> bool:
    """Show UserForm *name*, from the Visual Basic editor."""
    from .macro_security import refuse
    if refuse(win):
        return False
    _commit_editor(win)
    return bool(run_in_window(
        win, f"Show {name}", lambda interp: interp.forms.default(
            interp.modules[name.lower()]).m_show()))


def run_in_window(win, label, fn):
    """``fn(interpreter)`` on the live grid, as one undo step called
    *label*.  True when it finished, False when the user stopped it, None
    after an error (shown)."""
    from .core.vba.interp import AbortSignal, EndSignal
    from .vba_forms import HandlerError, raise_failure
    from .vba_host import DesktopHost
    from .vba_host_more import show_books
    host = DesktopHost(win)
    was, win._macro_running = getattr(win, "_macro_running", False), True
    interp = error = None
    ok = True
    try:
        interp = project(win).interpreter(host, _Watchdog(win))
        host.begin(label)
        try:
            fn(interp)
            raise_failure(win)
        except AbortSignal:
            ok = False
        except EndSignal:               # End, in a form's handler
            interp.forms.end()
        except HandlerError as exc:
            error = exc.error
        except RecursionError:
            error = VbaError(28)
        finally:
            host.end()
    except (VbaSyntaxError, VbaError) as exc:
        error = exc
    finally:
        win._macro_running = was
        win._form_failure = None
        if interp is not None and (error is not None or not ok):
            interp.forms.end()          # as the End button of Excel's box
    if interp is not None and not was:
        show_books(win, interp.app)
    if error is None:
        return ok
    if isinstance(error, VbaSyntaxError):
        _compile_error(win, error)
    else:
        _runtime_error(win, error, interp)
    return None


def _compile_error(win, exc: VbaSyntaxError):
    box = QMessageBox(QMessageBox.Warning, "Macro compile error",
                      f"Compile error in {exc.module or 'module'}, line "
                      f"{exc.line}:\n\n{exc.message}", parent=win)
    box.addButton("OK", QMessageBox.AcceptRole)
    debug = box.addButton("Show code", QMessageBox.ActionRole)
    box.exec_()
    if box.clickedButton() is debug:
        open_editor(win, exc.module, exc.line)


def _runtime_error(win, exc: VbaError, interp):
    where = ""
    module = None
    if interp is not None and exc.proc:
        p = interp.find_macro(exc.proc)
        module = p.module if p else None
        where = f"\n\nIn {module + '.' if module else ''}{exc.proc}" \
                f", line {exc.line}"
    box = QMessageBox(QMessageBox.Warning, "Macro error",
                      f"Run-time error '{exc.number}':\n\n"
                      f"{exc.description}{where}", parent=win)
    box.addButton("End", QMessageBox.AcceptRole)
    debug = box.addButton("Debug", QMessageBox.ActionRole) \
        if module else None
    box.exec_()
    if debug is not None and box.clickedButton() is debug:
        open_editor(win, module, exc.line)


# ── undo for code edits ──────────────────────────────────────────────
class MacroCodeCmd(QUndoCommand):
    """A change to the macro code (edited, module added or removed) on
    the workbook's undo stack: undoable, and marks the file unsaved."""

    def __init__(self, win, old_modules, new_modules, label):
        super().__init__(label)
        self.win = win
        self.old = [m.to_dict() for m in old_modules]
        self.new = [m.to_dict() for m in new_modules]
        self._first = True

    def _apply(self, mods):
        proj = project(self.win)
        proj.modules = [VbaModule.from_dict(d) for d in mods]
        proj.invalidate()
        sync_udfs(self.win)
        ed = getattr(self.win, "_vba_editor", None)
        if ed is not None:
            ed.reload()

    def redo(self):
        if self._first:
            self._first = False
            return
        self._apply(self.new)

    def undo(self):
        self._apply(self.old)


def _snapshot(proj):
    return [VbaModule.from_dict(m.to_dict()) for m in proj.modules]


def _push_change(win, before, label):
    proj = project(win)
    proj.invalidate()
    sync_udfs(win)
    stack = getattr(win, "_undo_stack", None)
    if stack is not None:
        stack.push(MacroCodeCmd(win, before, proj.modules, label))


def _commit_editor(win):
    ed = getattr(win, "_vba_editor", None)
    if ed is not None:
        ed.commit()


# ── procedures in source ─────────────────────────────────────────────
_PROC = re.compile(r"^\s*(?:(?:Public|Private|Friend)\s+)?(?:Static\s+)?"
                   r"(Sub|Function|Property\s+(?:Get|Let|Set))\s+(\w+)",
                   re.I)
_END = re.compile(r"^\s*End\s+(Sub|Function|Property)\b", re.I)


def proc_lines(code: str, name: str):
    """(first, last) 0-based line numbers of procedure *name*, or None."""
    lines = code.split("\n")
    for i, line in enumerate(lines):
        m = _PROC.match(line)
        if m and m.group(2).lower() == name.lower():
            for j in range(i + 1, len(lines)):
                if _END.match(lines[j]):
                    return i, j
            return i, len(lines) - 1
    return None


def find_proc(proj, macro: str):
    """(module, line index) where *macro* is defined."""
    mod_name, _, proc = macro.rpartition(".")
    for m in proj.modules:
        if mod_name and m.name.lower() != mod_name.lower():
            continue
        span = proc_lines(m.code, proc)
        if span is not None:
            return m, span[0]
    return None, None


# ── the Macros dialog ────────────────────────────────────────────────
class MacrosDialog(QDialog):
    """View ▸ Macros: run, edit, create or delete a macro."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Macro")
        self.resize(460, 360)
        outer = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(QLabel("Macro name:"))
        self.name = QLineEdit()
        left.addWidget(self.name)
        self.list = QListWidget()
        left.addWidget(self.list, 1)
        self.where = QLabel("Macros in: This Workbook")
        self.where.setStyleSheet("color: palette(mid);")
        left.addWidget(self.where)
        self.desc = QLabel("")
        self.desc.setWordWrap(True)
        left.addWidget(self.desc)
        outer.addLayout(left, 1)
        right = QVBoxLayout()
        self.run_btn = QPushButton("Run")
        self.edit_btn = QPushButton("Edit")
        self.create_btn = QPushButton("Create")
        self.delete_btn = QPushButton("Delete")
        self.vb_btn = QPushButton("Visual Basic…")
        cancel = QPushButton("Cancel")
        for b in (self.run_btn, self.edit_btn, self.create_btn,
                  self.delete_btn, self.vb_btn):
            right.addWidget(b)
        right.addStretch(1)
        right.addWidget(cancel)
        outer.addLayout(right)
        self.run_btn.setDefault(True)
        self.run_btn.clicked.connect(self._run)
        self.edit_btn.clicked.connect(self._edit)
        self.create_btn.clicked.connect(self._create)
        self.delete_btn.clicked.connect(self._delete)
        self.vb_btn.clicked.connect(lambda: (self.accept(),
                                             open_editor(self.win)))
        cancel.clicked.connect(self.reject)
        self.list.currentTextChanged.connect(self._picked)
        self.list.itemDoubleClicked.connect(lambda _i: self._run())
        self.name.textChanged.connect(self._typed)
        self._fill()

    def _fill(self):
        self.list.clear()
        try:
            names = project(self.win).macros()
        except Exception:
            names = []
        try:                    # the add-ins' (Personal Macro Workbook)
            from .addins import loaded_modules
            from .core.vba import macro_names
            names += [n for n in macro_names(loaded_modules(
                [m.name for m in project(self.win).modules]))
                if n not in names]
        except Exception:
            pass
        try:                    # the workbook's Python macros
            from . import python_macros
            names += [n for n, _m in python_macros.project(self.win).macros()
                      if n not in names]
        except Exception:
            pass
        self.list.addItems(names)
        if names:
            self.list.setCurrentRow(0)
        self._typed(self.name.text())

    def _picked(self, text):
        if text and text != self.name.text():
            self.name.blockSignals(True)
            self.name.setText(text)
            self.name.blockSignals(False)
        self._typed(text)
        proj = project(self.win)
        mod, line = find_proc(proj, text) if text else (None, None)
        if mod is None and text:
            from . import python_macros
            pmod, _l = python_macros.project(self.win).find(text)
            if pmod is not None:
                self.desc.setText(f"Python, in module {pmod.name}")
                return
        self.desc.setText(f"In module {mod.name}" if mod else "")

    def _typed(self, text):
        exists = bool(text) and any(
            self.list.item(i).text().lower() == text.lower()
            for i in range(self.list.count()))
        self.run_btn.setEnabled(exists)
        self.edit_btn.setEnabled(exists)
        self.delete_btn.setEnabled(exists)
        self.create_btn.setEnabled(bool(text) and not exists and
                                   bool(re.fullmatch(r"[A-Za-z]\w*", text)))

    def _run(self):
        name = self.name.text().strip()
        if not name:
            return
        self.accept()
        QTimer.singleShot(0, lambda: run_macro(self.win, name))

    def _edit(self):
        name = self.name.text().strip()
        mod, line = find_proc(project(self.win), name)
        if mod is None:
            from . import python_macros
            pmod, pline = python_macros.project(self.win).find(name)
            if pmod is not None:
                self.accept()
                python_macros.open_editor(self.win, pmod.name, pline + 1)
                return
        self.accept()
        open_editor(self.win, mod.name if mod else None,
                    (line + 1) if line is not None else None)

    def _create(self):
        name = self.name.text().strip()
        proj = project(self.win)
        before = _snapshot(proj)
        mod = next((m for m in proj.modules if m.kind == "standard"), None)
        if mod is None:
            mod = VbaModule(proj.unique_name("Module"), "", "standard")
            proj.modules.append(mod)
        code = mod.code.rstrip("\n")
        start = len(code.split("\n")) + (2 if code else 0)
        mod.code = (code + "\n\n" if code else "") + \
            f"Sub {name}()\n\n\nEnd Sub\n"
        _push_change(self.win, before, f"Create macro {name}")
        self.accept()
        open_editor(self.win, mod.name, start + 1)

    def _delete(self):
        name = self.name.text().strip()
        proj = project(self.win)
        mod, _line = find_proc(proj, name)
        if mod is None:
            from . import python_macros
            if python_macros.project(self.win).find(name)[0] is not None:
                QMessageBox.information(
                    self, "Macro", f"'{name}' is a Python macro: delete "
                    f"its def in the Python editor (Edit).")
            return
        if QMessageBox.question(self, "Macro",
                                f"Delete macro '{name}'?") != \
                QMessageBox.Yes:
            return
        before = _snapshot(proj)
        lines = mod.code.split("\n")
        a, b = proc_lines(mod.code, name.rpartition(".")[2])
        del lines[a:b + 1]
        while a < len(lines) and a > 0 and not lines[a].strip() and \
                not lines[a - 1].strip():
            del lines[a]
        mod.code = "\n".join(lines)
        _push_change(self.win, before, f"Delete macro {name}")
        self._fill()


def open_macros_dialog(win):
    _commit_editor(win)
    MacrosDialog(win).exec_()


# ── the Visual Basic editor ──────────────────────────────────────────
_KEYWORDS = (
    "and as boolean byref byte byval call case const currency date "
    "declare dim do double each else elseif empty end enum erase error "
    "exit explicit false for friend function get global gosub goto if "
    "implements in integer is let like long loop me mod new next not "
    "nothing null object on option optional or paramarray preserve "
    "private property public redim rem resume select set single static "
    "step stop string sub then to true type until variant wend while "
    "with xor").split()


class VbaHighlighter(QSyntaxHighlighter):
    def __init__(self, doc, dark=False):
        super().__init__(doc)
        self.kw = QTextCharFormat()
        self.kw.setForeground(QColor("#569CD6" if dark else "#00008B"))
        self.comment = QTextCharFormat()
        self.comment.setForeground(QColor("#6A9955" if dark else "#008000"))
        self.string = QTextCharFormat()
        self.string.setForeground(QColor("#CE9178" if dark else "#A31515"))
        self.rx_kw = re.compile(r"\b(" + "|".join(_KEYWORDS) + r")\b", re.I)

    def highlightBlock(self, text):
        for m in self.rx_kw.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), self.kw)
        in_str = False
        start = 0
        for i, ch in enumerate(text):
            if ch == '"':
                if in_str:
                    self.setFormat(start, i - start + 1, self.string)
                else:
                    start = i
                in_str = not in_str
            elif ch == "'" and not in_str:
                self.setFormat(i, len(text) - i, self.comment)
                return
        m = re.match(r"^\s*Rem\b", text, re.I)
        if m:
            self.setFormat(0, len(text), self.comment)


class _Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    """Monospaced code with line numbers; Tab indents four spaces."""

    def __init__(self, parent=None):
        super().__init__(parent)
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(max(font.pointSize(), 12))
        self.setFont(font)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ")
                                * 4)
        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(lambda _n: self._margins())
        self.updateRequest.connect(self._scroll_gutter)
        self._margins()
        dark = self.palette().base().color().lightness() < 128
        self.highlighter = VbaHighlighter(self.document(), dark)

    def gutter_width(self):
        digits = len(str(max(1, self.blockCount())))
        return 10 + self.fontMetrics().horizontalAdvance("9") * max(3,
                                                                    digits)

    def _margins(self):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _scroll_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(),
                               rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(),
                                      self.gutter_width(), cr.height()))

    def paint_gutter(self, event):
        p = QPainter(self.gutter)
        pal = self.palette()
        p.fillRect(event.rect(), pal.alternateBase())
        block = self.firstVisibleBlock()
        num = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(
            self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        p.setPen(pal.mid().color())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                p.drawText(0, top, self.gutter.width() - 4,
                           self.fontMetrics().height(), Qt.AlignRight,
                           str(num + 1))
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            num += 1

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Tab and not e.modifiers():
            self.insertPlainText("    ")
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            # keep the indentation of the line above
            line = self.textCursor().block().text()
            indent = line[:len(line) - len(line.lstrip(" "))]
            super().keyPressEvent(e)
            self.insertPlainText(indent)
            return
        super().keyPressEvent(e)

    def goto_line(self, line):
        block = self.document().findBlockByNumber(max(0, line - 1))
        cur = QTextCursor(block)
        self.setTextCursor(cur)
        self.centerCursor()
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(255, 235, 59, 90))
        sel.format.setProperty(QTextFormat.FullWidthSelection, True)
        sel.cursor = cur
        self.setExtraSelections([sel])


class VbaEditor(QMainWindow):
    """The Visual Basic editor: the project's modules, their code, and
    the Immediate window (Debug.Print output, ? expression)."""

    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setWindowTitle("Visual Basic for Applications — kSheet")
        self.resize(1000, 700)
        self.current: Optional[VbaModule] = None
        self._loaded_code = ""
        self._before = None

        tb = QToolBar("Code", self)
        tb.setMovable(False)
        self.addToolBar(tb)
        from . import icons

        def act(text, icon, slot, key=None, tip=None):
            a = QAction(icons.themed_icon(icon), text, self)
            a.triggered.connect(slot)
            if key:
                a.setShortcut(QKeySequence(key))
            a.setToolTip(tip or text + (f" ({key})" if key else ""))
            tb.addAction(a)
            return a

        act("Run", "mdi.play", self.run_current, "F5",
            "Run the macro the cursor is in (F5)")
        tb.addSeparator()
        act("Module", "mdi.file-code-outline", self.add_module, None,
            "Insert a module")
        act("Class Module", "mdi.file-cog-outline",
            lambda: self.add_module("class"), None, "Insert a class module")
        act("Rename", "mdi.rename-box", self.rename_module)
        act("Remove", "mdi.delete-outline", self.remove_module)
        tb.addSeparator()
        act("Compile", "mdi.check-all", self.compile, "Ctrl+Shift+B",
            "Check every module for syntax errors")
        act("Macros", "mdi.format-list-bulleted", self.macros_dialog,
            None, "The Macros dialog (Alt+F8)")
        tb.addSeparator()
        act("To Python", "mdi.language-python", self.to_python, None,
            "Convert this module into a Python module (the VBA stays)")

        # Macros that came with a file and are not enabled yet: compiling
        # them works, running them and using them in cells does not.
        self.addToolBarBreak(Qt.TopToolBarArea)
        self.banner = QToolBar("Macros disabled", self)
        self.banner.setMovable(False)
        self.banner.setStyleSheet(
            "QToolBar { background: #fff4ce; } QLabel { color: #3b3000; "
            "padding: 2px 8px; }")
        self.banner.addWidget(QLabel(
            "<b>These macros are disabled.</b> They do not run, and their "
            "functions show #NAME? in cells."))
        self.enable_button = QPushButton("Enable Content")
        self.enable_button.clicked.connect(self._enable)
        self.banner.addWidget(self.enable_button)
        self.addToolBar(Qt.TopToolBarArea, self.banner)
        self.show_blocked()

        split = QSplitter(Qt.Horizontal, self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("Project — VBAProject")
        self.tree.itemClicked.connect(self._tree_clicked)
        split.addWidget(self.tree)
        right = QSplitter(Qt.Vertical)
        self.code = CodeEditor()
        self.code.setPlaceholderText("Insert a module to write a macro.")
        right.addWidget(self.code)
        imm = QWidget()
        iv = QVBoxLayout(imm)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.addWidget(QLabel("Immediate"))
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(self.code.font())
        iv.addWidget(self.output, 1)
        self.input = QLineEdit()
        self.input.setFont(self.code.font())
        self.input.setPlaceholderText("? expression, or a statement "
                                      "— Enter runs it")
        self.input.returnPressed.connect(self.immediate)
        iv.addWidget(self.input)
        right.addWidget(imm)
        right.setSizes([520, 160])
        split.addWidget(right)
        split.setSizes([220, 780])
        self.setCentralWidget(split)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(1500)
        self._timer.timeout.connect(self.commit)
        self.code.textChanged.connect(self._timer.start)
        project(win).listeners.append(self._print)
        self.reload()

    def show_blocked(self):
        from .macro_security import blocked
        self.banner.setVisible(blocked(self.win))

    def _enable(self):
        from .macro_security import enable
        self.commit()
        enable(self.win, run_open=False)

    def pending(self) -> bool:
        """Something typed and not stored yet."""
        return self.current is not None and self.code.toPlainText() not in (
            self.current.code, self._loaded_code)

    def event(self, e):
        # Back to the workbook: the functions just typed must be there.
        if e.type() == QEvent.WindowDeactivate and hasattr(self, "_timer"):
            self.commit()
        return super().event(e)

    # modules ------------------------------------------------------------
    def reload(self):
        self.show_blocked()
        proj = project(self.win)
        if self._print not in proj.listeners:
            proj.listeners.append(self._print)
        keep = self.current.name if self.current else None
        self.tree.clear()
        groups = {}
        for m in proj.modules:
            kind = m.kind if m.kind in _KIND_TITLES else "standard"
            g = groups.get(kind)
            if g is None:
                g = groups[kind] = QTreeWidgetItem(self.tree,
                                                   [_KIND_TITLES[kind]])
                g.setExpanded(True)
            it = QTreeWidgetItem(g, [m.name])
            it.setData(0, Qt.UserRole, m.name)
        target = proj.module(keep) if keep else None
        if target is None:
            target = next((m for m in proj.modules if m.kind == "standard"
                           and m.code.strip()), None) or \
                (proj.modules[0] if proj.modules else None)
        self.show_module(target)

    def show_module(self, mod: Optional[VbaModule], line=None):
        self.commit()
        self.current = mod
        self.code.blockSignals(True)
        self.code.setPlainText(mod.code if mod else "")
        self.code.blockSignals(False)
        self.code.setReadOnly(mod is None)
        self._loaded_code = mod.code if mod else ""
        self._before = None
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                it = g.child(j)
                if mod and it.data(0, Qt.UserRole) == mod.name:
                    self.tree.setCurrentItem(it)
        if line:
            self.code.goto_line(line)

    def _tree_clicked(self, item, _col):
        name = item.data(0, Qt.UserRole)
        if name:
            self.show_module(project(self.win).module(name))

    def commit(self):
        """Store the code being edited (one undo step on the workbook)."""
        self._timer.stop()
        mod = self.current
        if mod is None:
            return
        text = self.code.toPlainText()
        # Nothing typed since the code was shown: a change made
        # elsewhere (Record Macro, View Code, undo) must not be undone
        # by writing the editor's older copy back.
        if text == mod.code or text == self._loaded_code:
            return
        proj = project(self.win)
        before = _snapshot(proj)
        mod.code = text
        self._loaded_code = text
        _push_change(self.win, before, f"Edit macro code ({mod.name})")

    def add_module(self, kind="standard"):
        self.commit()
        proj = project(self.win)
        before = _snapshot(proj)
        base = "Class" if kind == "class" else "Module"
        mod = VbaModule(proj.unique_name(base),
                        "Option Explicit\n\n" if kind == "standard" else "",
                        kind)
        proj.modules.append(mod)
        _push_change(self.win, before, f"Insert {mod.name}")
        self.current = mod
        self.reload()

    def rename_module(self):
        mod = self.current
        if mod is None:
            return
        if mod.kind == "document":
            QMessageBox.information(self, "Rename",
                                    "Sheet and workbook modules keep "
                                    "their names.")
            return
        name, ok = QInputDialog.getText(self, "Rename module", "Name:",
                                        text=mod.name)
        name = name.strip()
        if not ok or not name or name == mod.name:
            return
        if not re.fullmatch(r"[A-Za-z]\w*", name) or \
                project(self.win).module(name):
            QMessageBox.warning(self, "Rename", f"'{name}' cannot be used.")
            return
        self.commit()
        proj = project(self.win)
        before = _snapshot(proj)
        mod.name = name
        _push_change(self.win, before, f"Rename module {name}")
        self.reload()

    def remove_module(self):
        mod = self.current
        if mod is None or mod.kind == "document":
            return
        if QMessageBox.question(self, "Remove module",
                                f"Remove {mod.name}?  Ctrl+Z in the "
                                f"workbook brings it back.") != \
                QMessageBox.Yes:
            return
        self.commit()
        proj = project(self.win)
        before = _snapshot(proj)
        proj.modules = [m for m in proj.modules if m is not mod]
        _push_change(self.win, before, f"Remove {mod.name}")
        self.current = None
        self.reload()

    # running ------------------------------------------------------------
    def compile(self):
        from .core.vba import compile_errors
        self.commit()
        errs = compile_errors(project(self.win).modules)
        if not errs:
            sync_udfs(self.win)
            from .macro_security import blocked
            self._print("Compiled: no errors." + (
                " The macros are disabled: click Enable Content to use "
                "them." if blocked(self.win) else ""))
            return True
        name, err = errs[0]
        self.show_module(project(self.win).module(name), err.line)
        QMessageBox.warning(self, "Compile error",
                            f"{name}, line {err.line}:\n\n{err.message}")
        return False

    def run_current(self):
        self.commit()
        mod = self.current
        line = self.code.textCursor().blockNumber()
        name = None
        if mod is not None and mod.kind == "form":
            show_form(self.win, mod.name)       # as F5 in Excel
            return
        if mod is not None:
            lines = mod.code.split("\n")
            for i in range(min(line, len(lines) - 1), -1, -1):
                m = _PROC.match(lines[i])
                if m:
                    span = proc_lines(mod.code, m.group(2))
                    if span and span[0] <= line <= span[1] and \
                            m.group(1).lower() == "sub":
                        name = m.group(2) if mod.kind == "standard" \
                            else f"{mod.name}.{m.group(2)}"
                    break
        if name is None:
            self.macros_dialog()
            return
        run_macro(self.win, name)

    def macros_dialog(self):
        open_macros_dialog(self.win)

    def to_python(self):
        """This module as a new Python module, opened in the Python
        editor."""
        self.commit()
        mod = self.current
        if mod is None or not mod.code.strip():
            return
        from . import python_macros
        made = python_macros.from_vba(self.win, project(self.win).modules,
                                      only=[mod.name])
        if not made:
            return
        name, todos = made[0]
        ed = python_macros.open_editor(self.win, module=name)
        ed._print(f"VBA {mod.name} → Python {name}" + (
            f" ({todos} place{'s' if todos != 1 else ''} marked TODO)"
            if todos else ""))

    def immediate(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self._print("> " + text)
        self.commit()
        from .macro_security import refuse
        if refuse(self.win):
            self._print("The macros in this workbook are disabled.")
            return
        from .core.vba.interp import AbortSignal, EndSignal
        from .vba_forms import HandlerError
        from .vba_host import DesktopHost
        proj = project(self.win)
        host = DesktopHost(self.win)
        try:
            interp = proj.interpreter(host, _Watchdog(self.win))
        except VbaSyntaxError as exc:
            self._print(str(exc))
            return
        body = ("Debug.Print " + text[1:]) if text.startswith("?") else text
        host.begin("Immediate: " + text[:40])
        was = getattr(self.win, "_macro_running", False)
        self.win._macro_running = True
        try:
            mod = interp.add_module("__immediate__",
                                    f"Sub __imm__()\n{body}\nEnd Sub\n")
            interp.call_proc(mod.procs["__imm__"], [], {})
        except VbaSyntaxError as exc:
            self._print(f"Compile error: {exc.message}")
        except VbaError as exc:
            self._print(str(exc))
        except HandlerError as exc:
            self._print(str(exc.error))
            interp.forms.end()
        except EndSignal:
            interp.forms.end()
        except AbortSignal:
            self._print("Stopped.")
            interp.forms.end()
        finally:
            interp.modules.pop("__immediate__", None)
            host.end()
            self.win._macro_running = was
            if not was:
                from .vba_host_more import show_books
                show_books(self.win, interp.app)

    def _print(self, text):
        self.output.appendPlainText(text)

    def closeEvent(self, e):
        self.commit()
        super().closeEvent(e)


def open_editor(win, module_name=None, line=None):
    ed = getattr(win, "_vba_editor", None)
    if ed is None:
        ed = win._vba_editor = VbaEditor(win)
    else:
        ed.reload()
    if module_name:
        mod = project(win).module(module_name)
        if mod is not None:
            ed.show_module(mod, line)
    ed.show()
    ed.raise_()
    ed.activateWindow()
    return ed


__all__ = ["MacroProject", "project", "set_project", "load_from_excel",
           "run_macro", "open_macros_dialog", "open_editor",
           "QDialogButtonBox", "QFont"]
