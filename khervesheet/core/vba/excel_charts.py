"""Charts for macros: ChartObjects, Chart, SeriesCollection, Axes, and
the Shapes that hold charts.

A chart is its spec (``core.charts``), kept by the host with a "name";
every property changes the spec and tells the host, which redraws.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os

from ..refs import quote_sheet_name
from .objects import VbaObject
from .range_more import ItemList
from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaError,
                     default_value, to_bool, to_double, to_long, to_str)

#: XlChartType → kSheet's chart type.
TYPES = {
    4: "Line", 63: "Line", 64: "Line", 65: "Line+Symbol",
    66: "Line+Symbol", 67: "Line+Symbol", -4101: "Line",
    51: "Bar", 52: "Bar", 53: "Bar", 54: "Bar", 55: "Bar", 56: "Bar",
    -4100: "Bar", 57: "Horizontal Bar", 58: "Horizontal Bar",
    59: "Horizontal Bar", 60: "Horizontal Bar", 61: "Horizontal Bar",
    62: "Horizontal Bar", 5: "Pie", 69: "Pie", 68: "Pie", 71: "Pie",
    -4102: "3D Pie", 70: "3D Pie", -4120: "Doughnut", 80: "Doughnut",
    -4169: "Scatter", 74: "Line+Symbol", 75: "Line", 72: "Smooth Line",
    73: "Smooth Line", 1: "Area", 76: "Stacked Area", 77: "Stacked Area",
    -4098: "Area", 78: "Stacked Area", 15: "Bubble", 87: "Bubble",
    118: "Histogram", 119: "Waterfall", 121: "Box", 122: "Pareto"}
_BACK = {"Line": 4, "Line+Symbol": 65, "Bar": 51, "Horizontal Bar": 57,
         "Pie": 5, "3D Pie": -4102, "Doughnut": -4120, "Scatter": -4169,
         "Smooth Line": 73, "Area": 1, "Stacked Area": 76, "Bubble": 15,
         "Histogram": 118, "Waterfall": 119, "Box": 121, "Pareto": 122}
_XY = {-4169, 72, 73, 74, 75, 15, 87}
_TREND = {-4132: "Linear", -4133: "Logarithmic", 5: "Exponential",
          3: "Polynomial", 4: "Power", 6: "Moving Average"}
_PX = 4.0 / 3.0                                         # points → pixels


def _loose(kind):
    from .excel import _Loose
    return _Loose(kind)


class ChartObjects(ItemList):
    def __init__(self, app, sheet):
        self.app, self.sheet = app, sheet

    def items(self):
        return [ChartObject(self.app, self.sheet, s)
                for s in self.app.host.charts(self.sheet)]

    def m_add(self, left=MISSING, top=MISSING, width=MISSING,
              height=MISSING):
        return new_chart(self.app, self.sheet, 51, left, top, width, height)

    def m_delete(self):
        for c in self.items():
            c.m_delete()
        return True

    def m_select(self, *a):
        return True


def new_chart(app, sheet, xltype, left=MISSING, top=MISSING, width=MISSING,
              height=MISSING):
    host = app.host
    taken = {s.get("name") for s in host.charts(sheet)}
    n = 1
    while f"Chart {n}" in taken:
        n += 1
    kind = to_long(xltype) if xltype is not MISSING else 51
    if kind not in TYPES:
        kind = 51
    spec = {"name": f"Chart {n}", "type": TYPES[kind],
            "row": 1, "col": 1, "dx": 0, "dy": 0, "width": 480,
            "height": 288, "title": "", "xLabel": "", "yLabel": "",
            "x": None, "series": [], "legend": True, "grid": kind not in (
                5, -4120, -4102), "logX": False, "logY": False,
            "trendlines": [], "xltype": kind}
    obj = ChartObject(app, sheet, spec)
    for v, put in ((width, "width"), (height, "height")):
        if v is not MISSING:
            spec[put] = max(int(to_double(v) * _PX), 40)
    if left is not MISSING or top is not MISSING:
        obj.place(0.0 if left is MISSING else to_double(left),
                  0.0 if top is MISSING else to_double(top))
    host.add_chart(sheet, spec)
    return obj


class ChartObject(VbaObject):
    IGNORED_SETS = frozenset({"placement", "roundedcorners", "shadow",
                              "visible", "printobject", "locked",
                              "lockaspectratio", "onaction"})

    def __init__(self, app, sheet, spec):
        self.app, self.sheet, self.spec = app, sheet, spec

    def same_as(self, other):
        return isinstance(other, ChartObject) and other.spec is self.spec

    def changed(self):
        self.app.host.chart_changed(self.sheet, self.spec)

    def p_name(self):
        return self.spec.get("name", "")

    def s_name(self, v):
        self.spec["name"] = to_str(v)
        self.changed()

    def p_index(self):
        for i, s in enumerate(self.app.host.charts(self.sheet)):
            if s is self.spec:
                return i + 1
        raise VbaError(424)

    p_zorderposition = p_index

    def p_chart(self):
        return Chart(self)

    def p_parent(self):
        return self.app.sheet_object(self.sheet)

    def m_delete(self):
        self.app.host.remove_chart(self.sheet, self.spec)
        if self.app.active_chart is not None and \
                self.app.active_chart.obj.spec is self.spec:
            self.app.active_chart = None
        return True

    def m_activate(self):
        self.app.active_chart = Chart(self)
        return True

    def m_select(self, replace=MISSING):
        return self.m_activate()

    def m_copy(self, *a):
        raise VbaError(1004, "Copying a chart to the clipboard is not "
                             "supported in kSheet macros")

    m_copypicture = m_cut = m_copy

    def m_bringtofront(self):
        return True

    m_sendtoback = m_bringtofront

    # place and size, in points
    def _cell(self, axis, points):
        host, i, left = self.app.host, 0, points
        while i < 5000:
            w = host.column_width(self.sheet, i) * 5.25 + 3.75 \
                if axis == "cols" else host.row_height(self.sheet, i)
            if left < w:
                break
            left -= w
            i += 1
        return i, int(left * _PX)

    def place(self, left=None, top=None):
        if left is not None:
            self.spec["col"], self.spec["dx"] = self._cell(
                "cols", max(left, 0.0))
        if top is not None:
            self.spec["row"], self.spec["dy"] = self._cell(
                "rows", max(top, 0.0))

    def _corner(self):
        return self.app.sheet_object(self.sheet).p_cells(
            int(self.spec.get("row") or 0) + 1,
            int(self.spec.get("col") or 0) + 1)

    def p_topleftcell(self):
        return self._corner()

    def p_left(self):
        return self._corner().p_left() + (self.spec.get("dx") or 0) / _PX

    def s_left(self, v):
        self.place(left=to_double(v))
        self.changed()

    def p_top(self):
        return self._corner().p_top() + (self.spec.get("dy") or 0) / _PX

    def s_top(self, v):
        self.place(top=to_double(v))
        self.changed()

    def p_width(self):
        return (self.spec.get("width") or 480) / _PX

    def s_width(self, v):
        self.spec["width"] = max(int(to_double(v) * _PX), 40)
        self.changed()

    def p_height(self):
        return (self.spec.get("height") or 300) / _PX

    def s_height(self, v):
        self.spec["height"] = max(int(to_double(v) * _PX), 40)
        self.changed()

    # as a Shape
    def p_haschart(self):
        return True

    def p_type(self):
        return 3                                        # msoChart

    def m_incrementleft(self, by):
        self.s_left(self.p_left() + to_double(by))

    def m_incrementtop(self, by):
        self.s_top(self.p_top() + to_double(by))

    def m_scalewidth(self, factor, *a):
        self.s_width(self.p_width() * to_double(factor))

    def m_scaleheight(self, factor, *a):
        self.s_height(self.p_height() * to_double(factor))

    def p_border(self):
        return _loose("Border")

    p_interior = p_line = p_fill = p_format = p_shaperange = p_border


class Shapes(ItemList):
    """A sheet's shapes, as far as macros reach them: its charts."""

    def __init__(self, app, sheet):
        self.app, self.sheet = app, sheet

    def items(self):
        return [_as_shape(c) for c in
                ChartObjects(self.app, self.sheet).items()]

    def m_addchart2(self, style=MISSING, xlcharttype=MISSING, left=MISSING,
                    top=MISSING, width=MISSING, height=MISSING,
                    newlayout=MISSING):
        c = new_chart(self.app, self.sheet, xlcharttype, left, top, width,
                      height)
        sel = self.app.p_selection()
        if sel.p_count() > 1 or sel._filled(*sel.box[:2]):
            src = sel if sel.p_count() > 1 else sel.p_currentregion()
            if src.p_count() > 1:            # Excel plots the selection
                Chart(c).m_setsourcedata(src)
        c.m_activate()
        return _as_shape(c)

    def m_addchart(self, xlcharttype=MISSING, left=MISSING, top=MISSING,
                   width=MISSING, height=MISSING, newlayout=MISSING):
        return self.m_addchart2(MISSING, xlcharttype, left, top, width,
                                height)

    def m_range(self, *a):
        return _loose("ShapeRange")

    def m_selectall(self):
        return True

    def _no(self, *a, **kw):
        raise VbaError(1004, "Drawing shapes and pictures from a macro is "
                             "not supported in kSheet; charts are")

    m_addshape = m_addtextbox = m_addline = m_addpicture = m_addlabel = \
        m_addconnector = m_addformcontrol = m_addtexteffect = \
        m_addoleobject = m_addcurve = m_buildfreeform = m_addpicture2 = _no


