"""Excel objects a macro reaches beyond cells: the same macros on the
Qt-free engine and on the live window, where one undo takes it all back.

Copyright (C) 2026 Gwilherm Kerherve.  GPL-3.0-or-later.
"""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from khervesheet.core.engine import Workbook  # noqa: E402
from khervesheet.core.vba import (VbaError, VbaModule,  # noqa: E402
                                  make_interpreter)
from khervesheet.core.vba.engine_host import EngineHost  # noqa: E402

DATA = [["Name", "Qty", "Price"], ["Ann", 3, 1.5], ["Bob", 8, 2],
        ["Cat", 5, 4], ["Dan", 12, 0.5]]


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def window(app):
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    win._headless_open = True
    return win


class Engine:
    kind = "engine"

    def __init__(self):
        wb = Workbook()
        wb.add_sheet("Sheet1")
        for r, row in enumerate(DATA):
            for c, v in enumerate(row):
                wb.sheets[0].set_cell(r, c, str(v))
        self.host = EngineHost(wb)

    def run(self, body, **mods):
        out = []
        code = body if "Sub " in body else f"Sub Go()\n{body}\nEnd Sub"
        ms = [VbaModule("Module1", code)] + [
            VbaModule(n, c, "document") for n, c in mods.items()]
        it = self.it = make_interpreter(ms, self.host,
                                        debug_print=out.append)
        it.run("Go")
        return " ".join("\n".join(out).split())


class Desktop(Engine):
    kind = "desktop"

    def __init__(self, app):
        from khervesheet.vba_host import DesktopHost
        self.win = window(app)
        s = self.win._workbook.current_sheet()
        s._apply_cell_sources([(r, c, str(v)) for r, row in enumerate(DATA)
                               for c, v in enumerate(row)])
        self.make = lambda: DesktopHost(self.win)

    def run(self, body, **mods):
        self.host = self.make()
        self.host.begin("test")
        try:
            return super().run(body, **mods)
        finally:
            self.host.end()


@pytest.fixture(params=["engine", "desktop"])
def xl(request, app):
    if request.param == "engine":
        yield Engine()
    else:
        d = Desktop(app)
        yield d
        d.win._undo_stack.setClean()
        d.win.close()
        d.win.deleteLater()


