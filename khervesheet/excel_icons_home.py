"""Excel-style line icons for the Home, Insert and Data tabs: thin grey
strokes with one soft colour accent, as in current Excel for Mac. Large
icons are drawn on a 32-unit grid, small ones on their own 16-unit grid
so they stay crisp at 16 px. All painted here; no Microsoft artwork.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
)

from .excel_icons import (
    BLUE, BLUE_L, DARK, GREEN, GREEN_L, GREY, ORANGE, PAPER, PURPLE, RED,
    RED_L, _make, _page, _pen,
)

ORANGE_L = QColor("#fbe3c2")
YELLOW = QColor("#f5d66b")
YELLOW_L = QColor("#fff4c2")
PURPLE_L = QColor("#ead7f3")


def _small(draw) -> QIcon:
    """An icon drawn on a 16×16 grid at 1×, 2× and 3×."""
    icon = QIcon()
    for px in (16, 32, 48):
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(px / 16.0, px / 16.0)
        draw(p)
        p.end()
        icon.addPixmap(pm)
    return icon


def _sp(color=GREY, w=1.0):
    return _pen(color, w)


def _P(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def _text(p, rect, text, color=GREY, px=10, bold=False, italic=False,
          family=""):
    f = QFont(family) if family else QFont()
    f.setPixelSize(px)
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(color)
    p.drawText(rect, Qt.AlignCenter, text)


def _grid16(p, x=1.5, y=2.5, w=13, h=11, cols=3, rows=3, fills=()):
    """A small cell grid; `fills` = [(row, col, colour)]."""
    cw, rh = w / cols, h / rows
    for r, c, col in fills:
        p.fillRect(QRectF(x + c * cw, y + r * rh, cw, rh), col)
    p.setPen(_sp())
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x, y, w, h))
    for i in range(1, cols):
        p.drawLine(QPointF(x + i * cw, y), QPointF(x + i * cw, y + h))
    for i in range(1, rows):
        p.drawLine(QPointF(x, y + i * rh), QPointF(x + w, y + i * rh))


def _grid32(p, x=4.5, y=5.5, w=23, h=21, cols=3, rows=4, fills=()):
    cw, rh = w / cols, h / rows
    for r, c, col in fills:
        p.fillRect(QRectF(x + c * cw, y + r * rh, cw, rh), col)
    p.setPen(_pen())
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x, y, w, h))
    for i in range(1, cols):
        p.drawLine(QPointF(x + i * cw, y), QPointF(x + i * cw, y + h))
    for i in range(1, rows):
        p.drawLine(QPointF(x, y + i * rh), QPointF(x + w, y + i * rh))


def _brush(p, x, y, s=1.0):
    """Excel's little paintbrush, handle up-right, bristles down-left."""
    p.save()
    p.translate(x, y)
    p.scale(s, s)
    p.setPen(_pen(BLUE, 1.2))
    p.drawLine(QPointF(10, -10), QPointF(3, -3))
    p.setPen(_pen(GREY, 1.0))
    p.setBrush(PAPER)
    path = QPainterPath()
    path.moveTo(3.5, -4.5)
    path.lineTo(5, -3)
    path.cubicTo(4, 1, 0, 2, -2, 3)
    path.cubicTo(-2, 0, 0, -4, 3.5, -4.5)
    p.drawPath(path)
    p.restore()


# ── Home: Clipboard ─────────────────────────────────────────────────

def paste() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(ORANGE_L)
        p.drawRoundedRect(QRectF(5.5, 5.5, 17, 22), 1.5, 1.5)
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(10, 3.5, 8, 4), 1, 1)
        _page(p, 13.5, 12.5, 14, 17, fold=4)
    return _make(d)


