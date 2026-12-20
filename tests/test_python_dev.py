"""Python in the Developer tab: Python macros over Excel's objects, the
VBA ↔ Python converters (checked by running both sides on the same
sheet), the Python editor, saving, and recording a macro as Python.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import contextlib
import io
import os

import pytest

from khervesheet.core.engine import Workbook
from khervesheet.core.vba import VbaModule, make_interpreter, pyxl
from khervesheet.core.vba.engine_host import EngineHost
from khervesheet.core.vba.from_python import convert as py_to_vba
from khervesheet.core.vba.to_python import convert as vba_to_py

DATA = os.path.join(os.path.dirname(__file__), "data", "vba")


# ── running both sides on the engine ─────────────────────────────────
def _fresh():
    wb = Workbook()
    wb.add_sheet("Sheet1")
    return wb, EngineHost(wb)


def _state(wb, host):
    out = {}
    for s in wb.sheets:
        out[s.name] = {k: v for k, v in s.texts.items() if v != ""}
        out[s.name + " formulas"] = dict(s._cell_formulas)
    out["formats"] = {k: v for k, v in host.formats.items() if v}
    return out


def _run_vba(code, macro):
    wb, host = _fresh()
    make_interpreter([VbaModule("Module1", code)], host,
                     debug_print=lambda *_a: None).run(macro)
    return _state(wb, host)


def _run_python(code, macro):
    wb, host = _fresh()
    g = {}
    pyxl.install(g)
    exec(compile(code, "<py>", "exec"), g)
    with pyxl.running(g, make_interpreter([], host)), \
            contextlib.redirect_stdout(io.StringIO()):
        g[macro]()
    return _state(wb, host)


CASES = {
    "Recorded": '''
Sub Recorded()
'
' Recorded Macro
'
    Range("A1").Select
    ActiveCell.FormulaR1C1 = "Name"
    Range("A1:B1").Select
    Selection.Font.Bold = True
    With Selection.Interior
        .Pattern = xlSolid
        .Color = 65535
    End With
    Selection.Borders(xlEdgeBottom).LineStyle = xlContinuous
    Columns("A:A").ColumnWidth = 14.5
End Sub
''',
    "Loops": '''
Option Explicit
Sub Loops()
    Dim r As Long, total As Double, msg As String
    For r = 1 To 10
        Cells(r, 1).Value = r * r
    Next r
    Range("A1").Select
    Do While ActiveCell.Value <> ""
        total = total + ActiveCell.Value
        ActiveCell.Offset(1, 0).Select
    Loop
    Range("B1").Value = total
    For r = 10 To 1 Step -2
        msg = msg & r & ","
    Next
    Range("B2").Value = msg
    Dim x As Double
    For x = 0 To 1 Step 0.25
        Range("C1").Offset(CLng(x * 4), 0).Value = x
    Next x
    Dim n As Integer
    Do Until n >= 5
        n = n + 1
    Loop
    While n > 0
        n = n - 2
    Wend
    Range("B4").Value = n
End Sub
''',
    "Grades": '''
Function Grade(score As Double) As String
    Select Case score
        Case Is >= 90: Grade = "A"
        Case 80 To 89.999: Grade = "B"
        Case 70, 75: Grade = "C"
        Case Else: Grade = "F"
    End Select
End Function
Sub Grades()
    Dim i As Long, scores
    scores = Array(95, 85, 70, 40)
    For i = LBound(scores) To UBound(scores)
        Cells(i + 1, 1) = scores(i)
        Cells(i + 1, 2) = Grade(Cells(i + 1, 1))
        If Cells(i + 1, 2) = "F" Then
            Cells(i + 1, 2).Font.Color = vbRed
        ElseIf Cells(i + 1, 1) > 90 And Cells(i + 1, 2) = "A" Then
            Cells(i + 1, 2).Font.Bold = True
        End If
    Next
    Dim lastRow As Long
    lastRow = Cells(Rows.Count, "A").End(xlUp).Row
    Range("C2").Formula = "=AVERAGE(A1:A" & lastRow & ")"
End Sub
''',
    "Arrays": '''
Sub Arrays()
    Dim a() As String, i As Integer, n As Integer
    ReDim a(0)
    For i = 1 To 5
        If i Mod 2 = 1 Then
            ReDim Preserve a(n)
            a(n) = "item" & i
            n = n + 1
        End If
    Next
    Range("A1").Value = Join(a, ";")
    Dim grid(1 To 2, 1 To 3) As Long
    Dim r As Integer, c As Integer
    For r = 1 To 2
        For c = 1 To 3
            grid(r, c) = r * 10 + c
        Next c
    Next r
    Range("B1:D2").Value = grid
    Dim v As Variant
    v = Range("B1:D2").Value
    Range("A3").Value = v(2, 3)
End Sub
''',
    "Errors": '''
Sub Errors()
    Dim ws As Worksheet
    On Error Resume Next
    Set ws = Worksheets("Missing")
    If ws Is Nothing Then Range("A1").Value = "no sheet"
    If Err.Number <> 0 Then Range("A2").Value = Err.Number
    Err.Clear
    On Error GoTo 0
    Range("A3").Value = SafeDiv(1, 0)
    Range("A4").Value = SafeDiv(6, 3)
End Sub
Function SafeDiv(a, b)
    On Error GoTo Bad
    SafeDiv = a / b
    Exit Function
Bad:
    SafeDiv = "div0"
End Function
''',
    "Sheets": '''
Sub Sheets()
    Dim ws As Worksheet, i As Integer
    For i = 1 To 2
        Set ws = Worksheets.Add(After:=Worksheets(Worksheets.Count))
        ws.Name = "Data" & i
        ws.Range("A1").Value = ws.Name
    Next
    For Each ws In Worksheets
        ws.Range("Z1").Value = ws.Index
    Next ws
    Worksheets("Sheet1").Activate
    With Worksheets("Data2").Range("B1:B3")
        .Value = 7
        .Font.Italic = True
    End With
    Range("A1").Value = Worksheets("Data2").Range("B2").Value + 1
End Sub
''',
    "Strings": '''
Sub Strings()
    Dim s As String, i As Integer, out As String
    s = "Hello World"
    For i = Len(s) To 1 Step -1
        out = out & Mid(s, i, 1)
    Next
    Range("A1").Value = out
    Range("A2").Value = UCase(Left(s, 5)) & "-" & LCase(Right(s, 5))
    Range("A3").Value = Replace(s, "o", "0")
    Range("A4").Value = InStr(1, s, "world", vbTextCompare)
    If s Like "H*d" Then Range("A5").Value = "like"
    Range("A6").Value = Val("3.5kg") * 2 & "|" & ("5" + 3) & "|" & (7 \\ 2)
End Sub
''',
    "UDFs": '''
Private Function Hyp(a As Double, b As Double) As Double
    Hyp = Sqr(a ^ 2 + b ^ 2)
End Function
Sub Swap(a, b)
    Dim t
    t = a: a = b: b = t
End Sub
Sub UDFs()
    Dim x, y
    x = 1: y = 2
    Swap x, y
    Range("A1").Value = x & "," & y
    Range("A2").Value = Hyp(3, 4)
    Dim total As Long, c As Range
    Range("B1:B4").Value = 2
    For Each c In Range("B1:B4").Cells
        total = total + c.Value
    Next
    Range("A3").Value = total
End Sub
''',
}


def _bas(name):
    with open(os.path.join(DATA, name)) as fh:
        return fh.read()


def _all_cases():
    out = dict(CASES)
    out["Fill"] = _bas("object_model.bas")
    out["Main"] = _bas("language.bas")
    return out


@pytest.mark.parametrize("macro", sorted(_all_cases()))
def test_vba_converted_to_python_does_the_same(macro):
    code = _all_cases()[macro]
    res = vba_to_py(code)
    assert res.todos == 0, res.code
    assert _run_python(res.code, macro) == _run_vba(code, macro)


@pytest.mark.parametrize("macro", sorted(_all_cases()))
def test_vba_to_python_and_back(macro):
    code = _all_cases()[macro]
    back = py_to_vba(vba_to_py(code).code)
    assert back.todos == 0, back.code
    assert _run_vba(back.code, macro) == _run_vba(code, macro)


def test_converted_python_reads_like_python():
    code = vba_to_py(CASES["Recorded"] + CASES["UDFs"]).code
    assert "def Recorded():" in code
    assert "# Recorded Macro" in code               # comments kept
    assert 'Range("A1").Select()' in code
    assert "_w = Selection.Interior" in code
    assert "x, y = Swap(x, y)" in code               # ByRef comes back
    assert "for c in Range(\"B1:B4\").Cells:" in code


def test_python_macro_converted_to_vba():
    py = '''
import math

RATE = 0.2   # tax rate


def net(gross):
    """Price after tax."""
    return round(gross * (1 - RATE), 2)


def report():
    names = ["pen", "book", "lamp"]
    total = 0
    for i in range(len(names)):
        Cells(i + 2, 1).Value = names[i].upper()
        Cells(i + 2, 2).Value = net((i + 1) * 12.5)
        total += net((i + 1) * 12.5)
    Range("A5").Value = f"Total ({len(names)} items)"
    Range("A6").Value = f"{total:.1f} / {math.sqrt(16):.0f}"
    n = 0
    while n < 10:
        n += 3
        if n == 6:
            continue
        Range("C1").Offset(n, 0).Value = n
    word = "spreadsheet"
    Range("D1").Value = word[:5] + "|" + word[-5:] + "|" + word[2:6]
    Range("D2").Value = "-".join("a;b;c".split(";"))
    Range("D3").Value = "yes" if word.startswith("spread") else "no"
    Range("D4").Value = 17 // 5 + 17 % 5
    try:
        Range("D5").Value = 1 / 0
    except ZeroDivisionError:
        Range("D5").Value = "div/0"
    for c in Range("B2:B4"):
        if c.Value > 15:
            c.Interior.Color = RGB(255, 200, 200)
    ks_set("E1", [1, 2, 3])
'''
    res = py_to_vba(py)
    assert res.todos == 0, res.code
    assert "Public Const RATE = 0.2" in res.code
    assert "' tax rate" in res.code
    assert "Function net(ByVal gross)" in res.code
    assert "GoTo Continue1" in res.code
    want = _run_vba(res.code, "report")
    # ks_set has no meaning on the engine host: drop it for the Python run
    got = _run_python(py.replace('ks_set("E1", [1, 2, 3])',
                                 'Range("E1:E3").Value = [[1], [2], [3]]'),
                      "report")
    assert got == want


def test_what_cannot_be_converted_is_marked():
    py = py_to_vba('''
import numpy as np

def f():
    a = np.arange(5)
    Range("A1").Value = 1
    b = sum(x * x for x in range(3))
''')
    assert py.todos == 2
    assert "' TODO (not converted): a = np.arange(5)" in py.code
    assert 'Range("A1").Value = 1' in py.code
    vb = vba_to_py('Sub G()\n  GoTo Here\nHere:\n  Open "x" For Input As #1\n'
                   'End Sub\n')
    assert vb.todos == 2
    assert "# TODO (no Python equivalent): GoTo Here" in vb.code


# ── Excel's objects for Python ───────────────────────────────────────
def test_python_sees_excel_objects_and_vba_functions():
    wb, host = _fresh()
    g = {}
    pyxl.install(g)
    exec('''
def demo():
    Range("A1").Value = 3
    Range("A2").Formula = "=A1*2"
    for i in range(1, 4):
        Cells(i, 2).Value = i * 10
    ws = ActiveSheet
    ws.Range("C1").Value = Left("Hello", 3) + vbTab + Format(3.14159, "0.00")
    v = Range("B1:B3").Value
    Range("D1").Value = v[2, 1]
    Range("D2").Value = Range("A1").Address(False, False) + Range("A1").Address
    Range("D3").Value = Cells(3, 2).End(xlUp).Row
    Range("E1:F2").Value = [[1, 2], [3, 4]]
    Range("D4").Value = Range("A1") + Range("Z9") + 1      # Empty is 0
    Range("D5").Value = TypeName(Sheet1.Range("A1"))
    return v.tolist()
''', g)
    with pyxl.running(g, make_interpreter([], host)):
        rows = g["demo"]()
    s = wb.sheet_by_name("Sheet1")
    assert rows == [[10.0], [20.0], [30.0]]
    assert s.texts[(1, 0)] == "6.00"
    assert s.texts[(0, 2)] == "Hel\t3.14"
    assert s.texts[(0, 3)] == "20.00" and s.texts[(1, 3)] == "A1$A$1"
    assert s.texts[(2, 3)] == "1.00" and s.texts[(1, 5)] == "4.00"
    assert s.texts[(3, 3)] == "4.00" and s.texts[(4, 3)] == "Range"
    # outside a macro VBA's functions work, Excel's objects do not
    assert eval('Left("xyz", 2), Mod(-7, 3), xlUp', g) == ("xy", -1, -4162)
    with pytest.raises(NameError, match="exists while a Python macro"):
        eval('Range("A1")', g)
    with pytest.raises(NameError):
        eval("not_a_name", g)


# ── the window ───────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    from PyQt5.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: QMessageBox.No))
    from khervesheet import macro_security
    monkeypatch.setenv("KHERVESHEET_ADDIN_DIR", str(tmp_path / "addins"))
    monkeypatch.setattr(macro_security, "_memory", {})
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    yield win
    ed = getattr(win, "_py_editor", None)
    if ed is not None:
        ed.close()
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win._undo_stack.setClean()
    win.close()


_MODULE = '''
def fill():
    for i in range(1, 6):
        Cells(i, 1).Value = i * i
    Range("B1").Value = WorksheetFunction.Sum(Range("A1:A5"))
    Range("A1:B1").Font.Bold = True
    ks_set("C1", [1, 2, 3])
    print("filled", ks("B1"))


def double(x):
    return 2 * x
'''


def _text(s, r, c):
    it = s.table.item(r, c)
    return it.text() if it is not None else ""


def test_python_macro_one_undo_step(window):
    from khervesheet import macros
    from khervesheet import python_macros as PM
    win = window
    ed = PM.open_editor(win)
    ed.add_module(code=_MODULE)
    assert [n for n, _m in PM.project(win).macros()] == ["fill"]
    s = win._active_sheet()
    assert macros.run_macro(win, "fill")            # Alt+F8 finds it
    assert [_text(s, r, 0) for r in range(5)] == \
        ["1.00", "4.00", "9.00", "16.00", "25.00"]
    assert _text(s, 0, 1) == "55.00"
    assert [_text(s, r, 2) for r in range(3)] == ["1.00", "2.00", "3.00"]
    assert "filled 55" in ed.output.toPlainText()
    assert win._undo_stack.text(win._undo_stack.index() - 1) == \
        "Run macro fill"
    win._undo_stack.undo()
    assert _text(s, 0, 1) == "" and _text(s, 4, 0) == ""
    win._undo_stack.redo()
    assert _text(s, 0, 1) == "55.00"
    # a module function used by a =PY cell, which the editor then lists
    s._run_python_from_dialog(0, 3, "double(21)")
    assert _text(s, 0, 3) == "42"
    ed.reload()
    labels = []

    def walk(item):
        for i in range(item.childCount()):
            labels.append(item.child(i).text(0))
            walk(item.child(i))
    walk(ed.tree.invisibleRootItem())
    assert "Module1" in labels and any(t.startswith("D1") for t in labels)
    # the console runs with Excel's objects
    ed.input.setText('Range("E1").Value = Left("Python", 2) + "!"')
    ed.console()
    assert _text(s, 0, 4) == "Py!"
    ed.input.setText("double(4)")
    ed.console()
    assert ed.output.toPlainText().rstrip().endswith("8")


def test_editing_a_cell_in_the_editor_applies_it(window):
    from khervesheet import python_macros as PM
    win = window
    s = win._active_sheet()
    s._run_python_from_dialog(1, 1, "1 + 1")
    ed = PM.open_editor(win, cell=(win._workbook.name_of_sheet(s), 1, 1))
    assert ed.code.toPlainText() == "1 + 1"
    ed.code.setPlainText("40 + 2")
    ed.run()
    assert _text(s, 1, 1) == "42"
    assert "42" in ed.output.toPlainText()


def test_python_modules_are_saved_and_wait_for_trust(window, tmp_path):
    from khervesheet import python_macros as PM
    from khervesheet.mainwindow import MainWindow
    win = window
    ed = PM.open_editor(win)
    ed.add_module(code=_MODULE)
    s = win._active_sheet()
    s._run_python_from_dialog(0, 3, "double(21)")
    path = str(tmp_path / "py.ksheet")
    win._save_to_ksheet(path)
    other = MainWindow()
    try:
        other._add_recent = lambda _p: None
        other._headless_open = True          # no trust dialog: nothing runs
        other._open_path(path)
        proj = PM.project(other)
        assert [m.name for m in proj.modules] == ["Module1"]
        assert not proj.trusted
        other._trusted_py_paths = {path}
        other._headless_open = False
        other._open_path(path)
        assert PM.project(other).trusted
        assert other._active_sheet().table.item(0, 3).text() == "42"
    finally:
        other._undo_stack.setClean()
        other.close()


def test_converting_in_the_window(window):
    from khervesheet import macros
    from khervesheet import python_macros as PM
    win = window
    vp = macros.project(win)
    before = macros._snapshot(vp)
    vp.modules.append(VbaModule(
        "Module1", 'Sub Hello()\n    Range("F1").Value = "hi " & 2 * 3\n'
                   'End Sub\n'))
    macros._push_change(win, before, "add")
    made = PM.from_vba(win, vp.modules)
    assert made == [("Module1_py", 0)]
    assert "def Hello():" in PM.project(win).module("Module1_py").code
    PM.project(win).modules[0].name = "Tools"
    name, todos = PM.to_vba(win, PM.project(win).module("Tools"))
    assert (name, todos) == ("Tools_vba", 0)
    assert "Sub Hello()" in vp.module("Tools_vba").code
    # the VBA editor's To Python button
    ed = macros.open_editor(win, "Module1")
    ed.to_python()
    assert [m.name for m in PM.project(win).modules] == ["Tools", "Module1_py"]
    ed.close()
    win._py_editor.close()


def test_record_macro_as_python(window):
    from khervesheet import macro_recorder as MR
    from khervesheet import macros
    from khervesheet import python_macros as PM
    from PyQt5.QtWidgets import QTableWidgetItem
    win = window
    s = win._active_sheet()
    s.table.setCurrentCell(0, 0)
    MR.start(win, "Totals", store="python")
    s.table.setItem(0, 0, QTableWidgetItem("Qty"))
    s.table.setItem(1, 0, QTableWidgetItem("5"))
    s.table.setItem(2, 0, QTableWidgetItem("=A2*2"))
    MR.stop(win)
    mod = PM.project(win).module("Recorded")
    assert mod is not None and "def Totals():" in mod.code
    assert 'Range("A3").Formula = "=A2*2"' in mod.code
    assert macros.project(win).module("Module1") is None   # no VBA made
    wb = win._workbook
    s2 = wb.all_sheets()[1]
    wb.tabs.setCurrentWidget(s2)
    assert macros.run_macro(win, "Totals")
    assert _text(s2, 2, 0) == "10.00"


def test_python_button_on_the_developer_tab(window):
    rb = window._ribbon
    i = next(i for i in range(rb.count()) if rb.tabText(i) == "Developer")
    from PyQt5.QtWidgets import QToolButton
    texts = [b.text().replace("\n", " ")
             for b in rb.widget(i).findChildren(QToolButton)]
    assert "Python" in texts and "Visual Basic" in texts
