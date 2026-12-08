"""The Curve Fitting examples open, fit and show ONE plot that covers
nothing: each file is opened in the app, its =PY fit runs, and the plot
must sit clear of every filled cell, with the fit's R² written back.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import glob
import os

import pytest

_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))), "examples", "python", "Curve Fitting")
_FILES = sorted(glob.glob(os.path.join(_DIR, "*.ksheet")))

pytest.importorskip("lmfit")
pytest.importorskip("h5py")


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_folder_has_the_examples():
    assert len(_FILES) >= 7


@pytest.mark.parametrize("path", _FILES,
                         ids=[os.path.basename(p) for p in _FILES])
def test_fit_example_runs_with_one_clear_plot(app, path, monkeypatch):
    from PyQt5.QtCore import QRect
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    monkeypatch.setattr(w, "_add_recent", lambda _p: None)
    monkeypatch.setattr(w, "_confirm_python_trust", lambda *a, **k: True)
    w.resize(1700, 1000)
    w.show()
    try:
        assert w._open_path(path, add_recent=False)
        for _ in range(20):
            app.processEvents()
        sh = w._active_sheet()
        t = sh.table
        plots = [i for i in sh._images if i.isVisible()]
        assert len(plots) == 1, "expected exactly one plot"
        assert len(getattr(sh, "_py_figures", {})) == 1
        plot = plots[0].geometry()
        for r in range(t.rowCount()):
            for c in range(t.columnCount()):
                it = t.item(r, c)
                text = it.text() if it is not None else ""
                assert "PYERR" not in text, (r, c, text)
                if not text or (r, c) in sh._py_figures:
                    continue
                cell = QRect(t.columnViewportPosition(c),
                             t.rowViewportPosition(r),
                             t.columnWidth(c), t.rowHeight(r))
                assert not plot.intersects(cell.adjusted(2, 2, -2, -2)), \
                    "plot covers %s%d (%r)" % (chr(65 + c), r + 1, text)
        r2 = float(t.item(3, 8).text())          # Results: R² in I4
        assert 0.98 < r2 <= 1.0
    finally:
        for s in w._workbook.all_sheets():
            s._py_loops.clear()
        if hasattr(w, "_ai_dock"):
            w._ai_dock._backend.shutdown()
        w.deleteLater()