def cut() -> QIcon:
    def d(p):
        p.setPen(_sp(GREY, 1.0))
        p.drawLine(QPointF(5, 1.5), QPointF(10, 10))
        p.drawLine(QPointF(11, 1.5), QPointF(6, 10))
        p.setPen(_sp(BLUE, 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(4.5, 12.5), 2.3, 2.3)
        p.drawEllipse(QPointF(11.5, 12.5), 2.3, 2.3)
    return _small(d)


def copy() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(2.5, 1.5, 8, 10))
        p.drawRect(QRectF(5.5, 4.5, 8, 10))
        p.setPen(_sp(GREY, 0.8))
        for y in (7.5, 9.5, 11.5):
            p.drawLine(QPointF(7.5, y), QPointF(11.5, y))
    return _small(d)


def format_painter() -> QIcon:
    def d(p):
        p.setPen(_sp(GREY, 1.0))
        p.setBrush(ORANGE_L)
        p.drawRect(QRectF(2.5, 2.5, 10, 4))
        p.setPen(_sp(ORANGE, 1.2))
        p.drawLine(QPointF(12.5, 4.5), QPointF(14, 4.5))
        p.drawLine(QPointF(14, 4.5), QPointF(14, 8.5))
        p.drawLine(QPointF(14, 8.5), QPointF(8, 8.5))
        p.drawLine(QPointF(8, 8.5), QPointF(8, 10.5))
        p.setPen(_sp(GREY, 1.0))
        p.setBrush(PAPER)
        p.drawRect(QRectF(6.5, 10.5, 3, 4.5))
    return _small(d)


# ── Home: Font ──────────────────────────────────────────────────────

def _font_step(up: bool) -> QIcon:
    def d(p):
        _text(p, QRectF(0, 2, 12, 14), "A", GREY, 12)
        p.setPen(_sp(BLUE, 1.1))
        if up:
            p.drawPolyline(_P((11.5, 5), (13.5, 3), (15.5, 5)))
        else:
            p.drawPolyline(_P((11.5, 3), (13.5, 5), (15.5, 3)))
    return _small(d)


def grow_font() -> QIcon:
    return _font_step(True)


def shrink_font() -> QIcon:
    return _font_step(False)


def bold() -> QIcon:
    return _small(lambda p: _text(p, QRectF(0, 0, 16, 16), "B", DARK, 12,
                                  bold=True))


def italic() -> QIcon:
    return _small(lambda p: _text(p, QRectF(0, 0, 16, 16), "I", DARK, 12,
                                  italic=True, family="Times New Roman"))


def underline() -> QIcon:
    def d(p):
        _text(p, QRectF(0, -1, 16, 15), "U", DARK, 11)
        p.setPen(_sp(DARK, 1.0))
        p.drawLine(QPointF(4, 14.5), QPointF(12, 14.5))
    return _small(d)


# ── Home: Alignment ─────────────────────────────────────────────────

def _lines(p, rows, color=GREY):
    p.setPen(_sp(color, 1.0))
    for x1, y, x2 in rows:
        p.drawLine(QPointF(x1, y), QPointF(x2, y))


def align_top() -> QIcon:
    return _small(lambda p: _lines(p, [(2, 2.5, 14), (5, 5.5, 11),
                                       (5, 8.5, 11)]))


def align_middle() -> QIcon:
    return _small(lambda p: _lines(p, [(5, 5.5, 11), (2, 8.5, 14),
                                       (5, 11.5, 11)]))


def align_bottom() -> QIcon:
    return _small(lambda p: _lines(p, [(5, 7.5, 11), (5, 10.5, 11),
                                       (2, 13.5, 14)]))


def align_left() -> QIcon:
    return _small(lambda p: _lines(p, [(2, 3.5, 14), (2, 6.5, 10),
                                       (2, 9.5, 14), (2, 12.5, 10)]))


def align_center() -> QIcon:
    return _small(lambda p: _lines(p, [(2, 3.5, 14), (4, 6.5, 12),
                                       (2, 9.5, 14), (4, 12.5, 12)]))


def align_right() -> QIcon:
    return _small(lambda p: _lines(p, [(2, 3.5, 14), (6, 6.5, 14),
                                       (2, 9.5, 14), (6, 12.5, 14)]))


