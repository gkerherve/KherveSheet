"""The Developer tab: Record Macro, form controls, Design Mode, View
Code, Macro Security, Add-ins and XML maps.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import os

import pytest

from khervesheet.core import xml_maps as XM
from khervesheet.core.vba import record as R


# ── the recorder's VBA writer (no Qt) ─────────────────────────────────
def test_cells_become_statements():
    old = {(0, 0): "a"}
    new = {(0, 1): "Qty", (1, 1): "3", (2, 1): "4",
           (3, 1): "=SUM(B2:B3)", (1, 2): "=B2*2", (2, 2): "=B3*2",
           (4, 0): 'say "hi"'}
    lines = R.cell_lines(old, new, R.Ref())
    assert 'Range("A1").ClearContents' in lines
    assert 'Range("B1").Value = "Qty"' in lines
    assert 'Range("B2").Value = 3' in lines
    assert 'Range("B4").Formula = "=SUM(B2:B3)"' in lines
    # a filled-down formula is one R1C1 statement over the range
    assert 'Range("C2:C3").FormulaR1C1 = "=RC[-1]*2"' in lines
    assert 'Range("A5").Value = "say ""hi"""' in lines
    rel = R.cell_lines({}, {(3, 2): "5", (4, 2): "=C4+1"}, R.Ref((2, 2)))
    assert rel == ["ActiveCell.Offset(1, 0).Value = 5",
                   'ActiveCell.Offset(2, 0).FormulaR1C1 = "=R[-1]C+1"']


def test_formats_group_into_ranges():
    new = {(0, c): {"bold": True, "bg": "#ffff00"} for c in range(3)}
    new[(1, 0)] = {"b_bottom": (2.0, "#ff0000", 1)}
    lines = R.format_lines({(5, 5): {"bold": True}}, new, R.Ref())
    assert lines[:5] == ['Range("F6").ClearFormats',
                         'With Range("A1:C1")',
                         "    .Font.Bold = True",
                         "    .Interior.Color = RGB(255, 255, 0)",
                         "End With"]
    assert 'With Range("A2").Borders(xlEdgeBottom)' in lines
    assert "    .Weight = xlMedium" in lines
    assert "    .Color = RGB(255, 0, 0)" in lines
    # taking a fill off
    assert R.format_lines({(0, 0): {"bg": "#ff0000", "bold": True}},
                          {(0, 0): {"bold": True}}, R.Ref()) == \
        ['Range("A1").Interior.Pattern = xlNone']


def test_sizes_merges_and_procedure():
    ref = R.Ref()
    assert R.size_lines({}, {1: 20, 2: 20, 5: 9}, 8.43, ref, "col") == \
        ['Columns("B:C").ColumnWidth = 20', 'Columns("F:F").ColumnWidth = 9']
    assert R.size_lines({3: 30}, {}, 15, ref, "row") == \
        ['Rows("4:4").RowHeight = 15']
    assert R.merge_lines({(0, 0, 0, 1)}, {(2, 0, 3, 0)}, ref) == \
        ['Range("A1:B1").UnMerge', 'Range("A3:A4").Merge']
    code = R.procedure("Tidy", ["Range(\"A1\").Value = 1"], "Cleans up",
                       "Ctrl+Shift+T")
    assert code.splitlines()[:7] == [
        "Sub Tidy()", "'", "' Tidy Macro", "' Cleans up", "'",
        "' Keyboard Shortcut: Ctrl+Shift+T", "'"]
    assert R.shortcuts(code) == {"Ctrl+Shift+T": "Tidy"}


def test_recorded_code_runs_in_the_engine():
    """What the writer produces is VBA the interpreter runs, with the
    same result: borders keep their weight when a colour follows."""
    from khervesheet.core.engine import Workbook
    from khervesheet.core.vba import VbaModule, make_interpreter
    from khervesheet.core.vba.engine_host import EngineHost
    body = R.cell_lines({}, {(0, 0): "x", (1, 0): "2", (2, 0): "=A2*3"},
                        R.Ref())
    body += R.format_lines({}, {(0, 0): {"bold": True,
                                         "b_bottom": (2.0, "#ff0000", 2)}},
                           R.Ref())
    wb = Workbook()
    wb.add_sheet("Sheet1")
    host = EngineHost(wb)
    it = make_interpreter([VbaModule("Module1",
                                     R.procedure("M", body))], host)
    it.run("M")
    s = wb.sheet_by_name("Sheet1")
    assert s.text(2, 0) == "6.00"
    f = host.get_format("Sheet1", 0, 0)
    assert f["bold"] and f["b_bottom"] == {"style": "medium",
                                           "color": "#FF0000", "line": 2}


