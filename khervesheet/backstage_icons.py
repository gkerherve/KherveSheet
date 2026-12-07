"""Drawn icons for the File view (the backstage), in the look of the
Examples tab: thin grey outlines, one colour, a soft tint. Painted on a
32-unit grid at 1×, 2× and 3×.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainterPath, QPen, QPolygonF

from .excel_icons import BLUE, BLUE_L, GREY, ORANGE, PAPER, RED, _make, _page

GREEN = QColor("#217346")
GREEN_L = QColor("#d4eadb")
ORANGE_L = QColor("#fbe3c2")
RED_L = QColor("#f7d3cf")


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


def _grid(p, x, y, w, h, cols=3, rows=4, head=GREEN_L):
    p.setPen(Qt.NoPen)
    p.setBrush(head)
    p.drawRect(QRectF(x, y, w, h / rows))
    p.setPen(_pen(QColor("#9e9e9e"), .8))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x, y, w, h))
    for i in range(1, cols):
        p.drawLine(QPointF(x + w * i / cols, y), QPointF(x + w * i / cols,
                                                         y + h))
    for j in range(1, rows):
        p.drawLine(QPointF(x, y + h * j / rows), QPointF(x + w, y + h * j /
                                                         rows))


def _label(p, rect, s, color, px=7):
    f = QFont("Helvetica Neue")
    f.setPixelSize(px)
    f.setBold(True)
    p.setFont(f)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(*rect), 1.5, 1.5)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(*rect), Qt.AlignCenter, s)


def _arrow(p, x, y0, y1, color, w=1.8):
    p.setPen(_pen(color, w))
    p.drawLine(QPointF(x, y0), QPointF(x, y1))
    d = 3.2 if y1 > y0 else -3.2
    p.drawLine(QPointF(x, y1), QPointF(x - 3.2, y1 - d))
    p.drawLine(QPointF(x, y1), QPointF(x + 3.2, y1 - d))


def _d_blank(p):
    _page(p, 5, 2, 22, 28)
    _grid(p, 8, 8, 16, 18)


def _d_window(p):
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(PAPER)
    p.drawRoundedRect(QRectF(7, 3, 22, 18), 2, 2)
    p.drawRoundedRect(QRectF(3, 10, 22, 18), 2, 2)
    p.setPen(Qt.NoPen)
    p.setBrush(GREEN)
    p.drawRect(QRectF(3.6, 10.6, 20.8, 3.4))
    _grid(p, 6, 16, 16, 9, rows=3, head=Qt.transparent)


def _folder(p, fill=ORANGE_L, edge=ORANGE):
    path = QPainterPath(QPointF(3, 8))
    path.lineTo(11, 8)
    path.lineTo(13.5, 10.5)
    path.lineTo(29, 10.5)
    path.lineTo(29, 27)
    path.lineTo(3, 27)
    path.closeSubpath()
    p.setPen(_pen(edge.darker(115), 1.2))
    p.setBrush(fill)
    p.drawPath(path)
    _poly(p, [(3, 27), (6.5, 14), (31, 14), (29, 27)], edge.darker(115),
          edge, w=1.2)


def _d_open(p):
    _folder(p)


def _d_location(p):
    _folder(p)
    p.setPen(_pen(PAPER, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(18, 19.5), 3.6, 3.6)
    p.drawLine(QPointF(20.6, 22.1), QPointF(23.5, 25))


def _disk(p, color=BLUE):
    _poly(p, [(4, 4), (24, 4), (28, 8), (28, 28), (4, 28)], color.darker(120),
          color, w=1.2)
    p.setPen(Qt.NoPen)
    p.setBrush(PAPER)
    p.drawRect(QRectF(9, 4.6, 13, 8))
    p.setBrush(color.darker(130))
    p.drawRect(QRectF(17.5, 6, 3, 5))
    p.setBrush(PAPER)
    p.drawRoundedRect(QRectF(8, 17, 16, 11), 1, 1)


def _d_save(p):
    _disk(p)


def _d_save_as(p):
    _disk(p)
    p.setPen(_pen(ORANGE.darker(120), 1.0))
    p.setBrush(ORANGE)
    path = QPainterPath(QPointF(17, 27))
    path.lineTo(18, 23)
    path.lineTo(28, 13)
    path.lineTo(31, 16)
    path.lineTo(21, 26)
    path.closeSubpath()
    p.drawPath(path)


def _d_print(p):
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(PAPER)
    p.drawRect(QRectF(9, 3, 14, 9))
    p.setBrush(QColor("#e3e3e3"))
    p.drawRoundedRect(QRectF(3, 11, 26, 12), 2.5, 2.5)
    p.setBrush(PAPER)
    p.drawRect(QRectF(9, 18, 14, 11))
    p.setPen(_pen(QColor("#bdbdbd"), .9))
    for y in (22, 25):
        p.drawLine(QPointF(11.5, y), QPointF(20.5, y))
    p.setPen(Qt.NoPen)
    p.setBrush(GREEN)
    p.drawEllipse(QPointF(25, 15), 1.3, 1.3)


def _d_pdf(p):
    _page(p, 5, 2, 22, 28)
    _label(p, (3, 17, 19, 9), "PDF", RED)


def _d_csv(p):
    _page(p, 5, 2, 22, 28)
    p.setPen(_pen(QColor("#9e9e9e"), .9))
    for y in (8, 11.5, 15):
        p.drawLine(QPointF(9, y), QPointF(23, y))
    _label(p, (3, 18, 19, 9), "CSV", BLUE)


def _d_xlsx(p):
    _page(p, 5, 2, 22, 28)
    _grid(p, 9, 6, 14, 10, rows=3)
    _label(p, (3, 18, 21, 9), "XLSX", GREEN)


def _d_history(p):
    p.setPen(_pen(GREY, 1.4))
    p.setBrush(PAPER)
    p.drawEllipse(QPointF(17, 16), 11, 11)
    p.setPen(_pen(BLUE, 1.8))
    p.drawLine(QPointF(17, 16), QPointF(17, 9.5))
    p.drawLine(QPointF(17, 16), QPointF(21.5, 19))
    _poly(p, [(2.5, 12), (6, 16.5), (9.5, 12)], GREY, None, w=1.4,
          closed=False)


def _cloud(p, fill):
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    path.addEllipse(QRectF(4, 12, 10, 10))
    path.addEllipse(QRectF(9, 6, 14, 14))
    path.addEllipse(QRectF(18, 11, 10, 11))
    path.addRect(QRectF(9, 15, 14, 7))
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(fill)
    p.drawPath(path.simplified())


def _d_push(p):
    _cloud(p, BLUE_L)
    _arrow(p, 16, 29, 14, BLUE)


def _d_pull(p):
    _cloud(p, BLUE_L)
    _arrow(p, 16, 12, 29, GREEN)


def _person(p, x, y, s, color, fill):
    p.setPen(_pen(color, 1.1))
    p.setBrush(fill)
    p.drawEllipse(QPointF(x, y), 3.4 * s, 3.4 * s)
    path = QPainterPath(QPointF(x - 6.5 * s, y + 12 * s))
    path.cubicTo(QPointF(x - 6.5 * s, y + 4.5 * s),
                 QPointF(x + 6.5 * s, y + 4.5 * s),
                 QPointF(x + 6.5 * s, y + 12 * s))
    path.closeSubpath()
    p.drawPath(path)


def _d_share(p):
    _person(p, 21, 8, .9, GREY, QColor("#e3e3e3"))
    _person(p, 12, 11, 1.1, GREEN.darker(110), GREEN_L)


def _d_invite(p):
    _person(p, 12, 9, 1.1, GREEN.darker(110), GREEN_L)
    p.setPen(_pen(GREEN, 2.0))
    p.drawLine(QPointF(25, 12), QPointF(25, 22))
    p.drawLine(QPointF(20, 17), QPointF(30, 17))


def _d_network(p):
    p.setPen(_pen(GREY, 1.2))
    for a, b in (((16, 7), (7, 24)), ((16, 7), (25, 24)), ((7, 24),
                                                          (25, 24))):
        p.drawLine(QPointF(*a), QPointF(*b))
    for (x, y), c in (((16, 7), GREEN), ((7, 24), BLUE), ((25, 24), ORANGE)):
        p.setPen(_pen(c.darker(120), 1.0))
        p.setBrush(c)
        p.drawEllipse(QPointF(x, y), 4, 4)


def _d_link(p):
    p.setBrush(Qt.NoBrush)
    for (x, y), c in (((11, 18), BLUE), ((21, 14), GREEN)):
        p.save()
        p.translate(x, y)
        p.rotate(-35)
        p.setPen(_pen(c, 2.2))
        p.drawRoundedRect(QRectF(-7.5, -3.6, 15, 7.2), 3.6, 3.6)
        p.restore()


def _d_doc(p):
    _cloud(p, GREEN_L)
    p.setPen(Qt.NoPen)
    p.setBrush(GREEN)
    for i in range(3):
        p.drawRect(QRectF(11 + i * 3.8, 13.5, 2.6, 2.6))
        p.drawRect(QRectF(11 + i * 3.8, 17.2, 2.6, 2.6))


def _d_close(p):
    p.setPen(_pen(GREY, 1.2))
    p.setBrush(PAPER)
    p.drawRoundedRect(QRectF(4, 5, 24, 22), 2, 2)
    p.setPen(_pen(RED, 2.2))
    p.drawLine(QPointF(11, 11), QPointF(21, 21))
    p.drawLine(QPointF(21, 11), QPointF(11, 21))


_DRAW = {
    "blank": _d_blank, "window": _d_window, "open": _d_open,
    "location": _d_location, "save": _d_save, "save_as": _d_save_as,
    "print": _d_print, "pdf": _d_pdf, "csv": _d_csv, "xlsx": _d_xlsx,
    "history": _d_history, "push": _d_push, "pull": _d_pull,
    "share": _d_share, "invite": _d_invite, "network": _d_network,
    "link": _d_link, "doc": _d_doc, "close": _d_close,
}
_cache: dict = {}


def icon(name: str) -> QIcon:
    if name not in _cache:
        _cache[name] = _make(_DRAW[name])
    return _cache[name]
