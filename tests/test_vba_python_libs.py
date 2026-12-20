"""Published VBA libraries through the converters: VBA-JSON and
VBA-Dictionary converted to Python run their own Excel-TDD specs in
Python, and converted back to VBA run them again in VBA.  Also the
Python → VBA forms those need (classes, ByRef Functions, Declare) and
the ones plain Python code uses (dicts, appends, comprehensions).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import contextlib
import datetime as dt
import io

import pytest

from khervesheet.core.engine import Workbook
from khervesheet.core.vba import VbaModule, make_interpreter, pyxl
from khervesheet.core.vba.engine_host import EngineHost
from khervesheet.core.vba.from_python import convert as py_to_vba
from khervesheet.core.vba.from_python import convert_project as py_project
from khervesheet.core.vba.to_python import convert_project as vba_project

from tests.test_vba_examples import _TDD, _load


def _library(which):
    mods = _load("excel_tdd", *_TDD)
    if which == "json":
        return mods + _load("vba_json", "JsonConverter.bas", "Specs.bas") \
            + _load("vba_dictionary", "Dictionary.cls")
    return mods + _load("vba_dictionary", "Dictionary.cls", "Specs.bas")


def _run_python(converted):
    g = {}
    pyxl.install(g)
    for name, r in converted.items():
        assert not r.todos, (name, r.code)
        exec(compile(r.code, f"<{name}>", "exec"), g)
    wb = Workbook()
    wb.add_sheet("Sheet1")
    buf = io.StringIO()
    with pyxl.running(g, make_interpreter([], EngineHost(wb))), \
            contextlib.redirect_stdout(buf):
        g["RunSuite"](g["Specs"]())
    return buf.getvalue()


def _run_vba(modules):
    out = []
    mods = list(modules) + [VbaModule(
        "zRun", "Sub Go()\n InlineRunner.RunSuite Specs.Specs\nEnd Sub\n")]
    it = make_interpreter(mods, EngineHost(Workbook()),
                          debug_print=out.append)
    it.run("Go")
    return "\n".join(out)


def _back_to_vba(converted):
    back = py_project({n: r.code for n, r in converted.items()})
    mods = []
    for name, r in back.items():
        assert not r.todos, (name, r.code)
        for cname, code in r.classes.items():
            mods.append(VbaModule(cname, code, "class"))
        if r.code.strip():
            mods.append(VbaModule(name, r.code, "standard"))
    return mods


# ── the libraries in Python, and back ────────────────────────────────
def test_vba_json_runs_its_specs_in_python():
    report = _run_python(vba_project(_library("json")))
    assert "= PASS (23 of 23 passed)" in report, report[-3000:]


def test_vba_dictionary_runs_its_specs_in_python():
    report = _run_python(vba_project(_library("dict")))
    # Python has one integer type: 1 (Integer) and 1& (Long) are the
    # same key there, the one spec that tells them apart fails
    assert "(1 of 23 failed)" in report, report[-3000:]
    assert "X should handle numeric keys" in report


@pytest.mark.parametrize("which", ["json", "dict"])
def test_library_survives_vba_python_vba(which):
    mods = _back_to_vba(vba_project(_library(which)))
    report = _run_vba(mods)
    assert "= PASS (23 of 23 passed)" in report, report[-3000:]


def test_round_trip_keeps_declares_and_class_modules():
    converted = vba_project(_library("json"))
    assert "# VBA: Private Declare PtrSafe Function " \
        "utc_GetTimeZoneInformation" in converted["JsonConverter"].code
    back = py_project({n: r.code for n, r in converted.items()})
    code = back["JsonConverter"].code
    assert 'Private Declare PtrSafe Function utc_GetTimeZoneInformation ' \
        'Lib "kernel32"' in code
    assert "Function json_ParseObject(ByVal json_String, " \
        "ByRef json_Index)" in code
    assert "Public JsonOptions As Json_Options" in code
    dic = back["Dictionary"]
    assert dic.code == "" and set(dic.classes) == {"Dictionary"}
    cls = dic.classes["Dictionary"]
    assert "Attribute Item.VB_UserMemId = 0" in cls
    assert "Property Get Item(" in cls
    assert "Set dict_pDictionary = Nothing" in cls
    assert "Property Let Item(" in cls and "Property Set Item(" in cls


# ── pyxl: what the converted libraries lean on ───────────────────────
def test_python_dates_subtract_as_days():
    d1 = pyxl.XlDate.of(dt.datetime(2026, 1, 1))
    d2 = pyxl.XlDate.of(dt.datetime(2026, 1, 3, 12))
    assert d2 - d1 == 2.5
    assert (d1 + 1).day == 2 and isinstance(d1 + 1, pyxl.XlDate)
    assert float(d1) == 46023.0
    assert -d1 == -46023.0
    assert d1 < 46024


def test_python_null_and_shared_err():
    g = {}
    pyxl.install(g)
    exec("a = IsNull(Null)\nb = IsNull(Empty)\n"
         "def f():\n    Err.Raise(5)\n"
         "def g_():\n    try:\n        f()\n    except Exception as _e:\n"
         "        Err.Set(_e)\n    return Err.Number\n"
         "n = g_()\n", g)
    assert g["a"] is True and g["b"] is False and g["n"] == 5


def test_python_declared_calls_kSheet_windows_answers():
    g = {}
    pyxl.install(g)
    exec('t = Declared("kernel32", "GetTickCount")\nv = t()\n'
         'z = Declared("user32", "NoSuchThing")\n', g)
    assert isinstance(g["v"], int)
    with pytest.raises(Exception) as err:
        g["z"]()
    assert "453" in str(err.value)


def test_python_application_run_finds_python_functions():
    g = {}
    pyxl.install(g)
    exec("def Twice(x):\n    return x * 2\n"
         "def go():\n    return Application.Run('Twice', 21)\n", g)
    wb = Workbook()
    wb.add_sheet("Sheet1")
    with pyxl.running(g, make_interpreter([], EngineHost(wb))):
        assert g["go"]() == 42


# ── Python → VBA for code written in Python ──────────────────────────
def _both(src, macro="go"):
    """(Python's printed lines, VBA's) for *src* and its conversion."""
    g = {}
    pyxl.install(g)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(src, g)
        g[macro]()
    res = py_to_vba(src)
    assert not res.todos, res.code
    mods = [VbaModule("Module1", res.code)] + [
        VbaModule(n, c, "class") for n, c in res.classes.items()]
    out = []
    make_interpreter(mods, EngineHost(Workbook()),
                     debug_print=out.append).run(macro)
    return buf.getvalue().splitlines(), out, res


def test_dicts_appends_and_comprehensions_to_vba():
    py, vba, res = _both('''
def counts(words):
    seen = {}
    for w in words:
        if w in seen:
            seen[w] = seen[w] + 1
        else:
            seen[w] = 1
    out = []
    for k, v in seen.items():
        out.append(k + "=" + str(v))
    return Join(out, ",")


def lookups():
    d = {"a": 1, "b": 2}
    x = d.get("z", 9)
    del d["a"]
    for k in d.keys():
        first = k
    return str(x) + str(len(d)) + first + str("b" not in d)


def go():
    print(counts(Split("a b a c b a", " ")))
    ys = [i * i for i in range(7) if i % 2 == 0]
    print(len(ys), ys[3])
    print(lookups())
''')
    assert py == vba == ["a=3,b=2,c=1", "4 36", "91bFalse"]
    assert 'CreateObject("Scripting.Dictionary")' in res.code
    assert "ReDim Preserve out(UBound(out) + 1)" in res.code
    assert "d.Remove \"a\"" in res.code and "seen.Exists(w)" in res.code


def test_python_class_becomes_class_module():
    py, vba, res = _both('''
class Counter:
    """Counts things."""
    def __init__(self):
        self.n = 0
        self.items = New("Collection")

    def add(self, k=1):
        self.n += k
        self.items.Add(k)
        return self.n

    def twice(self):
        self.add()
        return self.add()


def go():
    c = Counter()
    c.add(5)
    print(c.twice(), c.items.Count, isinstance(c, Counter))
    s = "abcdef"
    s = MidAssign(s, 2, 3, "XYZ")
    print(s)
''')
    assert py == vba == ["7 3 True", "aXYZef"]
    cls = res.classes["Counter"]
    assert "Public n As Long" in cls and "Public items As Collection" in cls
    assert "Private Sub Class_Initialize()" in cls
    assert "Set c = New Counter" in res.code
    assert "Mid(s, 2, 3) = \"XYZ\"" in res.code


def test_long_concatenation_converts_quickly():
    parts = " + ".join(f'"p{i}"' for i in range(60))
    res = py_to_vba(f"def go():\n    s = x + {parts}\n    return s\n")
    assert res.code.count("&") == 60
