"""Excel tables (ListObjects) without Qt: the table model, its look, and
structured references (``Table1[Sales]``, ``[@Qty]``, ``Table1[#All]``)
turned into the plain A1 ranges the formula compiler reads.

A table is a rectangle on one sheet: an optional header row (its cells
name the columns), the data body, and an optional totals row.  Rows and
columns are 0-based and the rectangle includes the header and totals.
Table names are unique in the workbook, compared without case.

A formula keeps its structured references as typed; they are expanded
each time it is evaluated or its dependencies are registered, so a
table that grows, shrinks or renames a column carries its formulas
along (``expand``).  Hosts give every sheet a ``_tables`` list and the
workbook an ``all_tables()`` → ``[(sheet, sheet_name, table)]``.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .refs import col_index_to_letter, quote_sheet_name

DEFAULT_STYLE = "TableStyleMedium2"


@dataclass
class Table:
    name: str
    r1: int
    c1: int
    r2: int
    c2: int
    header: bool = True
    totals: bool = False
    style: str = DEFAULT_STYLE
    banded_rows: bool = True
    banded_cols: bool = False
    first_col: bool = False
    last_col: bool = False
    filter_button: bool = True
    columns: List[str] = field(default_factory=list)
    #: column name (lower case) → totals function: sum, average, count,
    #: countnums, max, min, stddev, var, none, custom
    totals_fn: Dict[str, str] = field(default_factory=dict)
    totals_label: Dict[str, str] = field(default_factory=dict)
    comment: str = ""
    #: the AutoFilter: column name (lower case) → the values (shown
    #: text, BLANK for empty cells) whose rows it hides
    filters: Dict[str, List[str]] = field(default_factory=dict)

    # ── geometry ─────────────────────────────────────────────────────
    @property
    def body_r1(self) -> int:
        return self.r1 + (1 if self.header else 0)

    @property
    def body_r2(self) -> int:
        return self.r2 - (1 if self.totals else 0)

    @property
    def row_count(self) -> int:
        """Data rows (Excel's ListRows.Count); may be 0."""
        return max(0, self.body_r2 - self.body_r1 + 1)

    @property
    def col_count(self) -> int:
        return self.c2 - self.c1 + 1

    def contains(self, r: int, c: int) -> bool:
        return self.r1 <= r <= self.r2 and self.c1 <= c <= self.c2

    def in_body(self, r: int, c: int) -> bool:
        return (self.body_r1 <= r <= self.body_r2
                and self.c1 <= c <= self.c2)

    def column_index(self, name) -> Optional[int]:
        """0-based position of a column by name (case ignored)."""
        key = str(name).strip().lower()
        for i, n in enumerate(self.columns):
            if n.lower() == key:
                return i
        for i, n in enumerate(self.columns):
            if n.strip().lower() == key:
                return i
        return None

    def ref(self) -> str:
        """The whole table as an A1 range (no sheet)."""
        return a1_range(self.r1, self.c1, self.r2, self.c2)

    # ── storage ──────────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {"name": self.name, "r1": self.r1, "c1": self.c1,
                "r2": self.r2, "c2": self.c2, "header": self.header,
                "totals": self.totals, "style": self.style,
                "banded_rows": self.banded_rows,
                "banded_cols": self.banded_cols,
                "first_col": self.first_col, "last_col": self.last_col,
                "filter_button": self.filter_button,
                "columns": list(self.columns),
                "totals_fn": dict(self.totals_fn),
                "totals_label": dict(self.totals_label),
                "comment": self.comment,
                "filters": {k: list(v) for k, v in self.filters.items()}}

    @classmethod
    def from_dict(cls, d: dict) -> "Table":
        t = cls(name=str(d["name"]), r1=int(d["r1"]), c1=int(d["c1"]),
                r2=int(d["r2"]), c2=int(d["c2"]))
        for key in ("header", "totals", "banded_rows", "banded_cols",
                    "first_col", "last_col", "filter_button"):
            if key in d:
                setattr(t, key, bool(d[key]))
        t.style = d.get("style", DEFAULT_STYLE) or ""
        t.columns = [str(x) for x in d.get("columns", [])]
        t.totals_fn = {str(k): str(v) for k, v in
                       (d.get("totals_fn") or {}).items()}
        t.totals_label = {str(k): str(v) for k, v in
                          (d.get("totals_label") or {}).items()}
        t.comment = d.get("comment", "") or ""
        t.filters = {str(k): [str(x) for x in v] for k, v in
                     (d.get("filters") or {}).items() if v}
        fix_column_count(t)
        return t

    def copy(self) -> "Table":
        return Table.from_dict(self.to_dict())