def orientation() -> QIcon:
    def d(p):
        p.save()
        p.translate(6, 9)
        p.rotate(-40)
        _text(p, QRectF(-7, -5, 14, 9), "ab", GREY, 8)
        p.restore()
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(5, 14), QPointF(14.5, 4.5))
        p.drawPolyline(_P((11, 4.5), (14.5, 4.5), (14.5, 8)))
    return _small(d)


def wrap_text() -> QIcon:
    def d(p):
        _text(p, QRectF(0, 0, 11, 7), "ab", GREY, 7)
        _text(p, QRectF(0, 8, 7, 7), "c", GREY, 7)
        p.setPen(_sp(BLUE, 1.0))
        path = QPainterPath(QPointF(11.5, 3.5))
        path.cubicTo(15.5, 3.5, 15.5, 11.5, 11.5, 11.5)
        path.lineTo(8, 11.5)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawPolyline(_P((10, 9.5), (8, 11.5), (10, 13.5)))
    return _small(d)


def _indent(inc: bool) -> QIcon:
    def d(p):
        _lines(p, [(2, 2.5, 14), (8, 6.5, 14), (8, 9.5, 14), (2, 13.5, 14)])
        p.setPen(_sp(BLUE, 1.0))
        if inc:
            p.drawLine(QPointF(1.5, 8), QPointF(6, 8))
            p.drawPolyline(_P((4, 6), (6, 8), (4, 10)))
        else:
            p.drawLine(QPointF(1.5, 8), QPointF(6, 8))
            p.drawPolyline(_P((3.5, 6), (1.5, 8), (3.5, 10)))
    return _small(d)


def increase_indent() -> QIcon:
    return _indent(True)


def decrease_indent() -> QIcon:
    return _indent(False)


def merge_center() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 3.5, 13, 9))
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(4, 8), QPointF(12, 8))
        p.drawPolyline(_P((6, 6), (4, 8), (6, 10)))
        p.drawPolyline(_P((10, 6), (12, 8), (10, 10)))
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(1.5, 3.5), QPointF(1.5, 12.5))
        p.drawLine(QPointF(14.5, 3.5), QPointF(14.5, 12.5))
    return _small(d)


# ── Home: Number ────────────────────────────────────────────────────

def accounting() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 3.5, 11, 7))
        p.drawEllipse(QPointF(7, 7), 2, 2)
        p.setPen(_sp(ORANGE, 0.9))
        p.setBrush(YELLOW_L)
        for y in (13, 11):
            p.drawRect(QRectF(9.5, y - 1, 5, 2))
            p.drawEllipse(QRectF(9.5, y - 2, 5, 2))
    return _small(d)


def percent() -> QIcon:
    return _small(lambda p: _text(p, QRectF(0, 0, 16, 16), "%", GREY, 12))


def comma() -> QIcon:
    def d(p):
        p.setPen(Qt.NoPen)
        p.setBrush(DARK)
        p.drawEllipse(QPointF(8, 7), 2.2, 2.2)
        path = QPainterPath(QPointF(9.8, 7.5))
        path.quadTo(10, 12, 6, 14)
        path.lineTo(5.6, 13.2)
        path.quadTo(8, 11.5, 7.6, 8.5)
        p.drawPath(path)
    return _small(d)


def _decimals(inc: bool) -> QIcon:
    def d(p):
        _text(p, QRectF(5, 0, 11, 8), ".00" if inc else ".0", GREY, 6)
        _text(p, QRectF(5, 8, 11, 8), ".0" if inc else ".00", GREY, 6)
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(1.5, 12), QPointF(6, 12))
        p.drawPolyline(_P((3.5, 10), (1.5, 12), (3.5, 14)) if inc
                       else _P((4, 10), (6, 12), (4, 14)))
    return _small(d)


def increase_decimal() -> QIcon:
    return _decimals(True)


def decrease_decimal() -> QIcon:
    return _decimals(False)


# ── Home: Styles (large) ────────────────────────────────────────────

