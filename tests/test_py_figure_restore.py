"""A =PY plot saved in a workbook goes back to its cell on opening, so a
re-run replaces it; old files with stacked copies show only one.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _dict(x, y):
    from PyQt5.QtGui import QPixmap
    from PyQt5.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import base64
    from PyQt5.QtCore import QBuffer, QIODevice
    pm = QPixmap(40, 30)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "PNG")
    return {"pos_x": x, "pos_y": y, "width": 40, "height": 30,
            "data": base64.b64encode(bytes(buf.data())).decode()}


def test_stacked_copies_merge_and_belong_to_the_cell():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    from khervesheet.py_figure_restore import restore_images, _plot_spot
    w = MainWindow()
    w.show()
    s = w._active_sheet()
    s._cell_formulas[(2, 4)] = "=PY\n1"
    x, y = _plot_spot(s, 2, 4)
    s._images = []
    restore_images(s, [_dict(x - 30, y), _dict(x - 30, y),
                       _dict(x - 30, y), _dict(600, 400)],
                   s.table.viewport())
    assert len(s._images) == 2                 # one plot + the other picture
    assert s._py_figures[(2, 4)] in s._images
    # A tagged copy replaces it rather than adding a third.
    d = _dict(x, y)
    d["py_cell"] = [2, 4]
    restore_images(s, [d], s.table.viewport())
    assert len(s._images) == 2
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()
