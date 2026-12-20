"""Python → VBA, for the part of Python that VBA can say.

Functions become Subs or Functions; loops, If, while, try/except,
strings, maths and the Excel object model (``Range("A1").Value``,
``Cells(r, c)``, ``ks("A1")``, ``ks_set("B2", x)``) become VBA.  Code
converted from VBA by :mod:`to_python` goes back as it came (``Mod``,
``NewArray``, ``ForRange``, ``Err`` …).

Python with no VBA counterpart — NumPy, pandas, comprehensions,
classes, lambdas, ``with`` — is kept as a ``' TODO`` comment holding
the Python line.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize as _tokenize
from dataclasses import dataclass, field

from . import py_collections as _pc
from typing import Dict, List


class _Unsupported(Exception):
    pass


@dataclass
class Result:
    code: str
    todos: int = 0
    #: class modules made from Python classes: {name: VBA code}
    classes: Dict[str, str] = field(default_factory=dict)


# Python's functions → VBA
_FUNCS = {
    "len": "Len", "str": "CStr", "float": "CDbl", "abs": "Abs",
    "round": "Round", "chr": "Chr", "ord": "Asc", "bool": "CBool",
    "input": "InputBox",
}
_MATH = {"sqrt": "Sqr", "exp": "Exp", "log": "Log", "sin": "Sin",
         "cos": "Cos", "tan": "Tan", "atan": "Atn", "floor": "Int",
         "fabs": "Abs"}
_STR_METHODS = {"upper": "UCase", "lower": "LCase", "strip": "Trim",
                "lstrip": "LTrim", "rstrip": "RTrim"}
_OBJECT_HEADS = {"range", "cells", "activecell", "selection", "activesheet",
                 "worksheets", "sheets", "activeworkbook", "thisworkbook",
                 "workbooks", "rows", "columns", "application",
                 "createobject", "new", "intersect", "union", "getobject"}
_OBJECT_TAILS = {"range", "cells", "offset", "resize", "currentregion",
                 "usedrange", "end", "entirerow", "entirecolumn", "rows",
                 "columns", "font", "interior", "borders", "worksheets",
                 "sheets", "activesheet", "add", "find", "findnext",
                 "mergearea", "parent", "listobjects", "item",
                 "databodyrange"}
_KEEP = {"Mod", "IntDiv", "Like"}

_VBA_WORDS = set("""and as boolean byref byte byval call case const currency
date declare dim do double each else elseif empty end enum erase error exit
false for function get global gosub goto if in integer is let like long loop
me mod new next not nothing null object on option optional or paramarray
preserve private property public redim rem resume select set single static
step stop string sub then to true type until variant wend while with xor
debug""".split())


_VBA_FUNC_WORDS = {"String", "Date", "Error", "Debug"}


def vname(n):
    """A Python name as a VBA identifier."""
    if n.startswith("_"):
        n = n.lstrip("_") + "_"
        if n == "_":
            n = "x_"
    if n.lower() in _VBA_WORDS:
        n += "_"
    return n


def _vba_str(s):
    s = s.replace('"', '""')
    parts = re.split(r"(\r\n|\n|\t|\r)", s)
    out = []
    for p in parts:
        if p == "\r\n":
            out.append("vbCrLf")
        elif p == "\n":
            out.append("vbLf")
        elif p == "\t":
            out.append("vbTab")
        elif p == "\r":
            out.append("vbCr")
        elif p:
            out.append(f'"{p}"')
    return " & ".join(out) if out else '""'


#: the converters' own header lines, not carried across again
_HEADER = re.compile(r"converted from (VBA|Python) by kSheet|^Range, Cells, "
                     r"ActiveSheet|^work as in VBA while the macro runs")


def _comments(source):
    out = {}
    try:
        for tok in _tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == _tokenize.COMMENT:
                text = tok.string[1:].strip()
                if not _HEADER.search(text):
                    out[tok.start[0]] = text
    except (_tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return out


def _fmt_spec(spec):
    """A format spec (``.2f``, ``,.0f``, ``.1%``) as a VBA Format code."""
    m = re.fullmatch(r"(,)?\.(\d+)([f%])", spec)
    if m:
        dec = int(m.group(2))
        body = ("#,##0" if m.group(1) else "0") + \
            ("." + "0" * dec if dec else "")
        return body + ("%" if m.group(3) == "%" else "")
    if spec == ",":
        return "#,##0"
    if spec in ("d", ""):
        return None
    raise _Unsupported(spec)


class Converter:
    def __init__(self, source, module_name="Module1"):
        self.source = source
        self.lines = source.split("\n")
        self.name = module_name
        self.out: List[str] = []
        self.ind = 0
        self.todos = 0
        self.comments = _comments(source)
        self.loops: List[str] = []
        self.label_n = 0
        self.resume_on = False      # inside On Error Resume Next
        self.in_quiet = False       # converting a statement it guards
        self.objects = set()
        self.func = None
        self.module_vars = set()
        self.functions = {}
        self.byref = {}          # converted ByRef Subs: name → param indexes
        self.byref_funcs = {}    # Functions returning (result, *ByRef params)
        self.set_marker = False  # "# Set" after the statement's line
        self.dicts = set()       # names holding a dict (Scripting.Dictionary)
        self.appended = set()    # lists grown with .append
        self.result_var = False
        self.result_name = "result"
        self.func_byref = False
        self.func_rtype = None      # a Function returning a Type
        self.optional = set()       # parameters with "= None"
        self.func_kind = None
        self.current_body = None
        self.conts = []
        self.locals, self.arrays, self.whole = set(), set(), set()
        self.typed, self.types = {}, set()
        self.lists = set()
        self.classes = set()        # the module's classes (New Cls)
        self.class_modules = {}
        self.in_class = False       # converting a class module's code
        self.method = None          # (kind, VBA name) of a class member
        self.obj_funcs = set()      # functions / Properties giving objects
        self.fields_obj = set()     # a class's fields holding objects

    # ── output ───────────────────────────────────────────────────────
    def emit(self, text=""):
        self.out.append(("    " * self.ind + text) if text else "")

    def emit_label(self, label):
        self.out.append(f"{label}:")

    def todo(self, node):
        self.todos += 1
        a = getattr(node, "lineno", None)
        b = getattr(node, "end_lineno", a)
        if a is None:
            self.emit("' TODO (not converted)")
            return
        for ln in self.lines[a - 1:b]:
            self.emit(f"' TODO (not converted): {ln.strip()}")
        for k in list(self.comments):
            if a <= k <= b:
                self.comments.pop(k)

    def comments_before(self, line):
        for k in sorted(k for k in self.comments if k <= line):
            text = self.comments.pop(k)
            self.emit(f"' {text}" if text else "'")

    # ── expressions ──────────────────────────────────────────────────
    def is_text(self, e):
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            return True
        if isinstance(e, ast.JoinedStr):
            return True
        if isinstance(e, ast.Call):
            f = e.func
            n = f.id if isinstance(f, ast.Name) else \
                f.attr if isinstance(f, ast.Attribute) else ""
            return n in ("str", "CStr", "Format", "Left", "Right", "Mid",
                         "UCase", "LCase", "Trim", "upper", "lower",
                         "strip", "Replace", "replace", "Join", "join",
                         "Chr", "chr", "Space", "String", "StrReverse")
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            return self.is_text(e.left) or self.is_text(e.right)
        return False

    def expr(self, e, prec=0):
        m = getattr(self, "e_" + type(e).__name__, None)
        if m is None:
            raise _Unsupported(type(e).__name__)
        return m(e)

    def paren(self, e):
        s = self.expr(e)
        if isinstance(e, (ast.BinOp, ast.BoolOp, ast.Compare, ast.UnaryOp,
                          ast.IfExp)):
            return f"({s})"
        return s

    def e_Constant(self, e):
        v = e.value
        if v is None:
            return "Empty"
        if v is True:
            return "True"
        if v is False:
            return "False"
        if isinstance(v, str):
            return _vba_str(v)
        if isinstance(v, (int, float)):
            return repr(v)
        raise _Unsupported("constant")

    def e_Name(self, e):
        if e.id == "self" and self.in_class:
            return "Me"
        if e.id == "Null":
            return "Null"
        if e.id == "Empty":
            return "Empty"
        if e.id == "Missing":
            return ""
        if e.id == self.result_name and self.func is not None and \
                self.result_var:
            return self.func
        return vname(e.id)

    def e_Attribute(self, e):
        if self.in_class and isinstance(e.value, ast.Name) and \
                e.value.id == "self":
            return vname(e.attr)            # a member, by its own name
        if isinstance(e.value, ast.Name) and e.value.id == "math":
            if e.attr == "pi":
                return "WorksheetFunction.Pi()"
            if e.attr == "e":
                return "Exp(1)"
            raise _Unsupported("math." + e.attr)
        if isinstance(e.value, ast.Name) and e.value.id in (
                "np", "numpy", "pd", "pandas", "plt", "scipy"):
            raise _Unsupported(e.value.id)
        return f"{self.expr(e.value)}.{e.attr}"

    def e_Subscript(self, e):
        call = _walrus_call(e)
        if call is not None:                # (_t := f(s, i), i := _t[1])[0][0]
            return self.expr(call)
        base = self.expr(e.value)
        sl = e.slice
        if isinstance(sl, ast.Slice):
            return self.slice(base, sl)
        if isinstance(sl, ast.Tuple):
            idx = ", ".join(self.expr(x) for x in sl.elts)
        else:
            if isinstance(sl, ast.UnaryOp) and isinstance(sl.op, ast.USub):
                raise _Unsupported("negative index")
            idx = self.expr(sl)
        return f"{base}({idx})"

    def slice(self, base, sl):
        if sl.step is not None:
            raise _Unsupported("slice step")
        lo, hi = sl.lower, sl.upper
        neg = lambda x: isinstance(x, ast.UnaryOp) and \
            isinstance(x.op, ast.USub)
        if lo is None and hi is not None and not neg(hi):
            return f"Left({base}, {self.expr(hi)})"
        if hi is None and lo is not None and neg(lo):
            return f"Right({base}, {self.expr(lo.operand)})"
        if hi is None and lo is not None:
            return f"Mid({base}, {self.expr(lo)} + 1)"
        if lo is not None and hi is not None and not neg(lo) and \
                not neg(hi):
            return f"Mid({base}, {self.expr(lo)} + 1, " \
                   f"{self.expr(hi)} - {self.paren(lo)})"
        raise _Unsupported("slice")

    def e_BinOp(self, e):
        op = type(e.op).__name__
        # each side converted once: a long "a + b + c …" chain would
        # otherwise cost 2**n
        if op == "Add" and (self.is_text(e.left) or self.is_text(e.right)):
            return f"{self.concat_part(e.left)} & " \
                   f"{self.concat_part(e.right)}"
        a, b = self.paren(e.left), self.paren(e.right)
        if op == "Add":
            return f"{a} + {b}"
        sym = {"Sub": "-", "Mult": "*", "Div": "/", "Pow": "^",
               "FloorDiv": "\\", "Mod": "Mod", "BitAnd": "And",
               "BitOr": "Or", "BitXor": "Xor"}.get(op)
        if sym is None:
            raise _Unsupported(op)
        return f"{a} {sym} {b}"

    def concat_part(self, e):
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and \
                e.func.id in ("CStr", "str") and len(e.args) == 1:
            return self.paren(e.args[0])
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add) and \
                (self.is_text(e.left) or self.is_text(e.right)):
            return self.expr(e)
        return self.paren(e)

    def e_BoolOp(self, e):
        sym = " And " if isinstance(e.op, ast.And) else " Or "
        return sym.join(self.paren(v) for v in e.values)

    def e_UnaryOp(self, e):
        if isinstance(e.op, ast.Not):
            return f"Not {self.paren(e.operand)}"
        if isinstance(e.op, ast.USub):
            return f"-{self.paren(e.operand)}"
        if isinstance(e.op, ast.UAdd):
            return self.paren(e.operand)
        raise _Unsupported("unary")

    def e_Compare(self, e):
        parts = []
        left = e.left
        for op, right in zip(e.ops, e.comparators):
            parts.append(self.compare(left, op, right))
            left = right
        return " And ".join(parts) if len(parts) == 1 else \
            " And ".join(f"({p})" for p in parts)

    def compare(self, a, op, b):
        name = type(op).__name__
        if name in ("Is", "IsNot"):
            none = isinstance(b, ast.Constant) and b.value is None
            if none:
                s = self.expr(a)
                obj = self.is_object(a)
                test = f"{s} Is Nothing" if obj else f"IsEmpty({s})"
                if isinstance(a, ast.Name) and a.id in self.optional:
                    test = f"IsMissing({s})"    # an Optional not given
                return test if name == "Is" else f"Not {test}"
            s = f"{self.expr(a)} Is {self.expr(b)}"
            return s if name == "Is" else f"Not {s}"
        if name in ("In", "NotIn"):
            got = _pc.contains(self, a, b, name == "NotIn")
            if got is not None:
                return got
            if isinstance(b, (ast.Tuple, ast.List, ast.Set)):
                x = self.paren(a)
                s = " Or ".join(f"{x} = {self.paren(v)}" for v in b.elts)
                return f"({s})" if name == "In" else f"Not ({s})"
            if self.is_text(b) or self.is_text(a):
                s = f"InStr({self.expr(b)}, {self.expr(a)}) > 0"
                return s if name == "In" else f"Not ({s})"
            raise _Unsupported("in")
        sym = {"Eq": "=", "NotEq": "<>", "Lt": "<", "LtE": "<=", "Gt": ">",
               "GtE": ">="}[name]
        return f"{self.paren(a)} {sym} {self.paren(b)}"

    def is_list(self, e):
        if isinstance(e, (ast.List, ast.Tuple)):
            return True
        if isinstance(e, ast.Name):
            return e.id in self.lists or e.id in self.arrays or \
                e.id in self.appended
        if isinstance(e, ast.Call):
            f = e.func
            n = f.id if isinstance(f, ast.Name) else \
                f.attr if isinstance(f, ast.Attribute) else ""
            return n in ("split", "Split", "Array", "NewArray")
        return False

    def is_object(self, e):
        if isinstance(e, ast.Name):
            return e.id in self.objects
        if isinstance(e, ast.Call):
            return self.is_object(e.func) or self.obj_value(e)
        if isinstance(e, ast.Attribute):
            if self.in_class and isinstance(e.value, ast.Name) and \
                    e.value.id == "self":
                return e.attr in self.fields_obj
            return e.attr.lower() in _OBJECT_TAILS or \
                e.attr in self.obj_funcs
        return False

    def obj_value(self, e):
        """Is *e* an Excel object (assigned with Set)?"""
        if isinstance(e, ast.Call):
            f = e.func
            if isinstance(f, ast.Name):
                if f.id == "New" or f.id in self.classes or \
                        f.id in self.obj_funcs:
                    return True
                if f.id in ("range", "sorted", "list"):     # Python's own
                    return False
                return f.id.lower() in _OBJECT_HEADS and \
                    f.id.lower() not in ("application",)
            if isinstance(f, ast.Attribute):
                if isinstance(f.value, ast.Name) and f.value.id == "self" \
                        and self.in_class:
                    return f.attr in self.obj_funcs     # its own method
                return f.attr.lower() in _OBJECT_TAILS or \
                    f.attr in self.obj_funcs
            return False
        if isinstance(e, ast.Attribute):
            if self.in_class and isinstance(e.value, ast.Name) and \
                    e.value.id == "self":
                return e.attr in self.fields_obj
            return e.attr.lower() in _OBJECT_TAILS or \
                e.attr in self.obj_funcs
        if isinstance(e, ast.Name):
            if e.id == "self" and self.in_class:
                return True
            return e.id in self.objects or e.id.lower() in (
                "activecell", "selection", "activesheet", "activeworkbook",
                "thisworkbook")
        return False

    def e_IfExp(self, e):
        return f"IIf({self.expr(e.test)}, {self.expr(e.body)}, " \
               f"{self.expr(e.orelse)})"

    def e_List(self, e):
        return "Array(" + ", ".join(self.expr(x) for x in e.elts) + ")"

    e_Tuple = e_List

    def e_JoinedStr(self, e):
        parts = []
        for v in e.values:
            if isinstance(v, ast.Constant):
                parts.append(_vba_str(v.value))
            else:
                x = self.expr(v.value)
                spec = None
                if v.format_spec is not None:
                    spec = "".join(c.value for c in v.format_spec.values
                                   if isinstance(c, ast.Constant))
                    spec = _fmt_spec(spec)
                parts.append(f'Format({x}, "{spec}")' if spec else
                             self.paren(v.value))
        return " & ".join(parts) if parts else '""'

    def args(self, args, keywords=()):
        parts = [self.expr(a) for a in args]
        for k in keywords:
            if k.arg is None:
                raise _Unsupported("**kwargs")
            parts.append(f"{k.arg}:={self.expr(k.value)}")
        return parts

    def e_Call(self, e):
        f = e.func
        args = e.args
        if isinstance(f, ast.Name):
            n = f.id
            if n == "ks" and len(args) == 1:
                return f"Range({self.expr(args[0])}).Value"
            if n in _KEEP and len(args) == 2:
                sym = {"Mod": "Mod", "IntDiv": "\\", "Like": "Like"}[n]
                return f"({self.paren(args[0])} {sym} {self.paren(args[1])})"
            if n == "New" and len(args) == 1 and \
                    isinstance(args[0], ast.Constant):
                return f"New {args[0].value}"
            if n == "len" and len(args) == 1 and \
                    _pc.length(self, args[0]) is not None:
                return _pc.length(self, args[0])
            if n == "len" and len(args) == 1 and self.is_list(args[0]):
                x = self.expr(args[0])
                return f"(UBound({x}) - LBound({x}) + 1)"
            if n == "int" and len(args) == 1:
                return f"Fix({self.expr(args[0])})"
            if n in ("min", "max", "sum") and args:
                fn = {"min": "Min", "max": "Max", "sum": "Sum"}[n]
                return f"WorksheetFunction.{fn}(" + \
                    ", ".join(self.args(args)) + ")"
            if n == "isinstance" and len(args) == 2 and \
                    isinstance(args[1], ast.Name):
                return f"(TypeOf {self.paren(args[0])} Is {args[1].id})"
            if n == "isinstance":
                raise _Unsupported("isinstance")
            if n == "Read" and len(args) == 1:
                return self.expr(args[0])       # obj.Name, either way
            if n in self.classes and not args:
                return f"New {n}"
            if n in _FUNCS:
                return f"{_FUNCS[n]}(" + ", ".join(self.args(args)) + ")"
            if n in ("print", "range", "list", "dict", "set", "sorted",
                     "enumerate", "zip", "map", "filter", "open", "type",
                     "getattr", "setattr", "iter", "next", "eval", "exec"):
                raise _Unsupported(n)
            # String(n, c), Date(), Error(n): VBA's functions keep their
            # names (a variable with a VBA word's name gets "_")
            name = n if n in _VBA_FUNC_WORDS and n not in self.functions \
                else vname(n)
            return f"{name}(" + \
                ", ".join(self.args(args, e.keywords)) + ")"
        if isinstance(f, ast.Attribute):
            owner = f.value
            if isinstance(owner, ast.Name) and owner.id == "math" and \
                    f.attr in _MATH:
                return f"{_MATH[f.attr]}(" + \
                    ", ".join(self.args(args)) + ")"
            if isinstance(owner, ast.Name) and owner.id == "math" and \
                    f.attr == "ceil" and len(args) == 1:
                return f"-Int(-{self.paren(args[0])})"
            if f.attr in _STR_METHODS and not args:
                return f"{_STR_METHODS[f.attr]}({self.expr(owner)})"
            if f.attr == "replace" and len(args) == 2 and \
                    not self.is_object(owner):
                a, b = self.args(args)
                return f"Replace({self.expr(owner)}, {a}, {b})"
            if f.attr == "split" and len(args) <= 1 and \
                    not self.is_object(owner):
                sep = self.expr(args[0]) if args else '" "'
                return f"Split({self.expr(owner)}, {sep})"
            if f.attr == "join" and len(args) == 1 and \
                    (isinstance(owner, ast.Constant) or self.is_text(owner)):
                return f"Join({self.expr(args[0])}, {self.expr(owner)})"
            if f.attr in ("startswith", "endswith") and len(args) == 1:
                s, x = self.expr(owner), self.expr(args[0])
                side = "Left" if f.attr == "startswith" else "Right"
                return f"{side}({s}, Len({x})) = {x}"
            if f.attr == "find" and len(args) == 1:
                return f"(InStr({self.expr(owner)}, " \
                       f"{self.expr(args[0])}) - 1)"
            got = _pc.call(self, owner, f.attr, args)
            if got is not None:
                return got
            if f.attr in ("append", "extend", "pop", "items", "keys",
                          "values", "get", "format") and \
                    not self.is_object(owner):
                raise _Unsupported(f.attr)
            base = self.expr(f)
            parts = self.args(args, e.keywords)
            return f"{base}(" + ", ".join(parts) + ")" if parts else base
        raise _Unsupported("call")

    # ── statements ───────────────────────────────────────────────────
    def body(self, stmts):
        n = len(self.out)
        for st in stmts:
            self.statement(st)
        return len(self.out) > n

    def statement(self, st):
        self.set_marker = self.comments.get(st.lineno) == "Set" and \
            isinstance(st, ast.Assign)
        if self.set_marker:
            self.comments.pop(st.lineno)
        self.comments_before(st.lineno)
        if self.resume_on and not self.in_quiet and not _quiet_try(st) and \
                not _holds_quiet(st) and \
                not isinstance(st, (ast.Pass, ast.Global)):
            # a statement whose errors must stop the macro again
            self.emit("On Error GoTo 0")
            self.resume_on = False
        m = getattr(self, "s_" + type(st).__name__, None)
        if m is None:
            self.todo(st)
            return
        mark = len(self.out)
        ind = self.ind
        try:
            m(st)
        except _Unsupported:
            del self.out[mark:]
            self.ind = ind
            self.todo(st)

    def s_Pass(self, st):
        pass

    def s_Global(self, st):
        pass

    s_Nonlocal = s_Global

    def s_Import(self, st):
        names = ", ".join(a.name for a in st.names)
        self.emit(f"' (Python import of {names}: nothing to do in VBA)")

    s_ImportFrom = s_Import

    def s_Expr(self, st):
        v = st.value
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            for ln in v.value.strip().split("\n"):
                self.emit(f"' {ln.strip()}")
            return
        if not isinstance(v, ast.Call):
            raise _Unsupported("expression")
        f = v.func
        if isinstance(f, ast.Name) and f.id == "print":
            self.print_(v)
            return
        if isinstance(f, ast.Name) and f.id == "ks_set" and \
                len(v.args) == 2:
            ref, val = self.expr(v.args[0]), v.args[1]
            if self.is_list(val):
                x = self.expr(val)
                n = (str(len(val.elts)) if isinstance(val, (ast.List,
                                                             ast.Tuple))
                     else f"UBound({x}) - LBound({x}) + 1")
                self.emit(f"Range({ref}).Resize({n}, 1).Value = "
                          f"Application.Transpose({x})")
            else:
                self.emit(f"Range({ref}).Value = {self.expr(val)}")
            return
        if isinstance(f, ast.Name) and f.id == "Randomize":
            self.emit("Randomize")
            return
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
                and f.value.id == "Err":
            if f.attr == "Set":
                return
            parts = self.args(v.args, v.keywords)
            self.emit(f"Err.{f.attr}" + (" " + ", ".join(parts)
                                         if parts else ""))
            return
        if isinstance(f, ast.Attribute) and f.attr == "append" and \
                not self.is_object(f.value) and \
                _pc.append(self, f.value, v.args):
            return
        if isinstance(f, ast.Attribute) and f.attr in (
                "append", "extend", "pop", "sort", "update") and \
                not self.is_object(f.value):
            raise _Unsupported(f.attr)
        target = self.expr(f) if not isinstance(f, ast.Name) \
            else vname(f.id)
        if isinstance(f, ast.Name) and f.id in _FUNCS:
            target = _FUNCS[f.id]
        parts = self.args(v.args, v.keywords)
        while parts and parts[-1] == "":
            parts.pop()
        self.emit(target + (" " + ", ".join(parts) if parts else ""))

    def print_(self, call):
        if call.keywords:
            raise _Unsupported("print keywords")
        items = [self.expr(a) for a in call.args]
        self.emit("Debug.Print " + ' & " " & '.join(items) if items
                  else "Debug.Print")

    def s_Assign(self, st):
        if len(st.targets) != 1:
            raise _Unsupported("chained assignment")
        t = st.targets[0]
        v = st.value
        if isinstance(t, ast.Tuple):
            self.tuple_assign(t, v)
            return
        if isinstance(t, ast.Name) and isinstance(v, ast.Call) and \
                isinstance(v.func, ast.Name) and v.func.id == "ErrFrom":
            return
        if isinstance(t, ast.Name) and isinstance(v, ast.Call) and \
                isinstance(v.func, ast.Name) and v.func.id in (
                    "NewArray", "ReDim"):
            self.redim(t.id, v)
            return
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in self.byref_funcs and isinstance(t, ast.Name) \
                and t.id == "_":
            parts = self.args(v.args, v.keywords)
            self.emit(f"{v.func.id} " + ", ".join(parts))
            return
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in self.byref and isinstance(t, ast.Name):
            parts = self.args(v.args, v.keywords)
            self.emit(f"{v.func.id} " + ", ".join(parts))
            return
        if isinstance(t, ast.Name) and isinstance(v, ast.Call) and \
                isinstance(v.func, ast.Name) and v.func.id in self.types \
                and not v.args:
            if t.id == self.result_name and self.result_var:
                self.func_rtype = v.func.id     # Function f() As Pt
            else:
                self.typed[t.id] = v.func.id     # Dim p As Pt
            return
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id == "MidAssign" and len(v.args) in (3, 4):
            a = self.args(v.args)
            mid = ", ".join([self.target(t)] + a[1:-1])
            self.emit(f"Mid({mid}) = {a[-1]}")
            return
        if isinstance(v, ast.Constant) and v.value is None and (
                (isinstance(t, ast.Name) and t.id in self.objects) or
                (isinstance(t, ast.Attribute) and self.is_object(t))):
            self.emit(f"Set {self.target(t)} = Nothing")
            return
        if _pc.assign(self, t, v):
            return
        left = self.target(t)
        right = self.expr(v)
        if self.set_marker or self.obj_value(v) or (
                isinstance(t, ast.Attribute) and
                                 self.is_object(t) and not (
                                     isinstance(v, ast.Constant))):
            if isinstance(t, ast.Name):
                self.objects.add(t.id)
            self.emit(f"Set {left} = {right}")
        else:
            self.emit(f"{left} = {right}")

    def tuple_assign(self, t, v):
        """``a, b = b, a`` (a swap) or ``x, y = Sub(x, y)`` (ByRef)."""
        names = [self.target(x) for x in t.elts]
        if isinstance(v, ast.Tuple) and len(v.elts) == len(names):
            tmp = [f"tmp{i + 1}_" for i in range(len(names))]
            for n, e in zip(tmp, v.elts):
                self.locals.add(n)
                self.emit(f"{n} = {self.expr(e)}")
            for n, tname in zip(names, tmp):
                self.emit(f"{n} = {tname}")
            return
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in self.byref:
            parts = self.args(v.args, v.keywords)
            self.emit(f"{v.func.id} " + ", ".join(parts) if parts
                      else v.func.id)
            return
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in self.byref_funcs:
            # a Function with ByRef parameters: the call changes them
            first = t.elts[0]
            if isinstance(first, ast.Name) and first.id == "_":
                parts = self.args(v.args, v.keywords)
                self.emit(f"{v.func.id} " + ", ".join(parts))
                return
            self.s_Assign(ast.Assign(targets=[first], value=v,
                                     lineno=t.lineno))
            return
        raise _Unsupported("tuple assignment")

    def target(self, t):
        if isinstance(t, ast.Name):
            if self.func is not None and t.id == self.result_name and \
                    self.result_var:
                return self.func
            return vname(t.id)
        if isinstance(t, (ast.Attribute, ast.Subscript)):
            return self.expr(t)
        raise _Unsupported("target")

    def redim(self, name, call):
        if call.func.id == "ReDim":
            bounds = call.args[1:]
            preserve = any(k.arg == "preserve" and
                           isinstance(k.value, ast.Constant) and k.value.value
                           for k in call.keywords)
        else:
            bounds = call.args
            preserve = False
        if not bounds:
            self.emit(f"Erase {name}")
            return
        dims = []
        for b in bounds:
            if isinstance(b, ast.Tuple) and len(b.elts) == 2:
                dims.append(f"{self.expr(b.elts[0])} To {self.expr(b.elts[1])}")
            else:
                dims.append(self.expr(b))
        self.arrays.add(name)
        self.emit(f"ReDim {'Preserve ' if preserve else ''}{name}"
                  f"({', '.join(dims)})")

    def s_AugAssign(self, st):
        t = self.target(st.target)
        if isinstance(st.op, ast.Add) and self.is_text(st.value):
            self.emit(f"{t} = {t} & {self.concat_part(st.value)}")
            return
        sym = {"Add": "+", "Sub": "-", "Mult": "*", "Div": "/",
               "Pow": "^", "FloorDiv": "\\", "Mod": "Mod"}.get(
            type(st.op).__name__)
        if sym is None:
            raise _Unsupported("augassign")
        self.emit(f"{t} = {t} {sym} {self.paren(st.value)}")

    def s_AnnAssign(self, st):
        if st.value is None:
            return
        self.s_Assign(ast.Assign(targets=[st.target], value=st.value,
                                 lineno=st.lineno))

    def s_If(self, st):
        self.emit(f"If {self.expr(st.test)} Then")
        self.block(st.body)
        orelse = st.orelse
        while len(orelse) == 1 and isinstance(orelse[0], ast.If):
            self.comments_before(orelse[0].lineno)
            self.emit(f"ElseIf {self.expr(orelse[0].test)} Then")
            self.block(orelse[0].body)
            orelse = orelse[0].orelse
        if orelse:
            self.emit("Else")
            self.block(orelse)
        self.emit("End If")

    def block(self, stmts):
        self.ind += 1
        start = self.resume_on
        self.body(stmts)
        if self.resume_on != start:     # leave as it came in (loops, Else)
            self.emit("On Error Resume Next" if start else "On Error GoTo 0")
            self.resume_on = start
        self.ind -= 1

    def s_Delete(self, st):
        if not _pc.delete(self, st):
            raise _Unsupported("del")

    def s_For(self, st):
        if st.orelse:
            raise _Unsupported("for-else")
        if _pc.for_loop(self, st):
            return
        if not isinstance(st.target, ast.Name):
            raise _Unsupported("for target")
        var = st.target.id
        it = st.iter
        cont = self.continue_label(st.body)
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and \
                it.func.id in ("range", "ForRange"):
            a = it.args
            if it.func.id == "ForRange":
                start, stop = self.expr(a[0]), self.expr(a[1])
                step = self.expr(a[2]) if len(a) > 2 else None
            else:
                if len(a) == 1:
                    start, stop_e, step_e = "0", a[0], None
                else:
                    start, stop_e = self.expr(a[0]), a[1]
                    step_e = a[2] if len(a) > 2 else None
                neg = step_e is not None and isinstance(
                    step_e, ast.UnaryOp) and isinstance(step_e.op, ast.USub)
                if step_e is not None and not (
                        isinstance(step_e, ast.Constant) or neg):
                    raise _Unsupported("range step")
                stop = _adjust(self.expr(stop_e), +1 if neg else -1)
                step = self.expr(step_e) if step_e is not None else None
            if it.func.id == "range":
                self.whole.add(var)
            var = vname(var)
            self.emit(f"For {var} = {start} To {stop}" +
                      (f" Step {step}" if step and step != "1" else ""))
            self.loops.append("For")
            self.block(st.body)
            self.loops.pop()
            if cont:
                self.emit_label(cont)
            self.emit(f"Next {var}")
            return
        var = vname(var)
        self.emit(f"For Each {var} In {self.expr(it)}")
        self.loops.append("For")
        self.block(st.body)
        self.loops.pop()
        if cont:
            self.emit_label(cont)
        self.emit(f"Next {var}")

    def continue_label(self, body):
        for node in body:
            for sub in ast.walk(node):
                if isinstance(sub, (ast.For, ast.While)):
                    break
                if isinstance(sub, ast.Continue):
                    self.label_n += 1
                    lab = f"Continue{self.label_n}"
                    self.conts.append(lab)
                    return lab
        self.conts.append(None)
        return None

    def s_While(self, st):
        if st.orelse:
            raise _Unsupported("while-else")
        cont = self.continue_label(st.body)
        test = st.test
        if isinstance(test, ast.Constant) and test.value is True:
            self.emit("Do")
        elif isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            self.emit(f"Do Until {self.expr(test.operand)}")
        else:
            self.emit(f"Do While {self.expr(test)}")
        self.loops.append("Do")
        self.block(st.body)
        self.loops.pop()
        if cont:
            self.emit_label(cont)
        self.emit("Loop")

    def s_Break(self, st):
        if not self.loops:
            raise _Unsupported("break")
        self.emit(f"Exit {self.loops[-1]}")

    def s_Continue(self, st):
        lab = next((c for c in reversed(self.conts) if c), None)
        if lab is None:
            raise _Unsupported("continue")
        self.emit(f"GoTo {lab}")

    def s_Return(self, st):
        last = self.current_body and st is self.current_body[-1]
        if self.func_byref and isinstance(st.value, ast.Tuple):
            st = ast.Return(value=st.value.elts[0], lineno=st.lineno)
        if st.value is not None and self.func_kind in ("Function",
                                                       "Property"):
            v = st.value
            if not (isinstance(v, ast.Name) and v.id == self.result_name and
                    self.result_var):
                val = self.expr(v)
                self.emit(f"Set {self.func} = {val}" if self.obj_value(v)
                          else f"{self.func} = {val}")
        if not last:
            self.emit(f"Exit {self.func_kind}")

    def s_Try(self, st):
        handlers = st.handlers
        if st.finalbody or len(handlers) != 1:
            raise _Unsupported("try")
        h = handlers[0]
        hbody = h.body
        quiet = len(hbody) == 1 and _is_err_set(hbody[0])
        if quiet:
            # converted "On Error Resume Next": one stretch for the
            # statements guarded one after another (On Error GoTo 0
            # would clear Err between them)
            if not self.resume_on:
                self.emit("On Error Resume Next")
                self.resume_on = True
            prev, self.in_quiet = self.in_quiet, True
            try:
                self.body(st.body)
            finally:
                self.in_quiet = prev
            if st.orelse:
                self.body(st.orelse)
            return
        self.label_n += 1
        n = self.label_n
        self.emit(f"On Error GoTo Handler{n}")
        self.body(st.body)
        self.emit("On Error GoTo 0")
        if st.orelse:
            self.body([s for s in st.orelse])
        self.emit(f"GoTo Done{n}")
        self.emit_label(f"Handler{n}")
        rest = [s for s in hbody if not _is_err_set(s)]
        if rest and _ends_here(rest[-1]):
            # the handler raises or leaves: VBA's own shape, and Err
            # still holds the error it reads (Resume would clear it)
            self.body(rest)
            self.emit_label(f"Done{n}")
            return
        self.emit(f"Resume Caught{n}")
        self.emit_label(f"Caught{n}")
        self.emit("On Error GoTo 0")
        self.body(rest)
        self.emit_label(f"Done{n}")

    def s_ClassDef(self, st):
        bases = [b.id for b in st.bases if isinstance(b, ast.Name)]
        if bases != ["Record"]:
            raise _Unsupported("class")
        # a converted Type
        fields = None
        for s in st.body:
            if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) \
                    and s.targets[0].id == "fields" and \
                    isinstance(s.value, ast.Dict):
                fields = s.value
        if fields is None:
            raise _Unsupported("class")
        for k in list(self.comments):
            if st.lineno <= k <= (st.end_lineno or st.lineno):
                self.comments.pop(k)
        self.types.add(st.name)
        self.type_lines.append(f"Public Type {st.name}")
        for k, v in zip(fields.keys, fields.values):
            typ = "Variant"
            if isinstance(v, ast.Constant):
                typ = {int: "Long", float: "Double", str: "String",
                       bool: "Boolean"}.get(type(v.value), "Variant")
            elif isinstance(v, ast.Name) and v.id in self.types:
                typ = v.id
            self.type_lines.append(f"    {k.value} As {typ}")
        self.type_lines.append("End Type")

    def declare(self, node):
        """``f = Declared("kernel32", "GetTickCount")``: the Declare
        statement To Python kept in the comment above, else a TODO."""
        name = node.targets[0].id
        lib, entry = (a.value for a in node.value.args[:2])
        kept = self.comments.get(node.lineno - 1, "")
        if kept.startswith("VBA: ") and "declare" in kept.lower():
            self.comments.pop(node.lineno - 1)
            # the "# Declare … in …: kSheet answers …" note above it
            for k in (node.lineno - 2, node.lineno - 3):
                if self.comments.get(k, "").startswith("Declare "):
                    self.comments.pop(k)
            return [kept[5:]]
        self.todos += 1
        alias = f' Alias "{entry}"' if entry != name else ""
        return [f"' TODO: give {name} its parameters and type",
                f'Private Declare PtrSafe Function {vname(name)} Lib '
                f'"{lib}"{alias} () As LongPtr']

    # ── functions and the module ─────────────────────────────────────
    def function(self, fn):
        self.resume_on = False
        returns = any(isinstance(n, ast.Return) and n.value is not None and
                      not (isinstance(n.value, ast.Constant) and
                           n.value.value is None)
                      for n in ast.walk(fn))
        byref = self.byref.get(fn.name) or ()
        kind = "Function" if returns and not byref else "Sub"
        self.func_byref = fn.name in self.byref_funcs
        if self.func_byref:
            byref = self.byref_funcs[fn.name]
            kind = "Function"
        self.func, self.func_kind = vname(fn.name), kind
        header_kind, scope = kind, ""
        if self.method is not None:         # a class module's member
            mkind, mname = self.method[:2]
            self.func = mname
            if mkind in ("get", "let", "set"):
                self.func_kind = "Property"
                kind = "Property"
                header_kind = f"Property {mkind.title()}"
            scope = "Private " if fn.name.startswith("_") and \
                mkind not in ("get", "let", "set") or mname.lower() in (
                    "class_initialize", "class_terminate") else ""
        self.locals, self.arrays, self.whole = set(), set(), set()
        self.objects = set()
        self.typed = {}
        self.lists = set()
        self.dicts = _pc.dict_names(fn)
        self.appended = _pc.appended_names(fn)
        self.objects |= self.dicts
        for node in ast.walk(fn):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                    isinstance(node.targets[0], ast.Name) and \
                    self.is_list(node.value):
                self.lists.add(node.targets[0].id)
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                    isinstance(node.targets[0], ast.Name) and \
                    self.obj_value(node.value):
                self.objects.add(node.targets[0].id)
            if isinstance(node, ast.For) and isinstance(node.target,
                                                        ast.Name) and \
                    self.obj_value(node.iter):
                self.objects.add(node.target.id)
        # a variable that also holds arrays or values stays a Variant
        self.variants = {
            node.targets[0].id for node in ast.walk(fn)
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and
            isinstance(node.targets[0], ast.Name) and
            not self.obj_value(node.value) and
            not (isinstance(node.value, ast.Constant) and
                 node.value.value is None)}
        self.conts = []
        self.current_body = fn.body
        params = []
        a = fn.args
        if a.kwonlyargs or a.kwarg or a.posonlyargs:
            raise _Unsupported("parameters")
        if self.method is not None and a.args and a.args[0].arg == "self":
            a = ast.arguments(posonlyargs=[], args=a.args[1:],
                              vararg=a.vararg, kwonlyargs=[], kw_defaults=[],
                              kwarg=None, defaults=a.defaults)
        defaults = [None] * (len(a.args) - len(a.defaults)) + \
            list(a.defaults)
        pnames = set()
        self.optional = {arg.arg for arg, d in zip(a.args, defaults)
                         if isinstance(d, ast.Constant) and d.value is None}
        for i, (arg, d) in enumerate(zip(a.args, defaults)):
            pnames.add(arg.arg)
            how = "ByRef" if i in byref else "ByVal"
            if d is None:
                params.append(f"{how} {vname(arg.arg)}")
            else:
                dv = self.expr(d) if not (isinstance(d, ast.Constant) and
                                          d.value is None) else None
                params.append(f"Optional {how} {vname(arg.arg)}" +
                              (f" = {dv}" if dv else ""))
        if a.vararg:
            params.append(f"ParamArray {vname(a.vararg.arg)}()")
            pnames.add(a.vararg.arg)
        # a converted Function keeps its value in "result" ("_result"
        # when the VBA had a variable of that name)
        rets = [_first(n.value) for n in ast.walk(fn)
                if isinstance(n, ast.Return)]
        self.result_name = next(
            (r.id for r in rets if isinstance(r, ast.Name) and
             r.id.lstrip("_") == "result"), "result")
        self.result_var = kind in ("Function", "Property") and any(
            isinstance(r, ast.Name) and r.id == self.result_name
            for r in rets)
        for node in ast.walk(fn):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                self.locals.add(node.id)
            if isinstance(node, ast.Global):
                pnames.update(node.names)
        self.locals -= pnames | {"_", "_e", "Err", "self", "_t"}
        self.locals -= self.module_vars
        if self.result_var:
            self.locals.discard(self.result_name)
        header = f"{scope}{header_kind} {self.func}({', '.join(params)})"
        start = len(self.out)
        self.emit(header)
        self.ind += 1
        if self.method is not None and len(self.method) > 2:
            self.emit(self.method[2])       # Attribute X.VB_UserMemId = 0
        decl_at = len(self.out)
        body = list(fn.body)
        if body and isinstance(body[0], ast.Expr) and \
                isinstance(body[0].value, ast.Constant) and \
                isinstance(body[0].value.value, str):
            self.s_Expr(body[0])
            body = body[1:]
            decl_at = len(self.out)
        self.body(body)
        end = fn.end_lineno or fn.lineno
        for k in sorted(k for k in self.comments if k <= end):
            self.emit(f"' {self.comments.pop(k)}")
        self.ind -= 1
        self.emit(f"End {kind}")
        if self.func_rtype:
            self.out[start] += f" As {self.func_rtype}"
            self.func_rtype = None
        self.method = None
        dims = []
        for n in sorted(self.locals):
            v = vname(n)
            if n in self.typed:
                dims.append(f"{v} As {self.typed[n]}")
            elif n in self.arrays:
                dims.append(f"{v}()")
            elif n in self.whole:
                dims.append(f"{v} As Long")
            elif n in self.objects and n not in self.variants:
                dims.append(f"{v} As Object")
            else:
                dims.append(v)
            continue
            if n in self.arrays:
                dims.append(f"{n}()")
            elif n in self.whole:
                dims.append(f"{n} As Long")
            elif n in self.objects:
                dims.append(f"{n} As Object")
            else:
                dims.append(n)
        if dims:
            self.out.insert(decl_at, "    Dim " + ", ".join(dims))
        self.func = None
        return start

    def convert(self) -> Result:
        try:
            tree = ast.parse(self.source)
        except SyntaxError as exc:
            return Result(f"' Could not read the Python (line {exc.lineno})"
                          f": {exc.msg}\n", 1)
        self.types = set()
        self.type_lines = []
        from .py_classes import (class_module, enum_lines, is_enum,
                                 is_module_class)
        self.enums = {}
        own = {n.name for n in tree.body
               if isinstance(n, ast.ClassDef) and is_module_class(n)}
        self.classes = own | getattr(self, "project_classes", set())
        from .py_classes import object_functions
        self.obj_funcs = object_functions([tree], self.classes) | \
            getattr(self, "project_obj_funcs", set())
        self.functions = {n.name for n in tree.body
                          if isinstance(n, ast.FunctionDef)}
        for n in tree.body:
            if isinstance(n, ast.FunctionDef):
                idx = _byref_returns(n)
                if idx:
                    self.byref[n.name] = idx
                idx = None if n.name in self.byref else \
                    _byref_func_returns(n)
                if idx:
                    self.byref_funcs[n.name] = idx
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                self.module_vars.update(node.names)
        head = ["Option Explicit", "", f"' {self.name}: converted from "
                f"Python by kSheet."]
        decls = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in own:
                try:
                    code, todos = class_module(self, node)
                except _Unsupported:
                    self.todo(node)
                else:
                    self.class_modules[node.name] = code
                    self.todos += todos
                    self.emit(f"' class {node.name}: its own class module")
                for k in list(self.comments):
                    if node.lineno <= k <= (node.end_lineno or node.lineno):
                        self.comments.pop(k)
                continue
            if isinstance(node, ast.ClassDef) and is_enum(node):
                self.type_lines += enum_lines(self, node)
                self.enums[node.name] = {
                    st.targets[0].id for st in node.body
                    if isinstance(st, ast.Assign)}
                for k in list(self.comments):
                    if node.lineno <= k <= (node.end_lineno or node.lineno):
                        self.comments.pop(k)
                continue
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and \
                    _enum_alias(node, self.enums):
                continue                    # Red = Colour.Red
            if isinstance(node, ast.Assign) and _declared(node):
                decls += self.declare(node)
                continue
            if isinstance(node, ast.ClassDef):
                mark = len(self.out)
                try:
                    self.s_ClassDef(node)
                except _Unsupported:
                    del self.out[mark:]
                    self.todo(node)
                continue
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and \
                    isinstance(getattr(node, "targets", [getattr(
                        node, "target", None)])[0], ast.Name):
                t = node.targets[0] if isinstance(node, ast.Assign) \
                    else node.target
                try:
                    v = self.expr(node.value)
                except _Unsupported:
                    self.todo(node)
                    continue
                if isinstance(node.value, ast.Call) and \
                        isinstance(node.value.func, ast.Name) and \
                        node.value.func.id in self.types and \
                        not node.value.args:
                    decls.append(f"Public {vname(t.id)} As "
                                 f"{node.value.func.id}")
                    self.module_vars.add(t.id)
                    continue
                if t.id in self.module_vars:
                    typ = {"False": " As Boolean", '""': " As String",
                           "0.0": " As Double"}.get(v, "")
                    decls.append(f"Public {t.id}{typ}")
                    if v not in ("0", "Empty", '""', "False", "0.0"):
                        decls.append(f"' TODO: {t.id} starts as {v} in "
                                     f"Python; set it in a Sub")
                        self.todos += 1
                else:
                    decls.append(f"Public Const {t.id} = {v}")
                    self.module_vars.add(t.id)
                continue
            if isinstance(node, ast.FunctionDef):
                self.comments_before(node.lineno - 1)
                self.emit("")
                mark = len(self.out)
                ind = self.ind
                try:
                    self.function(node)
                except _Unsupported:
                    del self.out[mark:]
                    self.ind = ind
                    self.todo(node)
                continue
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Expr) and \
                    isinstance(node.value, ast.Constant):
                for ln in str(node.value.value).strip().split("\n"):
                    head.append(f"' {ln.strip()}")
                continue
            self.todo(node)
        self.comments_before(10 ** 9)
        body = list(self.out)
        if own == {self.name} and not any(
                isinstance(n, ast.FunctionDef) for n in tree.body):
            # a class module converted on its own: its Enums and
            # constants go back into it, and no standard module is left
            moved = [ln.replace("Public Const ", "Private Const ")
                     for ln in self.type_lines + [""] + decls]
            code = self.class_modules[self.name]
            at = code.find("Option Explicit\n")
            if at >= 0 and any(ln.strip() for ln in moved):
                at += len("Option Explicit\n")
                code = code[:at] + "\n" + "\n".join(moved).rstrip() + \
                    "\n" + code[at:]
                self.class_modules[self.name] = code
            return Result("", self.todos, dict(self.class_modules))
        lines = head + ([""] + self.type_lines if self.type_lines else []) \
            + ([""] + decls if decls else []) + body
        text = "\n".join(lines).rstrip() + "\n"
        text = re.sub(r"\n{3,}", "\n\n", text)
        return Result(text, self.todos, dict(self.class_modules))


def _byref_returns(fn):
    """A Sub converted from VBA returns the ByRef parameters it changed
    (``return x`` or ``return a, b``): their indexes, else None."""
    params = [a.arg for a in fn.args.args]
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    if not rets or not params:
        return None
    found = None
    for r in rets:
        v = r.value
        names = [v] if isinstance(v, ast.Name) else \
            list(v.elts) if isinstance(v, ast.Tuple) else None
        if not names or not all(isinstance(x, ast.Name) and x.id in params
                                for x in names):
            return None
        idx = [params.index(x.id) for x in names]
        if found is not None and idx != found:
            return None
        found = idx
    if found is None or any(isinstance(n, ast.Name) and n.id == "result"
                            for n in ast.walk(fn)):
        return None
    return found


def _ends_here(st):
    """A statement after which the procedure does not go on: raise,
    return or Err.Raise."""
    if isinstance(st, (ast.Raise, ast.Return)):
        return True
    return isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and \
        isinstance(st.value.func, ast.Attribute) and \
        isinstance(st.value.func.value, ast.Name) and \
        st.value.func.value.id == "Err" and st.value.func.attr == "Raise"


def _first(v):
    """A return value, or the result in ``return result, i``."""
    return v.elts[0] if isinstance(v, ast.Tuple) and v.elts else v


def _byref_func_returns(fn):
    """A Function converted from VBA with ByRef parameters returns
    ``result, i``: the indexes of those parameters, else None."""
    params = [a.arg for a in fn.args.args]
    rets = [n.value for n in ast.walk(fn) if isinstance(n, ast.Return)]
    found = None
    for v in rets:
        if not (isinstance(v, ast.Tuple) and len(v.elts) >= 2 and all(
                isinstance(x, ast.Name) and x.id in params
                for x in v.elts[1:])):
            return None
        idx = [params.index(x.id) for x in v.elts[1:]]
        if found is not None and idx != found:
            return None
        found = idx
    return found


def _walrus_call(e):
    """The call in ``(_t := f(s, i), i := _t[1])[0][0]``, else None."""
    if not (isinstance(e, ast.Subscript) and
            isinstance(e.value, ast.Subscript) and
            isinstance(e.value.value, ast.Tuple)):
        return None
    elts = e.value.value.elts
    if elts and isinstance(elts[0], ast.NamedExpr) and \
            isinstance(elts[0].value, ast.Call) and all(
                isinstance(x, ast.NamedExpr) for x in elts):
        return elts[0].value
    return None


def _declared(node):
    v = node.value
    return len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
        and isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
        v.func.id == "Declared" and len(v.args) >= 2 and all(
            isinstance(a, ast.Constant) and isinstance(a.value, str)
            for a in v.args[:2])


def _enum_alias(node, enums):
    """``Red = Colour.Red``: the plain name VBA gives an Enum member."""
    v = node.value
    return isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) \
        and v.value.id in enums and v.attr in enums[v.value.id]


def _quiet_try(st):
    """``try: x  except Exception as _e: Err.Set(_e)`` — a statement
    under VBA's On Error Resume Next."""
    return isinstance(st, ast.Try) and len(st.handlers) == 1 and \
        not st.finalbody and len(st.handlers[0].body) == 1 and \
        _is_err_set(st.handlers[0].body[0])


