# KherveSheet — Python modules and Python macros
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""The workbook's Python modules: code shared by every =PY cell (their
functions are callable from cells and formulas) and Python macros —
module functions that take no argument, run like VBA macros with
Excel's objects (``Range``, ``Cells``, ``ActiveSheet`` …, see
:mod:`core.vba.pyxl`), one undo step per run.

Modules are kept in the ``.ksheet`` (attribute ``py_modules``).  Like
=PY cells, a file's modules only run once the user trusts the file.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import time
import traceback
from typing import List, Optional

from PyQt5.QtWidgets import QMessageBox, QUndoCommand

from .core.vba.interp import _Signal

#: a module's name: a Python identifier
NAME_RE = re.compile(r"[A-Za-z_]\w*\Z")


class PyModule:
    def __init__(self, name: str, code: str = ""):
        self.name = name
        self.code = code

    def to_dict(self):
        return {"name": self.name, "code": self.code}

    @classmethod
    def from_dict(cls, d):
        return cls(str(d.get("name") or "Module1"), str(d.get("code") or ""))


class PyProject:
    def __init__(self, modules: Optional[List[PyModule]] = None):
        self.modules: List[PyModule] = list(modules or [])
        self.trusted = True         # the user's own; False until a file's
        self.loaded_key = None      # (namespace id, code) last executed
        self.listeners = []         # print(text) — the editors' consoles

    def __bool__(self):
        return bool(self.modules)

    def module(self, name) -> Optional[PyModule]:
        low = (name or "").lower()
        return next((m for m in self.modules if m.name.lower() == low), None)

    def unique_name(self, base="Module"):
        n = 1
        while self.module(f"{base}{n}") is not None:
            n += 1
        return f"{base}{n}"

    def macros(self):
        """[(macro, module)] in module order."""
        from .core.vba.pyxl import defined_functions
        out = []
        for m in self.modules:
            out += [(f, m.name) for f in defined_functions(m.code)]
        return out

    def find(self, macro):
        """(module, line) of ``def macro``, or (None, None)."""
        pat = re.compile(rf"^def\s+{re.escape(macro)}\s*\(")
        for m in self.modules:
            for i, line in enumerate(m.code.split("\n")):
                if pat.match(line):
                    return m, i
        return None, None

    def to_dict(self):
        return {"modules": [m.to_dict() for m in self.modules]}

    @classmethod
    def from_dict(cls, d):
        p = cls([PyModule.from_dict(m) for m in (d or {}).get("modules", [])])
        return p

    def say(self, text):
        for fn in list(self.listeners):
            try:
                fn(text)
            except Exception:
                pass


def project(win) -> PyProject:
    p = getattr(win, "_py_project", None)
    if p is None:
        p = win._py_project = PyProject()
    return p


def set_project(win, proj: Optional[PyProject]):
    win._py_project = proj or PyProject()
    ed = getattr(win, "_py_editor", None)
    if ed is not None:
        ed.reload()


# ── undo ─────────────────────────────────────────────────────────────
class PyModulesCmd(QUndoCommand):
    """A change to the Python modules (code, add, rename, remove)."""

    def __init__(self, win, before, after, label):
        super().__init__(label)
        self.win, self.before, self.after = win, before, after

    def _apply(self, mods):
        proj = project(self.win)
        proj.modules = [PyModule(n, c) for n, c in mods]
        proj.loaded_key = None
        ed = getattr(self.win, "_py_editor", None)
        if ed is not None:
            ed.reload()

    def redo(self):
        self._apply(self.after)

    def undo(self):
        self._apply(self.before)


def snapshot(proj):
    return [(m.name, m.code) for m in proj.modules]


def push_change(win, before, label):
    after = snapshot(project(win))
    if after == before:
        return
    cmd = PyModulesCmd(win, before, after, label)
    stack = getattr(win, "_undo_stack", None)
    if stack is None:
        return
    stack.push(cmd)


def commit_editor(win):
    ed = getattr(win, "_py_editor", None)
    if ed is not None:
        ed.commit()


# ── the namespace ────────────────────────────────────────────────────
def _sheet(win, sheet=None):
    if sheet is not None:
        return sheet
    try:
        return win._active_sheet()
    except Exception:
        return None


