"""Build the VBA macro examples (Examples ▸ VBA Macro Examples).

Each workbook shows one use of macros, with buttons that run them; the
code opens with Alt+F11.  ``tests/test_vba_window.py`` opens every one
and clicks every button.

Run:  python examples/build_macros.py

Copyright (C) 2026 Gwilherm Kerherve — GPL-3.0-or-later.
"""

import os
import random
import sys

from ksheet_author import Workbook

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
from khervesheet.core.vba.oforms import Item  # noqa: E402

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macros")


def book(name, title, subtitle, about, span=6, cols=14, sheet="Sheet1"):
    wb = Workbook(min_rows=44, min_cols=cols)
    s = wb.add_sheet(sheet)
    s.title_block(title, subtitle, span=span)
    s.explain(about)
    wb.path = os.path.join(HERE, name + ".ksheet")
    return wb, s


# ── 1. Functions used in cells ───────────────────────────────────────
def functions():
    wb, s = book(
        "1 Custom Functions", "Custom Functions",
        "VBA functions used in cells like any built-in function",
        "Click a cell in columns C to F and read its formula: AddTax, "
        "Discount, Rating and Initials are not kSheet functions. They "
        "are written in VBA in this workbook.\n"
        "Press Alt+F11 to see their code. Change a rate there, press "
        "Compile, and the cells follow.\n"
        "AddTax has an optional second argument: =AddTax(B5) uses 20 %, "
        "=AddTax(B5, 0.05) uses 5 %.\n"
        "Try it: write =AddTax(250) in an empty cell.")
    rows = []
    for i, (n, p) in enumerate([("Desk lamp", 24), ("Office chair", 180),
                                ("Standing desk", 420), ("Monitor", 260),
                                ("Key board", 45), ("Web cam", 60)]):
        r = 5 + i
        rows.append([n, p, f"=AddTax(B{r})", f"=AddTax(B{r},0.05)",
                     f"=Discount(B{r})", f"=Rating(B{r})",
                     f"=Initials(A{r})"])
    s.table(3, 0, headers=["Item", "Price", "With 20 % tax", "With 5 % tax",
                           "Discounted", "Class", "Initials"], rows=rows)
    wb.add_module("Module1", '''Option Explicit

' Price with tax. The rate is optional: 20 % when it is left out.
Function AddTax(amount As Double, Optional rate As Double = 0.2) As Double
    AddTax = amount * (1 + rate)
End Function

' 10 % off above 100, 20 % off above 300.
Function Discount(price As Double) As Double
    Select Case price
        Case Is > 300: Discount = price * 0.8
        Case Is > 100: Discount = price * 0.9
        Case Else:     Discount = price
    End Select
End Function

' A function can give text too.
Function Rating(price As Double) As String
    If price >= 200 Then
        Rating = "premium"
    ElseIf price >= 50 Then
        Rating = "standard"
    Else
        Rating = "budget"
    End If
End Function

' First letter of each word: "Desk lamp" -> "DL".
Function Initials(text As String) As String
    Dim word As Variant
    For Each word In Split(text, " ")
        Initials = Initials & UCase(Left(word, 1))
    Next word
End Function
''')
    return wb