def _as_shape(c):
    c.type_name = lambda: "Shape"
    return c


# ── the chart ────────────────────────────────────────────────────────
class Chart(VbaObject):
    IGNORED_SETS = frozenset({
        "chartstyle", "hasdatatable", "displayblanksas",
        "plotvisibleonly", "showdatalabelsovermaximum", "autoscaling",
        "chartcolor", "gapdepth", "rightangleaxes", "rotation",
        "elevation", "perspective", "hasaxis", "showallfieldbuttons",
        "protectformatting", "protectselection", "visible", "tab"})

    def __init__(self, obj):
        self.obj = obj

    @property
    def spec(self):
        return self.obj.spec

    @property
    def app(self):
        return self.obj.app

    def same_as(self, other):
        return isinstance(other, Chart) and other.spec is self.spec

    def put(self, **props):
        self.spec.update(props)
        self.obj.changed()

    def p_parent(self):
        return self.obj

    def p_name(self):
        return f"{self.obj.sheet} {self.obj.p_name()}"

    def s_name(self, v):
        self.obj.s_name(v)

    def p_charttype(self):
        return self.spec.get("xltype") or _BACK.get(self.spec["type"], 51)

    def s_charttype(self, v):
        n = to_long(v)
        if n not in TYPES:
            raise VbaError(1004, "This chart type is not supported in "
                                 "kSheet")
        self.put(type=TYPES[n], xltype=n)

    def m_chartwizard(self, source=MISSING, gallery=MISSING, format=MISSING,
                      plotby=MISSING, categorylabels=MISSING,
                      serieslabels=MISSING, haslegend=MISSING,
                      title=MISSING, categorytitle=MISSING,
                      valuetitle=MISSING, extratitle=MISSING):
        if gallery is not MISSING:
            self.s_charttype(gallery)
        if source is not MISSING:
            self.m_setsourcedata(source, plotby)
        if haslegend is not MISSING:
            self.s_haslegend(haslegend)
        for v, key in ((title, "title"), (categorytitle, "xLabel"),
                       (valuetitle, "yLabel")):
            if v is not MISSING:
                self.put(**{key: to_str(v)})
        return True

    # data
    def m_setsourcedata(self, source, plotby=MISSING):
        rng = source
        r1, c1, r2, c2 = rng.clipped()
        host, sheet = rng.host, rng.sheet
        by_rows = to_long(plotby) == 1 if plotby is not MISSING else \
            (c2 - c1) > (r2 - r1)

        def text(r, c):
            v = host.value(sheet, r, c)
            return isinstance(v, str) and v != ""

        def empty(r, c):
            return host.source(sheet, r, c) in (None, "")
        heads = r2 > r1 and (any(text(r1, c) for c in range(
            c1 + (c2 > c1), c2 + 1)))
        side = c2 > c1 and (any(text(r, c1) for r in range(
            r1 + (r2 > r1), r2 + 1)))
        corner = r2 > r1 and c2 > c1 and empty(r1, c1)
        heads, side = heads or corner, side or corner
        xy = self.p_charttype() in _XY
        if xy and not side and (r2 > r1 if by_rows else c2 > c1):
            if by_rows:
                heads = True
            else:
                side = True
        top, left = r1 + heads, c1 + side
        series = []
        if by_rows:
            x = self._ref(rng, r1, left, r1, c2) if heads else None
            for r in range(top, r2 + 1):
                series.append(self._series(
                    self._ref(rng, r, left, r, c2),
                    self._ref(rng, r, c1, r, c1) if side else None))
        else:
            x = self._ref(rng, top, c1, r2, c1) if side else None
            for c in range(left, c2 + 1):
                series.append(self._series(
                    self._ref(rng, top, c, r2, c),
                    self._ref(rng, r1, c, r1, c) if heads else None))
        self.put(x=x, series=series, legend=len(series) > 1 or
                 self.spec["type"] in ("Pie", "Doughnut", "3D Pie"))
        if len(series) == 1 and not self.spec.get("title") and \
                series[0].get("name"):
            self.put(title=series[0]["name"])
        return True

    def _ref(self, rng, *box):
        from .excel_range import address_of
        ref = address_of(*box, row_abs=False, col_abs=False)
        return ref if rng.sheet == self.obj.sheet else \
            f"{quote_sheet_name(rng.sheet)}!{ref}"

    def _series(self, ref, name_ref=None):
        name = None
        if name_ref:
            name = self.app.make_range(self.obj.sheet, name_ref).p_text()
        return {"ref": ref, "name": name or None, "color": None}

    def m_seriescollection(self, index=MISSING):
        s = SeriesCollection(self)
        return s if index is MISSING else s.m_item(index)

    m_fullseriescollection = m_seriescollection

    # titles, legend, axes
    def p_hastitle(self):
        return bool(self.spec.get("title"))

    def s_hastitle(self, v):
        if not to_bool(v):
            self.put(title="")
        elif not self.spec.get("title"):
            self.put(title="Chart Title")

    def p_charttitle(self):
        return ChartText(self, "title")

    def p_haslegend(self):
        return bool(self.spec.get("legend"))

    def s_haslegend(self, v):
        self.put(legend=to_bool(v))

    def p_legend(self):
        return _Legend(self)

    def m_axes(self, type=MISSING, axisgroup=MISSING):
        if type is MISSING:
            return _Axes(self)
        return Axis(self, to_long(type))

    def m_hasaxis(self, *a):
        return True

    def m_setelement(self, element):
        n = to_long(element)
        if n in (1, 2):
            self.s_hastitle(True)
        elif n == 0:
            self.s_hastitle(False)
        elif n == 100:
            self.s_haslegend(False)
        elif 101 <= n <= 109:
            self.s_haslegend(True)
        elif n in (301, 300):
            self.m_axes(1).s_hastitle(n == 301)
        elif 306 <= n <= 309:
            self.m_axes(2).s_hastitle(n != 306)
        elif n in (328, 330, 332, 334):
            self.put(grid=n in (330, 334))
        return True

    def p_chartarea(self):
        return _loose("ChartArea")

    p_plotarea = p_walls = p_floor = p_chartgroups = p_backwall = \
        p_pagesetup = p_chartarea

    def m_chartgroups(self, *a):
        return _loose("ChartGroup")

    def m_applylayout(self, *a):
        return True

    m_applycharttemplate = m_clear_to_match_style = m_cleartomatchstyle = \
        m_refresh = m_applydatalabels = m_protect = m_unprotect = \
        m_deselect = m_applycustomtype = m_applylayout

    def m_location(self, where, name=MISSING):
        """Move the chart onto worksheet *name*."""
        if to_long(where) == 2 and name is not MISSING:
            ws = self.app.p_worksheets(to_str(name))
            if ws.name != self.obj.sheet:
                host, old = self.app.host, self.obj.sheet
                host.remove_chart(old, self.spec)
                q = quote_sheet_name(old)

                def away(ref):
                    return ref if not ref or "!" in ref else f"{q}!{ref}"
                self.spec["x"] = away(self.spec.get("x"))
                for s in self.spec["series"]:
                    s["ref"] = away(s["ref"])
                self.obj.sheet = ws.name
                host.add_chart(ws.name, self.spec)
        self.app.active_chart = self
        return self

    def m_export(self, filename, filtername=MISSING, interactive=MISSING):
        path = self.app.path(filename)
        fmt = os.path.splitext(path)[1].lstrip(".").lower() or "png"
        if fmt not in ("png", "jpg", "jpeg", "svg", "pdf"):
            fmt = "png"
        try:
            self.app.host.export_chart(self.obj.sheet, self.spec, path, fmt)
        except OSError:
            raise VbaError(76)
        return True

    def m_exportasfixedformat(self, type, filename=MISSING, *a, **kw):
        return self.m_export(filename)

    def m_delete(self):
        return self.obj.m_delete()

    def m_activate(self):
        return self.obj.m_activate()

    m_select = m_activate

    def m_copy(self, *a):
        return self.obj.m_copy()

    m_copypicture = m_copy

    def m_printout(self, *a, **kw):
        return True


