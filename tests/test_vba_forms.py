"""UserForms without Qt: reading their layout from a file (whole, cut
short or damaged), writing it back, and the forms and controls macros
use, with the user played by a script.

Copyright (C) 2026 Gwilherm Kerherve.  GPL-3.0-or-later.
"""
import os
import random
import struct
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from khervesheet.core.engine import Workbook  # noqa: E402
from khervesheet.core.vba import (VbaError, VbaModule,  # noqa: E402
                                  make_interpreter)
from khervesheet.core.vba.engine_host import EngineHost  # noqa: E402
from khervesheet.core.vba.extract import read_vba_project  # noqa: E402
from khervesheet.core.vba.oforms import Item, read_layout  # noqa: E402
from khervesheet.core.vba.oforms_write import build  # noqa: E402
from khervesheet.core.vba.project_writer import \
    build_vba_project  # noqa: E402


def item(kind, name, left=0, top=0, width=72, height=18, *kids, **props):
    return Item(kind, name, {"left": left, "top": top, "width": width,
                             "height": height, **props}, list(kids))


def big_form(modal=True):
    """One of every control, with a Frame in a Page of a MultiPage."""
    font = {"name": "Arial", "size": 12.0, "bold": True}
    return Item("UserForm", "Form1", {
        "caption": 'Say "hé"', "clientwidth": 300.0, "clientheight": 240.0,
        "startupposition": 2, "showmodal": modal}, [
        item("Label", "Label1", 6, 6, caption="Name:", accelerator="N",
             font=font, textalign=2),
        item("TextBox", "TextBox1", 60, 6, value="née", maxlength=9,
             controlsource="A1", tag="t", controltiptext="who"),
        item("CommandButton", "OK", 6, 30, caption="OK", default=True),
        item("CommandButton", "No", 90, 30, caption="No", cancel=True,
             enabled=False),
        item("CheckBox", "Check1", 6, 54, caption="On", value=True),
        item("ToggleButton", "Tog", 90, 54, caption="T", value=False),
        item("ListBox", "List1", 6, 80, 90, 60, columncount=2,
             columnwidths="40 pt;0 pt", multiselect=1, rowsource="B1:C3"),
        item("ComboBox", "Combo1", 110, 80, value="x", style=0),
        item("SpinButton", "Spin1", 200, 80, 12, 24, min=1, max=9, value=3),
        item("ScrollBar", "Scroll1", 220, 80, 12, 60, max=50, value=7),
        item("Image", "Pic", 240, 80, 40, 40, visible=False),
        item("RefEdit", "Ref1", 110, 110),
        item("MultiPage", "Multi1", 6, 150, 200, 80,
             Item("Page", "Page1", {"caption": "One"}, [
                 item("Frame", "Frame1", 5, 5, 100, 50,
                      item("OptionButton", "Opt1", 4, 4, caption="a",
                           value=True),
                      item("OptionButton", "Opt2", 4, 22, caption="b",
                           groupname="g"), caption="Box")]),
             Item("Page", "Page2", {"caption": "Two"}), value=1),
        item("TabStrip", "Tabs1", 210, 150, 80, 60,
             tabs=[{"name": "A", "caption": "First"},
                   {"name": "B", "caption": "Second"}]),
    ])


# ── the file format ──────────────────────────────────────────────────
def test_layout_round_trip():
    form = big_form(modal=False)
    got = read_layout(build(form), "Form1")
    assert not got.props.get("_problems")
    want = {i.name: i for i in form.walk()}
    have = {i.name: i for i in got.walk()}
    assert list(want) == list(have)
    for name, i in want.items():
        assert have[name].kind == i.kind
        for key, v in i.props.items():
            if key in ("font", "tabs"):
                continue
            g = have[name].props.get(key, None if v else v)
            assert g == (pytest.approx(v, abs=0.3) if isinstance(v, float)
                         else v), (name, key)
    assert have["Label1"].props["font"]["size"] == 12.0
    assert have["Label1"].props["font"]["bold"]
    assert [t["caption"] for t in have["Tabs1"].props["tabs"]] == \
        ["First", "Second"]
    assert got.props["caption"] == 'Say "hé"'
    assert got.props["clientwidth"] == 300.0
    assert got.props["startupposition"] == 2
    assert got.props["showmodal"] is False
    frame = have["Frame1"]
    assert [c.name for c in frame.children] == ["Opt1", "Opt2"]


