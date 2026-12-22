"""VBA values: Empty, Null, Nothing, arrays, run-time errors and the
coercions between Variant subtypes.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import math
from decimal import ROUND_HALF_EVEN, Decimal


class _Special:
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name

    def __bool__(self):
        return False


EMPTY = _Special("Empty")
NULL = _Special("Null")
NOTHING = None          # an object variable that refers to no object
MISSING = _Special("Missing")

EPOCH = _dt.datetime(1899, 12, 30)


class VbaError(Exception):
    """A trappable run-time error (Err.Number / Err.Description)."""

    def __init__(self, number, description=None, source="VBAProject"):
        self.number = int(number)
        self.description = description or ERROR_TEXT.get(
            self.number, "Application-defined or object-defined error")
        self.source = source
        self.line = 0
        self.proc = ""
        super().__init__(self.description)

    def __str__(self):
        return f"Run-time error '{self.number}': {self.description}"


ERROR_TEXT = {
    3: "Return without GoSub", 5: "Invalid procedure call or argument",
    6: "Overflow", 7: "Out of memory", 9: "Subscript out of range",
    10: "This array is fixed or temporarily locked",
    11: "Division by zero", 13: "Type mismatch",
    20: "Resume without error", 28: "Out of stack space",
    35: "Sub or Function not defined", 52: "Bad file name or number",
    53: "File not found", 54: "Bad file mode", 55: "File already open",
    57: "Device I/O error", 58: "File already exists",
    61: "Disk full", 62: "Input past end of file",
    67: "Too many files", 70: "Permission denied",
    75: "Path/File access error", 76: "Path not found",
    91: "Object variable or With block variable not set",
    92: "For loop not initialized", 94: "Invalid use of Null",
    424: "Object required",
    438: "Object doesn't support this property or method",
    449: "Argument not optional", 450: "Wrong number of arguments or "
    "invalid property assignment", 1004: "Application-defined or "
    "object-defined error",
}


class VbaArray:
    """A VBA array: any number of dimensions, each with its own bounds;
    stored flat, row-major on the last index like VBA's own layout."""

    __slots__ = ("bounds", "data", "fixed", "elem_type", "auto_new")

    def __init__(self, bounds, fill=EMPTY, elem_type="variant"):
        self.bounds = [(int(lo), int(hi)) for lo, hi in bounds]
        size = 1
        for lo, hi in self.bounds:
            size *= max(0, hi - lo + 1)
        if callable(fill):
            self.data = [fill() for _ in range(size)]
        else:
            self.data = [fill] * size
        self.fixed = False
        self.elem_type = elem_type
        self.auto_new = False       # declared "As New Thing"

    @classmethod
    def from_list(cls, items, base=0):
        a = cls([(base, base + len(items) - 1)])
        a.data = list(items)
        return a

    @classmethod
    def from_grid(cls, rows, base=1):
        """A 2-D array (rows × columns) as Range.Value gives it."""
        nr = len(rows)
        nc = max((len(r) for r in rows), default=0)
        a = cls([(base, base + nr - 1), (base, base + nc - 1)])
        a.data = [r[c] if c < len(r) else EMPTY
                  for r in rows for c in range(nc)]
        return a

    @property
    def ndim(self):
        return len(self.bounds)

    def _index(self, idx):
        if len(idx) != len(self.bounds):
            raise VbaError(9)
        flat = 0
        for (lo, hi), i in zip(self.bounds, idx):
            i = to_long(i)
            if i < lo or i > hi:
                raise VbaError(9)
            flat = flat * (hi - lo + 1) + (i - lo)
        return flat

    def get(self, idx):
        return self.data[self._index(idx)]

    def set(self, idx, value):
        self.data[self._index(idx)] = value

    def lbound(self, dim=1):
        if dim < 1 or dim > len(self.bounds):
            raise VbaError(9)
        return self.bounds[dim - 1][0]

    def ubound(self, dim=1):
        if dim < 1 or dim > len(self.bounds):
            raise VbaError(9)
        return self.bounds[dim - 1][1]

    def redim(self, bounds, preserve, fill=EMPTY):
        if not preserve:
            new = VbaArray(bounds, fill, self.elem_type)
            self.bounds, self.data = new.bounds, new.data
            return
        if len(bounds) != len(self.bounds) or any(
                b[0] != o[0] for b, o in zip(bounds[:-1], self.bounds[:-1])
        ) or any(b[1] != o[1] for b, o in zip(bounds[:-1],
                                                self.bounds[:-1])):
            if len(self.bounds) > 1:
                raise VbaError(9)
        old = self
        new = VbaArray(bounds, fill, self.elem_type)
        if len(bounds) == 1:
            lo = bounds[0][0]
            for i in range(max(lo, old.bounds[0][0]),
                           min(bounds[0][1], old.bounds[0][1]) + 1):
                new.data[i - lo] = old.data[i - old.bounds[0][0]]
        else:
            import itertools
            ranges = [range(lo, hi + 1) for lo, hi in bounds[:-1]]
            last = range(bounds[-1][0],
                         min(bounds[-1][1], old.bounds[-1][1]) + 1)
            for head in itertools.product(*ranges):
                for j in last:
                    new.set(list(head) + [j], old.get(list(head) + [j]))
        self.bounds, self.data = new.bounds, new.data

    def rows(self):
        """As a list of rows (1-D → one row)."""
        if len(self.bounds) == 1:
            return [list(self.data)]
        if len(self.bounds) == 2:
            nc = self.bounds[1][1] - self.bounds[1][0] + 1
            return [self.data[i:i + nc] for i in range(0, len(self.data),
                                                         max(nc, 1))]
        raise VbaError(13)

    def __iter__(self):
        # For Each walks the elements in storage order, column by column
        # for a 2-D array like VBA (first index varies fastest).
        if len(self.bounds) == 2:
            nr = self.bounds[0][1] - self.bounds[0][0] + 1
            nc = self.bounds[1][1] - self.bounds[1][0] + 1
            for c in range(nc):
                for r in range(nr):
                    yield self.data[r * nc + c]
            return
        yield from self.data

    def copy(self):
        a = VbaArray([])
        a.bounds = list(self.bounds)
        a.data = [x.copy() if isinstance(x, (VbaArray, VbaRecord)) else x
                  for x in self.data]
        a.elem_type = self.elem_type
        return a

    def __repr__(self):
        return f"VbaArray({self.bounds}, {self.data[:10]})"


