"""Excel's Enter / Edit modes for the in-cell editor.

Typing into a cell starts *Enter* mode: the arrow keys commit the text
and move to the neighbouring cell, as in Excel. F2 or a double-click
starts *Edit* mode, where the arrows move the caret inside the text
(F2 toggles between the two). In a formula, an arrow after an operator
still points at a cell reference (Excel's Point mode).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import QAbstractItemDelegate

_ARROWS = {Qt.Key_Up: (-1, 0), Qt.Key_Down: (1, 0),
           Qt.Key_Left: (0, -1), Qt.Key_Right: (0, 1)}


class InlineEditorKeys(QObject):
    """Event filter installed on each in-cell QLineEdit of a sheet."""

    def __init__(self, sheet):
        super().__init__(sheet)
        self.sheet = sheet

    def attach(self, editor) -> None:
        # The mode is decided by how the edit started: the sheet sets
        # _cell_edit_mode on F2 / double-click just before the editor opens.
        editor.setProperty("ks_edit_mode",
                           bool(getattr(self.sheet, "_cell_edit_mode", False)))
        self.sheet._cell_edit_mode = False
        editor.installEventFilter(self)
        self._mode(editor)
        sheet = self.sheet
        t = sheet.table
        cell = (t.currentRow(), t.currentColumn())
        # What is typed shows in the formula bar as well (Excel).
        editor.textChanged.connect(sheet._on_inline_editor_text)

        def closed(*_):
            self._show("Ready")
            try:
                sheet._on_inline_editor_closed(cell)
            except RuntimeError:          # sheet closing
                pass
        editor.destroyed.connect(closed)

    # Excel's status-bar mode: Ready, Enter, Edit or Point.
    def _show(self, text: str) -> None:
        try:
            lab = getattr(self.sheet.window(), "_status_label", None)
            if lab is not None:
                lab.setText(text)
        except RuntimeError:              # window closing
            pass

    def _mode(self, editor) -> None:
        self._show("Edit" if editor.property("ks_edit_mode") else "Enter")

    def eventFilter(self, editor, event):
        if event.type() != QEvent.KeyPress:
            return False
        key = event.key()
        if key == Qt.Key_F2:
            editor.setProperty("ks_edit_mode",
                               not editor.property("ks_edit_mode"))
            self._mode(editor)
            return True
        if key == Qt.Key_F4 and editor.text().startswith("="):
            self.sheet._toggle_absolute_ref(editor)   # A1 → $A$1 → A$1 → $A1
            return True
        if key not in _ARROWS or event.modifiers() & (
                Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier
                | Qt.ShiftModifier):
            return False
        if editor.property("ks_edit_mode"):
            return False                     # caret moves in the text
        s = self.sheet
        if editor.text().startswith("="):
            if s._formula_entry_cell is None:
                r, c = s.table.currentRow(), s.table.currentColumn()
                if r >= 0 and c >= 0:
                    s._formula_entry_cell = (r, c)
            if (s._should_arrow_insert_ref(editor)
                    and s._handle_arrow_key(key, editor)):
                self._show("Point")
                return True
        return self._commit_and_move(editor, key)

    def _commit_and_move(self, editor, key) -> bool:
        s = self.sheet
        t = s.table
        r, c = t.currentRow(), t.currentColumn()
        if r < 0 or c < 0:
            return False
        t.commitData(editor)
        t.closeEditor(editor, QAbstractItemDelegate.NoHint)
        s._inline_formula_text = None
        s._inline_formula_cell = None
        dr, dc = _ARROWS[key]
        nr = min(max(r + dr, 0), t.rowCount() - 1)
        nc = min(max(c + dc, 0), t.columnCount() - 1)
        t.setCurrentCell(nr, nc)
        t.setFocus()
        return True
