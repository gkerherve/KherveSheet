"""Charts and floating objects in an .xlsx: native Excel charts where
Excel has the chart type, a picture of the matplotlib chart where it
does not (never both), and exact placement for every object.

``write_chart(ws, chart, sheet, helper)`` returns how the chart went out
(``"native"`` or ``"picture"`` with the picture's hash), so the kSheet
layer (xlsx_layer) can recognise and skip it when the file is opened
again.  ``read_charts(sheet, ws, book, skip)`` rebuilds native charts
from a file that has no kSheet layer, or charts added in Excel.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import hashlib
import io
import math

import numpy as np

#: Our chart kinds Excel can draw itself, by Excel chart family.
_FAMILY = {
    "Line": "scatter", "Scatter": "scatter", "Line+Symbol": "scatter",
    "Smooth Line": "scatter", "Log-Log": "scatter",
    "Semi-Log X": "scatter", "Semi-Log Y": "scatter",
    "Bar": "column", "Horizontal Bar": "bar",
    "Area": "area", "Stacked Area": "area",
    "Pie": "pie", "Doughnut": "doughnut", "Radar": "radar",
}
_EMU_PER_PX = 9525


def png_hash(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


# ── Placement ────────────────────────────────────────────────────────
def _cell_at(sizes, px):
    """(index, offset) of the cell containing *px* along one axis."""
    acc = 0
    for i, s in enumerate(sizes):
        if acc + s > px:
            return i, px - acc
        acc += s
    return len(sizes), max(0, px - acc)


def anchor(sheet, x, y, w, h):
    """A OneCellAnchor at pixel (x, y) of the unscrolled sheet, w × h."""
    from openpyxl.drawing.spreadsheet_drawing import (
        AnchorMarker, OneCellAnchor,
    )
    from openpyxl.drawing.xdr import XDRPositiveSize2D
    t = sheet.table
    cols = [t.columnWidth(c) for c in range(t.columnCount())]
    rows = [t.rowHeight(r) for r in range(t.rowCount())]
    c, dx = _cell_at(cols, max(0, int(x)))
    r, dy = _cell_at(rows, max(0, int(y)))
    return OneCellAnchor(
        _from=AnchorMarker(col=c, colOff=int(dx) * _EMU_PER_PX,
                           row=r, rowOff=int(dy) * _EMU_PER_PX),
        ext=XDRPositiveSize2D(int(w) * _EMU_PER_PX, int(h) * _EMU_PER_PX))


def add_picture(ws, sheet, png: bytes, x, y, w, h):
    from openpyxl.drawing.image import Image as XlImage
    img = XlImage(io.BytesIO(png))
    img.width, img.height = int(w), int(h)
    img.anchor = anchor(sheet, x, y, w, h)
    ws.add_image(img)


def chart_png(chart) -> bytes:
    buf = io.BytesIO()
    fig = chart._figure
    fig.savefig(buf, format="png", dpi=150, facecolor=fig.get_facecolor(),
                edgecolor="none")
    return buf.getvalue()


# ── Series data: the sheet's own cells, or a hidden helper range ─────
class Helper:
    """Columns on the hidden kSheet sheet for data a chart plots that is
    not sitting in the workbook's cells (computed or filtered series)."""

    def __init__(self, ws, first_col=3):
        self.ws = ws
        self.col = first_col

    def put(self, values):
        from openpyxl.chart import Reference
        col = self.col
        self.col += 1
        for i, v in enumerate(values):
            self.ws.cell(row=i + 1, column=col, value=_plain(v))
        return Reference(self.ws, min_col=col, min_row=1,
                         max_row=max(1, len(values)))


def _plain(v):
    if isinstance(v, (np.floating, np.integer)):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def _number(text):
    try:
        v = float(text)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _cells_ref(ws, sheet, col, r0, r1, want):
    """A Reference to rows r0..r1 of column *col* when those cells hold
    exactly *want* (a header row above the numbers is skipped)."""
    from openpyxl.chart import Reference
    if col is None or r0 is None or r1 is None:
        return None
    vals = [sheet._value(r, col) if hasattr(sheet, "_value")
            else _number(sheet.cell_text(r, col)) for r in range(r0, r1 + 1)]
    while vals and not isinstance(vals[0], (int, float)):
        vals.pop(0)
        r0 += 1
    want = [float(v) for v in want]
    if len(vals) != len(want) or not want:
        return None
    for v, w in zip(vals, want):
        if not isinstance(v, (int, float)) or isinstance(v, bool) \
                or abs(float(v) - w) > 1e-9 * max(1.0, abs(w)):
            return None
    return Reference(ws, min_col=col + 1, min_row=r0 + 1, max_row=r1 + 1)


