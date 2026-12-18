Option Explicit
Private Const TAX As Double = 0.2
Public Type Pt
  x As Double
  y As Double
End Type
Public Counter As Long
Function Add(ByVal a, Optional b As Long = 2) As Double
  Add = a + b
End Function
Function Fact(n As Long) As Long
  If n <= 1 Then Fact = 1 Else Fact = n * Fact(n - 1)
End Function
Sub Inc(x As Long)
  x = x + 1
End Sub
Sub Main()
  Dim i As Long, s As String, arr(1 To 3) As Integer, p As Pt, c As New Collection
  Dim d As Object
  For i = 1 To 3: arr(i) = i * 2: Next i
  If arr(2) = 4 Then s = "ok" Else s = "bad"
  Debug.Print s, UBound(arr), Add(1), Add(1, 5), Fact(5)
  Select Case 2
    Case 1 To 3, Is > 10: s = s & "x"
    Case Else
      s = s & "y"
  End Select
  Debug.Print s
  i = 5
  Inc i
  Debug.Print "i="; i
  p.x = 3: p.y = 4
  Debug.Print Sqr(p.x ^ 2 + p.y ^ 2)
  c.Add "a", "k1": c.Add "b"
  Debug.Print c.Count, c("k1"), c(2)
  Set d = CreateObject("Scripting.Dictionary")
  d("x") = 1: d.Add "y", 2
  Dim k
  For Each k In d.Keys
     Debug.Print k, d(k)
  Next
  Dim parts
  parts = Split("a,b,c", ",")
  Debug.Print Join(parts, "-"), UBound(parts), Left("Hello", 2), Mid("Hello", 2, 3), InStr("Hello", "l"), InStr(4, "Hello", "l")
  Debug.Print Format(1234.567, "#,##0.00"), Format(0.25, "0%"), Format(DateSerial(2024, 3, 5), "yyyy-mm-dd"), Format(3.14159, "0.000")
  Debug.Print 7 \ 2, 7 Mod 3, -7 Mod 3, 2 ^ 10, 10 / 4, "5" + 3, "a" & 1, CInt(2.5), CInt(3.5), Round(2.345, 2)
  On Error Resume Next
  i = 1 / 0
  Debug.Print "err", Err.Number, Err.Description
  On Error GoTo EH
  Err.Raise 1000, , "custom"
  Debug.Print "not here"
  Exit Sub
EH:
  Debug.Print "handled", Err.Number, Err.Description
  Resume Fin
Fin:
  Dim j As Integer
  j = 0
  Do
    j = j + 1
    If j > 3 Then Exit Do
  Loop While True
  Debug.Print "j", j, TypeName(c), TypeName(1.5), TypeName("x"), IsNumeric("12"), "abc" Like "a*", Not True, 5 And 3
  Counter = Counter + 1
End Sub
