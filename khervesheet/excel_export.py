"""Rich Excel (.xlsx) export: exact values and number formats, cell
styles, merged cells, sizes, notes, links, dropdowns, conditional
formats, native charts (pictures for the types Excel lacks), real Excel
shapes and connectors, and a hidden kSheet layer for the rest
(xlsx_layer), so the file opens in Excel and comes back whole.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""


from PyQt5.QtCore import Qt

from .core.xlsx import (
    _convert_number_format, _formula_for_excel, _hex_to_argb,
    _is_excel_compatible,
)
from .xlsx_charts import add_picture, png_hash


# ── Pixel ↔ Excel unit conversions ───────────────────────────────────
# Excel column width ≈ (pixels - 5) / 7  (at 96 dpi, Calibri 11).
# Excel row height is in points (1 pt = 1.333 px at 96 dpi).
_PX_PER_COL_UNIT = 7.0
_COL_PADDING = 5
_PX_PER_PT = 96.0 / 72.0  # 1.333…


def _px_to_col_width(px: int) -> float:
    """Convert pixel width to Excel column-width units."""
    return max(0.0, (px - _COL_PADDING) / _PX_PER_COL_UNIT)


def _px_to_row_height(px: int) -> float:
    """Convert pixel height to Excel row-height points."""
    return max(0.0, px / _PX_PER_PT)


# ── Qt → openpyxl style helpers ──────────────────────────────────────

def _qt_border_style(qt_style: int) -> str:
    """Map Qt pen style to openpyxl border style name."""
    mapping = {
        Qt.SolidLine: "thin",
        Qt.DashLine: "dashed",
        Qt.DotLine: "dotted",
        Qt.DashDotLine: "dashDot",
        Qt.DashDotDotLine: "dashDotDot",
    }
    return mapping.get(qt_style, "thin")


def _make_side(border_spec):
    """Convert a BorderSpec to an openpyxl Side."""
    from openpyxl.styles import Side
    from openpyxl.styles.colors import Color
    if border_spec is None:
        return Side()
    style = _qt_border_style(border_spec.style)
    if border_spec.width >= 2.5:
        style = "thick" if style == "thin" else style
    elif border_spec.width >= 1.5:
        style = "medium" if style == "thin" else style
    return Side(style=style,
                color=Color(rgb=_hex_to_argb(border_spec.color)))


def _qt_alignment_to_xl(qt_align: int):
    """Convert Qt alignment flags to openpyxl horizontal/vertical strings."""
    horiz = "general"
    if qt_align & Qt.AlignLeft:
        horiz = "left"
    elif qt_align & Qt.AlignHCenter:
        horiz = "center"
    elif qt_align & Qt.AlignRight:
        horiz = "right"

    vert = "bottom"
    if qt_align & Qt.AlignTop:
        vert = "top"
    elif qt_align & Qt.AlignVCenter:
        vert = "center"

    return horiz, vert


def xl_number_format(fmt: str) -> str:
    """One of our number formats as an Excel format code."""
    if not fmt:
        return "General"
    if fmt.startswith("Percent:"):
        try:
            n = int(fmt.split(":", 1)[1])
        except ValueError:
            n = 0
        return "0" + ("." + "0" * n if n else "") + "%"
    if fmt.startswith("Accounting"):
        sym = fmt.split(":", 1)[1] if ":" in fmt else "$"
        q = f'"{sym}" ' if sym else ""
        return (f'_({q}* #,##0.00_);_({q}* (#,##0.00);'
                f'_({q}* "-"??_);_(@_)')
    if fmt == "Fraction":
        return "# ?/?"
    return _convert_number_format(fmt)


def _apply_cell_format(ws_cell, cf, number_format=None):
    """Apply a CellFormat to an openpyxl cell."""
    from openpyxl.styles import Font, PatternFill, Border, Alignment

    font_kw = {}
    if cf.bold is not None:
        font_kw["bold"] = cf.bold
    if cf.italic is not None:
        font_kw["italic"] = cf.italic
    if cf.underline is not None:
        font_kw["underline"] = "single" if cf.underline else None
    if cf.font_family is not None:
        font_kw["name"] = cf.font_family
    if cf.font_size is not None:
        font_kw["size"] = cf.font_size
    if cf.font_color is not None:
        from openpyxl.styles.colors import Color
        font_kw["color"] = Color(rgb=_hex_to_argb(cf.font_color))
    if font_kw:
        ws_cell.font = Font(**font_kw)

    if cf.bg_color:
        ws_cell.fill = PatternFill(
            start_color=_hex_to_argb(cf.bg_color),
            end_color=_hex_to_argb(cf.bg_color),
            fill_type="solid")

    border_kw = {}
    for side in ("top", "bottom", "left", "right"):
        spec = getattr(cf, f"border_{side}")
        if spec is not None:
            border_kw[side] = _make_side(spec)
    if border_kw:
        ws_cell.border = Border(**border_kw)

    align_kw = {}
    if cf.alignment is not None:
        h, v = _qt_alignment_to_xl(cf.alignment)
        align_kw["horizontal"] = h
        align_kw["vertical"] = v
    if cf.wrap_text is not None:
        align_kw["wrap_text"] = cf.wrap_text
    if cf.indent:
        align_kw["indent"] = int(cf.indent)
        align_kw.setdefault("horizontal", "left")
    if cf.rotation:
        rot = int(cf.rotation)
        # Excel: 1–90 counter-clockwise, 91–180 clockwise, 255 stacked.
        align_kw["text_rotation"] = rot if rot >= 0 or rot == 255 \
            else 90 - rot
    if align_kw:
        ws_cell.alignment = Alignment(**align_kw)

    nf = cf.number_format or number_format
    if nf:
        ws_cell.number_format = xl_number_format(nf)


# ── Cell values: the exact number behind the text ────────────────────
def _parse_date(text, fmt):
    import datetime
    pattern = fmt.split(":", 1)[1] if ":" in fmt else (
        "%Y-%m-%d" if fmt.startswith("Date") else "%H:%M:%S")
    for pat in (pattern, "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y",
                "%H:%M:%S", "%H:%M"):
        try:
            dt = datetime.datetime.strptime(text, pat)
        except ValueError:
            continue
        if fmt.startswith("Time") and dt.year == 1900:
            return dt.time()
        return dt
    return None


def _plain_number(text, fmt):
    """The number a formatted text shows (12.50% → 0.125), or None."""
    t = text.strip()
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()").replace(",", "").replace("\u00a0", "").strip()
    for sym in ("$", "€", "£", "¥", "₹"):
        t = t.replace(sym, "")
    t = t.strip()
    pct = t.endswith("%")
    t = t.rstrip("%").strip()
    if t == "-" and fmt.startswith("Accounting"):
        return 0.0
    try:
        v = float(t)
    except ValueError:
        return None
    if pct:
        v /= 100.0
    return -v if neg else v


def _number_out(v):
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return int(v)
    return v


def cell_value(sheet, r, c, text, fmt, checkbox=False):
    """What to write for a cell showing *text*: its exact number, a
    date, TRUE/FALSE, or the text."""
    if checkbox:
        return text.strip().upper() == "TRUE"
    if text == "":
        return None
    known = getattr(sheet, "_precise", {}).get((r, c))
    if known is not None and known[0] == text:
        return _number_out(float(known[1]))
    fmt = fmt or ""
    if fmt.startswith(("Date", "Time")):
        try:
            return _number_out(float(text))
        except ValueError:
            dt = _parse_date(text, fmt)
            if dt is not None:
                return dt
    if fmt and fmt not in ("General", "Text"):
        v = _plain_number(text, fmt)
        if v is not None:
            return _number_out(v)
    if fmt != "Text":
        try:
            return _number_out(float(text))
        except ValueError:
            pass
        up = text.strip().upper()
        if up in ("TRUE", "FALSE"):
            return up == "TRUE"
    if text.startswith("\u25ae "):            # a =PY object chip
        return text[2:]
    return text


def _safe_names(tabs, indices):
    out, used = {}, set()
    for i, si in enumerate(indices):
        name = tabs.tabText(si)
        safe = name[:31]
        for a, b in (("/", "-"), ("\\", "-"), ("?", ""), ("*", ""),
                     ("[", "("), ("]", ")"), (":", "-")):
            safe = safe.replace(a, b)
        safe = safe.strip("'") or f"Sheet{i + 1}"
        base, n = safe, 2
        while safe.lower() in used or safe == "kSheet_data":
            safe = f"{base[:28]} ({n})"
            n += 1
        used.add(safe.lower())
        out[si] = (name, safe)
    return out


def _rename_refs(formula, renames):
    """Point sheet references at the names the sheets got in Excel."""
    import re as _re
    for old, new in renames:
        q_new = "'" + new.replace("'", "''") + "'"
        formula = formula.replace("'" + old.replace("'", "''") + "'!",
                                  q_new + "!")
        formula = _re.sub(r"(?<![\w'.])" + _re.escape(old) + "!",
                          q_new + "!", formula)
    return formula


# ── Overlay → image helpers ──────────────────────────────────────────

def _pixmap_to_png_bytes(pixmap) -> bytes:
    """Convert a QPixmap to PNG bytes."""
    from PyQt5.QtCore import QBuffer, QIODevice
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    pixmap.save(buf, "PNG")
    return bytes(buf.data())


def _widget_grab_png(widget) -> bytes:
    """Grab a QWidget rendering as PNG bytes."""
    pixmap = widget.grab()
    return _pixmap_to_png_bytes(pixmap)



# ── Main export entry point ──────────────────────────────────────────

def export_workbook(workbook_widget, path: str,
                    progress_cb=None, process_events=None):
    """Export the full workbook to an Excel .xlsx file."""
    import openpyxl
    from openpyxl.utils import get_column_letter
    from PyQt5.QtCore import Qt as _Qt
    from .sheet import SheetWidget
    from . import xlsx_charts, xlsx_features, xlsx_layer, xlsx_shapes

    wb = openpyxl.Workbook()
    if wb.sheetnames:
        wb.remove(wb.active)

    tabs = workbook_widget.tabs
    sheet_indices = [i for i in range(tabs.count())
                     if isinstance(tabs.widget(i), SheetWidget)]
    names = _safe_names(tabs, sheet_indices)
    renames = [(o, n) for o, n in names.values() if o != n]
    total_sheets = len(sheet_indices)
    sheets_ws = [(tabs.widget(si), wb.create_sheet(title=names[si][1]))
                 for si in sheet_indices]
    layer = xlsx_layer.Writer(wb)
    drawings = {}
    from .core.tables import file_form
    all_tables = workbook_widget.all_tables()

    for out_i, (sheet, ws) in enumerate(sheets_ws):
        name = ws.title
        n_rows = sheet.row_count()
        n_cols = sheet.column_count()
        formulas = getattr(sheet, '_cell_formulas', {})
        cell_formats = getattr(sheet, '_cell_formats', {})
        col_formats = getattr(sheet, '_col_formats', {}) or {}
        st = layer.sheet(name)
        st["tab"] = names[sheet_indices[out_i]][0]
        st.update(xlsx_layer.sheet_extras(sheet))

        # ── Used range (skip trailing empty rows/cols) ───────────────
        max_row = max_col = 0
        for r in range(n_rows):
            for c in range(n_cols):
                it = sheet.table.item(r, c)
                if (it and it.text()) or (r, c) in formulas \
                        or (r, c) in cell_formats:
                    max_row = max(max_row, r)
                    max_col = max(max_col, c)
        for mr in getattr(sheet, '_merged_ranges', []):
            max_row = max(max_row, mr[0] + mr[2] - 1)
            max_col = max(max_col, mr[1] + mr[3] - 1)
        used_rows, used_cols = max_row + 1, max_col + 1

        # ── Values, formulas and formats ─────────────────────────────
        for r in range(used_rows):
            if progress_cb:
                progress_cb(int(100 * (out_i * used_rows + r)
                                / max(1, total_sheets * used_rows)))
            if process_events and r % 50 == 0:
                process_events()
            for c in range(used_cols):
                it = sheet.table.item(r, c)
                raw = it.text() if it else ""
                cf = cell_formats.get((r, c))
                nf = (cf.number_format if cf is not None
                      and cf.number_format else col_formats.get(c))
                box = it is not None and it.data(_Qt.CheckStateRole) \
                    is not None
                fm = formulas.get((r, c), "")
                value = cell_value(sheet, r, c, raw, nf, box)
                if fm and _is_excel_compatible(fm):
                    if all_tables:
                        fm = file_form(fm, all_tables, sheet, r, c)
                    val = _formula_for_excel(_rename_refs(fm, renames))
                else:
                    val = value
                    if fm:
                        layer.cell(name, r, c, fm, value)
                if val is None and cf is None and c not in col_formats:
                    continue
                cell = ws.cell(row=r + 1, column=c + 1, value=val)
                if cf is not None and not cf.is_empty():
                    _apply_cell_format(cell, cf, col_formats.get(c))
                elif col_formats.get(c) and val is not None:
                    cell.number_format = xl_number_format(col_formats[c])

        # ── Column widths, row heights, merges ───────────────────────
        for c in range(used_cols):
            xl_w = _px_to_col_width(sheet.table.columnWidth(c))
            if xl_w > 0:
                ws.column_dimensions[get_column_letter(c + 1)].width = xl_w
        default_h = sheet.table.verticalHeader().defaultSectionSize()
        for r in range(used_rows):
            h = sheet.table.rowHeight(r)
            if h != default_h and h > 0:
                ws.row_dimensions[r + 1].height = _px_to_row_height(h)
        for r0, c0, rspan, cspan in getattr(sheet, '_merged_ranges', []):
            if rspan > 1 or cspan > 1:
                ws.merge_cells(start_row=r0 + 1, start_column=c0 + 1,
                               end_row=r0 + rspan, end_column=c0 + cspan)

        xlsx_features.write_features(ws, sheet)

        # ── Charts: native, or a picture of the matplotlib chart ─────
        for chart in getattr(sheet, '_charts', []):
            try:
                how = xlsx_charts.write_chart(ws, chart, sheet, layer.helper)
                layer.obj(name, "chart", chart.to_dict(), how)
            except Exception:
                import traceback
                traceback.print_exc()

        # ── Pictures ─────────────────────────────────────────────────
        for img in getattr(sheet, '_images', []):
            try:
                png = _pixmap_to_png_bytes(img._pixmap)
                add_picture(ws, sheet, png, img.x(), img.y(),
                            img.width(), img.height())
                d = img.to_dict()
                layer.obj(name, "image", d, {"png": png_hash(png)})
            except Exception:
                import traceback
                traceback.print_exc()

        # ── Equations (pictures; the LaTeX goes in the layer) ────────
        for eqn in getattr(sheet, '_equations', []):
            try:
                png = _widget_grab_png(eqn)
                add_picture(ws, sheet, png, eqn.x(), eqn.y(),
                            eqn.width(), eqn.height())
                layer.obj(name, "equation", eqn.to_dict(),
                          {"png": png_hash(png)})
            except Exception:
                import traceback
                traceback.print_exc()

        # ── Shapes: real Excel shapes, a picture for the odd kind ────
        shapes = [s for s in getattr(sheet, '_shapes', [])
                  if not s.isHidden()]
        native = [s for s in shapes if xlsx_shapes.can_write(s)]
        drawings[name] = xlsx_shapes.anchors_for(sheet, native)
        for i, shp in enumerate(native):
            layer.obj(name, "shape", shp.to_dict(), {"sid": 1000 + i})
        for shp in shapes:
            if shp in native:
                continue
            try:
                was = shp._selected
                shp._selected = False
                png = _widget_grab_png(shp)
                shp._selected = was
                add_picture(ws, sheet, png, shp.x(), shp.y(),
                            shp.width(), shp.height())
                layer.obj(name, "shape", shp.to_dict(),
                          {"png": png_hash(png)})
            except Exception:
                import traceback
                traceback.print_exc()

    ct = getattr(workbook_widget, "_combined_tab", None)
    if ct is not None:
        try:
            layer.state["layout_settings"] = ct.get_settings()
        except Exception:
            pass
    layer.finish()
    if sheets_ws:
        states = [getattr(s, "_tab_state", -1) for s, _ws in sheets_ws]
        for (_s, ws), st in zip(sheets_ws, states):
            if st != -1:
                ws.sheet_state = "hidden" if st == 0 else "veryHidden"
        wb.active = states.index(-1) if -1 in states else 0
    from .core.names import into_openpyxl
    into_openpyxl(workbook_widget.defined_names, wb)
    wb.save(path)
    xlsx_shapes.inject(path, drawings)