def _refs(ws, sheet, s, helper, d):
    y = [v for v in s.get("y", [])]
    x = [v for v in s.get("x", [])]
    y_ref = _cells_ref(ws, sheet, s.get("y_col"), s.get("y_row_start"),
                       s.get("y_row_end"), y) if _all_num(y) else None
    x_col = s.get("x_col", d.get("x_col"))
    x_ref = _cells_ref(ws, sheet, x_col, s.get("x_row_start"),
                       s.get("x_row_end"), x) if _all_num(x) else None
    # What is not in the cells as plotted goes on the hidden sheet.
    if y_ref is None:
        y_ref = helper.put(y)
    if x and x_ref is None:
        x_ref = helper.put(x)
    return x_ref, y_ref


def _all_num(vals):
    return bool(len(vals)) and all(_number(v) is not None for v in vals)


# ── Native chart ─────────────────────────────────────────────────────
def native_family(d: dict):
    """The Excel chart family for a chart dict, or None for a picture."""
    series = [s for s in d.get("series", []) if s.get("visible", True)]
    if not series:
        return None
    fams = {_FAMILY.get(s.get("plot_type")) for s in series}
    if len(fams) != 1 or None in fams:
        return None
    fam = fams.pop()
    if fam in ("pie", "doughnut") and len(series) != 1:
        return None
    if d.get("trendlines") or d.get("annotations") \
            or d.get("heatmap_config") or d.get("surface3d_config"):
        return None                       # Excel cannot show those as drawn
    if fam == "scatter" and not all(_all_num(s.get("x", []))
                                    for s in series):
        return None
    return fam


def _hex(c):
    if not c:
        return None
    try:
        from matplotlib.colors import to_hex
        return to_hex(c).lstrip("#").upper()
    except Exception:
        return None


_MARKERS = {"o": "circle", "s": "square", "^": "triangle", "v": "triangle",
            "D": "diamond", "d": "diamond", "x": "x", "+": "plus",
            "*": "star", ".": "dot"}


def _style_series(sr, s, fam):
    col = _hex(s.get("color"))
    gp = sr.graphicalProperties
    if fam in ("column", "bar", "area", "radar_fill"):
        if col:
            gp.solidFill = col
            gp.line.solidFill = col
        return
    if fam in ("pie", "doughnut"):
        return
    ptype = s.get("plot_type")
    lw = s.get("linewidth")
    ls = s.get("linestyle")
    if ptype == "Scatter" or ls in ("None", "none", ""):
        gp.line.noFill = True         # never with a solidFill: invalid
    else:
        if col:
            gp.line.solidFill = col
        if lw:
            gp.line.width = int(float(lw) * 12700)
    if ptype == "Smooth Line":
        sr.smooth = True
    from openpyxl.chart.marker import Marker
    mk = s.get("marker")
    if ptype in ("Scatter", "Line+Symbol") or (mk and mk not in (
            "None", "none", "", " ")):
        sym = _MARKERS.get(str(mk), "circle")
        size = int(max(2, min(72, float(s.get("markersize") or 5))))
        sr.marker = Marker(symbol=sym, size=size)
        fill = _hex(s.get("markerfacecolor")) or col
        if fill:
            sr.marker.graphicalProperties = None
            from openpyxl.chart.shapes import GraphicalProperties
            sr.marker.graphicalProperties = GraphicalProperties(
                solidFill=fill)
            sr.marker.graphicalProperties.line.solidFill = (
                _hex(s.get("markeredgecolor")) or fill)
    else:
        sr.marker = Marker(symbol="none")
    sr.smooth = bool(ptype == "Smooth Line")


def _limits(d, axis):
    for key, st in (d.get("axis_props") or {}).items():
        k = str(key).lower()
        mine = ("x" in k or "bottom" in k) if axis == "x" else \
            ("y" in k or "left" in k)
        if mine and isinstance(st, dict) and not st.get("limit_auto", True):
            return st.get("limit_min"), st.get("limit_max")
    return None, None


