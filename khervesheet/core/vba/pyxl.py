"""Excel's object model and VBA's function library for Python.

Python macros (and code converted from VBA) use the same objects a VBA
macro does — ``Range("A1").Value = 3``, ``Cells(2, 3).Font.Bold =
True``, ``for c in Selection: …``, ``Worksheets("Data").Activate()`` —
through thin proxies over :mod:`excel`.  VBA's functions and constants
(``Left``, ``Format``, ``MsgBox``, ``xlUp``, ``vbCrLf`` …) come from the
interpreter's own library, so they behave exactly as in VBA.

Everything here is found through the namespace's builtins: a name the
code does not define itself, starting with a capital letter (or ``xl``,
``vb``, ``mso``), is looked up in VBA.  Python's own names always win,
and a typo still raises NameError.

Excel objects only exist while a macro runs (:func:`running`); VBA's
functions work anywhere, =PY cells included.

Members are case-insensitive, as in VBA.  A property that takes
arguments works both ways: ``ws.Cells`` and ``ws.Cells(2, 3)``,
``r.Address`` and ``r.Address(False, False)``.  Methods are called with
parentheses: ``r.ClearContents()``.  VBA arrays keep their bounds:
``v = Range("A1:B3").Value`` gives ``v[1, 2]``; ``v.tolist()`` gives
plain lists.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import builtins as _builtins
import contextlib
import inspect
import math

from .objects import VbaObject
from .values import EMPTY, MISSING, NULL, VbaArray, VbaError, bankers

_PREFIXES = ("xl", "vb", "mso")


# ── values both ways ─────────────────────────────────────────────────
class _EmptyType:
    """VBA's Empty — a blank cell, an unset Variant: 0 in sums, "" in
    text, equal to both, false in a test."""

    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self):
        return "Empty"

    def __str__(self):
        return ""

    def __format__(self, spec):
        return format("", spec)

    def __bool__(self):
        return False

    def __int__(self):
        return 0

    def __float__(self):
        return 0.0

    def __hash__(self):
        return 0

    @staticmethod
    def _like(o):
        return "" if isinstance(o, str) else 0

    def __eq__(self, o):
        return o is self or o is None or o == self._like(o)

    def __ne__(self, o):
        return not self.__eq__(o)

    def __lt__(self, o):
        return self._like(o) < o

    def __le__(self, o):
        return self._like(o) <= o

    def __gt__(self, o):
        return self._like(o) > o

    def __ge__(self, o):
        return self._like(o) >= o

    def __add__(self, o):
        return o if o is not self else 0

    __radd__ = __add__

    def __sub__(self, o):
        return -o if o is not self else 0

    def __rsub__(self, o):
        return o

    def __mul__(self, o):
        return "" if isinstance(o, str) else 0

    __rmul__ = __mul__

    def __truediv__(self, o):
        return 0 / o

    def __rtruediv__(self, o):
        return o / 0

    def __neg__(self):
        return 0

    def __pos__(self):
        return 0

    def __pow__(self, o):
        return 0 ** o


#: VBA's Empty
Empty = _EmptyType()


def to_py(v):
    """A VBA value as Python sees it."""
    if v is EMPTY:
        return Empty
    if v is NULL or v is MISSING:
        return None
    if isinstance(v, VbaObject):
        return Xl(v)
    if isinstance(v, VbaArray):
        return XlArray(v)
    return v


def to_vba(v):
    """A Python value as VBA sees it."""
    if v is None or v is Empty:
        return EMPTY
    if isinstance(v, Xl):
        return object.__getattribute__(v, "_o")
    if isinstance(v, _Live):
        return to_vba(v._get())
    if isinstance(v, XlArray):
        return v._a
    if v is Missing:
        return MISSING
    if isinstance(v, (_CStr, _CInt, _CFloat)):
        return v._plain()
    if type(v).__module__ == "numpy":
        v = v.tolist() if hasattr(v, "tolist") else v
    if isinstance(v, (list, tuple)):
        if v and all(isinstance(r, (list, tuple)) or
                     type(r).__module__ == "numpy" for r in v):
            return VbaArray.from_grid(
                [[to_vba(x) for x in (r.tolist() if hasattr(r, "tolist")
                                      else r)] for r in v], base=1)
        return VbaArray.from_list([to_vba(x) for x in v], base=0)
    return v


def _args(a, k):
    return ([to_vba(x) for x in a],
            {n.lower(): to_vba(x) for n, x in (k or {}).items()})


class _MissingType:
    def __repr__(self):
        return "Missing"


#: an argument left out in the middle: ``Foo(Missing, 2)`` is VBA's
#: ``Foo(, 2)``
Missing = _MissingType()


# ── objects ──────────────────────────────────────────────────────────
def _params(fn):
    """(takes any parameter, has a required one) for a p_/m_ method."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return True, False
    ps = [p for p in sig.parameters.values()
          if p.kind not in (p.VAR_KEYWORD,)]
    if not ps:
        return False, False
    required = any(p.default is p.empty and p.kind != p.VAR_POSITIONAL
                   for p in ps)
    return True, required