class ChartText(VbaObject):
    """A title: the chart's, or an axis's."""

    IGNORED_SETS = frozenset({"position", "left", "top", "orientation",
                              "horizontalalignment", "verticalalignment",
                              "includeinlayout", "autoscalefont"})

    def __init__(self, chart, key):
        self.chart, self.key = chart, key

    def p_text(self):
        return self.chart.spec.get(self.key) or ""

    def s_text(self, v):
        self.chart.put(**{self.key: to_str(v)})

    p_caption = p_formula = p_text
    s_caption = s_formula = s_text

    def default_get(self, args=()):
        return self.p_text()

    def p_characters(self, *a):
        return self

    def p_font(self):
        return _loose("Font")

    p_format = p_border = p_interior = p_fill = p_font

    def m_delete(self):
        self.chart.put(**{self.key: ""})
        return True

    def m_select(self, *a):
        return True


class _Legend(VbaObject):
    IGNORED_SETS = frozenset({"position", "left", "top", "width", "height",
                              "includeinlayout"})

    def __init__(self, chart):
        self.chart = chart

    def p_position(self):
        return -4152

    def p_font(self):
        return _loose("Font")

    p_format = p_border = p_interior = p_fill = p_legendentries = p_font

    def m_legendentries(self, *a):
        return _loose("LegendEntry")

    def m_delete(self):
        self.chart.s_haslegend(False)
        return True

    def m_select(self, *a):
        return True


