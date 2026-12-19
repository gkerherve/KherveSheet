"""Developer tab icons, drawn like the rest of the ribbon: thin grey line
art with one soft colour accent (see ``excel_icons``). Large ones on a
32-unit grid, small ones (the stacked rows) on 16. Everything is
painted here with QPainter; no artwork is taken from Microsoft.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainterPath

from .excel_icons import (
    BLUE, BLUE_L, DARK, GREEN, GREEN_L, GREY, ORANGE, PAPER, RED, _make,
    _page, _pen,
)
from .excel_icons_home import _P, _small, _sp

YELLOW = QColor("#f2c037")
ORANGE_L = QColor("#fbe2c2")


def _lines(p, x, y, widths, gap=3.0, color=GREY, w=1.0, indent=()):
    """Code-like lines: one per width, some indented."""
    p.setPen(_pen(color, w))
    for i, width in enumerate(widths):
        dx = 3.0 if i in indent else 0.0
        p.drawLine(QPointF(x + dx, y + i * gap),
                   QPointF(x + dx + width, y + i * gap))


def _small_page(p, x=3.5, y=1.5, w=9, h=13, fold=3.0):
    path = QPainterPath()
    path.moveTo(x, y)
    path.lineTo(x + w - fold, y)
    path.lineTo(x + w, y + fold)
    path.lineTo(x + w, y + h)
    path.lineTo(x, y + h)
    path.closeSubpath()
    p.setPen(_sp())
    p.setBrush(PAPER)
    p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(_P((x + w - fold, y), (x + w - fold, y + fold),
                      (x + w, y + fold)))


# ── Code group ──────────────────────────────────────────────────────

def visual_basic() -> QIcon:
    """An editor window: blue title bar, indented code."""
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(3.5, 5.5, 25, 21), 1.5, 1.5)
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        p.drawRect(QRectF(4.1, 6.1, 23.8, 3.6))
        p.setBrush(PAPER)
        for i in range(3):
            p.drawEllipse(QPointF(6.8 + i * 2.6, 7.9), 0.75, 0.75)
        _lines(p, 7, 13.5, [9, 11, 7, 12], gap=3.2, indent=(1, 2))
        p.setPen(_pen(GREEN, 1.2))
        p.drawLine(QPointF(20, 13.5), QPointF(24.5, 13.5))
    return _make(d)


def python_editor() -> QIcon:
    """The same window holding a green PY."""
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(3.5, 5.5, 25, 21), 1.5, 1.5)
        p.setPen(Qt.NoPen)
        p.setBrush(GREEN)
        p.drawRect(QRectF(4.1, 6.1, 23.8, 3.6))
        p.setBrush(PAPER)
        for i in range(3):
            p.drawEllipse(QPointF(6.8 + i * 2.6, 7.9), 0.75, 0.75)
        f = QFont()
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(GREEN)
        p.drawText(QRectF(4, 11, 13, 10), Qt.AlignCenter, "PY")
        _lines(p, 17.5, 14, [7, 5], gap=3)
        _lines(p, 7, 23, [18], gap=3)
    return _make(d)


def macros() -> QIcon:
    """A list of macros with a green Run triangle."""
    def d(p):
        _page(p, 5.5, 3.5, 18, 24)
        _lines(p, 9, 10, [10, 8, 10, 6], gap=3.5)
        p.setPen(_pen(GREEN, 1.0))
        p.setBrush(GREEN)
        p.drawEllipse(QRectF(17, 18, 11, 11))
        p.setBrush(PAPER)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((21, 20.8), (21, 26.2), (25.4, 23.5)))
    return _make(d)


def record_macro() -> QIcon:
    def d(p):
        _small_page(p, 1.5, 1.5, 9, 12)
        _lines(p, 3.5, 6, [5, 4, 5], gap=2.2, w=0.8)
        p.setPen(_sp(PAPER, 1.0))
        p.setBrush(RED)
        p.drawEllipse(QRectF(8, 8, 7, 7))
    return _small(d)


def stop_recording() -> QIcon:
    def d(p):
        _small_page(p, 1.5, 1.5, 9, 12)
        _lines(p, 3.5, 6, [5, 4, 5], gap=2.2, w=0.8)
        p.setPen(_sp(PAPER, 1.0))
        p.setBrush(BLUE)
        p.drawRoundedRect(QRectF(8, 8, 7, 7), 1, 1)
    return _small(d)


def relative_refs() -> QIcon:
    """Grid cells with one picked out and an offset arrow."""
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 1.5, 13, 13))
        for v in (5.83, 10.17):
            p.drawLine(QPointF(v, 1.5), QPointF(v, 14.5))
            p.drawLine(QPointF(1.5, v), QPointF(14.5, v))
        p.setBrush(BLUE_L)
        p.setPen(_sp(BLUE, 1.0))
        p.drawRect(QRectF(1.5, 1.5, 4.33, 4.33))
        p.drawLine(QPointF(4.5, 4.5), QPointF(11.5, 11.5))
        p.setBrush(BLUE)
        p.drawPolygon(_P((12.6, 12.6), (9.2, 12.1), (12.1, 9.2)))
    return _small(d)


def macro_security() -> QIcon:
    """The yellow warning triangle of the security bar."""
    def d(p):
        p.setPen(_sp(QColor("#c99a1a"), 1.0))
        p.setBrush(YELLOW)
        p.drawPolygon(_P((8, 1.8), (14.8, 14), (1.2, 14)))
        p.setPen(_sp(DARK, 1.4))
        p.drawLine(QPointF(8, 6), QPointF(8, 9.8))
        p.drawPoint(QPointF(8, 12))
    return _small(d)


# ── Add-ins group ───────────────────────────────────────────────────

def _puzzle(p, x, y, s, fill):
    """A jigsaw piece with a knob on top and on the right."""
    path = QPainterPath()
    path.moveTo(x, y + 3 * s)
    path.lineTo(x + 3.5 * s, y + 3 * s)
    path.arcTo(QRectF(x + 3.5 * s, y, 3 * s, 3 * s), 180, -180)
    path.lineTo(x + 10 * s, y + 3 * s)
    path.lineTo(x + 10 * s, y + 6.5 * s)
    path.arcTo(QRectF(x + 10 * s, y + 6.5 * s, 3 * s, 3 * s), 90, -180)
    path.lineTo(x + 10 * s, y + 13 * s)
    path.lineTo(x, y + 13 * s)
    path.closeSubpath()
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(fill)
    p.drawPath(path)


def addins() -> QIcon:
    """A workbook with a jigsaw piece slotted in."""
    def d(p):
        _page(p, 4.5, 3.5, 17, 23)
        _lines(p, 8, 10, [9, 7, 9], gap=3.2)
        _puzzle(p, 13.5, 13, 1.05, BLUE_L)
    return _make(d)


# ── Controls group ──────────────────────────────────────────────────

def insert_controls() -> QIcon:
    """Excel's toolbox: a box with a handle, a button and a checkbox."""
    def d(p):
        p.setPen(_pen())
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(11.5, 5.5, 9, 5), 1.5, 1.5)
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(3.5, 9.5, 25, 18), 1.5, 1.5)
        p.drawLine(QPointF(3.5, 14.5), QPointF(28.5, 14.5))
        p.setPen(_pen(GREEN, 1.0))
        p.setBrush(GREEN_L)
        p.drawRoundedRect(QRectF(6.5, 17.5, 9, 5), 1.5, 1.5)
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(19, 17.5, 5.5, 5.5))
        p.setPen(_pen(GREEN, 1.3))
        p.drawPolyline(_P((20, 20.3), (21.4, 21.8), (23.6, 18.8)))
    return _make(d)