def conditional_formatting() -> QIcon:
    def d(p):
        _grid32(p, fills=[(0, 0, RED_L), (1, 0, BLUE_L), (2, 0, RED_L),
                          (1, 1, RED_L), (3, 0, BLUE_L), (0, 2, BLUE_L)])
    return _make(d)


def format_as_table() -> QIcon:
    def d(p):
        _grid32(p, w=21, fills=[(0, 0, BLUE_L), (0, 1, BLUE_L),
                                (0, 2, BLUE_L), (2, 0, BLUE_L),
                                (2, 1, BLUE_L), (2, 2, BLUE_L)])
        _brush(p, 18, 28, 1.0)
    return _make(d)


def cell_styles() -> QIcon:
    def d(p):
        _grid32(p, w=21, fills=[(1, 1, BLUE_L), (1, 2, BLUE_L),
                                (2, 1, BLUE_L), (2, 2, BLUE_L)])
        _brush(p, 18, 28, 1.0)
    return _make(d)


# ── Home: Cells (small) ─────────────────────────────────────────────

def insert_cells() -> QIcon:
    def d(p):
        _grid16(p, x=5.5, w=9, cols=2)
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(1, 8), QPointF(8, 8))
        p.drawPolyline(_P((3, 6), (1, 8), (3, 10)))
    return _small(d)


def delete_cells() -> QIcon:
    def d(p):
        _grid16(p, x=1.5, w=10, cols=2)
        p.setPen(_sp(RED, 1.2))
        p.drawLine(QPointF(10, 6), QPointF(14.5, 10.5))
        p.drawLine(QPointF(14.5, 6), QPointF(10, 10.5))
    return _small(d)


def format_cells() -> QIcon:
    def d(p):
        _grid16(p, x=1.5, y=4.5, w=13, h=10, cols=3, rows=2)
        p.setPen(_sp(BLUE, 1.0))
        p.drawLine(QPointF(1.5, 1.5), QPointF(14.5, 1.5))
        p.drawLine(QPointF(1.5, 0.5), QPointF(1.5, 2.5))
        p.drawLine(QPointF(14.5, 0.5), QPointF(14.5, 2.5))
    return _small(d)


# ── Home: Editing ───────────────────────────────────────────────────

def autosum_small() -> QIcon:
    def d(p):
        p.setPen(_sp(GREY, 1.1))
        p.drawPolyline(_P((12.5, 4), (12.5, 2.5), (3.5, 2.5), (8.5, 8),
                          (3.5, 13.5), (12.5, 13.5), (12.5, 12)))
    return _small(d)


def fill_down() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 1.5, 13, 13))
        p.drawLine(QPointF(1.5, 4.5), QPointF(14.5, 4.5))
        p.setPen(_sp(BLUE, 1.1))
        p.drawLine(QPointF(8, 6.5), QPointF(8, 12.5))
        p.drawPolyline(_P((5.5, 10), (8, 12.5), (10.5, 10)))
    return _small(d)


def clear() -> QIcon:
    def d(p):
        p.save()
        p.translate(8, 8)
        p.rotate(-35)
        p.setPen(_sp(PURPLE, 1.0))
        p.setBrush(PURPLE_L)
        p.drawRoundedRect(QRectF(-6, -3, 12, 6), 1, 1)
        p.setBrush(PURPLE)
        p.drawRoundedRect(QRectF(-6, -3, 5, 6), 1, 1)
        p.restore()
    return _small(d)


def sort_filter() -> QIcon:
    def d(p):
        _text(p, QRectF(2, 2, 12, 13), "A", BLUE, 12)
        _text(p, QRectF(2, 15, 12, 13), "Z", GREY, 12)
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawPolygon(_P((14.5, 9.5), (29.5, 9.5), (24, 17), (24, 26),
                         (20, 23.5), (20, 17)))
    return _make(d)


