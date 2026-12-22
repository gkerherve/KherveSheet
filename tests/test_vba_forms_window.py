"""UserForms in the window (offscreen): the dialogs answer the mouse and
the keyboard, a run is one undo step, errors in handlers are shown once,
and forms are saved with the workbook.

Copyright (C) 2026 Gwilherm Kerherve.  GPL-3.0-or-later.
"""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from khervesheet.core.vba import VbaModule  # noqa: E402
from khervesheet.core.vba.oforms_write import build  # noqa: E402
from test_vba_forms import GO, big_form, item  # noqa: E402
from test_vba_window import (app, click, example, make,  # noqa: E402,F401
                             sheet, spin)


def project(win, code, module=GO, layout=None):
    from khervesheet import macros
    form = VbaModule("Form1", code, "form",
                     designer=build(layout or big_form()))
    macros.set_project(win, macros.MacroProject(
        [VbaModule("Module1", module), form]))
    return macros


def view(win):
    return win._form_views[-1]


def face(win, name):
    v = view(win)
    return v.faces[v.form.named[name.lower()]]


class User:
    """Acts once the form is on screen; what goes wrong is raised after
    the macro, and the form never waits for ever."""

    def __init__(self, win, act):
        from PyQt5.QtCore import QTimer
        self.win, self.act, self.exc, self.done = win, act, None, False
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(5)

    def tick(self):
        if not getattr(self.win, "_form_views", None) or self.done:
            return
        self.done = True
        try:
            self.act()
        except BaseException as exc:
            self.exc = exc
        finally:
            for v in list(self.win._form_views):
                v.form.drop()

    def check(self):
        self.timer.stop()
        assert self.done, "no form was shown"
        if self.exc is not None:
            raise self.exc


def run(win, macros, act, macro="Go"):
    user = User(win, act)
    ok = macros.run_macro(win, macro)
    user.check()
    assert not getattr(win, "_form_views", None)
    assert not win._macro_running
    return ok


def test_modal_form_is_one_undo_step(app, make):
    from PyQt5.QtCore import QPoint, Qt
    from PyQt5.QtTest import QTest
    win = make()
    macros = project(win, '''
Private Sub OK_Click()
    Range("D1").Value = TextBox1.Text
    Range("D2").Value = Spin1.Value
    Range("D3").Value = Check1.Value
End Sub
Private Sub Tog_Click()
    Range("D4").Value = Tog.Value
End Sub''')
    s = sheet(win)

    def act():
        box = face(win, "TextBox1")
        box.w.selectAll()
        QTest.keyClicks(box.w, "abc")
        QTest.mouseClick(face(win, "Spin1").w.up, Qt.LeftButton)
        QTest.mouseClick(face(win, "Check1").w, Qt.LeftButton,
                         pos=QPoint(8, 10))
        QTest.mouseClick(face(win, "Tog").w, Qt.LeftButton)
        QTest.mouseClick(face(win, "OK").w, Qt.LeftButton)
        assert s.cell_text(0, 3) == "abc"       # at once, on the grid
        assert view(win).dialog.isModal()
    before = win._undo_stack.count()
    assert run(win, macros, act)
    assert [s.cell_text(r, 3) for r in range(4)] == \
        ["abc", "4.00", "FALSE", "TRUE"]
    assert s.cell_text(0, 0) == "abc"           # ControlSource A1
    assert win._undo_stack.count() == before + 1
    win._undo_stack.undo()
    assert not any(s.cell_text(r, c) for r in range(4) for c in (0, 3))
    assert not win.errors


def test_every_control_draws_and_follows_code(app, make):
    win = make()
    macros = project(win, "")

    def act():
        v = view(win)
        assert v.dialog.windowTitle() == 'Say "hé"'
        assert (v.dialog.width(), v.dialog.height()) == (400, 320)
        assert len(v.faces) == len([c for c in v.form.walk()
                                    if c.kind != "Page"])
        f = v.form.named
        f["label1"].set_member("caption", (), "A & B")
        assert face(win, "Label1").w.text() == "A & B"
        f["ok"].set_member("width", (), 30)
        assert face(win, "OK").w.width() == 40
        f["textbox1"].set_member("multiline", (), True)
        f["textbox1"].set_member("value", (), "a\r\nb")
        assert face(win, "TextBox1").w.toPlainText() == "a\nb"
        assert v.selection(f["textbox1"]) is not None
        f["combo1"].m_additem("one")
        f["combo1"].m_additem("two")
        v.flush()
        assert face(win, "Combo1").w.count() == 2
        f["combo1"].set_member("listindex", (), 1)
        assert face(win, "Combo1").w.currentText() == "two"
        f["combo1"].set_member("style", (), 2)
        assert not face(win, "Combo1").w.isEditable()
        f["check1"].set_member("backcolor", (), 255)
        assert "#ff0000" in face(win, "Check1").w.styleSheet()
        f["multi1"].set_member("value", (), 0)
        assert face(win, "Multi1").w.currentIndex() == 0
        assert face(win, "Opt1").w.isVisible()
        assert not face(win, "Pic").w.isVisible()
        v.form.p_controls().m_add("Forms.Label.1", "extra")
        assert face(win, "extra").w.isVisible()
        v.form.p_controls().m_remove("extra")
        assert not v.dialog.grab().isNull()
    run(win, macros, act)
    assert not win.errors