def design_mode() -> QIcon:
    """A set square and a pencil."""
    def d(p):
        p.setPen(_pen())
        p.setBrush(BLUE_L)
        p.drawPolygon(_P((4.5, 27.5), (4.5, 6.5), (25.5, 27.5)))
        p.setBrush(PAPER)
        p.drawPolygon(_P((9, 23), (9, 17.5), (14.5, 23)))
        p.setPen(_pen(GREY, 1.0))
        for i in range(4):
            y = 11 + i * 4
            p.drawLine(QPointF(4.5, y), QPointF(6.8, y))
        # pencil, at a slant across the corner
        p.save()
        p.translate(22, 12)
        p.rotate(45)
        p.setPen(_pen())
        p.setBrush(QColor("#f6d58a"))
        p.drawRect(QRectF(-2.2, -10, 4.4, 14))
        p.setBrush(PAPER)
        p.drawPolygon(_P((-2.2, 4), (2.2, 4), (0, 8)))
        p.setBrush(RED)
        p.drawRect(QRectF(-2.2, -12, 4.4, 2))
        p.restore()
    return _make(d)


def properties() -> QIcon:
    """A property sheet: labelled rows with a blue tick."""
    def d(p):
        _small_page(p, 2.5, 1.5, 11, 13)
        p.setPen(_sp(GREY, 0.8))
        for i in range(3):
            y = 5.5 + i * 3
            p.drawLine(QPointF(4.5, y), QPointF(7, y))
            p.drawLine(QPointF(8, y), QPointF(11.5, y))
        p.setPen(_sp(BLUE, 1.2))
        p.drawPolyline(_P((8.5, 12.5), (10, 14), (14.5, 9.5)))
    return _small(d)