def build_native(ws, chart, sheet, helper, fam):
    from openpyxl.chart import (
        AreaChart, BarChart, DoughnutChart, PieChart, RadarChart,
        ScatterChart, Series,
    )
    d = chart.to_dict()
    series = [s for s in d["series"] if s.get("visible", True)]
    kinds = {s.get("plot_type") for s in series}
    if fam == "scatter":
        xc = ScatterChart()
        xc.style = 13
        xc.scatterStyle = "lineMarker"
    elif fam in ("column", "bar"):
        xc = BarChart()
        xc.type = "col" if fam == "column" else "bar"
        bc = d.get("bar_config") or {}
        mode = str(bc.get("mode", bc.get("grouping", ""))).lower()
        if "stack" in mode:
            xc.grouping = "percentStacked" if "percent" in mode \
                else "stacked"
            xc.overlap = 100
    elif fam == "area":
        xc = AreaChart()
        if "Stacked Area" in kinds:
            xc.grouping = "stacked"
    elif fam == "pie":
        xc = PieChart()
    elif fam == "doughnut":
        xc = DoughnutChart()
    else:
        xc = RadarChart()
        xc.type = "marker"

    for s in series:
        x_ref, y_ref = _refs(ws, sheet, s, helper, d)
        title = str(s.get("label") or "")
        if fam == "scatter":
            sr = Series(y_ref, xvalues=x_ref, title=title or None)
            xc.series.append(sr)
        else:
            xc.add_data(y_ref, titles_from_data=False)
            sr = xc.series[-1]
            from openpyxl.chart.series import SeriesLabel
            if title:
                sr.tx = SeriesLabel(v=title)
            if x_ref is not None:
                xc.set_categories(x_ref)
        _style_series(sr, s, fam)

    if d.get("title"):
        xc.title = d["title"]
    if fam not in ("pie", "doughnut"):
        if d.get("xlabel"):
            xc.x_axis.title = d["xlabel"]
        if d.get("ylabel"):
            xc.y_axis.title = d["ylabel"]
        # openpyxl ≥ 3.1 hides axes unless told otherwise.
        xc.x_axis.delete = False
        xc.y_axis.delete = False
        if not d.get("grid"):
            xc.y_axis.majorGridlines = None
        if d.get("xscale") == "log":
            xc.x_axis.scaling.logBase = 10
        if d.get("yscale") == "log":
            xc.y_axis.scaling.logBase = 10
        for ax, name in ((xc.x_axis, "x"), (xc.y_axis, "y")):
            lo, hi = _limits(d, name)
            if lo is not None and hi is not None:
                ax.scaling.min, ax.scaling.max = float(lo), float(hi)
        if d.get("x_inverted"):
            xc.x_axis.scaling.orientation = "maxMin"
        if d.get("y_inverted"):
            xc.y_axis.scaling.orientation = "maxMin"
    if d.get("legend_visible", True) is False or (
            len(series) == 1 and fam not in ("pie", "doughnut")):
        xc.legend = None
    xc.plotVisOnly = False
    xc.anchor = anchor(sheet, chart.x(), chart.y(), chart.width(),
                       chart.height())
    ws.add_chart(xc)


def write_chart(ws, chart, sheet, helper) -> dict:
    """Put one chart on *ws*: native when Excel has the type, else a
    picture.  Returns {"native": bool, "png": hash or None, "cell":
    [col, row] of a native chart's top-left anchor}."""
    try:
        fam = native_family(chart.to_dict())
    except Exception:
        fam = None
    if fam is not None:
        try:
            build_native(ws, chart, sheet, helper, fam)
            frm = ws._charts[-1].anchor._from
            return {"native": True, "png": None,
                    "cell": [int(frm.col), int(frm.row)]}
        except Exception:
            import traceback
            traceback.print_exc()
    png = chart_png(chart)
    add_picture(ws, sheet, png, chart.x(), chart.y(), chart.width(),
                chart.height())
    return {"native": False, "png": png_hash(png)}


# ── Reading native charts ────────────────────────────────────────────
_READ_TYPE = {
    "lineChart": "Line", "line3DChart": "Line", "scatterChart": "Line",
    "barChart": "Bar", "bar3DChart": "Bar", "areaChart": "Area",
    "area3DChart": "Area", "pieChart": "Pie", "pie3DChart": "Pie",
    "doughnutChart": "Doughnut", "radarChart": "Radar",
    "bubbleChart": "Scatter",
}


def _rich_text(title):
    """Plain text of an openpyxl Title, or ''."""
    if title is None:
        return ""
    tx = getattr(title, "tx", None)
    rich = getattr(tx, "rich", None) if tx is not None else None
    if rich is None:
        return ""
    out = []
    for p in rich.p or []:
        out.append("".join((r.t or "") for r in (p.r or [])))
    return "\n".join(out).strip()


def _kind(ch, ser):
    tag = getattr(ch, "tagname", "")
    kind = _READ_TYPE.get(tag, "Line")
    if tag == "scatterChart":
        line = getattr(getattr(ser, "spPr", None), "ln", None)
        no_line = line is not None and getattr(line, "noFill", False)
        marker = getattr(getattr(ser, "marker", None), "symbol", None)
        if no_line:
            kind = "Scatter"
        elif getattr(ser, "smooth", False):
            kind = "Smooth Line"
        elif marker not in (None, "none"):
            kind = "Line+Symbol"
    elif kind == "Bar" and getattr(ch, "barDir", "col") == "bar":
        kind = "Horizontal Bar"
    elif kind == "Area" and getattr(ch, "grouping", "") == "stacked":
        kind = "Stacked Area"
    return kind