def test_keyboard(app, make):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    win = make()
    said = []
    macros = project(win, '''
Private Sub TextBox1_KeyPress(ByVal KeyAscii As MSForms.ReturnInteger)
    If KeyAscii >= 97 Then KeyAscii = KeyAscii - 32
    If KeyAscii = 48 Then KeyAscii = 0
End Sub
Private Sub TextBox1_Exit(ByVal Cancel As MSForms.ReturnBoolean)
    If Len(TextBox1) < 2 Then Cancel = True
End Sub
Private Sub OK_Click()
    Debug.Print "ok"
End Sub''')
    macros.project(win).listeners.append(said.append)

    def act():
        box, form = face(win, "TextBox1"), view(win).form
        assert form.active is box.c
        box.w.clear()
        QTest.keyClicks(box.w, "a0")
        assert box.w.text() == "A" == form.named["textbox1"].value
        QTest.keyClick(box.w, Qt.Key_Tab)
        assert form.active is box.c             # Exit said no
        QTest.keyClicks(box.w, "b")
        QTest.keyClick(box.w, Qt.Key_Tab)
        assert form.active.name == "OK"
        QTest.keyClick(face(win, "OK").w, Qt.Key_Return)
        QTest.keyClick(face(win, "OK").w, Qt.Key_Escape)
        assert not view(win).gone       # no Cancel button in use: stays
    run(win, macros, act)
    assert said == ["ok", "after"] and not win.errors


def test_error_in_a_handler_is_shown_once(app, make):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    win = make()
    macros = project(win, '''
Private Sub OK_Click()
    Range("A5").Value = 1
    Debug.Print 1 / 0
End Sub''', '''
Sub Go()
    On Error Resume Next        ' not asked about a handler's error
    Form1.Show
    Range("A6").Value = 1
End Sub''')
    ok = run(win, macros, lambda: QTest.mouseClick(face(win, "OK").w,
                                                   Qt.LeftButton))
    assert not ok and len(win.errors) == 1 and "'11'" in win.errors[0]
    s = sheet(win)
    assert s.cell_text(4, 0) and not s.cell_text(5, 0)
    win._undo_stack.undo()
    assert not s.cell_text(4, 0)


def test_hide_and_show_again_from_a_handler(app, make):
    """Me.Hide: another form: Me.Show, all inside one click."""
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QTest
    win = make()
    said = []
    macros = project(win, '''
Private n As Long
Private Sub OK_Click()
    n = n + 1
    If n > 1 Then Unload Me: Exit Sub
    Me.Hide
    Debug.Print Me.Visible
    Me.Show
    Debug.Print "back"
End Sub''')
    macros.project(win).listeners.append(said.append)

    def act():
        w = face(win, "OK").w
        QTimer.singleShot(50, lambda: QTest.mouseClick(w, Qt.LeftButton))
        QTest.mouseClick(w, Qt.LeftButton)
        assert said == ["False", "back"]
    run(win, macros, act)
    assert said[-1] == "after" and not win.errors


def test_modeless_form(app, make):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    win = make()
    macros = project(win, '''
Private Sub OK_Click()
    ActiveCell.Value = "x"
    ActiveCell.Offset(1, 0).Value = "y"
End Sub''', "Sub Go()\n    Form1.Show vbModeless\nEnd Sub")
    assert macros.run_macro(win, "Go")
    s, v, stack = sheet(win), view(win), win._undo_stack
    assert not v.dialog.isModal() and stack.count() == 0
    for col in (4, 5):                          # the grid stays usable
        s.table.setCurrentCell(0, col)
        QTest.mouseClick(face(win, "OK").w, Qt.LeftButton)
    assert stack.count() == 2 and stack.undoText() == "Form1: OK_Click"
    stack.undo()
    assert s.cell_text(1, 4) == "y" and not s.cell_text(1, 5)
    v.dialog.close()
    assert v.gone and not win._form_views
    # an edit of the code takes the old form away
    macros.run_macro(win, "Go")
    v = view(win)
    macros.project(win).invalidate()
    assert v.gone and not win._form_views


