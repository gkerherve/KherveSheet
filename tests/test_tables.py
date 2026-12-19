"""Excel tables (ListObjects): the Qt-free model and structured
references, the engine, macros, .xlsx files and the desktop window.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

import pytest

from khervesheet.core import tables as T
from khervesheet.core.engine import Workbook


def _sales():
    return T.Table("Sales", 1, 1, 5, 3, columns=["Region", "Qty", "Price"])


@pytest.mark.parametrize("formula,expected", [
    ("=SUM(Sales[Qty])", "=SUM($C$3:$C$6)"),
    ("=Sales[[#Headers],[Qty]]", "=$C$2"),
    ("=SUM(Sales[[Qty]:[Price]])", "=SUM($C$3:$D$6)"),
    ("=[@Qty]*[@Price]", "=$C$4*$D$4"),
    ("=Sales[[#This Row],[Price]]", "=$D$4"),
    ("=SUM(Sales)", "=SUM($B$3:$D$6)"),
    ("=ROWS(Sales[#All])", "=ROWS($B$2:$D$6)"),
    ("=Sales[#Totals]", '="#REF!"'),
    ('="Sales[Qty]"&Sales[@Region]', '="Sales[Qty]"&$B$4'),
    ("=sales[qty]", "=$C$3:$C$6"),
])
def test_structured_references(formula, expected):
    here = object()
    assert T.expand(formula, [(here, "Sheet1", _sales())], here, 3, 2) \
        == expected


def test_other_sheet_and_file_form():
    here, there = object(), object()
    t = _sales()
    assert T.expand("=SUM(Sales[Qty])", [(there, "My Data", t)], here) \
        == "=SUM('My Data'!$C$3:$C$6)"
    e = [(here, "Sheet1", t)]
    assert T.file_form("=[@Qty]*[@Price]", e, here, 3, 2) == \
        "=Sales[[#This Row],[Qty]]*Sales[[#This Row],[Price]]"
    assert T.file_form("=SUBTOTAL(109,[Qty])", e, here, 5, 2) == \
        "=SUBTOTAL(109,Sales[Qty])"


def test_names_shift_and_look():
    assert T.unique_columns(["a", "", "A", None]) == \
        ["a", "Column2", "A2", "Column4"]
    assert T.valid_name("Sales_2024") and not T.valid_name("A1") \
        and not T.valid_name("1st")
    ts = [_sales()]
    T.shift(ts, "col", 2, 1)
    assert (ts[0].c1, ts[0].c2) == (1, 4) and ts[0].columns[1] == "Column2"
    T.shift(ts, "row", 0, 2)
    assert (ts[0].r1, ts[0].r2) == (3, 7)
    T.shift(ts, "row", 3, -5)
    assert ts == []
    look = T.cell_look(_sales(), 1, 1)
    assert look["bg"] == "#4472C4" and look["bold"]
    assert T.Table.from_dict(_sales().to_dict()) == _sales()


def _engine():
    wb = Workbook()
    s = wb.add_sheet("Sheet1")
    data = wb.add_sheet("Data")
    rows = [["Item", "Qty", "Price", "Total"],
            ["a", "2", "3", "=[@Qty]*[@Price]"],
            ["b", "4", "5", "=[@Qty]*[@Price]"]]
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            s.set_cell(r, c, v)
    return wb, s, data


def test_engine_tables():
    wb, s, data = _engine()
    t = wb.add_table("Sheet1", "A1:D3")
    assert t.name == "Table1" and t.header
    assert [s.text(r, 3) for r in (1, 2)] == ["6.00", "20.00"]
    data.set_cell(0, 0, "=SUM(Table1[Total])")
    assert data.text(0, 0) == "26.00"
    # AutoExpansion and the calculated column
    s.set_cell(3, 0, "c")
    assert t.r2 == 3 and s.source(3, 3) == "=[@Qty]*[@Price]"
    s.set_cell(3, 1, "10")
    s.set_cell(3, 2, "1")
    assert data.text(0, 0) == "36.00"
    # retyping a header renames the column in formulas
    s.set_cell(0, 1, "Quantity")
    assert s.source(1, 3) == "=[@Quantity]*[@Price]"
    # Convert to Range: plain references, same values
    wb.remove_table("Table1")
    assert data.source(0, 0) == "=SUM(Sheet1!$D$2:$D$4)"
    assert data.text(0, 0) == "36.00"


TABLE_MACRO = '''
Sub Build()
    Range("A1:C1").Value = Array("Item", "Qty", "Price")
    Range("A2:C2").Value = Array("pen", 2, 1.5)
    Range("A3:C3").Value = Array("ink", 4, 3)
    Dim lo As ListObject
    Set lo = ActiveSheet.ListObjects.Add(xlSrcRange, Range("A1:C3"), , xlYes)
    lo.Name = "Sales"
    Range("E1").Formula = "=SUM(Sales[Qty])"
    Dim col As ListColumn
    Set col = lo.ListColumns.Add
    col.Name = "Total"
    col.DataBodyRange.Formula = "=[@Qty]*[@Price]"
    Dim nr As ListRow
    Set nr = lo.ListRows.Add
    nr.Range.Cells(1, 1).Value = "pad"
    nr.Range.Cells(1, 2).Value = 10
    nr.Range.Cells(1, 3).Value = 0.5
    lo.ShowTotals = True
    lo.ListColumns("Qty").TotalsCalculation = xlTotalsCalculationAverage
    Dim r As ListRow, s As String
    For Each r In lo.ListRows
        s = s & r.Range.Cells(1, 1).Value & ";"
    Next
    Range("G1").Value = s
    Range("G2").Value = Range("B3").ListObject.Name
    Range("G3").Value = Range("H9").ListObject Is Nothing
    Range("G4").Value = lo.ListRows.Count & "," & lo.ListColumns.Count
    Range("G5").Value = lo.Range.Address & " " & lo.DataBodyRange.Address
    lo.ListRows(1).Delete
    lo.ListColumns("Price").Name = "Unit"
End Sub

Sub Unlist()
    ActiveSheet.ListObjects("sales").Unlist
End Sub
'''


def test_macro_list_objects():
    from khervesheet.core.vba import make_interpreter
    from khervesheet.core.vba.engine_host import EngineHost
    from khervesheet.core.vba.extract import read_exported
    wb = Workbook()
    s = wb.add_sheet("Sheet1")
    it = make_interpreter([read_exported(TABLE_MACRO, "Module1.bas")],
                          EngineHost(wb))
    it.run("Build")
    t = s._tables[0]
    assert t.name == "Sales" and t.totals and t.columns == \
        ["Item", "Qty", "Unit", "Total"]
    assert s.text(0, 6) == "pen;ink;pad;"
    assert s.text(1, 6) == "Sales" and s.text(2, 6) == "TRUE"
    assert s.text(3, 6) == "3,4"
    assert s.text(4, 6) == "$A$1:$D$5 $A$2:$D$4"
    assert s.source(1, 3) == "=[@Qty]*[@Unit]"
    assert s.source(3, 1) == "=SUBTOTAL(101,[Qty])"
    assert s.text(3, 1) == "7.00"            # (4 + 10) / 2
    assert s.text(0, 4) == "14.00"
    it.run("Unlist")
    assert s._tables == [] and s.source(0, 4) == "=SUM($B$2:$B$3)"
    assert s.text(0, 4) == "14.00"


def test_xlsx_round_trip_engine(tmp_path):
    pytest.importorskip("openpyxl")
    from khervesheet.core.xlsx import read_xlsx, write_xlsx
    wb, s, data = _engine()
    wb.add_table("Sheet1", "A1:D3", name="Sales", style="TableStyleLight9")
    data.set_cell(0, 0, "=SUM(Sales[Qty])")
    layout = read_xlsx(write_xlsx(wb, {}))
    sheets = {sh["name"]: sh for sh in layout["sheets"]}
    (spec,) = sheets["Sheet1"]["tables"]
    assert spec["name"] == "Sales" and spec["style"] == "TableStyleLight9"
    assert spec["columns"] == ["Item", "Qty", "Price", "Total"]
    cells = {(r, c): v for r, c, v in sheets["Sheet1"]["cells"]}
    assert cells[(1, 3)] == \
        "=Sales[[#This Row],[Qty]]*Sales[[#This Row],[Price]]"
    wb2 = Workbook()
    wb2.load({n: {(r, c): v for r, c, v in sh["cells"]}
              for n, sh in sheets.items()},
             {n: sh["tables"] for n, sh in sheets.items()})
    assert wb2.sheet_by_name("Data").text(0, 0) == "6"
    assert wb2.sheet_by_name("Sheet1").text(2, 3) == "20"


# ── the desktop window ───────────────────────────────────────────────
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch):
    pytest.importorskip("openpyxl")
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    yield win
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win._undo_stack.setClean()
    win.close()


def _type(s, r, c, text):
    from PyQt5.QtWidgets import QTableWidgetItem
    it = s.table.item(r, c)
    if it is None:
        it = QTableWidgetItem("")
        s.table.blockSignals(True)
        s.table.setItem(r, c, it)
        s.table.blockSignals(False)
    it.setText(text)            # as typing does: _on_cell_changed runs


def test_desktop_table(window, tmp_path):
    from khervesheet import tables_ui
    from khervesheet.core.vba import excel_tables as X
    win = window
    s = win._active_sheet()
    name = win._workbook.name_of_sheet(s)
    s._apply_cell_sources([(0, 0, "Month"), (0, 1, "Visitors"),
                           (1, 0, "Jan"), (1, 1, "320"),
                           (2, 0, "Feb"), (2, 1, "410"),
                           (5, 0, "=SUM(Visits[Visitors])")])
    tables_ui.run(win, "Insert Table",
                  lambda a: X.create(a, name, 0, 0, 2, 1, X.XL_YES,
                                     "Visits"))
    t = s._tables[0]
    assert s.cell_text(5, 0) == "730.00"
    # typing below the table grows it (one undo step)
    _type(s, 3, 0, "Mar")
    assert t.r2 == 3
    _type(s, 3, 1, "100")
    assert s.cell_text(5, 0) == "830.00"
    win._undo_stack.undo()               # the 100
    win._undo_stack.undo()               # the AutoExpansion
    assert s._tables[0].r2 == 2
    win._undo_stack.redo()
    win._undo_stack.redo()
    assert s._tables[0].r2 == 3 and s.cell_text(5, 0) == "830.00"
    # inserting a sheet row inside the table grows it; undo shrinks it
    s.table.setCurrentCell(2, 0)
    s._insert_row_above()
    assert s._tables[0].r2 == 4
    win._undo_stack.undo()
    assert s._tables[0].r2 == 3
    # the table menu's operations are single undo steps
    tables_ui.run(win, "Total row",
                  lambda a: X.show_totals(a, s._tables[0], True))
    assert s._tables[0].totals and s.cell_text(4, 1) == "830.00"
    win._undo_stack.undo()
    assert not s._tables[0].totals and s.cell_text(4, 1) == ""
    # painting a table cell
    s.table.viewport().repaint()
    # .ksheet metadata and .xlsx keep it
    from khervesheet.insert_ops import load_insert_data, save_insert_data
    saved = save_insert_data(s)
    s._tables.clear()
    load_insert_data(s, saved)
    assert s._tables[0].name == "Visits" and s.cell_text(5, 0) == "830.00"
    from khervesheet.excel_export import export_workbook
    from khervesheet.excel_import import load_xlsx
    path = str(tmp_path / "t.xlsx")
    export_workbook(win._workbook, path)
    load_xlsx(win, path)
    s2 = win._active_sheet()
    assert [x.name for x in s2._tables] == ["Visits"]
    assert s2._cell_formulas[(5, 0)] == "=SUM(Visits[Visitors])"
    assert s2.cell_text(5, 0) == "830.00"


def test_fill_keeps_table_columns():
    from khervesheet.core.refs import shift_formula
    assert shift_formula("=[@Qty1]*Sales[[#This Row],[AB2]]+B3", 2, 1) \
        == "=[@Qty1]*Sales[[#This Row],[AB2]]+C5"


def test_xlsx_table_filter_engine():
    pytest.importorskip("openpyxl")
    from khervesheet.core.xlsx import read_xlsx, write_xlsx
    wb, s, data = _engine()
    s.set_cell(3, 0, "c")
    s.set_cell(3, 1, "2")
    t = wb.add_table("Sheet1", "A1:D4", name="Sales")
    t.filters["qty"] = ["2.00"]
    layout = read_xlsx(write_xlsx(wb, {}))
    sheets = {sh["name"]: sh for sh in layout["sheets"]}
    (spec,) = sheets["Sheet1"]["tables"]
    assert spec["filters_shown"] == {"Qty": ["4.00"]}
    wb2 = Workbook()
    wb2.load({n: {(r, c): v for r, c, v in sh["cells"]}
              for n, sh in sheets.items()},
             {n: sh["tables"] for n, sh in sheets.items()})
    t2 = wb2.sheet_by_name("Sheet1")._tables[0]
    assert [T.filter_key(v) for v in t2.filters["qty"]] == [("n", 2.0)]


def test_desktop_table_filter(window, tmp_path):
    from khervesheet import auto_filter as F
    from khervesheet import tables_ui
    from khervesheet.core.vba import excel_tables as X
    win = window
    s = win._active_sheet()
    name = win._workbook.name_of_sheet(s)
    s._apply_cell_sources([(0, 0, "Region"), (0, 1, "Qty"),
                           (1, 0, "North"), (1, 1, "1"),
                           (2, 0, "South"), (2, 1, "2"),
                           (3, 0, "North"), (3, 1, "3"),
                           (6, 0, "=SUBTOTAL(109,Sales[Qty])")])
    tables_ui.run(win, "Insert Table",
                  lambda a: X.create(a, name, 0, 0, 3, 1, X.XL_YES,
                                     "Sales"))
    g = F.region_at(s, 0, 0)
    assert g is not None and g.table.name == "Sales"
    assert F.region_at(s, 1, 0) is None
    menu = s._filter_clicks.menu(g, 0)
    assert [a.text() for a in menu.actions()][:2] == \
        ["Sort A to Z", "Sort Z to A"]
    assert s.cell_text(6, 0) == "6.00"
    F.set_hidden(win, s, 0, {"South"}, g)
    assert s.table.isRowHidden(2) and not s.table.isRowHidden(1)
    assert s.cell_text(6, 0) == "4.00"          # SUBTOTAL skips it
    assert s._tables[0].filters == {"region": ["South"]}
    s.table.viewport().repaint()            # the arrows paint
    win._undo_stack.undo()
    assert not s.table.isRowHidden(2) and s.cell_text(6, 0) == "6.00"
    win._undo_stack.redo()
    assert s.table.isRowHidden(2)
    # .xlsx keeps the filter and the row stays filtered, not hand-hidden
    from khervesheet.excel_export import export_workbook
    from khervesheet.excel_import import load_xlsx
    path = str(tmp_path / "f.xlsx")
    export_workbook(win._workbook, path)
    load_xlsx(win, path)
    s2 = win._active_sheet()
    assert s2._tables[0].filters == {"region": ["South"]}
    assert s2.table.isRowHidden(2)
    assert 2 not in (getattr(s2, "_hidden", None) or {}).get("rows", [])
    # sorting inside the table, then the Filter button off shows all rows
    g2 = F.region_at(s2, 0, 1)
    F.sort_range(win, s2, 1, True, g2)
    assert [s2.cell_text(r, 1) for r in (1, 2, 3)] == \
        ["3.00", "2.00", "1.00"]
    s2.table.setCurrentCell(1, 0)
    F.toggle_filter(win)
    assert not s2._tables[0].filter_button and not s2._tables[0].filters
    assert not any(s2.table.isRowHidden(r) for r in range(5))
    win._undo_stack.undo()
    assert s2._tables[0].filter_button


def test_developer_tab(window):
    rb = window._ribbon
    names = [rb.tabText(i) for i in range(rb.count())]
    assert "Developer" in names
    page = rb.widget(names.index("Developer"))
    from PyQt5.QtWidgets import QToolButton
    texts = {b.text().replace("\n", " ")
             for b in page.findChildren(QToolButton)}
    assert {"Visual Basic", "Macros"} <= texts


def test_subtotal_skips_filtered_rows():
    wb, s, data = _engine()
    t = wb.add_table("Sheet1", "A1:D3", name="Sales")
    data.set_cell(0, 0, "=SUBTOTAL(109,Sales[Qty])")
    data.set_cell(1, 0, "=SUM(Sales[Qty])")
    assert data.text(0, 0) == "6.00"
    t.filters["item"] = ["b"]
    data.set_cell(0, 0, "=SUBTOTAL(9,Sales[Qty])")
    assert data.text(0, 0) == "2.00" and data.text(1, 0) == "6.00"