def find_select() -> QIcon:
    def d(p):
        p.setPen(_pen(GREY, 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(18.5, 12.5), 8, 8)
        p.drawLine(QPointF(12.8, 18.2), QPointF(4.5, 26.5))
    return _make(d)


def solver() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(16, 16), 11, 11)
        p.drawEllipse(QPointF(16, 16), 6.5, 6.5)
        p.setPen(Qt.NoPen)
        p.setBrush(GREEN)
        p.drawEllipse(QPointF(16, 16), 2.5, 2.5)
        p.setPen(_pen(BLUE, 1.2))
        p.drawLine(QPointF(16, 2), QPointF(16, 8))
        p.drawLine(QPointF(30, 16), QPointF(24, 16))
    return _make(d)


def curve_fitting() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.drawLine(QPointF(4.5, 4), QPointF(4.5, 27.5))
        p.drawLine(QPointF(4.5, 27.5), QPointF(29, 27.5))
        p.setPen(_pen(GREEN, 1.4))
        path = QPainterPath(QPointF(6, 25))
        path.cubicTo(12, 25, 14, 6, 18, 6)
        path.cubicTo(22, 6, 23, 23, 28, 24)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        for x, y in ((8, 23), (12, 17), (15, 9), (19, 7), (22, 13),
                     (25, 21)):
            p.drawEllipse(QPointF(x, y), 1.3, 1.3)
    return _make(d)


# ── Insert ──────────────────────────────────────────────────────────

def table() -> QIcon:
    def d(p):
        _grid32(p, fills=[(0, 0, BLUE_L), (0, 1, BLUE_L), (0, 2, BLUE_L)])
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        for cx in (10.3, 18, 25.7):
            p.drawPolygon(_P((cx - 2.5, 8.5), (cx + 1.5, 8.5),
                             (cx - 0.5, 10.5)))
    return _make(d)


def pivot() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(4.5, 4.5, 23, 23))
        p.setBrush(QColor("#e6e6e6"))
        p.drawRect(QRectF(7.5, 7.5, 5, 17))
        p.drawRect(QRectF(15.5, 7.5, 9, 4))
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(16, 21))
        path.lineTo(22, 21)
        path.lineTo(22, 15)
        p.drawPath(path)
        p.drawPolyline(_P((19.5, 17.5), (22, 15), (24.5, 17.5)))
        p.drawPolyline(_P((18.5, 18.5), (16, 21), (18.5, 23.5)))
    return _make(d)


def pictures() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(3.5, 6.5, 25, 19))
        p.setPen(_pen(BLUE, 1.1))
        p.setBrush(BLUE_L)
        p.drawPolygon(_P((4, 25), (12, 15), (17, 21), (21, 17), (28, 25)))
        p.setPen(Qt.NoPen)
        p.setBrush(ORANGE)
        p.drawEllipse(QPointF(22.5, 11.5), 2, 2)
    return _make(d)


def shapes() -> QIcon:
    def d(p):
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(BLUE_L)
        p.drawRect(QRectF(4.5, 4.5, 14, 14))
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawEllipse(QPointF(20, 20), 8, 8)
    return _make(d)


def recommended_charts() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(QColor("#dcdcdc"))
        p.drawRect(QRectF(5.5, 14.5, 6, 13))
        p.drawRect(QRectF(11.5, 5.5, 6, 22))
        _text(p, QRectF(17, 2, 13, 18), "?", BLUE, 17)
    return _make(d)


def sparkline() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.drawLine(QPointF(6.5, 6), QPointF(6.5, 26))
        p.drawLine(QPointF(3, 22.5), QPointF(29, 22.5))
        p.drawLine(QPointF(3, 9.5), QPointF(29, 9.5))
        p.setPen(_pen(BLUE, 1.3))
        p.drawPolyline(_P((8, 18), (12, 13), (16, 18), (20, 12), (24, 16),
                          (28, 13)))
    return _make(d)


def checkbox_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(2.5, 2.5, 11, 11))
        p.setPen(_sp(GREEN, 1.3))
        p.drawPolyline(_P((5, 8), (7.3, 10.5), (11.5, 5)))
    return _small(d)


