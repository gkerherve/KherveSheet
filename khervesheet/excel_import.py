"""Excel (.xlsx) import: values (exact numbers, dates, booleans),
formulas, number formats and cell styles, merged cells, column widths and
row heights, notes, links, dropdowns, conditional formats, hidden rows
and columns, native charts, pictures, shapes and connectors — and the
kSheet layer (xlsx_layer) that brings back Python cells, chart settings
and the rest when the file was written by kSheet.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import posixpath
import xml.etree.ElementTree as ET
import zipfile

from PyQt5.QtCore import Qt

from .cellformat import CellFormat
from .core.xlsx import build_theme_palette


# ── Cell formatting ────────────────────────────────────────────────────

_VALIGN = {"top": Qt.AlignTop, "center": Qt.AlignVCenter,
           "bottom": Qt.AlignBottom}


def cell_format_from_xl(cell, palette):
    """A CellFormat from an openpyxl cell's style, or None when the cell
    carries no non-default formatting."""
    from .core.xlsx import format_from_xl
    d = format_from_xl(cell, palette)
    al = getattr(cell, "alignment", None)
    if al is not None:
        if "alignment" in d and al.vertical in _VALIGN:
            h = d["alignment"] & int(Qt.AlignHorizontal_Mask)
            d["alignment"] = int(h | _VALIGN[al.vertical])
        if al.indent:
            d["indent"] = int(al.indent)
        rot = int(al.textRotation or 0)
        if rot:
            d["rotation"] = rot if rot <= 90 or rot == 255 else 90 - rot
    if not d:
        return None
    return CellFormat.from_dict(d)


def _serial(v):
    """A datetime/date/time as Excel's serial day number."""
    import datetime
    if isinstance(v, datetime.datetime):
        delta = v - datetime.datetime(1899, 12, 30)
        return delta.days + delta.seconds / 86400.0
    if isinstance(v, datetime.date):
        return float((v - datetime.date(1899, 12, 30)).days)
    if isinstance(v, datetime.time):
        return (v.hour * 3600 + v.minute * 60 + v.second) / 86400.0
    return v


def _display(sheet, r, c, v):
    """(text shown, exact number or None) for an Excel value."""
    import datetime
    from .core.xlsx import _source
    if v is None:
        return "", None
    if isinstance(v, bool):
        return ("TRUE" if v else "FALSE"), None
    if isinstance(v, (datetime.date, datetime.time, datetime.timedelta)):
        if isinstance(v, datetime.timedelta):
            v = v.total_seconds() / 86400.0
        else:
            v = _serial(v)
        cf = sheet._cell_formats.get((r, c))
        if cf is None or not cf.number_format:
            cf = sheet._cell_formats.setdefault((r, c), CellFormat())
            cf.number_format = "Date:%Y-%m-%d"
    if isinstance(v, (int, float)):
        text = sheet._apply_cell_number_format(_source(v), r, c, exact=v)
        return text, float(v)
    return str(v), None


# ── Loading a workbook ─────────────────────────────────────────────────

def _sizes(sheet, ws):
    from openpyxl.utils import column_index_from_string
    t = sheet.table
    for letter, dim in list(ws.column_dimensions.items()):
        if dim.width is None or not dim.customWidth and dim.width == 13:
            continue
        lo = dim.min or column_index_from_string(letter)
        hi = min(dim.max or lo, lo + 300, t.columnCount())
        px = int(round(float(dim.width) * 7.0 + 5))
        for c in range(lo - 1, hi):
            t.setColumnWidth(c, max(8, px))
    for r, dim in list(ws.row_dimensions.items()):
        if dim.height is not None and 0 < r <= t.rowCount():
            t.setRowHeight(r - 1, max(6, int(round(dim.height * 96 / 72))))


def _merges(sheet, ws):
    for rng in ws.merged_cells.ranges:
        r0, c0 = rng.min_row - 1, rng.min_col - 1
        rs, cs = rng.max_row - rng.min_row + 1, rng.max_col - rng.min_col + 1
        if rs > 1 or cs > 1:
            sheet.table.setSpan(r0, c0, rs, cs)
            sheet._merged_ranges.append((r0, c0, rs, cs))


