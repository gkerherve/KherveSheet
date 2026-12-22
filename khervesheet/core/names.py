"""Defined names (Excel's Name Manager): a word that stands for a range,
a constant or a formula — ``=Price*TaxRate``, ``Range("Countries")``.

A workbook keeps them in ``defined_names``: lower-case name →
``(name, refers_to)``, *refers_to* as Excel writes it
(``=Sheet1!$B$2:$B$9``, ``=0.2``).  Formulas keep the names as typed;
``expand`` puts the reference in when a formula is evaluated and when
its dependencies are worked out, as ``tables.expand`` does for tables.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

from .refs import XREF_PATTERN, quote_sheet_name

#: What Excel accepts as a name: no cell address, no R1C1, no blanks.
_VALID = re.compile(r"[^\W\d][\w.\\]*\Z")
_ADDRESS = re.compile(r"\$?[A-Za-z]{1,3}\$?\d{1,7}\Z|[RrCc]\Z|"
                      r"[Rr]\d+[Cc]\d+\Z")
#: Text in quotes, a sheet name before "!", or a word.
_TOKEN = re.compile(r'"(?:[^"]|"")*"|\'[^\']+\'\s*!|[^\W\d][\w.]*\s*!|'
                    r"(?<![\w.$\[@#])[^\W\d][\w.]*(?![\w.]|\s*[(\[!:])")


def valid(name: str) -> bool:
    return bool(_VALID.match(name or "")) and not _ADDRESS.match(name) \
        and name.lower() not in ("true", "false")


def normalise(refers) -> str:
    """*refers* with its leading "=" (``Sheet1!A1`` → ``=Sheet1!A1``)."""
    text = str(refers).strip()
    return text if text.startswith("=") else "=" + text


def expand(formula: str, names: dict, sheet_name: str = "",
           _depth: int = 0) -> str:
    """*formula* with every defined name replaced by what it refers to.
    References to *sheet_name* lose their sheet, so dependencies on the
    formula's own sheet are tracked like typed ones."""
    if not names or not formula or not formula.startswith("=") or \
            _depth > 8:
        return formula

    def one(m):
        word = m.group(0)
        if word[0] in "\"'" or word.endswith("!"):
            return word
        hit = names.get(word.lower())
        if hit is None:
            return word
        body = expand(normalise(hit[1]), names, sheet_name, _depth + 1)[1:]
        body = _local(body, sheet_name)
        plain = re.fullmatch(r"[\w$:.!']+", body)
        return body if plain else f"({body})"
    return "=" + _TOKEN.sub(one, formula[1:])


def _local(body: str, sheet_name: str) -> str:
    if not sheet_name:
        return body

    def one(m):
        name = m.group(1) or m.group(2)
        return m.group(3) if name.lower() == sheet_name.lower() \
            else m.group(0)
    return XREF_PATTERN.sub(one, body)


def shift(names: dict, sheet_name: str, axis: str, at: int, n: int) -> bool:
    """Rows ("row") or columns ("col") were inserted (*n* > 0) or deleted
    (*n* < 0) at 0-based *at* on *sheet_name*: move the names' ranges."""
    from .refs import col_index_to_letter, letter_to_col_index
    changed = False

    def moved(i, last):
        if n > 0:
            return i + n if i >= at else i
        if i >= at - n:
            return i + n
        if i >= at:                         # inside the deleted block
            return at - 1 if last else at
        return i

    def ref(m):
        if (m.group(1) or m.group(2) or "").lower() != sheet_name.lower():
            return m.group(0)
        ends = [re.fullmatch(r"\s*(\$?)([A-Za-z]{1,3})(\$?)(\d+)\s*", e)
                for e in m.group(3).split(":")]
        pts = []
        for k, e in enumerate(ends):
            r, c = int(e.group(4)) - 1, letter_to_col_index(e.group(2))
            last = k == len(ends) - 1 and len(ends) > 1
            if axis == "row":
                r = moved(r, last)
            else:
                c = moved(c, last)
            pts.append((e, r, c))
        if any(r < 0 or c < 0 for _e, r, c in pts) or \
                pts[-1][1] < pts[0][1] or pts[-1][2] < pts[0][2]:
            return "#REF!"
        text = ":".join(f"{e.group(1)}{col_index_to_letter(c)}"
                        f"{e.group(3)}{r + 1}" for e, r, c in pts)
        return f"{quote_sheet_name(sheet_name)}!{text}"

    for key, (name, refers) in list(names.items()):
        new = XREF_PATTERN.sub(ref, refers)
        if new != refers:
            names[key] = (name, new)
            changed = True
    return changed


def rename_sheet(names: dict, old: str, new: str) -> None:
    for key, (name, refers) in list(names.items()):
        names[key] = (name, XREF_PATTERN.sub(
            lambda m: f"{quote_sheet_name(new)}!{m.group(3)}"
            if (m.group(1) or m.group(2)).lower() == old.lower()
            else m.group(0), refers))


def refresh(sheets) -> None:
    """Work out again every formula holding a word that is not a function
    or a cell: one that may be a defined name."""
    from .python import is_python_source
    for s in sheets:
        hit = [k for k, f in list(s._cell_formulas.items())
               if not is_python_source(f) and any(
                   m.group(0)[0] not in "\"'" and
                   not m.group(0).endswith("!") and
                   not _ADDRESS.match(m.group(0))
                   for m in _TOKEN.finditer(f[1:]))]
        for r, c in hit:
            s._register_deps(r, c, s._cell_formulas[(r, c)])
        for r, c in hit:
            s._reeval_formula_cell(r, c)
        if hit:
            s._recalc_from_seeds(hit)


def to_list(names: dict) -> list:
    return [[n, r] for n, r in names.values()]


def from_list(items) -> dict:
    return {str(n).lower(): (str(n), normalise(r)) for n, r in items or ()}


def from_openpyxl(book) -> dict:
    """The names of an openpyxl workbook that a formula can use (not
    print areas and other built-in ones)."""
    found = []
    for scope in [getattr(book, "defined_names", None)] + [
            getattr(ws, "defined_names", None) for ws in book.worksheets]:
        for name, dn in dict(scope or {}).items():
            text = getattr(dn, "attr_text", None)
            if text and not name.startswith("_xlnm") and valid(name) and \
                    not getattr(dn, "hidden", False) and \
                    "#REF!" not in text and "[" not in text:
                found.append((name, text))
    return from_list(found)


def into_openpyxl(names: dict, book) -> None:
    from openpyxl.workbook.defined_name import DefinedName
    for name, refers in names.values():
        book.defined_names[name] = DefinedName(name, attr_text=refers[1:])


__all__ = ["valid", "refresh", "normalise", "expand", "shift", "rename_sheet",
           "to_list", "from_list", "from_openpyxl", "into_openpyxl"]
