Sub Fill()
    Dim i As Long, ws As Worksheet
    Set ws = Worksheets("Sheet1")
    ws.Range("A1").Value = "x"
    ws.Range("B1").Value = "y"
    For i = 1 To 5
        ws.Cells(i + 1, 1).Value = i
        ws.Cells(i + 1, 2).Formula = "=A" & (i + 1) & "^2"
    Next i
    Range("C2").FormulaR1C1 = "=RC[-1]+1"
    Range("C2").AutoFill Destination:=Range("C2:C6")
    Range("A1:C1").Font.Bold = True
    Range("A1:C1").Interior.Color = RGB(255, 255, 0)
    Dim last As Long
    last = Cells(Rows.Count, 1).End(xlUp).Row
    Debug.Print "last", last, WorksheetFunction.Sum(Range("B2:B6")), Application.Max(Range("A:A"))
    Dim v
    v = Range("A2:B3").Value
    Debug.Print UBound(v, 1), UBound(v, 2), v(2, 2)
    Range("E1:F2").Value = v
    Dim c As Range, total As Double
    For Each c In Range("A2:A6")
        total = total + c.Value
    Next c
    Debug.Print "total", total, Range("B3").Text, Range("C6").Formula, Range("C6").FormulaR1C1
    Dim f As Range
    Set f = Range("A:A").Find("3")
    Debug.Print "found", f.Address, Range("A1").CurrentRegion.Address
    Sheets.Add After:=Sheets(Sheets.Count)
    ActiveSheet.Name = "Out"
    Range("A1") = Worksheets("Sheet1").Range("B6") * 2
    Range("A1:A3").Select
    Selection.Copy
    Range("B1").Select
    ActiveSheet.Paste
    Debug.Print Sheets.Count, ActiveSheet.Name, Range("B1").Value, Sheet1.Range("A2").Value
    Worksheets("Sheet1").Range("A2:B6").Sort Key1:=Worksheets("Sheet1").Range("B2"), Order1:=xlDescending
    Debug.Print Worksheets("Sheet1").Range("A2").Value, [Sheet1!B2]
    Debug.Print Evaluate("SUM(Sheet1!A2:A6)"), MyUdf(3)
End Sub
Function MyUdf(x)
    MyUdf = x * 10
End Function
