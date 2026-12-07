"""Drawn icons for every chart kind, in the look of kTeX's ribbon: thin
grey axes, one or two soft colours for the data, painted on a 32-unit
grid at 1×, 2× and 3× so they stay sharp on a Retina screen.

`icon(kind)` gives the icon of a kind from `core.chart_kinds`, or None
for a kind drawn elsewhere (Line, Bar, Pie… in icons.py).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QIcon, QPainterPath, QPen, QPolygonF

from .excel_icons import (
    BLUE, BLUE_L, GREEN, GREY, ORANGE, PURPLE, RED, _make,
)

ORANGE_L = QColor("#fbe3c2")
PURPLE_L = QColor("#ead7f3")
#: A short viridis ramp for the colour-mapped kinds.
VIRIDIS = [QColor(c) for c in ("#440154", "#3b528b", "#21918c",
                               "#5ec962", "#fde725")]

# The data area inside the L-shaped axes.
X0, Y0, X1, Y1 = 5.5, 4.5, 28.5, 27.0


def _pen(color=GREY, w=1.3, cap=Qt.RoundCap):
    pen = QPen(color, w)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _axes(p, color=GREY):
    p.setPen(_pen(color, 1.2, Qt.SquareCap))
    p.drawLine(QPointF(X0, Y0), QPointF(X0, Y1))
    p.drawLine(QPointF(X0, Y1), QPointF(X1, Y1))


def _pt(u, v):
    """A point in the data area from fractions (0..1, bottom-up)."""
    return QPointF(X0 + 1.5 + (X1 - X0 - 2.5) * u,
                   Y1 - 1.5 - (Y1 - Y0 - 2.5) * v)


def _line(p, uv, color=ORANGE, w=1.8):
    p.setPen(_pen(color, w))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([_pt(u, v) for u, v in uv]))


def _area(p, uv, line, fill, base=0.0):
    pts = [_pt(uv[0][0], base)] + [_pt(u, v) for u, v in uv] + \
        [_pt(uv[-1][0], base)]
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawPolygon(QPolygonF(pts))
    _line(p, uv, line, 1.6)


def _dot(p, c, r, color, edge=None):
    p.setPen(_pen(edge, 0.9) if edge is not None else Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(c, r, r)


def _box(p, x, y, w, h, fill, edge=None):
    p.setPen(_pen(edge, 0.9) if edge is not None else Qt.NoPen)
    p.setBrush(fill)
    p.drawRect(QRectF(x, y, w, h))


def _curve(f, n=24, a=0.0, b=1.0):
    return [(a + (b - a) * i / (n - 1), f(a + (b - a) * i / (n - 1)))
            for i in range(n)]


def _bell(u, mu=0.5, s=0.16):
    return math.exp(-0.5 * ((u - mu) / s) ** 2)


def _ticks(p, xs=(), ys=()):
    """Short tick marks on the axes (log axes crowd them)."""
    p.setPen(_pen(GREY, 1.0, Qt.FlatCap))
    for x in xs:
        p.drawLine(QPointF(x, Y1), QPointF(x, Y1 + 2.5))
    for y in ys:
        p.drawLine(QPointF(X0 - 2.5, y), QPointF(X0, y))


def _log_steps(a, b):
    """Tick positions of two log decades between a and b."""
    out = []
    for d in range(2):
        for k in (1, 2, 3, 5, 7):
            f = (d + math.log10(k)) / 2
            out.append(a + (b - a) * f)
    return out


# ── Line & Area ──────────────────────────────────────────────────────
def _d_area(p):
    _axes(p)
    _area(p, [(0, .25), (.25, .6), (.5, .4), (.75, .8), (1, .55)],
          BLUE, BLUE_L)


def _d_stacked_area(p):
    _axes(p)
    lo = [(0, .25), (.25, .35), (.5, .3), (.75, .45), (1, .4)]
    hi = [(0, .5), (.25, .75), (.5, .6), (.75, .9), (1, .8)]
    pts = [_pt(u, v) for u, v in hi] + [_pt(u, v) for u, v in lo[::-1]]
    p.setPen(Qt.NoPen)
    p.setBrush(ORANGE_L)
    p.drawPolygon(QPolygonF(pts))
    _line(p, hi, ORANGE, 1.5)
    _area(p, lo, BLUE, BLUE_L)


def _d_smooth(p):
    _axes(p)
    path = QPainterPath(_pt(0, .2))
    path.cubicTo(_pt(.3, 1.0), _pt(.45, -.1), _pt(.7, .55))
    path.cubicTo(_pt(.82, .8), _pt(.9, .85), _pt(1, .8))
    p.setPen(_pen(ORANGE, 1.9))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def _d_stairs(p):
    _axes(p)
    v = [.2, .45, .35, .7, .6, .9]
    uv = []
    for i, y in enumerate(v):
        uv += [(i / len(v), y), ((i + 1) / len(v), y)]
    _line(p, uv, ORANGE, 1.7)


def _d_loglog(p):
    _axes(p)
    _ticks(p, xs=_log_steps(X0 + 1, X1), ys=_log_steps(Y1 - 1, Y0))
    _line(p, [(0, .05), (1, .95)], BLUE, 1.9)


def _d_semilogx(p):
    _axes(p)
    _ticks(p, xs=_log_steps(X0 + 1, X1))
    _line(p, _curve(lambda u: .1 + .8 * u ** 2.2), BLUE, 1.9)


def _d_semilogy(p):
    _axes(p)
    _ticks(p, ys=_log_steps(Y1 - 1, Y0))
    _line(p, _curve(lambda u: .9 - .75 * u ** 0.5), BLUE, 1.9)


# ── Bar & Column ─────────────────────────────────────────────────────
def _d_hbar(p):
    _axes(p)
    for i, (w, c) in enumerate(((.55, BLUE), (.9, ORANGE), (.4, GREEN),
                                (.7, PURPLE))):
        y = Y0 + 2 + i * 5.4
        _box(p, X0 + .6, y, (X1 - X0 - 1.5) * w, 3.8, c)


def _d_lollipop(p):
    _axes(p)
    for i, v in enumerate((.45, .8, .3, .65, .95)):
        x = X0 + 3.5 + i * 4.6
        top = _pt(0, v).y()
        p.setPen(_pen(GREY, 1.2))
        p.drawLine(QPointF(x, Y1), QPointF(x, top))
        _dot(p, QPointF(x, top), 2.1, ORANGE)


def _d_waterfall(p):
    _axes(p)
    steps = [(0, .45, BLUE), (.45, .75, GREEN), (.75, .55, RED),
             (.55, .85, GREEN), (0, .85, BLUE)]
    for i, (a, b, c) in enumerate(steps):
        x = X0 + 1.6 + i * 4.5
        ya, yb = _pt(0, a).y(), _pt(0, b).y()
        _box(p, x, min(ya, yb), 3.6, abs(ya - yb), c)
    p.setPen(QPen(GREY, 0.8, Qt.DashLine))
    for i, v in ((0, .45), (1, .75), (2, .55), (3, .85)):
        x = X0 + 1.6 + i * 4.5 + 3.6
        y = _pt(0, v).y()
        p.drawLine(QPointF(x, y), QPointF(x + .9, y))


def _d_pareto(p):
    _axes(p)
    vals = (.85, .55, .35, .22, .12)
    run, cum = 0, []
    for i, v in enumerate(vals):
        x = X0 + 1.6 + i * 4.5
        y = _pt(0, v * .75).y()
        _box(p, x, y, 3.6, Y1 - y, BLUE)
        run += v
        cum.append(((i + .5) / 5, .4 + .58 * run / sum(vals)))
    _line(p, cum, ORANGE, 1.5)
    for u, v in cum:
        _dot(p, _pt(u, v), 1.4, ORANGE)


# ── Scatter & Density ───────────────────────────────────────────────
def _d_bubble(p):
    _axes(p)
    for (u, v, r), c in zip(((.15, .25, 2.5), (.45, .55, 5), (.8, .3, 3.5),
                             (.75, .8, 4)), (BLUE, ORANGE, GREEN, PURPLE)):
        fill = QColor(c)
        fill.setAlpha(150)
        _dot(p, _pt(u, v), r, fill, c)


def _hexagon(c, r):
    return QPolygonF([QPointF(c.x() + r * math.cos(math.radians(30 + 60 * k)),
                              c.y() + r * math.sin(math.radians(30 + 60 * k)))
                      for k in range(6)])


def _d_hexbin(p):
    _axes(p)
    r = 3.1
    shades = [[0, 1, 1, 0], [1, 3, 4, 2], [0, 2, 4, 3], [0, 1, 2, 1]]
    for row in range(4):
        for col in range(4):
            s = shades[row][col]
            cx = X0 + 5 + col * r * 1.73 + (r * .87 if row % 2 else 0)
            cy = Y1 - 4 - row * r * 1.5
            c = QColor(BLUE)
            c.setAlpha(40 + 50 * s)
            p.setPen(_pen(QColor(255, 255, 255), .6))
            p.setBrush(c)
            p.drawPolygon(_hexagon(QPointF(cx, cy), r))


def _d_hist2d(p):
    _axes(p)
    shades = [[0, 1, 1, 0, 0], [1, 2, 3, 1, 0], [0, 3, 4, 3, 1],
              [0, 1, 3, 2, 1], [0, 0, 1, 1, 0]]
    s = 4.3
    for r in range(5):
        for c in range(5):
            col = QColor(BLUE)
            col.setAlpha(25 + 57 * shades[r][c])
            _box(p, X0 + 1.2 + c * s, Y0 + .6 + r * s, s - .5, s - .5, col)


# ── Statistics ───────────────────────────────────────────────────────
def _violin(p, x, cy, h, w, color, fill):
    path = QPainterPath(QPointF(x, cy - h / 2))
    path.cubicTo(QPointF(x + w * .2, cy - h * .2),
                 QPointF(x + w, cy + h * .05), QPointF(x, cy + h / 2))
    path.cubicTo(QPointF(x - w, cy + h * .05),
                 QPointF(x - w * .2, cy - h * .2), QPointF(x, cy - h / 2))
    p.setPen(_pen(color, 1.1))
    p.setBrush(fill)
    p.drawPath(path)
    p.setPen(_pen(color, 1.4))
    p.drawLine(QPointF(x - 1.6, cy + h * .08), QPointF(x + 1.6, cy + h * .08))


def _d_violin(p):
    _axes(p)
    _violin(p, 12, 15, 18, 6, PURPLE, PURPLE_L)
    _violin(p, 23, 14, 15, 5, BLUE, BLUE_L)


def _d_ecdf(p):
    _axes(p)
    xs = [0, .12, .2, .3, .38, .5, .58, .7, .85, 1]
    uv = []
    for i, u in enumerate(xs[:-1]):
        v = (i + 1) / (len(xs) - 1)
        uv += [(u, v - 1 / (len(xs) - 1)), (u, v)]
        uv.append((xs[i + 1], v))
    _line(p, uv, BLUE, 1.6)


def _d_cumhist(p):
    _axes(p)
    for i, v in enumerate((.12, .3, .55, .78, .92, 1.0)):
        x = X0 + 1.2 + i * 3.75
        y = _pt(0, v * .95).y()
        _box(p, x, y, 3.3, Y1 - y, BLUE_L, BLUE)


def _d_kde(p):
    _axes(p)
    f = (lambda u: .9 * (.75 * _bell(u, .38, .13) + .45 * _bell(u, .75, .1)))
    _area(p, _curve(f, 30), PURPLE, PURPLE_L)


def _d_qq(p):
    _axes(p)
    p.setPen(QPen(RED, 1.2, Qt.DashLine))
    p.drawLine(_pt(0, 0), _pt(1, 1))
    for u, v in ((.05, .15), (.2, .22), (.35, .33), (.5, .52), (.62, .6),
                 (.78, .8), (.95, .85)):
        _dot(p, _pt(u, v), 1.6, BLUE)


def _d_event(p):
    _axes(p)
    rows = ((BLUE, (.05, .2, .26, .5, .7, .92)),
            (ORANGE, (.12, .35, .45, .6, .82)),
            (GREEN, (.08, .3, .55, .62, .75, .97)))
    for i, (c, us) in enumerate(rows):
        y = Y0 + 4 + i * 7.5
        p.setPen(_pen(c, 1.6, Qt.FlatCap))
        for u in us:
            x = _pt(u, 0).x()
            p.drawLine(QPointF(x, y - 2.6), QPointF(x, y + 2.6))


# ── Signal ───────────────────────────────────────────────────────────
def _d_spectrogram(p):
    _axes(p)
    cols, rows = 7, 6
    w, h = (X1 - X0 - 1) / cols, (Y1 - Y0 - .5) / rows
    for c in range(cols):
        band = 2 + (c % 3 == 1) - (c > 4)
        for r in range(rows):
            k = max(0, 4 - abs(r - band) * 2 - (c % 2))
            _box(p, X0 + .8 + c * w, Y0 + r * h, w + .1, h + .1, VIRIDIS[k])


def _d_power(p):
    _axes(p)
    f = (lambda u: .15 + .75 * math.exp(-3 * u) + .45 * _bell(u, .35, .03)
         + .3 * _bell(u, .7, .03))
    _line(p, _curve(f, 40), BLUE, 1.5)


def _d_magnitude(p):
    _axes(p)
    p.setPen(_pen(BLUE, 1.6))
    for u, v in ((.12, .3), (.3, .85), (.48, .2), (.62, .55), (.85, .15)):
        p.drawLine(_pt(u, 0), _pt(u, v))
    _line(p, [(0, .04), (1, .04)], BLUE, 1.0)


def _d_phase(p):
    _axes(p)
    p.setPen(_pen(ORANGE, 1.6))
    for k in range(3):
        a = k / 3
        p.drawLine(_pt(a, .1), _pt(a + 1 / 3 - .02, .9))
    p.setPen(QPen(GREY, .7, Qt.DotLine))
    for k in (1, 2):
        p.drawLine(_pt(k / 3 - .02, .9), _pt(k / 3, .1))


def _d_autocorr(p):
    _axes(p)
    mid = (Y0 + Y1) / 2 + 2
    p.setPen(_pen(GREY, .9))
    p.drawLine(QPointF(X0, mid), QPointF(X1, mid))
    for i in range(8):
        v = math.exp(-i * .35) * math.cos(i * 1.1)
        x = X0 + 2.5 + i * 3.0
        p.setPen(_pen(BLUE if v >= 0 else RED, 1.6))
        p.drawLine(QPointF(x, mid), QPointF(x, mid - v * 12))


# ── Polar ────────────────────────────────────────────────────────────
C = QPointF(16, 16)


def _polar_grid(p):
    p.setPen(_pen(GREY, .9))
    p.setBrush(Qt.NoBrush)
    for r in (5, 9.5, 13.5):
        p.drawEllipse(C, r, r)
    p.setPen(_pen(QColor("#bdbdbd"), .7))
    for a in range(0, 180, 45):
        t = math.radians(a)
        d = QPointF(13.5 * math.cos(t), 13.5 * math.sin(t))
        p.drawLine(C - d, C + d)


def _polar(r, deg):
    t = math.radians(deg)
    return QPointF(C.x() + r * math.cos(t), C.y() - r * math.sin(t))


def _d_polar_line(p):
    _polar_grid(p)
    pts = [_polar(12.5 * abs(math.cos(2 * math.radians(a))) + .5, a)
           for a in range(0, 361, 8)]
    p.setPen(_pen(ORANGE, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF(pts))


def _d_polar_scatter(p):
    _polar_grid(p)
    for (r, a), c in zip(((6, 30), (11, 100), (9, 200), (12, 300), (4, 250),
                          (10, 15)), (BLUE, ORANGE, GREEN, PURPLE, RED,
                                      BLUE)):
        _dot(p, _polar(r, a), 1.7, c)


def _d_polar_bar(p):
    _polar_grid(p)
    for i, (r, c) in enumerate(((12, BLUE), (7, ORANGE), (10, GREEN),
                                (5, PURPLE), (13, BLUE), (8, ORANGE))):
        path = QPainterPath(C)
        rect = QRectF(C.x() - r, C.y() - r, 2 * r, 2 * r)
        path.arcTo(rect, i * 60 + 6, 48)
        path.closeSubpath()
        f = QColor(c)
        f.setAlpha(200)
        p.setPen(_pen(QColor(255, 255, 255), .6))
        p.setBrush(f)
        p.drawPath(path)


def _d_radar(p):
    n = 5
    p.setBrush(Qt.NoBrush)
    for r in (5, 9.5, 13.5):
        p.setPen(_pen(GREY if r == 13.5 else QColor("#bdbdbd"), .9))
        p.drawPolygon(QPolygonF([_polar(r, 90 + k * 360 / n)
                                 for k in range(n)]))
    data = QPolygonF([_polar(r, 90 + k * 360 / n)
                      for k, r in enumerate((12, 8, 11, 6, 9))])
    f = QColor(BLUE)
    f.setAlpha(90)
    p.setPen(_pen(BLUE, 1.5))
    p.setBrush(f)
    p.drawPolygon(data)


# ── 3-D ──────────────────────────────────────────────────────────────
def _iso(x, y, z):
    """A 3-D point (each 0..1) on a cabinet projection."""
    return QPointF(11 + 17 * x - 7 * y, 22 + 6 * y - 18 * z)


def _iso_axes(p):
    p.setPen(_pen(GREY, 1.1))
    o = _iso(0, 0, 0)
    for end in (_iso(1, 0, 0), _iso(0, 1, 0), _iso(0, 0, 1)):
        p.drawLine(o, end)


def _d_3d_line(p):
    _iso_axes(p)
    pts = [_iso(u, .9 - .8 * u, .45 + .32 * math.sin(2.6 * math.pi * u))
           for u in [.1 + i * .03 for i in range(31)]]
    p.setPen(_pen(ORANGE, 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF(pts))


def _d_3d_scatter(p):
    _iso_axes(p)
    for (x, y, z), c in zip(((.3, .2, .5), (.7, .5, .8), (.5, .8, .3),
                             (.9, .3, .4), (.2, .7, .9), (.6, .2, .15)),
                            (BLUE, ORANGE, GREEN, PURPLE, RED, BLUE)):
        _dot(p, _iso(x, y, z), 1.8, c)


def _iso_bar(p, x, y, h, c, w=.16):
    top = [_iso(x, y, h), _iso(x + w, y, h), _iso(x + w, y + w * 1.4, h),
           _iso(x, y + w * 1.4, h)]
    front = [_iso(x, y + w * 1.4, 0), _iso(x + w, y + w * 1.4, 0),
             _iso(x + w, y + w * 1.4, h), _iso(x, y + w * 1.4, h)]
    side = [_iso(x + w, y, 0), _iso(x + w, y + w * 1.4, 0),
            _iso(x + w, y + w * 1.4, h), _iso(x + w, y, h)]
    p.setPen(_pen(QColor(c).darker(130), .6))
    for face, k in ((side, 125), (front, 100), (top, 80)):
        p.setBrush(QColor(c).darker(k) if k > 100 else QColor(c).lighter(
            200 - k))
        p.drawPolygon(QPolygonF(face))


def _d_3d_bar(p):
    _iso_axes(p)
    for i, (h, c) in enumerate(((.55, BLUE), (.9, ORANGE), (.4, GREEN),
                                (.7, PURPLE))):
        _iso_bar(p, .08 + i * .23, .25, h, c)


def _d_3d_bars(p):
    _iso_axes(p)
    hs = ((.3, .6, .4), (.5, .95, .7), (.25, .45, .35))
    for j in range(3):
        for i in range(3):
            _iso_bar(p, .12 + i * .28, .05 + j * .3, hs[j][i], VIRIDIS[
                min(4, int(hs[j][i] * 5))], w=.15)


def _d_3d_wireframe(p):
    _iso_axes(p)
    n = 6

    def z(i, j):
        u, v = i / (n - 1), j / (n - 1)
        return .2 + .6 * math.exp(-((u - .5) ** 2 + (v - .5) ** 2) * 6)
    p.setPen(_pen(BLUE, 1.0))
    p.setBrush(Qt.NoBrush)
    for i in range(n):
        p.drawPolyline(QPolygonF([_iso(i / (n - 1), j / (n - 1), z(i, j))
                                  for j in range(n)]))
        p.drawPolyline(QPolygonF([_iso(j / (n - 1), i / (n - 1), z(j, i))
                                  for j in range(n)]))


def _d_3d_contour(p):
    _iso_axes(p)
    p.setBrush(Qt.NoBrush)
    for k, r in enumerate((.42, .3, .18)):
        pts = [_iso(.5 + r * math.cos(t), .5 + r * math.sin(t),
                    .15 + k * .25)
               for t in [i * math.pi / 12 for i in range(25)]]
        p.setPen(_pen(VIRIDIS[1 + k], 1.4))
        p.drawPolyline(QPolygonF(pts))


# ── Matrix ───────────────────────────────────────────────────────────
def _blob(cx, cy, rx, ry, wob=.12, n=40):
    return QPolygonF([QPointF(cx + rx * (1 + wob * math.sin(3 * t)) *
                              math.cos(t),
                              cy + ry * (1 + wob * math.cos(2 * t)) *
                              math.sin(t))
                      for t in [i * 2 * math.pi / n for i in range(n)]])


def _d_contour(p):
    _axes(p)
    p.setBrush(Qt.NoBrush)
    for k, (rx, ry) in enumerate(((10, 8.5), (7, 6), (4, 3.4))):
        p.setPen(_pen(VIRIDIS[1 + k], 1.4))
        p.drawPolygon(_blob(17.5, 15.5, rx, ry))


def _d_filled_contour(p):
    _axes(p)
    _box(p, X0 + .7, Y0, X1 - X0 - .7, Y1 - Y0 - .7, VIRIDIS[0])
    for k, (rx, ry) in enumerate(((11, 9.5), (8, 7), (5, 4.4), (2.4, 2))):
        p.setPen(Qt.NoPen)
        p.setBrush(VIRIDIS[1 + k])
        p.drawPolygon(_blob(17.5, 15.5, rx, ry))


def _d_pcolor(p):
    _axes(p)
    vals = [[0, 1, 2, 1, 0], [1, 2, 3, 2, 1], [2, 3, 4, 3, 2],
            [1, 2, 3, 3, 1], [0, 1, 2, 1, 1]]
    s = 4.4
    for r in range(5):
        for c in range(5):
            _box(p, X0 + 1 + c * s, Y0 + .3 + r * s, s + .05, s + .05,
                 VIRIDIS[vals[r][c]])


def _arrow(p, a, b, color, head=2.2, w=1.2):
    p.setPen(_pen(color, w))
    p.drawLine(a, b)
    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
    for s in (-1, 1):
        t = ang + math.pi - s * .5
        p.drawLine(b, QPointF(b.x() + head * math.cos(t),
                              b.y() + head * math.sin(t)))


def _d_quiver(p):
    _axes(p)
    for i in range(4):
        for j in range(4):
            cx, cy = X0 + 4 + i * 6, Y0 + 3 + j * 6
            dx, dy = (cy - 15.5) * .42, -(cx - 17.5) * .42
            _arrow(p, QPointF(cx - dx / 2, cy - dy / 2),
                   QPointF(cx + dx / 2 + .01, cy + dy / 2), BLUE,
                   head=1.9, w=1.1)


def _d_streamlines(p):
    _axes(p)
    for k, y in enumerate((9, 15.5, 22)):
        path = QPainterPath(QPointF(X0 + 1.5, y))
        path.cubicTo(QPointF(13, y - 7 + k), QPointF(19, y + 6 - k),
                     QPointF(X1 - 1, y - 2))
        p.setPen(_pen(VIRIDIS[1 + k], 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        a = path.pointAtPercent(.55)
        b = path.pointAtPercent(.62)
        _arrow(p, a, b, VIRIDIS[1 + k], head=2.4, w=1.4)


_DRAW = {
    "Area": _d_area, "Stacked Area": _d_stacked_area,
    "Smooth Line": _d_smooth, "Stairs": _d_stairs, "Log-Log": _d_loglog,
    "Semi-Log X": _d_semilogx, "Semi-Log Y": _d_semilogy,
    "Horizontal Bar": _d_hbar, "Lollipop": _d_lollipop,
    "Waterfall": _d_waterfall, "Pareto": _d_pareto, "Bubble": _d_bubble,
    "Hexbin": _d_hexbin, "2D Histogram": _d_hist2d, "Violin": _d_violin,
    "ECDF": _d_ecdf, "Cumulative Histogram": _d_cumhist,
    "Density (KDE)": _d_kde, "Q-Q Plot": _d_qq, "Event Plot": _d_event,
    "Spectrogram": _d_spectrogram, "Power Spectrum": _d_power,
    "Magnitude Spectrum": _d_magnitude, "Phase Spectrum": _d_phase,
    "Autocorrelation": _d_autocorr, "Polar Line": _d_polar_line,
    "Polar Scatter": _d_polar_scatter, "Polar Bar": _d_polar_bar,
    "Radar": _d_radar, "3D Line": _d_3d_line, "3D Scatter": _d_3d_scatter,
    "3D Bar": _d_3d_bar, "Contour": _d_contour,
    "Filled Contour": _d_filled_contour, "Pseudocolor": _d_pcolor,
    "Quiver (Gradient)": _d_quiver, "Streamlines": _d_streamlines,
    "3D Wireframe": _d_3d_wireframe, "3D Contour": _d_3d_contour,
    "3D Bars": _d_3d_bars,
}

_cache: dict = {}


def icon(kind: str) -> QIcon | None:
    """The drawn icon of a chart kind, or None if it has none here."""
    draw = _DRAW.get(kind)
    if draw is None:
        return None
    if kind not in _cache:
        _cache[kind] = _make(draw)
    return _cache[kind]


def template_icon() -> QIcon:
    """A chart on a page: insert a chart from a saved template."""
    def d(p):
        from .excel_icons import _page
        _page(p, 6, 3, 20, 26)
        p.setPen(_pen(GREY, 1.0, Qt.SquareCap))
        p.drawLine(QPointF(9.5, 10), QPointF(9.5, 24))
        p.drawLine(QPointF(9.5, 24), QPointF(23, 24))
        for i, (h, c) in enumerate(((6, BLUE), (10, ORANGE), (8, GREEN))):
            _box(p, 11.5 + i * 3.8, 24 - h, 2.8, h, c)
    return _make(d)
