"""The Chart Data tab: which sheet columns a chart's series read.

Shown in green beside Chart Design and Format once a chart is selected,
and it STAYS while you click back into the grid to pick columns (the
chart is deselected by that click), as long as that chart's sheet is the
one open. Pick a series (or All Series), select columns in the grid,
then press X Range, Y Range, Add Series, X Error or Y Error; Label takes
the series name from the selected cell(s). The words are the Series
Properties dialog's (X Range, Y Range, Label, Add Series, Remove Series,
First row is a header).

Every button is one undo step (``chart_ribbon.edit_chart``: the chart is
saved before and after, and Undo rebuilds it from the saved state).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import numpy as np

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QWidget,
)

from .chart_ribbon import BLUE, GREEN, GREY, ORANGE, _pen
from .excel_icons import _make

RED = QColor("#c0392b")
ALL = "All Series"


# ── icons ───────────────────────────────────────────────────────────

def _column(p, x, color):
    """A sheet column with its cells, filled in *color*."""
    p.setPen(_pen(GREY, 1.0))
    p.setBrush(QColor("#ffffff"))
    p.drawRect(QRectF(x, 3, 9, 24))
    p.setBrush(color)
    p.setPen(Qt.NoPen)
    p.drawRect(QRectF(x + 1, 8, 7, 18))
    p.setPen(_pen(QColor("#ffffff"), 1.0))
    for y in (13, 18, 23):
        p.drawLine(QPointF(x + 1, y), QPointF(x + 8, y))


def x_range_icon():
    def d(p):
        _column(p, 2, BLUE)
        p.setPen(_pen(GREY, 1.6))
        p.drawLine(QPointF(14, 26), QPointF(29, 26))
        p.drawLine(QPointF(14, 26), QPointF(14, 12))
        p.setPen(_pen(BLUE, 2.4))
        p.drawLine(QPointF(15, 26), QPointF(28, 26))
        p.setBrush(BLUE)
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPointF(30, 26), QPointF(26, 23), QPointF(26, 29))
    return _make(d)


def y_range_icon():
    def d(p):
        _column(p, 2, ORANGE)
        p.setPen(_pen(GREY, 1.6))
        p.drawLine(QPointF(16, 27), QPointF(30, 27))
        p.setPen(_pen(ORANGE, 2.4))
        p.drawLine(QPointF(16, 27), QPointF(16, 6))
        p.setBrush(ORANGE)
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPointF(16, 3), QPointF(13, 8), QPointF(19, 8))
        p.setPen(_pen(BLUE, 1.6))
        p.drawPolyline(QPointF(18, 22), QPointF(23, 15), QPointF(29, 11))
    return _make(d)


def _line(p, color=BLUE):
    p.setPen(_pen(color, 2.0))
    p.drawPolyline(QPointF(3, 24), QPointF(10, 14), QPointF(17, 18),
                   QPointF(25, 7))


def add_series_icon():
    def d(p):
        _line(p)
        p.setPen(_pen(QColor(GREEN), 2.6))
        p.drawLine(QPointF(24, 18), QPointF(24, 29))
        p.drawLine(QPointF(18.5, 23.5), QPointF(29.5, 23.5))
    return _make(d)


def remove_series_icon():
    def d(p):
        _line(p)
        p.setPen(_pen(RED, 2.4))
        p.drawLine(QPointF(20, 19), QPointF(29, 28))
        p.drawLine(QPointF(29, 19), QPointF(20, 28))
    return _make(d)


def error_icon(axis, none=False):
    def d(p):
        p.setPen(_pen(GREY, 1.4))
        if axis == "y":
            p.drawLine(QPointF(16, 5), QPointF(16, 27))
            p.drawLine(QPointF(11, 5), QPointF(21, 5))
            p.drawLine(QPointF(11, 27), QPointF(21, 27))
        else:
            p.drawLine(QPointF(5, 16), QPointF(27, 16))
            p.drawLine(QPointF(5, 11), QPointF(5, 21))
            p.drawLine(QPointF(27, 11), QPointF(27, 21))
        p.setBrush(ORANGE if axis == "y" else BLUE)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(16, 16), 3.6, 3.6)
        if none:
            p.setPen(_pen(RED, 2.4))
            p.drawLine(QPointF(5, 27), QPointF(27, 5))
    return _make(d)


def label_icon():
    def d(p):
        p.setPen(_pen(GREY, 1.3))
        p.setBrush(QColor("#ffffff"))
        p.drawPolygon(QPointF(4, 10), QPointF(20, 10), QPointF(28, 16),
                      QPointF(20, 22), QPointF(4, 22))
        p.setPen(_pen(BLUE, 2.2))
        p.drawLine(QPointF(8, 16), QPointF(17, 16))
    return _make(d)


# ── which chart, which series, which cells ─────────────────────────

def target(win):
    """``(sheet, chart)`` the tab works on: the chart last selected, while
    its sheet is open — else ``(sheet, None)``."""
    from .plot_layout import is_layout_tab
    try:
        if is_layout_tab(win._workbook.tabs.currentWidget()):
            return None, None
        sheet = win._active_sheet()
    except (AttributeError, RuntimeError):
        return None, None
    if sheet is None or sheet is not getattr(win, "_data_sheet", None):
        return sheet, None
    slot = getattr(win, "_data_slot", None)
    for c in getattr(sheet, "_charts", []):
        try:
            if (getattr(c, "_ribbon_slot", None) == slot
                    and not c.isHidden()):
                return sheet, c
        except RuntimeError:
            continue
    return sheet, None


def _series_rows(ch):
    """Indices into ``ch._series`` of the real (non-trendline) series."""
    return [i for i, s in enumerate(ch._series)
            if not s.get("is_trendline")]


def _chosen(win, ch):
    """The series the buttons act on: a list of indices into
    ``ch._series`` (every series for All Series)."""
    rows = _series_rows(ch)
    k = win._data_series.currentIndex() - 1     # 0 is All Series
    if 0 <= k < len(rows):
        return [rows[k]]
    return rows


def used_rows(sheet, cols):
    """First and last non-empty row over *cols* (0, 0 if all empty)."""
    first = last = None
    for r in range(sheet.row_count()):
        if any(sheet.cell_text(r, c).strip() for c in cols):
            if first is None:
                first = r
            last = r
    return (first or 0, last or 0)


def picked(sheet):
    """The grid selection: ``(columns, (first_row, last_row))``. A whole
    column stands for its used rows."""
    rngs = sheet.table.selectedRanges()
    if not rngs:
        return [], None
    cols = sorted({c for r in rngs
                   for c in range(r.leftColumn(), r.rightColumn() + 1)})
    r0 = min(r.topRow() for r in rngs)
    r1 = max(r.bottomRow() for r in rngs)
    if r0 == 0 and r1 >= sheet.row_count() - 1:
        r0, r1 = used_rows(sheet, cols)
    return cols, (r0, r1)


def _pair(series, cols):
    """One column for every series, or the columns in order."""
    if len(cols) == 1:
        return [(i, cols[0]) for i in series]
    return list(zip(series, cols))


def _letter(col):
    from .graph import PlotDetailsDialog
    return PlotDetailsDialog._col_letter(col)


# ── the edits (each runs inside one undo step) ─────────────────────

def _finish(ch):
    """Re-read every series from the sheet and redraw."""
    ch._replot_from_source()
    if ch._ax.get_legend() is not None:
        ch._install_legend()
    ch._canvas.draw_idle()


def set_x(ch, series, cols, rows):
    """X is read on the series' own Y rows (the chart pairs X and Y row
    by row), so only the column is taken from the selection."""
    for i, c in _pair(series, cols):
        s = ch._series[i]
        s["x_col"] = c
        s["x_row_start"] = s.get("y_row_start", rows[0])
        s["x_row_end"] = s.get("y_row_end", rows[1])
    _finish(ch)


def set_y(ch, series, cols, rows):
    sheet = ch._source_sheet
    pairs = _pair(series, cols)
    for i, c in pairs:
        s = ch._series[i]
        while len(ch._y_cols) <= i:
            ch._y_cols.append(c)
        old = ch._y_cols[i]
        ch._y_cols[i] = c
        s["y_row_start"], s["y_row_end"] = rows
        if s.get("x_col", ch._x_col) is not None:
            s["x_row_start"], s["x_row_end"] = rows
        if old is not None and s.get("label") == _letter(old):
            s["label"] = _letter(c)
            if hasattr(s.get("artist"), "set_label"):
                s["artist"].set_label(s["label"])
    # More columns than series (All Series): the rest become new series.
    if len(series) > 1 and len(cols) > len(series):
        add_series(ch, series[:1], cols[len(series):], rows)
        return
    _connect(ch, sheet)
    _finish(ch)


def add_series(ch, series, cols, rows):
    """One new series per column, X like the (first) chosen series."""
    sheet = ch._source_sheet
    if sheet is None:
        return
    base = ch._series[series[0]] if series else {}
    xc = base.get("x_col", ch._x_col)
    kind = base.get("plot_type", "Line")
    ax = ch._ax
    titles = ax.get_xlabel(), ax.get_ylabel()
    for c in cols:
        tmp = {"x_col": xc, "y_row_start": rows[0], "y_row_end": rows[1],
               "x_row_start": rows[0], "x_row_end": rows[1]}
        x, y, _labels = ch._read_series_xy(sheet, tmp, c)
        label = _letter(c)
        if getattr(ch, "_header_row", False):
            label = sheet.cell_text(rows[0], c).strip() or label
        ch.add_series(x, y, label, kind, x_col=xc, y_col=c,
                      row_start=rows[0], row_end=rows[1])
    # add_series names the axes "X" / "Y": keep the user's titles.
    ax.set_xlabel(titles[0])
    ax.set_ylabel(titles[1])
    _connect(ch, sheet)
    _finish(ch)


def _connect(ch, sheet):
    """A chart follows edits to its columns (once connected)."""
    if sheet is None or getattr(ch, "_data_connected", False):
        return
    try:
        sheet.data_changed.disconnect(ch._on_data_changed)
    except (TypeError, RuntimeError):
        pass
    sheet.data_changed.connect(ch._on_data_changed)
    ch._data_connected = True


def remove_series(ch, i):
    if len(_series_rows(ch)) <= 1:
        return                      # keep at least one series
    s = ch._series[i]
    s["xerr"] = s["yerr"] = None
    ch.draw_errorbars(ch._ax, s)
    artist = s.get("artist")
    if artist is not None:
        try:
            artist.remove()
        except Exception:
            for child in getattr(artist, "__iter__", lambda: [])():
                try:
                    child.remove()
                except Exception:
                    pass
    ch._remove_fill(i)
    ch._fill_artists = [(j if j < i else j - 1, a)
                        for j, a in ch._fill_artists]
    ch._series.pop(i)
    if i < len(ch._y_cols):
        ch._y_cols.pop(i)
    _finish(ch)


def set_errors(ch, series, cols, axis):
    key = axis + "err_col"
    for i, c in _pair(series, cols):
        ch._series[i][key] = c
    _finish(ch)


def clear_errors(ch, series):
    for i in series:
        s = ch._series[i]
        for k in ("xerr_col", "yerr_col", "xerr", "yerr"):
            s.pop(k, None)
    _finish(ch)


def set_labels(ch, series, texts):
    pairs = (list(zip(series, texts)) if len(texts) > 1
             else [(i, texts[0]) for i in series])
    for i, t in pairs:
        s = ch._series[i]
        s["label"] = t
        if hasattr(s.get("artist"), "set_label"):
            s["artist"].set_label(t)
    ch._install_legend()
    ch._canvas.draw_idle()


def set_header(ch, on):
    ch._header_row = bool(on)
    if on:
        ch._apply_header_labels()
    ch._canvas.draw_idle()


# ── ribbon glue ────────────────────────────────────────────────────

def _run(win, label, fn, need_cells=True):
    """Run *fn(ch, series, cols, rows)* as one undo step."""
    from .chart_ribbon import edit_chart
    sheet, ch = target(win)
    if ch is None:
        win._status_msg("Select a chart first", 2000)
        return
    cols, rows = picked(sheet)
    if need_cells and not cols:
        win._status_msg("Select the column(s) in the sheet first", 3000)
        return
    series = _chosen(win, ch)
    edit_chart(win, sheet, ch, label,
               lambda c: fn(c, series, cols, rows))
    refresh(win)


def _labels_from_cells(win):
    sheet, ch = target(win)
    if ch is None:
        return
    texts = []
    for rng in sheet.table.selectedRanges():
        for r in range(rng.topRow(), rng.bottomRow() + 1):
            for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                t = sheet.cell_text(r, c).strip()
                if t:
                    texts.append(t)
    if not texts:
        win._status_msg("Select the cell(s) holding the name", 3000)
        return
    _run(win, "Series Label",
         lambda c, series, _cols, _rows: set_labels(c, series, texts),
         need_cells=False)


def _remove(win):
    sheet, ch = target(win)
    if ch is None:
        return
    series = _chosen(win, ch)
    if len(series) != 1:
        win._status_msg("Pick the series to remove", 2000)
        return
    _run(win, "Remove Series",
         lambda c, s, _cols, _rows: remove_series(c, s[0]),
         need_cells=False)


def _header(win, on):
    sheet, ch = target(win)
    if ch is None or bool(getattr(ch, "_header_row", False)) == on:
        return
    _run(win, "First Row Is a Header",
         lambda c, _s, _cols, _rows: set_header(c, on), need_cells=False)


def _boxed(label, widget):
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(4)
    lab = QLabel(label)
    h.addWidget(lab)
    h.addWidget(widget)
    return box


def build(rb, b, w) -> None:
    from .chart_ribbon import _key
    tab = rb.add_tab("Chart Data")
    w._data_series = QComboBox()
    w._data_series.setFixedWidth(150)
    w._data_series.setFocusPolicy(Qt.NoFocus)
    w._data_series.setProperty("tip_key", "Chart Data Series")
    w._data_header = QCheckBox("First row is a header")
    w._data_header.setFocusPolicy(Qt.NoFocus)
    w._data_header.setProperty("tip_key", "Chart Data Header")
    w._data_header.toggled.connect(lambda on: _header(w, on))
    tab.add_group("Series", large=[
        _key(b.act("Add\nSeries", add_series_icon(), lambda: _run(
            w, "Add Series", add_series)), "Chart Data Add Series")],
        rows=[[_boxed("Series", w._data_series)],
              [_key(b.act("Remove Series", remove_series_icon(),
                          lambda: _remove(w)), "Chart Data Remove")],
              [w._data_header]])
    tab.add_group("Values", large=[
        _key(b.act("X\nRange", x_range_icon(), lambda: _run(
            w, "X Range", set_x)), "Chart Data X Range"),
        _key(b.act("Y\nRange", y_range_icon(), lambda: _run(
            w, "Y Range", set_y)), "Chart Data Y Range")])
    tab.add_group("Error Bars", large=[
        _key(b.act("X\nError", error_icon("x"), lambda: _run(
            w, "X Error", lambda c, s, cols, _r: set_errors(
                c, s, cols, "x"))), "Chart Data X Error"),
        _key(b.act("Y\nError", error_icon("y"), lambda: _run(
            w, "Y Error", lambda c, s, cols, _r: set_errors(
                c, s, cols, "y"))), "Chart Data Y Error")],
        rows=[[_key(b.act("No Error Bars", error_icon("y", none=True),
                          lambda: _run(w, "No Error Bars",
                                       lambda c, s, _cols, _r:
                                       clear_errors(c, s),
                                       need_cells=False)),
                    "Chart Data No Errors")]])
    tab.add_group("Label", large=[
        _key(b.act("Label\nfrom Cell", label_icon(),
                   lambda: _labels_from_cells(w)), "Chart Data Label")])
    w._data_ribbon = tab
    rb.setTabVisible(rb.indexOf(tab), False)
    rb.tabBar().setTabTextColor(rb.indexOf(tab), QColor(GREEN))
    w._data_ribbon_shown = False


def refresh(win) -> None:
    """Put the target chart's series and header state on the tab."""
    _sheet, ch = target(win)
    if ch is None or not hasattr(win, "_data_series"):
        return
    combo = win._data_series
    keep = combo.currentIndex()
    names = [ALL] + [ch._series[i].get("label", "")
                     for i in _series_rows(ch)]
    if names != [combo.itemText(i) for i in range(combo.count())]:
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(names)
        combo.setCurrentIndex(keep if 0 <= keep < len(names) else 0)
        combo.blockSignals(False)
    win._data_header.blockSignals(True)
    win._data_header.setChecked(bool(getattr(ch, "_header_row", False)))
    win._data_header.blockSignals(False)


def update(win) -> None:
    """Remember the selected chart; show the tab while it is reachable."""
    rb = getattr(win, "_ribbon", None)
    tab = getattr(win, "_data_ribbon", None)
    if rb is None or tab is None:
        return
    from .chart_ribbon import _slot, selected_chart
    try:
        sheet, ch = selected_chart(win)
    except RuntimeError:
        return
    if ch is not None:
        if (getattr(win, "_data_sheet", None) is not sheet
                or getattr(win, "_data_slot", None) != _slot(ch)):
            win._data_series.setCurrentIndex(0)
        win._data_sheet, win._data_slot = sheet, _slot(ch)
    # Shown while a chart is selected, like Chart Design; kept while
    # the tab is open, where picking cells for a range deselects it.
    show = target(win)[1] is not None and (
        ch is not None or rb.currentWidget() is tab)
    if show:
        refresh(win)
    if show == win._data_ribbon_shown:
        return
    win._data_ribbon_shown = show
    was_open = rb.currentWidget() is tab
    rb.setTabVisible(rb.indexOf(tab), show)
    if was_open and not show:
        rb.setCurrentIndex(0)