def _place(chart, sheet, ch):
    anc = getattr(ch, "anchor", None)
    frm = getattr(anc, "_from", None)
    t = sheet.table
    if frm is None:
        off = len(sheet._charts) * 30
        chart.move(40 + off, 40 + off)
        return
    from .excel_import import _col_x, _row_y
    x = _col_x(t, int(frm.col)) + int(frm.colOff or 0) // _EMU_PER_PX
    y = _row_y(t, int(frm.row)) + int(frm.rowOff or 0) // _EMU_PER_PX
    chart.move(x, y)
    to = getattr(anc, "to", None)
    ext = getattr(anc, "ext", None)
    w = h = 0
    if to is not None and hasattr(to, "col"):
        w = _col_x(t, int(to.col)) + int(to.colOff or 0) // _EMU_PER_PX - x
        h = _row_y(t, int(to.row)) + int(to.rowOff or 0) // _EMU_PER_PX - y
    elif ext is not None:
        w = int(ext.width or 0) // _EMU_PER_PX
        h = int(ext.height or 0) // _EMU_PER_PX
    if w > 60 and h > 60:
        chart.resize(w, h)


def anchor_cell(ch):
    frm = getattr(getattr(ch, "anchor", None), "_from", None)
    return (int(frm.col), int(frm.row)) if frm is not None else None


def read_charts(sheet, ws, sheet_by_title, skip=()) -> None:
    """Rebuild *ws*'s native charts on *sheet* (those whose top-left
    cell is in *skip* were written by kSheet and come from its layer)."""
    from .core.xlsx import _parse_ref, _series_ref, _series_title
    from .graph import EmbeddedChart
    from .sheet import col_index_to_letter
    if not hasattr(sheet, "_charts"):
        sheet._charts = []
    for ch in list(getattr(ws, "_charts", []) or []):
        if anchor_cell(ch) in skip:
            continue
        first = None
        for ser in (getattr(ch, "series", []) or []):
            try:
                kind = _kind(ch, ser)
                yp = _parse_ref(_series_ref(getattr(ser, "yVal", None))
                                or _series_ref(getattr(ser, "val", None)))
                if not yp:
                    continue
                ytitle, ycol, yr0, yr1 = yp
                if ytitle and ytitle not in sheet_by_title:
                    continue          # e.g. kSheet's hidden data sheet
                data_sheet = sheet_by_title.get(ytitle) or sheet
                y = data_sheet.numeric_column(ycol)[yr0:yr1 + 1]
                xp = _parse_ref(_series_ref(getattr(ser, "xVal", None))
                                or _series_ref(getattr(ser, "cat", None)))
                xcol = None
                if xp and (xp[0] is None or xp[0] in sheet_by_title) and (
                        sheet_by_title.get(xp[0]) or sheet) is data_sheet:
                    xcol = xp[1]
                    x = data_sheet.numeric_column(xcol)[xp[2]:xp[3] + 1]
                    if np.isnan(x).all():
                        x, xcol = np.arange(1, len(y) + 1, dtype=float), None
                else:
                    x = np.arange(1, len(y) + 1, dtype=float)
                n = min(len(x), len(y))
                x, y = x[:n], y[:n]
                keep = ~(np.isnan(x) | np.isnan(y))
                x, y = x[keep], y[keep]
                if not len(y):
                    continue
                label = _series_title(ser) or col_index_to_letter(ycol)
                if first is None:
                    first = EmbeddedChart(
                        x, y, label, kind, data_sheet,
                        sheet.table.viewport(), x_col=xcol, y_col=ycol,
                        row_start=yr0, row_end=yr1)
                    _place(first, sheet, ch)
                    sheet._charts.append(first)
                    data_sheet.data_changed.connect(first._on_data_changed)
                else:
                    first.add_series(x, y, label, kind, x_col=xcol,
                                     y_col=ycol, row_start=yr0,
                                     row_end=yr1)
            except Exception:
                import traceback
                traceback.print_exc()
        if first is not None:
            try:
                ax = first._ax
                t = _rich_text(getattr(ch, "title", None))
                if t:
                    ax.set_title(t)
                for axis, setter in (("x_axis", ax.set_xlabel),
                                     ("y_axis", ax.set_ylabel)):
                    lab = _rich_text(getattr(getattr(ch, axis, None),
                                             "title", None))
                    if lab:
                        setter(lab)
                first._canvas.draw_idle()
            except Exception:
                pass