# ── 2. First macros ──────────────────────────────────────────────────
def first_macros():
    wb, s = book(
        "2 First Macros", "First Macros",
        "Loops, formats and messages, one button each",
        "Click the buttons from left to right.\n"
        "Fill writes the multiplication table with two loops. Colour marks "
        "the multiples of the number in B6. Total adds a row of SUM "
        "formulas and shows a message. Clear empties the block.\n"
        "A macro is one undo step: Ctrl+Z takes it back.\n"
        "Press Alt+F11 to read the code, or Alt+F8 for the list of "
        "macros.", span=9)
    # The table the macros fill: shown from the start, so that the help
    # panel is placed beside it.
    for r in range(9):
        for c in range(9):
            if r or c:
                s.set(7 + r, c, (r or 1) * (c or 1))
            s.fmt(7 + r, c, align="center", number_format="0",
                  bold=not (r and c) or None,
                  bg=None if r and c else "#dbeafe")
    for c, (label, macro) in enumerate([
            ("Fill", "FillTable"), ("Colour", "ColourMultiples"),
            ("Total", "AddTotals"), ("Clear", "ClearTable")]):
        s.button(3, c, label, macro)
    s.set(5, 0, "Multiples of").set(5, 1, 3)
    s.fmt(5, 0, bold=True)
    s.fmt(5, 1, bg="#fffbeb", font_color="#1d4ed8", align="center",
          number_format="0")
    wb.add_module("Module1", '''Option Explicit

Const FIRST As Long = 8        ' row of the table's header
Const SIZE As Long = 8

Sub FillTable()
    Dim r As Long, c As Long
    ClearTable
    For r = 1 To SIZE
        Cells(FIRST, r + 1).Value = r
        Cells(FIRST + r, 1).Value = r
        For c = 1 To SIZE
            Cells(FIRST + r, c + 1).Value = r * c
        Next c
    Next r
    With Range(Cells(FIRST, 1), Cells(FIRST + SIZE, SIZE + 1))
        .NumberFormat = "0"
        .HorizontalAlignment = xlCenter
        .Borders.LineStyle = xlContinuous
        .Borders.Color = RGB(200, 208, 220)
        .Rows(1).Font.Bold = True
        .Columns(1).Font.Bold = True
        .Rows(1).Interior.Color = RGB(219, 234, 254)
        .Columns(1).Interior.Color = RGB(219, 234, 254)
    End With
End Sub

Sub ColourMultiples()
    Dim cell As Range, n As Long
    n = Range("B6").Value
    If n < 1 Then
        MsgBox "Write a number of 1 or more in B6.", vbExclamation
        Exit Sub
    End If
    For Each cell In Range(Cells(FIRST + 1, 2), _
                           Cells(FIRST + SIZE, SIZE + 1))
        If IsEmpty(cell.Value) Then
            cell.Interior.ColorIndex = xlNone
        ElseIf cell.Value Mod n = 0 Then
            cell.Interior.Color = RGB(254, 240, 138)
        Else
            cell.Interior.ColorIndex = xlNone
        End If
    Next cell
End Sub

Sub AddTotals()
    Dim c As Long, last As Long
    last = FIRST + SIZE
    If IsEmpty(Cells(last, 2).Value) Then FillTable
    Cells(last + 1, 1).Value = "Total"
    For c = 2 To SIZE + 1
        Cells(last + 1, c).Formula = "=SUM(" & _
            Range(Cells(FIRST + 1, c), Cells(last, c)).Address(False, False) _
            & ")"
    Next c
    With Rows(last + 1).Range("A1:I1")
        .Font.Bold = True
        .NumberFormat = "0"
        .HorizontalAlignment = xlCenter
        .Borders(xlEdgeTop).LineStyle = xlContinuous
        .Borders(xlEdgeTop).Weight = xlMedium
    End With
    MsgBox "All the products add up to " & _
        WorksheetFunction.Sum(Rows(last + 1).Range("B1:I1")) & "."
End Sub

Sub ClearTable()
    Range(Cells(FIRST, 1), Cells(FIRST + SIZE + 1, SIZE + 1)).Clear
End Sub
''')
    return wb


