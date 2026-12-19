# KherveSheet — the macro recorder's VBA writer (no Qt)
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Turn what changed on a sheet into the VBA Excel's recorder writes.

The desktop records by comparing the sheet before and after each step
on the undo stack.  This module gets the two states as plain data and
writes the statements: cell values and formulas, formats, borders,
column widths, row heights and merges.

State of one sheet (every key optional)::

    {"cells":   {(r, c): source},          # what was typed, "=…" formulas
     "fmt":     {(r, c): {prop: value}},   # see FORMAT_PROPS
     "widths":  {c: chars}, "heights": {r: points},
     "merges":  {(r1, c1, r2, c2)},
     "default_width": chars, "default_height": points}

A ``Ref`` says how a range is written: absolute (``Range("B2:C4")``) or
relative to the cell that was active when recording began
(``ActiveCell.Offset(1, 0).Resize(3, 2)``), as Excel's
*Use Relative References* does.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

from ..refs import col_index_to_letter
from .r1c1 import a1_to_r1c1

Rect = Tuple[int, int, int, int]

#: The cell-format properties the recorder knows, and their reset value.
FORMAT_PROPS = ("bold", "italic", "underline", "font_size", "font_family",
                "font_color", "bg", "wrap_text", "halign", "nf")
SIDES = ("top", "bottom", "left", "right")
_EDGE = {"top": "xlEdgeTop", "bottom": "xlEdgeBottom",
         "left": "xlEdgeLeft", "right": "xlEdgeRight"}
_HALIGN = {"left": "xlLeft", "center": "xlCenter", "right": "xlRight",
           None: "xlGeneral"}
#: Qt pen style → Excel LineStyle
_LINE = {1: "xlContinuous", 2: "xlDash", 3: "xlDot", 4: "xlDashDot",
         5: "xlDashDotDot"}
_NUMBER = re.compile(r"^-?(?:[1-9]\d*|0)(?:\.\d+)?$")


# ── literals ──────────────────────────────────────────────────────────
def text_literal(s: str) -> str:
    """A VBA string literal; line breaks become ``& vbLf &``."""
    parts = str(s).replace("\r\n", "\n").split("\n")
    return " & vbLf & ".join('"' + p.replace('"', '""') + '"'
                             for p in parts)


def number_literal(x) -> str:
    x = float(x)
    if x.is_integer() and abs(x) < 1e15:
        return str(int(x))
    return repr(x)


def rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"RGB({r}, {g}, {b})"


# ── ranges ────────────────────────────────────────────────────────────
def address(r1, c1, r2=None, c2=None) -> str:
    a = f"{col_index_to_letter(c1)}{r1 + 1}"
    if r2 is None or (r2, c2) == (r1, c1):
        return a
    return f"{a}:{col_index_to_letter(c2)}{r2 + 1}"


class Ref:
    """How ranges are written: absolute, or relative to *base*."""

    def __init__(self, base: Optional[Tuple[int, int]] = None):
        self.base = base

    @property
    def relative(self) -> bool:
        return self.base is not None

    def range(self, r1, c1, r2, c2) -> str:
        if not self.relative:
            return f'Range("{address(r1, c1, r2, c2)}")'
        dr, dc = r1 - self.base[0], c1 - self.base[1]
        out = "ActiveCell" if (dr, dc) == (0, 0) else \
            f"ActiveCell.Offset({dr}, {dc})"
        if (r2, c2) != (r1, c1):
            out += f".Resize({r2 - r1 + 1}, {c2 - c1 + 1})"
        return out

    def columns(self, c1, c2) -> str:
        if not self.relative:
            return (f'Columns("{col_index_to_letter(c1)}:'
                    f'{col_index_to_letter(c2)}")')
        return self.range(self.base[0], c1, self.base[0], c2) + \
            ".EntireColumn"

    def rows(self, r1, r2) -> str:
        if not self.relative:
            return f'Rows("{r1 + 1}:{r2 + 1}")'
        return self.range(r1, self.base[1], r2, self.base[1]) + \
            ".EntireRow"


def rectangles(cells: Iterable[Tuple[int, int]], horizontal=True,
               vertical=True) -> List[Rect]:
    """Cover *cells* with few rectangles: runs along each row, then the
    runs stacked where rows repeat the same span."""
    cells = sorted(set(cells))
    runs: List[Rect] = []
    for r, c in cells:
        last = runs[-1] if runs else None
        if horizontal and last and last[0] == r and last[3] == c - 1:
            runs[-1] = (r, last[1], r, c)
        else:
            runs.append((r, c, r, c))
    if not vertical:
        return runs
    out: List[Rect] = []
    open_: Dict[Tuple[int, int], int] = {}      # (c1, c2) → index in out
    for r1, c1, r2, c2 in sorted(runs, key=lambda x: (x[0], x[1])):
        i = open_.get((c1, c2))
        if i is not None and out[i][2] == r1 - 1:
            o = out[i]
            out[i] = (o[0], o[1], r2, o[3])
        else:
            open_[(c1, c2)] = len(out)
            out.append((r1, c1, r2, c2))
    return sorted(out)