def test_list_clicks(app, make):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    win = make()
    layout = big_form()
    for i in layout.walk():
        if i.name == "List1":
            i.props.update(multiselect=0, columnwidths="", rowsource="")
    said = []
    macros = project(win, '''
Private Sub UserForm_Initialize()
    Dim i As Long
    For i = 1 To 300
        List1.AddItem "row " & i
        List1.List(i - 1, 1) = i * i
    Next i
End Sub
Private Sub List1_Click()
    Debug.Print List1.Value & "/" & List1.List(List1.ListIndex, 1)
End Sub
Private Sub List1_DblClick(ByVal Cancel As MSForms.ReturnBoolean)
    List1.RemoveItem List1.ListIndex
End Sub''', layout=layout)
    macros.project(win).listeners.append(said.append)

    def act():
        t = face(win, "List1").w
        assert t.topLevelItemCount() == 300
        at = t.visualItemRect(t.topLevelItem(2)).center()
        QTest.mouseClick(t.viewport(), Qt.LeftButton, pos=at)
        assert view(win).form.named["list1"].index == 2
        QTest.mouseDClick(t.viewport(), Qt.LeftButton, pos=at)
        view(win).flush()
        assert t.topLevelItemCount() == 299
    run(win, macros, act)
    assert said[0] == "row 3/9" and not win.errors


def test_refedit_reads_the_grid(app, make):
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QTableWidgetSelectionRange
    from khervesheet.vba_forms import RangePicker
    win = make()
    macros = project(win, "")

    def act():
        def pick():
            bar = next(w for w in app.topLevelWidgets()
                       if isinstance(w, RangePicker))
            sheet(win).table.setRangeSelected(
                QTableWidgetSelectionRange(1, 1, 3, 2), True)
            bar.accept()
        QTimer.singleShot(30, pick)
        view(win).pick_range(face(win, "Ref1"))
        assert view(win).form.named["ref1"].value == "Sheet1!$B$2:$C$4"
    run(win, macros, act)


@pytest.mark.parametrize("ext", ["ksheet", "xlsm"])
def test_forms_are_saved(app, make, tmp_path, ext):
    win = make()
    macros = project(win, "Private Sub OK_Click()\nEnd Sub\n")
    was = macros.project(win).module("Form1").designer
    sheet(win).table.setCurrentCell(0, 0)
    path = str(tmp_path / f"form.{ext}")
    (win._save_to_ksheet if ext == "ksheet" else win._save_to_excel)(path)
    again = make()
    again._open_path(path)
    again._macros_blocked = False
    mod = macros.project(again).module("Form1")
    assert mod.kind == "form" and mod.designer == was
    assert "OK_Click" in mod.code
    run(again, macros, lambda: None)


def test_example_user_forms(app, make, monkeypatch):
    from PyQt5.QtCore import QPoint, Qt
    from PyQt5.QtTest import QTest
    win = example(make, monkeypatch, 7)
    s = sheet(win)

    def act():
        QTest.mouseClick(face(win, "cmdAdd").w, Qt.LeftButton)
        said = view(win).form.named["lblmessage"]
        assert "name first" in said.prop("caption")
        QTest.keyClicks(face(win, "txtCustomer").w, "Eva")
        QTest.mouseClick(face(win, "optExpress").w, Qt.LeftButton,
                         pos=QPoint(8, 10))
        QTest.mouseClick(face(win, "spnQuantity").w.up, Qt.LeftButton)
        QTest.keyClicks(face(win, "txtQuantity").w, "x")
        QTest.mouseClick(face(win, "cmdAdd").w, Qt.LeftButton)
        assert said.prop("caption").startswith("1 added")
        QTest.keyClick(face(win, "txtCustomer").w, Qt.Key_Escape)
        assert not win._form_views
    user = User(win, act)
    click(win, "New order")
    user.check()
    assert [s.cell_text(9, c) for c in range(6)] == [
        "Eva", "Desk lamp", "2", "Express", "No", "63.00"]
    win._undo_stack.undo()
    assert not s.cell_text(9, 0) and not win._undo_stack.canUndo()
    click(win, "Find")
    QTest.keyClicks(face(win, "txtText").w, "chair")
    view(win).flush()
    t = face(win, "lstOrders").w
    assert t.topLevelItemCount() == 1
    QTest.mouseClick(t.viewport(), Qt.LeftButton,
                     pos=t.visualItemRect(t.topLevelItem(0)).center())
    assert s.table.selectedRanges()[0].topRow() == 7
    view(win).dialog.close()
    assert not win.errors and item
