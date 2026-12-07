"""Light and dark: the window chrome's colours, and the status-bar switch
that flips between them.

The dark theme darkens the chrome (title bar, ribbon, sheet tabs,
status bar, headers) and the cells too: empty cells turn dark grey and
their text light.  A cell's own fill is kept, and text that would vanish
against its background (black on dark, light on a pale fill) is drawn in
a readable colour instead (``readable``). The palette and stylesheet come from
`app.THEMES`; this module holds the colours the custom-painted parts
(sheet tabs, title bar, status-bar buttons) read, and tells each of them
to repaint when the theme changes.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, QSettings, QSize, Qt
from PyQt5.QtGui import (
    QColor, QIcon, QIconEngine, QImage, QPainter, QPainterPath, QPen,
    QPixmap,
)
from PyQt5.QtWidgets import QAbstractButton, QApplication

LIGHT_NAME = "Excel"
DARK_NAME = "Excel Dark"

LIGHT = {
    "title": "#217346",       # title bar
    "bar": "#f3f3f3",         # sheet-tab strip, status bar
    "line": "#d1d1d1",
    "text": "#444444",
    "dim": "#7a7a7a",
    "hover": "#e1e1e1",
    "checked": "#dcdcdc",
    "tab": "#ffffff",         # the open sheet's tab
    "tab_hover": "#e6e6e6",
    "accent": "#217346",      # green text and marks on the chrome
    "field": "#ffffff",       # name box
    "field_line": "#c6c6c6",
    "fx_hover": "#e1efe6",
    "grip": "#c8c8c8",
    "cell": "#ffffff",        # an empty cell
    "cell_text": "#000000",
    "cell_grid": "#e1e1e1",
    "edit_sel": "#b4d5c3",    # selected text in the in-cell editor
}
DARK = {
    "title": "#1f1f1f",
    "bar": "#262626",
    "line": "#3f3f3f",
    "text": "#d4d4d4",
    "dim": "#9b9b9b",
    "hover": "#3a3a3a",
    "checked": "#474747",
    "tab": "#3a3a3a",
    "tab_hover": "#333333",
    "accent": "#5cc28a",
    "field": "#1f1f1f",
    "field_line": "#4a4a4a",
    "fx_hover": "#2f4a3a",
    "grip": "#4a4a4a",
    "cell": "#1e1e1e",
    "cell_text": "#e3e3e3",
    "cell_grid": "#3a3a3a",
    "edit_sel": "#2e5940",
}


def is_dark() -> bool:
    from PyQt5.QtGui import QPalette
    app = QApplication.instance()
    if app is None:
        return False
    return app.palette().color(QPalette.Window).lightness() < 128


def c(key: str) -> str:
    return (DARK if is_dark() else LIGHT)[key]


def qc(key: str) -> QColor:
    return QColor(c(key))


def _lum(col: QColor) -> float:
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return (0.2126 * ch(col.red()) + 0.7152 * ch(col.green())
            + 0.0722 * ch(col.blue()))


def readable(fg: QColor, bg: QColor) -> QColor:
    """*fg*, or black / the theme's light cell text when *fg* would
    hardly show on *bg* (contrast under 2:1, e.g. black on a dark cell
    or light text on a yellow fill)."""
    lf, lb = _lum(fg), _lum(bg)
    if (max(lf, lb) + 0.05) / (min(lf, lb) + 0.05) >= 2.0:
        return fg
    return QColor("#000000") if lb > 0.18 else QColor(DARK["cell_text"])


def selection_tint() -> QColor:
    """Excel's grey wash over selected cells (lighter on dark cells)."""
    return QColor(255, 255, 255, 30) if is_dark() else QColor(0, 0, 0, 24)


def current_name() -> str:
    return DARK_NAME if is_dark() else LIGHT_NAME


def set_dark(win, on: bool) -> None:
    win._apply_theme(DARK_NAME if on else LIGHT_NAME)


def restyle(win) -> None:
    """Repaint every custom-coloured part of the window for the theme."""
    from . import page_views
    page_views.restyle(win)
    rb = getattr(win, "_recent_bar", None)
    if rb is not None:
        rb.refresh()
    tb = getattr(win, "_title_bar", None)
    if tb is not None and hasattr(tb, "restyle"):
        tb.restyle()
    wb = getattr(win, "_workbook", None)
    if wb is not None:
        for s in wb.all_sheets():
            if hasattr(s, "restyle_formula_bar"):
                s.restyle_formula_bar()
            s.table.viewport().update()
        wb.apply_accent()
    rbn = getattr(win, "_ribbon", None)
    if rbn is not None:
        # Chart Design, Format and Layout keep their green tab text,
        # lighter on the dark theme.
        tabs = list(getattr(win, "_chart_tabs", ()) or ())
        if getattr(win, "_layout_ribbon", None) is not None:
            tabs.append(win._layout_ribbon)
        if getattr(win, "_data_ribbon", None) is not None:
            tabs.append(win._data_ribbon)
        for t in tabs:
            rbn.tabBar().setTabTextColor(rbn.indexOf(t), qc("accent"))
        for b in rbn.findChildren(QAbstractButton):
            b.update()
    sw = getattr(win, "_theme_switch", None)
    if sw is not None:
        sw.blockSignals(True)
        sw.setChecked(is_dark())
        sw.blockSignals(False)
        sw.update()