def member(o, name):
    """``o.Name`` as Python sees it (see the module docstring)."""
    key = name.lower()
    p = getattr(o, "p_" + key, None)
    if p is None:
        if getattr(o, "m_" + key, None) is not None or \
                _has_dynamic(o, key):
            return _Call(o, key)
        raise AttributeError(f"{o.type_name()} has no member '{name}'")
    takes, required = _params(p)
    if required:
        return _Call(o, key)
    v = o.get_member(key)
    if not takes:
        return to_py(v)
    if isinstance(v, VbaObject):
        return _Prop(v, o, key)
    if isinstance(v, bool) or v is EMPTY or v is NULL:
        return to_py(v)
    if isinstance(v, str):
        return _CStr(v, o, key)
    if isinstance(v, int):
        return _CInt(v, o, key)
    if isinstance(v, float):
        return _CFloat(v, o, key)
    return to_py(v)


def _has_dynamic(o, key):
    """Objects that answer members of their own (WorksheetFunction,
    class instances, a Dictionary's methods)."""
    own = type(o).get_member is not VbaObject.get_member
    return own or o.has_member(key)


class Xl:
    """A VBA object seen from Python."""

    __slots__ = ("_o",)

    def __init__(self, o):
        object.__setattr__(self, "_o", o)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return member(object.__getattribute__(self, "_o"), name)

    def __setattr__(self, name, value):
        object.__getattribute__(self, "_o").set_member(
            name.lower(), [], to_vba(value))

    def __call__(self, *a, **k):
        pos, _kw = _args(a, k)
        return to_py(object.__getattribute__(self, "_o").default_get(
            tuple(pos)))

    def __getitem__(self, key):
        key = key if isinstance(key, tuple) else (key,)
        return self(*key)

    def __setitem__(self, key, value):
        key = key if isinstance(key, tuple) else (key,)
        object.__getattribute__(self, "_o").default_set(
            tuple(to_vba(x) for x in key), to_vba(value))

    def __iter__(self):
        for x in object.__getattribute__(self, "_o").iterate():
            yield to_py(x)

    def __len__(self):
        return int(object.__getattribute__(self, "_o").get_member("count"))

    def __bool__(self):
        return True

    def __eq__(self, other):
        if isinstance(other, (Xl, _Live)):
            return object.__getattribute__(self, "_o") is to_vba(other)
        if other is None:
            return False
        return self._value() == other

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return id(object.__getattribute__(self, "_o"))

    # A Range in a sum or a test stands for its value, as in VBA.
    def _value(self):
        return to_py(object.__getattribute__(self, "_o").default_get(()))

    def __lt__(self, o):
        return self._value() < _plainv(o)

    def __le__(self, o):
        return self._value() <= _plainv(o)

    def __gt__(self, o):
        return self._value() > _plainv(o)

    def __ge__(self, o):
        return self._value() >= _plainv(o)

    def __add__(self, o):
        return self._value() + _plainv(o)

    def __radd__(self, o):
        return o + self._value()

    def __sub__(self, o):
        return self._value() - _plainv(o)

    def __rsub__(self, o):
        return o - self._value()

    def __mul__(self, o):
        return self._value() * _plainv(o)

    def __rmul__(self, o):
        return o * self._value()

    def __truediv__(self, o):
        return self._value() / _plainv(o)

    def __rtruediv__(self, o):
        return o / self._value()

    def __neg__(self):
        return -self._value()

    def __float__(self):
        return float(to_vba(self._value()) or 0)

    def __int__(self):
        return int(float(self))

    def __repr__(self):
        o = object.__getattribute__(self, "_o")
        where = ""
        if hasattr(o, "p_address"):
            try:
                where = " " + str(o.get_member("address", [False, False]))
            except Exception:
                pass
        elif hasattr(o, "p_name"):
            try:
                where = " " + str(o.get_member("name"))
            except Exception:
                pass
        return f"<{o.type_name()}{where}>"

    def __str__(self):
        o = object.__getattribute__(self, "_o")
        try:
            v = o.default_get(())
        except Exception:
            return repr(self)
        return str(to_py(v))


def _plainv(o):
    return o._value() if isinstance(o, Xl) else o