class VbaRecord:
    """An instance of a user-defined Type."""

    __slots__ = ("type_name", "fields", "spec")

    def __init__(self, type_name, fields, spec=None):
        self.type_name = type_name
        self.fields = fields
        self.spec = spec            # the Type's field list, when known

    def copy(self):
        return VbaRecord(self.type_name, {
            k: v.copy() if isinstance(v, (VbaArray, VbaRecord)) else v
            for k, v in self.fields.items()}, self.spec)


# ── coercion ─────────────────────────────────────────────────────────
def bankers(x: float) -> int:
    """Round half to even, as CInt / CLng / assignment to an Integer."""
    if isinstance(x, int):
        return x
    if math.isnan(x) or math.isinf(x):
        raise VbaError(6)
    return int(Decimal(repr(x)).quantize(Decimal(1), ROUND_HALF_EVEN))


def is_object(v):
    from .objects import VbaObject
    return isinstance(v, VbaObject)


def default_value(v):
    """An object used where a value is wanted: its default member."""
    from .objects import VbaObject
    while isinstance(v, VbaObject):
        v = v.default_get()
    return v


def parse_number(s: str):
    t = s.strip()
    if not t:
        return None
    low = t.lower()
    if low.startswith("&h"):
        try:
            return int(t[2:].rstrip("&"), 16)
        except ValueError:
            return None
    t = t.replace(",", "") if t.count(",") and "." in t else t
    if t.endswith("%"):
        try:
            return float(t[:-1]) / 100
        except ValueError:
            return None
    t = t.lstrip("$£€")
    try:
        f = float(t)
    except ValueError:
        return None
    if math.isinf(f) or math.isnan(f):
        return None
    return f


def to_number(v):
    """A Variant as a number (Empty 0, True -1, numeric text its value)."""
    v = default_value(v)
    if isinstance(v, bool):
        return -1 if v else 0
    if isinstance(v, (int, float)):
        return v
    if v is EMPTY or v is MISSING:
        return 0
    if isinstance(v, str):
        n = parse_number(v)
        if n is None:
            if v.strip().lower() in ("true", "false"):
                return -1 if v.strip().lower() == "true" else 0
            raise VbaError(13)
        return n
    if isinstance(v, _dt.datetime):
        return date_to_serial(v)
    if v is NULL:
        raise VbaError(94)
    if v is None:
        raise VbaError(91)
    raise VbaError(13)


def to_double(v) -> float:
    return float(to_number(v))


def to_long(v) -> int:
    n = to_number(v)
    return bankers(n) if isinstance(n, float) else int(n)


def to_bool(v) -> bool:
    v = default_value(v)
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        low = v.strip().lower()
        if low == "true":
            return True
        if low == "false":
            return False
    return to_number(v) != 0


def fmt_number(x) -> str:
    """A number as VBA's CStr writes it: 15 significant digits."""
    if isinstance(x, bool):
        return "True" if x else "False"
    if isinstance(x, int):
        return str(x)
    if x != x:
        return "NaN"
    if x.is_integer() and abs(x) < 1e15:
        return str(int(x))
    s = f"{x:.15G}"
    if "E" in s:
        mant, exp = s.split("E")
        if "." in mant:
            mant = mant.rstrip("0").rstrip(".")
        sign = "-" if exp.startswith("-") else "+"
        return f"{mant}E{sign}{abs(int(exp)):02d}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def to_str(v) -> str:
    v = default_value(v)
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, (int, float)):
        return fmt_number(v)
    if v is EMPTY or v is MISSING:
        return ""
    if isinstance(v, _dt.datetime):
        return format_date_default(v)
    if v is NULL:
        raise VbaError(94)
    if v is None:
        raise VbaError(91)
    if isinstance(v, VbaArray):
        raise VbaError(13)
    return str(v)


