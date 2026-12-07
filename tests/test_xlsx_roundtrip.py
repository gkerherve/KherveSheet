"""An .xlsx written by kSheet comes back whole: values at full precision,
number formats, notes, links, dropdowns, conditional formats, merges,
sizes, =PY cells, charts (native or pictured), pictures, shapes and
glued connectors — and the parts Excel itself holds also come back
without kSheet's hidden layer.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os
import zipfile
import xml.etree.ElementTree as ET

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
openpyxl = pytest.importorskip("openpyxl")


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    monkeypatch.setattr(win, "_confirm_python_trust", lambda *a, **k: True)
    win.resize(1300, 800)
    win.show()
    yield win
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win.deleteLater()


def _build(win):
    from PyQt5.QtCore import QPointF, Qt
    from PyQt5.QtGui import QColor, QPixmap
    from PyQt5.QtWidgets import QTableWidgetSelectionRange
    from khervesheet import drawing
    from khervesheet.cellformat import CellFormat
    from khervesheet.embedded_image import EmbeddedImage
    s = win._active_sheet()
    t = s.table
    s._cell_formats[(1, 1)] = CellFormat(number_format="Percentage")
    s._cell_formats[(2, 1)] = CellFormat(number_format="Date:%Y-%m-%d")
    s._cell_formats[(3, 0)] = CellFormat(indent=2, rotation=45,
                                         alignment=int(Qt.AlignRight))
    s._col_formats[3] = "0.0"
    src = [(0, 0, "Title"), (1, 1, "0.125"), (2, 1, "2026-12-07"),
           (3, 1, "3.14159265358979"), (1, 3, "1.25"), (2, 3, "2.5"),
           (3, 3, "=D2+D3"), (4, 3, "=XLOOKUP(2.5,D2:D3,D2:D3)"),
           (5, 0, "=PY\n6*7"), (12, 0, "x"), (12, 1, "y")]
    src += [(13 + r, c, str(v)) for r in range(10)
            for c, v in ((0, r), (1, r * r))]
    s._apply_cell_sources(src)
    t.setSpan(0, 3, 1, 3)
    s._merged_ranges.append((0, 3, 1, 3))
    t.setColumnWidth(0, 150)
    s._cell_notes[(1, 0)] = {"text": "A note", "kind": "note"}
    s._cell_links[(2, 0)] = "https://example.com"
    s._cell_dropdowns[(11, 0)] = ["Red", "Green", "Blue"]
    s._cond_rules.append({"r1": 13, "c1": 1, "r2": 22, "c2": 1,
                          "type": "gt", "v1": 20, "fill": "#FFC7CE"})
    for kind, x in (("Scatter", 420), ("Violin", 820)):
        t.clearSelection()
        t.setRangeSelected(QTableWidgetSelectionRange(12, 0, 22, 1), True)
        win.plot_from_sheet(s, kind)
        s._charts[-1].move(x, 300)
        s._charts[-1].resize(380, 260)
    pm = QPixmap(80, 60)
    pm.fill(QColor("#4472C4"))
    img = EmbeddedImage(pm, t.viewport())
    img.move(600, 40)
    img.resize(80, 60)
    s._images.append(img)
    drawing._make_shape(s, "rectangle", QPointF(700, 120),
                        QPointF(800, 170), None, None)
    drawing._make_shape(s, "oval", QPointF(950, 200), QPointF(1050, 260),
                        None, None)
    s._shapes[0]._text = "Start"
    h0 = drawing.find_site(s, QPointF(800, 145), None)
    h1 = drawing.find_site(s, QPointF(950, 230), None)
    drawing._make_shape(s, "elbow_arrow", QPointF(800, 145),
                        QPointF(950, 230), h0, h1)
    return s


def _state(s):
    def kinds(c):
        return [sr.get("plot_type") for sr in c.to_dict()["series"]]
    return {
        "charts": [(c.geometry().getRect(), kinds(c)) for c in s._charts],
        "images": [i.geometry().getRect() for i in s._images],
        "shapes": [(x._shape_type, x._text, x.geometry().getRect(),
                    [g[1] if g else None for g in x._glue])
                   for x in s._shapes],
    }


@pytest.fixture
def saved(window, tmp_path):
    s = _build(window)
    before = _state(s)
    path = str(tmp_path / "book.xlsx")
    window._save_to_excel(path)
    return window, path, before


def test_file_is_plain_excel(saved):
    _win, path, _ = saved
    wb = openpyxl.load_workbook(path)
    ws = wb["Sheet1"]
    assert wb["kSheet_data"].sheet_state == "veryHidden"
    assert ws["B2"].value == 0.125 and ws["B2"].number_format == "0.00%"
    assert ws["B3"].value.year == 2026
    assert ws["B4"].value == pytest.approx(3.14159265358979, abs=1e-14)
    assert ws["D4"].value == "=D2+D3"
    assert ws["D5"].value.startswith("=_xlfn.XLOOKUP(")
    assert ws["A6"].value == 42                      # =PY's value
    assert ws["A4"].alignment.indent == 2
    assert ws["A2"].comment.text == "A note"
    assert ws["A3"].hyperlink.target == "https://example.com"
    assert len(ws._charts) == 1                      # the Violin: picture
    # Shapes are real DrawingML shapes; the connector is glued to them.
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("xl/drawings/drawing1.xml")
    root = ET.fromstring(xml)                        # well-formed
    tags = [e.tag.split("}")[-1] for e in root.iter()]
    assert tags.count("sp") == 2 and tags.count("cxnSp") == 1
    assert "stCxn" in tags and "endCxn" in tags


def test_round_trip(saved):
    win, path, before = saved
    win._load_excel(path)
    s = win._active_sheet()
    t = s.table
    assert t.item(1, 1).text() == "12.50%"
    assert s._cell_formats[(1, 1)].number_format == "Percentage"
    assert s._cell_formulas[(4, 3)] == "=XLOOKUP(2.5,D2:D3,D2:D3)"
    assert s._cell_formulas[(5, 0)].startswith("=PY")
    assert s._col_formats == {3: "0.0"}
    assert s._merged_ranges == [(0, 3, 1, 3)]
    assert t.columnWidth(0) == 150
    assert s._cell_notes[(1, 0)]["text"] == "A note"
    assert s._cell_links[(2, 0)] == "https://example.com"
    assert s._cell_dropdowns[(11, 0)] == ["Red", "Green", "Blue"]
    assert s._cond_rules[0]["type"] == "gt"
    assert _state(s) == before


def test_without_the_layer(saved, monkeypatch):
    """What Excel itself holds is enough for charts, pictures, shapes."""
    from khervesheet import xlsx_layer
    win, path, before = saved
    monkeypatch.setattr(xlsx_layer, "read", lambda book: None)
    win._load_excel(path)
    s = win._active_sheet()
    after = _state(s)
    assert after["shapes"] == before["shapes"]
    assert len(s._charts) == 1 and s._charts[0].geometry().getRect() \
        == before["charts"][0][0]
    # The violin comes back as its picture, beside the image.
    assert len(after["images"]) == 2
    assert s._cell_formulas[(3, 3)] == "=D2+D3"
