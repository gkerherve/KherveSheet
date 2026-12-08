"""Excel's sheet tab strip: a light grey bar, the active sheet as a white
tab with bold green text and a short green underline, grey arrows on
the left and a "+" right after the last tab.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF,
)
from PyQt5.QtWidgets import QTabBar, QToolButton

HEIGHT = 30


def _font(bold: bool) -> QFont:
    f = QFont()
    f.setPointSizeF(f.pointSizeF() + 0.5)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


class SheetTabBar(QTabBar):
    """Tabs painted the way Excel paints its sheet tabs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setElideMode(Qt.ElideNone)
        self.setMouseTracking(True)
        self.setUsesScrollButtons(True)
        self._hover = -1

    def tabSizeHint(self, i: int) -> QSize:
        w = QFontMetrics(_font(True)).horizontalAdvance(self.tabText(i))
        return QSize(w + 36, HEIGHT)

    def minimumTabSizeHint(self, i: int) -> QSize:
        return self.tabSizeHint(i)

    def mouseMoveEvent(self, ev):
        i = self.tabAt(ev.pos())
        if i != self._hover:
            self._hover = i
            self.update()
        super().mouseMoveEvent(ev)

    def leaveEvent(self, ev):
        self._hover = -1
        self.update()
        super().leaveEvent(ev)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        from . import theme
        p.fillRect(self.rect(), theme.qc("bar"))
        line, text, green = (theme.qc("line"), theme.qc("text"),
                             theme.qc("accent"))
        cur = self.currentIndex()
        for i in range(self.count()):
            r = QRectF(self.tabRect(i))
            if i == cur:
                continue
            if i == self._hover:
                p.fillRect(r.adjusted(1, 3, -1, -4), theme.qc("tab_hover"))
            p.setFont(_font(False))
            p.setPen(text)
            p.drawText(r, Qt.AlignCenter, self.tabText(i))
            # Thin divider between two inactive tabs.
            if i + 1 < self.count() and i + 1 != cur:
                p.setPen(QPen(line, 1))
                x = r.right() + 0.5
                p.drawLine(QPointF(x, r.top() + 8), QPointF(x, r.bottom() - 8))
        if 0 <= cur < self.count():
            r = QRectF(self.tabRect(cur)).adjusted(0.5, -0.5, -0.5, -2.5)
            path = QPainterPath()
            rad = 4.0
            path.moveTo(r.left(), r.top())
            path.lineTo(r.left(), r.bottom() - rad)
            path.quadTo(r.left(), r.bottom(), r.left() + rad, r.bottom())
            path.lineTo(r.right() - rad, r.bottom())
            path.quadTo(r.right(), r.bottom(), r.right(), r.bottom() - rad)
            path.lineTo(r.right(), r.top())
            p.setPen(QPen(line, 1))
            p.setBrush(theme.qc("tab"))
            p.drawPath(path)
            p.setFont(_font(True))
            p.setPen(green)
            text = self.tabText(cur)
            p.drawText(r, Qt.AlignCenter, text)
            tw = QFontMetrics(_font(True)).horizontalAdvance(text)
            cx = r.center().x()
            p.setPen(Qt.NoPen)
            p.setBrush(green)
            p.drawRoundedRect(QRectF(cx - tw / 2 - 2, r.bottom() - 5,
                                     tw + 4, 2.5), 1, 1)


def _glyph(kind: str, color: str = "#7a7a7a") -> QIcon:
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(16 * scale, 16 * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(scale, scale)
        c = QColor(color)
        if kind == "plus":
            p.setPen(QPen(c, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(8, 2.5), QPointF(8, 13.5))
            p.drawLine(QPointF(2.5, 8), QPointF(13.5, 8))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            if kind == "left":
                pts = [QPointF(10.5, 3.5), QPointF(10.5, 12.5),
                       QPointF(4.5, 8)]
            else:
                pts = [QPointF(5.5, 3.5), QPointF(5.5, 12.5),
                       QPointF(11.5, 8)]
            p.drawPolygon(QPolygonF(pts))
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    return icon


def style_nav(b: QToolButton) -> None:
    """Colour a ◀ ▶ + button for the light or dark theme."""
    from . import theme
    kind = b.property("nav_kind")
    b.setIcon(_glyph(kind, theme.c("text") if kind == "plus"
                     else theme.c("dim")))
    b.setStyleSheet("QToolButton{border:none;border-radius:4px;}"
                    f"QToolButton:hover{{background:{theme.c('hover')};}}")


def nav_button(kind: str, tip: str) -> QToolButton:
    b = QToolButton()
    b.setProperty("nav_kind", kind)
    b.setIconSize(QSize(14, 14) if kind != "plus" else QSize(16, 16))
    b.setToolTip(tip)
    b.setAutoRaise(True)
    b.setFocusPolicy(Qt.NoFocus)
    b.setFixedSize(26 if kind != "plus" else 30, 26)
    style_nav(b)
    return b


class PlusFollower(QObject):
    """Keeps the "+" button just after the last tab, as in Excel."""

    def __init__(self, tabs, button):
        super().__init__(tabs)
        self.tabs = tabs
        self.button = button
        button.setParent(tabs)
        tabs.tabBar().installEventFilter(self)
        tabs.installEventFilter(self)
        button.show()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Paint, QEvent.Resize, QEvent.Move,
                         QEvent.Show, QEvent.LayoutRequest):
            self.place()
        return False

    def place(self):
        try:
            bar = self.tabs.tabBar()
        except RuntimeError:
            return
        n = bar.count()
        g = bar.geometry()
        # After the last tab that is shown: a hidden tab has an empty
        # rect, which would put "+" over the first tab's name.
        rects = [bar.tabRect(i) for i in range(n)]
        right = max((r.right() for r in rects if not r.isEmpty()),
                    default=0)
        x = g.x() + min(right, g.width()) + 6
        x = min(x, self.tabs.width() - self.button.width() - 2)
        y = g.y() + (g.height() - self.button.height()) // 2
        target = QRect(x, y, self.button.width(), self.button.height())
        if self.button.geometry() != target:
            self.button.setGeometry(target)
        self.button.raise_()
