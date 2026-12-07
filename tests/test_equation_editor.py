"""Insert ▸ Equation and Edit Equation open the Word-style editor shared
with kSlide and kTeX; the grid draws the maths with the same layout, and
an edit is one undoable step.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module", autouse=True)
def app():
    from PyQt5.QtWidgets import QApplication
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def win():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    yield w
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()


def _answer(monkeypatch, latex):
    from khervesheet.mathedit import equation_editor as ee
    seen = {}

    def fake_exec(self):
        seen["initial"] = self.latex()
        self._math.set_latex(latex)
        self._dirty = True                  # as if typed
        return 1
    monkeypatch.setattr(ee.EquationEditorDialog, "exec_", fake_exec)
    return seen


def test_editor_round_trips_latex():
    from khervesheet.mathedit.equation_editor import EquationEditorDialog
    tex = r"x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}"
    assert EquationEditorDialog(None, initial_latex=tex,
                                show_layout=False).latex() == tex


def test_grid_draws_what_mathtext_cannot():
    from khervesheet.equation import render_latex
    pm = render_latex(r"A = \begin{pmatrix} a & b \\ c & d \end{pmatrix}")
    assert pm.height() > 100                      # a real 2-row matrix


def test_the_shipped_maths_font_is_used():
    from khervesheet.mathedit import mathlayout
    assert "Latin Modern" in mathlayout.font_info()["family"]


def test_insert_and_edit_use_the_word_editor(win, monkeypatch):
    seen = _answer(monkeypatch, r"E = mc^2")
    win._insert_equation()
    sheet = win._active_sheet()
    eq = sheet._equations[-1]
    assert eq._latex == "E = mc^2"
    seen = _answer(monkeypatch, r"E^2 = p^2c^2 + m^2c^4")
    eq._open_editor()
    assert seen["initial"] == "E = mc^2"
    assert eq._latex == "E^2 = p^2c^2 + m^2c^4"
    win._undo_stack.undo()
    assert eq._latex == "E = mc^2"