class ThemeSwitch(QAbstractButton):
    """A sun / moon switch for the right end of the status bar."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setCheckable(True)
        self.setChecked(is_dark())
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(46, 22)
        self._tip()
        self.toggled.connect(self._flip)

    def _tip(self) -> None:
        self.setToolTip("Dark theme: on. Click for the light theme."
                        if self.isChecked() else
                        "Dark theme: off. Click for the dark theme.")

    def _flip(self, on: bool) -> None:
        self._tip()
        set_dark(self.win, on)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        rad = r.height() / 2
        track = QColor("#3a9b68") if on else QColor("#c8c8c8")
        if self.underMouse():
            track = track.lighter(110)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, rad, rad)
        d = r.height() - 4
        x = r.right() - d - 2 if on else r.left() + 2
        knob = QRectF(x, r.top() + 2, d, d)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(knob)
        centre = knob.center()
        if on:                       # a crescent moon on the knob
            moon = QPainterPath()
            moon.addEllipse(centre, d * 0.30, d * 0.30)
            bite = QPainterPath()
            bite.addEllipse(centre + QPointF(d * 0.14, -d * 0.12),
                            d * 0.26, d * 0.26)
            p.setBrush(QColor("#3a9b68"))
            p.drawPath(moon.subtracted(bite))
        else:                        # a small sun
            p.setBrush(QColor("#e0a100"))
            p.drawEllipse(centre, d * 0.18, d * 0.18)
            p.setPen(QPen(QColor("#e0a100"), 1.1, Qt.SolidLine, Qt.RoundCap))
            import math
            for k in range(8):
                a = k * math.pi / 4
                p.drawLine(centre + QPointF(math.cos(a), math.sin(a))
                           * d * 0.27,
                           centre + QPointF(math.cos(a), math.sin(a))
                           * d * 0.38)

    def enterEvent(self, ev):
        self.update()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.update()
        super().leaveEvent(ev)


def saved_is_dark() -> bool:
    return QSettings("KherveSheet", "KherveSheet").value(
        "theme", LIGHT_NAME) == DARK_NAME


# ── icons that follow the theme ─────────────────────────────────────

def _exact_pixmap(icon: QIcon, size: QSize, mode, state) -> QPixmap:
    """*size* device pixels of *icon*, as an icon engine must return.

    With AA_UseHighDpiPixmaps, QIcon.pixmap(size) multiplies the size by
    the application's ratio, which is that of its sharpest screen. On a
    plain monitor beside a Retina one the window asked this engine for
    32 pixels, got 64, and drew them as 64 points: every ribbon icon
    doubled in size the moment the window reached the second screen."""
    app = QApplication.instance()
    ratio = max(1.0, float(app.devicePixelRatio())) if app else 1.0
    ask = QSize(max(1, round(size.width() / ratio)),
                max(1, round(size.height() / ratio)))
    pm = icon.pixmap(ask, mode, state)
    if not pm.isNull() and (pm.width() > size.width()
                            or pm.height() > size.height()):
        pm = pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(1.0)
    return pm


class _DarkAware(QIconEngine):
    """Paints the wrapped icon as is on the light theme; on the dark one,
    greys are flipped (dark strokes light, white paper dark) and colours
    are kept, as Excel's dark ribbon does."""

    def __init__(self, icon: QIcon):
        super().__init__()
        self._icon = QIcon(icon)
        self._cache: dict = {}

    def clone(self):
        return _DarkAware(self._icon)

    def pixmap(self, size, mode, state):
        pm = _exact_pixmap(self._icon, size, mode, state)
        if not is_dark() or pm.isNull():
            return pm
        key = (self._icon.cacheKey(), size.width(), size.height(),
               int(mode), int(state))
        out = self._cache.get(key)
        if out is None:
            out = _flip_greys(pm)
            self._cache[key] = out
        return out

    def paint(self, painter, rect, mode, state):
        dpr = painter.device().devicePixelRatioF() if painter.device() \
            else 1.0
        pm = self.pixmap(rect.size() * dpr, mode, state)
        painter.drawPixmap(rect, pm)

    def actualSize(self, size, mode, state):
        return self._icon.actualSize(size, mode, state)

    def availableSizes(self, mode=QIcon.Normal, state=QIcon.Off):
        return self._icon.availableSizes(mode, state)


def _flip_greys(pm: QPixmap) -> QPixmap:
    import numpy as np
    img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    ptr = img.bits()
    ptr.setsize(h * img.bytesPerLine())
    a = np.frombuffer(ptr, np.uint8).reshape(h, img.bytesPerLine())
    px = a[:, :w * 4].reshape(h, w, 4).astype(np.float32)  # B G R A
    rgb = px[..., :3]
    hi = rgb.max(axis=2)
    lo = rgb.min(axis=2)
    grey = (hi - lo) <= np.maximum(hi * 0.2, 12)
    flipped = 235.0 - rgb * (175.0 / 255.0)
    rgb[grey] = flipped[grey]
    px[..., :3] = rgb
    out = QImage(px.clip(0, 255).astype(np.uint8).tobytes(), w, h,
                 w * 4, QImage.Format_ARGB32).copy()
    res = QPixmap.fromImage(out)
    res.setDevicePixelRatio(pm.devicePixelRatio())
    return res


_engines: list = []


def dark_aware(icon: QIcon) -> QIcon:
    if icon is None or icon.isNull():
        return icon
    eng = _DarkAware(icon)
    _engines.append(eng)
    return QIcon(eng)


def follow_theme(root) -> None:
    """Make the icons of every tool button under `root` follow the
    theme (once per action)."""
    from PyQt5.QtWidgets import QToolButton
    for b in root.findChildren(QToolButton):
        act = b.defaultAction()
        target = act if act is not None else b
        if target.property("dark_aware"):
            continue
        icon = target.icon()
        if icon.isNull():
            continue
        target.setIcon(dark_aware(icon))
        target.setProperty("dark_aware", True)
