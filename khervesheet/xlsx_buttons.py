"""Buttons of an .xlsm: Excel's form buttons (Developer ▸ Insert ▸
Button), with the macro assigned to each, become kSheet's cell buttons,
over the cells the button covered.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import html
import re

_SHAPE = re.compile(r"<v:shape\b.*?</v:shape>", re.S)
_ANCHOR = re.compile(r"<x:Anchor>([^<]*)</x:Anchor>")
_MACRO = re.compile(r"<x:FmlaMacro>([^<]*)</x:FmlaMacro>")
_TEXT = re.compile(r"<v:textbox\b.*?>(.*?)</v:textbox>", re.S)
_BOOK = re.compile(r"^(?:\[\d+\]|'?[^'!]*'?)!")


def macro_name(text: str) -> str:
    """``[0]!Module1.Go`` or ``'Book.xlsm'!Go`` → the macro's name."""
    return _BOOK.sub("", html.unescape(text or "").strip()).strip()


def read_vml(text: str) -> list:
    """``[{"box": (r1, c1, r2, c2), "label", "macro"}]``, 0-based."""
    out = []
    for shape in _SHAPE.findall(text):
        if 'ObjectType="Button"' not in shape:
            continue
        a, m = _ANCHOR.search(shape), _MACRO.search(shape)
        if a is None or m is None:
            continue
        nums = [int(float(x)) for x in a.group(1).split(",")]
        if len(nums) != 8:
            continue
        c1, dx1, r1, dy1, c2, dx2, r2, dy2 = nums
        if dx1 > 40:                    # mostly in the next column
            c1 += 1
        if dy1 > 10:
            r1 += 1
        if dx2 < 24:
            c2 -= 1
        if dy2 < 10:
            r2 -= 1
        label = _TEXT.search(shape)
        label = re.sub(r"\s+", " ", html.unescape(re.sub(
            r"<[^>]*>", "", label.group(1)))).strip() if label else ""
        out.append({"box": (r1, c1, max(r2, r1), max(c2, c1)),
                    "label": label or "Button",
                    "macro": macro_name(m.group(1))})
    return out


def _free(sheet, box):
    """The box's cells when nothing is in them, else one empty cell in
    or next to it; None when there is none."""
    r1, c1, r2, c2 = box
    merged = [(r, c, r + rs - 1, c + cs - 1)
              for r, c, rs, cs in sheet._merged_ranges]

    def empty(a, b, c, d):
        return not any(
            sheet.cell_text(r, k) or (r, k) in sheet._cell_formulas or
            (r, k) in sheet._cell_buttons
            for r in range(a, c + 1) for k in range(b, d + 1)) and \
            not any(m[0] <= c and m[2] >= a and m[1] <= d and m[3] >= b
                    for m in merged)
    if empty(*box):
        return box
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            if empty(r, c, r, c):
                return r, c, r, c
    for c in range(c2 + 1, c2 + 4):
        if empty(r1, c, r1, c):
            return r1, c, r1, c
    return None


def import_buttons(sheet, vml: str) -> int:
    from .cell_buttons import insert_button
    t = sheet.table
    made = 0
    stack, sheet._undo_stack = sheet._undo_stack, None    # loading
    try:
        for b in read_vml(vml):
            r1, c1, r2, c2 = b["box"]
            if r2 >= t.rowCount():
                t.setRowCount(r2 + 1)
            if c2 >= t.columnCount():
                t.setColumnCount(c2 + 1)
                sheet._refresh_headers()
            box = _free(sheet, b["box"])
            if box is None:
                continue
            r1, c1, r2, c2 = box
            if (r1, c1) != (r2, c2):
                t.setSpan(r1, c1, r2 - r1 + 1, c2 - c1 + 1)
                sheet._merged_ranges.append(
                    (r1, c1, r2 - r1 + 1, c2 - c1 + 1))
            insert_button(sheet, r1, c1, {
                "label": b["label"], "macro": b["macro"], "mode": "set",
                "target": "", "color": "#d9d9d9"})
            made += 1
    finally:
        sheet._undo_stack = stack
    return made


__all__ = ["read_vml", "macro_name", "import_buttons"]
