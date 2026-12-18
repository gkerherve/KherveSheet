"""A1 ↔ R1C1 references, as Range.FormulaR1C1 and recorded macros use.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

from ..refs import col_index_to_letter, letter_to_col_index

_PART = r"(?:\[(-?\d+)\]|(\d+))?"
_RC = re.compile(r"(?<![A-Za-z0-9_.$])R" + _PART + r"C" + _PART +
                 r"(?![A-Za-z0-9_(])", re.I)
_R = re.compile(r"(?<![A-Za-z0-9_.$])R" + _PART + r"(?![A-Za-z0-9_(\[])",
                re.I)
_C = re.compile(r"(?<![A-Za-z0-9_.$])C" + _PART + r"(?![A-Za-z0-9_(\[])",
                re.I)


def _strings_apart(formula, fn):
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    return "".join(p if i % 2 else fn(p) for i, p in enumerate(parts))


def _axis(rel, absolute, here):
    """(index 0-based, is absolute) of one R or C part."""
    if absolute is not None:
        return int(absolute) - 1, True
    return here + (int(rel) if rel is not None else 0), False


def r1c1_to_a1(formula: str, row: int, col: int) -> str:
    """*formula* in R1C1 notation, written in A1 for the cell (row, col)
    (0-based)."""
    def cell(m):
        r, ra = _axis(m.group(1), m.group(2), row)
        c, ca = _axis(m.group(3), m.group(4), col)
        if r < 0 or c < 0:
            return "#REF!"
        return (("$" if ca else "") + col_index_to_letter(c) +
                ("$" if ra else "") + str(r + 1))

    def whole(m, is_row, text):
        idx, ab = _axis(m.group(1), m.group(2),
                        row if is_row else col)
        if idx < 0:
            return "#REF!"
        name = str(idx + 1) if is_row else col_index_to_letter(idx)
        name = ("$" if ab else "") + name
        start, end = m.start(), m.end()
        in_range = (start > 0 and text[start - 1] == ":") or \
            (end < len(text) and text[end:end + 1] == ":")
        return name if in_range else f"{name}:{name}"

    def one(m):
        if m.group("rc"):
            return cell(_RC.match(m.group(0)))
        if m.group("r"):
            return whole(_wrap(m, _R), True, m.string)
        return whole(_wrap(m, _C), False, m.string)

    return _strings_apart(formula, lambda t: _ANY.sub(one, t))


class _Shifted:
    """A sub-match whose start/end are those of the outer match."""

    def __init__(self, inner, outer):
        self._inner, self._outer = inner, outer

    def group(self, i):
        return self._inner.group(i)

    def start(self):
        return self._outer.start()

    def end(self):
        return self._outer.end()


def _wrap(m, rx):
    return _Shifted(rx.match(m.group(0)), m)


_ANY = re.compile("(?P<rc>" + _RC.pattern + ")|(?P<r>" + _R.pattern +
                  ")|(?P<c>" + _C.pattern + ")", re.I)


_A1 = re.compile(r"(?<![A-Za-z0-9_.!])(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7})"
                 r"(?![A-Za-z0-9_(])")


def a1_to_r1c1(formula: str, row: int, col: int) -> str:
    """*formula* in A1 notation, written in R1C1 for the cell (row, col)."""
    def cell(m):
        c = letter_to_col_index(m.group(2).upper())
        r = int(m.group(4)) - 1
        if m.group(3):
            rs = f"R{r + 1}"
        else:
            rs = "R" if r == row else f"R[{r - row}]"
        if m.group(1):
            cs = f"C{c + 1}"
        else:
            cs = "C" if c == col else f"C[{c - col}]"
        return rs + cs
    return _strings_apart(formula, lambda t: _A1.sub(cell, t))