# ── 3. A report from a list ──────────────────────────────────────────
def report():
    wb, s = book(
        "3 Sales Report", "Sales Report",
        "One click turns a list of sales into a summary with a chart",
        "Click Build report. The macro reads the list into an array, adds "
        "up the sales of each region in a Dictionary, and writes a new "
        "sheet called Report with a table and a chart.\n"
        "Change some sales, or add rows under the list, and build it "
        "again: the old report is replaced.\n"
        "Remove report deletes that sheet.", span=5, sheet="Sales")
    s.button(3, 0, "Build report", "BuildReport", span=2)
    s.button(3, 2, "Remove report", "RemoveReport", span=2,
             color="#64748b")
    rnd = random.Random(4)
    rows = [[f"2026-{1 + i // 4:02d}-{1 + rnd.randrange(28):02d}",
             rnd.choice(["North", "South", "East", "West"]),
             rnd.choice(["Ann", "Bob", "Chloe", "Dan"]),
             rnd.randrange(2, 30), rnd.choice([12.5, 20, 35, 49.9])]
            for i in range(24)]
    s.table(5, 0, headers=["Date", "Region", "Seller", "Units", "Price"],
            rows=rows)
    for i in range(24):
        s.fmt(6 + i, 3, number_format="0")
    wb.add_module("Module1", '''Option Explicit

Sub BuildReport()
    Dim src As Worksheet, rep As Worksheet
    Dim data As Variant, totals As Object, key As Variant
    Dim last As Long, i As Long, r As Long

    Set src = Worksheets("Sales")
    last = src.Cells(src.Rows.Count, "A").End(xlUp).Row
    data = src.Range("A7:E" & last).Value

    ' Add up units x price for each region.
    Set totals = CreateObject("Scripting.Dictionary")
    For i = 1 To UBound(data, 1)
        key = data(i, 2)
        totals(key) = totals(key) + data(i, 4) * data(i, 5)
    Next i

    RemoveReport
    Set rep = Worksheets.Add(After:=src)
    rep.Name = "Report"
    rep.Range("A1").Value = "Sales by region"
    rep.Range("A1").Font.Size = 16
    rep.Range("A1").Font.Bold = True
    rep.Range("A3:C3").Value = Array("Region", "Sales", "Share")

    r = 4
    For Each key In totals.Keys
        rep.Cells(r, 1).Value = key
        rep.Cells(r, 2).Value = totals(key)
        r = r + 1
    Next key
    rep.Range("A4:B" & r - 1).Sort Key1:=rep.Range("B4"), _
        Order1:=xlDescending, Header:=xlNo
    rep.Range("C4:C" & r - 1).Formula = "=B4/SUM(B$4:B$" & r - 1 & ")"

    With rep.Range("A3:C3")
        .Font.Bold = True
        .Font.Color = vbWhite
        .Interior.Color = RGB(37, 99, 235)
        .HorizontalAlignment = xlCenter
    End With
    rep.Range("B4:B" & r - 1).NumberFormat = "#,##0.00"
    rep.Range("C4:C" & r - 1).NumberFormat = "0.0%"
    rep.Columns("A:C").ColumnWidth = 14

    With rep.ChartObjects.Add(Left:=rep.Range("E3").Left, _
            Top:=rep.Range("E3").Top, Width:=360, Height:=240)
        .Name = "Regions"
        .Chart.ChartType = xlColumnClustered
        .Chart.SetSourceData rep.Range("A3:B" & r - 1)
        .Chart.HasTitle = True
        .Chart.ChartTitle.Text = "Sales by region"
        .Chart.HasLegend = False
    End With
    rep.Activate
End Sub

Sub RemoveReport()
    Dim ws As Worksheet
    Application.DisplayAlerts = False
    For Each ws In Worksheets
        If ws.Name = "Report" Then ws.Delete: Exit For
    Next ws
    Application.DisplayAlerts = True
End Sub
''')
    return wb