def _group(changes: Dict[Tuple[int, int], object], **kw):
    """{key: [rects]} for cells that share a change."""
    by: Dict[object, list] = {}
    for cell, key in changes.items():
        by.setdefault(key, []).append(cell)
    return [(rect, key) for key, cells in by.items()
            for rect in rectangles(cells, **kw)]


# ── cell contents ─────────────────────────────────────────────────────
def _content_key(source: str, r: int, c: int):
    if not source:
        return ("clear",)
    if source.startswith("="):
        return ("formula", a1_to_r1c1(source, r, c))
    if _NUMBER.match(source):
        return ("value", number_literal(source))
    return ("value", text_literal(source))


def cell_lines(old: Dict, new: Dict, ref: Ref) -> List[str]:
    changes = {}
    for cell in set(old) | set(new):
        a, b = old.get(cell, ""), new.get(cell, "")
        if a != b:
            changes[cell] = _content_key(b, *cell)
    lines = []
    for (r1, c1, r2, c2), key in sorted(_group(changes)):
        target = ref.range(r1, c1, r2, c2)
        if key[0] == "clear":
            lines.append(f"{target}.ClearContents")
        elif key[0] == "value":
            lines.append(f"{target}.Value = {key[1]}")
        elif (r1, c1) == (r2, c2) and not ref.relative:
            lines.append(f"{target}.Formula = "
                         f"{text_literal(new[(r1, c1)])}")
        else:
            lines.append(f"{target}.FormulaR1C1 = {text_literal(key[1])}")
    return lines


# ── formats ───────────────────────────────────────────────────────────
def _norm(prop, v):
    if prop in ("bold", "italic", "underline", "wrap_text"):
        return bool(v)
    if prop == "nf" and v in (None, "", "General"):
        return None
    return v


def _prop_line(prop, v) -> str:
    if prop == "bold":
        return f".Font.Bold = {bool(v)}"
    if prop == "italic":
        return f".Font.Italic = {bool(v)}"
    if prop == "underline":
        return ".Font.Underline = " + ("xlUnderlineStyleSingle" if v
                                       else "xlUnderlineStyleNone")
    if prop == "font_size":
        return f".Font.Size = {number_literal(v or 11)}"
    if prop == "font_family":
        return f".Font.Name = {text_literal(v or 'Calibri')}"
    if prop == "font_color":
        return f".Font.Color = {rgb(v)}" if v else \
            ".Font.ColorIndex = xlAutomatic"
    if prop == "bg":
        return f".Interior.Color = {rgb(v)}" if v else \
            ".Interior.Pattern = xlNone"
    if prop == "wrap_text":
        return f".WrapText = {bool(v)}"
    if prop == "halign":
        return f".HorizontalAlignment = {_HALIGN.get(v, 'xlGeneral')}"
    if prop == "nf":
        return f".NumberFormat = {text_literal(v or 'General')}"
    raise KeyError(prop)


def _with(target: str, body: List[str]) -> List[str]:
    if len(body) == 1:
        return [target + body[0]]
    return [f"With {target}"] + ["    " + b for b in body] + ["End With"]


def _border_body(spec) -> List[str]:
    if not spec:
        return [".LineStyle = xlNone"]
    weight, color, line = spec
    w = "xlThin" if weight <= 1 else ("xlMedium" if weight <= 2
                                      else "xlThick")
    body = [f".LineStyle = {_LINE.get(line, 'xlContinuous')}",
            f".Weight = {w}"]
    if color and color.lower() not in ("#000000", "#000"):
        body.append(f".Color = {rgb(color)}")
    return body


