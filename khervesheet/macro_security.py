# KherveSheet — Developer ▸ Macro Security
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Whether the macros in an opened workbook may run (Excel's Trust
Center, Macro Settings).

* ``notify`` (the default) — macros arrive disabled under a yellow
  SECURITY WARNING bar; **Enable Content** turns them on, remembers the
  file as trusted (its path and the code's hash: changed code asks
  again) and then runs its ``Auto_Open`` / ``Workbook_Open``, as Excel
  does.
* ``disable_all`` — they never run, and their functions show #NAME?.
* ``enable_all`` — they run, and so do the open handlers, on opening.

While disabled, Run refuses and the workbook's VBA Functions are not
in the formulas.  Macros you write or record yourself are yours, so a
new workbook is never blocked, and saving it (or a workbook whose macros
are enabled) trusts the saved file.  The examples that ship with the app
are trusted.  Opened from a tool call (MCP, the AI
chat), a file's open handlers never run.
"""

from __future__ import annotations

import hashlib
import json
import os

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QPushButton, QRadioButton,
    QToolBar, QVBoxLayout, QWidget, QHBoxLayout,
)

LEVELS = {
    "disable_all": "Disable all macros without notification",
    "notify": "Disable macros with notification",
    "enable_all": "Enable all macros (not recommended; any code can run)",
}
_KEY, _TRUST = "macros/security", "macros/trusted"
_memory: dict = {}          # used instead of the settings under tests


def _settings():
    return QSettings("KherveSheet", "KherveSheet")


def _get(key, default):
    if os.environ.get("KHERVESHEET_ADDIN_DIR"):
        return _memory.get(key, default)
    return _settings().value(key, default)


def _put(key, value):
    if os.environ.get("KHERVESHEET_ADDIN_DIR"):
        _memory[key] = value
    else:
        _settings().setValue(key, value)


def level() -> str:
    v = _get(_KEY, "notify")
    return v if v in LEVELS else "notify"


def set_level(v: str) -> None:
    if v not in LEVELS:
        raise ValueError(v)
    _put(_KEY, v)


def code_hash(proj) -> str:
    text = json.dumps(sorted(proj.code_map().items()))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def _trusted() -> dict:
    try:
        return json.loads(_get(_TRUST, "{}") or "{}")
    except ValueError:
        return {}


def is_trusted(path, proj) -> bool:
    return _trusted().get(os.path.abspath(path)) == code_hash(proj)


def trust(path, proj) -> None:
    t = _trusted()
    t[os.path.abspath(path)] = code_hash(proj)
    _put(_TRUST, json.dumps(t))


def saved(win, path) -> None:
    """The workbook was written to *path* with its macros enabled: they
    are the user's own (or allowed already), so opening the file again
    does not disable them.  Never trusts code that is still disabled."""
    from . import macros
    proj = macros.project(win)
    if not proj or blocked(win):
        return
    if path.lower().endswith((".xlsm", ".xlam")):
        # Hash what the file gives back: Excel's format may add the
        # sheets' empty modules and change line ends.
        from .core.vba import VbaFormatError, read_macros
        try:
            proj = macros.MacroProject(read_macros(path))
        except (VbaFormatError, OSError):
            return
    elif not path.lower().endswith(".ksheet"):
        return
    trust(path, proj)


def _shipped(win, path) -> bool:
    """One of the examples installed with the app."""
    base = win._examples_dir() if hasattr(win, "_examples_dir") else None
    if not base:
        return False
    base = os.path.realpath(base)
    try:
        return os.path.commonpath([base, os.path.realpath(path)]) == base
    except ValueError:              # another drive on Windows
        return False


def remind(win) -> None:
    """A formula names a function of the disabled macros: say why it
    shows #NAME?, and bring the yellow bar back if it was closed."""
    if level() == "disable_all":
        win._status_msg("#NAME?: this workbook's macros are disabled "
                        "(Developer ▸ Macro Security)", 10000)
        return
    win._status_msg("#NAME?: this function is in the workbook's macros, "
                    "which are disabled — click Enable Content", 10000)
    _show_bar(win)


def _tell_editor(win) -> None:
    ed = getattr(win, "_vba_editor", None)
    if ed is not None:
        ed.show_blocked()


def blocked(win) -> bool:
    return bool(getattr(win, "_macros_blocked", False))


# ── opening a file ────────────────────────────────────────────────────
def after_open(win, path) -> str:
    """Apply the setting to the macros *path* brought.  Returns what
    happened: "none", "enabled", "blocked" or "asked"."""
    from . import macros
    _hide_bar(win)
    win._macros_blocked = False
    proj = macros.project(win)
    if not proj:
        return "none"
    lvl = level()
    if lvl == "enable_all" or is_trusted(path, proj) or \
            (lvl == "notify" and _shipped(win, path)):
        enable(win, path, run_open=True, remember=False)
        return "enabled"
    win._macros_blocked = True
    win._macros_path = path
    macros.sync_udfs(win)
    _tell_editor(win)
    if lvl == "disable_all":
        win._status_msg("This workbook's macros are disabled "
                        "(Developer ▸ Macro Security)", 8000)
        return "blocked"
    _show_bar(win)
    return "asked"


