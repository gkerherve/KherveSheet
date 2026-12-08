"""A formula cell shows its formula in the bar and is edited as its
formula when double-clicked.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_formula_in_bar_and_editor():
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.ai_tools import AiToolExecutor
    w = MainWindow()
    w.show()
    s = w._active_sheet()
    t = s.table
    ex = AiToolExecutor(w)
    ex.execute("write_cells", {"sheet_name": "Sheet1", "range": "B2:B3",
                               "values": [[2], [3]]})
    ex.execute("set_formula", {"sheet_name": "Sheet1", "cell": "H17",
                               "formula": "=SUM(B2:B3)"})
    s._formula_entry_cell = (16, 7)          # a left-over entry state
    t.setCurrentCell(0, 0)
    t.setCurrentCell(16, 7)
    assert s._formula_bar.text() == "=SUM(B2:B3)"
    t.editItem(t.item(16, 7))
    QTest.qWait(20)
    ed = s._find_inline_editor()
    assert ed.text() == "=SUM(B2:B3)"
    ed.setText("=SUM(B2:B3)*2")
    QTest.keyClick(ed, Qt.Key_Return)
    QTest.qWait(20)
    assert s._cell_formulas[(16, 7)] == "=SUM(B2:B3)*2"
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
