"""Positions of floating objects on a scrolled sheet.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Charts, pictures, shapes and equations are child widgets of the grid's
viewport; Qt moves them with the cells when the grid scrolls, so their
widget position is relative to what is on screen.  The document keeps
positions relative to cell A1: ``at_origin`` puts every object back
where it would be unscrolled for the length of a save, and
``content_pos`` / ``view_pos`` convert one point.  ``follow_scroll``
keeps track of the scroll; ``scrolling`` is true while Qt is moving the
objects (one at a time), so connectors do not re-route half-way.
"""
from __future__ import annotations

from contextlib import contextmanager

from PyQt5.QtCore import QPoint

_LISTS = ("_charts", "_images", "_shapes", "_equations")


def _offset(sheet) -> QPoint:
    t = sheet.table
    return QPoint(t.horizontalOffset(), t.verticalOffset())


def offset(sheet) -> QPoint:
    """How far the grid is scrolled, in pixels."""
    off = getattr(sheet, "_ov_offset", None)
    return QPoint(off) if off is not None else QPoint(0, 0)


def overlays(sheet):
    out = []
    for name in _LISTS:
        out.extend(getattr(sheet, name, None) or [])
    return out


def _shift(sheet, d: QPoint) -> None:
    if d.isNull():
        return
    # Everything moves together: connectors need not re-route.
    sheet._ov_scrolling = True
    try:
        for w in overlays(sheet):
            try:
                w.move(w.pos() + d)
            except RuntimeError:          # widget already deleted
                pass
    finally:
        sheet._ov_scrolling = False


def follow_scroll(sheet) -> None:
    """Track how far the sheet is scrolled (Qt itself moves the
    objects, before this slot runs)."""
    sheet._ov_offset = _offset(sheet)

    def moved(_=0):
        sheet._ov_offset = _offset(sheet)

    t = sheet.table
    t.horizontalScrollBar().valueChanged.connect(moved)
    t.verticalScrollBar().valueChanged.connect(moved)


def scrolling(sheet) -> bool:
    """True while objects are being moved for a scroll or a save."""
    if getattr(sheet, "_ov_scrolling", False):
        return True
    if not hasattr(sheet, "table") or not hasattr(sheet, "_ov_offset"):
        return False
    return _offset(sheet) != sheet._ov_offset


def content_pos(sheet, p: QPoint) -> QPoint:
    """A viewport point as a position on the unscrolled sheet."""
    return QPoint(p) + offset(sheet)


def view_pos(sheet, p: QPoint) -> QPoint:
    """A position on the unscrolled sheet as a viewport point."""
    return QPoint(p) - offset(sheet)


@contextmanager
def at_origin(workbook):
    """Every sheet's objects at their unscrolled place while saving."""
    moved = []
    tabs = getattr(workbook, "tabs", None)
    sheets = [tabs.widget(i) for i in range(tabs.count())] if tabs else []
    for s in sheets:
        off = offset(s) if hasattr(s, "table") else QPoint(0, 0)
        if not off.isNull():
            s.table.viewport().setUpdatesEnabled(False)
            _shift(s, off)
            moved.append((s, off))
    try:
        yield
    finally:
        for s, off in moved:
            _shift(s, -off)
            s.table.viewport().setUpdatesEnabled(True)