def test_vba_project_keeps_the_designer():
    code = "Private Sub OK_Click()\n    Unload Me\nEnd Sub\n"
    mods = [VbaModule("Module1", "Sub A()\nEnd Sub\n"),
            VbaModule("Form1", code, "form", designer=build(big_form()))]
    data = build_vba_project(mods, None)
    back = {m.name: m for m in read_vba_project(data)}
    assert back["Form1"].kind == "form"
    assert back["Form1"].designer == mods[1].designer
    assert back["Form1"].code.strip() == code.strip()
    # saved again from what was read: nothing lost
    again = read_vba_project(build_vba_project(list(back.values()), data))
    assert {m.name: m.designer for m in again}["Form1"] == mods[1].designer


def test_module_dict_round_trip():
    m = VbaModule("Form1", "x = 1", "form", designer=build(big_form()))
    got = VbaModule.from_dict(m.to_dict())
    assert got.designer == m.designer and got.kind == "form"
    broken = m.to_dict()
    broken["designer"]["f"] = "@@not base64"
    assert VbaModule.from_dict(broken).layout().kind == "UserForm"


def damaged():
    whole = build(big_form())
    for key in ("f", "o"):
        n = len(whole[key])
        for cut in range(0, n, max(n // 60, 1)):
            yield {**whole, key: whole[key][:cut]}
        yield {k: v for k, v in whole.items() if k != key}
    rnd = random.Random(4)
    for _ in range(400):
        key = rnd.choice(list(whole))
        data = bytearray(whole[key])
        for _ in range(rnd.randint(1, 6)):
            if data:
                data[rnd.randrange(len(data))] = rnd.choice(
                    (0, 1, 0x7F, 0xFF, rnd.randrange(256)))
        yield {**whole, key: bytes(data)}
    yield {}
    yield {"f": b"\xff" * 5000, "o": b""}
    huge = bytearray(whole["o"])
    struct.pack_into("<H", huge, 2, 0xFFFF)
    yield {**whole, "o": bytes(huge)}


def test_damaged_layouts_never_raise():
    """A cut or altered file gives the controls that can still be read;
    each such form also loads."""
    seen = 0
    for i, streams in enumerate(damaged()):
        form = read_layout(streams, "Form1")
        assert form.kind == "UserForm" and form.name == "Form1"
        assert sum(1 for _ in form.walk()) < 5000
        seen += bool(form.props.get("_problems"))
        if i % 9 == 0:
            it = run("", designer=streams)[0]
            it.forms.default(it.modules["form1"])
    assert seen > 50                    # they are reported, not hidden


def test_a_storage_that_holds_itself():
    """Containers nested without end, as a crafted file could have."""
    streams = build(big_form())
    deep = {}
    inner = [k for k in streams if k.endswith("/f")][0]
    for depth in range(60):
        deep["i13/" * depth + "f"] = streams["f"]
        deep["i13/" * depth + "o"] = streams["o"]
    assert inner
    form = read_layout(deep, "Form1")
    assert sum(1 for _ in form.walk()) < 5000


# ── running forms ────────────────────────────────────────────────────
def run(form_code, module="", layout=None, designer=None, cells=()):
    """(interpreter, host, sheet, lines printed)"""
    wb = Workbook()
    s = wb.add_sheet("Sheet1")
    for r, c, v in cells:
        s.set_cell(r, c, v)
    host, said = EngineHost(wb), []
    form = VbaModule("Form1", form_code, "form", designer=designer
                     if designer is not None else
                     build(layout or big_form()))
    it = make_interpreter([VbaModule("Module1", module), form], host,
                          debug_print=said.append)
    return it, host, s, said


def play(it, host, script, macro="Go"):
    """Run *macro*; *script(form)* is the user in front of the form."""
    host.on_form = script
    try:
        return it.run(macro)
    finally:
        host.on_form = None


GO = "Sub Go()\n    Form1.Show\n    Debug.Print \"after\"\nEnd Sub\n"


def test_order_of_events():
    code = '''
Private Sub UserForm_Initialize()
    Debug.Print "init"
End Sub
Private Sub UserForm_Activate()
    Debug.Print "activate " & Me.Caption
End Sub
Private Sub UserForm_QueryClose(Cancel As Integer, CloseMode As Integer)
    Debug.Print "query " & CloseMode
End Sub
Private Sub UserForm_Terminate()
    Debug.Print "end"
End Sub
Private Sub OK_Click()
    Unload Me
End Sub
'''
    it, host, _s, said = run(code, GO)
    play(it, host, lambda f: f.named["ok"].user_click())
    assert said == ["init", 'activate Say "hé"', "query 1", "end", "after"]
    said.clear()
    play(it, host, lambda f: f.user_close())
    assert said == ["init", 'activate Say "hé"', "query 0", "end", "after"]


def test_query_close_can_refuse():
    code = '''
Private Sub UserForm_QueryClose(Cancel As Integer, CloseMode As Integer)
    If CloseMode = vbFormControlMenu Then Cancel = True: Me.Hide
End Sub
'''
    it, host, _s, said = run(code, '''
Sub Go()
    Form1.TextBox1 = "kept"
    Form1.Show
    Debug.Print Form1.TextBox1.Text, UserForms.Count
    Unload Form1
    Debug.Print UserForms.Count
End Sub''')
    play(it, host, lambda f: f.user_close())
    assert said[0].split() == ["kept", "1"] and said[1].strip() == "0"


def test_load_show_modeless_and_controls():
    it, host, _s, said = run("Public Answer As Long", '''
Sub Go()
    Dim c As Object, n As Long, t As String
    Load Form1
    Form1.Answer = 42
    Form1.Show vbModeless
    Debug.Print Form1.Visible, Form1.Answer
    For Each c In Form1.Controls
        If TypeOf c Is MSForms.OptionButton Then n = n + 1
        If TypeName(c) = "TextBox" Then t = c.Name
    Next c
    Debug.Print n, t, Form1.Controls("textbox1").Tag, Form1!Combo1.Value
    Form1.Frame1.Caption = "New"
    Debug.Print Form1.Controls("Frame1").Controls.Count, _
        Form1.Multi1.Pages(0).Caption, Form1.Multi1.Value
    Unload Form1
    Debug.Print UserForms.Count
End Sub''')
    play(it, host, None)
    lines = [x.split() for x in said]
    assert lines == [["True", "42"], ["2", "TextBox1", "t", "x"],
                     ["2", "One", "1"], ["0"]]


def test_two_instances_are_apart():
    it, host, _s, said = run("Public N As Long", '''
Sub Go()
    Dim a As New Form1, b As Form1
    Set b = New Form1
    a.N = 1: b.N = 2
    a.TextBox1.Text = "a": b.TextBox1.Text = "b"
    Debug.Print a.N & b.N & a.TextBox1 & b.TextBox1
End Sub''')
    play(it, host, None)
    assert said == ["12ab"]


def test_text_keys_and_change():
    code = '''
Private Sub TextBox1_KeyPress(ByVal KeyAscii As MSForms.ReturnInteger)
    If KeyAscii < 48 Or KeyAscii > 57 Then KeyAscii = 0
End Sub
Private Sub TextBox1_Change()
    Debug.Print "change " & TextBox1.Text
End Sub
Private Sub TextBox1_Exit(ByVal Cancel As MSForms.ReturnBoolean)
    If TextBox1.Text = "" Then Cancel = True: Debug.Print "stay"
End Sub
Private Sub OK_Enter()
    Debug.Print "enter OK"
End Sub
'''
    it, host, s, said = run(code, GO)

    def user(f):
        box, ok = f.named["textbox1"], f.named["ok"]
        assert box.user_focus()
        assert box.user_keypress("x") == "" and box.user_keypress("7") == "7"
        box.user_text("7")
        box.user_text("")
        assert ok.user_focus() is False and f.active is box
        box.user_text("0123456789AB")
        assert box.value == "012345678"        # MaxLength
        assert ok.user_focus() and f.active is ok
    play(it, host, user)
    assert said == ["change 7", "change", "stay", "change 012345678",
                    "enter OK", "after"]
    assert s._cell_text(0, 0) == "12345678.00"     # ControlSource


def test_options_checks_spin_and_scroll():
    code = '''
Private Sub Opt1_Click(): Debug.Print "1": End Sub
Private Sub Opt2_Change(): Debug.Print "2 " & Opt2.Value: End Sub
Private Sub Check1_Click(): Debug.Print "check " & Check1.Value: End Sub
Private Sub Spin1_SpinUp(): Debug.Print "up " & Spin1.Value: End Sub
Private Sub Spin1_SpinDown(): Debug.Print "down " & Spin1.Value: End Sub
Private Sub Scroll1_Scroll(): Debug.Print "scroll " & Scroll1: End Sub
Private Sub Scroll1_Change(): Debug.Print "at " & Scroll1: End Sub
'''
    form = big_form()
    for i in form.walk():
        i.props.pop("groupname", None)
    it, host, _s, said = run(code, GO, form)

    def user(f):
        n = f.named
        n["opt2"].user_click()
        n["opt2"].user_click()          # already chosen: nothing
        assert n["opt1"].value is False
        n["check1"].user_click()
        n["spin1"].user_spin(True)
        n["spin1"].user_spin(False)
        n["scroll1"].user_scroll(20, dragging=True)
        n["scroll1"].user_scroll(20)
    play(it, host, user)
    assert said == ["2 True", "check False", "up 4", "down 3", "scroll 20",
                    "at 20", "after"]


def test_lists():
    it, host, _s, said = run('''
Private Sub Combo1_Change()
    Debug.Print "combo " & Combo1.ListIndex & " " & Combo1.Text
End Sub''', '''
Sub Go()
    With Form1.Combo1
        .AddItem "Red": .AddItem "Blue": .AddItem "Green", 1
        .Column(1, 0) = "r"
        Debug.Print .ListCount & .List(1) & .List(0, 1)
        .RemoveItem 0
        .Value = "Blue"
        .Clear
        .List = Array("p", "q")
        .ListIndex = 1
    End With
    Form1.Show
    Dim i As Long
    For i = 0 To Form1.List1.ListCount - 1
        If Form1.List1.Selected(i) Then Debug.Print Form1.List1.List(i, 1)
    Next i
    On Error Resume Next
    Form1.List1.AddItem "no"
    Debug.Print Err.Number
    Err.Clear
    Debug.Print Form1.Combo1.List(9)
    Debug.Print Err.Number
End Sub''', cells=[(0, 1, "a"), (0, 2, "1"), (1, 1, "b"), (1, 2, "2"),
                   (2, 1, "c"), (2, 2, "3")])

    def user(f):
        f.named["list1"].user_select([0, 2])
        f.named["combo1"].user_text("typed")
        f.named["combo1"].user_text("P")        # a row, whatever the case
        f.m_hide()
    play(it, host, user)
    assert [x.strip() for x in said] == [
        "3Greenr", "combo 1 Blue", "combo -1", "combo 1 q",
        "combo -1 typed", "combo 0 p", "1", "3", "70", "381"]


def test_controls_added_at_run_time():
    it, host, _s, said = run('''
Private WithEvents made As MSForms.CommandButton
Private Sub UserForm_Initialize()
    Set made = Me.Controls.Add("Forms.CommandButton.1", "cmdNew", True)
    made.Caption = "New"
    made.Left = 5
End Sub
Private Sub made_Click()
    Debug.Print made.Name & made.Left
    Me.Controls.Remove "cmdNew"
End Sub''', GO)

    def user(f):
        f.named["cmdnew"].user_click()
        assert "cmdnew" not in f.named
    play(it, host, user)
    assert said == ["cmdNew5", "after"]


def test_default_and_cancel_buttons():
    it, host, _s, said = run('''
Private Sub OK_Click(): Debug.Print "ok": End Sub
Private Sub No_Click(): Debug.Print "no": End Sub''', GO)

    def user(f):
        assert f.user_enter() is True
        assert f.user_escape() is False         # No is disabled
        f.named["no"].put("enabled", True)
        assert f.user_escape() is True
    play(it, host, user)
    assert said == ["ok", "no", "after"]


def test_pages():
    it, host, _s, said = run('''
Private Sub Multi1_Change()
    Debug.Print "page " & Multi1.SelectedItem.Caption
End Sub''', GO)

    def user(f):
        m = f.named["multi1"]
        m.user_page(0)
        assert f.named["opt1"].form is f
    play(it, host, user)
    assert said == ["page One", "after"]


@pytest.mark.parametrize("line, number", [
    ("Form1.Nothing_ = 1", 438), ("Form1.List1.Value = \"zz\"", 380),
    ("Form1.Spin1.Value = 99", 380), ("Form1.Show: Form1.Show 1", None),
    ("Form1.Combo1.RemoveItem 5", 5)])
def test_errors(line, number):
    it, host, _s, _said = run("", f"Sub Go()\n    {line}\nEnd Sub")
    if number is None:
        play(it, host, None)
        return
    with pytest.raises(VbaError) as e:
        play(it, host, None)
    assert e.value.number == number


def test_end_and_errors_unload_every_form():
    it, host, _s, said = run('''
Private Sub OK_Click()
    End
End Sub
Private Sub UserForm_Terminate()
    Debug.Print "never"
End Sub''', GO)
    play(it, host, lambda f: f.named["ok"].user_click())
    assert said == [] and it.forms.loaded == []


def test_active_cell_takes_a_value():
    it, host, s, _said = run("Option Explicit\nPrivate Sub OK_Click()\n"
                             "    ActiveCell = 7\nEnd Sub", GO)
    play(it, host, lambda f: f.named["ok"].user_click())
    assert s._cell_text(0, 0).startswith("7")
