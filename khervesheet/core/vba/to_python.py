"""VBA → Python: a module's Subs and Functions as Python functions.

The converted code runs on :mod:`pyxl`, so Excel's objects and VBA's
own functions keep their names and their behaviour: ``Range("A1").Value
= 3`` stays as it is, ``Left(s, 3)`` is still VBA's ``Left``.  What
changes is the language: loops, If, Select Case, With, On Error, arrays
and string joining become Python.

Class modules become Python classes (fields set in ``__init__``,
Properties as properties); Types become :class:`pyxl.Record` classes.
What Python cannot say (GoTo, Resume, file statements) is kept as a ``# TODO`` comment holding the VBA, so
nothing is lost silently.  :func:`convert` returns the code and the
number of such places.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import keyword
import re
from dataclasses import dataclass, field
from typing import Dict, List

from .lexer import tokenize
from .parser import Module, Proc, St, parse_module
from .to_python_classes import ModuleParts

# Python names the converted code relies on: a VBA variable of the same
# name is renamed.
_RESERVED = {"range", "print", "int", "float", "str", "len", "bool",
             "list", "dict", "type", "isinstance", "self", "global"}

# What a Range-returning expression ends in: read as a value (VBA's
# default member) these get ".Value".
_RANGEISH = {"range", "cells", "activecell", "selection", "offset",
             "resize", "currentregion", "usedrange", "end", "mergearea",
             "entirerow", "entirecolumn", "find", "findnext",
             "intersect", "union", "rows", "columns", "databodyrange"}

#: statements holding others: under On Error Resume Next their own
#: statements are guarded one by one
_COMPOUND = {"if", "for", "foreach", "do", "select", "with"}

_COMPARE = {"=", "<>", "<", ">", "<=", ">="}

_NUMERIC = {"integer": "CInt", "long": "CLng", "longlong": "CLng",
            "longptr": "CLng", "byte": "CByte", "single": "CDbl",
            "double": "CDbl", "currency": "CCur", "decimal": "CDbl"}
_COERCE = dict(_NUMERIC, string="CStr", boolean="CBool", date="CDate")
_WHOLE = {"integer", "long", "longlong", "longptr", "byte"}

# VBA functions that always give text: no CStr() around them
_TEXT_FUNCS = {"cstr", "format", "left", "right", "mid", "ucase", "lcase",
               "trim", "ltrim", "rtrim", "replace", "chr", "chrw", "space",
               "string", "strreverse", "join", "str", "hex", "oct",
               "formatnumber", "formatpercent", "formatcurrency",
               "monthname", "weekdayname", "typename", "strconv"}

# VBA functions that take the object itself, not its value
_OBJECT_ARGS = {"typename", "isobject", "callbyname", "objptr", "varptr",
                "isnothing", "vartype"}

_DEFAULTS = {"string": '""', "boolean": "False", "date": "CDate(0)"}

_BIN = {"+": "+", "-": "-", "*": "*", "/": "/", "^": "**", "=": "==",
        "<>": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">=",
        "and": "and", "andalso": "and", "or": "or", "orelse": "or",
        "is": "is", "isnot": "is not"}


def _methods():
    """Names that are methods (not properties) on Excel's objects: read
    as values they still need () in Python."""
    from . import excel, excel_range, objects
    mods = [excel, excel_range, objects]
    try:
        from . import excel_tables
        mods.append(excel_tables)
    except Exception:
        pass
    meth, prop = set(), set()
    for m in mods:
        for obj in vars(m).values():
            if isinstance(obj, type):
                for n in dir(obj):
                    if n.startswith("m_"):
                        meth.add(n[2:])
                    elif n.startswith("p_"):
                        prop.add(n[2:])
    return meth - prop


_METHODS = None


def _is_method(name):
    global _METHODS
    if _METHODS is None:
        _METHODS = _methods()
    return name in _METHODS


def _str_lit(s):
    out = s.replace("\\", "\\\\").replace('"', '\\"')
    out = out.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return '"' + out + '"'


_HEADER = re.compile(r"converted from (VBA|Python) by kSheet")


def _comments(source):
    """{line: comment text} for the ' and Rem comments of *source*."""
    out = {}
    for i, raw in enumerate(source.split("\n"), 1):
        line = raw.rstrip("\r")
        stripped = line.lstrip()
        if re.match(r"(?i)rem(\s|$)", stripped):
            out[i] = stripped[3:].strip()
            continue
        inq = False
        for j, ch in enumerate(line):
            if ch == '"':
                inq = not inq
            elif ch == "'" and not inq:
                text = line[j + 1:].strip()
                if not _HEADER.search(text):
                    out[i] = text
                break
    return out


def _declare_text(source, line):
    """The ``Declare …`` statement at *line* (1-based), its ``_``
    continuations joined; "" when that line holds no Declare."""
    lines = source.split("\n")
    i = line - 1
    if not 0 <= i < len(lines) or "declare" not in lines[i].lower():
        return ""
    parts = []
    while i < len(lines):
        ln = lines[i].rstrip("\r").rstrip()
        if ln.endswith(" _"):
            parts.append(ln[:-2].strip())
            i += 1
            continue
        parts.append(ln.strip())
        break
    return " ".join(parts)


def _end_lines(source):
    return [i for i, raw in enumerate(source.split("\n"), 1)
            if re.match(r"(?i)\s*end\s+(sub|function|property)\b", raw)]


@dataclass
class Result:
    code: str
    todos: int = 0
    macros: List[str] = field(default_factory=list)


class _Scope:
    def __init__(self, proc=None):
        self.proc = proc
        self.locals: Dict[str, str] = {}       # lower → declared type
        self.arrays = set()
        self.result = None                      # a Function's result var
        self.globals_used = set()
        self.err_used = False
        self.returns = ""                       # a Sub's ByRef outputs
        self.ret = ""               # a Function's: "result, i"


