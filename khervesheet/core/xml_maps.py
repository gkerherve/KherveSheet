# KherveSheet — XML maps: XML files as tables (no Qt)
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Excel's XML maps, the part that needs no window.

Importing an XML file the way Excel does without a schema: find the
element that repeats (each ``<order>`` under ``<orders>``), make it a
row, and its attributes and leaf elements the columns —
``@id`` for an attribute, ``customer/name`` for a leaf one level down.
The *map* remembers that shape, so the same range can be refreshed
from the file or exported back as XML.

A map is a plain dict::

    {"name": "orders_Map", "root": "orders", "row": "order",
     "row_path": ["orders", "order"], "columns": ["@id", "customer", …]}

Only the standard library parses XML here; expat does not fetch
external entities, so a file cannot make kSheet read other files.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from typing import List, Optional, Tuple


def _local(tag: str) -> str:
    """``{namespace}tag`` → ``tag``."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def parse(data) -> ET.Element:
    if isinstance(data, str):
        data = data.encode("utf-8")
    if b"<!ENTITY" in data[:4096].upper():
        raise ValueError("XML files that declare entities are not read")
    return ET.fromstring(data)


def _paths(root):
    """(path of tags from the root, element) for every element."""
    stack = [((_local(root.tag),), root)]
    while stack:
        path, el = stack.pop()
        yield path, el
        for ch in reversed(list(el)):
            stack.append((path + (_local(ch.tag),), ch))


def _repeating(root) -> Tuple[str, ...]:
    """The path of the element that best makes a row: the one that
    repeats most under one parent (ties: the shallower one)."""
    best: Optional[Tuple[int, int, Tuple[str, ...]]] = None
    for path, el in _paths(root):
        counts = Counter(_local(ch.tag) for ch in el)
        for tag, n in counts.items():
            if n < 2:
                continue
            key = (n, -len(path), path + (tag,))
            if best is None or key[:2] > best[:2]:
                best = key
    if best is not None:
        return best[2]
    # Nothing repeats: the root's children (or the root) are one row.
    kids = list(root)
    if kids and any(len(list(k)) for k in kids):
        return (_local(root.tag), _local(kids[0].tag))
    return (_local(root.tag),)


def _rows_at(root, path) -> List[ET.Element]:
    level = [root] if _local(root.tag) == path[0] else []
    for tag in path[1:]:
        level = [ch for el in level for ch in el if _local(ch.tag) == tag]
    return level


def _fields(el, prefix="", out=None, depth=0):
    """{column: text} of one row element: attributes, leaf children,
    and leaves of children one level down."""
    out = {} if out is None else out
    for k, v in el.attrib.items():
        out.setdefault(f"{prefix}@{_local(k)}", v)
    kids = list(el)
    if not kids and prefix == "" and (el.text or "").strip():
        out.setdefault(_local(el.tag), el.text.strip())
    for ch in kids:
        name = prefix + _local(ch.tag)
        grand = list(ch)
        if not grand:
            out.setdefault(name, (ch.text or "").strip())
            for k, v in ch.attrib.items():
                out.setdefault(f"{name}/@{_local(k)}", v)
        elif depth < 1:
            _fields(ch, name + "/", out, depth + 1)
    return out


def infer(data, name: str = "") -> dict:
    """The map Excel would infer from the XML text *data*."""
    root = parse(data)
    path = _repeating(root)
    columns: List[str] = []
    for el in _rows_at(root, path):
        for col in _fields(el):
            if col not in columns:
                columns.append(col)
    return {"name": name or f"{_local(root.tag)}_Map",
            "root": _local(root.tag), "row": path[-1],
            "row_path": list(path), "columns": columns}


def read(data, mp: dict) -> List[List[str]]:
    """The rows of *data* under map *mp*, one list per row element."""
    root = parse(data)
    out = []
    for el in _rows_at(root, tuple(mp["row_path"])):
        f = _fields(el)
        out.append([f.get(c, "") for c in mp["columns"]])
    return out


_DECL = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def header(column: str) -> str:
    """What a mapped column is called on the sheet: its leaf name."""
    return column.rsplit("/", 1)[-1].lstrip("@")


def write(mp: dict, rows: List[List[str]],
          columns: Optional[List[str]] = None) -> bytes:
    """XML for *rows* (lists in the order of *columns*, else the map's)
    shaped as map *mp* says."""
    columns = columns or mp["columns"]
    path = mp.get("row_path") or [mp.get("root", "rows"),
                                  mp.get("row", "row")]
    if len(path) == 1:
        if len(rows) <= 1:                 # the root is the one row
            root = ET.Element(path[0])
            for col, value in zip(columns, rows[0] if rows else []):
                _set(root, col, "" if value is None else str(value))
            ET.indent(root, space="  ")
            return _DECL + ET.tostring(root, encoding="utf-8") + b"\n"
        path = [path[0], "row"]
    root = ET.Element(path[0])
    parent = root
    for tag in path[1:-1]:
        parent = ET.SubElement(parent, tag)
    for values in rows:
        row = ET.SubElement(parent, path[-1])
        for col, value in zip(columns, values):
            _set(row, col, "" if value is None else str(value))
    ET.indent(root, space="  ")
    return _DECL + ET.tostring(root, encoding="utf-8") + b"\n"


def _set(row, col, value):
    parts = col.split("/")
    el = row
    for tag in parts[:-1]:
        found = next((c for c in el if c.tag == tag), None)
        el = found if found is not None else ET.SubElement(el, tag)
    last = parts[-1]
    if last.startswith("@"):
        el.set(last[1:], value)
    else:
        ET.SubElement(el, last).text = value


def safe_tag(text: str, fallback: str) -> str:
    """A header made into an element name (spaces → _, no leading
    digit)."""
    import re
    t = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(text).strip()) or fallback
    if not re.match(r"[A-Za-z_]", t):
        t = "_" + t
    return t


def from_header(header: List[str], root="rows", row="row") -> dict:
    """A map for a range that was never imported: its header row names
    the elements."""
    cols, seen = [], set()
    for i, h in enumerate(header):
        name = safe_tag(h, f"Column{i + 1}")
        while name in seen:
            name += "_"
        seen.add(name)
        cols.append(name)
    return {"name": f"{root}_Map", "root": root, "row": row,
            "row_path": [root, row], "columns": cols}


__all__ = ["infer", "read", "write", "from_header", "parse"]