def namespace(win, sheet=None):
    """The shared =PY namespace (with VBA's names in its builtins)."""
    from .core.vba import pyxl
    s = _sheet(win, sheet)
    if s is None:
        return None, None
    rt = s._py_runtime()
    g = rt._ensure_globals()
    pyxl.install(g)
    return rt, g


def ensure_loaded(win, sheet=None, force=False) -> List[str]:
    """Run the modules in the shared namespace if their code changed
    since they last ran.  Returns error messages (empty when fine)."""
    proj = project(win)
    if not proj.modules or not proj.trusted:
        return []
    rt, g = namespace(win, sheet)
    if g is None:
        return []
    key = (id(g), tuple(snapshot(proj)))
    if not force and proj.loaded_key == key:
        return []
    errors = []
    s = _sheet(win, sheet)
    for m in proj.modules:
        buf = io.StringIO()
        prev = rt._sheet, rt._cur_cell, rt._written
        rt._sheet, rt._cur_cell, rt._written = s, (-1, -1), set()
        try:
            with contextlib.redirect_stdout(buf):
                code = compile(m.code, f"<{m.name}>", "exec")
                rt._call_with_timeout(lambda c=code: exec(c, g))  # noqa: S102
        except Exception:
            errors.append(f"{m.name}: " + _short_tb(m.name))
        finally:
            rt._sheet, rt._cur_cell, rt._written = prev
        if buf.getvalue():
            proj.say(buf.getvalue().rstrip("\n"))
    proj.loaded_key = key
    try:
        s._sync_py_udfs()
    except Exception:
        pass
    for e in errors:
        proj.say(e)
    return errors


def _short_tb(module_name):
    """The traceback from the module's own lines down."""
    etype, exc, tb = sys.exc_info()
    lines = traceback.format_exception(etype, exc, tb)
    keep = [ln for ln in lines if "khervesheet" not in ln or
            f"<{module_name}>" in ln]
    return "".join(keep).rstrip()


def error_line(text, module_name):
    m = None
    for m in re.finditer(rf'File "<{re.escape(module_name)}>", line (\d+)',
                         text or ""):
        pass
    return int(m.group(1)) if m else None


# ── running ──────────────────────────────────────────────────────────
class _Guard:
    """Lets the user stop a long macro (as VBA's Esc does): the GUI
    keeps breathing, and after a while it asks."""

    def __init__(self, win):
        from .macros import _Watchdog
        self.dog = _Watchdog(win)
        self.n = 0
        self.last = time.monotonic()

    def trace(self, frame, event, arg):
        self.n += 1
        if self.n % 2000 == 0 and time.monotonic() - self.last > 0.25:
            self.last = time.monotonic()
            if self.dog():
                raise KeyboardInterrupt("Macro stopped")
        return self.trace


def _ks_overrides(g, win, sheet):
    """ks()/ks_set() inside a macro: read the active sheet, write through
    Excel's Range so the change is part of the macro's undo step."""
    from .python_engine import resolve_ref

    def ks(ref):
        return resolve_ref(win._active_sheet() or sheet, str(ref))

    def ks_set(ref, value):
        rng = g["__builtins__"]["Range"](str(ref))
        if hasattr(value, "tolist"):
            value = value.tolist()
        if isinstance(value, (list, tuple)):
            if value and all(isinstance(r, (list, tuple)) for r in value):
                w = max(len(r) for r in value)
                rng.Cells(1, 1).Resize(len(value), w).Value = \
                    [list(r) + [None] * (w - len(r)) for r in value]
            elif rng.Rows.Count == 1 and rng.Columns.Count > 1:
                rng.Cells(1, 1).Resize(1, len(value)).Value = [list(value)]
            else:
                rng.Cells(1, 1).Resize(len(value), 1).Value = \
                    [[x] for x in value]
        else:
            rng.Value = value
        return value
    return {"ks": ks, "xl": ks, "cell": ks, "ks_set": ks_set,
            "write": ks_set}


def _interpreter(win, host):
    """The VBA project's interpreter (so Run("VbaMacro") works), or a
    bare one when the VBA does not compile."""
    from . import macros
    from .core.vba import make_interpreter
    try:
        return macros.project(win).interpreter(host, None)
    except Exception:
        return make_interpreter([], host)