class Converter(ModuleParts):
    def __init__(self, source, module_name="Module1", kind="standard",
                 procs=(), module_names=(), classes=(), class_methods=(),
                 class_fields=()):
        self.source = source
        self.is_class = kind in ("class", "form")
        self.classes = {c.lower(): c for c in classes}
        if self.is_class:
            self.classes[module_name.lower()] = module_name
        #: Subs/Functions of the project's classes: obj.Name calls them
        self.class_methods = {m.lower() for m in class_methods}
        #: …and their fields and Properties: a name that is both is
        #: decided when the code runs (Read)
        self.class_fields = {m.lower() for m in class_fields}
        self.own_props = {}         # a class's Property name → its procs
        self.name = module_name
        self.kind = kind
        self.case = {}
        try:
            for t in tokenize(source, module_name):
                if t.kind == "id":
                    self.case.setdefault(str(t.value).lower(), str(t.value))
        except Exception:
            pass
        self.comments = _comments(source)
        self.out: List[str] = []
        self.todos = 0
        self.ind = 0
        self.extra_procs = {p.lower() for p in procs}
        # modules, and the libraries code names functions by (VBA.Left)
        self.module_names = {m.lower() for m in module_names} | {"vba"}
        self.with_stack: List[str] = []
        self.loops: List[str] = []
        self.scope = _Scope()
        self.module_vars: Dict[str, str] = {}
        self.module_arrays = set()
        self.procs: Dict[str, Proc] = {}
        self._accum: Dict[str, str] = {}
        self.types = set()
        self.byref_out: Dict[str, List[int]] = {}

    # ── output ───────────────────────────────────────────────────────
    def emit(self, text=""):
        self.out.append(("    " * self.ind + text) if text else "")

    def todo(self, what, line=None):
        self.todos += 1
        src = ""
        if line:
            lines = self.source.split("\n")
            if 0 < line <= len(lines):
                src = lines[line - 1].strip()
        self.emit(f"# TODO (no Python equivalent): {src or what}")

    def comments_before(self, line, upto_inclusive=True):
        keys = sorted(k for k in self.comments
                      if (k <= line if upto_inclusive else k < line))
        for k in keys:
            text = self.comments.pop(k)
            self.emit(f"# {text}" if text else "#")

    # ── names ────────────────────────────────────────────────────────
    def cased(self, low):
        return self.case.get(low, low)

    def var(self, low):
        n = self.cased(low)
        if keyword.iskeyword(n) or n.lower() in _RESERVED or \
                n in ("None", "True", "False"):
            n += "_"
        return n

    def proc_name(self, low):
        p = self.procs.get(low)
        n = self.var(p.name.lower()) if p is not None else self.var(low)
        if self.is_class and p is not None:
            return "self." + n
        return n

    def own_prop(self, low):
        """A Property of this class read without an object (``Count``
        inside the class): ``self.Count``."""
        if self.is_class and low in self.own_props:
            return "self." + self.var(low)
        return None

    def capital(self, low):
        n = self.cased(low)
        if n.lower().startswith(("xl", "vb", "mso")):
            return n
        return n[:1].upper() + n[1:]

    def is_var(self, low):
        s = self.scope
        return low in s.locals or low in self.module_vars or \
            (s.result is not None and low == s.proc.name.lower())

    def is_array(self, low):
        return low in self.scope.arrays or (
            low in self.module_arrays and low not in self.scope.locals)

    def is_proc(self, low):
        return low in self.procs or low in self.extra_procs

    # ── expressions ──────────────────────────────────────────────────
    def expr(self, e, value=False):
        """Python for expression *e*; *value* asks for a Range's value
        rather than the Range (VBA's Let)."""
        k = e[0]
        if k == "lit":
            return self.lit(e[1])
        if k == "const":
            return {"nothing": "None", "empty": "Empty", "null": "Null",
                    "me": "self"}[e[1]]
        if k == "paren":
            return "(" + self.expr(e[1], value) + ")"
        if k == "bracket":
            return f"Evaluate({_str_lit(str(e[1]))})"
        if k == "new":
            return self.new_expr(e[1])
        if k == "typeof":
            if e[2] == "object":
                return f"({self.expr(e[1])} is not None)"
            if e[2] in self.classes:
                return f"isinstance({self.expr(e[1])}, " \
                       f"{self.classes[e[2]]})"
            return f'(TypeName({self.expr(e[1])}) == "{self.capital(e[2])}")'
        if k == "withobj":
            return self.with_stack[-1] if self.with_stack else "None"
        if k == "name":
            return self.name_expr(e[1], value)
        if k == "member":
            return self.member_expr(e, value)
        if k == "call":
            return self.call_expr(e, value)
        if k == "un":
            a = self.operand(e[2])
            return f"not {a}" if e[1] == "not" else f"-{a}"
        if k == "bin":
            return self.bin_expr(e)
        return "None"

    def new_expr(self, typ):
        if typ in self.classes:
            return f"{self.classes[typ]}()"
        return f'New("{self.capital(typ)}")'

    def lit(self, v):
        if isinstance(v, bool):
            return "True" if v else "False"
        if isinstance(v, str):
            return _str_lit(v)
        if isinstance(v, _dt.datetime):
            return f'CDate("{v.isoformat(sep=" ")}")'
        return repr(v)

    def operand(self, e):
        """A sub-expression inside an operator: bracketed if compound,
        a Range read as its value."""
        s = self.expr(e, value=True)
        if e[0] in ("bin",) or (e[0] == "un" and e[1] == "not"):
            return "(" + s + ")"
        return s

    def rangeish(self, e):
        if e[0] == "call":
            return self.rangeish_head(e[1])
        return self.rangeish_head(e)

    def rangeish_head(self, e):
        if e[0] == "name":
            return e[1] in _RANGEISH and not self.is_var(e[1]) and \
                not self.is_proc(e[1])
        if e[0] == "member":
            return e[2] in _RANGEISH
        if e[0] == "call":
            return self.rangeish_head(e[1])
        return False

    def valued(self, e, s):
        if self.rangeish(e) and not (e[0] == "call" and e[1][0] == "name"
                                     and self.is_var(e[1][1])):
            return s + ".Value"
        return s

    def name_expr(self, low, value):
        if self.is_var(low):
            if self.scope.result is not None and \
                    low == self.scope.proc.name.lower():
                return self.scope.result
            if low in self.module_vars and low not in self.scope.locals:
                if self.is_class and self.module_vars[low] != "const":
                    return "self." + self.var(low)
                self.scope.globals_used.add(low)
            return self.var(low)
        if low in self.module_names:
            return "None"
        if self.own_prop(low) and low not in self.scope.locals:
            return self.own_prop(low)
        if self.is_proc(low):
            return self.proc_name(low) + "()"
        if low == "err":
            self.scope.err_used = True
            return "Err"
        from .builtins import CONSTANTS
        if low in CONSTANTS:
            return self.capital(low)
        lib = _library()
        if low in lib.builtins or low + "_" in lib.builtins:
            return self.capital(low) + "()"
        if low in _app_members():
            s = self.capital(low)
            return s + ".Value" if value and low in _RANGEISH else s
        # an undeclared variable (no Option Explicit)
        self.scope.locals.setdefault(low, "variant")
        return self.var(low)

    def member_expr(self, e, value, target=False):
        obj, name = e[1], e[2]
        if obj is None:
            base = self.with_stack[-1] if self.with_stack else "None"
        elif obj[0] == "name" and obj[1] in self.module_names and \
                not self.is_var(obj[1]):
            return self.name_expr(name, value)
        elif obj[0] == "name" and obj[1] == "err":
            self.scope.err_used = True
            base = "Err"
        else:
            base = self.expr(obj)
        s = f"{base}.{self.capital(name)}"
        if target:
            return s
        if name in self.class_methods and not _is_method(name):
            if name in self.class_fields or name in _RANGEISH or \
                    name in _app_members():
                return f"Read({s})"
            return s + "()"
        if _is_method(name):
            s += "()"
        if value and name in _RANGEISH:
            s += ".Value"
        return s

    def args(self, args, values=False):
        parts = []
        for name, a in args:
            if a is None:
                parts.append("Missing")
                continue
            s = self.expr(a, values)
            if values and not s.endswith(".Value"):
                s = self.valued(a, s)
            parts.append(f"{self.capital(name)}={s}" if name else s)
        while parts and parts[-1] == "Missing":
            parts.pop()
        return ", ".join(parts)

    def proc_args(self, low, args):
        """Arguments to one of the module's procedures: a Range given
        for a typed (Double, String …) parameter passes its value."""
        proc = self.procs.get(low)
        if proc is None:
            return self.args(args)
        names = [p.name.lower() for p in proc.params]
        parts = []
        for n, (name, a) in enumerate(args):
            if a is None:
                parts.append("Missing")
                continue
            idx = names.index(name) if name in names else n
            typ = proc.params[idx].type if idx < len(proc.params) else None
            s = self.expr(a, typ in _COERCE)
            if typ in _COERCE and not s.endswith(".Value"):
                s = self.valued(a, s)
            parts.append(f"{self.var(name)}={s}" if name else s)
        while parts and parts[-1] == "Missing":
            parts.pop()
        return ", ".join(parts)

    def call_expr(self, e, value):
        target, args = e[1], e[2]
        if target[0] == "name":
            low = target[1]
            own = self.scope.result is not None and \
                low == self.scope.proc.name.lower()
            if self.is_var(low) and not own:
                v = self.name_expr(low, False)
                return f"{v}[{self.args(args)}]"
            if low == "ismissing" and len(args) == 1:
                return f"({self.expr(args[0][1])} is None)"
            if self.own_prop(low) and low not in self.scope.locals:
                return f"{self.own_prop(low)}({self.args(args)})"
            if self.byref_function(e):
                return self.byref_expr(low, args)
            if self.is_proc(low):
                return self.raw_call(low, args)
            if low in self.module_names:
                return "None"
            lib = _library().builtins
            as_values = (low in lib or low + "_" in lib) and \
                low not in _OBJECT_ARGS
            s = f"{self.capital(low)}({self.args(args, as_values)})"
            if value and low in _RANGEISH:
                s += ".Value"
            return s
        if target[0] == "withobj":
            base = self.with_stack[-1] if self.with_stack else "None"
            return f"{base}({self.args(args)})"
        if target[0] == "member":
            obj, name = target[1], target[2]
            if obj is not None and obj[0] == "name" and \
                    obj[1] in self.module_names and not self.is_var(obj[1]):
                return self.call_expr(("call", ("name", name), args), value)
            if obj is None:
                base = self.with_stack[-1] if self.with_stack else "None"
            else:
                base = self.expr(obj)
            s = f"{base}.{self.capital(name)}({self.args(args)})"
            if value and name in _RANGEISH:
                s += ".Value"
            return s
        inner = self.expr(target)
        if target[0] == "call":         # f()(0): an index into the result
            return f"{inner}[{self.args(args)}]"
        return f"{inner}({self.args(args)})"

    def raw_call(self, low, args):
        return f"{self.proc_name(low)}({self.proc_args(low, args)})"

    def byref_expr(self, low, args):
        """A Function's value where its ByRef outputs also go back:
        ``(_t := f(s, i), i := _t[1])[0][0]``."""
        call = self.raw_call(low, args)
        targets = self.out_targets(low, args, self.byref_out[low])
        sets = [f"{t} := _t[{k + 1}]" for k, t in enumerate(targets)
                if t != "_" and t.isidentifier()]
        if not sets:
            return f"{call}[0]"
        return f"(_t := {call}, {', '.join(sets)})[0][0]"

    def bin_expr(self, e):
        op, a, b = e[1], e[2], e[3]
        if op == "&":
            parts = []

            def flat(x):
                if x[0] == "bin" and x[1] == "&":
                    flat(x[2])
                    flat(x[3])
                else:
                    parts.append(x)
            flat(e)
            out = []
            for p in parts:
                while p[0] == "paren":
                    p = p[1]
                if p[0] == "lit" and isinstance(p[1], str):
                    out.append(_str_lit(p[1]))
                elif p[0] == "call" and p[1][0] == "name" and \
                        p[1][1] in _TEXT_FUNCS and not self.is_var(p[1][1]) \
                        and not self.is_proc(p[1][1]):
                    out.append(self.expr(p, value=True))
                else:
                    out.append(f"CStr({self.expr(p, value=True)})")
            return " + ".join(out)
        if op == "mod":
            return f"Mod({self.expr(a, True)}, {self.expr(b, True)})"
        if op == "\\":
            return f"IntDiv({self.expr(a, True)}, {self.expr(b, True)})"
        if op == "like":
            return f"Like({self.expr(a, True)}, {self.expr(b, True)})"
        if op == "xor":
            return f"(bool({self.expr(a, True)}) != " \
                   f"bool({self.expr(b, True)}))"
        if op == "eqv":
            return f"(bool({self.expr(a, True)}) == " \
                   f"bool({self.expr(b, True)}))"
        if op == "imp":
            return f"(not {self.operand(a)} or {self.operand(b)})"
        if op in ("is", "isnot"):
            return f"{self.expr(a)} {_BIN[op]} {self.expr(b)}"
        if op in ("and", "or") and (_numeric_lit(a) or _numeric_lit(b)):
            sym = "&" if op == "and" else "|"
            return f"{self.operand(a)} {sym} {self.operand(b)}"
        if op == "+" and _str_literal(a) != _str_literal(b) and \
                (_str_literal(a) or _str_literal(b)):
            # "5" + 3 adds numbers in VBA
            x = f"Val({self.expr(a, True)})" if _str_literal(a) \
                else self.operand(a)
            y = f"Val({self.expr(b, True)})" if _str_literal(b) \
                else self.operand(b)
            return f"{x} + {y}"
        py = _BIN.get(op, op)
        if op in _COMPARE:
            # a String variable against a number compares as numbers
            if self.is_text_var(a) and _numeric_lit(b):
                return f"Val({self.expr(a, True)}) {py} {self.operand(b)}"
            if self.is_text_var(b) and _numeric_lit(a):
                return f"{self.operand(a)} {py} Val({self.expr(b, True)})"
        return f"{self.operand(a)} {py} {self.operand(b)}"

    def is_text_var(self, e):
        while e[0] == "paren":
            e = e[1]
        if e[0] != "name" or not self.is_var(e[1]):
            return False
        typ = self.scope.locals.get(e[1]) or self.module_vars.get(e[1])
        return typ == "string"

    # ── statements ───────────────────────────────────────────────────
    def block(self, body):
        if not body:
            self.emit("pass")
            return
        n = len(self.out)
        self.statements(body)
        if len(self.out) == n or all(
                ln.strip().startswith("#") or not ln.strip()
                for ln in self.out[n:]):
            self.emit("pass")

    def statements(self, body):
        i = 0
        # inside an If/For/With/… of a Resume Next stretch
        resume_next = getattr(self, "_resume_inherit", False)
        while i < len(body):
            st = body[i]
            self.comments_before(st.line)
            if st.kind == "onerror":
                mode, label = st.a[0], st.a[1]
                if mode == "next":
                    resume_next = True
                    self.emit("# On Error Resume Next: each statement "
                              "below goes on after an error")
                    self.emit("Err.Clear()")
                    self.scope.err_used = True
                elif mode == "off":
                    resume_next = False
                elif mode == "goto":
                    j = next((k for k in range(i + 1, len(body))
                              if body[k].kind == "label"
                              and str(body[k].a[0]).lower() == label), None)
                    if j is None:
                        self.todo("On Error GoTo " + label, st.line)
                    else:
                        self.on_error_goto(body[i + 1:j], body[j + 1:])
                        return
                i += 1
                continue
            if st.kind == "resume" and isinstance(st.a[0], str) and \
                    st.a[0] != "next" and i + 1 < len(body) and \
                    body[i + 1].kind == "label" and \
                    str(body[i + 1].a[0]).lower() == st.a[0]:
                i += 1              # "Resume Fin" right above "Fin:"
                continue
            if st.kind == "dim":
                self._assigned_next = set()
                for nx in body[i + 1:]:
                    if nx.kind == "assign" and nx.a[0][0] == "name":
                        if _names_in(nx.a[1]) and nx.a[0][1] in set(
                                _names_in(nx.a[1])):
                            break
                        self._assigned_next.add(nx.a[0][1])
                        continue
                    break
            if resume_next and st.kind in _COMPOUND:
                # each statement inside goes on after an error, as in VBA
                prev, self._resume_inherit = \
                    getattr(self, "_resume_inherit", False), True
                try:
                    self.statement(st)
                finally:
                    self._resume_inherit = prev
            elif resume_next and st.kind not in ("label", "dim", "const"):
                self.emit("try:")
                self.ind += 1
                self.statement(st)
                self.ind -= 1
                self.emit("except Exception as _e:")
                self.ind += 1
                self.emit("Err.Set(_e)")
                self.ind -= 1
            else:
                self.statement(st)
            i += 1

    def on_error_goto(self, guarded, handler):
        """``On Error GoTo Handler`` … ``Exit Sub`` … ``Handler:``"""
        self.scope.err_used = True
        exits = bool(guarded) and guarded[-1].kind == "exit"
        body = guarded[:-1] if exits else guarded
        self.emit("Err.Clear()")
        self.emit("try:")
        self.ind += 1
        self.block(body)
        self.ind -= 1
        self.emit("except Exception as _e:")
        self.ind += 1
        self.emit("Err.Set(_e)")
        if exits:
            self.block([s for s in handler])
            self.ind -= 1
            if not self.scope.result:
                return
            self.emit("else:")
            self.ind += 1
            self.emit(f"return {self.scope.ret or self.scope.result}")
            self.ind -= 1
            return
        self.ind -= 1
        self.statements(handler)

    def statement(self, st):
        h = getattr(self, "st_" + st.kind, None)
        if h is None:
            self.todo(st.kind, st.line)
            return
        h(st)

    def st_label(self, st):
        pass

    def st_dim(self, st):
        items = st.a[0]
        static = len(st.a) > 1 and st.a[1] == "static"
        for name, dims, typ, new in items:
            low = name.lower()
            self.scope.locals[low] = typ
            if static:
                self.emit(f"# Static {name}: Python starts it afresh "
                          f"on each call")
            if dims is not None:
                self.scope.arrays.add(low)
                self.emit(f"{self.var(low)} = {self.new_array(dims)}")
                continue
            if low in getattr(self, "_assigned_next", ()) and not new and \
                    typ not in self.types and not static:
                continue            # "Dim x" right before "x = …"
            value = self.default(typ, new, low)
            if value == "None" and low in getattr(self, "_loop_vars", ()):
                continue            # "Dim c As Range" for "For Each c"
            self.emit(f"{self.var(low)} = {value}")

    def new_array(self, dims):
        parts = []
        for lo, hi in dims:
            if lo is None:
                parts.append(self.expr(hi))
            else:
                parts.append(f"({self.expr(lo)}, {self.expr(hi)})")
        return f"NewArray({', '.join(parts)})"

    def default(self, typ, new=False, low=None):
        if typ in self.types:
            return f"{self.capital(typ)}()"
        if new:
            return self.new_expr(typ)
        if typ in _NUMERIC or typ in getattr(self, "enum_names", ()):
            return "0" if typ not in _NUMERIC or typ in _WHOLE else "0.0"
        if typ in _DEFAULTS:
            return _DEFAULTS[typ]
        if typ == "variant" and low is not None and self.accumulates(low):
            return self.accumulator_start(low)
        return "None"

    def accumulates(self, low):
        """``x = x + …`` somewhere in the procedure: start it at 0 (or
        "" for text), as VBA's Empty would behave."""
        return low in self._accum

    def accumulator_start(self, low):
        return '""' if self._accum.get(low) == "text" else "0"

    def st_const(self, st):
        for name, e in st.a[0]:
            low = name.lower()
            self.scope.locals[low] = "const"
            self.emit(f"{self.var(low)} = {self.expr(e)}")

    def target_expr(self, t, is_set):
        """The left of an assignment."""
        k = t[0]
        if k == "name":
            low = t[1]
            if not self.is_var(low) and self.own_prop(low):
                return self.own_prop(low)
            if not self.is_var(low) and not is_set and \
                    low in _app_members():
                return self.capital(low) + ".Value"
            return self.name_expr(low, False)
        if k == "member":
            return self.member_expr(t, False, target=True)
        if k == "call":
            base, args = t[1], t[2]
            if base[0] == "name" and self.is_var(base[1]):
                return f"{self.name_expr(base[1], False)}[{self.args(args)}]"
            if base[0] == "name" and self.own_prop(base[1]):
                return f"{self.own_prop(base[1])}[{self.args(args)}]"
            if not is_set and self.rangeish_head(base):
                return self.call_expr(t, False) + ".Value"
            if base[0] == "member":
                obj = base[1]
                b = self.with_stack[-1] if obj is None and self.with_stack \
                    else self.expr(obj) if obj is not None else "None"
                return f"{b}.{self.capital(base[2])}[{self.args(args)}]"
            return self.call_expr(t, False) + ".Value"
        return self.expr(t)

    def st_assign(self, st):
        target, rhs, is_set = st.a[0], st.a[1], st.a[2]
        left = self.target_expr(target, is_set)
        low = self.byref_function(rhs)
        if low:
            targets = self.out_targets(low, rhs[2], self.byref_out[low])
            if any(t != "_" for t in targets):
                self.emit(f"{left}, {', '.join(targets)} = "
                          f"{self.raw_call(low, rhs[2])}" +
                          self.set_mark(rhs, is_set))
                return
        right = self.expr(rhs, value=not is_set)
        if not is_set:
            right = self.valued(rhs, right) if not right.endswith(
                ".Value") else right
            typ = None
            if target[0] == "name":
                low = target[1]
                typ = self.scope.locals.get(low) or self.module_vars.get(low)
                if self.scope.result is not None and \
                        low == self.scope.proc.name.lower():
                    typ = self.scope.proc.rtype
            if typ in _COERCE and target[0] == "name" and \
                    self.is_array(target[1]):
                typ = None          # Dim parts() As String = Split(…)
            if typ in _COERCE and self.needs_coerce(rhs, typ):
                right = f"{_COERCE[typ]}({right})"
            # "total = total + x" → "total += x"
            if target[0] == "name" and rhs[0] == "bin" and \
                    rhs[1] in ("+", "-", "*") and \
                    rhs[2] == ("name", target[1]) and \
                    right.startswith(f"{left} {rhs[1]} "):
                self.emit(f"{left} {rhs[1]}= {right[len(left) + 3:]}")
                return
        self.emit(f"{left} = {right}" + self.set_mark(rhs, is_set))

    def set_mark(self, rhs, is_set):
        """``  # Set`` after an object taken from a Variant Function:
        Python assigns both alike, From Python needs to know which."""
        if not is_set:
            return ""
        while rhs[0] == "paren":
            rhs = rhs[1]
        name = rhs[1] if rhs[0] == "name" else \
            rhs[1][1] if rhs[0] == "call" and rhs[1][0] == "name" else None
        p = self.procs.get(name) if name else None
        if p is not None and p.kind == "function" and \
                p.rtype in (None, "variant"):
            return "  # Set"
        return ""

    def needs_coerce(self, rhs, typ):
        """A value read straight from a cell, a function or InputBox
        into a typed variable: VBA converts it, so Python does too."""
        while rhs[0] == "paren":
            rhs = rhs[1]
        if typ == "date" and rhs[0] in ("bin", "un") and \
                rhs[1] in ("+", "-"):
            return True             # a Date variable keeps Date sums Dates
        if rhs[0] in ("call", "member"):
            return not (rhs[0] == "call" and rhs[1][0] == "name" and
                        self.is_var(rhs[1][1]))
        if rhs[0] == "name":
            return not self.is_var(rhs[1]) and not self.is_proc(rhs[1]) \
                and rhs[1] in _app_members()
        return typ in _WHOLE and _has_div(rhs)

    def st_call(self, st):
        target, args = st.a[0], st.a[1]
        if target[0] == "name":
            low = target[1]
            if low == "randomize":
                self.emit("Randomize()")
                return
            own = self.scope.result is not None and \
                low == self.scope.proc.name.lower()
            if self.is_var(low) and not args and not own:
                self.emit(self.var(low))
                return
            call = self.call_expr(("call", target, args), False)
            outs = self.byref_out.get(low)
            if outs:
                targets = self.out_targets(low, args, outs)
                if any(t != "_" for t in targets):
                    if self.procs[low].kind == "function":
                        targets.insert(0, "_")
                    self.emit(f"{', '.join(targets)} = {self.raw_call(low, args)}")
                    return
            self.emit(call)
            return
        if target[0] == "member":
            obj, name = target[1], target[2]
            if obj is not None and obj[0] == "name" and obj[1] == "err":
                self.scope.err_used = True
                self.emit(f"Err.{self.capital(name)}({self.args(args)})")
                return
            self.emit(self.call_expr(("call", target, args), False))
            return
        self.emit(self.call_expr(("call", target, args), False))

    def st_print(self, st):
        items = st.a[0]
        cur = []
        for kind, v in items:
            if kind == "sep":
                if v == ",":
                    cur.append(('"\\t"', True))
                continue
            text = _str_literal(v) or (v[0] == "bin" and v[1] == "&")
            cur.append((self.expr(v, value=True), text))
        if not cur:
            self.emit("print()")
            return
        if len(cur) == 1:
            c, text = cur[0]
            self.emit(f"print({c})" if text else f"print(CStr({c}))")
            return
        joined = " + ".join(c if text else f"CStr({c})" for c, text in cur)
        self.emit(f"print({joined})")

    def st_if(self, st):
        arms, other = st.a[0], st.a[1]
        for n, (cond, body) in enumerate(arms):
            kw = "if" if n == 0 else "elif"
            self.emit(f"{kw} {self.cond(cond)}:")
            self.ind += 1
            self.block(body)
            self.ind -= 1
        if other:
            self.emit("else:")
            self.ind += 1
            self.block(other)
            self.ind -= 1

    def cond(self, e):
        s = self.expr(e, value=True)
        return self.valued(e, s) if not s.endswith(".Value") else s

    def st_for(self, st):
        var, start, end, step, body = st.a
        v = self.target_expr(var, True)
        if var[0] == "name":
            self.scope.locals.setdefault(var[1], "variant")
        a, b = self.expr(start, True), self.expr(end, True)
        a, b = self.valued(start, a), self.valued(end, b)
        k = None
        if step is None:
            k = 1
        elif step[0] == "lit" and isinstance(step[1], int):
            k = step[1]
        elif step[0] == "un" and step[1] == "-" and step[2][0] == "lit" \
                and isinstance(step[2][1], int):
            k = -step[2][1]
        whole = lambda e: not (e[0] == "lit" and isinstance(e[1], float)) \
            and not _has_div(e)
        if k is not None and k != 0 and whole(start) and whole(end):
            stop = f"{b} + 1" if k > 0 else f"{b} - 1"
            stop = _simplify(stop)
            args = f"{a}, {stop}" + (f", {k}" if k != 1 else "")
            self.emit(f"for {v} in range({args}):")
        else:
            s = self.expr(step, True) if step is not None else "1"
            self.emit(f"for {v} in ForRange({a}, {b}, {s}):")
        self.loops.append("for")
        self.ind += 1
        self.block(body)
        self.ind -= 1
        self.loops.pop()

    def st_foreach(self, st):
        var, coll, body = st.a
        if var[0] == "name":
            self.scope.locals.setdefault(var[1], "variant")
        self.emit(f"for {self.target_expr(var, True)} in "
                  f"{self.expr(coll)}:")
        self.loops.append("for")
        self.ind += 1
        self.block(body)
        self.ind -= 1
        self.loops.pop()

    def st_do(self, st):
        pre, post, body = st.a
        if pre is not None:
            c = self.cond(pre[1])
            self.emit(f"while {c}:" if pre[0] == "while"
                      else f"while not ({c}):")
        else:
            self.emit("while True:")
        self.loops.append("do")
        self.ind += 1
        if post is not None:
            self.statements(body)
            c = self.cond(post[1])
            self.emit(f"if not ({c}):" if post[0] == "while"
                      else f"if {c}:")
            self.ind += 1
            self.emit("break")
            self.ind -= 1
        else:
            self.block(body)
        self.ind -= 1
        self.loops.pop()

    def st_select(self, st):
        subject, arms, other = st.a
        s = self.expr(subject, True)
        s = self.valued(subject, s) if not s.endswith(".Value") else s
        if self.is_text_var(subject) and any(
                _numeric_lit(x) for conds, _b in arms for c in conds
                for x in c[1:] if isinstance(x, tuple)):
            s = f"Val({s})"         # Case 46, 48 To 57 on a String
        if not re.fullmatch(r"[A-Za-z_]\w*", s):
            self.emit(f"_case = {s}")
            s = "_case"
        first = True
        for conds, body in arms:
            tests = []
            for c in conds:
                if c[0] == "eq":
                    tests.append(f"{s} == {self.operand(c[1])}")
                elif c[0] == "range":
                    tests.append(f"{self.operand(c[1])} <= {s} <= "
                                 f"{self.operand(c[2])}")
                else:
                    tests.append(f"{s} {_BIN.get(c[1], c[1])} "
                                 f"{self.operand(c[2])}")
            self.emit(f"{'if' if first else 'elif'} {' or '.join(tests)}:")
            first = False
            self.ind += 1
            self.block(body)
            self.ind -= 1
        if other:
            if first:
                self.block(other)
                return
            self.emit("else:")
            self.ind += 1
            self.block(other)
            self.ind -= 1

    def st_with(self, st):
        obj, body = st.a
        name = "_w" if not self.with_stack else f"_w{len(self.with_stack) + 1}"
        self.emit(f"{name} = {self.expr(obj)}")
        self.with_stack.append(name)
        self.statements(body)
        self.with_stack.pop()

    def st_exit(self, st):
        what = st.a[0]
        if what in ("for", "do"):
            if self.loops and self.loops[-1] == what:
                self.emit("break")
            elif what in self.loops:
                self.todo(f"Exit {what.title()} (leaves an outer loop)",
                          st.line)
                self.emit("break")
            else:
                self.emit("break")
            return
        if self.scope.result:
            self.emit(f"return {self.scope.ret or self.scope.result}")
        elif self.scope.returns:
            self.emit(f"return {self.scope.returns}")
        else:
            self.emit("return")

    def st_end(self, st):
        self.emit("return  # End")

    def st_redim(self, st):
        preserve, items = st.a
        for target, dims in items:
            if target[0] != "name":
                self.todo("ReDim", st.line)
                continue
            low = target[1]
            if not self.is_var(low):
                self.scope.locals[low] = "variant"
            self.scope.arrays.add(low)
            v = self.name_expr(low, False)
            parts = self.new_array(dims)[len("NewArray("):-1]
            extra = ", preserve=True" if preserve else ""
            self.emit(f"{v} = ReDim({v}, {parts}{extra})")

    def st_erase(self, st):
        for t in st.a[0]:
            if t[0] == "name" and self.is_array(t[1]):
                self.emit(f"{self.var(t[1])} = NewArray()")
            else:
                self.todo("Erase", st.line)

    # everything else stays as a TODO with its VBA line
    def _todo_st(self, st):
        self.todo(st.kind, st.line)

    st_goto = st_gosub = st_return = st_ongoto = st_resume = _todo_st
    st_file = st_raiseevent = st_unsupported = _todo_st

    def st_midassign(self, st):
        args, value = st.a[0], st.a[1]
        if not args or args[0][1] is None:
            return self._todo_st(st)
        target = self.target_expr(args[0][1], False)
        rest = ", ".join(self.expr(a, True) if a is not None else "None"
                         for _n, a in args[1:])
        self.emit(f"{target} = MidAssign({self.expr(args[0][1], True)}, "
                  f"{rest}, {self.expr(value, True)})")

    # ── procedures and modules ───────────────────────────────────────
    def proc(self, p: Proc, end_line):
        self.scope = _Scope(p)
        self._resume_inherit = False
        self._accum = _accumulators(p.body)
        self._loop_vars = {st.a[0][1] for st in _walk(p.body)
                           if st.kind == "foreach" and st.a[0][0] == "name"}
        for prm in p.params:
            self.scope.locals[prm.name.lower()] = prm.type
            if prm.is_array:
                self.scope.arrays.add(prm.name.lower())
        params = []
        for prm in p.params:
            n = self.var(prm.name.lower())
            if prm.paramarray:
                params.append("*" + n)
            elif prm.optional:
                d = self.expr(prm.default) if prm.default is not None \
                    else "None"
                params.append(f"{n}={d}")
            else:
                params.append(n)
        name = self.var(p.name.lower())
        if self.is_class:
            params.insert(0, "self")
            if p.kind in ("get", "let", "set"):
                name = f"_{p.kind}_{name}"
        self.emit(f"def {name}({', '.join(params)}):")
        self.ind += 1
        start = len(self.out)
        if p.kind == "function" or p.kind == "get":
            res = "result"
            taken = {prm.name.lower() for prm in p.params} | \
                set(_all_names(p.body))
            while res in taken:
                res = "_" + res
            self.scope.result = res
            self.emit(f"{res} = {self.default(p.rtype)}")
        elif p.kind in ("let", "set") and not self.is_class:
            self.todo(f"Property {p.kind.title()} {p.name}", p.line)
        changed = _assigned(p.body) | self._passed_on(p.body)
        outs = self.byref_out.get(p.name.lower()) \
            if p.kind in ("sub", "function") else None
        if outs:
            self.scope.returns = ", ".join(
                self.var(p.params[i].name.lower()) for i in outs)
            self.emit(f"# ByRef: returns the new "
                      f"{self.scope.returns} to the caller" +
                      (" after its result" if p.kind == "function" else ""))
            if p.kind == "function":
                self.scope.ret = f"{self.scope.result}, " \
                                 f"{self.scope.returns}"
        for prm in p.params:
            if outs:
                break
            if prm.byref and prm.name.lower() in changed and \
                    not prm.paramarray:
                self.emit(f"# ByRef {prm.name}: the new value does not "
                          f"reach the caller in Python")
        self.statements(p.body)
        self.comments_before(end_line - 1 if end_line else 10 ** 9)
        if self.scope.result:
            self.emit(f"return {self.scope.ret or self.scope.result}")
        elif self.scope.returns:
            self.emit(f"return {self.scope.returns}")
        elif all(not ln.strip() or ln.strip().startswith("#")
                 for ln in self.out[start:]):
            self.emit("pass")
        g = sorted(self.scope.globals_used)
        if g:
            names = ", ".join(self.var(x) for x in g)
            self.out.insert(start, "    " * self.ind + f"global {names}")
        self.ind -= 1

    def convert(self) -> Result:
        try:
            mod: Module = parse_module(self.source, self.name,
                                       "class" if self.is_class
                                       else "standard")
        except Exception as exc:
            msg = getattr(exc, "message", str(exc))
            line = getattr(exc, "line", 0)
            return Result(f"# Could not read the VBA (line {line}): {msg}\n",
                          1)
        self.procs = dict(mod.procs)
        if self.is_class:
            self.own_props = dict(mod.props)
        else:
            for low, kinds in mod.props.items():
                for p in kinds.values():
                    self.procs.setdefault(low, p)
        self.emit(f"# {self.name}: converted from VBA by kSheet.")
        self.emit("# Range, Cells, ActiveSheet … and VBA's functions "
                  "(Left, Format, MsgBox …)")
        self.emit("# work as in VBA while the macro runs.")
        self.types = set(mod.types)
        for typ, fields in mod.types.items():
            self.emit()
            self.emit()
            self.emit(f"class {self.capital(typ)}(Record):")
            self.ind += 1
            self.emit(f"# Type {self.cased(typ)}")
            parts = []
            for fname, fdims, ftyp, fnew in fields:
                if fdims is not None:
                    d = f"lambda: {self.new_array(fdims)}"
                elif ftyp in mod.types:
                    d = self.capital(ftyp)
                else:
                    d = self.default(ftyp, fnew)
                    if d.startswith("New(") or d.startswith("CDate("):
                        d = "lambda: " + d
                parts.append(f'"{self.cased(fname.lower())}": {d}')
            self.emit("fields = {" + ", ".join(parts) + "}")
            self.ind -= 1
        self.enum_names = set(mod.enums)
        for ename, members in mod.enums.items():
            self.emit_enum(ename, members)
        decls = [d for d in mod.decls if isinstance(d, St)]
        if self.is_class:
            return self.convert_class(mod, decls)
        if decls:
            self.emit()
        for d in decls:
            self.comments_before(d.line)
            if d.kind == "dim":
                for name, dims, typ, new in d.a[0]:
                    low = name.lower()
                    self.module_vars[low] = typ
                    if dims is not None:
                        self.module_arrays.add(low)
                        self.emit(f"{self.var(low)} = {self.new_array(dims)}")
                    else:
                        self._accum = {}
                        self.emit(f"{self.var(low)} = "
                                  f"{self.default(typ, new)}")
            elif d.kind == "const":
                for name, e in d.a[0]:
                    self.module_vars[name.lower()] = "const"
                    self.emit(f"{self.var(name.lower())} = {self.expr(e)}")
            else:
                self.todo(d.kind, d.line)
        procs = self.sorted_procs()
        self.find_byref(procs)
        ends = _end_lines(self.source)
        macros = []
        for p in procs:
            if p.lib:
                self.declare(p)
                continue
            end = next((e for e in ends if e > p.line), None)
            self.emit()
            self.emit()
            self.comments_before(p.line, upto_inclusive=False)
            self.proc(p, end)
            if p.kind == "sub" and not p.params and not p.private:
                macros.append(self.var(p.name.lower()))
        self.comments_before(10 ** 9)
        code = "\n".join(self.out).rstrip() + "\n"
        return Result(code, self.todos, macros)


