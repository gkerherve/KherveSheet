"""The Layout tab outlines its figure on a grey pasteboard, on screen only.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _framed(app, w, h):
    from matplotlib.figure import Figure
    from khervesheet import plot_layout as pl

    fig = Figure(figsize=(w / 96, h / 96), dpi=100)
    fig.add_subplot(111).plot([0, 1], [0, 1])
    canvas = pl._FramedCanvas(fig)
    canvas.setFixedSize(w, h)
    board = pl._Pasteboard(canvas)
    board.resize(w + 200, h + 200)
    board.show()
    app.processEvents()
    return pl, fig, canvas, board


def test_canvas_edge_is_outlined(app):
    pl, _fig, canvas, board = _framed(app, 300, 200)
    img = canvas.grab().toImage()
    edge = pl._figure_edge_color().rgb()
    for x, y in [(0, 100), (299, 100), (150, 0), (150, 199)]:
        assert img.pixel(x, y) == edge
    board.close()


def test_pasteboard_surrounds_centred_canvas(app):
    pl, _fig, canvas, board = _framed(app, 300, 200)
    g = canvas.geometry()
    assert g.left() >= pl._PASTEBOARD_MARGIN
    assert g.top() >= pl._PASTEBOARD_MARGIN
    assert abs(g.center().x() - board.width() // 2) <= 1
    img = board.grab().toImage()
    assert img.pixel(5, 5) == pl._pasteboard_color().rgb()
    board.close()


def test_frame_not_in_export(app, tmp_path):
    from PyQt5.QtGui import QImage
    _pl, fig, _canvas, board = _framed(app, 300, 200)
    path = str(tmp_path / "out.png")
    fig.savefig(path, dpi=100)
    img = QImage(path)
    # The figure's own corner stays white: no outline is baked in.
    assert img.pixelColor(0, 0).name() == "#ffffff"
    assert img.pixelColor(img.width() - 1, img.height() - 1).name() \
        == "#ffffff"
    board.close()