def fill_sheet(win, sheet, ws_f, ws_v, palette, tick=None):
    """Put one worksheet's cells, formats, merges and sizes on *sheet*."""
    from PyQt5.QtWidgets import QTableWidgetItem
    from .core.xlsx import formula_from_excel
    n_rows = ws_f.max_row or 0
    n_cols = ws_f.max_column or 0
    t = sheet.table
    t.blockSignals(True)
    t.setRowCount(max(n_rows + 1, t.rowCount()))
    t.setColumnCount(max(n_cols + 1, t.columnCount()))
    sheet._refresh_headers()
    pending = []
    for row in ws_f.iter_rows():
        if tick is not None:
            tick()
        for xl in row:
            fv = xl.value
            cmt = getattr(xl, "comment", None)
            if fv is None and cmt is None and not xl.has_style:
                continue
            r, c = xl.row - 1, xl.column - 1
            if cmt is not None and getattr(cmt, "text", None):
                text = cmt.text
                author = getattr(cmt, "author", "") or ""
                if author and text.startswith(author + ":\n"):
                    text = text[len(author) + 2:]
                sheet._cell_notes[(r, c)] = {"text": text, "kind": "note"}
            cf = cell_format_from_xl(xl, palette)
            if cf is not None:
                sheet._cell_formats[(r, c)] = cf
            formula = None
            if isinstance(fv, str) and fv.startswith("=") and len(fv) > 1:
                formula = fv
            elif fv is not None and not isinstance(fv, (str, int, float,
                                                         bool)):
                txt = getattr(fv, "text", None)      # array formulas
                if isinstance(txt, str):
                    formula = txt if txt.startswith("=") else "=" + txt
            if formula is not None:
                formula = formula_from_excel(formula)
                sheet._cell_formulas[(r, c)] = formula
                sheet._register_deps(r, c, formula)
                cached = (ws_v.cell(r + 1, c + 1).value
                          if ws_v is not None else None)
                if cached is None:
                    pending.append((r, c))
                    display, exact = "", None
                else:
                    display, exact = _display(sheet, r, c, cached)
            else:
                display, exact = _display(sheet, r, c, fv)
            it = QTableWidgetItem(display)
            t.setItem(r, c, it)
            sheet._shadow[(r, c)] = display
            if exact is not None:
                sheet._remember_value(r, c, display, exact)
            if cf is not None:
                sheet._apply_format_to_item(it, cf)
    # Excel never cached these (written by another program): compute.
    for _ in range(2 if pending else 0):
        for r, c in pending:
            fm = sheet._cell_formulas.get((r, c))
            res = str(sheet._evaluate_formula(fm, r, c,
                                              sheet._cell_decimals(r, c)))
            it = t.item(r, c)
            if it is not None:
                it.setText(res)
            sheet._shadow[(r, c)] = res
            sheet._remember_value(r, c, res, sheet._last_raw)
    _merges(sheet, ws_f)
    _sizes(sheet, ws_f)
    t.blockSignals(False)