class _Prop(Xl):
    """A property that takes optional arguments, read without them:
    ``ws.Cells`` is the object, ``ws.Cells(2, 3)`` asks again."""

    __slots__ = ("_owner", "_key")

    def __init__(self, value, owner, key):
        super().__init__(value)
        object.__setattr__(self, "_owner", owner)
        object.__setattr__(self, "_key", key)

    def __call__(self, *a, **k):
        pos, kw = _args(a, k)
        if not pos and not kw:
            return Xl(object.__getattribute__(self, "_o"))
        return to_py(object.__getattribute__(self, "_owner").get_member(
            object.__getattribute__(self, "_key"), pos, kw))


class _Call:
    """A method, or a property that needs its arguments."""

    __slots__ = ("_owner", "_key")

    def __init__(self, owner, key):
        self._owner, self._key = owner, key

    def __call__(self, *a, **k):
        pos, kw = _args(a, k)
        return to_py(self._owner.get_member(self._key, pos, kw))

    def __repr__(self):
        return f"<{self._owner.type_name()}.{self._key}>"


class _Scalar:
    """A value from a property that also takes arguments:
    ``r.Address`` is text, ``r.Address(False, False)`` asks again."""

    def __call__(self, *a, **k):
        pos, kw = _args(a, k)
        return to_py(self._owner.get_member(self._key, pos, kw))


class _CStr(_Scalar, str):
    def __new__(cls, v, owner, key):
        s = str.__new__(cls, v)
        s._owner, s._key = owner, key
        return s

    def _plain(self):
        return str(self)


class _CInt(_Scalar, int):
    def __new__(cls, v, owner, key):
        s = int.__new__(cls, v)
        s._owner, s._key = owner, key
        return s

    def _plain(self):
        return int(self)


class _CFloat(_Scalar, float):
    def __new__(cls, v, owner, key):
        s = float.__new__(cls, v)
        s._owner, s._key = owner, key
        return s

    def _plain(self):
        return float(self)


class XlArray:
    """A VBA array: its own bounds, ``a[i]`` / ``a[i, j]``."""

    __slots__ = ("_a",)

    def __init__(self, a):
        self._a = a

    def _idx(self, key):
        return [int(k) for k in (key if isinstance(key, tuple) else (key,))]

    def __getitem__(self, key):
        return to_py(self._a.get(self._idx(key)))

    def __setitem__(self, key, value):
        self._a.set(self._idx(key), to_vba(value))

    def __iter__(self):
        return (to_py(x) for x in self._a.data)

    def __len__(self):
        return len(self._a.data)

    def tolist(self):
        """Plain Python lists (rows of a 2-D array); blanks are None."""
        def plain(x):
            x = to_py(x)
            return None if x is Empty else x
        if len(self._a.bounds) == 1:
            return [plain(x) for x in self._a.data]
        return [[plain(x) for x in row] for row in self._a.rows()]

    def __array__(self, dtype=None, copy=None):
        import numpy as np
        return np.array(self.tolist(), dtype=dtype)

    def __repr__(self):
        b = ", ".join(f"{lo} To {hi}" for lo, hi in self._a.bounds)
        return f"<Array({b}) {self.tolist()!r}>"


# ── VBA statements Python has no word for ────────────────────────────
def _num(x):
    return bankers(float(to_vba(x) or 0))


def Mod(a, b):
    """VBA's ``a Mod b``: whole numbers, the sign of *a*."""
    a, b = _num(a), _num(b)
    if b == 0:
        raise VbaError(11)
    return int(math.fmod(a, b))


def IntDiv(a, b):
    """VBA's ``a \\ b``."""
    a, b = _num(a), _num(b)
    if b == 0:
        raise VbaError(11)
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def Like(text, pattern):
    """VBA's ``text Like pattern`` (``?``, ``*``, ``#``, ``[a-z]``,
    ``[!0-9]``)."""
    from .interp import _like
    from .values import to_str
    return _like(to_str(to_vba(text)), to_str(to_vba(pattern)), False)


def _bounds(dims):
    out = []
    for d in dims:
        if isinstance(d, (tuple, list)):
            out.append((int(d[0]), int(d[1])))
        else:
            out.append((0, int(d)))
    return out


def NewArray(*dims):
    """``Dim a(1 To 5, 3)`` is ``NewArray((1, 5), 3)``; no bounds gives
    an empty dynamic array (``Dim a()``)."""
    if not dims:
        return XlArray(VbaArray([(0, -1)]))
    return XlArray(VbaArray(_bounds(dims)))


