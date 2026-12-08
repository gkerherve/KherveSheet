"""Page Layout and Page Break Preview keep drawing pages after page 1
when the grid is scrolled down.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.mark.parametrize("mode", ["PAGE_BREAK", "PAGE_LAYOUT"])
def test_overlay_stays_over_the_view(mode):
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.ai_tools import AiToolExecutor
    from khervesheet import page_views as pv
    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    AiToolExecutor(w).execute("write_cells", {
        "sheet_name": "Sheet1", "range": "A1:B200",
        "values": [[i, i * 2] for i in range(200)]})
    t = w._active_sheet().table
    pv.set_view(w, getattr(pv, mode))
    t.scrollTo(t.model().index(150, 0), t.PositionAtTop)
    QTest.qWait(50)
    o = pv.overlay(w)
    assert o.geometry() == t.viewport().rect()
    assert o.page_count() == 6
    pv.set_view(w, pv.NORMAL)
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