def load_xlsx(win, path):
    """Replace *win*'s workbook with the .xlsx at *path*."""
    import openpyxl
    from PyQt5.QtWidgets import QApplication
    from . import xlsx_charts, xlsx_features, xlsx_layer
    wb_f = openpyxl.load_workbook(path, data_only=False)
    try:
        wb_v = openpyxl.load_workbook(path, data_only=True)
    except Exception:
        wb_v = None
    layer = xlsx_layer.read(wb_f) or {}
    layer_sheets = layer.get("sheets") or {}

    wb = win._workbook
    for s in wb.all_sheets():
        idx = wb.tabs.indexOf(s)
        if idx >= 0:
            wb.tabs.removeTab(idx)
            s.deleteLater()

    from .core.names import from_openpyxl
    wb.defined_names.clear()
    wb.defined_names.update(from_openpyxl(wb_f))
    palette = build_theme_palette(wb_f)
    titles = [n for n in wb_f.sheetnames if n != xlsx_layer.SHEET
              and hasattr(wb_f[n], "iter_rows")]
    total = sum((wb_f[n].max_row or 0) for n in titles) or 1
    done = [0]

    def tick():
        done[0] += 1
        if done[0] % 50 == 0:
            win._progress.setValue(int(100 * done[0] / total))
            QApplication.processEvents()

    sheet_by_title = {}
    for title in titles:
        sheet = wb.add_sheet(title)
        sheet_by_title[title] = sheet
        fill_sheet(win, sheet, wb_f[title],
                   wb_v[title] if wb_v is not None else None, palette, tick)

    wb.ensure_layout_tabs()
    win._wire_undo_to_sheets()
    if titles:
        wb.tabs.setCurrentWidget(sheet_by_title[titles[0]])

    for title in titles:
        sheet, ws = sheet_by_title[title], wb_f[title]
        xlsx_features.read_features(sheet, ws, palette)
        sheet._tab_state = {"hidden": 0, "veryHidden": 2}.get(
            ws.sheet_state, -1)
        st = layer_sheets.get(title) or {}
        xlsx_layer.restore_extras(sheet, st)
        # Charts kSheet wrote natively come back from the layer.
        ours = {tuple(o["cell"]) for o in st.get("objects") or []
                if o.get("kind") == "chart" and o.get("native")
                and o.get("cell")}
        xlsx_charts.read_charts(sheet, ws, sheet_by_title, skip=ours)
        present_cells = {xlsx_charts.anchor_cell(ch)
                         for ch in getattr(ws, "_charts", []) or []}
        sheet._xl_chart_cells = present_cells

    found = import_drawings(path, sheet_by_title, layer_sheets)

    for title in titles:
        sheet, st = sheet_by_title[title], layer_sheets.get(title) or {}
        seen = found.get(title, {"png": set(), "sid": set()})

        def present(obj, seen=seen, sheet=sheet):
            if obj.get("native"):
                return tuple(obj.get("cell") or ()) in sheet._xl_chart_cells
            if obj.get("sid") is not None:
                return obj["sid"] in seen["sid"]
            if obj.get("png"):
                return obj["png"] in seen["png"]
            return False
        xlsx_layer.restore_objects(sheet, st, present)
        _restore_formulas(win, path, sheet, st, wb_f[title])

    wb.refresh_cross_sheet()
    for title in titles:
        _recompute(sheet_by_title[title])
    wb.show_tab_states()
    ls = layer.get("layout_settings")
    if ls and getattr(wb, "_combined_tab", None) is not None:
        try:
            wb._combined_tab.apply_settings(ls)
        except Exception:
            pass
    return len(titles)


def _recompute(sheet):
    """Formula results through kSheet's own engine, shown as a live edit
    shows them.  Where the engine has no answer (a function it lacks)
    Excel's saved value stays."""
    from .core.python import is_python_source
    cells = [(r, c) for (r, c), f in sheet._cell_formulas.items()
             if not is_python_source(f)]
    t = sheet.table
    for _ in range(2 if cells else 0):
        for r, c in cells:
            it = t.item(r, c)
            old = it.text() if it is not None else ""
            try:
                sheet._reeval_formula_cell(r, c)
            except Exception:
                continue
            it = t.item(r, c)
            new = it.text() if it is not None else ""
            if new.startswith("#") and old and not old.startswith("#"):
                sheet._set_cell_quiet(r, c, old)


def _restore_formulas(win, path, sheet, st, ws):
    """kSheet-only formulas back in their cells; =PY ones run only when
    the user trusts the file (else Excel's value stays, code kept)."""
    from .core.python import is_python_source
    from .xlsx_layer import restore_cells

    def value(r, c):
        return ws.cell(r + 1, c + 1).value
    cells = restore_cells(sheet, st, value)
    if not cells:
        return
    py = [x for x in cells if is_python_source(x[2])]
    plain = [x for x in cells if not is_python_source(x[2])]
    if py and win._confirm_python_trust(path):
        sheet._apply_cell_sources(py + plain)
        if getattr(sheet, "_py_loops", None):
            try:
                sheet._start_py_loops()
            except Exception:
                pass
        return
    for r, c, src in py:
        sheet._cell_formulas[(r, c)] = src
    if plain:
        sheet._apply_cell_sources(plain)


# ── Drawing import: text boxes + pictures (raw drawing XML —
#    openpyxl can't read shapes, and drops pictures without Pillow) ──────

_NS = {
    "or": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
_R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_R_EMBED = ("{http://schemas.openxmlformats.org/officeDocument"
            "/2006/relationships}embed")

# OpenXML drawing offsets are in EMU; 9525 EMU per screen pixel (96 dpi).
_EMU_PER_PX = 9525


def _resolve(base, target):
    # Absolute targets ('/xl/media/image1.png', as written by openpyxl)
    # are package-root relative; zip entry names carry no leading slash.
    if target.startswith("/"):
        return posixpath.normpath(target).lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), target))


