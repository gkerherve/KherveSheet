"""Button dialog: the target cell can be picked with a click on the grid.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_click_on_grid_fills_target():
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.cell_buttons import ButtonDialog
    w = MainWindow()
    w.show()
    dlg = ButtonDialog(w)
    dlg.show()
    dlg.pick_cell(dlg._target)
    assert not dlg.isVisible()
    t = w._active_sheet().table
    r = t.visualRect(t.model().index(3, 2)).center()   # C4
    QTest.mouseClick(t.viewport(), Qt.LeftButton, pos=r)
    assert dlg._target.text() == "C4"
    assert dlg.isVisible()
    dlg.close()
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