# ── XML maps (no Qt) ──────────────────────────────────────────────────
ORDERS = b"""<?xml version="1.0"?>
<orders xmlns="urn:shop"><order id="1"><customer><name>Ann</name>
<city>Leeds</city></customer><qty>3</qty></order>
<order id="2"><customer><name>Bob</name></customer><qty>5</qty>
<note>rush</note></order></orders>"""


def test_xml_map_inferred_read_and_written():
    mp = XM.infer(ORDERS)
    assert mp["row_path"] == ["orders", "order"]
    assert mp["columns"] == ["@id", "customer/name", "customer/city", "qty",
                             "note"]
    rows = XM.read(ORDERS, mp)
    assert rows == [["1", "Ann", "Leeds", "3", ""],
                    ["2", "Bob", "", "5", "rush"]]
    again = XM.write(mp, rows)
    assert XM.read(again, mp) == rows
    assert [XM.header(c) for c in mp["columns"]] == \
        ["id", "name", "city", "qty", "note"]
    with pytest.raises(ValueError):
        XM.parse(b'<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>')


# ── the window ────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    pytest.importorskip("openpyxl")
    from khervesheet import macro_security
    monkeypatch.setenv("KHERVESHEET_ADDIN_DIR", str(tmp_path / "addins"))
    monkeypatch.setattr(macro_security, "_memory", {})
    from khervesheet.mainwindow import MainWindow
    win = MainWindow()
    monkeypatch.setattr(win, "_add_recent", lambda _p: None)
    yield win
    if hasattr(win, "_ai_dock"):
        win._ai_dock._backend.shutdown()
    win._undo_stack.setClean()
    win.close()


def _put(s, r, c, text):
    from PyQt5.QtWidgets import QTableWidgetItem
    it = s.table.item(r, c)
    if it is None:
        s.table.setItem(r, c, QTableWidgetItem(text))
    else:
        it.setText(text)


def _select(s, r1, c1, r2=None, c2=None):
    from PyQt5.QtWidgets import QTableWidgetSelectionRange
    t = s.table
    t.clearSelection()
    t.setCurrentCell(r1, c1)
    t.setRangeSelected(QTableWidgetSelectionRange(
        r1, c1, r1 if r2 is None else r2, c1 if c2 is None else c2), True)


def test_record_and_replay(window):
    from khervesheet import macro_recorder as MR
    from khervesheet import macros
    win = window
    s = win._active_sheet()
    s.table.setCurrentCell(0, 0)
    MR.start(win, "Report", description="Builds the report",
             shortcut="Ctrl+Shift+R")
    assert win._record_act.isChecked()
    assert win._record_act.text() == "Stop Recording"
    _put(s, 0, 0, "Item")
    _put(s, 0, 1, "Qty")
    _put(s, 1, 1, "3")
    _put(s, 2, 1, "4")
    _put(s, 3, 1, "=SUM(B2:B3)")
    _select(s, 0, 0, 0, 1)
    win._bold_act.setChecked(True)
    win._toggle_bold()
    win._apply_fill_color("#ffff00")
    win._apply_border_preset("bottom")
    code = MR.stop(win)
    assert not win._record_act.isChecked()
    assert 'Range("B4").Formula = "=SUM(B2:B3)"' in code
    assert "' Keyboard Shortcut: Ctrl+Shift+R" in code
    assert "Report" in macros.project(win).macros()
    want = MR.sheet_state(s)
    # one undo step stores the macro
    assert win._undo_stack.text(win._undo_stack.index() - 1) == \
        "Record macro Report"
    # replayed on another sheet, it builds the same thing
    wb = win._workbook
    s2 = wb.all_sheets()[1]
    wb.tabs.setCurrentWidget(s2)
    assert macros.run_macro(win, "Report")
    got = MR.sheet_state(s2)
    assert got["cells"] == want["cells"] and got["fmt"] == want["fmt"]
    # the shortcut comment is bound
    keys = [sc.key().toString() for sc in win._macro_shortcuts]
    assert "Ctrl+Shift+R" in keys