def _read_rels(zf, names, rels_path):
    """Return {rId: resolved_target} for a .rels part."""
    out = {}
    if rels_path not in names:
        return out
    root = ET.fromstring(zf.read(rels_path))
    for rel in root.findall("pr:Relationship", _NS):
        out[rel.get("Id")] = _resolve(rels_path.replace("_rels/", ""),
                                      rel.get("Target"))
    return out


def _sp_text(sp):
    paras = []
    for p in sp.findall(".//a:p", _NS):
        runs = [t.text or "" for t in p.findall(".//a:t", _NS)]
        paras.append("".join(runs))
    return "\n".join(paras).strip()


def _sp_fill(sp):
    """Return the shape's solid fill colour as #RRGGBB, or None."""
    sppr = sp.find("xdr:spPr", _NS)
    if sppr is None:
        return None
    fill = sppr.find("a:solidFill", _NS)
    if fill is None:
        return None
    srgb = fill.find("a:srgbClr", _NS)
    if srgb is not None and srgb.get("val"):
        return "#" + srgb.get("val").upper()
    return None


def _sp_outline(sp):
    """Return (colour #RRGGBB or None, width_pts float) for the line."""
    sppr = sp.find("xdr:spPr", _NS)
    if sppr is None:
        return None, 1.0
    ln = sppr.find("a:ln", _NS)
    if ln is None:
        return "#000000", 1.0
    col = None
    sf = ln.find("a:solidFill", _NS)
    if sf is not None:
        srgb = sf.find("a:srgbClr", _NS)
        if srgb is not None and srgb.get("val"):
            col = "#" + srgb.get("val").upper()
    w = ln.get("w")
    width = (int(w) / 12700.0) if w else 1.0   # EMU → points
    return col, max(0.5, width)


def _anchor_cell(node):
    """Return (col, row) ints from an xdr:from / xdr:to node."""
    if node is None:
        return None
    cc = node.find("xdr:col", _NS)
    rc = node.find("xdr:row", _NS)
    col = int(cc.text) if cc is not None and cc.text else 0
    row = int(rc.text) if rc is not None and rc.text else 0
    return col, row


def _col_x(table, col):
    """Pixel x of a column edge; columns beyond the table's current
    extent count at the default section width."""
    n = table.columnCount()
    x = sum(table.columnWidth(c) for c in range(min(col, n)))
    if col > n:
        x += (col - n) * max(
            table.horizontalHeader().defaultSectionSize(), 1)
    return x


def _row_y(table, row):
    """Pixel y of a row edge; rows beyond the table's current extent
    count at the default section height."""
    n = table.rowCount()
    y = sum(table.rowHeight(r) for r in range(min(row, n)))
    if row > n:
        y += (row - n) * max(
            table.verticalHeader().defaultSectionSize(), 1)
    return y