def _holds_quiet(st):
    """An If/For/While/With whose statements are guarded that way."""
    if not isinstance(st, (ast.If, ast.For, ast.While, ast.With)):
        return False
    return any(_quiet_try(n) for n in ast.walk(st) if n is not st)


def _is_err_set(s):
    return isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and \
        isinstance(s.value.func, ast.Attribute) and \
        isinstance(s.value.func.value, ast.Name) and \
        s.value.func.value.id == "Err" and s.value.func.attr == "Set"


def _adjust(text, delta):
    """``n + 1`` with *delta* -1 is ``n``; ``10`` is ``9``."""
    if re.fullmatch(r"-?\d+", text):
        return str(int(text) + delta)
    m = re.fullmatch(r"(.+) ([+-]) 1", text)
    if m and ((m.group(2) == "+") == (delta < 0)):
        return m.group(1)
    return f"{text} {'+' if delta > 0 else '-'} {abs(delta)}"


def convert(source: str, module_name="Module1", classes=(),
            object_funcs=()) -> Result:
    """Python module *source* as VBA (see the module docstring).
    *classes* names the project's other classes (``Cls()`` is ``New
    Cls``); the module's own classes come back in ``Result.classes``."""
    c = Converter(source, module_name)
    c.project_classes = set(classes)
    c.project_obj_funcs = set(object_funcs)
    return c.convert()


def convert_project(sources: Dict[str, str]) -> Dict[str, Result]:
    """Python modules {name: code} as VBA, each knowing the others'
    classes and which of their functions give objects."""
    from .py_classes import object_functions
    trees = []
    for src in sources.values():
        try:
            trees.append(ast.parse(src))
        except SyntaxError:
            pass
    classes = project_classes(sources.values())
    objs = object_functions(trees, classes)
    return {name: convert(src, name, classes, objs)
            for name, src in sources.items()}


def project_classes(sources) -> set:
    """The class names defined in Python *sources* (for :func:`convert`)."""
    from .py_classes import is_module_class
    out = set()
    for src in sources:
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        out |= {n.name for n in tree.body if isinstance(n, ast.ClassDef)
                and is_module_class(n)}
    return out


__all__ = ["convert", "convert_project", "project_classes", "Result"]