def test_record_relative_rows_and_sheets(window):
    from khervesheet import macro_recorder as MR
    from khervesheet import macros
    win = window
    s = win._active_sheet()
    s.table.setCurrentCell(2, 2)
    win._relative_refs_act.setChecked(True)
    MR.start(win, "Rel")
    _put(s, 2, 2, "10")
    _put(s, 3, 2, "=C3*2")
    _select(s, 2, 2, 2, 3)
    s.merge_selection()
    s.table.setCurrentCell(5, 0)
    s._insert_row_above()
    code = MR.stop(win)
    assert "ActiveCell.Value = 10" in code
    assert 'ActiveCell.Offset(1, 0).FormulaR1C1 = "=R[-1]C*2"' in code
    assert "ActiveCell.Resize(1, 2).Merge" in code
    assert "ActiveCell.Offset(3, 0).EntireRow.Insert" in code
    win._relative_refs_act.setChecked(False)
    s2 = win._workbook.all_sheets()[1]
    win._workbook.tabs.setCurrentWidget(s2)
    s2.table.setCurrentCell(9, 4)
    assert macros.run_macro(win, "Rel")
    assert s2.cell_text(9, 4) == "10.00"
    assert s2._cell_formulas[(10, 4)] == "=E10*2"
    assert (9, 4, 1, 2) in s2._merged_ranges


def test_record_into_personal_workbook(window):
    from khervesheet import addins, macro_recorder as MR, macros
    win = window
    s = win._active_sheet()
    MR.start(win, "Hello", store="personal")
    _put(s, 0, 0, "hi")
    MR.stop(win)
    assert os.path.exists(addins.personal_path())
    assert "Hello" not in macros.project(win).macros()
    s2 = win._workbook.all_sheets()[1]
    win._workbook.tabs.setCurrentWidget(s2)
    macros.project(win).invalidate()
    assert macros.run_macro(win, "Hello")         # from any workbook
    assert s2.cell_text(0, 0) == "hi"


