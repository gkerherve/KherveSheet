"""VBA macros: reading them out of .xlsm files, the language, Excel's
object model on the Qt-free engine, writing them back to an .xlsm, and
running them in the window as one undo step.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import io
import os

import pytest

from khervesheet.core.engine import Workbook
from khervesheet.core.vba import (VbaModule, VbaSyntaxError, compile_errors,
                                  make_interpreter, read_macros)
from khervesheet.core.vba.cfb import CompoundFile, write_compound
from khervesheet.core.vba.engine_host import EngineHost
from khervesheet.core.vba.extract import (codenames_from_package, compress,
                                          decompress, read_vba_project)
from khervesheet.core.vba.interp import Interpreter
from khervesheet.core.vba.package import add_vba
from khervesheet.core.vba.parser import parse_module
from khervesheet.core.vba.project_writer import build_vba_project
from khervesheet.core.vba.r1c1 import a1_to_r1c1, r1c1_to_a1

DATA = os.path.join(os.path.dirname(__file__), "data", "vba")


def _bas(name):
    with open(os.path.join(DATA, name)) as fh:
        return fh.read()


def _run(code, macro="Main", host=None):
    out = []
    mods = [VbaModule("Module1", code)]
    if host is None:
        it = Interpreter(mods, host_print=out.append)
    else:
        it = make_interpreter(mods, host, debug_print=out.append)
    it.run(macro)
    return out, it


# ── the container and the compression ────────────────────────────────
def test_compression_round_trip():
    for data in (b"", b"a", b"abcabcabcabc" * 400, os.urandom(9000),
                 b"Sub A()\r\n" + b"x = 1\r\n" * 2000):
        assert decompress(compress(data)) == data


def test_compound_file_round_trip():
    streams = {"PROJECT": b"x" * 10, "VBA/dir": os.urandom(5000),
               "VBA/Module1": os.urandom(300), "PROJECTwm": b""}
    cf = CompoundFile(write_compound(streams))
    for path, data in streams.items():
        assert cf.read(path) == data


def test_project_written_and_read_back():
    mods = [VbaModule("Module1", 'Sub Hi()\n    MsgBox "hi"\nEnd Sub'),
            VbaModule("Class1", "Public Name As String", "class"),
            VbaModule("Sheet1", "", "document")]
    back = {m.name: m for m in read_vba_project(build_vba_project(mods))}
    assert back["Module1"].code.strip() == mods[0].code
    assert back["Class1"].kind == "class"
    assert back["Sheet1"].kind == "document"
    assert "ThisWorkbook" in back           # Excel needs it


def _xlsm(modules, codenames=None):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    for i in range(1, 6):
        ws.cell(i + 1, 1, i)
        ws.cell(i + 1, 2, f"=A{i + 1}*2")
    wb.create_sheet("Report")
    buf = io.BytesIO()
    wb.save(buf)
    return add_vba(buf.getvalue(), build_vba_project(modules),
                   codenames or {"Sheet1": "Data", "Sheet2": "Report"})


def test_xlsm_package():
    data = _xlsm([VbaModule("Module1", "Sub A()\nEnd Sub")])
    assert [m.name for m in read_macros(data) if m.kind == "standard"] == \
        ["Module1"]
    assert codenames_from_package(data) == {"Sheet1": "Data",
                                            "Sheet2": "Report"}
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.load_workbook(io.BytesIO(data), keep_vba=True)
    assert wb.sheetnames == ["Data", "Report"]


# ── the language ─────────────────────────────────────────────────────
def test_language():
    out, it = _run(_bas("language.bas"))
    assert out == [
        "ok\t 3 \t 3 \t 6 \t 120", "okx", "i= 6", " 5", " 2 \ta\tb",
        "x\t 1", "y\t 2", "a-b-c\t 2 \tHe\tell\t 3 \t 4",
        "1,234.57\t25%\t2024-03-05\t3.142",
        " 3 \t 1 \t-1 \t 1024 \t 2.5 \t 8 \ta1\t 2 \t 4 \t 2.34",
        "err\t 11 \tDivision by zero", "handled\t 1000 \tcustom",
        "j\t 4 \tCollection\tDouble\tString\tTrue\tTrue\tFalse\t 1"]
    assert it.macros() == ["Main"]
    assert it.functions() == ["Add", "Fact"]


def test_class_module():
    mods = [VbaModule("Counter", "Private n As Long\n"
                      "Public Sub Bump(Optional by As Long = 1)\n"
                      "  n = n + by\nEnd Sub\n"
                      "Public Property Get Value() As Long\n"
                      "  Value = n\nEnd Property\n", "class"),
            VbaModule("Module1", "Sub Main()\n  Dim c As New Counter\n"
                      "  c.Bump: c.Bump 5\n  Debug.Print c.Value\nEnd Sub")]
    out = []
    Interpreter(mods, host_print=out.append).run("Main")
    assert out == [" 6"]


@pytest.mark.parametrize("src, message", [
    ("Sub A()\n  If x Then\nEnd Sub\n", "Block If without End If"),
    ("Sub A()\n  For i = 1 To 3\nEnd Sub\n", "For without Next"),
    ("Sub A()\n  With x\nEnd Sub\n", "With without End With"),
])
def test_compile_errors(src, message):
    with pytest.raises(VbaSyntaxError) as exc:
        parse_module(src, "M", "standard")
    assert exc.value.message == message
    assert compile_errors([VbaModule("M", src)])[0][0] == "M"


def test_r1c1():
    assert r1c1_to_a1("=RC[-1]+R1C1+SUM(R[-2]C:RC)", 4, 2) == \
        "=B5+$A$1+SUM(C3:C5)"
    assert r1c1_to_a1('="RC"&C[1]', 0, 0) == '="RC"&B:B'
    assert a1_to_r1c1("=B5+$A$1", 4, 2) == "=RC[-1]+R1C1"


# ── Excel's object model on the engine ───────────────────────────────
def test_object_model():
    wb = Workbook()
    wb.add_sheet("Sheet1")
    host = EngineHost(wb)
    out, _ = _run(_bas("object_model.bas"), "Fill", host)
    assert out == ["last\t 6 \t 55 \t 5", " 2 \t 2 \t 4",
                   "total\t 15 \t4.00\t=B6+1\t=RC[-1]+1",
                   "found\t$A$4\t$A$1:$C$6", " 2 \tOut\t 50 \t 1",
                   " 5 \t25", " 15 \t 30"]
    s1 = wb.sheet_by_name("Sheet1")
    assert s1.texts[(0, 0)] == "x"
    assert host.formats[("Sheet1", 0, 0)]["bold"] is True


def test_msgbox_and_inputbox_go_to_the_host():
    wb = Workbook()
    wb.add_sheet("Sheet1")
    host = EngineHost(wb, inputbox=lambda *a, **k: "7")
    _run('Sub Main()\n  Range("A1").Value = InputBox("n?") * 2\n'
         '  MsgBox "done " & Range("A1").Value\nEnd Sub', host=host)
    assert host.messages == ["done 14"]


def test_runtime_error_names_the_line():
    from khervesheet.core.vba.values import VbaError
    with pytest.raises(VbaError) as exc:
        _run("Sub Main()\n  Dim x\n  x = 1 / 0\nEnd Sub")
    assert exc.value.number == 11
    assert exc.value.line == 3


# ── in the window ────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    pytest.importorskip("openpyxl")
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    monkeypatch.setattr(win, "_confirm_python_trust", lambda *a, **k: True)
    # Macro Security and add-ins kept off the user's own settings.
    from khervesheet import macro_security
    monkeypatch.setenv("KHERVESHEET_ADDIN_DIR", str(tmp_path / "addins"))
    monkeypatch.setattr(macro_security, "_memory", {})
    yield win
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win._undo_stack.setClean()
    win.close()


SUMMARISE = '''Option Explicit
Sub Summarise()
    Dim ws As Worksheet, last As Long, total As Double, i As Long
    Set ws = Worksheets("Data")
    last = ws.Cells(ws.Rows.Count, 1).End(xlUp).Row
    For i = 2 To last
        total = total + ws.Cells(i, 2).Value
    Next i
    With Worksheets("Report")
        .Range("A1").Value = "Total"
        .Range("B1").Value = total
        .Range("A1:B1").Font.Bold = True
    End With
    Sheet1.Range("C1").Value = "done"
End Sub
Function Twice(x)
    Twice = x * 2
End Function
'''


def _text(sheet, r, c):
    it = sheet.table.item(r, c)
    return it.text() if it else ""


def test_window_runs_a_macro_as_one_undo_step(window, tmp_path):
    from khervesheet import macros
    path = tmp_path / "book.xlsm"
    path.write_bytes(_xlsm([VbaModule("Module1", SUMMARISE),
                            VbaModule("Sheet1", "", "document")]))
    window._open_path(str(path))
    assert macros.project(window).macros() == ["Summarise"]
    # Opened macros wait for Enable Content (Macro Security: notify).
    from khervesheet import macro_security
    assert macro_security.blocked(window)
    assert window._macro_bar.isVisibleTo(window)
    macro_security.enable(window)
    assert not macro_security.blocked(window)
    wb = window._workbook
    rep, data = wb.sheet_by_name("Report"), wb.sheet_by_name("Data")
    count = window._undo_stack.count()
    assert macros.run_macro(window, "Summarise")
    assert _text(rep, 0, 0) == "Total"
    assert float(_text(rep, 0, 1)) == 30
    assert _text(data, 0, 2) == "done"            # via the code name
    assert rep._cell_formats[(0, 0)].bold
    assert window._undo_stack.count() == count + 1
    window._undo_stack.undo()
    assert _text(rep, 0, 0) == "" and _text(data, 0, 2) == ""


def test_window_udf_and_persistence(window, tmp_path):
    from khervesheet import macros
    path = tmp_path / "book.xlsm"
    path.write_bytes(_xlsm([VbaModule("Module1", SUMMARISE)]))
    window._open_path(str(path))
    data = window._workbook.sheet_by_name("Data")
    from khervesheet import macro_security
    assert "TWICE" not in data._eval_ns         # disabled: #NAME?
    macro_security.enable(window)
    assert "TWICE" in data._eval_ns
    # code edits are undoable and keep the cells in step
    proj = macros.project(window)
    before = macros._snapshot(proj)
    proj.module("Module1").code += "\nSub Extra()\nEnd Sub\n"
    macros._push_change(window, before, "edit")
    assert "Extra" in proj.macros()
    window._undo_stack.undo()
    assert "Extra" not in macros.project(window).macros()
    # .ksheet keeps them, .xlsm export writes them for Excel
    ks = tmp_path / "book.ksheet"
    window._save_to_ksheet(str(ks))
    out = tmp_path / "out.xlsm"
    window._save_to_excel_now(str(out))
    assert [m.name for m in read_macros(str(out))
            if m.kind == "standard"] == ["Module1"]
    from khervesheet.mainwindow import MainWindow
    other = MainWindow()
    try:
        other._open_path(str(ks))
        assert macros.project(other).macros() == ["Summarise"]
    finally:
        other._undo_stack.setClean()
        other.close()
