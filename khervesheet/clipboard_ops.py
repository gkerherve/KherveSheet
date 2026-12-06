"""Cut, copy and paste of cells, the way Excel does them.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

* Copy: relative references shift with the paste (``=A2*10`` copied one
  column right becomes ``=B2*10``); ``$`` keeps a part fixed.
* Cut: nothing moves until the paste.  The paste moves the cells (their
  formulas unchanged), empties the source, and every formula that pointed
  into the moved block follows it — one undo step for all of it.  A cut
  can be pasted once.
* A block pasted into a selection that is a multiple of its size is
  repeated to fill it; a single cell fills the whole selection.
* Enter pastes into the active cell while the copy border is showing.
"""
from __future__ import annotations

import re

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from .core.refs import col_index_to_letter, letter_to_col_index, shift_formula

_CELL = re.compile(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)")
# A cell reference not preceded by a letter/digit/_/! (another sheet) or
# a quote, and not followed by "(" (a function such as LOG10( ).
_REF_IN_FORMULA = re.compile(
    r"(?<![A-Za-z0-9_!.'\"])(\$?[A-Za-z]{1,3}\$?\d+)"
    r"(?::(\$?[A-Za-z]{1,3}\$?\d+))?(?![A-Za-z0-9_(])")


def _split(text: str):
    """The clipboard text as rows of cells (one trailing newline, as
    Excel and others add, is not a row)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.endswith("\n"):
        text = text[:-1]
    return [line.split("\t") for line in text.split("\n")]


def move_refs(formula: str, r1: int, c1: int, r2: int, c2: int,
              dr: int, dc: int) -> str:
    """References that lie inside rows r1..r2 / columns c1..c2 move by
    (dr, dc), absolute or not; others are left alone (Excel's cut)."""
    if not formula.startswith("="):
        return formula
    out, last = [], 0
    # Leave text in quotes alone.
    quoted = [(m.start(), m.end()) for m in re.finditer(r'"[^"]*"', formula)]

    def inside(rr, cc):
        return r1 <= rr <= r2 and c1 <= cc <= c2

    def parts(ref):
        m = _CELL.fullmatch(ref)
        return m, int(m.group(4)) - 1, letter_to_col_index(m.group(2).upper())

    def moved(ref):
        m, rr, cc = parts(ref)
        return (f"{m.group(1)}{col_index_to_letter(cc + dc)}"
                f"{m.group(3)}{rr + dr + 1}")

    for m in _REF_IN_FORMULA.finditer(formula):
        if any(s <= m.start() < e for s, e in quoted):
            continue
        a, b = m.group(1), m.group(2)
        try:
            _ma, ra, ca = parts(a)
            if b:
                _mb, rb, cb = parts(b)
        except (AttributeError, ValueError):
            continue
        if b:
            if not (inside(ra, ca) and inside(rb, cb)):
                continue
            new = moved(a) + ":" + moved(b)
        else:
            if not inside(ra, ca):
                continue
            new = moved(a)
        out.append(formula[last:m.start()])
        out.append(new)
        last = m.end()
    out.append(formula[last:])
    return "".join(out)


def _source(sheet, r, c):
    f = sheet._cell_formulas.get((r, c))
    if f is not None:
        return f
    it = sheet.table.item(r, c)
    return it.text() if it is not None else ""


def paste_clipboard(sheet) -> None:
    from . import sheet as _sheet_mod
    from .sheet import BulkCellEditCmd, FormatCellsCmd, _snapshot_format

    clipboard = QApplication.clipboard()
    text = clipboard.text()
    if not text:
        mime = clipboard.mimeData()
        if mime and mime.hasImage():
            from PyQt5.QtGui import QPixmap
            pm = QPixmap(mime.imageData())
            win = sheet.window()
            if not pm.isNull() and hasattr(win, "_place_image"):
                win._place_image(pm, "Paste Image")
        return
    t = sheet.table
    row, col = t.currentRow(), t.currentColumn()
    if row < 0 or col < 0:
        return
    grid = _split(text)
    h = len(grid)
    w = max(len(line) for line in grid) if grid else 0
    if not h or not w:
        return

    clip = _sheet_mod._CELL_CLIPBOARD
    if not clip or clip.get("text") != text:
        clip = None
    meta = (clip or {}).get("meta") or {}
    origin = (clip or {}).get("origin")
    src_sheet = (clip or {}).get("sheet")
    is_cut = bool((clip or {}).get("cut"))

    # Fill the selection when it is a whole multiple of the block.
    rows_n, cols_n = h, w
    sel = t.selectedRanges()
    if sel and not is_cut:
        s = sel[0]
        sh, sw = s.rowCount(), s.columnCount()
        if (sh * sw > h * w and sh % h == 0 and sw % w == 0):
            row, col = s.topRow(), s.leftColumn()
            rows_n, cols_n = sh, sw
    sheet._grow_for_paste(row, col, "\n".join(
        ["\t".join(["x"] * cols_n)] * rows_n))
    max_r, max_c = sheet.row_count(), sheet.column_count()

    sources = []          # (r, c, new source)
    changes = []          # (r, c, old source, new source)
    old_fmts, new_fmts = {}, {}
    extras = []           # (r, c, metadata) applied after the sources
    dest = set()
    for i in range(rows_n):
        for j in range(cols_n):
            r, c = row + i, col + j
            if r >= max_r or c >= max_c:
                continue
            si, sj = i % h, j % w
            line = grid[si]
            val = line[sj] if sj < len(line) else ""
            dm = meta.get((si, sj)) or {}
            if "py_formula" in dm:
                val = dm["py_formula"]
            elif (val.startswith("=") and origin is not None
                  and not is_cut):
                val = shift_formula(val, r - (origin[0] + si),
                                    c - (origin[1] + sj))
            dest.add((r, c))
            old = _source(sheet, r, c)
            sources.append((r, c, val))
            if old != val:
                changes.append((r, c, old, val))
            if dm:
                extras.append((r, c, dm))
            if "format" in dm or (clip and (r, c) in sheet._cell_formats):
                old_fmts[(r, c)] = _snapshot_format(
                    sheet._cell_formats.get((r, c)))
                new_fmts[(r, c)] = (_snapshot_format(dm["format"])
                                    if "format" in dm else None)

    stack = sheet._undo_stack
    if stack is not None:
        stack.beginMacro("Move" if is_cut else "Paste")
    try:
        sheet._apply_cell_sources(sources)
        _apply_extras(sheet, extras)
        if old_fmts:
            _apply_formats(sheet, new_fmts)
        if stack is not None and changes:
            cmd = BulkCellEditCmd(sheet, changes, "Paste")
            stack.push(cmd)
        if stack is not None and old_fmts:
            stack.push(FormatCellsCmd(sheet, old_fmts, new_fmts,
                                      "Paste Format"))
        if is_cut and src_sheet is not None and origin is not None:
            _finish_move(sheet, src_sheet, origin, h, w, row, col, dest)
    finally:
        if stack is not None:
            stack.endMacro()

    # Charts that were inside the copied range come along.
    charts = (clip or {}).get("charts") or []
    if charts:
        from .graph import EmbeddedChart
        if not hasattr(sheet, "_charts"):
            sheet._charts = []
        for cd in charts:
            try:
                ch = EmbeddedChart.from_dict(cd, sheet, t.viewport())
                ch.show()
                ch.raise_()
                sheet._charts.append(ch)
            except Exception:
                pass
    if is_cut:
        # A cut is pasted once (Excel).
        _sheet_mod._CELL_CLIPBOARD = None
        if src_sheet is not None:
            try:
                src_sheet._clear_marching_ants()
            except RuntimeError:
                pass
    sheet._clear_marching_ants()
    sheet._refresh_cross_sheet()


def _apply_extras(sheet, extras):
    t = sheet.table
    t.blockSignals(True)
    try:
        for r, c, dm in extras:
            it = sheet._ensure_item(r, c)
            if "checkbox" in dm:
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if dm["checkbox"]
                                 else Qt.Unchecked)
                val = "TRUE" if dm["checkbox"] else "FALSE"
                it.setText(val)
                sheet._shadow[(r, c)] = val
            if "dropdown" in dm:
                sheet._cell_dropdowns[(r, c)] = dm["dropdown"]
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if "note" in dm:
                sheet._cell_notes[(r, c)] = dm["note"]
            if "sparkline" in dm:
                sheet._cell_sparklines[(r, c)] = dm["sparkline"]
                sheet._fmt_delegate._sparklines[(r, c)] = dm["sparkline"]
    finally:
        t.blockSignals(False)