def enable(win, path=None, run_open=True, remember=True):
    """Enable Content: let the macros run (and remember the file)."""
    from . import macros
    win._macros_blocked = False
    _hide_bar(win)
    proj = macros.project(win)
    path = path or getattr(win, "_macros_path", None)
    if remember and path:
        trust(path, proj)
    macros.sync_udfs(win)
    _tell_editor(win)
    if run_open and not getattr(win, "_headless_open", False):
        run_open_handlers(win)


def run_open_handlers(win):
    """Auto_Open in a module, then ThisWorkbook's Workbook_Open."""
    from . import macros
    proj = macros.project(win)
    names = {n.lower(): n for n in proj.macros()}
    for want in ("auto_open",):
        if want in names:
            macros.run_macro(win, names[want])
    for m in proj.modules:
        if m.kind == "document" and macros.proc_lines(
                m.code, "Workbook_Open") is not None:
            macros.run_macro(win, f"{m.name}.Workbook_Open")
            break


def refuse(win) -> bool:
    """Called before running a macro: True (and says why) when the
    workbook's macros are disabled."""
    if not blocked(win):
        return False
    from PyQt5.QtWidgets import QMessageBox
    box = QMessageBox(QMessageBox.Warning, "Macros disabled",
                      "The macros in this workbook are disabled.\n\n"
                      "Enable them only if you trust where the file "
                      "came from.", parent=win)
    box.addButton("Cancel", QMessageBox.RejectRole)
    ok = box.addButton("Enable Content", QMessageBox.AcceptRole)
    if getattr(win, "_headless_open", False):
        return True
    box.exec_()
    if box.clickedButton() is ok:
        enable(win, run_open=False)
        return False
    return True


# ── the yellow bar ────────────────────────────────────────────────────
def _show_bar(win):
    bar = getattr(win, "_macro_bar", None)
    if bar is None:
        bar = win._macro_bar = QToolBar("Security Warning", win)
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setObjectName("MacroSecurityBar")
        bar.setStyleSheet("QToolBar#MacroSecurityBar { background: "
                          "#fff4ce; border-bottom: 1px solid #e0c97a; }"
                          "QToolBar#MacroSecurityBar QLabel, "
                          "QToolBar#MacroSecurityBar QPushButton "
                          "{ color: #3b3000; }"
                          "QToolBar#MacroSecurityBar QPushButton "
                          "{ background: #ffe69a; border: 1px solid "
                          "#c9ad4f; padding: 2px 8px; }")
        body = QWidget()
        row = QHBoxLayout(body)
        row.setContentsMargins(8, 2, 8, 2)
        tag = QLabel("<b>SECURITY WARNING</b>")
        row.addWidget(tag)
        row.addWidget(QLabel("Macros have been disabled."))
        btn = QPushButton("Enable Content")
        btn.clicked.connect(lambda: enable(win))
        row.addWidget(btn)
        row.addStretch(1)
        close = QPushButton("✕")
        close.setFlat(True)
        close.setFixedWidth(24)
        close.clicked.connect(lambda: bar.setVisible(False))
        row.addWidget(close)
        bar.addWidget(body)
        win.addToolBarBreak(Qt.TopToolBarArea)
        win.addToolBar(Qt.TopToolBarArea, bar)
        win._macro_bar_button = btn
    bar.setVisible(True)


def _hide_bar(win):
    bar = getattr(win, "_macro_bar", None)
    if bar is not None:
        bar.setVisible(False)


# ── the settings box ──────────────────────────────────────────────────
class SecurityDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Trust Center — Macro Settings")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Macro Settings</b>"))
        self.radios = {}
        now = level()
        for key, text in LEVELS.items():
            r = QRadioButton(text)
            r.setChecked(key == now)
            self.radios[key] = r
            lay.addWidget(r)
        note = QLabel("Macros are VBA code: they can change your files. "
                      "Opening a workbook never runs its macros unless "
                      "you enable them or choose “Enable all”.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555")
        lay.addWidget(note)
        n = len(_trusted())
        self.forget = QPushButton(f"Clear trusted documents ({n})")
        self.forget.setEnabled(n > 0)
        self.forget.clicked.connect(self._forget)
        lay.addWidget(self.forget)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def chosen(self) -> str:
        return next(k for k, r in self.radios.items() if r.isChecked())

    def _forget(self):
        _put(_TRUST, "{}")
        self.forget.setText("Clear trusted documents (0)")
        self.forget.setEnabled(False)

    def _ok(self):
        set_level(self.chosen())
        if self.chosen() == "enable_all" and blocked(self.win):
            enable(self.win, run_open=False, remember=False)
        self.accept()
