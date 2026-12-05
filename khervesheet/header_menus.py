"""Excel's right-click menus on the column letters and row numbers:
Cut, Copy, Paste, Paste Special… | Insert, Delete, Clear Contents |
Format Cells…, Column Width… / Row Height…, Hide, Unhide — then
KherveSheet's own extras (Plot, Set As, Sort, Statistics).

Hiding is undoable and saved with the sheet as ``sheet._hidden``
({"rows": [...], "cols": [...]}), apart from the rows a filter hides.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QMenu, QUndoCommand


def _hidden(s) -> dict:
    if not getattr(s, "_hidden", None):
        s._hidden = {"rows": [], "cols": []}
    return s._hidden


def apply_hidden(s) -> None:
    """Hide the saved rows and columns (after loading)."""
    h = _hidden(s)
    for c in h["cols"]:
        s.table.setColumnHidden(c, True)
    for r in h["rows"]:
        s.table.setRowHidden(r, True)


class HideCmd(QUndoCommand):
    def __init__(self, sheet, axis: str, indexes, hide: bool):
        label = ("Hide " if hide else "Unhide ") + (
            "Columns" if axis == "cols" else "Rows")
        super().__init__(label)
        self.s, self.axis, self.idx, self.hide = sheet, axis, \
            sorted(set(indexes)), hide
        self.before = list(_hidden(sheet)[axis])

    def _set(self, hidden: list, shown: list):
        t = self.s.table
        fn = t.setColumnHidden if self.axis == "cols" else t.setRowHidden
        for i in shown:
            fn(i, False)
        for i in hidden:
            fn(i, True)
        _hidden(self.s)[self.axis] = sorted(hidden)
        t.viewport().update()

    def redo(self):
        cur = set(self.before)
        new = cur | set(self.idx) if self.hide else cur - set(self.idx)
        self._set(sorted(new), sorted(cur - new))

    def undo(self):
        cur = set(_hidden(self.s)[self.axis])
        self._set(list(self.before), sorted(cur - set(self.before)))


def _push(s, cmd) -> None:
    stack = getattr(s, "_undo_stack", None)
    if stack is not None:
        stack.push(cmd)
    else:
        cmd.redo()


def _unhide_span(s, axis: str, sel: list) -> list:
    """Hidden indexes inside the selection, or between its ends and
    their neighbours (Excel: select the columns either side)."""
    if not sel:
        return []
    lo, hi = min(sel), max(sel)
    hidden = _hidden(s)[axis]
    return [i for i in hidden if lo - 1 <= i <= hi + 1] if len(sel) == 1 \
        else [i for i in hidden if lo <= i <= hi]


def _common(menu, s) -> None:
    from .ribbon_home import _paste_special
    win = s.window()
    menu.addAction("Cu&t", s._cut_selection)
    menu.addAction("&Copy", s._copy_selection)
    menu.addAction("&Paste", s._paste_clipboard)
    menu.addAction("Paste Special…", lambda: _paste_special(win))
    menu.addSeparator()


def column_menu(s, pos) -> None:
    hdr = s.table.horizontalHeader()
    col = hdr.logicalIndexAt(pos)
    if col < 0:
        return
    sel = s.selected_columns()
    if col not in sel:
        s.table.selectColumn(col)
        sel = [col]
    win = s.window()
    m = QMenu(s)
    _common(m, s)
    first = min(sel)
    m.addAction("Insert", lambda: s._insert_column(first))
    m.addAction("Delete", lambda: s._delete_column(first) if len(sel) == 1
                else _delete_cols(s, sel))
    m.addAction("Clear Co&ntents", s._clear_selection)
    m.addSeparator()
    if hasattr(win, "_open_format_cells_dialog"):
        m.addAction("Format Cells…", win._open_format_cells_dialog)
    m.addAction("Column Width…", lambda: s._set_column_width(col))
    m.addAction("Hide", lambda: _push(s, HideCmd(s, "cols", sel, True)))
    un = _unhide_span(s, "cols", sel)
    m.addAction("Unhide", lambda: _push(s, HideCmd(s, "cols", un, False))
                ).setEnabled(bool(un))
    m.addSeparator()
    s._add_plot_submenu(m, sel)
    desig = m.addMenu("Set As")
    for d in ("X", "Y", "None"):
        desig.addAction(d, lambda _=False, dd=d: s.set_designation(col, dd))
    m.addAction("Sort A to Z",
                lambda: s._sort_column(col, Qt.AscendingOrder))
    m.addAction("Sort Z to A",
                lambda: s._sort_column(col, Qt.DescendingOrder))
    m.addAction("Statistics on Column", lambda: s._column_stats(col))
    m.exec_(hdr.mapToGlobal(pos))


def _delete_cols(s, cols) -> None:
    for c in sorted(cols, reverse=True):
        s._delete_column(c)


def row_menu(s, pos) -> None:
    hdr = s.table.verticalHeader()
    row = hdr.logicalIndexAt(pos)
    if row < 0:
        return
    rows = sorted(set(i.row() for i in s.table.selectedIndexes()))
    if row not in rows:
        s.table.selectRow(row)
        rows = [row]
    win = s.window()
    m = QMenu(s)
    _common(m, s)
    m.addAction("Insert", s._insert_rows_from_selection)
    m.addAction("Delete", s._delete_selected_rows)
    m.addAction("Clear Co&ntents", s._clear_selection)
    m.addSeparator()
    if hasattr(win, "_open_format_cells_dialog"):
        m.addAction("Format Cells…", win._open_format_cells_dialog)
    if hasattr(win, "_format_row_height"):
        m.addAction("Row Height…", win._format_row_height)
    m.addAction("Hide", lambda: _push(s, HideCmd(s, "rows", rows, True)))
    un = _unhide_span(s, "rows", rows)
    m.addAction("Unhide", lambda: _push(s, HideCmd(s, "rows", un, False))
                ).setEnabled(bool(un))
    m.exec_(hdr.mapToGlobal(pos))