def a1(r: int, c: int, absolute=False) -> str:
    d = "$" if absolute else ""
    return f"{d}{col_index_to_letter(c)}{d}{r + 1}"


def a1_range(r1, c1, r2, c2, absolute=False) -> str:
    if (r1, c1) == (r2, c2):
        return a1(r1, c1, absolute)
    return f"{a1(r1, c1, absolute)}:{a1(r2, c2, absolute)}"


# ── names ────────────────────────────────────────────────────────────
_VALID_NAME = re.compile(r"[A-Za-z_\\][A-Za-z0-9_.\\]*")
_CELL_LIKE = re.compile(r"(?i)[A-Z]{1,3}\d+|R\d*C\d*|[RC]")


def valid_name(name: str) -> bool:
    """Excel's rule for a table name: a letter, _ or \\ first; letters,
    digits, _ . \\ after; not a cell address; at most 255 characters."""
    return bool(name and len(name) <= 255 and _VALID_NAME.fullmatch(name)
                and not _CELL_LIKE.fullmatch(name))


def unique_name(taken, base="Table") -> str:
    low = {n.lower() for n in taken}
    i = 1
    while f"{base}{i}".lower() in low:
        i += 1
    return f"{base}{i}"


def unique_columns(raw) -> List[str]:
    """Column names from header texts: blanks become Column1, Column2 …
    and a repeated name gets 2, 3 … appended (as Excel does)."""
    out: List[str] = []
    low = set()
    for i, text in enumerate(raw):
        name = str(text if text is not None else "").replace("\n", " ")
        if not name.strip():
            n = i + 1
            name = f"Column{n}"
            while name.lower() in low:
                n += 1
                name = f"Column{n}"
        if name.lower() in low:
            base, n = name, 2
            while f"{base}{n}".lower() in low:
                n += 1
            name = f"{base}{n}"
        out.append(name)
        low.add(name.lower())
    return out


def fix_column_count(t: Table) -> None:
    n = t.col_count
    if len(t.columns) < n:
        t.columns = unique_columns(
            list(t.columns) + [""] * (n - len(t.columns)))
    elif len(t.columns) > n:
        t.columns = t.columns[:n]


def sync_columns(t: Table, text_of) -> bool:
    """Refresh the column names from the header cells (``text_of(r, c)``);
    True when one changed."""
    if not t.header:
        fix_column_count(t)
        return False
    new = unique_columns(text_of(t.r1, c) for c in range(t.c1, t.c2 + 1))
    if new != t.columns:
        old = {n.lower(): new[i] for i, n in enumerate(t.columns)
               if i < len(new)}
        t.totals_fn = {old.get(k, k).lower(): v
                       for k, v in t.totals_fn.items()}
        t.totals_label = {old.get(k, k).lower(): v
                          for k, v in t.totals_label.items()}
        t.filters = {old.get(k, k).lower(): v
                     for k, v in t.filters.items()}
        t.columns = new
        return True
    return False


def filter_box(t: Table):
    """The rows and columns a table's AutoFilter covers (header row
    first, totals row out), or None when it shows no filter buttons."""
    if not (t.header and t.filter_button):
        return None
    return t.r1, t.c1, t.body_r2, t.c2