def test_form_controls(window, tmp_path):
    from khervesheet import form_controls as FC
    win = window
    s = win._active_sheet()
    FC.put(s, 1, 1, {"kind": "spin", "min": 0, "max": 3, "step": 1})
    assert s.cell_text(1, 1) == "0.00"
    w = s.table.columnWidth(1)
    for _ in range(5):                         # ▲ stops at the maximum
        FC.click(s, 1, 1, (w - 4, 2))
    assert s.cell_text(1, 1) == "3.00"
    FC.click(s, 1, 1, (w - 4, s.table.rowHeight(1) - 2))       # ▼
    assert s.cell_text(1, 1) == "2.00"
    assert not FC.click(s, 1, 1, (4, 4))         # the cell: just selects
    win._undo_stack.undo()
    assert s.cell_text(1, 1) == "3.00"
    # scroll bar linked to another cell; a click on the track jumps
    FC.put(s, 2, 1, {"kind": "scroll", "min": 0, "max": 100, "step": 5,
                     "link": "D3"})
    assert s.cell_text(2, 3) == "0.00"
    FC.click(s, 2, 1, (w - 4, 5))
    assert s.cell_text(2, 3) == "5.00"
    FC.click(s, 2, 1, (w // 2, 5))
    assert 40 <= float(s.cell_text(2, 3)) <= 60
    # option buttons sharing a link are one group
    FC.put(s, 4, 1, {"kind": "option", "label": "Fixed", "link": "E5"})
    FC.put(s, 5, 1, {"kind": "option", "label": "Variable", "link": "E5"})
    assert s.cell_text(4, 1) == "Fixed" and s.cell_text(4, 4) == "1.00"
    FC.click(s, 5, 1, (5, 5))
    assert s.cell_text(4, 4) == "2.00"
    # a list box gives its link the position, the cell the item
    FC.put(s, 7, 1, {"kind": "list", "items": "Red; Green; Blue",
                     "link": "E8"})
    assert s.cell_text(7, 1) == "Red"
    FC.choose(s, 7, 1, 2)
    assert s.cell_text(7, 1) == "Blue" and s.cell_text(7, 4) == "3.00"
    FC.put(s, 0, 0, {"kind": "group", "caption": "Inputs",
                     "range": "A1:C9"})
    assert FC.frames(s._cell_controls, (4, 2))
    with pytest.raises(ValueError):
        FC.put(s, 9, 1, {"kind": "option", "label": "x"})    # no link
    s.table.viewport().repaint()                       # they paint
    # saved and read back with the workbook
    path = str(tmp_path / "c.ksheet")
    win._save_to_ksheet(path)
    from khervesheet.mainwindow import MainWindow
    other = MainWindow()
    try:
        other._open_path(path)
        o = other._active_sheet()
        assert o._cell_controls[(1, 1)]["kind"] == "spin"
        assert o._cell_controls[(5, 1)]["link"] == "E5"
    finally:
        other._undo_stack.setClean()
        other.close()


def test_design_mode_and_view_code(window):
    from khervesheet import developer as D
    from khervesheet import form_controls as FC
    from khervesheet import macros
    win = window
    s = win._active_sheet()
    D.actions(win)
    FC.put(s, 1, 1, {"kind": "spin", "min": 0, "max": 9, "step": 1})
    D.set_design_mode(win, True)
    w = s.table.columnWidth(1)
    assert not FC.click(s, 1, 1, (w - 4, 2))        # selects, no change
    assert s.cell_text(1, 1) == "0.00"
    s.table.setCurrentCell(1, 1)
    D.view_code(win)
    name = s._cell_controls[(1, 1)]["macro"]
    assert name == "Spinner_B2_Change"
    assert name in macros.project(win).macros()
    # the macro runs after each change once Design Mode is off
    proj = macros.project(win)
    before = macros._snapshot(proj)
    mod = proj.modules[0]
    mod.code = mod.code.replace(f"Sub {name}()\n",
                                f"Sub {name}()\n    Range(\"D1\").Value = "
                                f"Range(\"B2\").Value * 10\n")
    macros._push_change(win, before, "edit")
    D.set_design_mode(win, False)
    FC.click(s, 1, 1, (w - 4, 2))
    assert s.cell_text(0, 3) == "10.00"
    # a button can run a macro too
    from khervesheet.cell_buttons import click_button, insert_button
    insert_button(s, 6, 1, {"label": "Go", "macro": name})
    click_button(s, 6, 1)
    assert s.cell_text(0, 3) == "10.00"
    # Developer tab: every group is there
    rb = win._ribbon
    names = [rb.tabText(i) for i in range(rb.count())]
    from PyQt5.QtWidgets import QToolButton
    page = rb.widget(names.index("Developer"))
    texts = {b.text().replace("\n", " ")
             for b in page.findChildren(QToolButton)}
    assert {"Record Macro", "Use Relative References", "Macro Security",
            "Add-ins", "Insert", "Design Mode", "Properties", "View Code",
            "Source", "Map Properties", "Refresh Data", "Import",
            "Export"} <= texts


AUTO = '''Sub Auto_Open()
    Range("A1").Value = "opened"
End Sub
Function Triple(x)
    Triple = x * 3
End Function
'''


def _xlsm(tmp_path, code):
    import io
    import openpyxl
    from khervesheet.core.vba import VbaModule
    from khervesheet.core.vba.package import add_vba
    from khervesheet.core.vba.project_writer import build_vba_project
    wb = openpyxl.Workbook()
    wb.active["B1"] = "=Triple(2)"
    buf = io.BytesIO()
    wb.save(buf)
    out = tmp_path / "book.xlsm"
    out.write_bytes(add_vba(buf.getvalue(), build_vba_project(
        [VbaModule("Module1", code)]), {}))
    return str(out)


def test_macro_security(window, tmp_path):
    from khervesheet import macro_security as MS, macros
    win = window
    path = _xlsm(tmp_path, AUTO)
    assert MS.level() == "notify"
    win._open_path(path)
    s = win._active_sheet()
    assert MS.blocked(win) and win._macro_bar.isVisibleTo(win)
    assert s.cell_text(0, 0) == ""                 # Auto_Open did not run
    assert "TRIPLE" not in s._eval_ns
    win._headless_open = True                       # no dialog in tests
    assert not macros.run_macro(win, "Auto_Open")
    win._headless_open = False
    MS.enable(win)                                  # Enable Content
    assert not MS.blocked(win) and s.cell_text(0, 0) == "opened"
    assert s.cell_text(0, 1) == "6.00"
    # trusted now: opening it again needs no click
    win._undo_stack.setClean()
    win._open_path(path)
    assert not MS.blocked(win)
    # Disable all: blocked without the bar
    MS.set_level("disable_all")
    MS._put(MS._TRUST, "{}")
    win._undo_stack.setClean()
    win._open_path(path)
    assert MS.blocked(win) and not win._macro_bar.isVisibleTo(win)
    MS.set_level("enable_all")
    win._undo_stack.setClean()
    win._open_path(path)
    assert not MS.blocked(win)


def test_addins(window, tmp_path):
    from khervesheet import addins, macros
    win = window
    bas = tmp_path / "Tools.bas"
    bas.write_text('Attribute VB_Name = "Tools"\n'
                   'Public Function Half(x)\n    Half = x / 2\nEnd Function\n'
                   'Sub Stamp()\n    Range("C1").Value = "stamped"\nEnd Sub\n')
    addins.set_listed([{"path": str(bas), "on": True}])
    addins.changed(win)
    s = win._active_sheet()
    assert "HALF" in s._eval_ns
    _put(s, 0, 0, "=Half(9)")
    assert s.cell_text(0, 0) == "4.50"
    assert macros.run_macro(win, "Stamp")
    assert s.cell_text(0, 2) == "stamped"
    from khervesheet.addins import AddinsDialog
    dlg = AddinsDialog(win)
    assert dlg.items() == [{"path": str(bas), "on": True}]
    dlg.close()
    addins.set_listed([{"path": str(bas), "on": False}])
    addins.changed(win)
    assert "HALF" not in s._eval_ns


def test_xml_import_refresh_export(window, tmp_path):
    from khervesheet import xml_maps as X
    win = window
    s = win._active_sheet()
    src = tmp_path / "orders.xml"
    src.write_bytes(ORDERS)
    s.table.setCurrentCell(1, 1)
    mp = X.import_xml(win, str(src))
    assert s.cell_text(1, 1) == "id" and s.cell_text(2, 2) == "Ann"
    assert s.cell_text(3, 5) == "rush"
    t = s._tables[0]
    assert (t.r1, t.c1, t.r2, t.c2) == (1, 1, 3, 5) and \
        mp["table"] == t.name
    assert X.maps(s)[0]["source"] == str(src)
    # the file grows; Refresh reads it again into the same table
    src.write_bytes(ORDERS.replace(
        b"</orders>", b'<order id="3"><customer><name>Cy</name>'
                      b'</customer><qty>=1+1</qty></order></orders>'))
    s.table.setCurrentCell(2, 2)
    assert X.refresh(win)
    assert s._tables[0].r2 == 4 and s.cell_text(4, 2) == "Cy"
    assert (4, 4) not in s._cell_formulas           # never a formula
    out = tmp_path / "out.xml"
    X.export_xml(win, str(out))
    back = XM.read(out.read_bytes(), X.maps(s)[0])
    assert back[2] == ["3", "Cy", "", "=1+1", ""]     # values, not text
    win._undo_stack.undo()                          # the refresh
    assert s._tables[0].r2 == 3 and s.cell_text(4, 2) == ""
    # a plain range exports with its header row as element names
    _put(s, 10, 1, "Name")
    _put(s, 10, 2, "Score 1")
    _put(s, 11, 1, "Ann")
    _put(s, 11, 2, "7")
    s.table.setCurrentCell(11, 1)
    mp2, rows = X.export_rows(s, None, 11, 1)
    assert mp2["columns"] == ["Name", "Score_1"] and rows == [["Ann", "7"]]
