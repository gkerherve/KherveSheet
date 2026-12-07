"""Format Painter on charts: the next chart clicked takes the look of the
selected one and keeps its own data, titles and place; Ctrl+Z undoes it.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

S = "Sheet1"


@pytest.fixture
def win():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.ai_tools import AiToolExecutor
    w = MainWindow()
    w.resize(1400, 860)
    w.show()
    ex = AiToolExecutor(w)
    def ex_ok(name, args):
        out = ex.execute(name, args)
        assert "error" not in out, out
    ex_ok("write_cells", {"sheet_name": S, "range": "A1:C6", "values": [
        ["x", "y", "z"], [1, 2, 5], [2, 4, 3], [3, 9, 8], [4, 16, 1],
        [5, 25, 7]]})
    ex_ok("insert_chart", {
        "sheet_name": S, "chart_type": "Scatter", "x_range": "A2:A6",
        "y_range": "B2:B6", "title": "Source", "x_label": "Time",
        "y_label": "Signal", "position": "E2"})
    ex_ok("configure_axis", {"sheet_name": S, "chart_index": 0,
                                  "axis": "x", "scale": "log",
                                  "limit_auto": False, "limit_min": 0.5,
                                  "limit_max": 9})
    ex_ok("style_chart", {"sheet_name": S, "chart_index": 0,
                               "preset": "dark",
                               "legend": {"loc": "upper left"},
                               "grid": True, "title_size": 15,
                               "tick_size": 7,
                               "series": [{"index": 0, "color": "#d62728",
                                           "marker": "s",
                                           "markersize": 9}]})
    win_src = w._active_sheet()._charts[0]
    win_src.resize(win_src.width() + 120, win_src.height() + 60)
    ex_ok("insert_chart", {
        "sheet_name": S, "chart_type": "Line", "x_range": "A2:A6",
        "y_range": "C2:C6", "title": "Target", "x_label": "Depth",
        "y_label": "Counts", "position": "E20"})
    yield w
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()


def _paint(w):
    from PyQt5.QtTest import QTest
    from khervesheet.ribbon_home import _format_painter
    src, dst = w._active_sheet()._charts
    src._select()
    _format_painter(w)
    dst._select()
    QTest.qWait(50)
    return w._active_sheet()._charts


def test_target_takes_the_look_and_keeps_its_content(win):
    src0, dst0 = win._active_sheet()._charts
    before = dst0.to_dict()
    want = src0.to_dict()
    _src, dst = _paint(win)
    got = dst.to_dict()
    assert got["look"] == want["look"]                     # preset
    assert got["look"]["grid"] == "both" and got["look"]["title_size"] == 15
    assert dst._ax.title.get_fontsize() == 15
    assert got["xscale"] == "log"
    assert got["axis_props"]["x"]["scale"] == "log"
    assert got["series"][0]["color"] == "#d62728"
    assert got["series"][0]["marker"] == "s"
    # Its own content.
    for k in ("title", "xlabel", "ylabel", "pos_x", "pos_y", "y_cols"):
        assert got[k] == before[k], k
    # The size is the source's.
    assert (got["width"], got["height"]) == (want["width"], want["height"])
    assert got["series"][0]["plot_type"] == "Line"
    assert got["series"][0]["y"] == before["series"][0]["y"]
    # The source's fixed limits are not copied.
    assert got["axis_props"]["x"].get("limit_min") != 0.5


def test_undo_puts_the_old_look_back(win):
    before = win._active_sheet()._charts[1].to_dict()
    _paint(win)
    win._undo_stack.undo()
    assert win._active_sheet()._charts[1].to_dict() == before
    win._undo_stack.redo()
    assert win._active_sheet()._charts[1].to_dict()["look"] == \
        win._active_sheet()._charts[0].to_dict()["look"]


def test_esc_puts_the_painter_down(win):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from khervesheet.ribbon_home import _format_painter
    src, dst = win._active_sheet()._charts
    before = dst.to_dict()
    src._select()
    _format_painter(win)
    QTest.keyClick(win, Qt.Key_Escape)
    dst._select()
    QTest.qWait(50)
    assert win._active_sheet()._charts[1].to_dict() == before