def format_lines(old: Dict, new: Dict, ref: Ref) -> List[str]:
    props: Dict[Tuple[int, int], tuple] = {}
    cleared: Dict[Tuple[int, int], tuple] = {}
    edges: Dict[str, Dict[Tuple[int, int], object]] = {s: {} for s in SIDES}
    for cell in set(old) | set(new):
        a, b = old.get(cell) or {}, new.get(cell) or {}
        if a == b:
            continue
        if not b:
            cleared[cell] = ("clear",)
            continue
        delta = tuple((p, _norm(p, b.get(p))) for p in FORMAT_PROPS
                      if _norm(p, a.get(p)) != _norm(p, b.get(p)))
        if delta:
            props[cell] = delta
        for side in SIDES:
            k = "b_" + side
            if a.get(k) != b.get(k):
                edges[side][cell] = b.get(k)
    lines: List[str] = []
    for (r1, c1, r2, c2), _k in sorted(_group(cleared)):
        lines.append(f"{ref.range(r1, c1, r2, c2)}.ClearFormats")
    for (r1, c1, r2, c2), delta in sorted(_group(props)):
        lines += _with(ref.range(r1, c1, r2, c2),
                       [_prop_line(p, v) for p, v in delta])
    for side in SIDES:
        # Excel's xlEdgeTop of a range is only its outer edge: keep top
        # and bottom to single rows, left and right to single columns,
        # where the edge is every cell's.
        across = side in ("top", "bottom")
        for (r1, c1, r2, c2), spec in sorted(
                _group(edges[side], horizontal=across,
                       vertical=not across),
                key=lambda x: x[0]):
            lines += _with(f"{ref.range(r1, c1, r2, c2)}"
                           f".Borders({_EDGE[side]})", _border_body(spec))
    return lines


# ── widths, heights, merges ───────────────────────────────────────────
def _runs(changes: Dict[int, float]) -> List[Tuple[int, int, float]]:
    out: List[Tuple[int, int, float]] = []
    for i in sorted(changes):
        v = changes[i]
        if out and out[-1][1] == i - 1 and out[-1][2] == v:
            out[-1] = (out[-1][0], i, v)
        else:
            out.append((i, i, v))
    return out


def size_lines(old: Dict, new: Dict, default, ref: Ref, axis: str):
    changes = {i: new.get(i, default) for i in set(old) | set(new)
               if old.get(i, default) != new.get(i, default)}
    lines = []
    for a, b, v in _runs(changes):
        if axis == "col":
            lines.append(f"{ref.columns(a, b)}.ColumnWidth = "
                         f"{number_literal(round(v, 2))}")
        else:
            lines.append(f"{ref.rows(a, b)}.RowHeight = "
                         f"{number_literal(round(v, 2))}")
    return lines


def merge_lines(old: set, new: set, ref: Ref) -> List[str]:
    lines = [f"{ref.range(*m)}.UnMerge" for m in sorted(old - new)]
    lines += [f"{ref.range(*m)}.Merge" for m in sorted(new - old)]
    return lines


def sheet_lines(old: Dict, new: Dict, ref: Ref) -> List[str]:
    """Every statement that turns sheet state *old* into *new*."""
    lines = cell_lines(old.get("cells", {}), new.get("cells", {}), ref)
    lines += merge_lines(set(old.get("merges", ())),
                         set(new.get("merges", ())), ref)
    lines += format_lines(old.get("fmt", {}), new.get("fmt", {}), ref)
    lines += size_lines(old.get("widths", {}), new.get("widths", {}),
                        new.get("default_width", 8.43), ref, "col")
    lines += size_lines(old.get("heights", {}), new.get("heights", {}),
                        new.get("default_height", 15.0), ref, "row")
    return lines


# ── the procedure ─────────────────────────────────────────────────────
def procedure(name: str, body: List[str], description: str = "",
              shortcut: str = "") -> str:
    """The Sub as Excel's recorder lays it out."""
    head = [f"Sub {name}()", "'", f"' {name} Macro"]
    for line in (description or "").splitlines():
        head.append(f"' {line}")
    if shortcut:
        head += ["'", f"' Keyboard Shortcut: {shortcut}"]
    head.append("'")
    return "\n".join(head + ["    " + b for b in body] +
                     ["End Sub"]) + "\n"


_SHORTCUT = re.compile(r"^\s*'\s*Keyboard Shortcut:\s*(Ctrl\+(?:Shift\+)?"
                       r"[A-Za-z])\s*$", re.I | re.M)
_SUB = re.compile(r"^\s*(?:Public\s+)?Sub\s+(\w+)\s*\(\s*\)", re.I | re.M)


def shortcuts(code: str) -> Dict[str, str]:
    """{"Ctrl+Shift+A": "Macro1"} from the ``' Keyboard Shortcut:``
    comments the recorder writes under a Sub's name."""
    out: Dict[str, str] = {}
    subs = [(m.start(), m.group(1)) for m in _SUB.finditer(code)]
    for m in _SHORTCUT.finditer(code):
        owner = None
        for pos, name in subs:
            if pos < m.start():
                owner = name
        if owner:
            key = m.group(1)
            parts = key.split("+")
            out["+".join(p.capitalize() if len(p) > 1 else p.upper()
                         for p in parts)] = owner
    return out