# ── 4. Cleaning a list ───────────────────────────────────────────────
def cleaning():
    wb, s = book(
        "4 Clean a List", "Clean a List",
        "Tidy names, drop duplicates, filter and sort",
        "The list is untidy on purpose: extra spaces, mixed capitals and "
        "repeated people.\n"
        "Tidy fixes the text, Duplicates removes repeated rows, Sort "
        "orders by score, Filter shows scores above 60 and Show all "
        "brings everything back.\n"
        "Use Tidy before Duplicates: rows must be written the same way "
        "to count as repeated.\n"
        "Restore puts the untidy list back.", span=5)
    for c, (label, macro) in enumerate([
            ("Tidy", "TidyText"), ("Duplicates", "DropDuplicates"),
            ("Sort", "SortByScore"), ("Filter", "FilterHigh"),
            ("Show all", "ShowAll")]):
        s.button(3, c, label, macro)
    s.button(4, 0, "Restore", "Restore", color="#64748b")
    untidy = [["  ann SMITH", "london ", 72], ["Bob  jones", "PARIS", 55],
              ["chloe martin", "Lyon", 91], ["Ann Smith", "London", 72],
              ["DAN brown", " leeds", 48], ["chloe  MARTIN ", "lyon", 91],
              ["eva Rossi", "rome", 83], ["Bob Jones", "Paris", 55],
              ["  Finn olsen", "OSLO", 64]]
    s.table(6, 0, headers=["Name", "City", "Score"], rows=untidy,
            banded=False)
    for i in range(len(untidy)):
        s.fmt(7 + i, 2, number_format="0")
        s.fmt(7 + i, 1, align="left")
    lines = "\n".join(
        f'    WriteRow {8 + i}, "{n}", "{c}", {v}'
        for i, (n, c, v) in enumerate(untidy))
    wb.add_module("Module1", f'''Option Explicit

Private Function LastRow() As Long
    LastRow = Cells(Rows.Count, 1).End(xlUp).Row
End Function

Sub TidyText()
    Dim cell As Range
    For Each cell In Range("A8:B" & LastRow()).Cells
        ' The worksheet TRIM also removes double spaces inside the text.
        cell.Value = StrConv(WorksheetFunction.Trim(cell.Value), _
                             vbProperCase)
    Next cell
End Sub

Sub DropDuplicates()
    Dim before As Long
    before = LastRow()
    Range("A7:C" & before).RemoveDuplicates _
        Columns:=Array(1, 2, 3), Header:=xlYes
    MsgBox before - LastRow() & " repeated row(s) removed."
End Sub

Sub SortByScore()
    Range("A7:C" & LastRow()).Sort Key1:=Range("C7"), _
        Order1:=xlDescending, Header:=xlYes
End Sub

Sub FilterHigh()
    Range("A7:C" & LastRow()).AutoFilter Field:=3, Criteria1:=">60"
End Sub

Sub ShowAll()
    If ActiveSheet.AutoFilterMode Then ActiveSheet.AutoFilterMode = False
End Sub

Private Sub WriteRow(r As Long, who As String, city As String, _
                     score As Long)
    Cells(r, 1).Value = who
    Cells(r, 2).Value = city
    Cells(r, 3).Value = score
End Sub

Sub Restore()
    ShowAll
{lines}
End Sub
''')
    return wb