def button_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(GREEN_L)
        p.drawRoundedRect(QRectF(1.5, 4.5, 13, 7), 2, 2)
        p.setPen(_sp(GREEN, 1.0))
        p.drawLine(QPointF(5, 8), QPointF(11, 8))
    return _small(d)


def dropdown_small() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 4.5, 13, 7))
        p.drawLine(QPointF(10.5, 4.5), QPointF(10.5, 11.5))
        p.setPen(_sp(BLUE, 1.0))
        p.drawPolyline(_P((11.3, 7), (12.5, 8.5), (13.7, 7)))
    return _small(d)


def link() -> QIcon:
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(3.5, 11.5, 14, 9), 4.5, 4.5)
        p.drawRoundedRect(QRectF(14.5, 11.5, 14, 9), 4.5, 4.5)
    return _make(d)


def comment() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawPolygon(_P((5.5, 9.5), (28.5, 9.5), (28.5, 23.5), (13, 23.5),
                         (8.5, 28.5), (8.5, 23.5), (5.5, 23.5)))
        p.setPen(_pen(GREEN, 1.4))
        p.drawLine(QPointF(9, 3), QPointF(9, 13))
        p.drawLine(QPointF(4, 8), QPointF(14, 8))
    return _make(d)


def note() -> QIcon:
    def d(p):
        _page(p, 7.5, 4.5, 18, 23, fold=5, fill=YELLOW_L)
        p.setPen(_pen(ORANGE, 1.0))
        for y in (13, 17, 21):
            p.drawLine(QPointF(10.5, y), QPointF(22.5, y))
    return _make(d)


def equation() -> QIcon:
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        p.drawLine(QPointF(6, 9.5), QPointF(26, 9.5))
        p.drawLine(QPointF(11.5, 9.5), QPointF(11.5, 25))
        path = QPainterPath(QPointF(20.5, 9.5))
        path.lineTo(20.5, 22)
        path.quadTo(20.5, 25, 24, 24.5)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    return _make(d)


def symbol() -> QIcon:
    return _make(lambda p: _text(p, QRectF(0, 1, 32, 30), "Ω", GREY, 24,
                                 family="Times New Roman"))


def emoji() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(YELLOW_L)
        p.drawEllipse(QPointF(16, 16), 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(DARK)
        p.drawEllipse(QPointF(12.5, 13), 1.4, 1.4)
        p.drawEllipse(QPointF(19.5, 13), 1.4, 1.4)
        p.setPen(_pen(ORANGE, 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(10, 12, 12, 10), 200 * 16, 140 * 16)
    return _make(d)


def more_charts() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(1.5, 1.5, 13, 13))
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        for x in (5, 8, 11):
            p.drawEllipse(QPointF(x, 8), 1, 1)
    return _small(d)


# ── Data ────────────────────────────────────────────────────────────

def get_data() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(4.5, 7, 15, 16))
        p.drawEllipse(QRectF(4.5, 4, 15, 6))
        p.drawArc(QRectF(4.5, 20, 15, 6), 180 * 16, 180 * 16)
        p.setBrush(PAPER)
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(14, 15, 15, 13))
        _grid32(p, x=14.5, y=15.5, w=14, h=12, cols=3, rows=3,
                fills=[(0, 0, GREEN_L), (0, 1, GREEN_L), (0, 2, GREEN_L)])
    return _make(d)


def from_text() -> QIcon:
    def d(p):
        p.setPen(_sp())
        p.setBrush(PAPER)
        p.drawRect(QRectF(2.5, 1.5, 11, 13))
        p.setPen(_sp(BLUE, 0.9))
        for y in (5, 8, 11):
            p.drawLine(QPointF(4.5, y), QPointF(11.5, y))
        p.setPen(_sp(GREY, 0.9))
        p.drawLine(QPointF(8, 3.5), QPointF(8, 12.5))
    return _small(d)


