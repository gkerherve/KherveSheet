"""Scale to Fit: a sheet (or its print area) prints on one page, the
page views agree, and the page setup is saved with the workbook.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_fit_sheet_on_one_page_and_saved(tmp_path):
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.ai_tools import AiToolExecutor
    from khervesheet import page_views as pv
    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    ex = AiToolExecutor(w)
    ex.execute("write_cells", {
        "sheet_name": "Sheet1", "range": "A1:H60",
        "values": [[f"r{i}c{j}" for j in range(8)] for i in range(60)]})
    s = w._active_sheet()
    for c in range(8):
        s.table.setColumnWidth(c, 200)
    pv.set_view(w, pv.PAGE_BREAK)
    o = pv.overlay(w)
    assert o.page_count() > 1
    w._page_setup_state.update(fit="sheet", orientation="landscape")
    pv.refresh(w)
    assert o.page_count() == 1
    pv.set_view(w, pv.NORMAL)
    path = str(tmp_path / "inv.ksheet")
    out = ex.execute("save_workbook", {"path": path})
    assert "error" not in out, out
    w._page_setup_state = {}
    ex.execute("open_workbook", {"path": path,
                                 "discard_unsaved_changes": True})
    QTest.qWait(20)
    assert w._page_setup_state.get("fit") == "sheet"
    assert w._page_setup_state.get("orientation") == "landscape"
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