def run_code(win, label, fn, show_errors=True, out=None):
    """Call *fn()* as a macro: Excel's objects bound, stdout to the
    consoles, every change one undo step.  Returns (ok, value)."""
    from .core.vba import pyxl
    from .vba_host import DesktopHost
    proj = project(win)
    sheet = _sheet(win)
    rt, g = namespace(win)
    if g is None:
        return False, None
    host = DesktopHost(win)
    interp = _interpreter(win, host)
    saved = {k: g.get(k) for k in ("ks", "xl", "cell", "ks_set", "write")}
    g.update(_ks_overrides(g, win, sheet))
    buf = io.StringIO()
    guard = _Guard(win)
    host.begin(label)
    was, win._macro_running = getattr(win, "_macro_running", False), True
    ok, value = True, None
    old_trace = sys.gettrace()
    try:
        with pyxl.running(g, interp), contextlib.redirect_stdout(buf):
            sys.settrace(guard.trace)
            try:
                value = fn()
            finally:
                sys.settrace(old_trace)
    except KeyboardInterrupt:
        ok = False
        proj.say("Stopped.")
    except (Exception, _Signal):        # _Signal: from a form's handler
        ok = False
        tb = _short_tb_any()
        proj.say(tb)
        if out is not None:
            out.append(tb)
        if show_errors:
            _show_error(win, label, tb)
    finally:
        for k, v in saved.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v
        if host.started:
            host.end()
        win._macro_running = was
        if not was:
            from .vba_host_more import show_books
            show_books(win, interp.app)
    text = buf.getvalue().rstrip("\n")
    if text:
        proj.say(text)
        if out is not None:
            out.append(text)
    return ok, value


def _short_tb_any():
    etype, exc, tb = sys.exc_info()
    lines = traceback.format_exception(etype, exc, tb)
    keep = [ln for ln in lines
            if ("khervesheet" not in ln and "contextlib" not in ln)
            or 'File "<' in ln]
    return "".join(keep).rstrip()


def _show_error(win, label, tb):
    last = tb.strip().splitlines()[-1] if tb.strip() else "Error"
    box = QMessageBox(win)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Python macro")
    box.setText(f"{label} stopped with an error:\n\n{last}")
    box.setDetailedText(tb)
    debug = box.addButton("Debug", QMessageBox.AcceptRole)
    box.addButton(QMessageBox.Close)
    box.exec_()
    if box.clickedButton() is debug:
        proj = project(win)
        for m in proj.modules:
            line = error_line(tb, m.name)
            if line:
                open_editor(win, module=m.name, line=line)
                return
        open_editor(win)


def has_macro(win, name) -> bool:
    name = (name or "").rpartition(".")[2]
    return any(n == name for n, _m in project(win).macros())


def run_macro(win, name: str) -> bool:
    """Run Python macro *name* (``func`` or ``Module.func``)."""
    proj = project(win)
    commit_editor(win)
    func = name.rpartition(".")[2]
    if not proj.trusted:
        if QMessageBox.question(
                win, "Python macros",
                "This workbook's Python modules have not been allowed to "
                "run.  Run them now?\n\nOnly do this if you trust the "
                "file.") != QMessageBox.Yes:
            return False
        proj.trusted = True
    errors = ensure_loaded(win)
    if errors:
        _show_error(win, f"Module {errors[0].split(':')[0]}",
                    "\n".join(errors))
        return False
    rt, g = namespace(win)
    fn = g.get(func) if g is not None else None
    if not callable(fn):
        QMessageBox.warning(win, "Macro", f"Cannot run the macro '{name}'.")
        return False
    ok, _v = run_code(win, f"Run macro {func}", fn)
    win._status_msg(f"Macro {func} {'finished' if ok else 'stopped'}", 4000)
    return ok