# ── 5. Events ────────────────────────────────────────────────────────
def events():
    wb, s = book(
        "5 Events", "Events",
        "Macros that start by themselves when you edit the sheet",
        "Change a number in the Stock column. Without any click, the "
        "macro writes when it changed, marks low stock in red and adds a "
        "line to the Log sheet.\n"
        "Double-click a cell in the Ordered column to tick or untick "
        "it.\n"
        "The code sits behind the sheet, not in a module: press Alt+F11 "
        "and open Stock. Its procedures are called Worksheet_Change and "
        "Worksheet_BeforeDoubleClick.", span=5, sheet="Stock")
    s.table(3, 0, headers=["Part", "Stock", "Minimum", "Ordered",
                           "Changed"],
            rows=[["Bolts", 120, 50], ["Nuts", 80, 50], ["Washers", 35, 40],
                  ["Springs", 22, 10], ["Bearings", 6, 8]])
    for i in range(5):
        for c in (1, 2):
            s.fmt(4 + i, c, number_format="0")
        s.fmt(4 + i, 3, align="center")
        s.fmt(4 + i, 1, bg="#fffbeb", font_color="#1d4ed8")
    s.col_width(4, 150)
    log = wb.add_sheet("Log")
    log.title_block("Log", "Every change of stock, written by the macro",
                    span=4)
    log.explain("Each change on the Stock sheet adds a line here.",
                heading="About this sheet")
    log.table(3, 0, headers=["When", "Part", "New stock"], rows=[])
    log.col_width(0, 160)
    wb.add_module("Stock", '''Option Explicit

' Runs after every edit of this sheet. Target is what was edited.
Private Sub Worksheet_Change(ByVal Target As Range)
    Dim cell As Range, edited As Range, n As Long
    Set edited = Intersect(Target, Range("B5:B9"))
    If edited Is Nothing Then Exit Sub

    ' Writing here must not start this macro again.
    Application.EnableEvents = False
    For Each cell In edited
        cell.Offset(0, 3).Value = Format(Now, "yyyy-mm-dd hh:nn:ss")
        If cell.Value < cell.Offset(0, 1).Value Then
            cell.Font.Color = RGB(185, 28, 28)
            cell.Font.Bold = True
        Else
            cell.Font.Color = RGB(29, 78, 216)
            cell.Font.Bold = False
        End If
        With Worksheets("Log")
            n = .Cells(.Rows.Count, 1).End(xlUp).Row + 1
            .Cells(n, 1).Value = cell.Offset(0, 3).Value
            .Cells(n, 2).Value = cell.Offset(0, -1).Value
            .Cells(n, 3).Value = cell.Value
        End With
    Next cell
    Application.EnableEvents = True
End Sub

' Cancel = True keeps the cell from opening for editing.
Private Sub Worksheet_BeforeDoubleClick(ByVal Target As Range, _
                                        Cancel As Boolean)
    If Intersect(Target, Range("D5:D9")) Is Nothing Then Exit Sub
    Cancel = True
    If Target.Value = "yes" Then
        Target.ClearContents
    Else
        Target.Value = "yes"
    End If
End Sub
''', "document")
    return wb