def filter_hidden(t: Table) -> Dict[int, set]:
    """The table's filter as sheet column → hidden values."""
    out = {}
    for key, vals in t.filters.items():
        i = t.column_index(key)
        if i is not None and vals:
            out[t.c1 + i] = set(vals)       # matched with filter_key
    return out


BLANK = "(Blanks)"


def filter_key(v: str):
    """How a filter compares values: numbers by value (2 = 2.00 =
    2.0E+00), text without case (Excel)."""
    v = str(v).strip()
    try:
        return ("n", float(v.replace(",", "")))
    except ValueError:
        return ("t", v.lower())


def column_texts(t: Table, i: int, text_of) -> list:
    """The distinct shown values of column *i*'s data, BLANK for empty."""
    out = []
    for r in range(t.body_r1, t.body_r2 + 1):
        v = text_of(r, t.c1 + i) or BLANK
        if v not in out:
            out.append(v)
    return out


def shown_values(t: Table, text_of) -> Dict[int, list]:
    """The filter as .xlsx keeps it: column index → the values shown."""
    out = {}
    for key, hidden in t.filters.items():
        i = t.column_index(key)
        if i is not None and hidden:
            gone = {filter_key(v) for v in hidden}
            out[i] = [v for v in column_texts(t, i, text_of)
                      if filter_key(v) not in gone]
    return out


def filtered_rows(tables, text_of) -> set:
    """The sheet rows the tables' filters hide."""
    out = set()
    for t in tables or ():
        hidden = filter_hidden(t) if filter_box(t) else {}
        if not hidden:
            continue
        keys = {c: {filter_key(v) for v in vals}
                for c, vals in hidden.items()}
        for r in range(t.body_r1, t.body_r2 + 1):
            if any(filter_key(text_of(r, c) or BLANK) in k
                   for c, k in keys.items()):
                out.add(r)
    return out


def from_file(d: dict, text_of=None) -> Table:
    """A table from its saved form; an .xlsx filter ("filters_shown":
    column → values shown) becomes the values hidden, read from the
    cells with ``text_of(r, c)``."""
    t = Table.from_dict(d)
    shown = d.get("filters_shown")
    if shown and text_of is not None:
        for key, vals in shown.items():
            i = t.column_index(key)
            if i is None:
                continue
            keep = {filter_key(v) for v in vals}
            hide = [v for v in column_texts(t, i, text_of)
                    if filter_key(v) not in keep]
            if hide:
                t.filters[t.columns[i].lower()] = sorted(hide)
    return t


def guess_header(value_of, r1, c1, r2, c2) -> bool:
    """Excel's xlGuess: the first row is a header when every filled cell
    in it is text and the row below holds something that is not."""
    first = [value_of(r1, c) for c in range(c1, c2 + 1)]
    if not any(v not in (None, "") for v in first):
        return False
    if any(v not in (None, "") and not isinstance(v, str) for v in first):
        return False
    if r2 == r1:
        return True
    second = [value_of(r1 + 1, c) for c in range(c1, c2 + 1)]
    return any(v not in (None, "") and not isinstance(v, str)
               for v in second) or all(v in (None, "") for v in second)


def table_at(tables, r: int, c: int) -> Optional[Table]:
    for t in tables or ():
        if t.contains(r, c):
            return t
    return None


def overlaps(t: Table, r1, c1, r2, c2) -> bool:
    return not (r2 < t.r1 or r1 > t.r2 or c2 < t.c1 or c1 > t.c2)