class _Axes(ItemList):
    def __init__(self, chart):
        self.chart = chart

    def items(self):
        return [Axis(self.chart, 1), Axis(self.chart, 2)]

    def m_item(self, type, axisgroup=MISSING):
        return Axis(self.chart, to_long(type))


class Axis(VbaObject):
    IGNORED_SETS = frozenset({
        "majorunit", "minorunit", "majorunitisauto", "minorunitisauto",
        "hasminorgridlines", "ticklabelposition", "majortickmark",
        "minortickmark", "crosses", "crossesat", "reverseplotorder",
        "categorytype", "ticklabelspacing", "tickmarkspacing",
        "displayunit", "hasdisplayunitlabel", "axisbetweencategories",
        "basunit", "baseunit", "majorunitscale", "minorunitscale",
        "logbase"})

    def __init__(self, chart, kind):
        self.chart = chart
        self.kind = kind
        self.x = kind == 1

    def p_type(self):
        return self.kind

    @property
    def _label(self):
        return "xLabel" if self.x else "yLabel"

    def p_hastitle(self):
        return bool(self.chart.spec.get(self._label))

    def s_hastitle(self, v):
        if not to_bool(v):
            self.chart.put(**{self._label: ""})
        elif not self.p_hastitle():
            self.chart.put(**{self._label: "Axis Title"})

    def p_axistitle(self):
        return ChartText(self.chart, self._label)

    def p_scaletype(self):
        return -4133 if self.chart.spec.get(
            "logX" if self.x else "logY") else -4132

    def s_scaletype(self, v):
        self.chart.put(**{"logX" if self.x else "logY":
                          to_long(v) == -4133})

    def _limit(self, end):
        return ("x" if self.x else "y") + end

    def p_minimumscale(self):
        return self.chart.spec.get(self._limit("Min")) or 0.0

    def s_minimumscale(self, v):
        self.chart.put(**{self._limit("Min"): to_double(v)})

    def p_maximumscale(self):
        return self.chart.spec.get(self._limit("Max")) or 0.0

    def s_maximumscale(self, v):
        self.chart.put(**{self._limit("Max"): to_double(v)})

    def p_minimumscaleisauto(self):
        return self.chart.spec.get(self._limit("Min")) is None

    def s_minimumscaleisauto(self, v):
        if to_bool(v):
            self.chart.put(**{self._limit("Min"): None})

    def p_maximumscaleisauto(self):
        return self.chart.spec.get(self._limit("Max")) is None

    def s_maximumscaleisauto(self, v):
        if to_bool(v):
            self.chart.put(**{self._limit("Max"): None})

    def p_hasmajorgridlines(self):
        return bool(self.chart.spec.get("grid"))

    def s_hasmajorgridlines(self, v):
        if not self.x:                   # one grid setting: the values'
            self.chart.put(grid=to_bool(v))

    def p_categorynames(self):
        x = self.chart.spec.get("x")
        return self.chart.app.make_range(self.chart.obj.sheet,
                                         x).p_value() if x else EMPTY

    def s_categorynames(self, v):
        self.chart.put(x=_as_ref(self.chart, v))

    def p_ticklabels(self):
        return _loose("TickLabels")

    p_majorgridlines = p_minorgridlines = p_format = p_border = \
        p_displayunitlabel = p_ticklabels

    def m_delete(self):
        return True

    def m_select(self, *a):
        return True


