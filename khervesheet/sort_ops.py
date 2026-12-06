"""Sort A→Z / Z→A the way Excel does it.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

* What is sorted: the selection when it covers more than one cell,
  otherwise the block of data around the active cell (Excel's current
  region).  A header row is left in place.
* Order: numbers, then text (ignoring case), then blanks — blanks stay
  last in either direction.  Equal keys keep their order.
* Whole rows of the range move together: values, formulas (relative
  references follow the row, as when copied) and formatting.  One undo
  step.
"""
from __future__ import annotations

from .core.refs import shift_formula


def _has(sheet, r, c) -> bool:
    if sheet._cell_formulas.get((r, c)):
        return True
    it = sheet.table.item(r, c)
    return bool(it is not None and it.text())


def current_region(sheet, r, c):
    """The rectangle of data around (r, c), bounded by empty rows and
    columns (Ctrl+A / Ctrl+* in Excel)."""
    t = sheet.table
    nr, nc = t.rowCount(), t.columnCount()
    r1 = r2 = r
    c1 = c2 = c
    grown = True
    while grown:
        grown = False
        if r1 > 0 and any(_has(sheet, r1 - 1, k) for k in range(c1, c2 + 1)):
            r1 -= 1
            grown = True
        if r2 < nr - 1 and any(_has(sheet, r2 + 1, k)
                               for k in range(c1, c2 + 1)):
            r2 += 1
            grown = True
        if c1 > 0 and any(_has(sheet, k, c1 - 1) for k in range(r1, r2 + 1)):
            c1 -= 1
            grown = True
        if c2 < nc - 1 and any(_has(sheet, k, c2 + 1)
                               for k in range(r1, r2 + 1)):
            c2 += 1
            grown = True
    return r1, c1, r2, c2


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _looks_like_header(sheet, r1, c1, r2, c2) -> bool:
    """Excel's guess: the first row is all text while the rows below
    hold numbers in some column, or the first row is bold."""
    if r2 <= r1:
        return False
    from .core.values import BLANK
    first = [sheet._value(r1, c) for c in range(c1, c2 + 1)]
    filled = [v for v in first if v is not BLANK and v not in ("", None)]
    if len(filled) * 2 < len(first):
        return False
    if any(_is_number(v) for v in filled):
        return False
    cf = sheet._cell_formats.get((r1, c1))
    if cf is not None and getattr(cf, "bold", False):
        return True
    for c in range(c1, c2 + 1):
        if any(_is_number(sheet._value(r, c))
               for r in range(r1 + 1, min(r2, r1 + 50) + 1)):
            return True
    return False


def sort_rows(sheet, key_col: int, descending: bool = False,
              rng=None) -> bool:
    """Sort a range of *sheet* by column *key_col*. Returns False when
    there was nothing to sort."""
    from .clipboard_ops import _apply_formats, _source
    from .core.values import BLANK
    from .sheet import BulkCellEditCmd, FormatCellsCmd, _snapshot_format

    t = sheet.table
    if rng is None:
        sel = t.selectedRanges()
        s = sel[0] if len(sel) == 1 else None
        if s is not None and s.rowCount() * s.columnCount() > 1 \
                and s.rowCount() < t.rowCount():
            rng = (s.topRow(), s.leftColumn(), s.bottomRow(),
                   s.rightColumn())
            header = False
        else:
            r = t.currentRow() if t.currentRow() >= 0 else 0
            rng = current_region(sheet, r, key_col)
            header = _looks_like_header(sheet, *rng)
    else:
        header = False
    r1, c1, r2, c2 = rng
    if not c1 <= key_col <= c2:
        key_col = c1
    if header:
        r1 += 1
    if r2 <= r1:
        return False

    def key(r):
        v = sheet._value(r, key_col)
        if v is BLANK or v == "" or v is None:
            return (2, 0)
        if _is_number(v):
            return (0, -v if descending else v)
        return (1, str(v).lower())

    rows = list(range(r1, r2 + 1))
    blanks = [r for r in rows if key(r)[0] == 2]
    filled = [r for r in rows if key(r)[0] != 2]
    if descending:
        nums = [r for r in filled if key(r)[0] == 0]
        texts = [r for r in filled if key(r)[0] == 1]
        nums.sort(key=key)            # key already negated
        texts.sort(key=key, reverse=True)
        order = texts + nums          # Z→A: text first, then numbers
    else:
        order = sorted(filled, key=key)
    order += blanks
    if order == rows:
        return False

    snap = {(r, c): (_source(sheet, r, c), sheet._cell_formats.get((r, c)))
            for r in rows for c in range(c1, c2 + 1)}
    sources, changes, old_f, new_f = [], [], {}, {}
    for new_r, old_r in zip(rows, order):
        for c in range(c1, c2 + 1):
            src, fmt = snap[(old_r, c)]
            if src.startswith("=") and not src.lstrip().upper().startswith(
                    "=PY"):
                src = shift_formula(src, new_r - old_r, 0)
            old_src, old_fmt = snap[(new_r, c)]
            sources.append((new_r, c, src))
            if src != old_src:
                changes.append((new_r, c, old_src, src))
            if fmt is not old_fmt:
                old_f[(new_r, c)] = _snapshot_format(old_fmt)
                new_f[(new_r, c)] = _snapshot_format(fmt)
    stack = sheet._undo_stack
    if stack is not None:
        stack.beginMacro("Sort")
    try:
        sheet._apply_cell_sources(sources)
        if new_f:
            _apply_formats(sheet, new_f)
        if stack is not None and changes:
            stack.push(BulkCellEditCmd(sheet, changes, "Sort"))
        if stack is not None and old_f:
            stack.push(FormatCellsCmd(sheet, old_f, new_f, "Sort Format"))
    finally:
        if stack is not None:
            stack.endMacro()
    return True