# ── rows and columns inserted / deleted on the sheet ─────────────────
def shift(tables: list, axis: str, at: int, n: int) -> None:
    """Move the tables of a sheet when *n* rows (axis "row") or columns
    are inserted at *at* (n > 0) or deleted from *at* (n < 0).  Inserting
    inside a table grows it; deleting shrinks it, and a table whose every
    row or column goes is removed."""
    for t in list(tables):
        lo, hi = (t.r1, t.r2) if axis == "row" else (t.c1, t.c2)
        if n > 0:
            if at <= lo:
                lo, hi = lo + n, hi + n
            elif at <= hi:
                if axis == "col":
                    k = at - t.c1
                    t.columns[k:k] = [""] * n
                    t.columns = unique_columns(t.columns)
                hi += n
        else:
            d1, d2 = at, at - n - 1                 # deleted, inclusive
            if d2 < lo:
                lo, hi = lo + n, hi + n
            elif d1 <= hi:
                gone = min(d2, hi) - max(d1, lo) + 1
                if gone >= hi - lo + 1:
                    tables.remove(t)
                    continue
                if axis == "col":
                    k = max(d1, lo) - t.c1
                    del t.columns[k:k + gone]
                new_lo = lo if d1 > lo else d1
                lo, hi = new_lo, hi - gone
        if axis == "row":
            t.r1, t.r2 = lo, hi
        else:
            t.c1, t.c2 = lo, hi


def grow_for_entry(tables, r: int, c: int, text: str) -> Optional[Table]:
    """Excel's AutoExpansion: typing in the row just below a table (no
    totals row) or the column just right of it makes the table take that
    row / column.  Returns the table that grew."""
    if not text:
        return None
    for t in tables or ():
        if r == t.r2 + 1 and t.c1 <= c <= t.c2 and not t.totals:
            t.r2 += 1
            return t
        if c == t.c2 + 1 and t.r1 <= r <= t.r2 and not t.totals:
            if any(table_at([o], r, c) for o in tables if o is not t):
                return None
            t.c2 += 1
            t.columns = unique_columns(
                list(t.columns) + [text if t.header and r == t.r1 else ""])
            return t
    return None


def calculated_fill(t: Table, source_of, new_row: int) -> list:
    """Excel's calculated columns: in each column whose data cells all
    hold one formula (the same once shifted to their row), the formula
    for *new_row*.  Returns ``[(r, c, source)]``."""
    from .refs import shift_formula
    out = []
    rows = [r for r in range(t.body_r1, t.body_r2 + 1) if r != new_row]
    if not rows:
        return out
    for c in range(t.c1, t.c2 + 1):
        first = source_of(rows[0], c) or ""
        if not first.startswith("=") or len(first) < 2:
            continue
        if all(shift_formula(first, r - rows[0], 0) ==
               (source_of(r, c) or "") for r in rows[1:]):
            out.append((new_row, c, shift_formula(
                first, new_row - rows[0], 0)))
    return out


# ── totals row ───────────────────────────────────────────────────────
#: xlTotalsCalculation → SUBTOTAL function number.
TOTALS = {"none": None, "sum": 109, "average": 101, "count": 103,
          "countnums": 102, "max": 104, "min": 105, "stddev": 107,
          "var": 110}
XL_TOTALS = {0: "none", 1: "sum", 2: "average", 3: "count",
             4: "countnums", 5: "min", 6: "max", 7: "stddev", 8: "var",
             9: "custom"}


def totals_formula(t: Table, i: int) -> Optional[str]:
    """The totals-row formula for column *i* (None: leave the cell)."""
    fn = t.totals_fn.get(t.columns[i].lower(), "none")
    num = TOTALS.get(fn)
    if num is None:
        return None
    return f"=SUBTOTAL({num},[{escape_column(t.columns[i])}])"


# ── structured references ────────────────────────────────────────────
_SPECIAL = "[]#'"


def escape_column(name: str) -> str:
    return "".join("'" + ch if ch in _SPECIAL else ch for ch in name)


def _unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "'" and i + 1 < len(s):
            i += 1
        out.append(s[i])
        i += 1
    return "".join(out)


def _bracket_end(text: str, i: int) -> int:
    """Index just past the ``]`` that closes the ``[`` at *i*; -1 if none."""
    depth = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _split_items(s: str) -> List[str]:
    """Top-level comma-separated items of a bracket's content."""
    items, depth, cur, i = [], 0, [], 0
    while i < len(s):
        ch = s[i]
        if ch == "'" and i + 1 < len(s):
            cur.append(s[i:i + 2])
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            items.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    items.append("".join(cur).strip())
    return [x for x in items if x]


