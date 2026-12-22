"""Excel features beyond cell values and styles, both ways: notes and
comments, hyperlinks, dropdown lists (data validation), conditional
formatting, hidden rows and columns, the AutoFilter range and the
print area.

``write_features(ws, sheet)`` puts a sheet's onto an openpyxl worksheet;
``read_features(sheet, ws)`` reads them back from one.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from .core.xlsx import _color_hex, _hex_to_argb


def _a1(r: int, c: int) -> str:
    from openpyxl.utils import get_column_letter
    return f"{get_column_letter(c + 1)}{r + 1}"


def _rng(rule: dict) -> str:
    return f"{_a1(rule['r1'], rule['c1'])}:{_a1(rule['r2'], rule['c2'])}"


def _literal(v) -> str:
    """A rule value as an Excel formula operand."""
    if isinstance(v, str) and v.startswith("="):
        return v[1:]
    try:
        return repr(float(v)).removesuffix(".0")
    except (TypeError, ValueError):
        return '"' + str(v).replace('"', '""') + '"'


# ── Writing ──────────────────────────────────────────────────────────
def _write_notes(ws, sheet) -> None:
    from openpyxl.comments import Comment
    for (r, c), note in (getattr(sheet, "_cell_notes", None) or {}).items():
        text = note.get("text") if isinstance(note, dict) else note
        if not text:
            continue
        cm = Comment(str(text), "kSheet")
        cm.width, cm.height = 220, 90
        ws.cell(row=r + 1, column=c + 1).comment = cm


def _write_links(ws, sheet) -> None:
    for (r, c), url in (getattr(sheet, "_cell_links", None) or {}).items():
        if url:
            cell = ws.cell(row=r + 1, column=c + 1)
            cell.hyperlink = str(url)
            if cell.value in (None, ""):
                cell.value = str(url)


def _write_dropdowns(ws, sheet) -> None:
    from openpyxl.worksheet.datavalidation import DataValidation
    groups: dict = {}
    for (r, c), items in (getattr(sheet, "_cell_dropdowns", None)
                          or {}).items():
        items = [str(i) for i in (items or []) if "," not in str(i)]
        if items:
            groups.setdefault(tuple(items), []).append(_a1(r, c))
    for items, cells in groups.items():
        formula = '"' + ",".join(items).replace('"', '""') + '"'
        if len(formula) > 257:          # Excel's limit for an inline list
            continue
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        for ref in cells:
            dv.add(ref)
        ws.add_data_validation(dv)


def _dxf(rule: dict):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.styles.differential import DifferentialStyle
    fill = font = None
    if rule.get("fill"):
        argb = _hex_to_argb(rule["fill"])
        fill = PatternFill(start_color=argb, end_color=argb,
                           fill_type="solid", bgColor=argb)
    if rule.get("font"):
        font = Font(color=_hex_to_argb(rule["font"]))
    return DifferentialStyle(fill=fill, font=font)


_CELL_IS = {"gt": "greaterThan", "lt": "lessThan", "eq": "equal",
            "ne": "notEqual", "ge": "greaterThanOrEqual",
            "le": "lessThanOrEqual", "between": "between",
            "notbetween": "notBetween"}


def _xl_rule(rule: dict):
    """An openpyxl conditional-formatting rule for one of ours."""
    from openpyxl.formatting.rule import (
        CellIsRule, ColorScaleRule, DataBarRule, Rule,
    )
    t = rule.get("type")
    top_left = _a1(rule["r1"], rule["c1"])
    if t == "expr":
        return Rule(type="expression", dxf=_dxf(rule),
                    formula=[str(rule["v1"]).lstrip("=")])
    if t in _CELL_IS:
        op = _CELL_IS[t]
        vals = [_literal(rule.get("v1"))]
        if t in ("between", "notbetween"):
            vals.append(_literal(rule.get("v2")))
        d = _dxf(rule)
        return CellIsRule(operator=op, formula=vals, fill=d.fill,
                          font=d.font)
    if t == "text":
        needle = str(rule.get("v1", "")).replace('"', '""')
        return Rule(type="containsText", operator="containsText",
                    text=str(rule.get("v1", "")), dxf=_dxf(rule),
                    formula=[f'NOT(ISERROR(SEARCH("{needle}",{top_left})))'])
    if t in ("dup", "unique"):
        return Rule(type="duplicateValues" if t == "dup"
                    else "uniqueValues", dxf=_dxf(rule))
    if t in ("top", "bottom"):
        return Rule(type="top10", rank=int(rule.get("n") or 10),
                    percent=bool(rule.get("percent")) or None,
                    bottom=(t == "bottom") or None, dxf=_dxf(rule))
    if t in ("above_avg", "below_avg"):
        return Rule(type="aboveAverage",
                    aboveAverage=None if t == "above_avg" else False,
                    dxf=_dxf(rule))
    colors = [_hex_to_argb(c) for c in (rule.get("colors") or [])]
    if t == "scale" and len(colors) >= 2:
        if len(colors) == 2:
            return ColorScaleRule(start_type="min", start_color=colors[0],
                                  end_type="max", end_color=colors[-1])
        return ColorScaleRule(start_type="min", start_color=colors[0],
                              mid_type="percentile", mid_value=50,
                              mid_color=colors[1], end_type="max",
                              end_color=colors[-1])
    if t == "databar":
        return DataBarRule(start_type="min", end_type="max",
                           color=(colors or ["FF638EC6"])[0])
    return None


def _write_cond(ws, sheet) -> None:
    # Ours: the first rule wins; Excel: the lowest priority number wins,
    # and openpyxl numbers them in the order added.
    for rule in (getattr(sheet, "_cond_rules", None) or []):
        try:
            xr = _xl_rule(rule)
        except Exception:
            xr = None
        if xr is not None:
            ws.conditional_formatting.add(_rng(rule), xr)


def _write_hidden(ws, sheet) -> None:
    from openpyxl.utils import get_column_letter
    t = sheet.table
    for r in range(t.rowCount()):
        if t.isRowHidden(r):
            ws.row_dimensions[r + 1].hidden = True
    for c in range(t.columnCount()):
        if t.isColumnHidden(c):
            ws.column_dimensions[get_column_letter(c + 1)].hidden = True


def _write_filter(ws, sheet) -> None:
    flt = getattr(sheet, "_filter", None)
    if flt:
        ws.auto_filter.ref = _rng(flt)


def _write_print_area(ws, sheet) -> None:
    pa = getattr(sheet, "_print_area", None)
    if pa:
        r1, r2, c1, c2 = pa              # kSheet's order (printing.py)
        ws.print_area = _rng({"r1": r1, "c1": c1, "r2": r2, "c2": c2})


def _write_tables(ws, sheet) -> None:
    from .core.xlsx import write_tables
    write_tables(ws, getattr(sheet, "_tables", None), sheet.cell_text)


def write_features(ws, sheet) -> None:
    for fn in (_write_notes, _write_links, _write_dropdowns, _write_cond,
               _write_hidden, _write_filter, _write_print_area,
               _write_tables):
        try:
            fn(ws, sheet)
        except Exception:
            import traceback
            traceback.print_exc()


# ── Reading ──────────────────────────────────────────────────────────
def _cells(sqref):
    """(row, col) pairs, 0-based, of a MultiCellRange / ref string."""
    from openpyxl.utils import range_boundaries
    for part in str(sqref).split():
        c1, r1, c2, r2 = range_boundaries(part)
        for r in range(r1 - 1, r2):
            for c in range(c1 - 1, c2):
                yield r, c


def _bounds(sqref):
    from openpyxl.utils import range_boundaries
    c1, r1, c2, r2 = range_boundaries(str(sqref).split()[0])
    return {"r1": r1 - 1, "c1": c1 - 1, "r2": r2 - 1, "c2": c2 - 1}


def _read_links(sheet, ws) -> None:
    for row in ws.iter_rows():
        for cell in row:
            h = cell.hyperlink
            if h is not None and (h.target or h.location):
                sheet._cell_links[(cell.row - 1, cell.column - 1)] = (
                    h.target or "#" + str(h.location))


def _read_dropdowns(sheet, ws) -> None:
    for dv in ws.data_validations.dataValidation:
        if dv.type != "list" or not dv.formula1:
            continue
        f = dv.formula1
        if not (f.startswith('"') and f.endswith('"')):
            continue                      # a range source: not supported
        items = [i.replace('""', '"') for i in f[1:-1].split(",")]
        n = 0
        for rc in _cells(dv.sqref):
            sheet._cell_dropdowns[rc] = list(items)
            n += 1
            if n > 5000:                  # a whole-column validation
                break


def _dxf_look(dxf, palette) -> dict:
    out = {}
    if dxf is None:
        return out
    fill = getattr(dxf, "fill", None)
    if fill is not None:
        col = (_color_hex(getattr(fill, "bgColor", None), palette)
               or _color_hex(getattr(fill, "fgColor", None), palette))
        if col and col.upper() != "#000000":
            out["fill"] = col
    font = getattr(dxf, "font", None)
    if font is not None:
        col = _color_hex(getattr(font, "color", None), palette)
        if col:
            out["font"] = col
    return out


def _num(f):
    try:
        return float(f)
    except (TypeError, ValueError):
        f = str(f)
        if not f.startswith('"'):
            return "=" + f                  # a cell or a formula
        return f.strip('"').replace('""', '"')


def _our_rule(xr, rng: dict, palette):
    t = xr.type
    rule = dict(rng)
    if t == "cellIs":
        op = {v: k for k, v in _CELL_IS.items()}.get(xr.operator)
        if op is None or not xr.formula:
            return None
        rule.update(type=op, v1=_num(xr.formula[0]))
        if op in ("between", "notbetween") and len(xr.formula) > 1:
            rule["v2"] = _num(xr.formula[1])
    elif t in ("expression", "containsBlanks", "notContainsBlanks",
               "containsErrors", "notContainsErrors", "beginsWith",
               "endsWith", "notContainsText") and xr.formula:
        rule.update(type="expr", v1="=" + str(xr.formula[0]))
    elif t == "containsText":
        rule.update(type="text", v1=xr.text or "")
    elif t in ("duplicateValues", "uniqueValues"):
        rule["type"] = "dup" if t == "duplicateValues" else "unique"
    elif t == "top10":
        rule.update(type="bottom" if xr.bottom else "top",
                    n=int(xr.rank or 10), **(
                        {"percent": True} if xr.percent else {}))
    elif t == "aboveAverage":
        rule["type"] = ("below_avg" if xr.aboveAverage is False
                        else "above_avg")
    elif t == "colorScale" and xr.colorScale is not None:
        cols = [_color_hex(c, palette) for c in xr.colorScale.color]
        return dict(rng, type="scale", colors=[c for c in cols if c])
    elif t == "dataBar" and xr.dataBar is not None:
        col = _color_hex(xr.dataBar.color, palette) or "#638EC6"
        return dict(rng, type="databar", colors=[col])
    else:
        return None
    rule.update(_dxf_look(xr.dxf, palette))
    return rule


def _read_cond(sheet, ws, palette) -> None:
    found = []
    for cf in ws.conditional_formatting:
        rng = _bounds(cf.sqref)
        for xr in cf.rules:
            try:
                rule = _our_rule(xr, rng, palette)
            except Exception:
                rule = None
            if rule is not None:
                found.append((xr.priority or 0, rule))
    found.sort(key=lambda pr: pr[0])
    if found and hasattr(sheet, "_cond_rules"):
        sheet._cond_rules[:] = [r for _p, r in found]


def _read_hidden(sheet, ws) -> None:
    from openpyxl.utils import column_index_from_string
    # rows a table's filter hides (read already) are not hidden by hand
    by_filter = getattr(sheet, "_filter_rows", set())
    rows = [r - 1 for r, d in ws.row_dimensions.items()
            if d.hidden and r - 1 not in by_filter]
    cols = []
    for letter, d in ws.column_dimensions.items():
        if d.hidden:
            lo = d.min or column_index_from_string(letter)
            hi = d.max or lo
            cols.extend(range(lo - 1, min(hi, lo + 200)))
    if rows or cols:
        from .header_menus import apply_hidden
        sheet._hidden = {"rows": sorted(rows), "cols": sorted(set(cols))}
        apply_hidden(sheet)


def _read_filter(sheet, ws) -> None:
    ref = ws.auto_filter.ref
    if ref and hasattr(sheet, "_filter"):
        sheet._filter = dict(_bounds(ref), hidden={})


def _read_print_area(sheet, ws) -> None:
    pa = ws.print_area
    if pa:
        ref = str(pa if isinstance(pa, str) else pa[0]).split("!")[-1]
        b = _bounds(ref.replace("$", ""))
        sheet._print_area = (b["r1"], b["r2"], b["c1"], b["c2"])


def _read_tables(sheet, ws) -> None:
    from .core.xlsx import tables_from_ws
    specs = tables_from_ws(ws)
    if specs and hasattr(sheet, "_tables"):
        from .tables_ui import load
        load(sheet, specs)


def read_features(sheet, ws, palette=None) -> None:
    for fn, args in ((_read_tables, ()), (_read_links, ()),
                     (_read_dropdowns, ()),
                     (_read_cond, (palette,)), (_read_hidden, ()),
                     (_read_filter, ()), (_read_print_area, ())):
        try:
            fn(sheet, ws, *args)
        except Exception:
            import traceback
            traceback.print_exc()