def _apply_formats(sheet, fmts):
    from .cellformat import CellFormat
    from .sheet import _snapshot_format
    for (r, c), cf in fmts.items():
        it = sheet._ensure_item(r, c)
        if cf is None:
            sheet._cell_formats.pop((r, c), None)
            sheet._apply_format_to_item(it, CellFormat())
        else:
            cf = _snapshot_format(cf)
            sheet._cell_formats[(r, c)] = cf
            sheet._apply_format_to_item(it, cf)


def _finish_move(sheet, src, origin, h, w, row, col, dest):
    """Empty the cut cells that were not pasted over and point every
    formula that referred to them at their new place."""
    from .sheet import BulkCellEditCmd, FormatCellsCmd, _snapshot_format
    stack = sheet._undo_stack
    r1, c1 = origin
    r2, c2 = r1 + h - 1, c1 + w - 1
    dr, dc = row - r1, col - c1
    same = src is sheet
    clear, changes, old_f, new_f = [], [], {}, {}
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            if same and (r, c) in dest:
                continue
            old = _source(src, r, c)
            if old:
                clear.append((r, c, ""))
                changes.append((r, c, old, ""))
            if (r, c) in src._cell_formats:
                old_f[(r, c)] = _snapshot_format(src._cell_formats[(r, c)])
                new_f[(r, c)] = None
    if clear:
        src._apply_cell_sources(clear)
    if old_f:
        _apply_formats(src, new_f)
    if stack is not None and changes:
        cmd = BulkCellEditCmd(src, changes, "Cut")
        stack.push(cmd)
    if stack is not None and old_f:
        stack.push(FormatCellsCmd(src, old_f, new_f, "Cut Format"))
    if not same:
        return
    # References into the moved block follow it.
    upd, upd_changes = [], []
    for (r, c), f in list(sheet._cell_formulas.items()):
        if not isinstance(f, str) or f.lstrip().upper().startswith("=PY"):
            continue
        nf = move_refs(f, r1, c1, r2, c2, dr, dc)
        if nf != f:
            upd.append((r, c, nf))
            upd_changes.append((r, c, f, nf))
    if upd:
        sheet._apply_cell_sources(upd)
        if stack is not None:
            cmd = BulkCellEditCmd(sheet, upd_changes, "Move references")
            stack.push(cmd)


def cut_selection(sheet) -> None:
    """Excel's cut: mark the cells; the paste moves them."""
    from . import sheet as _sheet_mod
    sheet._copy_selection()
    clip = _sheet_mod._CELL_CLIPBOARD
    if clip is not None:
        clip["cut"] = True
