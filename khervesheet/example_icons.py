"""Drawn icons for the Examples tab, one per family of examples, in the
look of kTeX's ribbon: thin grey outlines, one colour for the part that
says what the family is about, a soft tint behind it. Painted on a
32-unit grid at 1×, 2× and 3×.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainterPath, QPen, QPolygonF

from .excel_icons import (
    BLUE, BLUE_L, GREEN, GREY, ORANGE, PAPER, PURPLE, RED, _make, _page,
)

ORANGE_L = QColor("#fbe3c2")
PURPLE_L = QColor("#ead7f3")
TEAL = QColor("#2a9d8f")
TEAL_L = QColor("#cdeeea")
GOLD = QColor("#e0a526")
GOLD_L = QColor("#fbefc8")


def _pen(color=GREY, w=1.3):
    pen = QPen(color, w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _poly(p, pts, color=GREY, fill=None, w=1.3, closed=True):
    p.setPen(_pen(color, w))
    p.setBrush(fill if fill is not None else Qt.NoBrush)
    poly = QPolygonF([QPointF(x, y) for x, y in pts])
    if closed:
        p.drawPolygon(poly)
    else:
        p.drawPolyline(poly)


def _text(p, rect, s, color, px=12, bold=True, italic=False, serif=False):
    f = QFont("Times New Roman" if serif else "Helvetica Neue")
    f.setPixelSize(px)
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(color)
    p.drawText(QRectF(*rect), Qt.AlignCenter, s)


# ── Worked examples: a workbook page with its chart ─────────────────
def _d_worked(p):
    _page(p, 4, 2, 24, 28)
    p.setPen(_pen(QColor("#c8c8c8"), .8))
    for y in (8, 12, 16):
        p.drawLine(QPointF(7, y), QPointF(25, y))
    for x in (13, 19):
        p.drawLine(QPointF(x, 6), QPointF(x, 18))
    p.setPen(_pen(GREY, 1.0))
    p.drawLine(QPointF(8, 20.5), QPointF(8, 27))
    p.drawLine(QPointF(8, 27), QPointF(25, 27))
    path = QPainterPath(QPointF(9, 26))
    path.cubicTo(QPointF(13, 26), QPointF(15, 20), QPointF(17, 21.5))
    path.cubicTo(QPointF(19, 23), QPointF(21, 26), QPointF(24.5, 25.5))
    p.setPen(_pen(BLUE, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


# ── Python families ──────────────────────────────────────────────────
def _d_physics(p):
    c = QPointF(16, 16)
    p.setBrush(Qt.NoBrush)
    for a in (0, 60, 120):
        p.save()
        p.translate(c)
        p.rotate(a)
        p.setPen(_pen(BLUE, 1.3))
        p.drawEllipse(QPointF(0, 0), 13, 5)
        p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(ORANGE)
    p.drawEllipse(c, 2.8, 2.8)
    for a in (20, 140, 260):
        t = math.radians(a)
        p.setBrush(BLUE)
        p.drawEllipse(QPointF(16 + 13 * math.cos(t) * .87,
                              16 + 13 * math.sin(t) * .5), 1.5, 1.5)


def _d_chemistry(p):
    # Erlenmeyer flask with a coloured liquid.
    out = [(12.5, 3), (19.5, 3), (19.5, 4.5), (18.5, 4.5), (18.5, 12),
           (26.5, 26), (25.5, 29), (6.5, 29), (5.5, 26), (13.5, 12),
           (13.5, 4.5), (12.5, 4.5)]
    liquid = [(9.4, 19.5), (22.6, 19.5), (26.5, 26), (25.5, 29), (6.5, 29),
              (5.5, 26)]
    _poly(p, liquid, TEAL, TEAL_L, w=0)
    _poly(p, out, GREY, None)
    p.setPen(Qt.NoPen)
    p.setBrush(TEAL)
    for x, y, r in ((13, 24, 1.3), (18, 22.5, 1.0), (16.5, 26, 1.5)):
        p.drawEllipse(QPointF(x, y), r, r)


def _d_materials(p):
    # A cubic unit cell with a body-centre atom.
    def v(x, y, z):
        return QPointF(7 + 15 * x + 6 * y, 26 - 15 * z - 6 * y)
    corners = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    p.setPen(_pen(GREY, 1.1))
    for a in corners:
        for b in corners:
            if sum(abs(i - j) for i, j in zip(a, b)) == 1 and a < b:
                p.drawLine(v(*a), v(*b))
    p.setPen(_pen(PURPLE, .8))
    for a in corners:
        p.setBrush(PURPLE_L if a[1] else PURPLE)
        p.drawEllipse(v(*a), 2.2, 2.2)
    p.setPen(Qt.NoPen)
    p.setBrush(ORANGE)
    p.drawEllipse(v(.5, .5, .5), 3, 3)


def _d_biology(p):
    # A DNA double helix.
    a = [QPointF(10 + 6 * math.sin(t), 3 + 26 * i / 40)
         for i, t in enumerate([k * math.pi / 13 for k in range(41)])]
    b = [QPointF(16 + (16 - q.x()), q.y()) for q in a]
    p.setPen(_pen(QColor("#9e9e9e"), 1.0))
    for i in range(2, 40, 4):
        p.drawLine(a[i], b[i])
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(GREEN, 1.8))
    p.drawPolyline(QPolygonF(a))
    p.setPen(_pen(BLUE, 1.8))
    p.drawPolyline(QPolygonF(b))


def _gear(p, c, r, teeth, color, fill):
    pts = []
    for k in range(teeth * 2):
        t = math.pi * k / teeth
        rr = r if k % 2 == 0 else r * .78
        for dt in (-.18, .18):
            pts.append((c.x() + rr * math.cos(t + dt * math.pi / teeth * 2),
                        c.y() + rr * math.sin(t + dt * math.pi / teeth * 2)))
    _poly(p, pts, color, fill, w=1.1)
    p.setPen(_pen(color, 1.1))
    p.setBrush(PAPER)
    p.drawEllipse(c, r * .3, r * .3)


def _d_engineering(p):
    _gear(p, QPointF(12, 12), 9, 8, GREY, QColor("#e3e3e3"))
    _gear(p, QPointF(23, 22), 6.5, 6, ORANGE, ORANGE_L)
    path = QPainterPath(QPointF(2.5, 27))
    for i in range(1, 25):
        x = 2.5 + i * .55
        path.lineTo(QPointF(x, 27 - 3 * math.sin(i * .55)))
    p.setPen(_pen(BLUE, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def _d_data(p):
    p.setPen(_pen(GREY, 1.1))
    p.drawLine(QPointF(4, 4), QPointF(4, 28))
    p.drawLine(QPointF(4, 28), QPointF(29, 28))
    for i, h in enumerate((4, 9, 16, 19, 13, 7, 3)):
        p.setPen(_pen(BLUE, .7))
        p.setBrush(BLUE_L)
        p.drawRect(QRectF(6 + i * 3.2, 27.3 - h, 2.8, h))
    pts = [QPointF(5 + i * .6, 27 - 20 * math.exp(
        -.5 * ((i * .6 - 13.5) / 4.2) ** 2)) for i in range(40)]
    p.setPen(_pen(RED, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF(pts))


def _d_maths(p):
    p.setPen(_pen(GREY, 1.1))
    p.setBrush(GOLD_L)
    p.drawRoundedRect(QRectF(3.5, 3.5, 25, 25), 3, 3)
    _text(p, (3, 1, 26, 17), "∑", GOLD, px=16)
    _text(p, (3, 18, 26, 10), "f(x)", GREY, px=9, bold=False,
          italic=True, serif=True)


def _d_finance(p):
    for i in range(4):
        y = 26 - i * 3.2
        p.setPen(_pen(GOLD.darker(130), .9))
        p.setBrush(GOLD_L if i % 2 else GOLD)
        p.drawEllipse(QRectF(3, y - 2.6, 13, 5.2))
    _poly(p, [(14, 22), (19, 15), (22, 18), (28.5, 9)], GREEN, None, w=2.0,
          closed=False)
    _poly(p, [(24.5, 8.5), (29, 8.5), (29, 13)], GREEN, None, w=2.0,
          closed=False)


def _d_live(p):
    c = QPointF(16, 21)
    p.setBrush(Qt.NoBrush)
    for r, col in ((5, RED), (9.5, ORANGE), (14, ORANGE)):
        p.setPen(_pen(col, 1.6))
        rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        p.drawArc(rect, 40 * 16, 100 * 16)
    p.setPen(_pen(GREY, 1.4))
    p.drawLine(QPointF(16, 21), QPointF(12, 29))
    p.drawLine(QPointF(16, 21), QPointF(20, 29))
    p.setPen(Qt.NoPen)
    p.setBrush(RED)
    p.drawEllipse(c, 2.2, 2.2)


# ── Templates and exercises ─────────────────────────────────────────
def _d_business(p):
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(12, 5, 8, 5), 1.5, 1.5)
    p.setBrush(ORANGE_L)
    p.setPen(_pen(ORANGE.darker(120), 1.2))
    p.drawRoundedRect(QRectF(3.5, 9.5, 25, 18), 2.5, 2.5)
    p.drawLine(QPointF(3.5, 17), QPointF(28.5, 17))
    p.setBrush(ORANGE)
    p.drawRoundedRect(QRectF(14, 15, 4, 4.5), 1, 1)


def _d_science(p):
    # A microscope.
    p.setPen(_pen(GREY, 1.3))
    p.setBrush(Qt.NoBrush)
    p.drawLine(QPointF(6, 28.5), QPointF(26, 28.5))
    p.drawLine(QPointF(19, 28.5), QPointF(22, 24))
    path = QPainterPath(QPointF(22, 24))
    path.cubicTo(QPointF(27, 18), QPointF(24, 11), QPointF(19, 11.5))
    p.drawPath(path)
    p.drawLine(QPointF(9, 22), QPointF(20, 22))
    p.save()
    p.translate(14, 11)
    p.rotate(-30)
    p.setPen(_pen(BLUE, 1.2))
    p.setBrush(BLUE_L)
    p.drawRoundedRect(QRectF(-3, -9, 6, 15), 1.5, 1.5)
    p.setBrush(BLUE)
    p.drawRect(QRectF(-2, 6, 4, 3))
    p.restore()


def _d_everyday(p):
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(PAPER)
    p.drawRoundedRect(QRectF(4, 6, 24, 22), 2.5, 2.5)
    p.setPen(Qt.NoPen)
    p.setBrush(RED)
    path = QPainterPath()
    path.addRoundedRect(QRectF(4, 6, 24, 6.5), 2.5, 2.5)
    p.drawPath(path)
    p.drawRect(QRectF(4, 10, 24, 2.5))
    p.setPen(_pen(GREY, 1.6))
    p.drawLine(QPointF(10, 3.5), QPointF(10, 8))
    p.drawLine(QPointF(22, 3.5), QPointF(22, 8))
    p.setPen(Qt.NoPen)
    for i in range(4):
        for j in range(3):
            p.setBrush(RED if (i, j) == (2, 1) else QColor("#bdbdbd"))
            p.drawRoundedRect(QRectF(7 + i * 5, 15 + j * 4, 3, 2.4), .6, .6)


def _d_my_templates(p):
    _page(p, 5, 3, 20, 26)
    p.setPen(_pen(QColor("#bdbdbd"), 1.0))
    for y in (10, 14, 18):
        p.drawLine(QPointF(8.5, y), QPointF(21.5, y))
    star = []
    for k in range(10):
        r = 6 if k % 2 == 0 else 2.6
        t = math.radians(-90 + 36 * k)
        star.append((23 + r * math.cos(t), 23 + r * math.sin(t)))
    _poly(p, star, GOLD.darker(120), GOLD, w=1.0)


def _d_exercises(p):
    # A mortarboard with its tassel.
    _poly(p, [(16, 6), (30, 12), (16, 18), (2, 12)], BLUE.darker(130),
          BLUE, w=1.0)
    _poly(p, [(8, 15), (8, 22), (16, 25.5), (24, 22), (24, 15), (16, 18.5)],
          GREY, BLUE_L, w=1.2)
    p.setPen(_pen(GOLD, 1.4))
    p.drawLine(QPointF(16, 12), QPointF(27, 14))
    p.drawLine(QPointF(27, 14), QPointF(27, 22))
    p.setPen(Qt.NoPen)
    p.setBrush(GOLD)
    p.drawEllipse(QPointF(27, 23), 1.6, 1.6)


_DRAW = {
    "worked": _d_worked, "physics": _d_physics, "chemistry": _d_chemistry,
    "materials": _d_materials, "biology": _d_biology,
    "engineering": _d_engineering, "data": _d_data, "maths": _d_maths,
    "finance": _d_finance, "live": _d_live, "business": _d_business,
    "science": _d_science, "everyday": _d_everyday,
    "my_templates": _d_my_templates, "exercises": _d_exercises,
}
_cache: dict = {}


def icon(name: str) -> QIcon:
    if name not in _cache:
        _cache[name] = _make(_DRAW[name])
    return _cache[name]