def _anchor_px(node, table):
    """Resolve an xdr:from / xdr:to node to viewport pixel coordinates,
    including the sub-cell EMU offsets.  Returns (x, y) or None."""
    if node is None:
        return None

    def _num(tag):
        el = node.find(tag, _NS)
        try:
            return int(el.text) if el is not None and el.text else 0
        except ValueError:
            return 0

    return (_col_x(table, _num("xdr:col"))
            + _num("xdr:colOff") // _EMU_PER_PX,
            _row_y(table, _num("xdr:row"))
            + _num("xdr:rowOff") // _EMU_PER_PX)


def _anchor_box(anc, table):
    """An anchor's (x, y, w, h) in viewport pixels, or None."""
    frm = _anchor_px(anc.find("xdr:from", _NS), table)
    if frm is None:
        # absoluteAnchor positions in raw EMU instead of cell anchors.
        pos = anc.find("xdr:pos", _NS)
        if pos is None:
            return None
        frm = (int(pos.get("x") or 0) // _EMU_PER_PX,
               int(pos.get("y") or 0) // _EMU_PER_PX)
    x, y = frm
    w = h = 0
    to = _anchor_px(anc.find("xdr:to", _NS), table)
    if to is not None:
        w, h = to[0] - x, to[1] - y
    else:
        ext = anc.find("xdr:ext", _NS)
        if ext is not None:
            w = int(ext.get("cx") or 0) // _EMU_PER_PX
            h = int(ext.get("cy") or 0) // _EMU_PER_PX
    return max(0, x), max(0, y), w, h


def _import_picture(blob, box, sheet):
    """Recreate one picture as an EmbeddedImage on *sheet*.  Returns
    True when an image was placed."""
    from PyQt5.QtGui import QPixmap
    from .embedded_image import EmbeddedImage
    pm = QPixmap()
    if not pm.loadFromData(blob) or pm.isNull():
        return False   # unsupported format (e.g. EMF/WMF)
    x_px, y_px, w_px, h_px = box
    img = EmbeddedImage(pm, sheet.table.viewport())
    img.move(x_px, y_px)
    if w_px > 10 and h_px > 10:
        img.resize(w_px, h_px)
        img._aspect_ratio = w_px / max(h_px, 1)
    if not hasattr(sheet, "_images"):
        sheet._images = []
    sheet._images.append(img)
    img.show()
    return True


def import_drawings(path, sheet_by_title, layer_sheets=None):
    """Pictures, shapes and connectors from each sheet's drawing part
    (openpyxl reads neither shapes nor, without Pillow, pictures).

    Pictures and shapes kSheet wrote come back from its layer instead,
    with every setting: those are only noted here as still present.
    Returns {sheet title: {"png": {sha1}, "sid": {shape id}}}."""
    from .xlsx_charts import png_hash
    from .xlsx_shapes import mark_id, read_shapes
    layer_sheets = layer_sheets or {}
    found = {}
    try:
        zf = zipfile.ZipFile(path)
    except Exception:
        return found
    with zf:
        names = set(zf.namelist())
        if "xl/workbook.xml" not in names:
            return found
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        wb_rels = _read_rels(zf, names, "xl/_rels/workbook.xml.rels")
        for sh in wb_root.iter("{http://schemas.openxmlformats.org/"
                               "spreadsheetml/2006/main}sheet"):
            title = sh.get("name")
            sheet = sheet_by_title.get(title)
            if sheet is None:
                continue
            seen = found.setdefault(title, {"png": set(), "sid": set()})
            objs = (layer_sheets.get(title) or {}).get("objects") or []
            ours_png = {o["png"] for o in objs if o.get("png")}
            ours_sid = {o["sid"] for o in objs if o.get("sid") is not None}
            ws_path = wb_rels.get(sh.get(_R_ID))
            if not ws_path or ws_path not in names:
                continue
            ws_rels = _read_rels(
                zf, names, posixpath.dirname(ws_path) + "/_rels/"
                + posixpath.basename(ws_path) + ".rels")
            if not (layer_sheets.get(title) or {}).get(
                    "insert", {}).get("buttons"):
                for vml in ws_rels.values():
                    if vml.endswith(".vml") and vml in names:
                        from .xlsx_buttons import import_buttons
                        try:
                            import_buttons(sheet, zf.read(vml).decode(
                                "utf-8", "replace"))
                        except Exception:
                            import traceback
                            traceback.print_exc()
            for draw_path in ws_rels.values():
                if "drawings/" not in draw_path \
                        or not draw_path.endswith(".xml") \
                        or draw_path not in names:
                    continue
                try:
                    _one_drawing(zf, names, draw_path, sheet, seen,
                                 ours_png, ours_sid, png_hash, mark_id,
                                 read_shapes)
                except Exception:
                    import traceback
                    traceback.print_exc()
            sheet.table.viewport().update()
    return found


def _one_drawing(zf, names, draw_path, sheet, seen, ours_png, ours_sid,
                 png_hash, mark_id, read_shapes):
    table = sheet.table
    draw_rels = _read_rels(
        zf, names, posixpath.dirname(draw_path) + "/_rels/"
        + posixpath.basename(draw_path) + ".rels")
    d_root = ET.fromstring(zf.read(draw_path))
    for anc in list(d_root):
        # Pictures, including those nested in group shapes.
        for pic in anc.findall(".//xdr:pic", _NS):
            blip = pic.find("xdr:blipFill/a:blip", _NS)
            target = draw_rels.get(blip.get(_R_EMBED)) \
                if blip is not None else None
            if not target or target not in names:
                continue
            blob = zf.read(target)
            h = png_hash(blob)
            if h in ours_png:
                seen["png"].add(h)
                continue
            box = _anchor_box(anc, table)
            if box is not None:
                _import_picture(blob, box, sheet)
        for el in anc.iter():
            if el.tag.split("}")[-1] == "cNvPr":
                sid = mark_id(el.get("descr"))
                if sid is not None and sid in ours_sid:
                    seen["sid"].add(sid)
    # Ours that the layer restores are skipped; the rest are read as is.
    read_shapes(sheet, d_root, lambda anc: _anchor_box(anc, table),
                skip=seen["sid"])