# ── 6. Numerical methods, with a class ───────────────────────────────
def numerical():
    wb, s = book(
        "6 Numerical Methods", "Numerical Methods",
        "Bisection, Simpson's rule and a small simulation",
        "Solve finds where cos(x) = x by halving an interval, and lists "
        "each step. Integrate compares Simpson's rule with the exact "
        "integral of sin(x) from 0 to pi. Dice throws two dice as often "
        "as B6 says and draws the totals.\n"
        "Dice keeps its counts in a class module, Tally: an example of "
        "making your own objects in VBA.\n"
        "Change the number of throws in B6 and run Dice again.", span=6)
    for c, (label, macro) in enumerate([
            ("Solve", "SolveCosine"), ("Integrate", "IntegrateSine"),
            ("Dice", "ThrowDice"), ("Clear", "ClearResults")]):
        s.button(3, c, label, macro)
    s.set(5, 0, "Throws").set(5, 1, 5000)
    s.fmt(5, 0, bold=True)
    s.fmt(5, 1, bg="#fffbeb", font_color="#1d4ed8", align="center",
          number_format="0")
    wb.add_module("Module1", '''Option Explicit

Private Function F(x As Double) As Double
    F = Cos(x) - x
End Function

Private Sub Header(ParamArray names() As Variant)
    Dim i As Long
    ClearResults
    For i = 0 To UBound(names)
        With Cells(8, i + 1)
            .Value = names(i)
            .Font.Bold = True
            .Interior.Color = RGB(219, 234, 254)
            .HorizontalAlignment = xlCenter
        End With
    Next i
End Sub

Sub SolveCosine()
    Dim a As Double, b As Double, m As Double, n As Long
    Header "Step", "Low", "High", "Middle", "Error"
    a = 0: b = 1
    Do
        n = n + 1
        m = (a + b) / 2
        Cells(8 + n, 1).Value = n
        Cells(8 + n, 2).Resize(1, 4).Value = Array(a, b, m, F(m))
        If F(a) * F(m) <= 0 Then b = m Else a = m
    Loop Until Abs(b - a) < 0.00001 Or n >= 30
    Range("A9").Resize(n, 1).NumberFormat = "0"
    Range("B9").Resize(n, 4).NumberFormat = "0.000000"
End Sub

Sub IntegrateSine()
    Dim n As Long, i As Long, h As Double, total As Double, r As Long
    Const PI As Double = 3.14159265358979
    Header "Intervals", "Simpson", "Exact", "Error"
    r = 9
    n = 2
    Do While n <= 64
        h = PI / n
        total = Sin(0) + Sin(PI)
        For i = 1 To n - 1
            total = total + IIf(i Mod 2 = 1, 4, 2) * Sin(i * h)
        Next i
        Cells(r, 1).Value = n
        Cells(r, 2).Value = total * h / 3
        Cells(r, 3).Value = 2
        Cells(r, 4).Formula = "=B" & r & "-C" & r
        r = r + 1
        n = n * 2
    Loop
    Range("A9:A" & r - 1).NumberFormat = "0"
    Range("B9:C" & r - 1).NumberFormat = "0.000000"
    Range("D9:D" & r - 1).NumberFormat = "0.00E+00"
End Sub

Sub ThrowDice()
    Dim t As New Tally, i As Long, k As Long
    Header "Total", "Seen", "Expected"
    Randomize
    For i = 1 To Range("B6").Value
        t.Add Int(Rnd * 6) + Int(Rnd * 6) + 2
    Next i
    For k = 2 To 12
        Cells(7 + k, 1).Value = k
        Cells(7 + k, 2).Value = t.Count(k)
        Cells(7 + k, 3).Value = t.Total * (6 - Abs(7 - k)) / 36
    Next k
    Range("A9:C19").NumberFormat = "0"
    With ActiveSheet.ChartObjects.Add(Range("A21").Left, _
            Range("A21").Top, 440, 260)
        .Name = "Dice"
        .Chart.ChartType = xlColumnClustered
        .Chart.SetSourceData Range("A8:C19")
        .Chart.HasTitle = True
        .Chart.ChartTitle.Text = "Total of two dice"
    End With
End Sub

Sub ClearResults()
    Dim co As ChartObject
    For Each co In ActiveSheet.ChartObjects
        co.Delete
    Next co
    Range("A8:E40").Clear
End Sub
''')
    wb.add_module("Tally", '''Option Explicit

' Counts how often each number was added.
Private counts As Object
Private n As Long

Private Sub Class_Initialize()
    Set counts = CreateObject("Scripting.Dictionary")
End Sub

Public Sub Add(value As Long)
    counts(value) = counts(value) + 1
    n = n + 1
End Sub

Public Property Get Count(value As Long) As Long
    If counts.Exists(value) Then Count = counts(value)
End Property

Public Property Get Total() As Long
    Total = n
End Property
''', "class")
    return wb


# ── 7. UserForms ─────────────────────────────────────────────────────
def control(kind, name, left, top, width, height, *kids, **props):
    return Item(kind, name, {"left": left, "top": top, "width": width,
                             "height": height, **props}, list(kids))