def run_statement(win, text):
    """The console: run *text* in the shared namespace as a macro;
    an expression prints its value."""
    import ast
    proj = project(win)
    ensure_loaded(win)
    rt, g = namespace(win)
    if g is None:
        return
    try:
        tree = ast.parse(text, "<console>", "exec")
    except SyntaxError as exc:
        proj.say(f"SyntaxError: {exc.msg}")
        return
    expr = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        expr = ast.Expression(tree.body.pop().value)

    def go():
        exec(compile(tree, "<console>", "exec"), g)  # noqa: S102
        if expr is not None:
            return eval(compile(expr, "<console>", "eval"), g)  # noqa: S307
        return None
    ok, value = run_code(win, "Python console", go, show_errors=False)
    if ok and value is not None:
        proj.say(repr(value))
    try:
        _sheet(win)._sync_py_udfs()
    except Exception:
        pass


# ── persistence ──────────────────────────────────────────────────────
def to_save(win):
    proj = project(win)
    return proj.to_dict() if proj.modules else None


def load(win, data):
    proj = PyProject.from_dict(data)
    proj.trusted = False            # a file's code waits for trust
    set_project(win, proj)


def load_on_open(win, sheet):
    """While a trusted file loads: run its modules before its cells."""
    proj = project(win)
    if proj.modules:
        proj.trusted = True
        ensure_loaded(win, sheet)


def after_open(win, path):
    """A file whose modules have not run yet (no =PY cells asked):
    ask once, as for =PY cells."""
    proj = project(win)
    if not proj.modules or proj.trusted:
        return
    if win._confirm_python_trust(path):
        proj.trusted = True
        ensure_loaded(win)


# ── conversions ──────────────────────────────────────────────────────
def from_vba(win, vba_modules, only=None):
    """Convert VBA modules (those named in *only*, else all) into new
    Python modules, one undo step.  Returns [(python module, todos)]."""
    from .core.vba.to_python import convert_project
    proj = project(win)
    before = snapshot(proj)
    out = []
    for name, res in convert_project(vba_modules).items():
        if only is not None and name not in only:
            continue
        base = re.sub(r"\W", "_", name) + "_py"
        new = base if proj.module(base) is None else proj.unique_name(base)
        proj.modules.append(PyModule(new, res.code))
        out.append((new, res.todos))
    push_change(win, before, "Convert VBA to Python")
    proj.trusted = True
    return out


def to_vba(win, module: PyModule):
    """Convert a Python module into a new VBA module, and each of its
    classes into a class module (one undo step).  Returns (the VBA
    module's name — the first class module's when there is only a
    class —, todos)."""
    from . import macros
    from .core.vba import VbaModule
    from .core.vba.from_python import convert_project
    proj = project(win)
    # the other modules tell it their classes and object-giving functions
    sources = {m.name: m.code for m in proj.modules}
    sources[module.name] = module.code
    res = convert_project(sources)[module.name]
    vp = macros.project(win)
    before = macros._snapshot(vp)
    first = None
    for cname, code in res.classes.items():
        old = vp.module(cname)
        if old is not None and old.kind == "class":
            old.code = code             # converted again: same class
        else:
            cname = cname if old is None else vp.unique_name(cname)
            vp.modules.append(VbaModule(cname, code, "class"))
        first = first or cname
    name = None
    if res.code.strip():
        base = re.sub(r"\W", "_", module.name)
        base = base[:-3] if base.endswith("_py") else base + "_vba"
        if not re.match(r"[A-Za-z]", base):
            base = "Module" + base
        name = base if vp.module(base) is None else vp.unique_name(base)
        vp.modules.append(VbaModule(name, res.code, "standard"))
    macros._push_change(win, before, f"Convert {module.name} to VBA")
    return name or first, res.todos


def open_editor(win, module=None, line=None, cell=None):
    from .python_editor import PythonEditor
    ed = getattr(win, "_py_editor", None)
    if ed is None:
        ed = win._py_editor = PythonEditor(win)
    else:
        ed.reload()
    if module:
        ed.show_module(project(win).module(module), line)
    elif cell:
        ed.show_cell(*cell)
    ed.show()
    ed.raise_()
    ed.activateWindow()
    return ed


__all__ = ["PyModule", "PyProject", "project", "set_project",
           "ensure_loaded", "run_macro", "run_statement", "has_macro",
           "from_vba", "to_vba", "open_editor", "to_save", "load"]