def view_code() -> QIcon:
    """A page of code with angle brackets."""
    def d(p):
        _small_page(p, 2.5, 1.5, 11, 13)
        p.setPen(_sp(BLUE, 1.1))
        p.drawPolyline(_P((7, 6), (4.8, 8.5), (7, 11)))
        p.drawPolyline(_P((9, 6), (11.2, 8.5), (9, 11)))
    return _small(d)


# ── XML group ───────────────────────────────────────────────────────

def xml_source() -> QIcon:
    """The XML Source pane: a tree of elements with an orange tag."""
    def d(p):
        _page(p, 5.5, 3.5, 21, 25)
        p.setPen(_pen(GREY, 1.0))
        p.drawLine(QPointF(10, 11), QPointF(10, 23))
        for y in (15, 19, 23):
            p.drawLine(QPointF(10, y), QPointF(13, y))
        p.setBrush(ORANGE_L)
        p.setPen(_pen(ORANGE, 1.0))
        p.drawRect(QRectF(8, 8, 4, 3))
        p.setPen(_pen(GREY, 1.0))
        p.setBrush(PAPER)
        for y in (15, 19, 23):
            p.drawRect(QRectF(13.5, y - 1.5, 3, 3))
            p.drawLine(QPointF(18, y), QPointF(23, y))
    return _make(d)


def map_properties() -> QIcon:
    """A small table with an orange tag on its corner."""
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 3.5, 11, 10))
        p.drawLine(QPointF(1.5, 6.8), QPointF(12.5, 6.8))
        p.drawLine(QPointF(1.5, 10.2), QPointF(12.5, 10.2))
        p.drawLine(QPointF(7, 3.5), QPointF(7, 13.5))
        p.setPen(_sp(ORANGE, 1.0))
        p.setBrush(ORANGE_L)
        p.drawPolygon(_P((9.5, 1.5), (14.5, 1.5), (14.5, 6.5), (12, 8.5),
                         (9.5, 6.5)))
    return _small(d)


def refresh_data() -> QIcon:
    """Two green arrows chasing round a circle."""
    def d(p):
        p.setPen(_sp(GREEN, 1.3))
        p.setBrush(Qt.NoBrush)
        r = QRectF(3, 3, 10, 10)
        p.drawArc(r, 30 * 16, 150 * 16)
        p.drawArc(r, 210 * 16, 150 * 16)
        p.setBrush(GREEN)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((12.2, 1.6), (14.6, 6.4), (9.6, 5.8)))
        p.drawPolygon(_P((3.8, 14.4), (1.4, 9.6), (6.4, 10.2)))
    return _small(d)


