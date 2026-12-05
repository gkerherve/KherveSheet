"""Excel's Filter (AutoFilter): dropdown arrows on a table's header row;
each opens Sort A to Z / Z to A, Clear Filter and a checklist of the
column's values. Rows whose value is unticked are hidden.

The state is ``sheet._filter`` — None, or
    {"r1", "c1", "r2", "c2", "hidden": {"<col>": [values hidden]}}
saved with the sheet and changed through one undo command.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import copy

from PyQt5.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygon
from PyQt5.QtWidgets import (
    QDialogButtonBox, QLineEdit, QListWidget, QListWidgetItem, QMenu,
    QUndoCommand, QVBoxLayout, QWidget, QWidgetAction,
)

_BTN = 15          # arrow button size in px
_BLANK = "(Blanks)"


def _text(s, r, c) -> str:
    it = s.table.item(r, c)
    return it.text() if it else ""


def _manual_rows(s) -> set:
    """Rows the user hid by hand (Hide on the row header)."""
    return set((getattr(s, "_hidden", None) or {}).get("rows", []))


def apply_rows(s) -> None:
    """Hide / show the data rows from the current criteria."""
    f = s._filter
    t = s.table
    if not f:
        return
    hidden = {int(k): set(v) for k, v in f.get("hidden", {}).items()}
    manual = _manual_rows(s)
    for r in range(f["r1"] + 1, f["r2"] + 1):
        hide = r in manual or any((_text(s, r, c) or _BLANK) in vals
                                  for c, vals in hidden.items())
        t.setRowHidden(r, hide)
    t.viewport().update()


class FilterCmd(QUndoCommand):
    def __init__(self, sheet, old, new, label):
        super().__init__(label)
        self.s, self.old, self.new = sheet, old, new

    def _set(self, state):
        s = self.s
        prev = s._filter
        if prev:
            manual = _manual_rows(s)
            for r in range(prev["r1"] + 1, prev["r2"] + 1):
                s.table.setRowHidden(r, r in manual)
        s._filter = copy.deepcopy(state)
        apply_rows(s)
        s.table.viewport().update()

    def undo(self):
        self._set(self.old)

    def redo(self):
        self._set(self.new)


def _push(w, s, new, label):
    cmd = FilterCmd(s, copy.deepcopy(s._filter), new, label)
    if w._undo_stack is not None:
        w._undo_stack.push(cmd)
    else:
        cmd.redo()


def current_region(s, r, c):
    """Excel's current region: grow the block around (r, c) while a row
    or column next to it holds data."""
    t = s.table
    r1 = r2 = r
    c1 = c2 = c
    grew = True
    while grew:
        grew = False
        if r1 > 0 and any(_text(s, r1 - 1, cc) for cc in range(c1, c2 + 1)):
            r1 -= 1
            grew = True
        if r2 < t.rowCount() - 1 and any(
                _text(s, r2 + 1, cc) for cc in range(c1, c2 + 1)):
            r2 += 1
            grew = True
        if c1 > 0 and any(_text(s, rr, c1 - 1) for rr in range(r1, r2 + 1)):
            c1 -= 1
            grew = True
        if c2 < t.columnCount() - 1 and any(
                _text(s, rr, c2 + 1) for rr in range(r1, r2 + 1)):
            c2 += 1
            grew = True
    return r1, c1, r2, c2


def toggle_filter(w) -> None:
    """Data ▸ Filter (Ctrl+Shift+L): on for the selection or the table
    around the current cell; off when already on."""
    s = w._active_sheet()
    if s is None:
        return
    if s._filter:
        _push(w, s, None, "Filter Off")
        return
    sel = s.table.selectedRanges()
    if sel and (sel[0].rowCount() > 1 or sel[0].columnCount() > 1):
        g = sel[0]
        rng = (g.topRow(), g.leftColumn(), g.bottomRow(), g.rightColumn())
    else:
        r, c = s.table.currentRow(), s.table.currentColumn()
        if r < 0 or c < 0:
            return
        rng = current_region(s, r, c)
    _push(w, s, {"r1": rng[0], "c1": rng[1], "r2": rng[2], "c2": rng[3],
                 "hidden": {}}, "Filter")


# ── painting and clicks ─────────────────────────────────────────────

def button_rect(cell: QRect) -> QRect:
    return QRect(cell.right() - _BTN - 1, cell.bottom() - _BTN - 1,
                 _BTN, _BTN)


def paint_button(delegate, painter, option, index) -> None:
    f = getattr(delegate, "filter_state", lambda: None)()
    if not f or index.row() != f["r1"] or not (
            f["c1"] <= index.column() <= f["c2"]):
        return
    active = bool(f.get("hidden", {}).get(str(index.column())))
    r = button_rect(option.rect)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor("#a6a6a6")))
    painter.setBrush(QColor("#ffffff"))
    painter.drawRect(r.adjusted(0, 0, -1, -1))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#404040"))
    cx, cy = r.center().x(), r.center().y()
    if active:                       # funnel: this column is filtered
        painter.drawPolygon(QPolygon([QPoint(cx - 5, cy - 4),
                                      QPoint(cx + 5, cy - 4),
                                      QPoint(cx + 1, cy + 1),
                                      QPoint(cx + 1, cy + 5),
                                      QPoint(cx - 1, cy + 5),
                                      QPoint(cx - 1, cy + 1)]))
    else:
        painter.drawPolygon(QPolygon([QPoint(cx - 4, cy - 2),
                                      QPoint(cx + 4, cy - 2),
                                      QPoint(cx, cy + 3)]))
    painter.restore()


class FilterClicks(QObject):
    """Opens the column's filter menu when its arrow is clicked."""

    def __init__(self, sheet, win_getter):
        super().__init__(sheet)
        self.s = sheet
        self.win = win_getter
        sheet.table.viewport().installEventFilter(self)
        sheet._fmt_delegate.filter_state = lambda: sheet._filter

    def eventFilter(self, obj, ev):
        if ev.type() != QEvent.MouseButtonPress or not self.s._filter:
            return False
        f = self.s._filter
        idx = self.s.table.indexAt(ev.pos())
        if (not idx.isValid() or idx.row() != f["r1"]
                or not f["c1"] <= idx.column() <= f["c2"]):
            return False
        cell = self.s.table.visualRect(idx)
        if not button_rect(cell).contains(ev.pos()):
            return False
        self.open_menu(idx.column(), self.s.table.viewport().mapToGlobal(
            cell.bottomLeft()))
        return True

    def open_menu(self, col: int, at) -> None:
        s, w = self.s, self.win()
        f = s._filter
        m = QMenu(s)
        m.addAction("Sort A to Z", lambda: sort_range(w, s, col, False))
        m.addAction("Sort Z to A", lambda: sort_range(w, s, col, True))
        m.addSeparator()
        from .sheet import col_index_to_letter as L
        head = _text(s, f["r1"], col) or L(col)
        clear = m.addAction(f"Clear Filter From “{head}”",
                            lambda: set_hidden(w, s, col, set()))
        clear.setEnabled(bool(f.get("hidden", {}).get(str(col))))
        m.addSeparator()
        m.addAction(self._checklist(m, col))
        m.exec_(at)

    def _checklist(self, menu, col) -> QWidgetAction:
        s, w = self.s, self.win()
        f = s._filter
        values = []
        for r in range(f["r1"] + 1, f["r2"] + 1):
            v = _text(s, r, col) or _BLANK
            if v not in values:
                values.append(v)
        values.sort(key=lambda v: (v == _BLANK, _sort_key(v)))
        hidden = set(f.get("hidden", {}).get(str(col), []))
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(8, 4, 8, 4)
        search = QLineEdit()
        search.setPlaceholderText("Search")
        v.addWidget(search)
        lst = QListWidget()
        lst.setMinimumSize(220, 180)
        allit = QListWidgetItem("(Select All)")
        allit.setFlags(allit.flags() | Qt.ItemIsUserCheckable)
        allit.setCheckState(Qt.Checked if not hidden else Qt.Unchecked)
        lst.addItem(allit)
        for val in values:
            it = QListWidgetItem(val)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if val in hidden else Qt.Checked)
            lst.addItem(it)
        v.addWidget(lst)

        def on_change(it):
            if it is allit:
                st = allit.checkState()
                lst.blockSignals(True)
                for i in range(1, lst.count()):
                    if not lst.item(i).isHidden():
                        lst.item(i).setCheckState(st)
                lst.blockSignals(False)
        lst.itemChanged.connect(on_change)

        def on_search(txt):
            for i in range(1, lst.count()):
                lst.item(i).setHidden(txt.lower() not in
                                      lst.item(i).text().lower())
        search.textChanged.connect(on_search)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        v.addWidget(bb)

        def ok():
            hide = {lst.item(i).text() for i in range(1, lst.count())
                    if lst.item(i).checkState() != Qt.Checked
                    or lst.item(i).isHidden()}
            menu.close()
            set_hidden(w, s, col, hide)
        bb.accepted.connect(ok)
        bb.rejected.connect(menu.close)
        act = QWidgetAction(menu)
        act.setDefaultWidget(box)
        return act


