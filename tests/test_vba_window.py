"""Macros in the window: a saved workbook's macros still work when it is
opened again, events run, buttons of an .xlsm come in with their macro,
hidden sheets and names are kept, workbooks are opened and saved.

Copyright (C) 2026 Gwilherm Kerherve.  GPL-3.0-or-later.
"""
import os
import sys
import time
import zipfile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from khervesheet.core.vba import VbaModule  # noqa: E402

ADDTAX = '''Function AddTax(amount As Double, Optional rate As Double = 0.2) _
        As Double
    AddTax = amount * (1 + rate)
End Function
'''


@pytest.fixture(scope="module")
def app():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(app, monkeypatch, tmp_path):
    from PyQt5.QtWidgets import QMessageBox
    from khervesheet import macro_security, macros
    from khervesheet.mainwindow import MainWindow
    monkeypatch.setenv("KHERVESHEET_ADDIN_DIR", str(tmp_path / "addins"))
    monkeypatch.setattr(macro_security, "_memory", {})
    monkeypatch.setattr(MainWindow, "_add_recent", lambda self, _p: None)
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.Yes)
    errors = []
    monkeypatch.setattr(macros, "_runtime_error",
                        lambda _w, e, _i: errors.append(str(e)))
    wins = []

    def new(modules=(), codenames=None):
        w = MainWindow()
        w.errors = errors
        wins.append(w)
        if modules:
            p = macros.MacroProject([VbaModule(*m) for m in modules])
            p.codenames = codenames or {}
            macros.set_project(w, p)
        return w
    yield new
    for w in wins:
        w._undo_stack.setClean()
        w._macro_project = None
        w.close()
        w.deleteLater()
    app.processEvents()


def spin(app, seconds=0.06):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def sheet(win, name=None):
    wb = win._workbook
    return wb.sheet_by_name(name) if name else wb.all_sheets()[0]


def typed(s, r, c, text):
    """As the user types it into the cell."""
    from PyQt5.QtWidgets import QTableWidgetItem
    if s.table.item(r, c) is None:
        s.table.blockSignals(True)
        s.table.setItem(r, c, QTableWidgetItem(""))
        s.table.blockSignals(False)
    s.table.item(r, c).setText(text)


@pytest.mark.parametrize("ext", [".ksheet", ".xlsm"])
def test_functions_work_after_reopening(app, make, tmp_path, ext):
    path = str(tmp_path / ("own" + ext))
    win = make([("Module1", ADDTAX)])
    typed(sheet(win), 0, 0, "100")
    typed(sheet(win), 0, 1, "=AddTax(A1)")
    assert sheet(win).cell_text(0, 1) == "120.00"
    (win._save_to_ksheet if ext == ".ksheet" else win._save_to_excel)(path)
    again = make()
    again._open_path(path)
    assert not again._macros_blocked
    assert sheet(again).cell_text(0, 1) == "120.00"
    typed(sheet(again), 0, 2, "=AddTax(A1,0.5)")
    assert sheet(again).cell_text(0, 2) == "150.00"


def test_a_foreign_file_stays_blocked(app, make, tmp_path, monkeypatch):
    from khervesheet import macro_security
    path = str(tmp_path / "foreign.ksheet")
    win = make([("Module1", ADDTAX)])
    typed(sheet(win), 0, 0, "=AddTax(100)")
    win._save_to_ksheet(path)
    monkeypatch.setattr(macro_security, "_memory", {})    # another machine
    other = make()
    other._open_path(path)
    assert other._macros_blocked
    macro_security.enable(other, path)
    assert sheet(other).cell_text(0, 0) == "120.00"


CHANGE = '''Private Sub Worksheet_Change(ByVal Target As Range)
    If Target.Column <> 1 Then Exit Sub
    Application.EnableEvents = False
    Target.Offset(0, 1).Value = "seen " & Target.Value
    Application.EnableEvents = True
End Sub
Private Sub Worksheet_SelectionChange(ByVal Target As Range)
    If Target.Address = "$E$5" Then Range("F5").Value = Target.Address
End Sub
'''