# ── series ───────────────────────────────────────────────────────────
def _as_ref(chart, v):
    """Values given as a Range, "=Sheet1!$A$1:$A$9" or R1C1 text."""
    from .excel_range import Range, parse_address
    if isinstance(v, Range):
        return chart._ref(v, *v.clipped())
    if isinstance(v, str):
        text = v.lstrip("=").strip()
        if parse_address(text) is None:
            from .r1c1 import r1c1_to_a1
            text = r1c1_to_a1("=" + text, 0, 0)[1:]
        got = chart.app.make_range(chart.obj.sheet, text)
        return chart._ref(got, *got.clipped())
    if isinstance(v, VbaArray):
        raise VbaError(1004, "A chart series must read cells in kSheet; "
                             "write the array to a range first")
    raise VbaError(13)


class SeriesCollection(ItemList):
    def __init__(self, chart):
        self.chart = chart

    def items(self):
        return [Series(self.chart, s) for s in self.chart.spec["series"]]

    def m_newseries(self):
        s = {"ref": None, "name": None, "color": None}
        self.chart.spec["series"].append(s)
        return Series(self.chart, s)

    def m_add(self, source, rowcol=2, serieslabels=MISSING,
              categorylabels=MISSING, replace=MISSING):
        n = len(self.chart.spec["series"])
        r1, c1, r2, c2 = source.clipped()
        labels = serieslabels is not MISSING and to_bool(serieslabels)
        rows = rowcol is not MISSING and to_long(rowcol) == 1
        for i in (range(r1, r2 + 1) if rows else range(c1, c2 + 1)):
            box = (i, c1 + labels, i, c2) if rows else \
                (r1 + labels, i, r2, i)
            head = (i, c1, i, c1) if rows else (r1, i, r1, i)
            self.chart.spec["series"].append(self.chart._series(
                self.chart._ref(source, *box),
                self.chart._ref(source, *head) if labels else None))
        self.chart.obj.changed()
        return self.items()[n]

    m_extend = m_add