def ReDim(arr, *dims, preserve=False):
    """``ReDim [Preserve] a(…)``: returns the (re)sized array."""
    if isinstance(arr, XlArray) and preserve:
        arr._a.redim(_bounds(dims), True)
        return arr
    return NewArray(*dims)


def ForRange(start, end, step=1):
    """VBA's ``For i = start To end Step step``: the end and step are
    read once, steps may be fractions."""
    start, end, step = (to_vba(start), to_vba(end), to_vba(step))
    if step == 0:
        raise VbaError(5)
    i = start
    eps = abs(step) * 1e-9
    while (i <= end + eps) if step > 0 else (i >= end - eps):
        yield i
        i = i + step


#: Python's errors as VBA numbers them
_PY_ERRORS = {
    ZeroDivisionError: (11, "Division by zero"),
    OverflowError: (6, "Overflow"),
    IndexError: (9, "Subscript out of range"),
    KeyError: (5, "Invalid procedure call or argument"),
    AttributeError: (438, "Object doesn't support this property or method"),
    TypeError: (13, "Type mismatch"),
    ValueError: (13, "Type mismatch"),
    FileNotFoundError: (53, "File not found"),
    MemoryError: (7, "Out of memory"),
    RecursionError: (28, "Out of stack space"),
}


class ErrInfo:
    """VBA's ``Err`` in converted code: what the last error was."""

    def __init__(self, exc=None):
        self.Set(exc)

    def Set(self, exc):
        if isinstance(exc, VbaError):
            self.Number = exc.number
            self.Description = exc.description
        elif exc is None:
            self.Number, self.Description = 0, ""
        else:
            for kind, (n, text) in _PY_ERRORS.items():
                if isinstance(exc, kind):
                    self.Number, self.Description = n, text
                    break
            else:
                self.Number = 1004
                self.Description = str(exc) or type(exc).__name__
        self.Source = "VBAProject"
        return self

    def Clear(self):
        self.Set(None)

    def Raise(self, Number, Source=None, Description=None, *_a):
        raise VbaError(int(Number), Description)

    def __bool__(self):
        return bool(self.Number)

    def __repr__(self):
        return f"<Err {self.Number}: {self.Description}>"


def ErrFrom(exc):
    return ErrInfo(exc)


class Record:
    """A VBA user-defined Type: fields by name, any case.  A converted
    ``Type Pt … End Type`` is ``class Pt(Record): fields = {"x": 0}``."""

    fields: dict = {}

    def __init__(self, **values):
        d = {k.lower(): (v() if callable(v) else v)
             for k, v in self.fields.items()}
        d.update({k.lower(): v for k, v in values.items()})
        object.__setattr__(self, "_d", d)

    def __getattr__(self, name):
        try:
            return object.__getattribute__(self, "_d")[name.lower()]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        object.__getattribute__(self, "_d")[name.lower()] = value

    def __repr__(self):
        body = ", ".join(f"{k}={v!r}" for k, v in
                         object.__getattribute__(self, "_d").items())
        return f"{type(self).__name__}({body})"


class _Debug:
    @staticmethod
    def Print(*items):
        print(" ".join(_text(x) for x in items))


def _text(x):
    from .values import to_str
    try:
        return to_str(to_vba(x))
    except Exception:
        return str(x)


HELPERS = {
    "Mod": Mod, "IntDiv": IntDiv, "Like": Like, "NewArray": NewArray,
    "ReDim": ReDim, "ForRange": ForRange, "ErrFrom": ErrFrom,
    "Missing": Missing, "Debug": _Debug(), "Record": Record,
    "Empty": Empty,
}


# ── the names a macro sees ───────────────────────────────────────────
class _Live:
    """An Application member read afresh each time it is used
    (``ActiveCell`` changes as the macro runs)."""

    __slots__ = ("_ctx", "_key", "_name")

    def __init__(self, ctx, key, name=None):
        object.__setattr__(self, "_ctx", ctx)
        object.__setattr__(self, "_key", key)
        object.__setattr__(self, "_name", name or key)

    def _get(self):
        ctx = object.__getattribute__(self, "_ctx")
        key = object.__getattribute__(self, "_key")
        if ctx.interp is None:
            raise NameError(_NOT_RUNNING.format(
                object.__getattribute__(self, "_name")))
        if key == "application":
            return Xl(ctx.interp.app)
        return member(ctx.interp.app, key)

    def __getattr__(self, name):
        return getattr(self._get(), name)

    def __setattr__(self, name, value):
        setattr(self._get(), name, value)

    def __call__(self, *a, **k):
        return self._get()(*a, **k)

    def __getitem__(self, key):
        return self._get()[key]

    def __setitem__(self, key, value):
        self._get()[key] = value

    def __iter__(self):
        return iter(self._get())

    def __len__(self):
        return len(self._get())

    def __eq__(self, other):
        return self._get() == other

    def __hash__(self):
        return hash(self._get())

    def __repr__(self):
        try:
            return repr(self._get())
        except NameError:
            return f"<{object.__getattribute__(self, '_key')}>"

    def __str__(self):
        return str(self._get())


