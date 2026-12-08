"""Small drawn icons for the Page Layout menus: a sheet of paper upright
or on its side, paper sizes drawn to scale, and the fit-to-page modes.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

INK = QColor("#505050")
ACCENT = QColor("#217346")


def _icon(draw, size: int) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, float(size))
    p.end()
    return QIcon(pm)


def _sheet(p, r: QRectF, lines: bool = True) -> None:
    """A page with a folded corner and a few text lines."""
    fold = min(r.width(), r.height()) * 0.25
    p.setPen(QPen(INK, 1.1))
    p.setBrush(QColor("white"))
    p.drawPolygon(QPointF(r.left(), r.top()),
                  QPointF(r.right() - fold, r.top()),
                  QPointF(r.right(), r.top() + fold),
                  QPointF(r.right(), r.bottom()),
                  QPointF(r.left(), r.bottom()))
    p.drawLine(QPointF(r.right() - fold, r.top()),
               QPointF(r.right() - fold, r.top() + fold))
    p.drawLine(QPointF(r.right() - fold, r.top() + fold),
               QPointF(r.right(), r.top() + fold))
    if lines:
        p.setPen(QPen(ACCENT, 1.0))
        y = r.top() + fold + 2
        while y < r.bottom() - 2:
            p.drawLine(QPointF(r.left() + 2.5, y),
                       QPointF(r.right() - 2.5, y))
            y += 3


def page(landscape: bool, size: int = 20) -> QIcon:
    """Portrait or landscape page."""
    def draw(p, s):
        w, h = (s * 0.9, s * 0.64) if landscape else (s * 0.64, s * 0.9)
        _sheet(p, QRectF((s - w) / 2, (s - h) / 2, w, h))
    return _icon(draw, size)


def paper(w_mm: float, h_mm: float, size: int = 20) -> QIcon:
    """A page drawn to scale against A3 (the largest in the list)."""
    def draw(p, s):
        k = s * 0.92 / 420.0
        w, h = w_mm * k, h_mm * k
        _sheet(p, QRectF((s - w) / 2, s - h - s * 0.04, w, h),
               lines=False)
    return _icon(draw, size)


def fit(mode: str, size: int = 20) -> QIcon:
    """A page with arrows pulling the content in: both ways for the
    whole sheet, across for columns, down for rows, none for no scaling."""
    def draw(p, s):
        r = QRectF(s * 0.2, s * 0.08, s * 0.6, s * 0.84)
        _sheet(p, r, lines=not mode)
        if not mode:
            return
        p.setPen(QPen(ACCENT, max(1.2, s / 16)))
        cx, cy = r.center().x(), r.center().y()
        a = s * 0.09

        def arrow(x0, y0, x1, y1):
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
            dx, dy = (x1 - x0), (y1 - y0)
            n = max((dx * dx + dy * dy) ** 0.5, 1e-6)
            ux, uy = dx / n, dy / n
            for sx in (1, -1):
                p.drawLine(QPointF(x1, y1),
                           QPointF(x1 - a * ux + sx * a * uy,
                                   y1 - a * uy - sx * a * ux))
        if mode in ("cols", "sheet"):
            arrow(r.left() + 1, cy, cx - 2, cy)
            arrow(r.right() - 1, cy, cx + 2, cy)
        if mode in ("rows", "sheet"):
            arrow(cx, r.top() + 2, cx, cy - 2)
            arrow(cx, r.bottom() - 1, cx, cy + 2)
    return _icon(draw, size)