def test_change_and_selection_events(app, make):
    win = make([("Sheet1", CHANGE, "document")])
    s = sheet(win)
    typed(s, 2, 0, "hi")
    spin(app)
    assert s.cell_text(2, 1) == "seen hi"
    n = win._undo_stack.count()
    typed(s, 2, 3, "elsewhere")              # the handler does nothing …
    spin(app)
    assert win._undo_stack.count() == n + 1  # … and leaves no undo step
    s.table.setCurrentCell(4, 4)
    spin(app)
    assert s.cell_text(4, 5) == "$E$5"
    while win._undo_stack.canUndo():
        win._undo_stack.undo()
        spin(app, 0.03)
    assert s.cell_text(2, 0) == s.cell_text(2, 1) == ""
    assert win._undo_stack.canRedo()         # undoing fired nothing
    assert not win.errors


def test_macro_writes_fire_change(app, make):
    from khervesheet import macros
    win = make([("Sheet1", CHANGE, "document"),
                ("Module1", 'Sub Go()\nRange("A7").Value = 3\nEnd Sub')])
    assert macros.run_macro(win, "Go")
    assert sheet(win).cell_text(6, 1) == "seen 3"
    win._undo_stack.undo()
    assert sheet(win).cell_text(6, 1) == ""


def test_workbook_events_and_blocking(app, make):
    code = '''Private Sub Workbook_SheetChange(ByVal Sh As Object, _
        ByVal Target As Range)
    Application.EnableEvents = False
    Sh.Range("H1").Value = Sh.Name & Target.Address
    Application.EnableEvents = True
End Sub
Private Sub Workbook_BeforeClose(Cancel As Boolean)
    Cancel = True
End Sub'''
    win = make([("ThisWorkbook", code, "document")])
    s = sheet(win)
    win._macros_blocked = True
    typed(s, 0, 0, "1")
    spin(app)
    assert s.cell_text(0, 7) == ""
    win._macros_blocked = False
    typed(s, 1, 0, "1")
    spin(app)
    assert s.cell_text(0, 7) == "Sheet1$A$2"
    win.show()
    assert not win.close()                   # Cancel = True


def test_module_variables_last_between_runs(app, make):
    from khervesheet import macros
    win = make([("Module1", 'Dim n As Long\nSub Go()\nn = n + 1\n'
                            'Range("A1").Value = n\nEnd Sub')])
    macros.run_macro(win, "Go")
    macros.run_macro(win, "Go")
    assert sheet(win).cell_text(0, 0).startswith("2")


def test_ontime(app, make):
    from khervesheet import macros
    win = make([("Module1", '''Sub Go()
    Application.OnTime Now, "Later"
End Sub
Sub Later()
    Range("A1").Value = "later"
End Sub''')])
    macros.run_macro(win, "Go")
    assert sheet(win).cell_text(0, 0) == ""
    spin(app, 0.2)
    assert sheet(win).cell_text(0, 0) == "later"


@pytest.mark.parametrize("ext", [".ksheet", ".xlsx"])
def test_what_macros_made_is_saved(app, make, tmp_path, ext):
    from khervesheet import macros
    win = make([("Module1", '''Sub Go()
    Dim ws As Worksheet
    Range("A1").Value = 4
    Range("A2").Value = 9
    ActiveWorkbook.Names.Add "Both", "=Sheet1!$A$1:$A$2"
    Range("B1").Formula = "=SUM(Both)"
    Range("A1:A2").FormatConditions.Add(xlExpression, , "=A1>5") _
        .Interior.Color = RGB(0, 255, 0)
    Range("A1").AddComment "note"
    Rows(6).Hidden = True
    Set ws = Worksheets.Add(After:=Worksheets(Worksheets.Count))
    ws.Name = "Secret"
    ws.Range("A1").Value = 1
    ws.Visible = xlSheetHidden
    Worksheets("Sheet1").Activate
    With ActiveSheet.ChartObjects.Add(200, 20, 300, 200)
        .Name = "Pic"
        .Chart.SetSourceData Range("A1:A2")
        .Chart.Axes(xlValue).MaximumScale = 40
    End With
End Sub''')])
    assert macros.run_macro(win, "Go"), win.errors
    path = str(tmp_path / ("made" + ext))
    (win._save_to_ksheet if ext == ".ksheet" else win._save_to_excel)(path)
    again = make()
    again._open_path(path)
    wb, s = again._workbook, sheet(again)
    assert s.cell_text(0, 1) == "13.00"
    assert "both" in wb.defined_names
    assert s._fmt_delegate.cond_engine.look(1, 0)["fill"].lower() == "#00ff00"
    assert s._fmt_delegate.cond_engine.look(0, 0) is None
    assert s._cell_notes[(0, 0)]["text"].endswith("note")
    assert s.table.isRowHidden(5)
    secret = wb.sheet_by_name("Secret")
    assert not wb.tabs.isTabVisible(wb.tabs.indexOf(secret))
    assert len(s._charts) == 1
    if ext == ".ksheet":
        assert s._charts[0]._macro_name == "Pic"
        assert s._charts[0]._ax.get_ylim()[1] == 40


