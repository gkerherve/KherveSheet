"""Excel's chart tabs: Chart Design and Format appear at the end of the
ribbon, in green, while a chart is selected, and go when it is not.

Chart Design — Add Chart Element (axis titles, chart title, gridlines,
legend, trendline), Quick Layout, the chart styles, Change Colors,
Select / Refresh Data, Change Chart Type, templates.
Format — Format Selection and the chart's property dialogs, text /
arrow / line annotations, chart and plot area fill and outline, Bring
Forward / Send Backward, the chart's height and width, Export.

Every button is one undo step: the chart is saved (``to_dict``) before
and after, and Undo rebuilds it from the saved state.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import copy

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QColorDialog, QHBoxLayout, QInputDialog, QLabel, QMenu,
    QSpinBox, QUndoCommand, QWidget,
)

from .excel_icons import _make

GREEN = "#217346"
GREY = QColor("#5f5f5f")
BLUE = QColor("#4472c4")
ORANGE = QColor("#ed7d31")
PALETTES = {
    "Colorful": ["#4472c4", "#ed7d31", "#a5a5a5", "#ffc000", "#5b9bd5",
                 "#70ad47"],
    "Colorful 2": ["#ed7d31", "#ffc000", "#70ad47", "#4472c4", "#a5a5a5",
                   "#5b9bd5"],
    "Monochromatic Green": ["#217346", "#2e8b57", "#4caf72", "#7cc797",
                            "#a9dcb9", "#1a5c38"],
    "Monochromatic Blue": ["#1f4e79", "#2e75b6", "#5b9bd5", "#9dc3e6",
                           "#bdd7ee", "#203864"],
    "Grey": ["#404040", "#7f7f7f", "#a5a5a5", "#262626", "#bfbfbf",
             "#595959"],
    "Viridis": ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725",
                "#31688e"],
    "Matplotlib": ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
                   "#8c564b"],
}
STYLES = [("Default", "default"), ("Clean", "clean"),
          ("Minimal", "minimal"), ("Publication", "publication"),
          ("Dark", "dark")]
LEGEND = [("None", None), ("Right", "center right"),
          ("Top", "upper center"), ("Left", "center left"),
          ("Bottom", "lower center"), ("Best Fit", "best")]


# ── icons ───────────────────────────────────────────────────────────

def _pen(c=GREY, w=1.3):
    pen = QPen(QColor(c), w)
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    return pen


def _frame(p, x=3, y=5, w=26, h=22, fill="#ffffff"):
    p.setPen(_pen(GREY, 1.1))
    p.setBrush(QColor(fill))
    p.drawRect(QRectF(x, y, w, h))


def _bars(p, x=7, base=24, colors=(BLUE, ORANGE, BLUE), hs=(8, 13, 10)):
    p.setPen(Qt.NoPen)
    for i, (c, h) in enumerate(zip(colors, hs)):
        p.setBrush(c)
        p.drawRect(QRectF(x + i * 6, base - h, 4, h))


def add_element_icon():
    def d(p):
        _frame(p, 2, 7, 22, 20)
        _bars(p, 5, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GREEN))
        p.drawEllipse(QRectF(19, 1, 12, 12))
        p.setPen(_pen("#ffffff", 1.8))
        p.drawLine(QPointF(25, 4), QPointF(25, 10))
        p.drawLine(QPointF(22, 7), QPointF(28, 7))
    return _make(d)


def quick_layout_icon():
    def d(p):
        for i, (x, y) in enumerate(((2, 3), (17, 3), (2, 17), (17, 17))):
            _frame(p, x, y, 13, 12)
            p.setPen(Qt.NoPen)
            p.setBrush(BLUE if i % 2 == 0 else ORANGE)
            p.drawRect(QRectF(x + 3, y + 6, 2.5, 4))
            p.drawRect(QRectF(x + 7, y + 3, 2.5, 7))
    return _make(d)


def colors_icon():
    def d(p):
        cols = ["#4472c4", "#ed7d31", "#a5a5a5", "#ffc000", "#5b9bd5",
                "#70ad47"]
        p.setPen(_pen(GREY, 0.8))
        for i, c in enumerate(cols):
            p.setBrush(QColor(c))
            p.drawRect(QRectF(3 + (i % 3) * 9, 6 + (i // 3) * 10, 8, 9))
    return _make(d)


def style_icon(name):
    dark = name == "dark"

    def d(p):
        _frame(p, 2, 3, 28, 26, "#2b2b2b" if dark else "#ffffff")
        grid = name in ("clean", "dark")
        if grid:
            p.setPen(_pen("#4a4a4a" if dark else "#d9d9d9", 0.8))
            for y in (9, 15, 21):
                p.drawLine(QPointF(5, y), QPointF(28, y))
        axis = "#bbbbbb" if dark else "#555555"
        p.setPen(_pen(axis, 1.0))
        p.drawLine(QPointF(6, 6), QPointF(6, 26))
        p.drawLine(QPointF(6, 26), QPointF(28, 26))
        if name == "publication":
            p.drawLine(QPointF(6, 6), QPointF(28, 6))
            p.drawLine(QPointF(28, 6), QPointF(28, 26))
        c = QColor("#5b9bd5") if dark else BLUE
        p.setPen(_pen(c, 1.6))
        pts = [QPointF(8, 22), QPointF(13, 15), QPointF(18, 18),
               QPointF(23, 10), QPointF(27, 12)]
        p.drawPolyline(*pts)
        if name in ("default", "publication"):
            p.setBrush(c)
            for q in pts:
                p.drawEllipse(q, 1.4, 1.4)
    return _make(d)


def select_data_icon():
    def d(p):
        p.setPen(_pen(GREY, 1.0))
        p.setBrush(QColor("#ffffff"))
        p.drawRect(QRectF(2, 4, 16, 20))
        for y in (9, 14, 19):
            p.drawLine(QPointF(2, y), QPointF(18, y))
        p.drawLine(QPointF(9, 4), QPointF(9, 24))
        _frame(p, 13, 13, 17, 15)
        _bars(p, 16, 26, hs=(5, 9, 7), colors=(BLUE, ORANGE, BLUE))
    return _make(d)


def refresh_icon():
    def d(p):
        _frame(p, 3, 5, 22, 20)
        _bars(p, 6, 22)
        p.setPen(_pen(GREEN, 2.0))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(17, 15, 12, 12), 30 * 16, 260 * 16)
        p.setBrush(QColor(GREEN))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPointF(27, 12), QPointF(30.5, 18), QPointF(24, 18))
    return _make(d)


def change_type_icon():
    def d(p):
        _frame(p, 3, 4, 26, 24)
        _bars(p, 7, 25, hs=(9, 15, 11))
        p.setPen(_pen(ORANGE, 1.8))
        p.drawPolyline(QPointF(6, 18), QPointF(12, 11), QPointF(18, 14),
                       QPointF(26, 7))
    return _make(d)


def template_icon(save):
    def d(p):
        _frame(p, 3, 4, 22, 20)
        _bars(p, 6, 21)
        if save:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GREEN))
            p.drawRect(QRectF(18, 17, 12, 12))
            p.setBrush(QColor("#ffffff"))
            p.drawRect(QRectF(20.5, 18, 7, 4))
        else:
            p.setPen(_pen(GREEN, 2.0))
            p.drawLine(QPointF(17, 24), QPointF(27, 24))
            p.drawLine(QPointF(23, 20), QPointF(27, 24))
            p.drawLine(QPointF(23, 28), QPointF(27, 24))
    return _make(d)


def format_selection_icon():
    def d(p):
        _frame(p, 2, 6, 20, 18)
        _bars(p, 5, 21, hs=(6, 10, 8))
        p.setPen(_pen(GREY, 1.2))
        p.setBrush(QColor("#ffc000"))
        p.drawRect(QRectF(19, 3, 9, 6))
        p.setBrush(QColor("#a5a5a5"))
        p.drawRect(QRectF(22.5, 9, 2.5, 6))
        p.setPen(_pen(GREEN, 2.2))
        p.drawLine(QPointF(23.7, 16), QPointF(23.7, 28))
    return _make(d)


def fill_icon(target):
    def d(p):
        if target == "outline":
            p.setPen(_pen(ORANGE, 2.4))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(5, 5, 22, 18))
        else:
            p.setPen(_pen(GREY, 1.2))
            p.setBrush(QColor("#ffffff"))
            p.save()
            p.translate(14, 14)
            p.rotate(-35)
            p.drawRect(QRectF(-7, -6, 13, 13))
            p.restore()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#4472c4"))
            p.drawEllipse(QRectF(22, 14, 6, 9))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffc000" if target == "chart" else
                          "#5b9bd5" if target == "plot" else ORANGE))
        p.drawRect(QRectF(3, 26, 26, 4))
    return _make(d)


def annotation_icon(kind):
    def d(p):
        if kind == "text":
            p.setPen(_pen(GREY, 1.0, ))
            p.setBrush(QColor("#ffffff"))
            p.drawRect(QRectF(3, 6, 26, 20))
            p.setPen(_pen("#1f1f1f", 2.0))
            p.drawLine(QPointF(10, 11), QPointF(22, 11))
            p.drawLine(QPointF(16, 11), QPointF(16, 22))
        elif kind == "arrow":
            p.setPen(_pen(GREY, 2.0))
            p.drawLine(QPointF(5, 26), QPointF(25, 6))
            p.setBrush(GREY)
            p.drawPolygon(QPointF(27, 4), QPointF(18, 7), QPointF(24, 13))
        elif kind == "line":
            p.setPen(_pen(GREY, 2.0, ))
            p.drawLine(QPointF(4, 16), QPointF(28, 16))
            p.setPen(_pen(BLUE, 1.5))
            p.drawPolyline(QPointF(4, 26), QPointF(12, 20), QPointF(20, 23),
                           QPointF(28, 8))
        else:  # manage
            for i, y in enumerate((7, 15, 23)):
                p.setPen(_pen(GREY, 1.6))
                p.drawLine(QPointF(11, y), QPointF(28, y))
                p.setPen(Qt.NoPen)
                p.setBrush(BLUE if i != 1 else ORANGE)
                p.drawRect(QRectF(3, y - 3, 6, 6))
    return _make(d)


def export_icon():
    def d(p):
        _frame(p, 3, 6, 20, 20)
        _bars(p, 6, 23, hs=(6, 11, 8))
        p.setPen(_pen(GREEN, 2.2))
        p.drawLine(QPointF(18, 16), QPointF(29, 16))
        p.drawLine(QPointF(25, 12), QPointF(29, 16))
        p.drawLine(QPointF(25, 20), QPointF(29, 16))
    return _make(d)


def _swatch(colors) -> QIcon:
    pm = QPixmap(72, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    for i, c in enumerate(colors[:6]):
        p.fillRect(i * 12, 1, 11, 14, QColor(c))
    p.end()
    return QIcon(pm)


# ── undo ────────────────────────────────────────────────────────────

class ChartSnapshotCmd(QUndoCommand):
    """A chart change made from the ribbon, undone by rebuilding the
    chart from what it saved before (and after, for Redo)."""

    def __init__(self, sheet, chart, before, after, label):
        super().__init__(label)
        self.sheet, self.chart = sheet, chart
        self.slot = _slot(chart)
        self.before, self.after = before, after
        self._first = True
        self._kept = []        # replaced widgets stay alive for old commands

    def redo(self):
        if self._first:
            self._first = False
            return
        self._swap(self.after)

    def undo(self):
        self._swap(self.before)

    def _swap(self, state):
        from .graph import EmbeddedChart
        charts = getattr(self.sheet, "_charts", [])
        # Earlier undo steps may have rebuilt the chart: find it by slot.
        old = next((c for c in charts
                    if getattr(c, "_ribbon_slot", None) == self.slot), None)
        if old is None:
            return
        selected = getattr(self.sheet, "_selected_chart", None) is old
        new = EmbeddedChart.from_dict(copy.deepcopy(state), self.sheet,
                                      self.sheet.table.viewport())
        new._ribbon_slot = self.slot
        charts[charts.index(old)] = new
        try:
            self.sheet.data_changed.disconnect(old._on_data_changed)
        except (TypeError, RuntimeError):
            pass
        old.hide()
        if selected:
            old._set_selected(False)
            self.sheet._selected_chart = None
        self._kept.append(old)
        new.show()
        new.raise_()
        self.chart = new
        if selected:
            new._select()


_next_slot = [0]


def _slot(chart) -> int:
    """A stable id for a chart that survives being rebuilt by undo."""
    if getattr(chart, "_ribbon_slot", None) is None:
        _next_slot[0] += 1
        chart._ribbon_slot = _next_slot[0]
    return chart._ribbon_slot


def selected_chart(win):
    sheet = win._active_sheet()
    ch = getattr(sheet, "_selected_chart", None) if sheet else None
    try:
        if ch is not None and ch.isVisible():
            return sheet, ch
    except RuntimeError:
        pass
    return sheet, None


def edit(win, label, fn) -> None:
    """Run *fn(chart)* on the selected chart as one undoable step."""
    sheet, ch = selected_chart(win)
    if ch is None:
        win._status_msg("Select a chart first", 2000)
        return
    edit_chart(win, sheet, ch, label, fn)


def edit_chart(win, sheet, ch, label, fn) -> None:
    """Run *fn(ch)* on a given chart of *sheet* as one undoable step."""
    before = copy.deepcopy(ch.to_dict())
    fn(ch)
    try:
        ch._canvas.draw_idle()
        after = copy.deepcopy(ch.to_dict())
    except RuntimeError:
        return
    if after != before:
        win._undo_stack.push(ChartSnapshotCmd(sheet, ch, before, after,
                                              label))
    sync_size(win)


# ── the saved look ──────────────────────────────────────────────────
# What the tabs change that the chart's own saved state does not keep is
# recorded in ``chart._look`` (saved by to_dict, re-applied by from_dict):
# preset, axes_face, fig_face, outline, grid ("x"/"y"/"both"/"none"),
# legend_loc.

def look(ch) -> dict:
    if not isinstance(getattr(ch, "_look", None), dict):
        ch._look = {}
    return ch._look


def apply_look(ch, lk: dict) -> None:
    from .ai_charts import _apply_preset
    ax = ch._ax
    if lk.get("preset"):
        _apply_preset(ch, lk["preset"])
    if lk.get("axes_face"):
        ax.set_facecolor(lk["axes_face"])
    if lk.get("fig_face"):
        ch._figure.set_facecolor(lk["fig_face"])
    if lk.get("outline"):
        _outline(ch, lk["outline"])
    grid = lk.get("grid")
    if grid:
        ax.grid(False)
        if grid != "none":
            ax.grid(True, axis=grid)
            ax.set_axisbelow(True)
    leg = ax.get_legend()
    if leg is not None and lk.get("legend_loc"):
        try:
            leg.set_loc(lk["legend_loc"])
        except (AttributeError, ValueError):
            pass
    from .chart_ribbon_more import apply_text_look
    apply_text_look(ch, lk)


def refresh_look(ch) -> None:
    """After a properties dialog: keep the recorded look in step with
    the chart, so reopening the file shows what the dialog set."""
    lk = getattr(ch, "_look", None)
    if not lk:
        return
    from matplotlib.colors import to_hex
    try:
        if "axes_face" in lk or lk.get("preset"):
            lk["axes_face"] = to_hex(ch._ax.get_facecolor())
        if "fig_face" in lk or lk.get("preset"):
            lk["fig_face"] = to_hex(ch._figure.get_facecolor())
        if "grid" in lk or lk.get("preset"):
            lk["grid"] = _grid_state(ch._ax)
    except (RuntimeError, ValueError):
        pass


def _grid_state(ax) -> str:
    def on(axis):
        lines = axis.get_gridlines()
        return bool(lines and lines[0].get_visible())
    x, y = on(ax.xaxis), on(ax.yaxis)
    return "both" if x and y else "x" if x else "y" if y else "none"


# ── what the buttons do ─────────────────────────────────────────────

def _ask(win, title, label, current):
    text, ok = QInputDialog.getText(win, title, label, text=current)
    return text if ok else None


def _title(win, on):
    def fn(ch):
        if not on:
            ch.set_axis_options(title="")
            return
        t = _ask(win, "Chart Title", "Title:",
                 ch._ax.get_title() or "Chart Title")
        if t is not None:
            ch.set_axis_options(title=t)
    edit(win, "Chart Title", fn)


def _axis_title(win, axis, on):
    def fn(ch):
        key = "x_label" if axis == "x" else "y_label"
        if not on:
            ch.set_axis_options(**{key: ""})
            return
        cur = (ch._ax.get_xlabel() if axis == "x" else ch._ax.get_ylabel())
        t = _ask(win, "Axis Title", "Title:", cur or "Axis Title")
        if t is not None:
            ch.set_axis_options(**{key: t})
    edit(win, "Axis Title", fn)


def _gridlines(win, axis):
    def fn(ch):
        ax = ch._ax
        from .chart_ribbon_more import axis_state, set_axis
        if axis == "none":
            for d in ("x", "y"):
                set_axis(ch, d, grid_major_show=False, grid_minor_show=False)
        else:
            on = not axis_state(ch, axis).get("grid_major_show")
            set_axis(ch, axis, grid_major_show=on)
        ax.set_axisbelow(True)
    edit(win, "Gridlines", fn)


def _set_legend(ch, loc):
    from .ai_charts import _apply_legend
    _apply_legend(ch, {"visible": False} if loc is None else {"loc": loc})
    if loc is None:
        look(ch).pop("legend_loc", None)
    else:
        look(ch)["legend_loc"] = loc


def _legend(win, loc):
    edit(win, "Legend", lambda ch: _set_legend(ch, loc))


def _quick_layout(win, n):
    def _apply_legend(ch, spec):
        _set_legend(ch, None if spec.get("visible") is False
                    else spec["loc"])

    def fn(ch):
        ax = ch._ax
        title = ax.get_title() or "Chart Title"
        if n == 1:
            ch.set_axis_options(title=title)
            _apply_legend(ch, {"loc": "center right"})
            ax.grid(False)
        elif n == 2:
            ch.set_axis_options(title=title)
            _apply_legend(ch, {"loc": "upper center"})
            ax.grid(True, axis="y")
        elif n == 3:
            ch.set_axis_options(title=title,
                                x_label=ax.get_xlabel() or "Axis Title",
                                y_label=ax.get_ylabel() or "Axis Title")
            _apply_legend(ch, {"loc": "lower center"})
            ax.grid(True, axis="y")
        elif n == 4:
            ch.set_axis_options(title=title)
            _apply_legend(ch, {"visible": False})
            ax.grid(True)
        else:
            ch.set_axis_options(title="")
            _apply_legend(ch, {"visible": False})
            ax.grid(False)
        from .chart_ribbon_more import set_axis
        gx = _grid_state(ax) in ("x", "both")
        gy = _grid_state(ax) in ("y", "both")
        set_axis(ch, "x", grid_major_show=gx)
        set_axis(ch, "y", grid_major_show=gy)
        ax.set_axisbelow(True)
    edit(win, f"Quick Layout {n}", fn)


def _style(win, preset):
    def fn(ch):
        lk = look(ch)
        for k in ("axes_face", "fig_face", "outline", "grid"):
            lk.pop(k, None)
        for k in ("title_size", "title_bold", "font"):
            lk.pop(k, None)
        lk["preset"] = preset
        apply_look(ch, lk)
        from .chart_ribbon_more import recapture_axes
        recapture_axes(ch)
    edit(win, "Chart Style", fn)


def _colors(win, colors):
    from .ai_charts import _apply_legend, _style_one_series

    def fn(ch):
        k = 0
        for i, s in enumerate(ch._series):
            if s.get("is_trendline"):
                continue
            try:
                _style_one_series(ch, i, {"color": colors[k % len(colors)]})
            except (ValueError, KeyError):
                pass
            k += 1
        if ch._ax.get_legend() is not None:
            _apply_legend(ch, {"loc": look(ch).get("legend_loc", "best")})
    edit(win, "Change Colors", fn)


def _chart_type(win, kind):
    def fn(ch):
        for i, s in enumerate(list(ch._series)):
            if not s.get("is_trendline"):
                ch.change_series_type(i, kind)
    edit(win, "Change Chart Type", fn)


def _pick_color(win, title, getter, key, what):
    def fn(ch):
        from matplotlib.colors import to_hex
        try:
            cur = QColor(to_hex(getter(ch)))
        except Exception:
            cur = QColor("#ffffff")
        c = QColorDialog.getColor(cur, win, title)
        if c.isValid():
            look(ch)[key] = c.name()
            apply_look(ch, {key: c.name()})
    edit(win, what, fn)


def _outline_all(win):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    from matplotlib.colors import to_hex
    c = QColorDialog.getColor(
        QColor(to_hex(ch._ax.spines["left"].get_edgecolor())), win,
        "Axis Outline")
    if not c.isValid():
        return
    from .chart_ribbon_more import set_axis

    def fn(ch):
        look(ch).pop("outline", None)
        for d in ("x", "y"):
            set_axis(ch, d, spine_color=c.name(), sec_spine_color=c.name(),
                     major_color=c.name(), minor_color=c.name())
    edit(win, "Outline", fn)


def _outline(ch, color):
    for sp in ch._ax.spines.values():
        sp.set_color(color)


def _resize(win, w=None, h=None):
    def fn(ch):
        ch._resize_to(w or ch.width(), h or ch.height())
    edit(win, "Chart Size", fn)


def _raise(win, up):
    _sheet, ch = selected_chart(win)
    if ch is not None:
        ch.raise_() if up else ch.lower()


# ── the tabs ────────────────────────────────────────────────────────

def _call(win, method, *args, label="Format Chart"):
    edit(win, label, lambda ch: getattr(ch, method)(*args))


def build(rb, b, win) -> None:
    """Add Chart Design and Format (hidden until a chart is selected)."""
    from .ai_charts import CHART_TYPES
    w = win
    design = rb.add_tab("Chart Design")
    add = QMenu(w)
    m = add.addMenu("Axis Titles")
    m.addAction("Primary Horizontal", lambda: _axis_title(w, "x", True))
    m.addAction("Primary Vertical", lambda: _axis_title(w, "y", True))
    m.addSeparator()
    m.addAction("Remove Horizontal", lambda: _axis_title(w, "x", False))
    m.addAction("Remove Vertical", lambda: _axis_title(w, "y", False))
    m = add.addMenu("Axes")
    m.addAction("Primary Horizontal…",
                lambda: _call(w, "_open_axis_dialog", "Bottom"))
    m.addAction("Primary Vertical…",
                lambda: _call(w, "_open_axis_dialog", "Left"))
    m = add.addMenu("Chart Title")
    m.addAction("None", lambda: _title(w, False))
    m.addAction("Above Chart", lambda: _title(w, True))
    m = add.addMenu("Gridlines")
    m.addAction("Primary Major Horizontal", lambda: _gridlines(w, "y"))
    m.addAction("Primary Major Vertical", lambda: _gridlines(w, "x"))
    m.addAction("None", lambda: _gridlines(w, "none"))
    m = add.addMenu("Legend")
    for name, loc in LEGEND:
        m.addAction(name, lambda loc=loc: _legend(w, loc))
    add.addAction("Trendline…",
                  lambda: _call(w, "_open_trendline_dialog",
                                label="Add Trendline"))
    quick = QMenu(w)
    for n, text in ((1, "Title, legend at right"),
                    (2, "Title, legend at top, horizontal gridlines"),
                    (3, "Title, axis titles, legend at bottom"),
                    (4, "Title, all gridlines, no legend"),
                    (5, "Plot only: no title, no legend")):
        quick.addAction(quick_layout_icon(), f"Layout {n}: {text}",
                        lambda n=n: _quick_layout(w, n))
    design.add_group("Chart Layouts", large=[
        b.menu_act("Add Chart\nElement", add_element_icon(), add),
        b.menu_act("Quick\nLayout", quick_layout_icon(), quick)])
    colors = QMenu(w)
    for name, cols in PALETTES.items():
        colors.addAction(_swatch(cols), name,
                         lambda c=cols: _colors(w, c))
    styles = QMenu(w)
    styles.setStyleSheet("QMenu { icon-size: 32px; }")
    for name, key in STYLES:
        styles.addAction(style_icon(key), name, lambda k=key: _style(w, k))
    design.add_group("Chart Styles", large=[
        b.menu_act("Change\nColors", colors_icon(), colors),
        _key(b.menu_act("Quick\nStyles", style_icon("clean"), styles),
             "Quick Styles")])
    from . import chart_ribbon_more as more
    w._chart_pick = more._Pick(w)
    more.axes_group(design, b, w, w._chart_pick)
    more.grid_group(design, b, w, w._chart_pick)
    more.legend_group(design, b, w)
    types = QMenu(w)
    for t in CHART_TYPES:
        types.addAction(t, lambda t=t: _chart_type(w, t))
    design.add_group("Data", large=[
        b.act("Select\nData", select_data_icon(),
              lambda: _call(w, "_open_plot_details", label="Select Data")),
        b.menu_act("Change\nChart Type", change_type_icon(), types)],
        rows=[[b.act("Refresh Data", refresh_icon(),
                     lambda: _call(w, "_refresh_data",
                                   label="Refresh Data"))],
              [b.act("Save as Template", template_icon(True),
                     lambda: _call(w, "_save_as_template",
                                   label="Save Template"))],
              [b.act("Apply Template", template_icon(False),
                     lambda: _call(w, "_apply_template",
                                   label="Apply Template"))]])

    fmt = rb.add_tab("Format")
    fmt.add_group("Current Selection", large=[
        b.act("Format\nSelection", format_selection_icon(),
              lambda: _call(w, "_open_general_props"))], rows=[
        [b.act("Axis…", xi_axis(), lambda: _call(
            w, "_open_axis_dialog", "Left"))],
        [b.act("Series…", xi_series(), lambda: _call(
            w, "_open_plot_details"))],
        [b.act("Legend…", xi_legend(), lambda: _call(
            w, "_open_legend_editor"))]])
    more.series_group(fmt, b, w, w._chart_pick)
    more.text_group(fmt, b, w)
    fmt.add_group("Shape Styles", rows=[
        [b.act("Chart Fill", fill_icon("chart"), lambda: _pick_color(
            w, "Chart Area Fill", lambda ch: ch._figure.get_facecolor(),
            "fig_face", "Chart Fill"))],
        [b.act("Plot Area Fill", fill_icon("plot"), lambda: _pick_color(
            w, "Plot Area Fill", lambda ch: ch._ax.get_facecolor(),
            "axes_face", "Plot Area Fill"))],
        [_key(b.act("Outline", fill_icon("outline"), lambda: _outline_all(w)),
              "Chart Outline")]])
    more.chart_group(fmt, b, w)
    fmt.add_group("Insert Shapes", rows=[
        [_key(b.act("Text", annotation_icon("text"),
              lambda: _call(w, "_add_text_annotation", label="Add Text")),
             "Chart Text"),
         _key(b.act("Arrow", annotation_icon("arrow"),
              lambda: _call(w, "_add_arrow_annotation", label="Add Arrow")),
             "Chart Arrow")],
        [_key(b.act("Line", annotation_icon("line"),
              lambda: _call(w, "_add_line_annotation", label="Add Line")),
             "Chart Line")],
        [_key(b.act("Manage", annotation_icon("manage"),
              lambda: _call(w, "_open_annotations_manager",
                            label="Annotations")), "Chart Manage")]])
    from . import excel_icons as xi
    fmt.add_group("Arrange", rows=[
        [b.act("Bring Forward", xi.bring_forward(), lambda: _raise(w, True))],
        [b.act("Send Backward", xi.send_backward(),
               lambda: _raise(w, False))]])
    sizes = QMenu(w)
    for label, sw, sh in (("Small (320×240)", 320, 240),
                          ("Medium (480×320)", 480, 320),
                          ("Large (640×480)", 640, 480),
                          ("Single column (84×63 mm)", 330, 250),
                          ("Full width (178×133 mm)", 700, 525)):
        sizes.addAction(label, lambda a=sw, c=sh: _resize(w, a, c))
    w._chart_h = _spin("Height", lambda v: _resize(w, h=v))
    w._chart_w = _spin("Width", lambda v: _resize(w, w=v))
    w._chart_lock = QCheckBox("Lock Aspect Ratio")
    w._chart_lock.setFocusPolicy(Qt.NoFocus)
    w._chart_lock.toggled.connect(lambda on: _lock(w, on))
    export = QMenu(w)
    for ext in ("png", "pdf", "svg"):
        export.addAction(f"Save as {ext.upper()}…", lambda e=ext: (
            selected_chart(w)[1] and selected_chart(w)[1]._export_image(e)))
    fmt.add_group("Size", rows=[
        [w._chart_h, _key(b.menu_act("Presets", xi.size(), sizes),
                          "Chart Size Presets")],
        [w._chart_w, _key(b.menu_act("Export", export_icon(), export),
                          "Chart Export")],
        [w._chart_lock]])

    from . import chart_data_ribbon
    chart_data_ribbon.build(rb, b, w)

    w._chart_tabs = (design, fmt)
    for t in w._chart_tabs:
        rb.setTabVisible(rb.indexOf(t), False)
        rb.tabBar().setTabTextColor(rb.indexOf(t), QColor(GREEN))
    w._chart_tabs_shown = False


def _key(act, key):
    """Use the hover help stored under *key* (labels like "Line" are
    taken by other buttons)."""
    act.setProperty("tip_key", key)
    return act


def xi_axis():
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        p.drawLine(QPointF(6, 4), QPointF(6, 26))
        p.drawLine(QPointF(6, 26), QPointF(28, 26))
        for y in (8, 14, 20):
            p.drawLine(QPointF(3, y), QPointF(6, y))
    return _make(d)


def xi_series():
    def d(p):
        p.setPen(_pen(BLUE, 2.0))
        p.drawPolyline(QPointF(3, 24), QPointF(11, 14), QPointF(19, 18),
                       QPointF(29, 6))
        p.setBrush(BLUE)
        for q in (QPointF(11, 14), QPointF(19, 18)):
            p.drawEllipse(q, 2.4, 2.4)
    return _make(d)


def xi_legend():
    def d(p):
        _frame(p, 3, 5, 26, 22)
        for i, (y, c) in enumerate(((11, BLUE), (19, ORANGE))):
            p.setPen(_pen(c, 2.2))
            p.drawLine(QPointF(7, y), QPointF(13, y))
            p.setPen(_pen(GREY, 1.4))
            p.drawLine(QPointF(16, y), QPointF(25, y))
    return _make(d)


def _spin(label, on_done) -> QWidget:
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(4)
    lab = QLabel(label)
    lab.setFixedWidth(42)
    sp = QSpinBox()
    sp.setRange(80, 3000)
    sp.setSuffix(" px")
    sp.setKeyboardTracking(False)
    sp.setFixedWidth(84)
    sp.editingFinished.connect(lambda: on_done(sp.value()))
    h.addWidget(lab)
    h.addWidget(sp)
    box.spin = sp
    return box


def _lock(win, on):
    _sheet, ch = selected_chart(win)
    if ch is not None and ch._keep_ratio != on:
        ch._toggle_keep_ratio(on)


def sync_size(win) -> None:
    _sheet, ch = selected_chart(win)
    if ch is None or not hasattr(win, "_chart_h"):
        return
    if getattr(win, "_chart_pick", None) is not None:
        win._chart_pick.refresh(ch)
    for box, v in ((win._chart_h, ch.height()), (win._chart_w, ch.width())):
        box.spin.blockSignals(True)
        box.spin.setValue(v)
        box.spin.blockSignals(False)
    win._chart_lock.blockSignals(True)
    win._chart_lock.setChecked(bool(getattr(ch, "_keep_ratio", False)))
    win._chart_lock.blockSignals(False)


# ── showing and hiding ─────────────────────────────────────────────

def notify(widget) -> None:
    """A chart was selected or let go: update the ribbon soon."""
    try:
        win = widget.window()
    except RuntimeError:
        return
    if hasattr(win, "_chart_tabs"):
        QTimer.singleShot(0, lambda: update(win))


def update(win) -> None:
    from . import chart_data_ribbon
    chart_data_ribbon.update(win)
    rb = getattr(win, "_ribbon", None)
    tabs = getattr(win, "_chart_tabs", None)
    if rb is None or tabs is None:
        return
    try:
        _sheet, ch = selected_chart(win)
    except RuntimeError:
        return
    show = ch is not None
    if show == win._chart_tabs_shown:
        if show:
            sync_size(win)
        return
    win._chart_tabs_shown = show
    current = rb.currentWidget()
    for t in tabs:
        rb.setTabVisible(rb.indexOf(t), show)
    if show:
        sync_size(win)
        rb.setCurrentWidget(tabs[0])        # Excel opens Chart Design
    elif current in tabs:
        rb.setCurrentIndex(0)
