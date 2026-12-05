"""Excel's Comments pane (the Comments button at the right of the title
bar): every comment and note in the workbook as a card with its sheet
and cell. Click a card to go to the cell, double-click to edit it,
right-click to delete it; New adds a comment to the selected cell.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QDockWidget, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
    QPushButton, QVBoxLayout, QWidget,
)

from . import icons

GREEN = "#217346"


def all_notes(w) -> list[tuple]:
    """(sheet, sheet name, row, col, kind, text) for every comment and
    note, sheet by sheet, then row by row."""
    out = []
    wb = w._workbook
    for s in wb.all_sheets():
        name = wb.name_of_sheet(s)
        for (r, c), note in sorted(s._cell_notes.items()):
            if isinstance(note, dict):
                kind, text = note.get("kind", "note"), note.get("text", "")
            else:
                kind, text = "note", str(note)
            out.append((s, name, r, c, kind, text))
    return out


class CommentsPane(QDockWidget):
    def __init__(self, win):
        super().__init__("Comments", win)
        self.win = win
        self.setObjectName("CommentsPane")
        self.setAllowedAreas(Qt.RightDockWidgetArea | Qt.LeftDockWidgetArea)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(8, 6, 8, 8)
        top = QHBoxLayout()
        self.count = QLabel()
        self.count.setStyleSheet("color:#555;")
        top.addWidget(self.count, 1)
        new = QPushButton(icons.themed_icon("mdi.comment-plus-outline",
                                            color=GREEN), "New")
        new.setToolTip("New comment on the selected cell")
        new.clicked.connect(self.new_comment)
        top.addWidget(new)
        v.addLayout(top)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setSpacing(4)
        self.list.setStyleSheet(f"""
            QListWidget {{ border: none; background: #f3f3f3; }}
            QListWidget::item {{ background: #ffffff; border: 1px solid
                #dadada; border-radius: 6px; padding: 8px; color: #1f1f1f; }}
            QListWidget::item:selected {{ border: 2px solid {GREEN};
                background: #ffffff; color: #1f1f1f; }}
        """)
        self.list.itemClicked.connect(self._goto)
        self.list.itemDoubleClicked.connect(self._edit)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        v.addWidget(self.list, 1)
        self.empty = QLabel("No comments yet.\n\nSelect a cell and click "
                            "New, or right-click a cell ▸ New Comment.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setStyleSheet("color:#777; padding:20px;")
        v.addWidget(self.empty)
        self.setWidget(body)
        self.setMinimumWidth(260)
        # Notes change through the undo stack; refresh a moment after.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self.refresh)
        win._undo_stack.indexChanged.connect(lambda _i: self._later())
        self.visibilityChanged.connect(lambda on: on and self.refresh())

    def _later(self) -> None:
        if self.isVisible():
            self._timer.start()

    def refresh(self) -> None:
        from .sheet import col_index_to_letter as L
        self.list.clear()
        notes = all_notes(self.win)
        multi = len(self.win._workbook.all_sheets()) > 1
        for s, name, r, c, kind, text in notes:
            where = f"{name}!{L(c)}{r + 1}" if multi else f"{L(c)}{r + 1}"
            head = "Comment" if kind == "comment" else "Note"
            it = QListWidgetItem(f"{head} · {where}\n{text}")
            it.setIcon(icons.themed_icon(
                "mdi.comment-text-outline" if kind == "comment"
                else "mdi.note-outline",
                color=GREEN if kind == "comment" else "#b08900"))
            it.setData(Qt.UserRole, (s, r, c, kind))
            if kind != "comment":
                it.setBackground(QColor("#fff8c5"))
            self.list.addItem(it)
        n = len(notes)
        self.count.setText(f"{n} comment{'s' if n != 1 else ''} and notes"
                           if n else "")
        self.list.setVisible(bool(n))
        self.empty.setVisible(not n)

    def _select(self, it):
        s, r, c, kind = it.data(Qt.UserRole)
        wb = self.win._workbook
        try:
            wb.tabs.setCurrentWidget(s)
        except Exception:
            pass
        s.table.setCurrentCell(r, c)
        s.table.scrollToItem(s.table.item(r, c)) if s.table.item(r, c) \
            else None
        return s, kind

    def _goto(self, it) -> None:
        s, _kind = self._select(it)
        s.table.setFocus()

    def _edit(self, it) -> None:
        s, kind = self._select(it)
        from .insert_ops import insert_comment, insert_note
        (insert_comment if kind == "comment" else insert_note)(s, self.win)
        self.refresh()

    def _menu(self, pos) -> None:
        it = self.list.itemAt(pos)
        if it is None:
            return
        m = QMenu(self)
        m.addAction("Go to Cell", lambda: self._goto(it))
        m.addAction("Edit…", lambda: self._edit(it))
        m.addAction("Delete", lambda: self._delete(it))
        m.exec_(self.list.viewport().mapToGlobal(pos))

    def _delete(self, it) -> None:
        s, r, c, _kind = it.data(Qt.UserRole)
        old = s._cell_notes.get((r, c))
        from .undo_commands import NoteCmd
        cmd = NoteCmd(s, r, c, dict(old) if isinstance(old, dict)
                      else {"text": str(old), "kind": "note"}, None)
        self.win._undo_stack.push(cmd)
        s.table.viewport().update()
        self.refresh()

    def new_comment(self) -> None:
        s = self.win._active_sheet()
        if s is None:
            return
        from .insert_ops import insert_comment
        insert_comment(s, self.win)
        self.refresh()


def toggle(win) -> None:
    """Show or hide the pane (created on first use)."""
    pane = getattr(win, "_comments_pane", None)
    if pane is None:
        pane = CommentsPane(win)
        win._comments_pane = pane
        win.addDockWidget(Qt.RightDockWidgetArea, pane)
        pane.show()
        pane.refresh()
        return
    pane.setVisible(not pane.isVisible())
