"""Checkboxes: ticked reads as 1, empty as 0; the ribbon button lights up
on a checkbox cell and takes the checkbox off; Ctrl+Z puts it back.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_checkbox_value_highlight_and_remove():
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtTest import QTest
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet import insert_ops
    w = MainWindow()
    w.show()
    s = w._active_sheet()
    t = s.table
    t.setCurrentCell(0, 0)
    w._insert_checkbox()
    assert insert_ops.has_checkbox(s, 0, 0)
    assert w._checkbox_act.isChecked()
    t.setCurrentCell(0, 1)
    assert not w._checkbox_act.isChecked()
    from khervesheet.ai_tools import AiToolExecutor
    ex = AiToolExecutor(w)
    ex.execute("set_formula", {"sheet_name": "Sheet1", "cell": "B1",
                               "formula": "=A1*10"})
    insert_ops.toggle_checkbox(s, 0, 0)          # tick
    QTest.qWait(20)
    assert ex.execute("read_cells", {"sheet_name": "Sheet1",
                                     "range": "B1"})["values"][0][0] \
        in (10, "10", "10.00")
    t.setCurrentCell(0, 0)
    assert w._checkbox_act.isChecked()
    w._insert_checkbox()                         # click again: removes
    assert not insert_ops.has_checkbox(s, 0, 0)
    assert not w._checkbox_act.isChecked()
    w._undo_stack.undo()
    assert insert_ops.has_checkbox(s, 0, 0)
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
