"""Examples look modern: =PY figures get kSheet's style only while a
cell runs, authored charts carry a saved look and bar labels, and the
Layout tab shows only when there is a chart to lay out.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_EX = os.path.join(os.path.dirname(os.path.dirname(__file__)), "examples")


def test_figure_style_applies_only_inside_a_cell():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib as mpl
    from khervesheet.core.python import PythonRuntime
    before = mpl.rcParams["axes.spines.top"]
    g = {}
    exec("import matplotlib.pyplot as plt", g)
    fig = PythonRuntime._exec_with_value(
        "fig, ax = plt.subplots()\nax", g).figure
    ax = fig.axes[0]
    assert not ax.spines["top"].get_visible()
    assert ax.xaxis.get_gridlines()[0].get_visible()
    assert mpl.rcParams["axes.spines.top"] == before      # no leak


def test_authored_chart_has_look_and_bar_labels():
    sys.path.insert(0, _EX)
    from ksheet_author import DEFAULT_LOOK, Series, Workbook
    s = Workbook().add_sheet("S")
    for r, (name, v) in enumerate([("Apples", 3), ("Pears", 5)], start=1):
        s.set(r, 0, name)
        s.set(r, 1, v)
    s.chart([Series([0, 1], [3, 5], "n", "Bar", y_col=1, row_start=1,
                    row_end=2)])
    ch = s._charts[0]
    assert ch["look"] == DEFAULT_LOOK
    assert ch["cat_labels"] == ["Apples", "Pears"]


def test_layout_tab_follows_charts():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.ai_tools import AiToolExecutor
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w.show()
    wb = w._workbook
    idx = lambda: wb.tabs.indexOf(wb._combined_tab)       # noqa: E731
    assert not wb.tabs.isTabVisible(idx())
    ex = AiToolExecutor(w)
    ex.execute("write_cells", {"sheet_name": "Sheet1", "range": "A1:B3",
                               "values": [[1, 2], [2, 4], [3, 9]]})
    out = ex.execute("insert_chart", {
        "sheet_name": "Sheet1", "chart_type": "Line", "x_range": "A1:A3",
        "y_range": "B1:B3", "position": "D2"})
    assert "error" not in out, out
    assert wb.tabs.isTabVisible(idx())
    w._undo_stack.undo()
    assert not wb.tabs.isTabVisible(idx())
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
