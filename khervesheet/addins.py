# KherveSheet — Developer ▸ Add-ins and the Personal Macro Workbook
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Macro add-ins: VBA that is there in every workbook.

An add-in is a file of macros — an Excel add-in or macro workbook
(.xlam, .xlsm, .xls) or an exported module (.bas).  Ticked in the
Add-ins box, its public Functions work in formulas and its Subs run
from the Macros box, whichever workbook is open; nothing in it runs by
itself.  The **Personal Macro Workbook** is kSheet's own add-in, a
``PERSONAL.bas`` that Record Macro can store into ("Store macro in:
Personal Macro Workbook").

The list lives in the settings; the folder is the app's config folder,
or ``KHERVESHEET_ADDIN_DIR`` when set (tests use it).
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Tuple

from PyQt5.QtCore import QSettings, QStandardPaths, Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout,
)

from .core.vba import VbaModule

_KEY = "macros/addins"
_cache: Dict[str, Tuple[float, List[VbaModule]]] = {}


def folder(create: bool = False) -> str:
    d = os.environ.get("KHERVESHEET_ADDIN_DIR") or os.path.join(
        QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
        or os.path.expanduser("~/.khervesheet"), "AddIns")
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def personal_path() -> str:
    return os.path.join(folder(), "PERSONAL.bas")


def _settings():
    return QSettings("KherveSheet", "KherveSheet")


def listed() -> List[dict]:
    """[{"path", "on"}] — the add-ins the user added (not Personal)."""
    if os.environ.get("KHERVESHEET_ADDIN_DIR"):
        raw = _test_list.get("v", "[]")
    else:
        raw = _settings().value(_KEY, "[]")
    try:
        out = json.loads(raw or "[]")
    except ValueError:
        out = []
    return [d for d in out if isinstance(d, dict) and d.get("path")]


_test_list: Dict[str, str] = {}


def set_listed(items: List[dict]) -> None:
    raw = json.dumps([{"path": d["path"], "on": bool(d.get("on"))}
                      for d in items])
    if os.environ.get("KHERVESHEET_ADDIN_DIR"):
        _test_list["v"] = raw
    else:
        _settings().setValue(_KEY, raw)


# ── reading add-in files ──────────────────────────────────────────────
_NAME = re.compile(r'^\s*Attribute\s+VB_Name\s*=\s*"([^"]+)"', re.I | re.M)


def read_bas(path: str) -> VbaModule:
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read().replace("\r\n", "\n")
    m = _NAME.search(text)
    name = m.group(1) if m else os.path.splitext(
        os.path.basename(path))[0]
    code = "\n".join(line for line in text.split("\n")
                     if not re.match(r"^\s*Attribute\s+VB_", line, re.I))
    return VbaModule(re.sub(r"\W", "_", name), code.strip("\n") + "\n",
                     "standard")


def read_file(path: str) -> List[VbaModule]:
    if path.lower().endswith(".bas"):
        return [read_bas(path)]
    from .core.vba import read_macros
    return [m for m in read_macros(path) if m.kind in ("standard",
                                                        "class", "form")]


def modules_of(path: str) -> List[VbaModule]:
    """The add-in's modules, read again only when the file changed."""
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return []
    hit = _cache.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        mods = read_file(path)
    except Exception:
        mods = []
    _cache[path] = (stamp, mods)
    return mods


def loaded_paths() -> List[str]:
    paths = [d["path"] for d in listed() if d.get("on")]
    p = personal_path()
    if os.path.exists(p):
        paths.insert(0, p)
    return paths


def loaded_modules(taken=()) -> List[VbaModule]:
    """Every ticked add-in's modules, renamed where a name is taken."""
    names = {n.lower() for n in taken}
    out = []
    for path in loaded_paths():
        stem = re.sub(r"\W", "_", os.path.splitext(
            os.path.basename(path))[0])
        for m in modules_of(path):
            name = m.name
            if name.lower() in names:
                name = f"{stem}_{m.name}"
            names.add(name.lower())
            out.append(VbaModule(name, m.code, m.kind, list(m.attributes),
                                 m.designer))
    return out


def append_personal(code: str) -> str:
    """Add a recorded Sub to PERSONAL.bas (made when missing)."""
    folder(create=True)
    p = personal_path()
    old = ""
    if os.path.exists(p):
        with open(p, encoding="utf-8-sig") as fh:
            old = fh.read().rstrip("\n")
    else:
        old = 'Attribute VB_Name = "Personal"'
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(old + "\n\n" + code)
    _cache.pop(p, None)
    return p


def changed(win) -> None:
    """After the list or a file changed: rebuild the interpreter, the
    formula functions and the shortcuts."""
    from . import macro_recorder, macros
    proj = macros.project(win)
    proj.invalidate()
    proj._udf_cache = None
    macros.sync_udfs(win)
    macro_recorder.install_shortcuts(win)


# ── the Add-ins box ───────────────────────────────────────────────────
class AddinsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Add-ins")
        self.resize(480, 340)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Add-ins available (ticked: loaded in every "
                             "workbook):"))
        self.list = QListWidget()
        lay.addWidget(self.list)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        row = QHBoxLayout()
        for text, slot in (("Browse…", self._browse),
                           ("Remove", self._remove),
                           ("Open Folder", self._folder)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.list.currentItemChanged.connect(self._show)
        self._fill(listed())

    def _fill(self, items):
        self.list.clear()
        p = personal_path()
        if os.path.exists(p):
            it = QListWidgetItem("Personal Macro Workbook (always loaded)")
            it.setData(Qt.UserRole, p)
            it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)
            self.list.addItem(it)
        for d in items:
            it = QListWidgetItem(os.path.basename(d["path"]))
            it.setData(Qt.UserRole, d["path"])
            it.setToolTip(d["path"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if d.get("on") else Qt.Unchecked)
            self.list.addItem(it)

    def items(self) -> List[dict]:
        out = []
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.flags() & Qt.ItemIsUserCheckable:
                out.append({"path": it.data(Qt.UserRole),
                            "on": it.checkState() == Qt.Checked})
        return out

    def _show(self, it, _prev=None):
        if it is None:
            self.info.setText("")
            return
        path = it.data(Qt.UserRole)
        mods = modules_of(path)
        from .core.vba import macro_names
        subs = macro_names(mods)
        self.info.setText(
            f"{path}\n{len(mods)} module(s); macros: "
            f"{', '.join(subs[:8]) or 'none'}"
            f"{' …' if len(subs) > 8 else ''}")

    def add_path(self, path):
        items = self.items()
        if path not in [d["path"] for d in items]:
            try:
                read_file(path)
            except Exception as exc:
                QMessageBox.warning(self, "Add-ins",
                                    f"No macros could be read from "
                                    f"{path}:\n{exc}")
                return
            items.append({"path": path, "on": True})
        self._fill(items)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Browse for an add-in", folder(),
            "Macro add-ins (*.xlam *.xlsm *.xls *.bas);;All files (*)")
        if path:
            self.add_path(path)

    def _remove(self):
        it = self.list.currentItem()
        if it is None or not it.flags() & Qt.ItemIsUserCheckable:
            return
        self._fill([d for d in self.items()
                    if d["path"] != it.data(Qt.UserRole)])

    def _folder(self):
        from PyQt5.QtCore import QUrl
        from PyQt5.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder(create=True)))

    def _ok(self):
        set_listed(self.items())
        changed(self.win)
        self.accept()