def forms():
    wb, s = book(
        "7 User Forms", "User Forms",
        "Dialogs with text boxes, lists and buttons, written in VBA",
        "New order opens a form. Pick a product, a quantity and a "
        "delivery: the total follows. Add writes one row under the "
        "table. The form stays open for the next order.\n"
        "Find opens a form that lets you keep working on the sheet. Type "
        "a few letters: the list shows the orders that hold them. Click "
        "one to go to its row.\n"
        "Everything New order adds is one undo step: close the form, "
        "then press Ctrl+Z.\n"
        "Press Alt+F11 and look under Forms for the code. F5 there shows "
        "the form.", span=6, cols=16)
    s.button(3, 0, "New order", "NewOrder")
    s.button(3, 1, "Find", "FindOrder")
    s.table(5, 0, headers=["Customer", "Product", "Quantity", "Delivery",
                           "Gift", "Total"],
            rows=[["Ann Smith", "Desk lamp", 2, "Standard", "No", 48],
                  ["Bob Jones", "Office chair", 1, "Express", "No", 195],
                  ["Chloe Martin", "Web cam", 3, "Standard", "Yes", 184]])
    for r in range(6, 30):
        s.fmt(r, 2, number_format="0")
        s.fmt(r, 5, number_format="0.00")
    p = wb.add_sheet("Products")
    p.table(0, 0, headers=["Product", "Price"],
            rows=[["Desk lamp", 24], ["Office chair", 180],
                  ["Standing desk", 420], ["Monitor", 260],
                  ["Keyboard", 45], ["Web cam", 60]])

    wb.add_module("Module1", '''Option Explicit

Sub NewOrder()
    OrderForm.Show
End Sub

Sub FindOrder()
    FindForm.Show vbModeless        ' the sheet stays usable
End Sub

' The first empty row of the orders.
Function NextRow() As Long
    NextRow = Sheets("Sheet1").Cells(Rows.Count, 1).End(xlUp).Row + 1
End Function
''')

    wb.add_form(Item("UserForm", "OrderForm", {
        "caption": "New order", "clientwidth": 252.0,
        "clientheight": 204.0}, [
        control("Label", "lblCustomer", 12, 14, 54, 12,
                caption="Customer:", accelerator="C", tabindex=0),
        control("TextBox", "txtCustomer", 72, 11, 168, 18, tabindex=1),
        control("Label", "lblProduct", 12, 38, 54, 12,
                caption="Product:", accelerator="P", tabindex=2),
        control("ComboBox", "cboProduct", 72, 35, 168, 18, style=2,
                columncount=2, columnwidths="110 pt;40 pt",
                rowsource="Products!A2:B7", tabindex=3),
        control("Label", "lblQuantity", 12, 62, 54, 12,
                caption="Quantity:", accelerator="Q", tabindex=4),
        control("TextBox", "txtQuantity", 72, 59, 36, 18, value="1",
                textalign=3, tabindex=5),
        control("SpinButton", "spnQuantity", 109, 59, 13, 18, min=1,
                max=99, value=1, tabindex=6),
        control("Frame", "fraDelivery", 12, 84, 130, 58,
                control("OptionButton", "optStandard", 8, 5, 110, 16,
                        caption="Standard (free)", value=True, tabindex=0),
                control("OptionButton", "optExpress", 8, 23, 110, 16,
                        caption="Express (+15)", tabindex=1),
                caption="Delivery", tabindex=7),
        control("CheckBox", "chkGift", 152, 92, 90, 16,
                caption="Gift wrap (+4)", tabindex=8),
        control("Label", "lblTotal", 152, 114, 88, 20, caption="",
                tabindex=9, textalign=3, forecolor=0x994411,
                font={"name": "Tahoma", "size": 12.0, "bold": True}),
        control("Label", "lblMessage", 12, 150, 228, 12, caption="",
                forecolor=0x2020C0, tabindex=10),
        control("CommandButton", "cmdAdd", 108, 172, 63, 22, caption="Add",
                default=True, accelerator="A", tabindex=11),
        control("CommandButton", "cmdClose", 177, 172, 63, 22,
                caption="Close", cancel=True, tabindex=12),
    ]), '''Option Explicit

Private added As Long

Private Sub UserForm_Initialize()
    cboProduct.ListIndex = 0
    ShowTotal
End Sub

' ── what it costs ──
Private Function Total() As Double
    If cboProduct.ListIndex < 0 Then Exit Function
    Total = cboProduct.Column(1) * Val(txtQuantity.Text)
    If optExpress.Value Then Total = Total + 15
    If chkGift.Value Then Total = Total + 4
End Function

Private Sub ShowTotal()
    lblTotal.Caption = Format(Total(), "#,##0.00")
End Sub

Private Sub cboProduct_Change()
    ShowTotal
End Sub

Private Sub optStandard_Click()
    ShowTotal
End Sub

Private Sub optExpress_Click()
    ShowTotal
End Sub

Private Sub chkGift_Click()
    ShowTotal
End Sub

' ── the quantity: arrows and text follow each other ──
Private Sub spnQuantity_Change()
    txtQuantity.Text = spnQuantity.Value
End Sub

Private Sub txtQuantity_Change()
    Dim n As Long
    n = Val(txtQuantity.Text)
    If n >= spnQuantity.Min And n <= spnQuantity.Max Then
        spnQuantity.Value = n
    End If
    ShowTotal
End Sub

' Digits only.
Private Sub txtQuantity_KeyPress(ByVal KeyAscii As MSForms.ReturnInteger)
    If KeyAscii <> 8 And (KeyAscii < 48 Or KeyAscii > 57) Then
        KeyAscii = 0
    End If
End Sub

' ── the buttons ──
Private Sub cmdAdd_Click()
    Dim r As Long
    If Trim(txtCustomer.Text) = "" Then
        lblMessage.Caption = "Write the customer's name first."
        txtCustomer.SetFocus
        Exit Sub
    End If
    If Val(txtQuantity.Text) < 1 Then
        lblMessage.Caption = "The quantity is 1 or more."
        txtQuantity.SetFocus
        Exit Sub
    End If
    r = NextRow()
    With Sheets("Sheet1")
        .Cells(r, 1).Value = Trim(txtCustomer.Text)
        .Cells(r, 2).Value = cboProduct.Value
        .Cells(r, 3).Value = Val(txtQuantity.Text)
        .Cells(r, 4).Value = IIf(optExpress.Value, "Express", "Standard")
        .Cells(r, 5).Value = IIf(chkGift.Value, "Yes", "No")
        .Cells(r, 6).Value = Total()
    End With
    added = added + 1
    lblMessage.Caption = added & " added. Next order?"
    txtCustomer.Text = ""
    txtQuantity.Text = "1"
    chkGift.Value = False
    txtCustomer.SetFocus
End Sub

Private Sub cmdClose_Click()
    Unload Me
End Sub
''')

    wb.add_form(Item("UserForm", "FindForm", {
        "caption": "Find an order", "clientwidth": 220.0,
        "clientheight": 170.0, "showmodal": False}, [
        control("Label", "lblText", 10, 13, 40, 12, caption="Text:",
                tabindex=0),
        control("TextBox", "txtText", 52, 10, 158, 18, tabindex=1),
        control("ListBox", "lstOrders", 10, 34, 200, 100, columncount=4,
                columnwidths="70 pt;70 pt;44 pt;0 pt", tabindex=2),
        control("Label", "lblCount", 10, 146, 90, 12, caption="",
                tabindex=3),
        control("CommandButton", "cmdClose", 147, 142, 63, 22,
                caption="Close", cancel=True, tabindex=4),
    ]), '''Option Explicit

Private Sub UserForm_Activate()
    FillList
End Sub

Private Sub txtText_Change()
    FillList
End Sub

' The orders that hold the text, with their row in a hidden column.
Private Sub FillList()
    Dim r As Long, all As String
    lstOrders.Clear
    With Sheets("Sheet1")
        For r = 7 To NextRow() - 1
            all = .Cells(r, 1).Value & " " & .Cells(r, 2).Value
            If InStr(1, all, txtText.Text, vbTextCompare) > 0 Then
                lstOrders.AddItem .Cells(r, 1).Value
                lstOrders.List(lstOrders.ListCount - 1, 1) = _
                    .Cells(r, 2).Value
                lstOrders.List(lstOrders.ListCount - 1, 2) = _
                    .Cells(r, 6).Text
                lstOrders.List(lstOrders.ListCount - 1, 3) = r
            End If
        Next r
    End With
    lblCount.Caption = lstOrders.ListCount & " found"
End Sub

Private Sub lstOrders_Click()
    Dim r As Long
    If lstOrders.ListIndex < 0 Then Exit Sub
    r = lstOrders.List(lstOrders.ListIndex, 3)
    Sheets("Sheet1").Activate
    Range("A" & r & ":F" & r).Select
End Sub

Private Sub cmdClose_Click()
    Unload Me
End Sub
''')
    return wb


def build():
    books = [f() for f in (functions, first_macros, report, cleaning,
                           events, numerical, forms)]
    return [wb.save(wb.path) for wb in books]


if __name__ == "__main__":
    for p in build():
        print("wrote", os.path.relpath(p))