VML = '''<xml xmlns:v="urn:schemas-microsoft-com:vml"
 xmlns:x="urn:schemas-microsoft-com:office:excel"><v:shape id="s1">
 <v:textbox><div><font size="220">Do &amp; Go</font></div></v:textbox>
 <x:ClientData ObjectType="Button"><x:Anchor>
  2, 5, 1, 2, 4, 2, 3, 2</x:Anchor>
  <x:FmlaMacro>[0]!Go</x:FmlaMacro></x:ClientData></v:shape></xml>'''


def test_excel_buttons_run_their_macro(app, make, tmp_path):
    from khervesheet.cell_buttons import click_button
    path = str(tmp_path / "b.xlsm")
    win = make([("Module1",
                 'Sub Go()\nRange("A1").Value = "ran"\nEnd Sub')])
    win._save_to_excel(path)
    new = str(tmp_path / "c.xlsm")
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(new, "w") as b:
        for n in a.namelist():
            if n != "xl/worksheets/_rels/sheet1.xml.rels":
                b.writestr(n, a.read(n))
        b.writestr("xl/drawings/vmlDrawing1.vml", VML)
        b.writestr("xl/worksheets/_rels/sheet1.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Id="rId9" Type="x" '
            'Target="../drawings/vmlDrawing1.vml"/></Relationships>'))
    again = make()
    again._open_path(new)
    from khervesheet import macro_security
    macro_security.enable(again, new)
    s = sheet(again)
    assert s._cell_buttons[(1, 2)]["label"] == "Do & Go"
    assert s._merged_ranges == [(1, 2, 2, 2)]
    click_button(s, 1, 2)
    assert s.cell_text(0, 0) == "ran"


def test_open_change_and_save_another_workbook(app, make, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from khervesheet import macros
    book = openpyxl.Workbook()
    ws = book.active
    ws["A1"], ws["A2"], ws["B1"] = 5, 7, "=SUM(A1:A2)"
    ws["C1"] = "keep"
    ws["C1"].font = openpyxl.styles.Font(strike=True)
    ws.freeze_panes = "B2"
    path = str(tmp_path / "data.xlsx")
    book.save(path)
    win = make([("Module1", f'''Sub Go()
    Dim wb As Workbook
    Set wb = Workbooks.Open("{path}")
    ThisWorkbook.Sheets(1).Range("A1").Value = wb.Sheets(1).Range("B1").Value
    wb.Sheets(1).Range("A1").Value = 10
    wb.Sheets(1).Range("A1").Font.Bold = True
    wb.Close SaveChanges:=True
End Sub''')])
    assert macros.run_macro(win, "Go"), win.errors
    assert sheet(win).cell_text(0, 0).startswith("12")
    ws = openpyxl.load_workbook(path).active
    assert ws["A1"].value == 10 and ws["A1"].font.b
    assert ws["B1"].value == "=SUM(A1:A2)"
    assert ws["C1"].font.strike and ws.freeze_panes == "B2"
    assert not getattr(win, "_macro_windows", None)


def test_a_workbook_left_open_gets_a_window(app, make):
    from khervesheet import macros
    win = make([("Module1", 'Sub Go()\nWorkbooks.Add\n'
                            'Range("B2").Value = "new"\nEnd Sub')])
    assert macros.run_macro(win, "Go"), win.errors
    (other,) = win._macro_windows
    assert sheet(other).cell_text(1, 1) == "new"
    assert sheet(win).cell_text(1, 1) == ""
    other._undo_stack.setClean()
    other.close()


# ── the shipped macro examples ───────────────────────────────────────
_EX = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "examples", "macros")


