"""The Chart Data tab sets a chart's X, Y and error columns from the grid.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    win.show()
    yield win
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win.deleteLater()


def _put(sheet, row, col, text):
    from PyQt5.QtWidgets import QTableWidgetItem
    sheet.table.setItem(row, col, QTableWidgetItem(text))


def _select(sheet, r0, c0, r1, c1):
    from PyQt5.QtWidgets import QTableWidgetSelectionRange
    sheet.table.clearSelection()
    sheet.table.setRangeSelected(
        QTableWidgetSelectionRange(r0, c0, r1, c1), True)


@pytest.fixture
def chart(window, app):
    """Sheet: A = x, B = x², C = errors, D = another Y, E = another X;
    a line chart of B against A on rows 1..4 (row 0 holds headers)."""
    from khervesheet.graph import EmbeddedChart
    from khervesheet import chart_ribbon
    sheet = window._workbook.current_sheet()
    for c, h in enumerate("XYEDW"):
        _put(sheet, 0, c, h)
    for r in range(1, 5):
        x = float(r)
        for c, v in enumerate((x, x * x, 0.5 * r, 10 - x, 2 * x)):
            _put(sheet, r, c, repr(v))
    ch = EmbeddedChart(np.arange(1.0, 5.0), np.arange(1.0, 5.0) ** 2, "B",
                       "Line", sheet, sheet.table.viewport(), x_col=0,
                       y_col=1, row_start=1, row_end=4)
    sheet._charts.append(ch)
    ch._select()
    chart_ribbon.update(window)
    app.processEvents()
    return window, sheet, ch


def _live(win):
    from khervesheet import chart_data_ribbon as cd
    return cd.target(win)[1]


def test_tab_shows_with_the_chart_and_stays_for_the_grid(chart):
    from khervesheet import chart_ribbon
    win, sheet, ch = chart
    rb = win._ribbon
    assert rb.isTabVisible(rb.indexOf(win._data_ribbon))
    assert rb.tabText(rb.indexOf(win._data_ribbon)) == "Chart Data"
    # Clicking the grid while the tab is open (picking a range): it stays.
    rb.setCurrentWidget(win._data_ribbon)
    ch._set_selected(False)
    sheet._selected_chart = None
    chart_ribbon.update(win)
    assert rb.isTabVisible(rb.indexOf(win._data_ribbon))
    assert _live(win) is ch
    assert [win._data_series.itemText(i)
            for i in range(win._data_series.count())] == ["All Series", "B"]
    # From any other tab, deselecting the chart hides it.
    rb.setCurrentIndex(0)
    chart_ribbon.update(win)
    assert not rb.isTabVisible(rb.indexOf(win._data_ribbon))


def test_y_error_bars_from_a_column_and_undo(chart):
    from khervesheet import chart_data_ribbon as cd
    win, sheet, ch = chart
    _select(sheet, 1, 2, 4, 2)
    cd._run(win, "Y Error", lambda c, s, cols, _r: cd.set_errors(
        c, s, cols, "y"))
    s = ch._series[0]
    assert s["yerr_col"] == 2
    assert list(s["yerr"]) == [0.5, 1.0, 1.5, 2.0]
    assert s.get("err_artist") is not None
    d = ch.to_dict()
    assert d["series"][0]["yerr"] == [0.5, 1.0, 1.5, 2.0]
    # Undo rebuilds the chart without the error bars.
    win._undo_stack.undo()
    live = _live(win)
    assert live is not None and live._series[0].get("yerr_col") is None
    win._undo_stack.redo()
    live = _live(win)
    assert live._series[0]["yerr_col"] == 2
    assert live._series[0].get("err_artist") is not None


def test_errors_follow_cell_edits(chart):
    from khervesheet import chart_data_ribbon as cd
    win, sheet, ch = chart
    _select(sheet, 1, 2, 4, 2)
    cd._run(win, "X Error", lambda c, s, cols, _r: cd.set_errors(
        c, s, cols, "x"))
    _put(sheet, 2, 2, "9")
    ch._on_data_changed(2)
    assert list(ch._series[0]["xerr"]) == [0.5, 9.0, 1.5, 2.0]
    cd._run(win, "No Error Bars", lambda c, s, _cols, _r:
            cd.clear_errors(c, s), need_cells=False)
    assert ch._series[0].get("xerr") is None
    assert ch._series[0].get("err_artist") is None


def test_x_and_y_range_and_add_series(chart):
    from khervesheet import chart_data_ribbon as cd
    win, sheet, ch = chart
    # Whole column E as X: read on the series' own rows.
    _select(sheet, 0, 4, sheet.row_count() - 1, 4)
    cd._run(win, "X Range", cd.set_x)
    assert list(ch._series[0]["x"]) == [2.0, 4.0, 6.0, 8.0]
    # D as Y (rows 1..4): the "B" label follows the column letter.
    _select(sheet, 1, 3, 4, 3)
    cd._run(win, "Y Range", cd.set_y)
    assert ch._y_cols[0] == 3
    assert list(ch._series[0]["y"]) == [9.0, 8.0, 7.0, 6.0]
    assert ch._series[0]["label"] == "D"
    # Add B back as a second series, X like the first.
    title = ch._ax.get_xlabel()
    ch._ax.set_xlabel("Time")
    _select(sheet, 1, 1, 4, 1)
    cd._run(win, "Add Series", cd.add_series)
    assert len(ch._series) == 2 and ch._y_cols == [3, 1]
    assert list(ch._series[1]["x"]) == [2.0, 4.0, 6.0, 8.0]
    assert ch._ax.get_xlabel() == "Time" != title
    # Remove the new one again.
    win._data_series.setCurrentIndex(2)
    cd._remove(win)
    assert len(ch._series) == 1


def test_label_and_header(chart):
    from khervesheet import chart_data_ribbon as cd
    win, sheet, ch = chart
    _select(sheet, 0, 3, 0, 3)
    cd._labels_from_cells(win)
    assert ch._series[0]["label"] == "D"
    # Header on: the series is named after B's first row ("Y").
    ch._series[0]["y_row_start"] = 0
    cd._header(win, True)
    assert ch._header_row and ch._series[0]["label"] == "Y"


def test_layout_replays_error_bars(app):
    from matplotlib.figure import Figure
    from khervesheet.plot_layout import render_chart
    fig = Figure()
    ax = fig.add_subplot(111)
    d = {"series": [{"x": [1, 2], "y": [3, 4], "label": "s",
                     "plot_type": "Line", "yerr": [0.1, 0.2]}]}
    shim = render_chart(fig, ax, d)
    assert shim._series[0].get("err_artist") is not None