def _strip_brackets(s: str) -> str:
    s = s.strip()
    if s.startswith("[") and s.endswith("]"):
        return s[1:-1]
    return s


_AREAS = {"#all": "all", "#data": "data", "#headers": "headers",
          "#totals": "totals", "#this row": "row"}


def parse_spec(content: str):
    """A bracket's content → (areas, columns): areas a set of all / data /
    headers / totals / row, columns None or (first, last) names."""
    content = content.strip()
    areas, cols = set(), None

    def column_part(s):
        s = s.strip()
        if ":" in s and s.startswith("["):
            end = _bracket_end(s, 0)
            rest = s[end:].strip()
            if rest.startswith(":"):
                return (_unescape(_strip_brackets(s[:end])),
                        _unescape(_strip_brackets(rest[1:])))
        name = _unescape(_strip_brackets(s))
        return name, name

    if not content:
        return areas, cols
    if content.startswith("@"):
        areas.add("row")
        rest = content[1:].strip()
        if rest:
            cols = column_part(rest)
        return areas, cols
    if not content.startswith("["):
        key = content.lower()
        if key in _AREAS:
            areas.add(_AREAS[key])
        else:
            n = _unescape(content)
            cols = (n, n)
        return areas, cols
    for item in _split_items(content):
        inner = _strip_brackets(item)
        if inner.lower() in _AREAS and item.count("[") <= 1:
            areas.add(_AREAS[inner.lower()])
        else:
            cols = column_part(item)
    return areas, cols


def resolve(t: Table, areas, cols, row=None):
    """(r1, c1, r2, c2) a structured reference names, or an Excel error."""
    if cols is None:
        c_lo, c_hi = t.c1, t.c2
    else:
        a, b = (t.column_index(cols[0]), t.column_index(cols[1]))
        if a is None or b is None:
            return "#REF!"
        c_lo, c_hi = t.c1 + min(a, b), t.c1 + max(a, b)
    if "row" in areas:
        if row is None or not t.body_r1 <= row <= max(t.body_r1,
                                                      t.body_r2):
            return "#VALUE!"
        return (row, c_lo, row, c_hi)
    if "all" in areas:
        return (t.r1, c_lo, t.r2, c_hi)
    if not areas:
        areas = {"data"}
    if "headers" in areas and not t.header:
        return "#REF!"
    if "totals" in areas and not t.totals:
        return "#REF!"
    lo = t.r1 if "headers" in areas else (
        t.body_r1 if "data" in areas else t.r2)
    hi = t.r2 if "totals" in areas else (
        max(t.body_r1, t.body_r2) if "data" in areas else t.r1)
    return (lo, c_lo, hi, c_hi)


_IDENT = re.compile(r"[A-Za-z_\\][A-Za-z0-9_.\\]*")


def mentions(formula: str, names) -> bool:
    """Whether *formula* may hold a structured reference."""
    if not formula or not formula.startswith("="):
        return False
    code = _code_only(formula)
    if "[" in code:
        return True
    return bool(names) and any(m.group(0).lower() in names
                               for m in _IDENT.finditer(code))


def _code_only(formula: str) -> str:
    return "".join(p for i, p in enumerate(
        re.split(r'("(?:[^"]|"")*")', formula)) if i % 2 == 0)


def expand(formula: str, entries, here=None, row=None, col=None) -> str:
    """*formula* with every structured reference turned into an absolute
    A1 range (``Sheet2!$B$2:$B$9`` for a table on another sheet).

    *entries* are ``(sheet, sheet_name, table)``; *here* is the sheet the
    formula is on, *row* / *col* its cell (for ``[@Col]`` and a bare
    ``[Col]`` inside a table).  References to unknown tables stay as
    they are."""
    def to_range(entry, content):
        areas, cols = parse_spec(content or "")
        return _range_text(entry, here, resolve(entry[2], areas, cols, row))
    return map_refs(formula, entries, here, row, col, to_range)


