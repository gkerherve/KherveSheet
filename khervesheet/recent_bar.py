"""Recently opened workbooks along the left of the status bar.

One small button per file (name only; the full path and when it was
last changed in the hover help), most recent first, the open one in
green. Click to open; right-click to show it in the Finder / Explorer,
copy its path or take it off the list.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import os
import sys
import time

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMenu, QSizePolicy,
    QToolButton, QWidget,
)

from . import icons

SHOWN = 8           # buttons on the bar; the rest stay in File ▸ Recent
_NAME = 24          # characters before a long name is shortened


def _short(name: str) -> str:
    return name if len(name) <= _NAME else name[:_NAME - 1] + "…"


def _when(path: str) -> str:
    try:
        return time.strftime("%d %b %Y, %H:%M",
                             time.localtime(os.path.getmtime(path)))
    except OSError:
        return "file not found"


class RecentBar(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._buttons: list = []
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(10, 0, 0, 0)
        self._lay.setSpacing(2)
        self.refresh()

    def refresh(self) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        paths = list(getattr(self.win, "_recent_files", []) or [])[:SHOWN]
        if not paths:
            self.hide()
            return
        self.show()
        from . import theme
        cap = QLabel("Recent:")
        cap.setStyleSheet(f"color:{theme.c('dim')}; padding-right:2px;")
        self._lay.addWidget(cap)
        current = os.path.abspath(self.win._current_file) \
            if getattr(self.win, "_current_file", None) else ""
        self._buttons = [self._button(p, os.path.abspath(p) == current)
                         for p in paths]
        for b in self._buttons:
            self._lay.addWidget(b)
        self._lay.addStretch(1)
        self._fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def _fit(self) -> None:
        """Show as many whole buttons as fit; never squeeze the names
        (the rest stay in File ▸ Recent Files)."""
        room = self.width() - 70          # margin + "Recent:"
        used = 0
        for b in self._buttons:
            used += b.sizeHint().width() + self._lay.spacing()
            b.setVisible(used <= room)

    def _button(self, path: str, is_open: bool) -> QToolButton:
        b = QToolButton()
        name = os.path.basename(path)
        b.setText(_short(os.path.splitext(name)[0]))
        missing = not os.path.exists(path)
        from . import theme
        color = (theme.c("accent") if is_open else
                 "#9a9a9a" if missing else theme.c("text"))
        b.setIcon(icons.themed_icon("mdi.file-table-outline", color=color))
        b.setIconSize(QSize(14, 14))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet(
            f"QToolButton{{border:none;border-radius:4px;padding:1px 6px;"
            f"color:{color};{'font-weight:600;' if is_open else ''}}}"
            f"QToolButton:hover{{background:{theme.c('hover')};}}")
        state = ("open now" if is_open else
                 "missing: it was moved or deleted" if missing else
                 f"last changed {_when(path)}")
        b.setToolTip(f"<b>{name}</b><br>{path}<br><i>{state}</i><br>"
                     "Click to open · right-click for more")
        b.clicked.connect(lambda _=False, p=path: self.win._open_recent(p))
        b.setContextMenuPolicy(Qt.CustomContextMenu)
        b.customContextMenuRequested.connect(
            lambda pos, p=path, btn=b: self._menu(p, btn.mapToGlobal(pos)))
        b.setMinimumWidth(b.sizeHint().width())
        b.hide()
        return b

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def _menu(self, path: str, at) -> None:
        m = QMenu(self)
        m.addAction("Open", lambda: self.win._open_recent(path))
        reveal = ("Show in Finder" if sys.platform == "darwin"
                  else "Show in Explorer" if sys.platform == "win32"
                  else "Open Containing Folder")
        m.addAction(reveal, lambda: _reveal(path)).setEnabled(
            os.path.exists(path))
        m.addAction("Copy Path",
                    lambda: QApplication.clipboard().setText(path))
        m.addSeparator()
        m.addAction("Remove from List", lambda: self._remove(path))
        m.exec_(at)

    def _remove(self, path: str) -> None:
        w = self.win
        w._recent_files = [p for p in w._recent_files if p != path]
        w._settings.setValue("recent_files", w._recent_files)
        w._rebuild_recent_menu()


def _reveal(path: str) -> None:
    import subprocess
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        from PyQt5.QtCore import QUrl
        from PyQt5.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
