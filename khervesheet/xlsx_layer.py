"""The kSheet layer of an .xlsx: what Excel has no place for, kept in a
very hidden worksheet so a workbook comes back from Excel whole.

Excel keeps a very hidden sheet when it saves, and never shows it.  The
layer holds, per sheet: Python (=PY) and other kSheet-only formulas with
the value written in their place, Python loop periods, column number
formats and designations, checkboxes, cell buttons, sparklines, the
exact conditional-format rules and filter, and every chart, shape,
equation and picture with all its settings.  The data a chart plots
that is not in the workbook's cells sits in columns C… of the same sheet.

What the file itself holds wins over the layer when they disagree: a
=PY cell whose value was changed in Excel keeps Excel's value, and an
object deleted in Excel stays deleted.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import json

import numpy as np

SHEET = "kSheet_data"
_CHUNK = 30000            # characters per cell (Excel's limit is 32767)
VERSION = 1


def _json_default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer, np.bool_)):
        return o.item()
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def shown(value) -> str:
    """A cell value as one comparable string (what Excel shows)."""
    from .core.xlsx import _source
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return _source(value)


# ── Writing ──────────────────────────────────────────────────────────
class Writer:
    def __init__(self, wb):
        from .xlsx_charts import Helper
        self.ws = wb.create_sheet(SHEET)
        self.ws.sheet_state = "veryHidden"
        self.helper = Helper(self.ws, first_col=3)
        self.state = {"version": VERSION, "sheets": {}}

    def sheet(self, name: str) -> dict:
        return self.state["sheets"].setdefault(name, {})

    def cell(self, name, r, c, source, value) -> None:
        self.sheet(name).setdefault("cells", {})[f"{r},{c}"] = {
            "src": source, "shown": shown(value)}

    def obj(self, name, kind, data, how) -> None:
        self.sheet(name).setdefault("objects", []).append(
            dict(how, kind=kind, data=data))

    def finish(self) -> None:
        text = json.dumps(self.state, default=_json_default)
        self.ws.cell(row=1, column=2, value=f"kSheet layer v{VERSION}")
        for i in range(0, max(1, len(text)), _CHUNK):
            self.ws.cell(row=i // _CHUNK + 1, column=1,
                         value=text[i:i + _CHUNK])


def sheet_extras(sheet) -> dict:
    """The per-sheet settings Excel cannot hold."""
    from .insert_ops import save_insert_data
    out = {}
    loops = getattr(sheet, "_py_loops", None)
    if loops:
        out["py_loops"] = {f"{r},{c}": int(s) for (r, c), s in loops.items()}
    if getattr(sheet, "_col_formats", None):
        out["col_formats"] = {str(k): v for k, v in sheet._col_formats.items()}
    if getattr(sheet, "_col_designations", None):
        out["col_designations"] = {
            str(k): v for k, v in sheet._col_designations.items()}
    raw = save_insert_data(sheet)
    if raw:
        d = json.loads(raw)
        keep = {k: d[k] for k in ("checkboxes", "buttons", "sparklines",
                                  "cond_formats", "filter") if k in d}
        if d.get("notes"):
            keep["note_kinds"] = {
                k: v.get("kind") for k, v in d["notes"].items()
                if isinstance(v, dict) and v.get("kind")}
        if keep:
            out["insert"] = keep
    for key in ("_solver_config", "_fit_config"):
        v = getattr(sheet, key, None)
        if v:
            out[key.lstrip("_")] = v
    return out


# ── Reading ──────────────────────────────────────────────────────────
def read(book) -> dict | None:
    """The layer of an openpyxl workbook, or None."""
    if SHEET not in book.sheetnames:
        return None
    ws = book[SHEET]
    parts = []
    r = 1
    while True:
        v = ws.cell(row=r, column=1).value
        if not isinstance(v, str) or not v:
            break
        parts.append(v)
        r += 1
    try:
        state = json.loads("".join(parts))
    except ValueError:
        return None
    return state if isinstance(state, dict) else None


def restore_cells(sheet, st: dict, values) -> list:
    """Put back =PY and other kSheet formulas whose cell still shows
    the value written for it.  *values(r, c)* reads the file's value.
    Returns the (row, col, source) list to apply."""
    out = []
    for key, rec in (st.get("cells") or {}).items():
        r, c = (int(x) for x in key.split(","))
        if _same(shown(values(r, c)), rec.get("shown")):
            out.append((r, c, rec["src"]))
    return out


def _same(a: str, b) -> bool:
    """Equal, or the same number (a file keeps ~15 significant digits)."""
    if a == b:
        return True
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(x - y) <= 1e-12 * max(1.0, abs(x), abs(y))


def restore_extras(sheet, st: dict) -> None:
    for k, v in (st.get("col_formats") or {}).items():
        sheet._col_formats[int(k)] = v
    # Excel has no column formats, so each cell carried its column's:
    # those copies go, leaving the cells to follow the column again.
    if sheet._col_formats:
        for key, cf in list(sheet._cell_formats.items()):
            if cf.number_format is not None and \
                    cf.number_format == sheet._col_formats.get(key[1]):
                cf.number_format = None
                if not any(v not in (None, False, 0)
                           for v in cf.to_dict().values()):
                    del sheet._cell_formats[key]
    if st.get("col_designations"):
        sheet._col_designations = {
            int(k): v for k, v in st["col_designations"].items()}
        try:
            sheet._refresh_headers()
        except Exception:
            pass
    ins = st.get("insert") or {}
    if ins.get("cond_formats") and hasattr(sheet, "_cond_rules"):
        sheet._cond_rules[:] = list(ins["cond_formats"])
    if ins.get("filter") and hasattr(sheet, "_filter"):
        from .auto_filter import apply_rows
        sheet._filter = ins["filter"]
        apply_rows(sheet)
        # Excel keeps filtered rows as hidden rows: they are the filter's,
        # not hidden by hand
        h = getattr(sheet, "_hidden", None)
        if h and h.get("rows"):
            h["rows"] = [r for r in h["rows"]
                         if r not in sheet._filter_rows]
    for key, kind in (ins.get("note_kinds") or {}).items():
        r, c = (int(x) for x in key.split(","))
        note = sheet._cell_notes.get((r, c))
        if isinstance(note, dict):
            note["kind"] = kind
    sub = {k: ins[k] for k in ("checkboxes", "buttons", "sparklines")
           if ins.get(k)}
    if sub:
        from .insert_ops import load_insert_data
        load_insert_data(sheet, json.dumps(sub))
    for key in ("solver_config", "fit_config"):
        if st.get(key):
            setattr(sheet, "_" + key, st[key])
    # Loop periods only: they start once the Python cells are trusted.
    for k, sv in (st.get("py_loops") or {}).items():
        r, c = (int(x) for x in k.split(","))
        sheet._py_loops[(r, c)] = int(sv)


def restore_objects(sheet, st: dict, present) -> None:
    """Recreate charts, shapes, equations and pictures from the layer.
    *present(obj)* says whether the object is still in the file."""
    from .equation import EmbeddedEquation
    from .embedded_image import EmbeddedImage
    from .graph import EmbeddedChart
    from .shapes import EmbeddedShape
    vp = sheet.table.viewport()
    for obj in st.get("objects") or []:
        if not present(obj):
            continue
        d, kind = obj.get("data") or {}, obj.get("kind")
        try:
            if kind == "chart":
                w = EmbeddedChart.from_dict(d, sheet, vp)
                sheet._charts.append(w)
            elif kind == "shape":
                w = EmbeddedShape.from_dict(d, vp)
                sheet._shapes.append(w)
            elif kind == "equation":
                w = EmbeddedEquation.from_dict(d, vp)
                sheet._equations.append(w)
            elif kind == "image":
                w = EmbeddedImage.from_dict(d, vp)
                sheet._images.append(w)
            else:
                continue
            w.show()
        except Exception:
            import traceback
            traceback.print_exc()