def file_form(formula: str, entries, here=None, row=None, col=None) -> str:
    """*formula* as an .xlsx file stores it: every structured reference
    names its table, and ``@`` is written ``[#This Row]``."""
    def canon(entry, content):
        name = entry[2].name
        if content is None:
            return name
        c = content.strip()
        if c.startswith("@"):
            rest = c[1:].strip()
            if not rest:
                return f"{name}[[#This Row]]"
            if not rest.startswith("["):
                rest = f"[{rest}]"
            return f"{name}[[#This Row],{rest}]"
        return f"{name}[{content}]"
    return map_refs(formula, entries, here, row, col, canon)


def map_refs(formula, entries, here, row, col, fn) -> str:
    """*formula* with each structured reference replaced by
    ``fn((sheet, sheet_name, table), content)`` — content is what is
    inside the brackets, None for a bare table name.  Text in quotes is
    left alone."""
    if not entries or not formula or not formula.startswith("="):
        return formula
    by_name = {t.name.lower(): (s, n, t) for s, n, t in entries}
    inside = None
    if row is not None and col is not None:
        inside = next(((s, n, t) for s, n, t in entries
                       if s is here and t.contains(row, col)), None)
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    return "".join(part if i % 2 else _map_code(part, by_name, inside, fn)
                   for i, part in enumerate(parts))


def _range_text(entry, here, box) -> str:
    if isinstance(box, str):
        return f'"{box}"'
    sheet, name, _t = entry
    text = a1_range(*box, absolute=True)
    if sheet is here:
        return text
    return f"{quote_sheet_name(name)}!{text}"


def _map_code(code, by_name, inside, fn):
    out = []
    i, n = 0, len(code)
    while i < n:
        ch = code[i]
        if ch == "'":                       # 'Sheet name'!A1
            j = code.find("'", i + 1)
            j = n if j < 0 else j + 1
            out.append(code[i:j])
            i = j
            continue
        m = _IDENT.match(code, i)
        if m and (i == 0 or not (code[i - 1].isalnum()
                                 or code[i - 1] in "_.$!\\")):
            word, j = m.group(0), m.end()
            entry = by_name.get(word.lower())
            if entry is not None and j < n and code[j] == "[":
                end = _bracket_end(code, j)
                if end > 0:
                    out.append(fn(entry, code[j + 1:end - 1]))
                    i = end
                    continue
            if entry is not None and code[j:].lstrip()[:1] not in ("(",
                                                                   "!"):
                out.append(fn(entry, None))
                i = j
                continue
            out.append(word)
            i = j
            continue
        if ch == "[" and inside is not None:
            end = _bracket_end(code, i)
            if end > 0:
                out.append(fn(inside, code[i + 1:end - 1]))
                i = end
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def refresh_formulas(sheets, gone=()) -> None:
    """Work out again every formula that names a table (or one of the
    *gone* tables): its dependencies, then its value and what reads it."""
    from .python import is_python_source
    names = {t.name.lower() for s in sheets for t in s._tables}
    names |= {g.lower() for g in gone}
    if not names:
        return
    for s in sheets:
        hit = [k for k, f in list(s._cell_formulas.items())
               if not is_python_source(f) and mentions(f, names)]
        for r, c in hit:
            s._register_deps(r, c, s._cell_formulas[(r, c)])
        for r, c in hit:
            s._reeval_formula_cell(r, c)
        if hit:
            s._recalc_from_seeds(hit)


def unlist_edits(t: Table, t_sheet, t_sheet_name, sheets) -> list:
    """Convert to Range: ``[(sheet, r, c, formula)]`` for each formula that
    names *t*, with its references made plain A1 ones."""
    entry = [(t_sheet, t_sheet_name, t)]
    out = []
    for s in sheets:
        for (r, c), f in list(s._cell_formulas.items()):
            inside = s is t_sheet and t.contains(r, c)
            if mentions(f, {t.name.lower()}) or (inside and "[" in f):
                g = expand(f, entry, s, r, c)
                if g != f:
                    out.append((s, r, c, g))
    return out


