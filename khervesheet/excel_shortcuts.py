"""Excel's keyboard shortcuts that KherveSheet lacked: Find / Replace /
Go To, Fill Down / Right, Grow / Shrink Font, today's date and time,
the Ctrl+Shift number formats, AutoSum, whole row / column selection,
Ctrl+End to the last used cell and Shift+F11 for a new sheet.

Commands go through the same functions as the ribbon buttons, so each
one is undoable in one step.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import datetime as _dt

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import (
    QAction, QApplication, QLineEdit, QTableWidget,
    QTableWidgetSelectionRange,
)

def _table():
    """(keys, what, callable(w)) for every shortcut added."""
    from . import ribbon_home as rh
    return [
        (["Ctrl+F"], "Find", rh._find),
        (["Ctrl+H"], "Replace", rh._replace),
        (["Ctrl+G", "F5"], "Go To", rh._goto),
        (["Ctrl+D"], "Fill Down", lambda w: fill(w, "down")),
        (["Ctrl+R"], "Fill Right", lambda w: fill(w, "right")),
        (["Ctrl+Shift+>", "Ctrl+>", "Ctrl+Shift+."], "Increase Font Size",
         lambda w: rh._step_font(w, +1)),
        (["Ctrl+Shift+<", "Ctrl+<", "Ctrl+Shift+,"], "Decrease Font Size",
         lambda w: rh._step_font(w, -1)),
        (["Ctrl+;"], "Insert today's date",
         lambda w: stamp(w, _dt.date.today().strftime("%d/%m/%Y"))),
        (["Ctrl+Shift+;", "Ctrl+:"], "Insert the current time",
         lambda w: stamp(w, _dt.datetime.now().strftime("%H:%M"))),
        (["Ctrl+Shift+~"], "General number format",
         lambda w: w._set_number_format("General")),
        (["Ctrl+Shift+!"], "Number format (2 decimals, separators)",
         lambda w: w._set_number_format("Accounting:")),
        (["Ctrl+Shift+$"], "Currency format",
         lambda w: w._set_number_format("Currency:$")),
        (["Ctrl+Shift+%"], "Percentage format",
         lambda w: w._set_number_format("Percent:0")),
        (["Ctrl+Shift+^"], "Scientific format",
         lambda w: w._set_number_format("Sci:2")),
        (["Ctrl+Shift+#"], "Date format",
         lambda w: w._set_number_format("Date:%d/%m/%Y")),
        (["Ctrl+Shift+@"], "Time format",
         lambda w: w._set_number_format("Time:%H:%M")),
        (["Alt+="], "AutoSum", lambda w: w._autosum("SUM")),
        (["Shift+F11"], "Insert a new sheet", _new_sheet),
        (["Ctrl+Alt+M"], "New Comment", lambda w: w._insert_comment()),
        (["Ctrl+T", "Ctrl+L"], "Create Table", _create_table),
    ]


def _create_table(w):
    from .tables_ui import insert_table
    insert_table(w)


def _new_sheet(w) -> None:
    wb = w._workbook
    s = wb.add_sheet()
    try:
        wb.tabs.setCurrentWidget(s)
    except Exception:
        pass


def fill(w, direction: str) -> None:
    """Ctrl+D / Ctrl+R: with one row (column) selected, copy from the
    cell above (to the left), as Excel does."""
    from .ribbon_home import _fill
    s = w._active_sheet()
    if s is None:
        return
    sel = s.table.selectedRanges()
    if not sel:
        return
    g = sel[0]
    if direction == "down" and g.rowCount() == 1 and g.topRow() > 0:
        s.table.clearSelection()
        s.table.setRangeSelected(QTableWidgetSelectionRange(
            g.topRow() - 1, g.leftColumn(), g.bottomRow(),
            g.rightColumn()), True)
    elif direction == "right" and g.columnCount() == 1 and g.leftColumn() > 0:
        s.table.clearSelection()
        s.table.setRangeSelected(QTableWidgetSelectionRange(
            g.topRow(), g.leftColumn() - 1, g.bottomRow(),
            g.rightColumn()), True)
    _fill(w, direction)
    if direction == "down" and g.rowCount() == 1 or (
            direction == "right" and g.columnCount() == 1):
        s.table.clearSelection()
        s.table.setRangeSelected(g, True)


def stamp(w, text: str) -> None:
    """Ctrl+; / Ctrl+Shift+;: into the text being typed, else into the
    selected cell (undoable)."""
    f = QApplication.focusWidget()
    if isinstance(f, QLineEdit) and f.window() is w:
        f.insert(text)
        return
    s = w._active_sheet()
    if s is None:
        return
    r, c = s.table.currentRow(), s.table.currentColumn()
    if r < 0 or c < 0:
        return
    from .ribbon_home import cell_source, edit_cells
    edit_cells(w, s, [(r, c, cell_source(s, r, c), text)], "Typing")


class _GridKeys(QObject):
    """Keys that only mean something while the grid itself has focus
    (in a cell editor they type): Ctrl+Space, Shift+Space, Ctrl+End.
    Also: Delete, Backspace or ⌘/Ctrl+Backspace delete a selected chart
    (undoably) instead of clearing the cells under it."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress and self._delete_chart(obj, ev):
            return True
        if ev.type() != QEvent.KeyPress or not isinstance(obj, QTableWidget):
            return False
        s = self.w._active_sheet()
        if s is None or obj is not s.table:
            return False
        k, m = ev.key(), ev.modifiers() & ~Qt.KeypadModifier
        t = s.table
        r, c = t.currentRow(), t.currentColumn()
        if k == Qt.Key_Space and m == Qt.ControlModifier and c >= 0:
            t.clearSelection()
            t.setRangeSelected(QTableWidgetSelectionRange(
                0, c, t.rowCount() - 1, c), True)
            return True
        if k == Qt.Key_Space and m == Qt.ShiftModifier and r >= 0:
            t.clearSelection()
            t.setRangeSelected(QTableWidgetSelectionRange(
                r, 0, r, t.columnCount() - 1), True)
            return True
        if k == Qt.Key_End and m & Qt.ControlModifier:
            lr, lc = last_used(s)
            if m & Qt.ShiftModifier and r >= 0:
                t.setRangeSelected(QTableWidgetSelectionRange(
                    r, c, lr, lc), True)
            else:
                t.setCurrentCell(lr, lc)
            return True
        return False


    def _delete_chart(self, obj, ev) -> bool:
        if ev.key() not in (Qt.Key_Delete, Qt.Key_Backspace):
            return False
        mods = ev.modifiers() & ~(Qt.KeypadModifier | Qt.ControlModifier
                                  | Qt.MetaModifier)
        if mods:                          # Shift / Alt + Delete: not ours
            return False
        try:
            if obj.window() is not self.w:
                return False
        except (AttributeError, RuntimeError):
            return False
        from PyQt5.QtWidgets import (QAbstractSpinBox, QComboBox,
                                     QLineEdit, QPlainTextEdit, QTextEdit)
        if isinstance(obj, (QLineEdit, QTextEdit, QPlainTextEdit,
                            QAbstractSpinBox, QComboBox)):
            return False                  # typing somewhere
        s = self.w._active_sheet()
        ch = getattr(s, "_selected_chart", None) if s else None
        try:
            if ch is None or not ch.isVisible():
                return False
        except RuntimeError:
            return False
        if getattr(ch, "_selected_ann_idx", -1) >= 0:
            ch._delete_selected_annotation()   # an annotation goes first
            return True
        ch._close_chart()
        s._selected_chart = None
        from . import chart_ribbon
        chart_ribbon.update(self.w)
        self.w._status_msg("Chart deleted (Ctrl+Z to undo)", 2500)
        return True


def last_used(s) -> tuple:
    """Bottom row and rightmost column holding anything."""
    lr = lc = 0
    t = s.table
    for r in range(t.rowCount() - 1, -1, -1):
        if any((t.item(r, c) and t.item(r, c).text())
               for c in range(t.columnCount())):
            lr = r
            break
    for c in range(t.columnCount() - 1, -1, -1):
        if any((t.item(r, c) and t.item(r, c).text())
               for r in range(lr + 1)):
            lc = c
            break
    return lr, lc


def install(w) -> None:
    """Add the shortcuts to the main window, skipping any key that one
    of its own actions already uses."""
    used = set()
    for a in w.findChildren(QAction):
        for sc in a.shortcuts():
            used.add(sc.toString())
    for keys, what, fn in _table():
        free = [k for k in keys if k not in used]
        if not free:
            continue
        a = QAction(what, w)
        a.setShortcuts(free)
        a.setShortcutContext(Qt.WindowShortcut)
        a.triggered.connect(lambda _=False, f=fn: f(w))
        w.addAction(a)
        used.update(free)
    w._grid_keys = _GridKeys(w)            # removed with the window
    QApplication.instance().installEventFilter(w._grid_keys)