class Series(VbaObject):
    IGNORED_SETS = frozenset({
        "markerstyle", "markersize", "axisgroup", "smooth", "hasdatalabels",
        "markerbackgroundcolor", "markerforegroundcolor", "plotorder",
        "markerbackgroundcolorindex", "markerforegroundcolorindex",
        "explosion", "invertifnegative", "haserrorbars", "hasleaderlines",
        "bubblesizes", "shadow", "isfiltered", "barshape"})

    def __init__(self, chart, s):
        self.chart, self.s = chart, s

    def same_as(self, other):
        return isinstance(other, Series) and other.s is self.s

    def _put(self, **props):
        self.s.update(props)
        self.chart.obj.changed()

    def p_name(self):
        if self.s.get("name"):
            return self.s["name"]
        i = [k for k, s in enumerate(self.chart.spec["series"])
             if s is self.s]
        return f"Series{i[0] + 1 if i else 1}"

    def s_name(self, v):
        v = default_value(v)
        text = to_str(v)
        if text.startswith("="):
            from .excel_range import Range
            got = self.chart.app.evaluate(text[1:], self.chart.obj.sheet)
            text = got.p_text() if isinstance(got, Range) else to_str(got)
        self._put(name=text or None)

    def _values(self, ref):
        if not ref:
            return EMPTY
        rng = self.chart.app.make_range(self.chart.obj.sheet, ref)
        return VbaArray.from_list([rng._read(r, c)
                                   for r, c in rng.cells_iter()], 1)

    def p_values(self):
        return self._values(self.s.get("ref"))

    def s_values(self, v):
        self._put(ref=_as_ref(self.chart, v))

    def p_xvalues(self):
        return self._values(self.chart.spec.get("x"))

    def s_xvalues(self, v):
        self.chart.put(x=_as_ref(self.chart, v))

    def p_formula(self):
        def full(ref):
            if not ref:
                return ""
            rng = self.chart.app.make_range(self.chart.obj.sheet, ref)
            return rng.refers_to()[1:]
        i = [k for k, s in enumerate(self.chart.spec["series"])
             if s is self.s][0]
        name = f'"{self.s["name"]}"' if self.s.get("name") else ""
        return (f"=SERIES({name},{full(self.chart.spec.get('x'))},"
                f"{full(self.s.get('ref'))},{i + 1})")

    def p_charttype(self):
        return self.chart.p_charttype()

    def s_charttype(self, v):
        # one type per chart in the shared spec: the first series decides
        if self.chart.spec["series"] and \
                self.chart.spec["series"][0] is self.s:
            self.chart.s_charttype(v)

    def p_format(self):
        return _SeriesColor(self)

    p_interior = p_border = p_format

    def m_trendlines(self, index=MISSING):
        t = Trendlines(self)
        return t if index is MISSING else t.m_item(index)

    def m_points(self, index=MISSING):
        return _loose("Point")

    def p_datalabels(self, *a):
        return _loose("DataLabels")

    m_datalabels = p_errorbars = p_leaderlines = p_datalabels

    def m_applydatalabels(self, *a, **kw):
        return True

    m_errorbar = m_select = m_applydatalabels

    def m_delete(self):
        lst = self.chart.spec["series"]
        lst[:] = [s for s in lst if s is not self.s]
        self.chart.obj.changed()
        return True


