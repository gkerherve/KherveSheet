"""Excel's AutoSum (Sum, Average, Count Numbers, Max, Min).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

* One cell active: the numbers directly above it (else to its left) are
  proposed — ``=SUM(B2:B9)`` opens in the cell with the range outlined,
  and Enter accepts it.
* A range selected: each column gets its total in the empty cell below
  the range (a blank last row of the selection is used for that), all
  in one step.
"""
from __future__ import annotations

from PyQt5.QtCore import QTimer

from .core.refs import col_index_to_letter


def _is_num(sheet, r, c) -> bool:
    v = sheet._value(r, c)
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _empty(sheet, r, c) -> bool:
    if sheet._cell_formulas.get((r, c)):
        return False
    it = sheet.table.item(r, c)
    return it is None or not it.text()


def _ref(r1, c1, r2, c2) -> str:
    a = f"{col_index_to_letter(c1)}{r1 + 1}"
    b = f"{col_index_to_letter(c2)}{r2 + 1}"
    return a if a == b else f"{a}:{b}"


def guess_range(sheet, r, c):
    """(r1, c1, r2, c2) of the numbers above (r, c), else to its left."""
    up = r - 1
    if up >= 0 and _is_num(sheet, up, c):
        top = up
        while top - 1 >= 0 and _is_num(sheet, top - 1, c):
            top -= 1
        return top, c, up, c
    left = c - 1
    if left >= 0 and _is_num(sheet, r, left):
        first = left
        while first - 1 >= 0 and _is_num(sheet, r, first - 1):
            first -= 1
        return r, first, r, left
    return None


def autosum(sheet, func: str = "SUM") -> None:
    t = sheet.table
    sel = t.selectedRanges()
    s = sel[0] if len(sel) == 1 else None
    if s is not None and s.rowCount() * s.columnCount() > 1:
        _totals_below(sheet, s, func)
        return
    r, c = t.currentRow(), t.currentColumn()
    if r < 0 or c < 0:
        return
    rng = guess_range(sheet, r, c)
    inner = _ref(*rng) if rng else ""
    text = f"={func}({inner})"
    # Open the cell's editor with the proposal, Excel-style.
    t.setCurrentCell(r, c)
    t.editItem(sheet._ensure_item(r, c))

    def fill():
        ed = sheet._find_inline_editor()
        if ed is None:
            bar = sheet._formula_bar
            bar.setText(text)
            bar.setFocus()
            bar.setCursorPosition(len(text) - 1)
            return
        ed.setText(text)
        if inner:
            ed.setSelection(len(func) + 2, len(inner))
        else:
            ed.setCursorPosition(len(text) - 1)
        sheet._update_ref_highlights(text)
    QTimer.singleShot(0, fill)


def _totals_below(sheet, s, func) -> None:
    from .sheet import BulkCellEditCmd
    top, bot = s.topRow(), s.bottomRow()
    cells, changes = [], []
    last_blank = all(_empty(sheet, bot, c)
                     for c in range(s.leftColumn(), s.rightColumn() + 1))
    for c in range(s.leftColumn(), s.rightColumn() + 1):
        data_bot = bot - 1 if last_blank else bot
        if data_bot < top or not any(_is_num(sheet, r, c)
                                     for r in range(top, data_bot + 1)):
            continue
        out = bot if last_blank else bot + 1
        while not _empty(sheet, out, c) and out < sheet.row_count() - 1:
            out += 1
        src = f"={func}({_ref(top, c, data_bot, c)})"
        old = sheet._cell_formulas.get((out, c))
        if old is None:
            it = sheet.table.item(out, c)
            old = it.text() if it is not None else ""
        cells.append((out, c, src))
        changes.append((out, c, old, src))
    if not cells:
        return
    sheet._apply_cell_sources(cells)
    if sheet._undo_stack is not None:
        sheet._undo_stack.push(BulkCellEditCmd(sheet, changes, "AutoSum"))