def _numeric_lit(e):
    while e[0] == "paren":
        e = e[1]
    if e[0] == "un" and e[1] == "-":
        e = e[2]
    return e[0] == "lit" and isinstance(e[1], (int, float)) and \
        not isinstance(e[1], bool)


def _str_literal(e):
    while e[0] == "paren":
        e = e[1]
    return e[0] == "lit" and isinstance(e[1], str)


def _has_div(e):
    if not isinstance(e, tuple):
        return False
    if e and e[0] == "bin" and e[1] == "/":
        return True
    return any(_has_div(x) for x in e[1:] if isinstance(x, tuple))


def _simplify(s):
    """``n - 1 + 1`` → ``n``, ``5 + 1`` → ``6``."""
    m = re.fullmatch(r"(.+) - 1 \+ 1", s)
    if m:
        return m.group(1)
    m = re.fullmatch(r"(-?\d+) ([+-]) 1", s)
    if m:
        return str(int(m.group(1)) + (1 if m.group(2) == "+" else -1))
    return s


def _walk(body):
    for st in body:
        yield st
        for x in st.a:
            yield from _walk_any(x)


def _walk_any(x):
    if isinstance(x, St):
        yield from _walk([x])
    elif isinstance(x, (list, tuple)):
        for y in x:
            yield from _walk_any(y)


