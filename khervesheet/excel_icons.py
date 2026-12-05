"""Ribbon icons drawn in the style of current Excel for Mac: thin grey
line art on a 32-unit grid, with one soft colour accent (blue, green,
red, purple). Everything is painted here with QPainter; no artwork is
taken from Microsoft.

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
    QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap,
    QPolygonF,
)

GREY = QColor("#6e6e6e")
DARK = QColor("#505050")
BLUE = QColor("#4f8fd6")
BLUE_L = QColor("#cfe1f5")
GREEN = QColor("#5aa469")
GREEN_L = QColor("#cfe8d3")
RED = QColor("#e06a5f")
RED_L = QColor("#f7d3cf")
PURPLE = QColor("#b77fd1")
ORANGE = QColor("#f0a64c")
PAPER = QColor("#ffffff")


def _make(draw) -> QIcon:
    """An icon drawn on a 32×32 grid at 1×, 2× and 3×."""
    icon = QIcon()
    for px in (32, 64, 96):
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(px / 32.0, px / 32.0)
        draw(p)
        p.end()
        icon.addPixmap(pm)
    return icon


def _pen(color=GREY, w=1.2):
    pen = QPen(color, w)
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    return pen


def _page(p, x, y, w, h, fold=5.0, fill=PAPER):
    """A sheet of paper with a folded top-right corner."""
    path = QPainterPath()
    path.moveTo(x, y)
    path.lineTo(x + w - fold, y)
    path.lineTo(x + w, y + fold)
    path.lineTo(x + w, y + h)
    path.lineTo(x, y + h)
    path.closeSubpath()
    p.setPen(_pen())
    p.setBrush(fill)
    p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(x + w - fold, y),
                              QPointF(x + w - fold, y + fold),
                              QPointF(x + w, y + fold)]))


def _printer(p, x, y, s=1.0):
    """A small printer, top-left at (x, y), about 12×10 units."""
    p.setPen(_pen(GREY, 1.1))
    p.setBrush(PAPER)
    p.drawRect(QRectF(x + 2.5 * s, y, 7 * s, 4 * s))
    p.setBrush(QColor("#e8e8e8"))
    p.drawRoundedRect(QRectF(x, y + 3.5 * s, 12 * s, 5 * s), 1, 1)
    p.setBrush(PAPER)
    p.drawRect(QRectF(x + 2.5 * s, y + 6.5 * s, 7 * s, 4 * s))


def _book(p, accent=None):
    """Excel's function-category 'book': a tall cover with a spine."""
    p.setPen(_pen())
    p.setBrush(PAPER)
    p.drawRect(QRectF(7.5, 3.5, 18, 25))
    p.drawLine(QPointF(9.5, 3.5), QPointF(9.5, 28.5))
    p.drawLine(QPointF(7.5, 25.5), QPointF(25.5, 25.5))


# ── Formulas tab ────────────────────────────────────────────────────

def insert_function() -> QIcon:
    def d(p):
        f = QFont("Times New Roman")
        f.setItalic(True)
        f.setPixelSize(20)
        p.setFont(f)
        p.setPen(GREY)
        p.drawText(QRectF(0, 2, 32, 28), Qt.AlignCenter, "fx")
    return _make(d)


def autosum() -> QIcon:
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        p.drawPolyline(QPolygonF([QPointF(24, 7), QPointF(24, 5),
                                  QPointF(8, 5), QPointF(17, 16),
                                  QPointF(8, 27), QPointF(24, 27),
                                  QPointF(24, 25)]))
    return _make(d)


def _category(glyph):
    def d(p):
        _book(p)
        glyph(p)
    return _make(d)


def recently_used() -> QIcon:
    def g(p):
        pts = []
        for i in range(10):
            r = 6.5 if i % 2 == 0 else 2.8
            a = -math.pi / 2 + i * math.pi / 5
            pts.append(QPointF(17.5 + r * math.cos(a), 14 + r * math.sin(a)))
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(BLUE_L)
        p.drawPolygon(QPolygonF(pts))
    return _category(g)


def financial() -> QIcon:
    def g(p):
        p.setPen(_pen(GREEN, 1.1))
        for i, y in enumerate((18, 14.5, 11)):
            p.setBrush(GREEN_L)
            p.drawRect(QRectF(12.5, y, 10, 3.5))
            p.drawEllipse(QRectF(12.5, y - 1.6, 10, 3.2))
    return _category(g)