CASES = {
    "comments": ('''
        Range("B2").AddComment "check this"
        Debug.Print Range("B2").Comment.Text, ActiveSheet.Comments.Count
        Range("B2").Comment.Delete
        Debug.Print Range("B2").Comment Is Nothing''',
                 "check this 1 True"),
    "hyperlinks": ('''
        ActiveSheet.Hyperlinks.Add Anchor:=Range("E1"), _
            Address:="https://example.org", TextToDisplay:="site"
        Debug.Print Range("E1").Value, Range("E1").Hyperlinks(1).Address
        Range("E1").Hyperlinks.Delete
        Debug.Print ActiveSheet.Hyperlinks.Count''',
                   "site https://example.org 0"),
    "hidden": ('''
        Rows("2:3").Hidden = True
        Columns("B").EntireColumn.Hidden = True
        Debug.Print Rows(2).Hidden, Rows(4).Hidden, Columns(2).Hidden
        Debug.Print Range("A1:C5").SpecialCells(xlCellTypeVisible).Address
        Rows("1:9").Hidden = False
        Debug.Print Rows(2).Hidden''',
               "True False True $A$1,$C$1,$A$4:$A$5,$C$4:$C$5 False"),
    "merge": ('''
        Range("E1").Value = "Title"
        Range("E1:G2").Merge
        Debug.Print Range("F2").MergeCells, Range("F2").MergeArea.Address
        Range("E1").UnMerge
        Debug.Print Range("E1").MergeCells, Range("E1").Value''',
              "True $E$1:$G$2 False Title"),
    "autofilter": ('''
        Range("A1:C5").AutoFilter Field:=2, Criteria1:=">4"
        Debug.Print ActiveSheet.AutoFilterMode, ActiveSheet.FilterMode
        Debug.Print Range("A2:A5").SpecialCells(xlCellTypeVisible).Count
        ActiveSheet.ShowAllData
        Debug.Print Range("A2:A5").SpecialCells(xlCellTypeVisible).Count
        ActiveSheet.AutoFilterMode = False
        Debug.Print ActiveSheet.AutoFilterMode''',
                   "True True 3 4 False"),
    "validation": ('''
        With Range("E2:E3").Validation
            .Delete
            .Add Type:=xlValidateList, Formula1:="Yes,No"
        End With
        Debug.Print Range("E2").Validation.Formula1''', "Yes,No"),
    "names": ('''
        ActiveWorkbook.Names.Add Name:="Qty", RefersTo:="=Sheet1!$B$2:$B$5"
        Debug.Print Range("Qty").Count, WorksheetFunction.Sum(Range("Qty"))
        Range("E1").Formula = "=SUM(Qty)*2"
        Debug.Print Range("E1").Value
        Range("C2:C5").Name = "Cost"
        Debug.Print ActiveWorkbook.Names.Count, [Cost].Address
        ActiveWorkbook.Names("Cost").Delete
        Debug.Print ActiveWorkbook.Names.Count''',
              "4 28 56 2 $C$2:$C$5 1"),
    "cond": ('''
        With Range("B2:B5").FormatConditions.Add( _
                Type:=xlCellValue, Operator:=xlGreaterEqual, Formula1:="=8")
            .Interior.Color = RGB(255, 0, 0)
        End With
        Range("A2:A5").FormatConditions.Add Type:=xlExpression, _
            Formula1:="=$B2>4"
        Debug.Print Range("B2:B5").FormatConditions.Count
        Debug.Print Range("B2").FormatConditions(1).Interior.Color
        Cells.FormatConditions.Delete
        Debug.Print Range("B2:B5").FormatConditions.Count''', "1 255 0"),
    "chart": ('''
        Dim co As ChartObject
        Set co = ActiveSheet.ChartObjects.Add(200, 20, 300, 200)
        co.Name = "Sales"
        With co.Chart
            .ChartType = xlColumnClustered
            .SetSourceData Range("A1:B5")
            .HasTitle = True
            .ChartTitle.Text = "Quantity"
            .Axes(xlValue).MaximumScale = 20
            .Axes(xlValue).HasTitle = True
            .Axes(xlValue).AxisTitle.Text = "pieces"
        End With
        With ActiveSheet.ChartObjects("Sales").Chart
            Debug.Print .ChartTitle.Text, .SeriesCollection.Count
            Debug.Print .SeriesCollection(1).Name, .Axes(xlValue).MaximumScale
        End With''', "Quantity 1 Qty 20"),
    "sheets": ('''
        Worksheets.Add(After:=Worksheets(1)).Name = "Extra"
        Worksheets("Sheet1").Visible = xlSheetHidden
        Debug.Print Worksheets("Sheet1").Visible, ActiveSheet.Name
        Worksheets("Sheet1").Visible = True
        Worksheets("Sheet1").Copy After:=Worksheets(2)
        Debug.Print ActiveSheet.Name, Range("A3").Value''',
               "0 Extra Sheet1 (2) Bob"),
    "edges": ('''
        Range("E2:G4").Borders(xlEdgeBottom).LineStyle = xlContinuous
        Debug.Print Range("E4").Borders(xlEdgeBottom).LineStyle = _
            xlContinuous
        Debug.Print Range("E3").Borders(xlEdgeBottom).LineStyle = _
            xlContinuous''', "True False"),
    "align": ('''
        Range("A1").VerticalAlignment = xlTop
        Range("A1").HorizontalAlignment = xlCenter
        Range("A1").IndentLevel = 1
        Range("A1").Orientation = 45
        Debug.Print Range("A1").VerticalAlignment = xlTop, _
            Range("A1").HorizontalAlignment = xlCenter, _
            Range("A1").IndentLevel, Range("A1").Orientation''',
              "True True 1 45"),
    "split": ('''
        Range("E1").Value = "a,b,c"
        Range("E1").TextToColumns Destination:=Range("E1"), _
            DataType:=xlDelimited, Comma:=True
        Debug.Print Range("E1").Value & Range("F1").Value & _
            Range("G1").Value''', "abc"),
    "books": ('''
        Dim wb As Workbook, f As String
        f = ThisWorkbook.Path
        Set wb = Workbooks.Add
        Debug.Print ActiveWorkbook.Name = wb.Name, Workbooks.Count
        Range("A1").Value = 5
        ThisWorkbook.Sheets("Sheet1").Range("A2:B3").Copy _
            wb.Sheets(1).Range("C1")
        Debug.Print wb.Sheets(1).Range("C2").Value
        Debug.Print ThisWorkbook.Sheets(1).Range("A1").Value
        wb.Close SaveChanges:=False
        Debug.Print Workbooks.Count, Range("A1").Value''',
              "True 2 Bob Name 1 Name"),
}


@pytest.mark.parametrize("name", CASES)
def test_objects(xl, name):
    body, want = CASES[name]
    assert xl.run(body) == want


def look(win):
    """Everything a macro may have changed, to compare after undo."""
    from khervesheet.insert_ops import save_insert_data
    out = []
    for s in win._workbook.all_sheets():
        out.append((dict(s._cell_formulas),
                    {k: v for k, v in s._shadow.items() if v},
                    {k: repr(v) for k, v in s._cell_formats.items() if v},
                    save_insert_data(s), len(s._charts),
                    list(s._merged_ranges)))
    return out, dict(win._workbook.defined_names)


@pytest.mark.parametrize("name", [n for n in CASES
                                  if n not in ("sheets", "books")])
def test_one_undo(app, name):
    d = Desktop(app)
    before, n = look(d.win), d.win._undo_stack.index()
    d.run(CASES[name][0])
    assert d.win._undo_stack.index() == n + 1
    d.win._undo_stack.undo()
    assert look(d.win) == before
    d.win._undo_stack.redo()
    d.win._undo_stack.setClean()
    d.win.close()


def test_strconv_and_decimals(xl):
    assert xl.run('''
        Debug.Print StrConv("o'neil  SMITH", vbProperCase), _
            StrConv("aB", vbUpperCase), StrConv("aB", vbLowerCase)
        Range("E1").Value = 2 / 3
        Range("E1").NumberFormat = "0.000000"
        Debug.Print Range("E1").Text''') == "O'neil Smith AB ab 0.666667"


def test_one_formula_for_many_cells(xl):
    """Excel adjusts it for each cell, as when filling."""
    assert xl.run('''
        Range("D2:D5").Formula = "=b2*C2"
        Debug.Print Range("D3").Formula, Range("D5").Value
        Range("E2:F3").Formula = "=$B2&""A1""&B$1"
        Debug.Print Range("E3").Formula, Range("F3").Value
        Range("G2:G3").Value = "=B2+1"
        Debug.Print Range("G3").Value
        Range("H2:H3").FormulaArray = "=SUM(B2:B5)"
        Debug.Print Range("H3").Value''') == \
        '=B3*C3 6 =$B3&"A1"&B$1 8A1Price 9 28'
