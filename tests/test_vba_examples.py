"""VBA as published macros write it: open-source libraries run with
their own test suites (VBA-JSON, VBA-Dictionary on Excel-TDD), and the
language features they and other real-world macros needed.

The example code in tests/data/vba/examples is MIT-licensed; each folder
carries its licence.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

from khervesheet.core.engine import Workbook
from khervesheet.core.vba import VbaModule, VbaSyntaxError, make_interpreter
from khervesheet.core.vba.cond import preprocess
from khervesheet.core.vba.engine_host import EngineHost
from khervesheet.core.vba.extract import read_exported
from khervesheet.core.vba.interp import Interpreter, check_syntax

EXAMPLES = os.path.join(os.path.dirname(__file__), "data", "vba",
                        "examples")


def _load(folder, *names):
    out = []
    for n in names:
        p = os.path.join(EXAMPLES, folder, n)
        with open(p, encoding="cp1252") as fh:
            out.append(read_exported(fh.read(), p))
    return out


def _run(code, *extra, macro="Main"):
    out = []
    it = Interpreter([VbaModule("Module1", code), *extra],
                     host_print=out.append)
    it.run(macro)
    return out


_TDD = ("SpecSuite.cls", "SpecDefinition.cls", "SpecExpectation.cls",
        "InlineRunner.bas")


def _run_suite(mods):
    mods = _load("excel_tdd", *_TDD) + mods + [VbaModule(
        "zRun", "Sub Go()\n InlineRunner.RunSuite Specs.Specs\nEnd Sub\n")]
    out = []
    it = make_interpreter(mods, EngineHost(Workbook()),
                          debug_print=out.append)
    it.run("Go")
    return "\n".join(out)


# ── whole libraries, with their own specs ────────────────────────────
def test_vba_json_specs_pass():
    report = _run_suite(_load("vba_json", "JsonConverter.bas", "Specs.bas")
                        + _load("vba_dictionary", "Dictionary.cls"))
    assert "= PASS (23 of 23 passed)" in report, report


def test_vba_dictionary_specs_pass():
    report = _run_suite(_load("vba_dictionary", "Dictionary.cls",
                              "Specs.bas"))
    assert "= PASS (23 of 23 passed)" in report, report


def test_read_exported_module_files():
    m = _load("excel_tdd", "SpecSuite.cls")[0]
    assert (m.name, m.kind) == ("SpecSuite", "class")
    assert m.code.lstrip().startswith("''")
    assert not m.code.startswith("VERSION")
    b = _load("vba_json", "JsonConverter.bas")[0]
    assert (b.name, b.kind) == ("JsonConverter", "standard")


# ── conditional compilation ──────────────────────────────────────────
def test_conditional_compilation():
    src = ("#Const Debugging = 1\n#If VBA7 And Win64 Then\nA\n"
           "#ElseIf Mac Then\nB\n#Else\nC\n#End If\n"
           "#If Debugging > 0 Then\nD\n#End If\n#If Mac Then\n"
           "#If VBA7 Then\nE\n#End If\n#Else\nF\n#End If\n")
    lines = preprocess(src).split("\n")
    assert [x for x in lines if x] == ["A", "D", "F"]
    assert len(lines) == len(src.split("\n"))       # line numbers kept
    with pytest.raises(VbaSyntaxError):
        preprocess("#If VBA7 Then\nx = 1\n")


# ── files ────────────────────────────────────────────────────────────
def test_file_statements(tmp_path):
    code = f'''
Sub Main()
    Dim f As Integer, s As String, a, b, c
    ChDir "{tmp_path}"
    f = FreeFile
    Open "out.txt" For Output As #f
    Print #f, "Hello"; 12; "x"
    Print #f, "A", "B"
    Write #f, "q", 3.5, True
    Close #f
    Open "out.txt" For Append As #1
    Print #1, "tail";
    Print #1, "!"
    Close
    Open "out.txt" For Input As #1
    Do While Not EOF(1)
        Line Input #1, s
        Debug.Print "[" & s & "]"
    Loop
    Close #1
    Open "out.txt" For Input As #2
    Line Input #2, s: Line Input #2, s
    Input #2, a, b, c
    Debug.Print TypeName(a), b * 2, c
    Close #2
    Debug.Print Dir("*.txt"); FileLen("out.txt")
    Name "out.txt" As "moved.txt"
    Kill "moved.txt"
    Debug.Print "[" & Dir("*.txt") & "]"
    On Error Resume Next
    Open "missing.txt" For Input As #3
    Debug.Print Err.Number
End Sub
'''
    out = _run(code)
    assert out[:4] == ["[Hello 12 x]", "[A             B]",
                       '["q",3.5,#TRUE#]', "[tail!]"]
    assert out[4] == "String\t 7 \tTrue"
    assert out[5] == "out.txt 52"
    assert out[6:] == ["[]", " 53"]


# ── Declare ──────────────────────────────────────────────────────────
def test_declared_windows_api():
    code = '''
Private Type SYSTEMTIME
    wYear As Integer: wMonth As Integer: wDayOfWeek As Integer
    wDay As Integer: wHour As Integer: wMinute As Integer
    wSecond As Integer: wMilliseconds As Integer
End Type
#If VBA7 Then
Private Declare PtrSafe Function GetTickCount Lib "kernel32" () As Long
Private Declare PtrSafe Sub Sleep Lib "kernel32" (ByVal ms As Long)
Private Declare PtrSafe Sub GetSystemTime Lib "kernel32" (st As SYSTEMTIME)
Private Declare PtrSafe Function Nope Lib "user32" Alias "NoSuchThing" () As Long
#End If
Sub Main()
    Dim t As Long, st As SYSTEMTIME
    t = GetTickCount(): Sleep 20
    Debug.Print GetTickCount() - t >= 15
    GetSystemTime st
    Debug.Print st.wYear >= 2024, st.wMonth >= 1
    On Error Resume Next
    t = Nope()
    Debug.Print Err.Number; Err.Description
End Sub
'''
    out = _run(code)
    assert out[:2] == ["True", "True\tTrue"]
    assert out[2] == " 453 Can't find DLL entry point NoSuchThing in user32"


# ── VBScript.RegExp ──────────────────────────────────────────────────
def test_regexp():
    code = r'''
Sub Main()
    Dim re As Object, m, ms
    Set re = CreateObject("VBScript.RegExp")
    re.Pattern = "(\w+)@(\w+)\.com": re.Global = True
    Set ms = re.Execute("a@b.com, cc@dd.com")
    Debug.Print ms.Count, ms(1).Value, ms(1).FirstIndex, ms(0).SubMatches(1)
    For Each m In ms: Debug.Print m; " ";: Next: Debug.Print
    Debug.Print re.Replace("a@b.com x@y.com", "$2 at $1"), re.Test("nope")
    Dim r2 As New RegExp
    r2.Pattern = "^\s+|\s+$": r2.Global = True
    Debug.Print "[" & r2.Replace("  hi  ", "") & "]"
End Sub
'''
    assert _run(code) == [" 2 \tcc@dd.com\t 9 \tb", "a@b.com cc@dd.com",
                          "b at a y at x\tFalse", "[hi]"]


# ── classes: default instance, default member, For Each ──────────────
_BAG = '''VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Bag"
Attribute VB_PredeclaredId = True
Private Type TThis
  col As Collection
  ext As Object
End Type
Private This As TThis
Private Sub Class_Initialize()
  Set This.col = New Collection
  If Me Is Bag Then Set This.ext = CreateObject("Scripting.Dictionary")
End Sub
Public Function Create(ParamArray v()) As Bag
  Set Create = New Bag
  Dim x: For Each x In v: Create.Add x: Next
End Function
Public Sub Add(x): This.col.Add x: End Sub
Public Property Get Item(i As Long) As Variant
Attribute Item.VB_UserMemId = 0
  Item = This.col(i)
End Property
Public Property Get NewEnum() As IUnknown
Attribute NewEnum.VB_UserMemId = -4
  Set NewEnum = This.col.[_NewEnum]
End Property
'''


def test_predeclared_class_default_member_and_for_each():
    code = '''
Sub Main()
  Dim b As Bag, v
  Set b = Bag.Create(4, 5, 6)
  Debug.Print b(2), b.Item(3)
  For Each v In b: Debug.Print v;: Next
  Debug.Print
End Sub
'''
    out = _run(code, read_exported(_BAG, "Bag.cls"))
    assert out == [" 5 \t 6", " 4  5  6"]


# ── control flow ─────────────────────────────────────────────────────
def test_gosub_on_goto_and_continue_labels():
    code = '''
Sub Main()
  Dim i, s
  On 2 GoTo a, b
a: Debug.Print "a"
b: Debug.Print "b"
  For i = 1 To 4
     If i Mod 2 = 0 Then GoTo continue
     s = s & i
continue:
  Next
  Debug.Print s
  GoSub twice: GoSub twice
  Debug.Print s
  Exit Sub
twice:
  s = s & s
  Return
End Sub
'''
    assert _run(code) == ["b", "13", "13131313"]


# ── names, types and assignment the libraries rely on ────────────────
def test_language_details():
    code = '''
Public Enum Colour
    Red = 1
    Green
End Enum
Private pTotal As Long
Private Type TItem
    value As Variant
    parts() As Long
End Type
Public Property Let Total(v As Long): pTotal = v * 2: End Property
Sub Copy(dst, src): dst = src: End Sub
Sub Main()
    Total = 21
    Debug.Print pTotal, Colour.Green, VBA.Left$("abc", 2), Strings.Len("xy")
    Debug.Print TypeName(5), TypeName(40000), TypeName(CInt(7)), 1 + Not 0
    Dim n&: n& = 9: If n& < 10 Then Debug.Print "long"; &H10000^
    Dim it As TItem
    Copy it.value, "copied"
    ReDim it.parts(1 To 3): it.parts(3) = 7
    Debug.Print it.value, UBound(it.parts), it.parts(3)
    Dim d As Object, k, c As New Collection
    Set d = CreateObject("Scripting.Dictionary")
    d.Add c, "object key": d.Add 5, "five"
    For Each k In d.Keys: Debug.Print TypeName(k);: Next: Debug.Print
    Debug.Print d(c), IsEmpty(c), IsNumeric(c)
    On Error Resume Next
    d.Add True, "x": d.Add -1, "y"
    Debug.Print Err.Number
End Sub
'''
    out = _run(code)
    assert out[0] == " 42 \t 2 \tab\t 2"
    assert out[1] == "Integer\tLong\tInteger\t 0"
    assert out[2] == "long 65536"
    assert out[3] == "copied\t 3 \t 7"
    assert out[4] == "CollectionInteger"
    assert out[5] == "object key\tFalse\tFalse"
    assert out[6] == " 457"


def test_published_syntax_compiles():
    for code in (
        "Function F() As String()\nEnd Function\n",
        "Private Type T\n  a(0 To 7) As Byte\n  b() As Long\nEnd Type\n",
        "Sub S()\n Dim v(): Erase v()\n Name \"a\" As \"b\"\nEnd Sub\n",
        "Sub S()\n ActiveSheet.ListObjects.Add _\n (1, Range(\"A1\"), , 1)"
        ".Name = \"T\"\n Call Foo _\n (\"a\", \"b\")\nEnd Sub\n",
        "Sub S()\n With x\n  Open .Path For Binary As #.Num\n End With\n"
        "End Sub\n",
    ):
        assert check_syntax(code) is None, code


# ── events, ByRef Types, CallByName through the VBE entry point ──────
_LIST = '''VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Items"
Public Event Added(ByVal index As Long, ByRef cancel As Boolean)
Private pItems As New Collection
Public Sub Add(v)
    Dim cancel As Boolean
    RaiseEvent Added(pItems.Count + 1, cancel)
    If Not cancel Then pItems.Add v
End Sub
Public Property Get Count() As Long: Count = pItems.Count: End Property
Public Property Get Item(i) As Variant
Attribute Item.VB_UserMemId = 0
    If IsObject(pItems(i)) Then Set Item = pItems(i) Else Item = pItems(i)
End Property
Public Property Set Item(i, v)
    pItems.Remove i: pItems.Add v, , i
End Property
'''

_WATCHER = '''VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "Watcher"
Public WithEvents Source As Items
Public Seen As String
Private Sub Source_Added(ByVal index As Long, ByRef cancel As Boolean)
    Seen = Seen & index
    cancel = (index > 2)
End Sub
'''


def test_class_events_and_set_through_default_member():
    code = '''
Private WithEvents mine As Items
Private log As String
Private Sub mine_Added(ByVal index As Long, ByRef cancel As Boolean)
    log = log & "m" & index
End Sub
Sub Main()
    Dim w As New Watcher, c As New Collection
    Set mine = New Items
    Set w.Source = mine
    mine.Add "a": mine.Add "b": mine.Add "c"
    Debug.Print mine.Count, w.Seen, log
    Set mine(1) = c
    Debug.Print mine(1) Is c
End Sub
'''
    out = _run(code, read_exported(_LIST, "Items.cls"),
               read_exported(_WATCHER, "Watcher.cls"))
    assert out == [" 2 \t123\tm1m2m3", "True"]


def test_byref_type_changed_inside_with():
    code = '''
Private Type Buf
    Data() As Long
    Capacity As Long
    Length As Long
End Type
Private Sub Grow(ByRef b As Buf, ByVal n As Long)
    b.Capacity = n * 2
    ReDim Preserve b.Data(0 To b.Capacity - 1)
End Sub
Private Sub Append(ByRef b As Buf, ByVal v As Long)
    With b
        If .Length + 1 > .Capacity Then Grow b, .Length + 1
        .Data(.Length) = v
        .Length = .Length + 1
    End With
End Sub
Sub Main()
    Dim b As Buf, i As Long
    For i = 1 To 5: Append b, i * 10: Next
    Debug.Print b.Length, b.Data(0), b.Data(4), b.Capacity
End Sub
'''
    assert _run(code) == [" 5 \t 10 \t 50 \t 6"]


def test_library_enums_variants_and_callbyname():
    code = '''
#If VBA7 Then
Private Declare PtrSafe Function rtcCallByName Lib "VBE7.dll" ( _
    ByVal cObj As Object, ByVal sMethod As LongPtr, _
    ByVal eCallType As VbCallType, ByRef pArgs() As Variant, _
    ByVal lcid As Long) As Variant
#End If
Function Day1(Optional ByVal first As VbDayOfWeek) As Long
    If first = vbUseSystemDayOfWeek Then first = vbMonday
    Day1 = first
End Function
Sub Main()
    Dim d As Object, args() As Variant, v
    Set d = CreateObject("Scripting.Dictionary")
    d.Add "k", 42
    ReDim args(0 To 0): args(0) = "k"
    Debug.Print Day1(), Day1(vbFriday), StrPtr("x") <> 0
    Debug.Print rtcCallByName(d, StrPtr("Item"), VbGet, args, &H409)
    Set v = d: v = 5: Debug.Print v, d.Count
    Dim re As Object: Set re = CreateObject("VBScript.RegExp")
    On Error Resume Next
    re.Pattern = "([1": re.Test "a": Debug.Print Err.Number: Err.Clear
    re.Pattern = "(a": re.Test "a": Debug.Print Err.Number: Err.Clear
    re.Pattern = "*a": re.Test "a": Debug.Print Err.Number
End Sub
'''
    assert _run(code) == [" 2 \t 6 \tTrue", " 42", " 5 \t 1",
                          " 5019", " 5020", " 5018"]