def logical() -> QIcon:
    def g(p):
        f = QFont()
        f.setPixelSize(16)
        p.setFont(f)
        p.setPen(PURPLE)
        p.drawText(QRectF(10, 4, 15, 20), Qt.AlignCenter, "?")
    return _category(g)


def text() -> QIcon:
    def g(p):
        p.setPen(_pen(BLUE, 1.3))
        p.drawPolyline(QPolygonF([QPointF(12.5, 21), QPointF(17.5, 7),
                                  QPointF(22.5, 21)]))
        p.drawLine(QPointF(14.3, 16), QPointF(20.7, 16))
    return _category(g)


def date_time() -> QIcon:
    def g(p):
        p.setPen(_pen(RED, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(17.5, 14), 6, 6)
        p.drawLine(QPointF(17.5, 14), QPointF(17.5, 10))
        p.drawLine(QPointF(17.5, 14), QPointF(20.5, 15.5))
    return _category(g)


def lookup() -> QIcon:
    def g(p):
        p.setPen(_pen(BLUE, 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(16.5, 12.5), 4.5, 4.5)
        p.drawLine(QPointF(19.8, 15.8), QPointF(23, 19))
    return _category(g)


def math_trig() -> QIcon:
    def g(p):
        p.setPen(_pen(GREEN, 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(13.5, 6.5, 8, 14))
        p.drawLine(QPointF(13.5, 13.5), QPointF(21.5, 13.5))
    return _category(g)


def more_functions() -> QIcon:
    def g(p):
        p.setPen(Qt.NoPen)
        p.setBrush(RED)
        for x in (13, 17.5, 22):
            p.drawEllipse(QPointF(x, 14), 1.4, 1.4)
    return _category(g)


def engineering() -> QIcon:
    def g(p):
        p.setPen(_pen(GREY, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(17.5, 14), 4, 4)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(17.5 + 4 * math.cos(a), 14 + 4 * math.sin(a)),
                       QPointF(17.5 + 6 * math.cos(a), 14 + 6 * math.sin(a)))
    return _category(g)


def statistical() -> QIcon:
    def g(p):
        p.setPen(_pen(BLUE, 1.1))
        p.setBrush(BLUE_L)
        for x, h in ((12.5, 6), (16, 11), (19.5, 8)):
            p.drawRect(QRectF(x, 21 - h, 3, h))
    return _category(g)


def information() -> QIcon:
    def g(p):
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(17.5, 14), 6, 6)
        p.drawLine(QPointF(17.5, 13), QPointF(17.5, 17.5))
        p.setPen(Qt.NoPen)
        p.setBrush(BLUE)
        p.drawEllipse(QPointF(17.5, 10.5), 0.9, 0.9)
    return _category(g)


def show_formulas() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.drawLine(QPointF(5, 27), QPointF(5, 5))
        p.drawLine(QPointF(5, 5), QPointF(27, 5))
        p.drawLine(QPointF(5, 27), QPointF(27, 5))
        f = QFont("Times New Roman")
        f.setItalic(True)
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(GREY)
        p.drawText(QRectF(13, 13, 18, 16), Qt.AlignCenter, "fx")
    return _make(d)


def calculate_now() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRoundedRect(QRectF(8.5, 3.5, 15, 25), 1.5, 1.5)
        p.setBrush(BLUE_L)
        p.setPen(_pen(BLUE, 1.0))
        p.drawRect(QRectF(11, 6, 10, 4))
        p.setPen(Qt.NoPen)
        p.setBrush(DARK)
        for r in range(4):
            for c in range(3):
                p.drawRect(QRectF(11 + c * 3.6, 12.5 + r * 3.7, 2.4, 2.4))
    return _make(d)


def python_cell() -> QIcon:
    def d(p):
        _page(p, 6.5, 3.5, 19, 25)
        f = QFont()
        f.setPixelSize(9)
        f.setBold(True)
        p.setFont(f)
        p.setPen(GREEN)
        p.drawText(QRectF(6.5, 11, 19, 12), Qt.AlignCenter, "PY")
    return _make(d)


# ── Page Layout tab ─────────────────────────────────────────────────

def margins() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(6.5, 3.5, 19, 25))
        p.setPen(_pen(BLUE, 1.0))
        for x in (10.5, 21.5):
            p.drawLine(QPointF(x, 3.5), QPointF(x, 28.5))
        for y in (7.5, 24.5):
            p.drawLine(QPointF(6.5, y), QPointF(25.5, y))
    return _make(d)


def orientation() -> QIcon:
    def d(p):
        _page(p, 4.5, 3.5, 15, 20, fold=4)
        _page(p, 10.5, 14.5, 18, 13, fold=4)
    return _make(d)


def size() -> QIcon:
    def d(p):
        _page(p, 11.5, 4.5, 16, 23, fold=5)
        p.setPen(_pen(BLUE, 1.0))
        p.drawLine(QPointF(6, 4.5), QPointF(6, 27.5))
        p.drawLine(QPointF(4, 4.5), QPointF(8, 4.5))
        p.drawLine(QPointF(4, 27.5), QPointF(8, 27.5))
        p.drawLine(QPointF(11.5, 1.5), QPointF(27.5, 1.5))
    return _make(d)


def print_area() -> QIcon:
    def d(p):
        _page(p, 4.5, 3.5, 16, 22, fold=4)
        p.setPen(_pen(BLUE, 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(7, 8, 9, 12))
        _printer(p, 16, 17)
    return _make(d)


def page_setup() -> QIcon:
    def d(p):
        _page(p, 4.5, 3.5, 17, 23, fold=4)
        p.setPen(_pen(GREY, 1.0))
        for y in (10, 14, 18):
            p.drawRect(QRectF(7.5, y - 1, 2, 2))
            p.drawLine(QPointF(11.5, y), QPointF(17, y))
        _printer(p, 17, 17)
    return _make(d)


def breaks() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.drawLine(QPointF(7.5, 3.5), QPointF(7.5, 12))
        p.drawLine(QPointF(24.5, 3.5), QPointF(24.5, 12))
        p.drawLine(QPointF(7.5, 12), QPointF(24.5, 12))
        p.drawLine(QPointF(7.5, 20), QPointF(24.5, 20))
        p.drawLine(QPointF(7.5, 20), QPointF(7.5, 28.5))
        p.drawLine(QPointF(24.5, 20), QPointF(24.5, 28.5))
        pen = _pen(BLUE, 1.2)
        pen.setDashPattern([2, 2])
        p.setPen(pen)
        p.drawLine(QPointF(3, 16), QPointF(29, 16))
    return _make(d)


def bring_forward() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(4.5, 4.5, 14, 14))
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(BLUE_L)
        p.drawRect(QRectF(12.5, 12.5, 14, 14))
    return _make(d)


def send_backward() -> QIcon:
    def d(p):
        p.setPen(_pen(BLUE, 1.2))
        p.setBrush(BLUE_L)
        p.drawRect(QRectF(4.5, 4.5, 14, 14))
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(12.5, 12.5, 14, 14))
    return _make(d)


def zoom() -> QIcon:
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(13.5, 13.5), 8, 8)
        p.drawLine(QPointF(19.5, 19.5), QPointF(27, 27))
    return _make(d)


def zoom_100() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(3.5, 5.5, 25, 21))
        f = QFont()
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(BLUE)
        p.drawText(QRectF(3.5, 5.5, 25, 21), Qt.AlignCenter, "100")
    return _make(d)


def zoom_selection() -> QIcon:
    def d(p):
        p.setPen(_pen())
        p.setBrush(PAPER)
        p.drawRect(QRectF(3.5, 5.5, 25, 21))
        p.setPen(_pen(GREEN, 1.3))
        p.setBrush(GREEN_L)
        p.drawRect(QRectF(10, 11, 12, 9))
        p.setPen(_pen(GREY, 1.0))
        for a, b in ((QPointF(5.5, 7.5), QPointF(9, 10)),
                     (QPointF(26.5, 7.5), QPointF(23, 10)),
                     (QPointF(5.5, 24.5), QPointF(9, 21)),
                     (QPointF(26.5, 24.5), QPointF(23, 21))):
            p.drawLine(a, b)
    return _make(d)
