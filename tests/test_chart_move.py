"""Embedded charts move like Excel's: press anywhere, drag, one undo step.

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
def chart(app, monkeypatch):
    from khervesheet.mainwindow import MainWindow
    from khervesheet.graph import EmbeddedChart
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    win.resize(1200, 900)
    win.show()
    sheet = win._workbook.current_sheet()
    ch = EmbeddedChart(np.arange(1.0, 5.0), np.arange(1.0, 5.0) ** 2, "B",
                       "Line", sheet, sheet.table.viewport())
    sheet._charts.append(ch)
    ch.setGeometry(50, 50, 420, 300)
    ch.show()
    ch._canvas.draw()
    app.processEvents()
    yield win, sheet, ch
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win.deleteLater()


def _send(widget, etype, pos, buttons, origin=None):
    """Deliver a real QMouseEvent (QTest.mouseMove sends none offscreen).

    *origin* is the widget's global top-left when the press happened, so
    the pointer's global position stays put while the widget moves."""
    from PyQt5.QtCore import Qt, QEvent
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtWidgets import QApplication
    button = Qt.NoButton if etype == QEvent.MouseMove else Qt.LeftButton
    gpos = (origin + pos) if origin is not None else widget.mapToGlobal(pos)
    local = widget.mapFromGlobal(gpos)
    ev = QMouseEvent(etype, local, gpos, button,
                     buttons, Qt.NoModifier)
    QApplication.sendEvent(widget, ev)


def _plot_centre(ch):
    from PyQt5.QtCore import QPoint
    bbox = ch._ax.get_window_extent(ch._canvas.get_renderer())
    dpr = ch._canvas.devicePixelRatio()
    cx = (bbox.x0 + bbox.x1) / 2 / dpr
    cy = ch._canvas.height() - (bbox.y0 + bbox.y1) / 2 / dpr
    p = QPoint(int(cx), int(cy))
    assert ch._in_axes_area(p)
    return p


def test_drag_from_plot_area_moves_and_undoes(chart, app):
    from PyQt5.QtCore import Qt, QPoint, QEvent
    win, sheet, ch = chart
    canvas = ch._canvas
    start = _plot_centre(ch)
    before = ch.pos()
    org = canvas.mapToGlobal(QPoint(0, 0))
    _send(canvas, QEvent.MouseButtonPress, start, Qt.LeftButton, org)
    for step in (2, 20, 60):
        _send(canvas, QEvent.MouseMove, start + QPoint(step, step // 2),
              Qt.LeftButton, org)
        app.processEvents()
    end = start + QPoint(60, 30)
    _send(canvas, QEvent.MouseButtonRelease, end, Qt.NoButton, org)
    app.processEvents()
    assert ch.pos() == before + QPoint(60, 30)
    stack = sheet._undo_stack
    assert stack.undoText() == "Move chart"
    stack.undo()
    assert ch.pos() == before
    stack.redo()
    assert ch.pos() == before + QPoint(60, 30)


def test_click_without_moving_does_not_move(chart, app):
    from PyQt5.QtCore import Qt, QPoint, QEvent
    win, sheet, ch = chart
    start = _plot_centre(ch)
    before, depth = ch.pos(), sheet._undo_stack.count()
    _send(ch._canvas, QEvent.MouseButtonPress, start, Qt.LeftButton)
    _send(ch._canvas, QEvent.MouseMove, start + QPoint(1, 1), Qt.LeftButton)
    _send(ch._canvas, QEvent.MouseButtonRelease, start + QPoint(1, 1),
          Qt.NoButton)
    app.processEvents()
    assert ch.pos() == before
    assert sheet._undo_stack.count() == depth
    assert sheet._selected_chart is ch