def _sort_key(v: str):
    try:
        return (0, float(v.replace(",", "")), "")
    except ValueError:
        return (1, 0.0, v.lower())


def set_hidden(w, s, col: int, values: set) -> None:
    new = copy.deepcopy(s._filter)
    if values:
        new["hidden"][str(col)] = sorted(values)
    else:
        new["hidden"].pop(str(col), None)
    _push(w, s, new, "Filter")


def sort_range(w, s, col: int, descending: bool) -> None:
    """Sort the filter range's data rows by one column (header stays)."""
    from .ribbon_home import cell_source, edit_cells
    from .core.refs import shift_formula
    f = s._filter
    rows = list(range(f["r1"] + 1, f["r2"] + 1))
    cols = range(f["c1"], f["c2"] + 1)

    def key(r):
        try:
            n = s._value(r, col)
        except Exception:
            n = None
        from .core.values import Blank
        if n is None or isinstance(n, Blank) or n == "":
            return (2, 0.0, "")
        if isinstance(n, (int, float)) and not isinstance(n, bool):
            return (0, float(n), "")
        return (1, 0.0, str(n).lower())
    order = sorted(rows, key=key, reverse=descending)
    if descending:                      # blanks still go last
        order = [r for r in order if key(r)[0] != 2] + \
                [r for r in order if key(r)[0] == 2]
    src = {(r, c): cell_source(s, r, c) for r in rows for c in cols}
    changes = []
    for tgt, frm in zip(rows, order):
        for c in cols:
            new = src[(frm, c)]
            if new.startswith("="):
                new = shift_formula(new, tgt - frm, 0)
            changes.append((tgt, c, src[(tgt, c)], new))
    edit_cells(w, s, changes, "Sort")
    apply_rows(s)


def attach(sheet) -> None:
    if not hasattr(sheet, "_filter"):
        sheet._filter = None
    sheet._filter_clicks = FilterClicks(sheet, lambda: sheet.window())
