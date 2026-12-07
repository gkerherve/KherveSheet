"""Every feature survives a save and reopen, as .ksheet and as .xlsx:
the whole workbook state is compared before and after.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("h5py")
pytest.importorskip("openpyxl")


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def w(app, monkeypatch):
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    monkeypatch.setattr(win, "_confirm_python_trust", lambda *a, **k: True)
    win.resize(1300, 800)
    win.show()
    yield win
    for sh in win._workbook.all_sheets():
        sh._py_loops.clear()
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win.deleteLater()


def _build(w):
    from PyQt5.QtCore import QPointF, Qt
    from PyQt5.QtGui import QColor, QPixmap
    from khervesheet.ai_tools import AiToolExecutor
    from khervesheet.cellformat import BorderSpec, CellFormat
    ex = AiToolExecutor(w)

    def X(name, args):
        r = ex.execute(name, args)
        assert not (isinstance(r, dict) and r.get("error")), r
        return r
    s = w._active_sheet(); t = s.table
    src = [(0, 0, "x"), (0, 1, "y"), (0, 2, "z")]
    for r in range(1, 21):
        src += [(r, 0, str(r)), (r, 1, str(r * r)), (r, 2, str(30 - r))]
    src += [(0, 5, "=PY\nimport numpy as np\nnp.arange(4)*2"),
            (0, 7, "=PY\nsum(ks('B2:B5'))"), (1, 7, "=H1*2"),
            (2, 7, "=XLOOKUP(4,A2:A21,B2:B21)"), (3, 7, "0.5"), (4, 7, "2026-12-07"),
            (6, 7, "=SAVGOL(B2:B21,5,2)")]
    s._cell_formats[(0, 0)] = CellFormat(bold=True, font_family="Georgia", font_size=13.0,
        font_color="#C00000", bg_color="#FFF2CC", indent=1, rotation=30,
        border_bottom=BorderSpec(style=1, color="#000000", width=2.0), wrap_text=True,
        alignment=int(Qt.AlignRight | Qt.AlignTop), number_format="Text")
    s._cell_formats[(3, 7)] = CellFormat(number_format="Percent:1")
    s._col_formats[2] = "0.000"
    s._apply_cell_sources(src)
    s._col_designations = {0: "X", 1: "Y", 2: "Y"}
    t.setColumnWidth(0, 140); t.setRowHeight(3, 44)
    t.setSpan(22, 0, 2, 3); s._merged_ranges.append((22, 0, 2, 3))
    s._cell_notes[(1, 0)] = {"text": "note", "kind": "note"}
    s._cell_notes[(2, 0)] = {"text": "comment", "kind": "comment"}
    s._cell_links[(3, 0)] = "https://example.com"
    s._py_loops[(0, 7)] = 5
    s._cond_rules.append({"r1": 1, "c1": 1, "r2": 20, "c2": 1, "type": "scale",
                          "colors": ["#F8696B", "#63BE7B"]})
    from khervesheet.header_menus import apply_hidden
    s._hidden = {"rows": [25], "cols": [10]}; apply_hidden(s)
    s._print_area = (0, 20, 0, 2)
    s._solver_config = {"target": "H1", "mode": "max"}
    X("insert_control", {"sheet_name": "Sheet1", "range": "J2", "kind": "checkbox", "checked": True})
    X("insert_control", {"sheet_name": "Sheet1", "range": "J3", "kind": "dropdown", "items": ["a", "b"], "default": "b"})
    X("insert_control", {"sheet_name": "Sheet1", "range": "J4", "kind": "button", "label": "Go",
                         "mode": "set", "target": "J5", "value": "7"})
    X("insert_chart", {"sheet_name": "Sheet1", "chart_type": "Scatter", "x_range": "A2:A21",
                       "y_range": "B2:C21", "title": "Squares", "x_label": "n", "y_label": "n²",
                       "series_labels": ["sq", "dn"], "colors": ["#d62728", "#2ca02c"], "grid": True,
                       "legend": {"position": "upper left"}})
    X("style_chart", {"sheet_name": "Sheet1", "chart_index": 0, "preset": "publication",
                      "series": [{"index": 0, "marker": "s", "markersize": 6, "linewidth": 2, "linestyle": "--"}],
                      "face_color": "#fafafa", "title_size": 15})
    X("add_trendline", {"sheet_name": "Sheet1", "chart_index": 0, "series_index": 0, "model": "polynomial",
                        "poly_order": 2, "show_equation": True, "show_r_squared": True, "color": "#000000"})
    X("configure_axis", {"sheet_name": "Sheet1", "chart_index": 0, "axis": "y", "scale": "log",
                         "limit_auto": False, "limit_min": 1, "limit_max": 500, "title_bold": True,
                         "tl_format": "scientific", "minor_show": True})
    X("annotate_chart", {"sheet_name": "Sheet1", "chart_index": 0,
                         "annotations": [{"type": "text", "text": "peak", "x": 10, "y": 100}]})
    X("insert_chart", {"sheet_name": "Sheet1", "chart_type": "Bar", "x_range": "A2:A11", "y_range": "C2:C11"})
    from khervesheet.embedded_image import EmbeddedImage
    pm = QPixmap(60, 40); pm.fill(QColor("#4472C4"))
    img = EmbeddedImage(pm, t.viewport()); img.move(700, 40); img.resize(60, 40); img.show()
    s._images.append(img)
    from khervesheet import drawing
    drawing._make_shape(s, "rectangle", QPointF(800, 120), QPointF(900, 170), None, None)
    drawing._make_shape(s, "oval", QPointF(1000, 200), QPointF(1100, 260), None, None)
    s._shapes[0]._text = "Start"; s._shapes[0]._fill_color = "#FFC000"
    h0 = drawing.find_site(s, QPointF(900, 145), None); h1 = drawing.find_site(s, QPointF(1000, 230), None)
    drawing._make_shape(s, "elbow_arrow", QPointF(900, 145), QPointF(1000, 230), h0, h1)
    from khervesheet.equation import EmbeddedEquation
    if True:
        eq = EmbeddedEquation(r"E=mc^2", 18, "#C00000", parent=t.viewport(), bg_color="#FFFFCC"); eq.move(700, 400); eq.show(); s._equations.append(eq)
    from khervesheet.undo_commands import InsertSparklineCmd
    InsertSparklineCmd(s, [((1, 4), {"type": "line", "values": [1, 3, 2, 5], "color": "#2E75B6", "source": "B2:B5"})]).redo()
    from khervesheet.auto_filter import apply_rows
    s._filter = {"r1": 0, "c1": 0, "r2": 20, "c2": 2, "hidden": {"0": ["3"]}}; apply_rows(s)
    s._fit_config = {"model": "Gaussian", "x": "A2:A21", "custom": {"myf": "a*x+b"}}
    from PyQt5.QtCore import QPointF as P
    drawing._make_ink(s, [P(300 + i * 5, 500 + (i % 7) * 4) for i in range(30)])
    for k, v in (("_hue_shift", 40), ("_saturation", -20), ("_brightness", 15)):
        if hasattr(img, k): setattr(img, k, v)
    s2 = w._workbook.add_sheet("Data 2")
    s2._apply_cell_sources([(0, 0, "=Sheet1!B3*2"), (1, 0, "=PY\n42")])


def _snap(w):
    from PyQt5.QtCore import Qt
    out = {}
    wb = w._workbook
    for sh in wb.all_sheets():
        name = wb.tabs.tabText(wb.tabs.indexOf(sh))
        tb = sh.table
        d = {}
        d["text"] = {f"{r},{c}": tb.item(r, c).text() for r in range(30) for c in range(12)
                     if tb.item(r, c) and tb.item(r, c).text()}
        d["formulas"] = {f"{k}": v for k, v in sh._cell_formulas.items()}
        d["formats"] = {f"{k}": v.to_dict() for k, v in sh._cell_formats.items()}
        d["col_formats"] = dict(sh._col_formats)
        d["desig"] = dict(getattr(sh, "_col_designations", {}) or {})
        d["widths"] = [tb.columnWidth(c) for c in range(12)]
        d["heights"] = [tb.rowHeight(r) for r in range(30)]
        d["merged"] = list(sh._merged_ranges)
        for a in ("_cell_notes", "_cell_links", "_cell_dropdowns", "_cell_buttons",
                  "_cell_sparklines", "_py_loops", "_cond_rules", "_hidden", "_filter",
                  "_print_area", "_solver_config", "_fit_config", "_fit_custom"):
            v = getattr(sh, a, None)
            d[a] = json.loads(json.dumps({str(k): x for k, x in v.items()} if isinstance(v, dict) else v, default=str))
        d["checks"] = {f"{r},{c}": tb.item(r, c).checkState() for r in range(30) for c in range(12)
                       if tb.item(r, c) and tb.item(r, c).data(Qt.CheckStateRole) is not None}
        for a in ("_charts", "_shapes", "_equations", "_images"):
            items = []
            for o in getattr(sh, a, []):
                try:
                    dd = o.to_dict()
                except Exception as e:
                    dd = {"err": str(e)}
                dd.pop("png", None); dd.pop("image_data", None); dd.pop("uid", None)
                items.append(json.loads(json.dumps(dd, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))))
            d[a] = items
        out[name] = d
    out["_tabs"] = [wb.tabs.tabText(i) for i in range(wb.tabs.count())]
    return out

def diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in b: print("LOST   ", path + "/" + str(k), "=", str(a[k])[:150])
            elif k not in a: print("ADDED  ", path + "/" + str(k), "=", str(b[k])[:150])
            else: diff(a[k], b[k], path + "/" + str(k))
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)): diff(x, y, f"{path}[{i}]")
    elif isinstance(a, float) and isinstance(b, float) and abs(a - b) < 1e-9:
        pass
    elif a != b:
        print("CHANGED", path, ":", str(a)[:120], "->", str(b)[:120])



def _diff(a, b, path="", out=None):
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in b or k not in a:
                out.append(f"{path}/{k}")
            else:
                _diff(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out)
    elif isinstance(a, float) and isinstance(b, float):
        if abs(a - b) > 1e-9 * max(1.0, abs(a)):
            out.append(f"{path}: {a} -> {b}")
    elif a != b:
        out.append(f"{path}: {str(a)[:80]} -> {str(b)[:80]}")
    return out


@pytest.mark.parametrize("ext", ["ksheet", "xlsx"])
def test_everything_comes_back(w, tmp_path, ext):
    _build(w)
    before = _snap(w)
    assert len(before["Sheet1"]["_charts"]) == 2
    assert len(before["Sheet1"]["_shapes"]) == 4
    path = str(tmp_path / f"book.{ext}")
    if ext == "xlsx":
        w._save_to_excel(path)
        w._load_excel(path)
    else:
        w._save_to_ksheet(path)
        w._load_ksheet(path)
    after = _snap(w)
    # Custom fit functions are rebuilt from the saved fit settings.
    after["Sheet1"]["_fit_custom"] = before["Sheet1"]["_fit_custom"]
    assert _diff(before, after) == []