def _calls_in(body):
    """(target, args) of every call in *body*: Call statements and
    calls inside expressions, however deep."""
    def exprs(x):
        if isinstance(x, St):
            if x.kind == "call":
                yield x.a[0], x.a[1]
            for y in x.a:
                yield from exprs(y)
        elif isinstance(x, tuple):
            if len(x) == 3 and x[0] == "call" and isinstance(x[2], list):
                yield x[1], x[2]
            for y in x:
                yield from exprs(y)
        elif isinstance(x, list):
            for y in x:
                yield from exprs(y)
    yield from exprs(list(body))


def _names_in(e):
    if isinstance(e, tuple) and e:
        if e[0] == "name":
            yield e[1]
        for x in e[1:]:
            yield from _names_in(x)
    elif isinstance(e, list):
        for x in e:
            yield from _names_in(x)


def _all_names(body):
    for st in _walk(body):
        for x in st.a:
            if not isinstance(x, St):
                yield from _names_in(x)


def _assigned(body):
    out = set()
    for st in _walk(body):
        if st.kind == "assign" and st.a[0][0] == "name":
            out.add(st.a[0][1])
    return out


def _accumulators(body):
    """Variables assigned from themselves: {name: "text" | "number"}."""
    out = {}
    for st in _walk(body):
        if st.kind != "assign" or st.a[0][0] != "name":
            continue
        low = st.a[0][1]
        if low in set(_names_in(st.a[1])):
            text = _uses_concat(st.a[1])
            out[low] = "text" if text else out.get(low, "number")
    return out