class _SeriesColor(VbaObject):
    """Format.Line.ForeColor.RGB, Interior.Color, Border.Color: a series
    has one colour."""

    IGNORED_SETS = frozenset({
        "visible", "weight", "transparency", "linestyle", "dashstyle",
        "pattern", "style", "objectthemecolor", "tintandshade",
        "brightness", "schemecolor"})

    def __init__(self, series):
        self.series = series

    def p_line(self):
        return self

    p_fill = p_forecolor = p_line

    def p_backcolor(self):
        return _loose("ColorFormat")

    def p_rgb(self):
        from .excel_range import hex_to_color
        return hex_to_color(self.series.s.get("color"), 0)

    def s_rgb(self, v):
        from .excel_range import color_to_hex
        self.series._put(color=color_to_hex(v))

    p_color = p_rgb
    s_color = s_rgb

    def s_colorindex(self, v):
        from .excel_range import PALETTE
        i = to_long(v)
        if 1 <= i <= 56:
            self.series._put(color="#" + PALETTE[i - 1])

    def m_solid(self):
        return True


class Trendlines(ItemList):
    def __init__(self, series):
        self.series = series

    def _index(self):
        lst = self.series.chart.spec["series"]
        return next(i for i, s in enumerate(lst) if s is self.series.s)

    def items(self):
        i = self._index()
        return [Trendline(self.series.chart, t) for t in
                self.series.chart.spec["trendlines"] if t["series"] == i]

    def m_add(self, type=-4132, order=MISSING, period=MISSING,
              forward=MISSING, backward=MISSING, intercept=MISSING,
              displayequation=MISSING, displayrsquared=MISSING,
              name=MISSING):
        kind = -4132 if type is MISSING else to_long(type)
        t = {"series": self._index(), "model": _TREND.get(kind, "Linear"),
             "polyOrder": 2 if order is MISSING else to_long(order),
             "maPeriod": 2 if period is MISSING else to_long(period),
             "color": "#d62728",
             "showEquation": displayequation is not MISSING
             and to_bool(displayequation),
             "showR2": displayrsquared is not MISSING
             and to_bool(displayrsquared),
             "forward": 0 if forward is MISSING else to_double(forward),
             "backward": 0 if backward is MISSING else to_double(backward)}
        chart = self.series.chart
        chart.spec["trendlines"].append(t)
        chart.obj.changed()
        return Trendline(chart, t)


