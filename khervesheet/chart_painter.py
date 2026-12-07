"""Format Painter for charts: with a chart selected, Format Painter takes
its look; the next chart clicked gets the same look and keeps its own
data.

What is copied is everything about how a chart looks: the style preset
and colours, each series' colour, line, marker and fill (series 1 to
series 1, and so on), the axes (scale, reversed, fonts, ticks, spines,
grid), the legend, the size, the margins and the bar / pie / heatmap settings.
What stays the target's own is what it shows: its data and columns,
chart kind, title and axis titles, fixed axis limits, its place,
trendlines and annotations.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import copy

from PyQt5.QtCore import QEvent, QObject, Qt, QTimer
from PyQt5.QtWidgets import QApplication

#: Saved chart keys that are content, not look: they stay the target's.
CONTENT = {"series", "pos_x", "pos_y", "title",
           "xlabel", "ylabel", "top_label", "right_label", "x_col",
           "y_cols", "cat_labels", "time_x", "header_row", "trendlines",
           "annotations"}
#: Per axis, the keys that belong to the target's data and words.
AXIS_CONTENT = {"title_text", "sec_title_text", "limit_auto", "limit_min",
                "limit_max", "min", "max"}
#: General-properties keys that are content (words and size).
GENERAL_CONTENT = {"title", "xlabel", "ylabel", "fig_width", "fig_height"}
#: A series' look.
SERIES_LOOK = {"color", "linestyle", "linewidth", "marker", "markersize",
               "markerfacecolor", "markeredgecolor", "fill_mode",
               "fill_target", "fill_color", "fill_alpha", "bar"}


def painted(src: dict, dst: dict) -> dict:
    """*dst* (a chart's saved state) with the look of *src*."""
    out = copy.deepcopy(dst)
    for k in set(src) | set(dst):
        if k in CONTENT or k in ("axis_props", "general_props"):
            continue
        if k in src:
            out[k] = copy.deepcopy(src[k])
        else:
            out.pop(k, None)
    # Axes: the source's settings, the target's titles and limits.
    axes = {}
    for direction, st in (src.get("axis_props") or {}).items():
        mine = (dst.get("axis_props") or {}).get(direction, {})
        new = {k: copy.deepcopy(v) for k, v in st.items()
               if k not in AXIS_CONTENT}
        new.update({k: copy.deepcopy(v) for k, v in mine.items()
                    if k in AXIS_CONTENT})
        if "title_text" in st and "title_text" not in new:
            words = dst.get({"x": "xlabel", "y": "ylabel"}.get(direction, ""))
            if words is not None:
                new["title_text"] = words
        axes[direction] = new
    if axes:
        out["axis_props"] = axes
    else:
        out.pop("axis_props", None)
    gp = src.get("general_props")
    if gp:
        new = {k: copy.deepcopy(v) for k, v in gp.items()
               if k not in GENERAL_CONTENT}
        for k in ("title", "xlabel", "ylabel"):
            new[k] = dst.get(k, "")
        # The size is copied too, so the general settings follow it.
        new["fig_width"], new["fig_height"] = src.get("width"), src.get(
            "height")
        out["general_props"] = new
    else:
        out.pop("general_props", None)
    # Series: series i takes the look of the source's series i.
    for s, look in zip(out.get("series", []), src.get("series", [])):
        for k in SERIES_LOOK:
            s.pop(k, None)
        s.update({k: copy.deepcopy(v) for k, v in look.items()
                  if k in SERIES_LOOK})
    return out


def apply(win, sheet, chart, src: dict) -> None:
    """Give *chart* the look of *src*, as one undoable step."""
    from .chart_ribbon import ChartSnapshotCmd
    before = copy.deepcopy(chart.to_dict())
    after = painted(src, before)
    if after == before:
        return
    cmd = ChartSnapshotCmd(sheet, chart, before, after, "Format Painter")
    cmd._swap(after)               # rebuild now; redo() skips its first run
    win._undo_stack.push(cmd)


# ── the painter's state ─────────────────────────────────────────────
def pick(win, chart) -> None:
    """Take *chart*'s look; the next chart clicked receives it."""
    cancel(win)
    win._chart_painter = copy.deepcopy(chart.to_dict())
    win._chart_painter_from = chart
    win._chart_painter_esc = _Esc(win)
    QApplication.instance().installEventFilter(win._chart_painter_esc)
    win._status_msg("Format Painter: click the chart to give it this "
                    "chart's look (Esc to cancel)", 0)


def cancel(win) -> None:
    esc = getattr(win, "_chart_painter_esc", None)
    if esc is not None:
        QApplication.instance().removeEventFilter(esc)
    win._chart_painter = None
    win._chart_painter_from = None
    win._chart_painter_esc = None


def on_chart_selected(chart) -> None:
    """Called when a chart is clicked: paint it if the painter is on."""
    win = chart.window()
    src = getattr(win, "_chart_painter", None)
    if src is None or chart is getattr(win, "_chart_painter_from", None):
        return
    cancel(win)
    sheet = chart._source_sheet
    # After the click is over: painting rebuilds the chart widget.
    QTimer.singleShot(0, lambda: _paint_later(win, sheet, chart, src))


def _paint_later(win, sheet, chart, src) -> None:
    try:
        chart.isVisible()
    except RuntimeError:
        return
    apply(win, sheet, chart, src)
    win._status_msg("Format Painter: chart restyled (Ctrl+Z to undo)",
                    3000)


class _Esc(QObject):
    """Esc, or a click on the grid, puts the painter down."""

    def __init__(self, win) -> None:
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            cancel(self.win)
            self.win._status_msg("Format Painter cancelled", 2000)
        elif ev.type() == QEvent.MouseButtonPress:
            s = self.win._active_sheet()
            if s is not None and obj is s.table.viewport():
                cancel(self.win)
                self.win._status_msg("", 1)
        return False