def _uses_concat(e):
    if isinstance(e, tuple) and e:
        if e[0] == "bin" and e[1] == "&":
            return True
        return any(_uses_concat(x) for x in e[1:])
    return False


_LIB = None


def _library():
    global _LIB
    if _LIB is None:
        from . import make_interpreter
        from .excel import Host
        _LIB = make_interpreter([], Host())
    return _LIB


_APP = None


def _app_members():
    global _APP
    if _APP is None:
        from .excel import Application
        _APP = {n[2:] for n in dir(Application)
                if n.startswith(("p_", "m_"))} | {"application"}
    return _APP


def convert(source: str, module_name="Module1", kind="standard",
            procs=(), module_names=(), classes=(),
            class_methods=(), class_fields=()) -> Result:
    """VBA module *source* as Python (see the module docstring).
    *procs* names procedures of the other modules (calls, not arrays);
    *module_names* the modules (``Module2.Foo`` calls ``Foo``);
    *classes* the project's class modules and *class_methods* their
    Subs and Functions (``obj.Count`` calls a Function Count)."""
    return Converter(source, module_name, kind, procs, module_names,
                     classes, class_methods, class_fields).convert()


def convert_project(modules) -> Dict[str, Result]:
    """Every module of a project: {name: Result}.  *modules* have
    ``name``, ``code`` and ``kind``."""
    all_procs, names = [], [m.name for m in modules]
    classes = [m.name for m in modules if m.kind in ("class", "form")]
    methods, fields = [], []
    for m in modules:
        try:
            pm = parse_module(m.code, m.name, m.kind)
        except Exception:
            continue
        if m.kind in ("class", "form"):
            methods += [p.name for p in pm.procs.values()]
            fields += list(pm.props)
            for d in pm.decls:
                if isinstance(d, St) and d.kind == "dim":
                    fields += [item[0] for item in d.a[0]]
        else:
            all_procs += [p.name for p in pm.procs.values()]
    return {m.name: convert(m.code, m.name, m.kind, all_procs, names,
                            classes, methods, fields)
            for m in modules}


__all__ = ["convert", "convert_project", "Result"]
