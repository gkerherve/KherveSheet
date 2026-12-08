"""Excel's three workbook views and the right end of its status bar.

* Normal — the plain grid.
* Page Layout — the grid cut into sheets of paper: grey gutters where
  one printed page ends and the next begins, and "Page n of m" in the
  status bar.
* Page Break Preview — what will print, on white, with everything
  else greyed out, blue lines where the pages break and a large
  "Page n" across each page.

The pages come from the same arithmetic the printer uses
(``printing.SheetRenderer``): paper, orientation, margins, scale and
fit-to-page from Page Layout ▸ Page Setup, the print area or else the
used range, the on-screen column widths and row heights.

The status bar carries the three view buttons and Excel's zoom slider
(a thin track, a round knob, a mark at 100 %), with − and + either side
and the percentage, which opens the Zoom dialog when clicked.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup, QHBoxLayout, QLabel, QSlider,
    QToolButton, QWidget,
)

NORMAL, PAGE_LAYOUT, PAGE_BREAK = "normal", "page_layout", "page_break"
MODES = (NORMAL, PAGE_LAYOUT, PAGE_BREAK)
TITLES = {NORMAL: "Normal", PAGE_LAYOUT: "Page Layout",
          PAGE_BREAK: "Page Break Preview"}
GREY = QColor("#605e5c")


def _grey() -> QColor:
    """Icon grey: Excel's dark grey, or a light grey on the dark theme."""
    from . import theme
    return QColor("#c8c8c8") if theme.is_dark() else GREY
BLUE = QColor("#2b58d6")
_MM = 96.0 / 25.4


# ── icons ───────────────────────────────────────────────────────────

def _icon(draw, size: int = 16) -> QIcon:
    icon = QIcon()
    for scale in (1, 2, 3):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size * scale / 16.0, size * scale / 16.0)
        draw(p)
        p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    return icon


def _pen(w=1.0, color=None, style=Qt.SolidLine):
    pen = QPen(color if color is not None else _grey(), w, style)
    pen.setJoinStyle(Qt.MiterJoin)
    return pen


def normal_icon(size: int = 16) -> QIcon:
    """Excel's Normal view: a 3 × 3 block of cells."""
    def draw(p):
        p.setPen(Qt.NoPen)
        p.setBrush(_grey())
        for i in range(3):
            for j in range(3):
                p.drawRect(QRectF(1.5 + i * 4.5, 2 + j * 4, 3.8, 3.3))
    return _icon(draw, size)