def _rename_content(content: str, old: str, new: str) -> str:
    esc = escape_column(new)
    key = old.lower()
    c = content.strip()
    if not c.startswith("["):
        at = c.startswith("@")
        body = c[1:].strip() if at else c
        if not body.startswith("[") and body.lower() not in _AREAS and \
                _unescape(body).lower() == key:
            return ("@" if at else "") + esc
        if not body.startswith("["):
            return content
    out, i = [], 0
    while i < len(content):
        if content[i] == "'":
            out.append(content[i:i + 2])
            i += 2
            continue
        if content[i] == "[":
            end = _bracket_end(content, i)
            if end > 0:
                inner = content[i + 1:end - 1]
                out.append("[" + esc + "]" if _unescape(inner).lower() == key
                           else content[i:end])
                i = end
                continue
        out.append(content[i])
        i += 1
    return "".join(out)


def rename_column_in_formula(formula, t: Table, old, new, sheet=None,
                             row=None, col=None, sheet_tables=()) -> str:
    """*formula* with column *old* of table *t* called *new*, as Excel
    rewrites formulas when a header cell is retyped."""
    if not mentions(formula, {t.name.lower()}):
        return formula
    inside = any(o is t for o in sheet_tables) and row is not None \
        and t.contains(row, col)
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    out = []
    for k, code in enumerate(parts):
        if k % 2:
            out.append(code)
            continue
        res, i = [], 0
        while i < len(code):
            m = _IDENT.match(code, i)
            if m and (i == 0 or not (code[i - 1].isalnum()
                                     or code[i - 1] in "_.$!\\")):
                j = m.end()
                if m.group(0).lower() == t.name.lower() and \
                        code[j:j + 1] == "[":
                    end = _bracket_end(code, j)
                    if end > 0:
                        res.append(m.group(0) + "[" + _rename_content(
                            code[j + 1:end - 1], old, new) + "]")
                        i = end
                        continue
                res.append(m.group(0))
                i = j
                continue
            if code[i] == "[" and inside:
                end = _bracket_end(code, i)
                if end > 0:
                    res.append("[" + _rename_content(
                        code[i + 1:end - 1], old, new) + "]")
                    i = end
                    continue
            res.append(code[i])
            i += 1
        out.append("".join(res))
    return "".join(out)


def rename_in_formula(formula: str, old: str, new: str) -> str:
    """A formula with table *old* renamed to *new* (text in quotes left)."""
    pat = re.compile(r"(?<![A-Za-z0-9_.\\$!])" + re.escape(old)
                     + r"(?![A-Za-z0-9_.\\!])", re.IGNORECASE)
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    return "".join(p if i % 2 else pat.sub(new, p)
                   for i, p in enumerate(parts))


# ── the look of Excel's built-in table styles ────────────────────────
_ACCENTS = ["#000000", "#4472C4", "#ED7D31", "#A5A5A5", "#FFC000",
            "#5B9BD5", "#70AD47"]


def _mix(hex_color: str, toward: str, f: float) -> str:
    a = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(toward[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * f):02X}"
                         for x, y in zip(a, b))


def tint(c, f):
    return _mix(c, "#FFFFFF", f)


def shade(c, f):
    return _mix(c, "#000000", f)


def style_names() -> List[str]:
    return ([f"TableStyleLight{i}" for i in range(1, 22)]
            + [f"TableStyleMedium{i}" for i in range(1, 29)]
            + [f"TableStyleDark{i}" for i in range(1, 12)])