def format_date_default(d: _dt.datetime) -> str:
    has_time = (d.hour, d.minute, d.second) != (0, 0, 0)
    is_time_only = d.date() == EPOCH.date()
    if is_time_only and has_time:
        return d.strftime("%I:%M:%S %p").lstrip("0")
    s = f"{d.month}/{d.day}/{d.year}"
    if has_time:
        s += " " + d.strftime("%I:%M:%S %p").lstrip("0")
    return s


def date_to_serial(d: _dt.datetime) -> float:
    delta = d - EPOCH
    return delta.days + delta.seconds / 86400.0


def serial_to_date(x: float) -> _dt.datetime:
    return EPOCH + _dt.timedelta(days=float(x))


def to_date(v) -> _dt.datetime:
    v = default_value(v)
    if isinstance(v, _dt.datetime):
        return v
    if isinstance(v, _dt.date):
        return _dt.datetime(v.year, v.month, v.day)
    if isinstance(v, str):
        from .lexer import parse_date_literal
        d = parse_date_literal(v)
        if d is None:
            for fmt in ("%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y",
                        "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
                try:
                    return _dt.datetime.strptime(v.strip(), fmt)
                except ValueError:
                    continue
            n = parse_number(v)
            if n is None:
                raise VbaError(13)
            return serial_to_date(n)
        return d
    return serial_to_date(to_double(v))


class VbaInt(int):
    """A whole number VBA types as Integer (16-bit): a literal that fits,
    CInt, a variable declared As Integer.  Plain Python ints are Long;
    arithmetic gives Long, which only TypeName / VarType can tell."""

    __slots__ = ()


def coerce(v, typ: str):
    """*v* stored into a variable declared ``As typ``."""
    if typ in ("variant", "", None):
        if isinstance(v, (VbaArray, VbaRecord)):
            return v.copy() if isinstance(v, VbaRecord) else v
        return v
    if typ in ("integer", "long", "longlong", "longptr", "byte"):
        n = to_number(v)
        n = bankers(n) if isinstance(n, float) else int(n)
        if typ == "integer" and not -32768 <= n <= 32767:
            raise VbaError(6)
        if typ == "long" and not -2147483648 <= n <= 2147483647:
            raise VbaError(6)
        if typ == "byte" and not 0 <= n <= 255:
            raise VbaError(6)
        return VbaInt(n) if typ == "integer" else int(n)
    if typ in ("double", "single", "decimal"):
        return float(to_number(v))
    if typ == "currency":
        return round(float(to_number(v)), 4)
    if typ == "string":
        return to_str(v)
    if typ == "boolean":
        return to_bool(v)
    if typ == "date":
        return to_date(v)
    return v


def default_for(typ: str):
    if typ == "integer":
        return VbaInt(0)
    if typ in ("long", "longlong", "longptr", "byte"):
        return 0
    if typ in ("double", "single", "currency", "decimal"):
        return 0.0
    if typ == "string":
        return ""
    if typ == "boolean":
        return False
    if typ == "date":
        return EPOCH
    if typ == "variant":
        return EMPTY
    return NOTHING


def type_name(v) -> str:
    from .objects import VbaObject
    if isinstance(v, VbaObject):
        return v.type_name()
    if v is None:
        return "Nothing"
    if v is EMPTY:
        return "Empty"
    if v is NULL:
        return "Null"
    if isinstance(v, bool):
        return "Boolean"
    if isinstance(v, VbaInt):
        return "Integer"
    if isinstance(v, int):
        return "Long"
    if isinstance(v, float):
        return "Double"
    if isinstance(v, str):
        return "String"
    if isinstance(v, _dt.datetime):
        return "Date"
    if isinstance(v, VbaArray):
        return "Variant()"
    if isinstance(v, VbaRecord):
        return v.type_name
    if isinstance(v, VbaCvErr):
        return "Error"
    return "Object"


class VbaCvErr:
    """A cell error value (#N/A …) as CVErr gives it."""

    __slots__ = ("code",)
    NAMES = {2007: "#DIV/0!", 2029: "#NAME?", 2042: "#N/A", 2036: "#NUM!",
             2023: "#REF!", 2015: "#VALUE!", 2000: "#NULL!"}

    def __init__(self, code):
        self.code = int(code)

    def __str__(self):
        return self.NAMES.get(self.code, f"Error {self.code}")

    @classmethod
    def from_text(cls, text):
        for code, name in cls.NAMES.items():
            if name == text:
                return cls(code)
        return None


# Enums of the VBA, Excel and Office libraries: "As VbDayOfWeek",
# "As XlDirection", "As MsoTriState" are Longs
_VBA_ENUMS = frozenset((
    "vbappwinstyle", "vbcalendar", "vbcalltype", "vbcomparemethod",
    "vbdatetimeformat", "vbdayofweek", "vbfileattribute",
    "vbfirstweekofyear", "vbimestatus", "vbmsgboxresult", "vbmsgboxstyle",
    "vbqueryclose", "vbstrconv", "vbtristate", "vbvartype"))


def is_library_enum(t):
    return t in _VBA_ENUMS or t.startswith(("xl", "mso"))
