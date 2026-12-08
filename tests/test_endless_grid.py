"""The grid goes on as far as you scroll, as in Excel.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_rows_and_columns_grow_when_scrolled():
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    t = w._active_sheet().table
    t.setRowCount(30)                 # a small loaded example
    t.setColumnCount(8)
    QTest.qWait(20)
    assert t.rowCount() > 30 and t.columnCount() > 8
    n = t.rowCount()
    sb = t.verticalScrollBar()
    sb.setValue(sb.maximum())
    QTest.qWait(20)
    assert t.rowCount() > n
    c = t.columnCount()
    hb = t.horizontalScrollBar()
    hb.setValue(hb.maximum())
    QTest.qWait(20)
    assert t.columnCount() > c
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