def from_workbook() -> QIcon:
    def d(p):
        _grid16(p, x=1.5, y=1.5, w=13, h=13, cols=3, rows=4,
                fills=[(0, 0, GREEN_L), (0, 1, GREEN_L), (0, 2, GREEN_L)])
    return _small(d)


def filter_large() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawPolygon(_P((4.5, 5.5), (27.5, 5.5), (18.5, 16.5),
                         (18.5, 27.5), (13.5, 24.5), (13.5, 16.5)))
    return _make(d)


def _funnel16(p, color=GREY):
    p.setPen(_sp(color))
    p.setBrush(PAPER)
    p.drawPolygon(_P((1.5, 2.5), (12.5, 2.5), (8.5, 7.5), (8.5, 13.5),
                     (5.5, 11.5), (5.5, 7.5)))


def filter_clear() -> QIcon:
    def d(p):
        _funnel16(p)
        p.setPen(_sp(RED, 1.1))
        p.drawLine(QPointF(10, 10), QPointF(14.5, 14.5))
        p.drawLine(QPointF(14.5, 10), QPointF(10, 14.5))
    return _small(d)


def filter_reapply() -> QIcon:
    def d(p):
        _funnel16(p)
        p.setPen(_sp(GREEN, 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(9, 9, 6, 6), 30 * 16, 280 * 16)
        p.drawPolyline(_P((14.5, 8.5), (14.6, 10.8), (12.4, 10.6)))
    return _small(d)


def _sort(desc: bool) -> QIcon:
    def d(p):
        top, bot = ("Z", "A") if desc else ("A", "Z")
        _text(p, QRectF(0, 0, 9, 8), top, BLUE, 7)
        _text(p, QRectF(0, 8, 9, 8), bot, GREY, 7)
        p.setPen(_sp(GREY, 1.0))
        p.drawLine(QPointF(12, 2), QPointF(12, 14))
        p.drawPolyline(_P((10, 12), (12, 14), (14, 12)))
    return _small(d)


def sort_az() -> QIcon:
    return _sort(False)


def sort_za() -> QIcon:
    return _sort(True)


def set_xy() -> QIcon:
    def d(p):
        _grid32(p, x=4.5, y=5.5, w=23, h=21, cols=2, rows=4,
                fills=[(r, 0, BLUE_L) for r in range(4)]
                + [(r, 1, GREEN_L) for r in range(4)])
        _text(p, QRectF(4.5, 5.5, 11.5, 5.2), "X", BLUE, 5)
        _text(p, QRectF(16, 5.5, 11.5, 5.2), "Y", GREEN, 5)
    return _make(d)


def statistics() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.drawLine(QPointF(3.5, 27.5), QPointF(28.5, 27.5))
        path = QPainterPath(QPointF(4, 27))
        for i in range(1, 49):
            x = 4 + i * 0.5
            y = 27 - 20 * math.exp(-((x - 16) / 5.0) ** 2)
            path.lineTo(x, y)
        p.setPen(_pen(BLUE, 1.3))
        p.setBrush(BLUE_L)
        p.drawPath(path)
        p.setPen(_pen(GREY, 0.9))
        p.drawLine(QPointF(16, 6), QPointF(16, 27))
    return _make(d)


def science() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        path = QPainterPath(QPointF(12.5, 4.5))
        path.lineTo(12.5, 13)
        path.lineTo(5.5, 26)
        path.quadTo(5, 28, 7.5, 28)
        path.lineTo(24.5, 28)
        path.quadTo(27, 28, 26.5, 26)
        path.lineTo(19.5, 13)
        path.lineTo(19.5, 4.5)
        p.drawPath(path)
        p.drawLine(QPointF(10.5, 4.5), QPointF(21.5, 4.5))
        p.setPen(_pen(GREEN, 1.0))
        p.setBrush(GREEN_L)
        p.drawPolygon(_P((9.2, 19.5), (22.8, 19.5), (26, 26.5),
                         (26, 27.5), (6, 27.5), (6, 26.5)))
    return _make(d)