class Trendline(VbaObject):
    IGNORED_SETS = frozenset({"name", "nameisauto", "intercept",
                              "interceptisauto"})

    def __init__(self, chart, t):
        self.chart, self.t = chart, t

    def _put(self, **props):
        self.t.update(props)
        self.chart.obj.changed()

    def p_displayequation(self):
        return self.t["showEquation"]

    def s_displayequation(self, v):
        self._put(showEquation=to_bool(v))

    def p_displayrsquared(self):
        return self.t["showR2"]

    def s_displayrsquared(self, v):
        self._put(showR2=to_bool(v))

    def s_order(self, v):
        self._put(polyOrder=to_long(v))

    def s_period(self, v):
        self._put(maPeriod=to_long(v))

    def s_type(self, v):
        self._put(model=_TREND.get(to_long(v), "Linear"))

    def s_forward(self, v):
        self._put(forward=to_double(v))

    def p_format(self):
        return _loose("Format")

    p_border = p_format

    def p_datalabel(self):
        fit = self._fit()
        lab = _loose("DataLabel")
        lab.values["text"] = lab.values["caption"] = fit
        return lab

    def _fit(self):
        import numpy as np
        from ..charts import series_xy
        from ..fitting import fit_series
        spec, sheet = self.chart.spec, self.chart.obj.sheet
        host = self.chart.app.host
        y = host.read_ref(sheet, spec["series"][self.t["series"]]["ref"])
        x = host.read_ref(sheet, spec["x"]) if spec.get("x") else None
        xs, ys, _lab = series_xy(x, y)
        fit = fit_series(np.asarray(xs, float), np.asarray(ys, float),
                         self.t["model"], poly_order=self.t["polyOrder"],
                         ma_period=self.t["maPeriod"])
        return fit.get("equation", "")

    def m_delete(self):
        lst = self.chart.spec["trendlines"]
        lst[:] = [t for t in lst if t is not self.t]
        self.chart.obj.changed()
        return True


__all__ = ["ChartObjects", "ChartObject", "Chart", "Shapes", "new_chart",
           "NOTHING"]