def example(make, monkeypatch, number):
    from PyQt5.QtWidgets import QMessageBox
    from khervesheet.core.vba import compile_errors
    from khervesheet import macros
    said = []
    monkeypatch.setattr(QMessageBox, "exec_",
                        lambda self: said.append(self.text()) or 0)
    name = next(n for n in os.listdir(_EX)
                if n.startswith(f"{number} ") and n.endswith(".ksheet"))
    win = make()
    win._open_path(os.path.join(_EX, name))
    win._headless_open = True                # MsgBox does not wait
    assert not win._macros_blocked           # ships with the app
    assert compile_errors(macros.project(win).modules) == []
    for s in win._workbook.all_sheets():
        assert "#NAME?" not in s._shadow.values()
    return win


def click(win, label, s=None):
    from khervesheet.cell_buttons import click_button
    s = s or sheet(win)
    at = next(k for k, b in s._cell_buttons.items() if b["label"] == label)
    done = click_button(s, *at)
    assert done["macro"], (label, win.errors)
    assert not win.errors


def column(s, c, r1, r2):
    return [s.cell_text(r, c) for r in range(r1, r2)]


def test_example_functions(app, make, monkeypatch):
    s = sheet(example(make, monkeypatch, 1))
    assert [s.cell_text(5, c) for c in range(2, 7)] == [
        "216.00", "189.00", "162.00", "standard", "OC"]
    typed(s, 15, 0, "=AddTax(250)")
    assert s.cell_text(15, 0) == "300.00"


def test_example_first_macros(app, make, monkeypatch):
    win = example(make, monkeypatch, 2)
    s = sheet(win)
    click(win, "Fill")
    assert s.cell_text(15, 8) == "64"
    click(win, "Colour")
    assert s._cell_formats[(8, 3)].bg_color.lower() == "#fef08a"
    click(win, "Total")
    assert s.cell_text(16, 8) == "288"
    click(win, "Clear")
    assert not s.cell_text(15, 8)
    for _ in range(4):
        win._undo_stack.undo()
    assert s.cell_text(15, 8) == "64" and not win._undo_stack.canUndo()


def test_example_report(app, make, monkeypatch):
    win = example(make, monkeypatch, 3)
    for _ in range(2):
        click(win, "Build report")
        rep = sheet(win, "Report")
        values = [float(t.replace(",", "")) for t in column(rep, 1, 3, 7)]
        assert values == sorted(values, reverse=True) and values[-1] > 0
        shares = [float(t[:-1]) for t in column(rep, 2, 3, 7)]
        assert abs(sum(shares) - 100) < 0.3
        assert rep.cell_text(3, 2).endswith("%")
        assert len(rep._charts) == 1
    click(win, "Remove report")
    assert win._workbook.sheet_by_name("Report") is None


def test_example_cleaning(app, make, monkeypatch):
    win = example(make, monkeypatch, 4)
    s = sheet(win)
    before = column(s, 0, 7, 16)
    click(win, "Tidy")
    click(win, "Duplicates")
    click(win, "Sort")
    assert column(s, 0, 7, 14) == ["Chloe Martin", "Eva Rossi", "Ann Smith",
                                   "Finn Olsen", "Bob Jones", "Dan Brown",
                                   ""]
    click(win, "Filter")
    assert [s.table.isRowHidden(r) for r in range(7, 13)] == \
        [False] * 4 + [True] * 2
    click(win, "Show all")
    assert not s.table.isRowHidden(12)
    click(win, "Restore")
    assert column(s, 0, 7, 16) == before


def test_example_events(app, make, monkeypatch):
    win = example(make, monkeypatch, 5)
    s, log = sheet(win), sheet(win, "Log")
    typed(s, 4, 1, "10")
    spin(app)
    assert s.cell_text(4, 4).startswith("20")
    assert s._cell_formats[(4, 1)].font_color.lower() == "#b91c1c"
    assert log.cell_text(4, 1) == "Bolts"
    assert float(log.cell_text(4, 2)) == 10
    s.table.cellDoubleClicked.emit(5, 3)
    spin(app)
    assert s.cell_text(5, 3) == "yes" and not win.errors


def test_example_numerical(app, make, monkeypatch):
    win = example(make, monkeypatch, 6)
    s = sheet(win)
    click(win, "Solve")
    assert abs(float(s.cell_text(24, 3)) - 0.739085) < 1e-4
    click(win, "Integrate")
    assert s.cell_text(13, 1).startswith("2.0000")
    click(win, "Dice")
    assert sum(float(t) for t in column(s, 1, 8, 19)) == 5000
    assert len(s._charts) == 1
    click(win, "Clear")
    assert not s._charts