def xml_import() -> QIcon:
    def d(p):
        _small_page(p, 5.5, 1.5, 9, 13)
        p.setPen(_sp(BLUE, 1.3))
        p.drawLine(QPointF(1, 8), QPointF(9, 8))
        p.setBrush(BLUE)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((10.5, 8), (7, 5.3), (7, 10.7)))
    return _small(d)


def xml_export() -> QIcon:
    def d(p):
        _small_page(p, 1.5, 1.5, 9, 13)
        p.setPen(_sp(BLUE, 1.3))
        p.drawLine(QPointF(6, 8), QPointF(13, 8))
        p.setBrush(BLUE)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((15, 8), (11.5, 5.3), (11.5, 10.7)))
    return _small(d)


# ── the Insert menu's form controls (16-unit) ───────────────────────

def spin_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(4.5, 1.5, 7, 13))
        p.drawLine(QPointF(4.5, 8), QPointF(11.5, 8))
        p.setBrush(DARK)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((8, 3.5), (10, 6.2), (6, 6.2)))
        p.drawPolygon(_P((8, 12.5), (10, 9.8), (6, 9.8)))
    return _small(d)


def list_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 2.5, 13, 11))
        p.drawLine(QPointF(11, 2.5), QPointF(11, 13.5))
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE_L)
        p.drawRect(QRectF(2, 6.2, 8.5, 2.6))
        p.setPen(_sp(GREY, 0.8))
        for y in (4.8, 7.5, 10.2):
            p.drawLine(QPointF(3, y), QPointF(9, y))
        p.setBrush(QColor("#c8c8c8"))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(11.7, 3.6, 2.1, 4))
    return _small(d)


def option_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawEllipse(QRectF(2.5, 2.5, 11, 11))
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        p.drawEllipse(QRectF(5.5, 5.5, 5, 5))
    return _small(d)


def group_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(_P((5, 3.5), (1.5, 3.5), (1.5, 14.5), (14.5, 14.5),
                          (14.5, 3.5), (12, 3.5)))
        p.setPen(_sp(DARK, 0.9))
        p.drawLine(QPointF(6, 3.5), QPointF(11, 3.5))
        p.setPen(_sp(GREY, 0.8))
        p.drawEllipse(QRectF(3.5, 7, 3, 3))
        p.drawEllipse(QRectF(3.5, 10.5, 3, 3))
    return _small(d)


def scroll_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(QColor("#ededed"))
        p.drawRect(QRectF(0.5, 5, 15, 6))
        p.setBrush(PAPER)
        p.drawRect(QRectF(0.5, 5, 3.5, 6))
        p.drawRect(QRectF(12, 5, 3.5, 6))
        p.setBrush(QColor("#bdbdbd"))
        p.drawRect(QRectF(6, 6, 3.5, 4))
        p.setBrush(DARK)
        p.setPen(Qt.NoPen)
        p.drawPolygon(_P((1.5, 8), (3, 6.6), (3, 9.4)))
        p.drawPolygon(_P((14.5, 8), (13, 6.6), (13, 9.4)))
    return _small(d)


#: icon names the Developer actions carry → the painters above
PAINTERS = {
    "record": record_macro, "stop": stop_recording,
    "relative": relative_refs, "security": macro_security,
    "addins": addins, "insert": insert_controls, "design": design_mode,
    "properties": properties, "view_code": view_code,
    "xml_source": xml_source, "xml_props": map_properties,
    "xml_refresh": refresh_data, "xml_import": xml_import,
    "xml_export": xml_export, "visual_basic": visual_basic,
    "macros": macros, "python": python_editor,
    "spin": spin_small, "list": list_small, "option": option_small,
    "group": group_small, "scroll": scroll_small,
}


def _home(name):
    from . import excel_icons_home as xh
    return getattr(xh, name)()


PAINTERS.update({"button": lambda: _home("button_small"),
                 "checkbox": lambda: _home("checkbox_small"),
                 "dropdown": lambda: _home("dropdown_small")})