def style_look(name: str) -> Optional[dict]:
    """An approximation of an Excel table style: header_bg, header_fg,
    band (odd data rows), body (even rows), text, line (border colour or
    None), grid (lines between all cells), total_line.  None: no style."""
    m = re.fullmatch(r"(?i)TableStyle(Light|Medium|Dark)(\d+)", name or "")
    if not m:
        return None
    kind, num = m.group(1).lower(), int(m.group(2))
    k = (num - 1) % 7
    group = (num - 1) // 7
    c = _ACCENTS[k]
    light_c = "#808080" if k == 0 else c
    look = {"header_bg": None, "header_fg": "#000000", "band": None,
            "body": None, "text": "#000000", "line": None, "grid": False,
            "header_line": None, "total_line": light_c,
            "hlines": False, "outline": False}
    if kind == "light":
        if group == 0:          # 1-7: stripes, header underlined
            look.update(band=tint(light_c, 0.8 if k else 0.85),
                        header_line=light_c, line=None)
        elif group == 1:        # 8-14: filled header, outlined
            look.update(header_bg=c, header_fg="#FFFFFF", line=c,
                        outline=True)
        else:                   # 15-21: grid
            look.update(band=tint(light_c, 0.8 if k else 0.85), line=c,
                        grid=True)
    elif kind == "medium":
        if group == 0:          # 1-7
            look.update(header_bg=c, header_fg="#FFFFFF",
                        band=tint(light_c, 0.8), line=tint(light_c, 0.4),
                        hlines=True)
        elif group == 1:        # 8-14
            look.update(header_bg=c, header_fg="#FFFFFF",
                        band=tint(light_c, 0.6), body=tint(light_c, 0.8),
                        line="#FFFFFF", grid=True)
        elif group == 2:        # 15-21
            look.update(header_bg="#000000" if k == 0 else c,
                        header_fg="#FFFFFF", band="#D9D9D9", line="#000000",
                        outline=True)
        else:                   # 22-28
            look.update(band=tint(light_c, 0.6), body=tint(light_c, 0.8),
                        line=tint(light_c, 0.4), grid=True,
                        header_bg=tint(light_c, 0.8))
    else:
        if num <= 7:
            look.update(header_bg="#000000", header_fg="#FFFFFF",
                        band=shade(light_c if k else "#737373", 0.25),
                        body=light_c if k else "#737373", text="#FFFFFF")
        else:
            look.update(header_bg="#000000", header_fg="#FFFFFF",
                        band=tint(light_c, 0.6), body=tint(light_c, 0.8))
    return look


def cell_look(t: Table, r: int, c: int) -> Optional[dict]:
    """How the table style paints cell (r, c): bg, fg, bold, and the
    lines on its edges (top/bottom/left/right → colour)."""
    look = style_look(t.style)
    if look is None or not t.contains(r, c):
        return None
    out = {"bg": None, "fg": None, "bold": False, "lines": {}}
    line = look["line"]
    if t.header and r == t.r1:
        out.update(bg=look["header_bg"], fg=look["header_fg"], bold=True)
        if look["header_line"]:
            out["lines"]["bottom"] = look["header_line"]
    elif t.totals and r == t.r2:
        out.update(bold=True, bg=look["body"] if look["body"] else None,
                   fg=look["text"])
        out["lines"]["top"] = look["total_line"]
    else:
        i = r - t.body_r1
        j = c - t.c1
        band = (t.banded_rows and i % 2 == 0) or \
            (t.banded_cols and j % 2 == 0)
        out["bg"] = look["band"] if band and look["band"] else look["body"]
        out["fg"] = look["text"]
        if (t.first_col and c == t.c1) or (t.last_col and c == t.c2):
            out["bold"] = True
    if line:
        if r == t.r1:
            out["lines"].setdefault("top", line)
        if r == t.r2:
            out["lines"]["bottom"] = line
        if look["grid"]:
            out["lines"].setdefault("bottom", line)
            out["lines"]["right"] = line
            if c == t.c1:
                out["lines"]["left"] = line
        else:
            if look["hlines"]:
                out["lines"].setdefault("bottom", line)
            if look["outline"]:
                if c == t.c1:
                    out["lines"]["left"] = line
                if c == t.c2:
                    out["lines"]["right"] = line
    return out