def page_layout_icon(size: int = 16) -> QIcon:
    """A page with a ruler across the top."""
    def draw(p):
        p.setPen(_pen(1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(3.5, 3.5, 10, 11))
        p.drawLine(QPointF(1, 1.5), QPointF(15, 1.5))
        for x in (3.5, 6, 8.5, 11, 13.5):
            p.drawLine(QPointF(x, 0.5), QPointF(x, 2.5))
        p.setPen(_pen(0.9))
        for y in (7, 9.2, 11.4):
            p.drawLine(QPointF(5.5, y), QPointF(11.5, y))
    return _icon(draw, size)


def page_break_icon(size: int = 16) -> QIcon:
    """Two pages split by a dashed page break."""
    def draw(p):
        p.setPen(_pen(1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPointF(2.5, 6), QPointF(2.5, 0.5),
                       QPointF(13.5, 0.5), QPointF(13.5, 6))
        p.drawPolyline(QPointF(2.5, 10), QPointF(2.5, 15.5),
                       QPointF(13.5, 15.5), QPointF(13.5, 10))
        p.setPen(_pen(1.2, None, Qt.DashLine))
        p.drawLine(QPointF(0.5, 8), QPointF(15.5, 8))
    return _icon(draw, size)


ICONS = {NORMAL: normal_icon, PAGE_LAYOUT: page_layout_icon,
         PAGE_BREAK: page_break_icon}


# ── page arithmetic ─────────────────────────────────────────────────

def page_geometry(state: dict, show_head: bool) -> tuple:
    """(data width, data height) of one printed page, in screen pixels
    of the grid as drawn, matching ``SheetRenderer.render``."""
    from .printing import DEFAULT_MARGINS_MM, PAPER_SIZES, SheetRenderer
    paper = state.get("paper_mm") or PAPER_SIZES.get(
        state.get("paper_key") or "A4", (210, 297))
    w_mm, h_mm = paper
    if state.get("orientation") == "landscape":
        w_mm, h_mm = h_mm, w_mm
    m = dict(DEFAULT_MARGINS_MM)
    m.update(state.get("margins") or {})
    avail_w = (w_mm - m["left"] - m["right"]) * _MM
    avail_h = (h_mm - m["top"] - m["bottom"]) * _MM
    pct = max(10.0, float(state.get("scale_percent") or 100)) / 100.0
    avail_w /= pct
    avail_h = avail_h / pct - SheetRenderer.FOOTER_HEIGHT
    rh_w = SheetRenderer.ROW_HDR_WIDTH if show_head else 0
    ch_h = SheetRenderer.HEADER_HEIGHT if show_head else 0
    return max(avail_w - rh_w, 20.0), max(avail_h - ch_h, 20.0)


def breaks(sizes, avail, start=0) -> list:
    """Index of the first row/column of every page."""
    from .printing import SheetRenderer
    return [pg[0][0] for pg in SheetRenderer._paginate(sizes, avail, start)]


class PageOverlay(QWidget):
    """Drawn over the grid's viewport; lets every click through."""

    def __init__(self, sheet, win):
        super().__init__(sheet.table.viewport())
        self.sheet = sheet
        self.win = win
        self.mode = NORMAL
        self._used = None
        self._cache_key = None
        self._layout = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        t = sheet.table
        t.viewport().installEventFilter(self)
        for sb in (t.horizontalScrollBar(), t.verticalScrollBar()):
            # Scrolling moves the viewport's children with the cells;
            # the overlay must stay over the view or it scrolls away
            # with page 1 and nothing after it is drawn.
            sb.valueChanged.connect(self._pin)
            sb.valueChanged.connect(self.update)
            sb.valueChanged.connect(lambda *_: self.mode == PAGE_LAYOUT
                                    and _report_pages(self.win))
        for hd in (t.horizontalHeader(), t.verticalHeader()):
            hd.sectionResized.connect(self._dirty)
        self._scan = QTimer(self)
        self._scan.setSingleShot(True)
        self._scan.setInterval(400)
        self._scan.timeout.connect(self._rescan)
        t.itemChanged.connect(lambda *_: self.mode != NORMAL
                              and self._scan.start())
        self.hide()

    # state
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == NORMAL:
            self.hide()
            return
        self._rescan()
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def _pin(self, *_):
        vp = self.parentWidget()
        if vp is not None and self.geometry() != vp.rect():
            self.setGeometry(vp.rect())

    def _dirty(self, *_):
        self._cache_key = None
        self.update()

    def _rescan(self):
        from .excel_shortcuts import last_used
        try:
            self._used = last_used(self.sheet)
        except RuntimeError:
            return
        self._dirty()
        _report_pages(self.win)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and self.mode != NORMAL:
            self.setGeometry(obj.rect())
        return False

    def layout_pages(self):
        """(col starts, col end, row starts, row end) or None."""
        t = self.sheet.table
        state = dict(getattr(self.win, "_page_setup_state", None) or {})
        show_head = t.horizontalHeader().isVisible()
        pa = getattr(self.sheet, "_print_area", None)
        if self.mode == PAGE_BREAK:
            if pa is not None:
                r0, r1, c0, c1 = pa
            else:
                lr, lc = self._used or (0, 0)
                r0, r1, c0, c1 = 0, lr, 0, lc
        else:
            r0, r1, c0, c1 = 0, t.rowCount() - 1, 0, t.columnCount() - 1
        key = (self.mode, repr(sorted(state.items())), show_head,
               (r0, r1, c0, c1), t.rowCount(), t.columnCount())
        if key == self._cache_key:
            return self._layout
        if r1 < r0 or c1 < c0:
            self._layout = None
        else:
            dw, dh = page_geometry(state, show_head)
            col_ws = [max(t.columnWidth(c), 1) for c in range(c0, c1 + 1)]
            row_hs = [max(t.rowHeight(r), 1) for r in range(r0, r1 + 1)]
            from .printing import fit_mode
            fit = fit_mode(state)
            if fit:
                tw, th = sum(col_ws), sum(row_hs)
                s = 1.0
                if fit in ("cols", "sheet") and tw:
                    s = min(s, dw / tw)
                if fit in ("rows", "sheet") and th:
                    s = min(s, dh / th)
                cols = [c0] if fit in ("cols", "sheet") else \
                    breaks(col_ws, dw / s, c0)
                rows = [r0] if fit in ("rows", "sheet") else \
                    breaks(row_hs, dh / s, r0)
            else:
                cols = breaks(col_ws, dw, c0)
                rows = breaks(row_hs, dh, r0)
            self._layout = (cols, c1 + 1, rows, r1 + 1)
        self._cache_key = key
        return self._layout

    def page_count(self) -> int:
        """Pages that print: in Page Layout only those up to the last
        used cell, as Excel counts them."""
        lay = self.layout_pages()
        if not lay:
            return 0
        cols, _ce, rows, _re = lay
        if self.mode == PAGE_LAYOUT:
            lr, lc = self._used or (0, 0)
            return (sum(1 for c in cols if c <= lc)
                    * sum(1 for r in rows if r <= lr))
        return len(cols) * len(rows)

    def current_page(self) -> int:
        """The page at the top-left of the view, numbered down, then over."""
        lay = self.layout_pages()
        if not lay:
            return 1
        t = self.sheet.table
        cols, _ce, rows, _re = lay
        lr, _lc = self._used or (0, 0)
        n_rows = max(1, sum(1 for r in rows if r <= lr))
        c, r = max(0, t.columnAt(0)), max(0, t.rowAt(0))
        ci = sum(1 for x in cols if x <= c) - 1
        ri = sum(1 for y in rows if y <= r) - 1
        return ci * n_rows + ri + 1

    # drawing
    def _x(self, c):
        t = self.sheet.table
        if c >= t.columnCount():
            last = t.columnCount() - 1
            return t.columnViewportPosition(last) + t.columnWidth(last)
        return t.columnViewportPosition(c)

    def _y(self, r):
        t = self.sheet.table
        if r >= t.rowCount():
            last = t.rowCount() - 1
            return t.rowViewportPosition(last) + t.rowHeight(last)
        return t.rowViewportPosition(r)

    def paintEvent(self, _ev):
        lay = self.layout_pages()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        if lay is None:
            if self.mode == PAGE_BREAK:
                p.fillRect(self.rect(), QColor(190, 190, 190, 170))
            return
        cols, c_end, rows, r_end = lay
        xs = [self._x(c) for c in cols] + [self._x(c_end)]
        ys = [self._y(r) for r in rows] + [self._y(r_end)]
        if self.mode == PAGE_BREAK:
            self._paint_break(p, xs, ys, W, H)
        else:
            self._paint_layout(p, xs, ys, W, H)

    def _paint_break(self, p, xs, ys, W, H):
        area = QRectF(xs[0], ys[0], xs[-1] - xs[0], ys[-1] - ys[0])
        grey = QColor(190, 190, 190, 170)
        p.setPen(Qt.NoPen)
        p.setBrush(grey)
        for r in (QRectF(0, 0, W, area.top()),
                  QRectF(0, area.bottom(), W, H - area.bottom()),
                  QRectF(0, area.top(), area.left(), area.height()),
                  QRectF(area.right(), area.top(), W - area.right(),
                         area.height())):
            if r.width() > 0 and r.height() > 0:
                p.drawRect(r)
        # "Page n" on every page in view, numbered down, then over.
        f = QFont()
        f.setPixelSize(max(14, int(48 * getattr(self.sheet,
                                                "_zoom_factor", 1.0))))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(150, 150, 150, 120))
        n_rows = len(ys) - 1
        for i in range(len(xs) - 1):
            for j in range(n_rows):
                r = QRectF(xs[i], ys[j], xs[i + 1] - xs[i],
                           ys[j + 1] - ys[j])
                if r.right() < 0 or r.left() > W or r.bottom() < 0 \
                        or r.top() > H:
                    continue
                # Centred on the part in view, so it is always readable.
                p.drawText(r.intersected(QRectF(0, 0, W, H)),
                           Qt.AlignCenter, f"Page {i * n_rows + j + 1}")
        p.setBrush(Qt.NoBrush)
        p.setPen(_pen(1.6, BLUE, Qt.DashLine))
        for x in xs[1:-1]:
            if 0 <= x <= W:
                p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        for y in ys[1:-1]:
            if 0 <= y <= H:
                p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        p.setPen(_pen(3.0, BLUE))
        p.drawRect(area)

    def _paint_layout(self, p, xs, ys, W, H):
        gap = QColor("#d4d4d4")
        edge = QColor("#9e9e9e")
        p.setPen(Qt.NoPen)
        for x in xs[1:-1]:
            if -6 <= x <= W + 6:
                p.fillRect(QRectF(x - 3, 0, 6, H), gap)
                p.fillRect(QRectF(x - 3, 0, 0.8, H), edge)
                p.fillRect(QRectF(x + 2.2, 0, 0.8, H), edge)
        for y in ys[1:-1]:
            if -6 <= y <= H + 6:
                p.fillRect(QRectF(0, y - 3, W, 6), gap)
                p.fillRect(QRectF(0, y - 3, W, 0.8), edge)
                p.fillRect(QRectF(0, y + 2.2, W, 0.8), edge)


# ── switching ───────────────────────────────────────────────────────

def overlay(win, sheet=None):
    sheet = sheet or win._active_sheet()
    if sheet is None:
        return None
    ov = getattr(sheet, "_page_overlay", None)
    if ov is None:
        ov = sheet._page_overlay = PageOverlay(sheet, win)
    return ov


def set_view(win, mode: str) -> None:
    """Show the active sheet in *mode* (Excel keeps one view per sheet)."""
    if mode not in MODES:
        mode = NORMAL
    sheet = win._active_sheet()
    if sheet is not None:
        sheet._view_mode = mode
        ov = overlay(win, sheet)
        if ov is not None:
            ov.set_mode(mode)
    sync(win)
    win._status_msg(f"{TITLES[mode]} view", 2000)


def refresh(win) -> None:
    """Page setup changed: redraw the pages."""
    ov = getattr(win._active_sheet(), "_page_overlay", None)
    if ov is not None and ov.mode != NORMAL:
        ov._dirty()
        _report_pages(win)


def sync(win) -> None:
    """Make the buttons and menu ticks show the active sheet's view."""
    sheet = win._active_sheet()
    mode = getattr(sheet, "_view_mode", NORMAL) if sheet else NORMAL
    for m, act in _actions(win).items():
        if act is not None and act.isChecked() != (m == mode):
            act.setChecked(m == mode)
    for m, b in getattr(win, "_view_buttons", {}).items():
        b.setChecked(m == mode)
    _report_pages(win)


def _report_pages(win) -> None:
    lab = getattr(win, "_page_label", None)
    if lab is None:
        return
    sheet = win._active_sheet()
    ov = getattr(sheet, "_page_overlay", None)
    if ov is None or ov.mode == NORMAL:
        lab.hide()
        return
    n = ov.page_count()
    lab.setText(f"Page {min(ov.current_page(), max(n, 1))} of {n}"
                if ov.mode == PAGE_LAYOUT
                else f"{n} page{'s' if n != 1 else ''}")
    lab.show()


def _actions(win) -> dict:
    return {NORMAL: getattr(win, "_view_normal_act", None),
            PAGE_LAYOUT: getattr(win, "_view_pagelayout_act", None),
            PAGE_BREAK: getattr(win, "_view_pagebreak_act", None)}


# ── the status bar's right end ──────────────────────────────────────

class ZoomSlider(QSlider):
    """Excel's slider: a thin grey track, a mark at 100 %, a round knob;
    clicking the track jumps there, and it snaps to 100 % near the mark."""

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setFixedSize(150, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    # Like Excel, 100 % sits in the middle: the left half runs from the
    # minimum to 100 %, the right half from 100 % to the maximum.
    def _x_of(self, v) -> float:
        lo, hi = self.minimum(), self.maximum()
        if v <= 100:
            f = 0.5 * (v - lo) / max(1, 100 - lo)
        else:
            f = 0.5 + 0.5 * (v - 100) / max(1, hi - 100)
        return 9 + (self.width() - 18) * f

    def _value_at(self, x) -> int:
        lo, hi = self.minimum(), self.maximum()
        f = max(0.0, min(1.0, (x - 9) / (self.width() - 18)))
        v = (lo + f / 0.5 * (100 - lo) if f <= 0.5
             else 100 + (f - 0.5) / 0.5 * (hi - 100))
        v = int(round(max(lo, min(hi, v))))
        return 100 if abs(v - 100) <= 4 else v

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.setValue(self._value_at(ev.x()))
            ev.accept()
        else:
            super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.LeftButton:
            self.setValue(self._value_at(ev.x()))
            ev.accept()

    def mouseReleaseEvent(self, ev):
        ev.accept()

    def wheelEvent(self, ev):
        step = 10 if ev.angleDelta().y() > 0 else -10
        self.setValue(max(self.minimum(),
                          min(self.maximum(), self.value() + step)))
        ev.accept()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cy = self.height() / 2.0
        p.setPen(Qt.NoPen)
        from . import theme
        dark = theme.is_dark()
        track = QColor("#8a8a8a" if dark else "#a19f9d")
        p.setBrush(track)
        p.drawRoundedRect(QRectF(9, cy - 1.25, self.width() - 18, 2.5),
                          1.25, 1.25)
        mid = self._x_of(100)
        p.setPen(QPen(track, 1.2))
        p.drawLine(QPointF(mid, cy - 5), QPointF(mid, cy + 5))
        x = self._x_of(self.value())
        p.setPen(QPen(QColor("#8a8886"), 1))
        p.setBrush(QColor("#d9d9d9" if dark else "#ffffff"))
        p.drawEllipse(QPointF(x, cy), 7.5, 7.5)


def _flat(text: str, tip: str) -> QToolButton:
    b = QToolButton()
    b.setText(text)
    b.setToolTip(tip)
    b.setAutoRaise(True)
    b.setFocusPolicy(Qt.NoFocus)
    b.setFixedSize(22, 22)
    b.setProperty("status_flat", True)
    return b


def build_status_right(win, sb) -> None:
    """Page count, the three view buttons, − slider + and the zoom %."""
    from .tooltips import tip_for
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(4, 0, 8, 0)
    h.setSpacing(2)

    win._page_label = QLabel("")
    win._page_label.hide()
    h.addWidget(win._page_label)

    win._view_buttons = {}
    group = QButtonGroup(w)
    group.setExclusive(True)
    for mode in MODES:
        b = QToolButton()
        b.setIcon(ICONS[mode]())
        b.setIconSize(QSize(16, 16))
        b.setCheckable(True)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setFixedSize(36, 24)
        b.setToolTip(tip_for(TITLES[mode]) or TITLES[mode])
        b.clicked.connect(lambda _=False, m=mode: set_view(win, m))
        group.addButton(b)
        win._view_buttons[mode] = b
        h.addWidget(b)
    win._view_buttons[NORMAL].setChecked(True)
    h.addSpacing(10)

    minus = _flat("−", "Zoom out (Ctrl+−)")
    minus.clicked.connect(win._zoom_out)
    win._zoom_slider = ZoomSlider()
    win._zoom_slider.setRange(10, 400)
    win._zoom_slider.setValue(100)
    win._zoom_slider.setToolTip("Zoom: drag, click or scroll; it snaps "
                                "to 100% at the centre mark")
    win._zoom_slider.valueChanged.connect(win._apply_zoom)
    plus = _flat("+", "Zoom in (Ctrl+=)")
    plus.clicked.connect(win._zoom_in)
    win._zoom_label = QToolButton()
    win._zoom_label.setText("100%")
    win._zoom_label.setAutoRaise(True)
    win._zoom_label.setFocusPolicy(Qt.NoFocus)
    win._zoom_label.setFixedWidth(48)
    win._zoom_label.setToolTip("Zoom level: click to choose a "
                               "magnification")
    from .ribbon_more import _zoom_dialog
    win._zoom_label.clicked.connect(lambda: _zoom_dialog(win))
    for x in (minus, win._zoom_slider, plus, win._zoom_label):
        h.addWidget(x)
    win._zoom_flat = (minus, plus)
    # Light / dark switch, at the very right as in Excel's status bar.
    from .theme import ThemeSwitch
    h.addSpacing(8)
    win._theme_switch = ThemeSwitch(win)
    h.addWidget(win._theme_switch)
    sb.addPermanentWidget(w)
    restyle(win)


def restyle(win) -> None:
    """Status-bar buttons in the light or dark theme's colours."""
    from . import theme
    text, hover, checked = theme.c("text"), theme.c("hover"), \
        theme.c("checked")
    if getattr(win, "_page_label", None) is None:
        return
    win._page_label.setStyleSheet(f"color:{text}; padding: 0 10px;")
    for mode, b in win._view_buttons.items():
        b.setIcon(ICONS[mode]())
        b.setStyleSheet("QToolButton{border:none;border-radius:4px;}"
                        f"QToolButton:hover{{background:{hover};}}"
                        f"QToolButton:checked{{background:{checked};}}")
    for b in getattr(win, "_zoom_flat", ()):
        b.setStyleSheet("QToolButton{border:none;border-radius:4px;"
                        f"color:{text};font-size:15px;}}"
                        f"QToolButton:hover{{background:{hover};}}")
    win._zoom_label.setStyleSheet(f"QToolButton{{border:none;color:{text};"
                                  "border-radius:4px;}"
                                  f"QToolButton:hover{{background:{hover};}}")
    win._zoom_slider.update()