_NOT_RUNNING = ("'{}' is an Excel object: it exists while a Python macro "
                "runs (Developer ▸ Macros, or F5 in the Python editor). "
                "In a =PY cell use ks() and ks_set().")


class _Context:
    def __init__(self):
        self.interp = None          # the running macro's interpreter
        self._pure = None           # VBA's functions outside a macro

    def library(self):
        if self.interp is not None:
            return self.interp
        if self._pure is None:
            from . import make_interpreter
            from .excel import Host
            self._pure = make_interpreter([], Host())
        return self._pure


def _vba_function(fn):
    def call(*a, **k):
        pos, kw = _args(a, k)
        return to_py(fn(*pos, **kw))
    call.__name__ = getattr(fn, "__name__", "vba")
    return call


class ExcelBuiltins(dict):
    """Python's builtins, then VBA's names for what they leave out."""

    def __init__(self, base=None):
        super().__init__(base if base is not None else vars(_builtins))
        self.ctx = _Context()
        from .excel import Application
        self._app_members = {n[2:] for n in dir(Application)
                             if n.startswith(("p_", "m_"))}
        self._app_members.add("application")

    def __missing__(self, name):
        if not name or not (name[0].isupper() or
                            name.lower().startswith(_PREFIXES)):
            raise KeyError(name)
        if name in HELPERS:
            return HELPERS[name]
        if name == "New":
            return lambda typ: to_py(self.ctx.library().new_object(typ))
        low = name.lower()
        from .builtins import CONSTANTS
        if low in CONSTANTS:
            return CONSTANTS[low]
        if low in self._app_members:
            return _Live(self.ctx, low, name)
        lib = self.ctx.library()
        if self.ctx.interp is not None:      # a sheet's code name: Sheet1
            doc = self.ctx.interp.app.document_object(name)
            if doc is not None:
                return Xl(doc)
        fn = lib.builtins.get(low) or lib.builtins.get(low + "_")
        if fn is not None:
            return _vba_function(fn)
        if low in getattr(lib, "constants", {}):
            return lib.constants[low]
        raise KeyError(name)


def install(g: dict) -> ExcelBuiltins:
    """Give namespace *g* VBA's names (once); returns its builtins."""
    b = g.get("__builtins__")
    if isinstance(b, ExcelBuiltins):
        return b
    base = b if isinstance(b, dict) else vars(b) if b is not None \
        else vars(_builtins)
    b = g["__builtins__"] = ExcelBuiltins(dict(base))
    return b


@contextlib.contextmanager
def running(g: dict, interp):
    """Excel's objects work inside this block (a macro is running)."""
    b = install(g)
    prev = b.ctx.interp
    b.ctx.interp = interp
    try:
        yield b
    finally:
        b.ctx.interp = prev


def macros_in(g_or_code, names=None):
    """The functions a module defines that can run as macros: public
    (no leading _), taking no required argument."""
    out = []
    for name, obj in (g_or_code.items() if isinstance(g_or_code, dict)
                      else []):
        if name.startswith("_") or not inspect.isfunction(obj):
            continue
        if names is not None and name not in names:
            continue
        try:
            sig = inspect.signature(obj)
        except (TypeError, ValueError):
            continue
        if any(p.default is p.empty and p.kind in (p.POSITIONAL_ONLY,
                                                   p.POSITIONAL_OR_KEYWORD,
                                                   p.KEYWORD_ONLY)
               for p in sig.parameters.values()):
            continue
        out.append(name)
    return out


def defined_functions(code: str):
    """Top-level ``def`` names in *code* that take no required argument,
    in order — a module's macros, read without running it."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    out = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or \
                node.name.startswith("_"):
            continue
        a = node.args
        required = (len(a.posonlyargs) + len(a.args) - len(a.defaults)) \
            + sum(1 for d in a.kw_defaults if d is None)
        if required == 0:
            out.append(node.name)
    return out


__all__ = ["Xl", "XlArray", "to_py", "to_vba", "install", "running",
           "ExcelBuiltins", "Missing", "HELPERS", "macros_in",
           "defined_functions", "member", "Mod", "IntDiv", "Like",
           "NewArray", "ReDim", "ForRange", "ErrFrom", "ErrInfo"]
