"""Excel VBA macros in kSheet, without Qt.

- :mod:`extract` reads the modules out of an .xlsm / .xls file;
- :mod:`lexer` and :mod:`parser` turn VBA source into a syntax tree;
- :mod:`interp`, :mod:`builtins`, :mod:`values`, :mod:`objects` run it;
- :mod:`excel` and :mod:`excel_range` are Excel's object model
  (Application, Workbook, Worksheet, Range…) over a :class:`excel.Host`;
- :mod:`engine_host` is that host for the Qt-free ``core.engine``.

Typical use::

    interp = make_interpreter(read_macros("book.xlsm"), host)
    interp.run("Macro1")

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from typing import List

from .extract import VbaFormatError, VbaModule, read_macros  # noqa: F401
from .lexer import VbaSyntaxError  # noqa: F401
from .values import VbaError  # noqa: F401


def macro_names(modules: List[VbaModule]) -> List[str]:
    """The macros Excel's Macros dialog would list (no code is run)."""
    from .interp import Interpreter
    try:
        return Interpreter(modules).macros()
    except Exception:
        return []


def compile_errors(modules: List[VbaModule]):
    """[(module name, VbaSyntaxError)] for modules that do not parse."""
    from .interp import check_syntax
    out = []
    for m in modules:
        err = check_syntax(m.code, m.name, m.kind)
        if err is not None:
            out.append((m.name, err))
    return out


def make_interpreter(modules, host, debug_print=None, abort_check=None):
    """An interpreter for *modules* whose Excel objects work on *host*."""
    from .excel import Application
    from .interp import Interpreter
    app = Application(host)
    interp = Interpreter(modules, app=app, host_print=debug_print,
                         abort_check=abort_check)
    app.listen()                        # events, now the code is known
    return interp


# ── VBA Functions called from cell formulas (Excel's UDFs) ───────────
def _to_vba(v):
    """A formula value as VBA sees it: a range becomes a 1-based array."""
    from ..values import BLANK, Range
    from .values import EMPTY, VbaArray
    if isinstance(v, Range):
        grid = [[EMPTY if x is BLANK else x for x in row] for row in v.grid]
        return VbaArray.from_grid(grid)
    if v is BLANK:
        return EMPTY
    return v


def _to_cell(v):
    """A VBA result as a formula value (errors become Excel's codes)."""
    from .values import EMPTY, NULL, VbaArray, VbaCvErr, default_value
    v = default_value(v)
    if isinstance(v, VbaArray):
        vals = list(v.data)
        v = vals[0] if vals else EMPTY
    if isinstance(v, VbaCvErr):
        raise _CellError(VbaCvErr.NAMES.get(v.code, "#VALUE!"))
    if v is EMPTY or v is None:
        return 0
    if v is NULL:
        raise _CellError("#VALUE!")
    if isinstance(v, bool):
        return v
    if hasattr(v, "toordinal") or hasattr(v, "timestamp"):
        from .values import to_double
        return to_double(v)
    return v


class _CellError(ValueError):
    """A VBA Function's error value; a formula shows it as #VALUE!."""


def udf(get_interp, name):
    """A Python callable for VBA Function *name*, for a formula namespace.
    *get_interp* returns the interpreter to run it in."""
    def call(*args):
        interp = get_interp()
        try:
            return _to_cell(interp.call_function(
                name, [_to_vba(a) for a in args]))
        except VbaError as exc:
            raise ValueError(f"#VALUE! ({exc})") from None
    call.__name__ = name
    call.__doc__ = f"VBA Function {name} of this workbook"
    call.vba_udf = True
    return call


def install_udfs(ns, ns_lower, names, get_interp, previous=()):
    """Put VBA Functions *names* into a formula namespace (``ns`` and its
    lower-case index), replacing those installed before (*previous*);
    never over a built-in function.  Returns the names installed."""
    for up in previous:
        obj = ns.get(up)
        if getattr(obj, "vba_udf", False):
            for key in [k for k, o in ns.items() if o is obj]:
                del ns[key]
            for key in [k for k, v in ns_lower.items()
                        if v not in ns]:
                del ns_lower[key]
    done = set()
    for name in names:
        up = name.upper()
        existing = ns.get(up)
        if existing is not None and not getattr(existing, "vba_udf", False):
            continue
        fn = udf(get_interp, name)
        ns[name] = fn
        ns[up] = fn
        ns_lower.setdefault(name.lower(), name)
        done.add(up)
    return done
