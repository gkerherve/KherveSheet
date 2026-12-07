"""The rest of the chart's properties on the Chart Design and Format tabs:
what the Axis, Series, Legend and General Properties dialogs can set,
one click away.

* Axes (choose X or Y): scale, limits, reverse order, tick direction,
  minor ticks, mirror ticks on the far side, number format and decimals,
  tick label size and angle, axis line width.
* Gridlines: major and minor, line style, colour, opacity, width.
* Legend: position, columns, frame, shadow, rounded corners, font size,
  background opacity, legend title.
* Series (choose one, or all): colour, line style, width, marker, marker
  size and fill, fill under the curve, fill opacity, show / hide.
* Text: chart title size and bold, axis title size, font family.
* Chart: plot / chart transparency, hand-drawn sketch look, tight
  layout, margins.

Every change goes through ``chart_ribbon.edit`` (one undo step) and is
kept where the chart already saves it: ``_axis_props`` (as the Axis
dialog does), ``_legend_props`` (as the Legend dialog), the series'
own style, or the tabs' ``_look`` record.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import copy

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QColorDialog, QComboBox, QInputDialog, QMenu,
)

from . import icons
from .chart_ribbon import PALETTES, edit, look, selected_chart

LINE_STYLES = [("Solid", "-"), ("Dashed", "--"), ("Dotted", ":"),
               ("Dash-dot", "-."), ("No line", "None")]
MARKERS = [("None", "None"), ("Circle", "o"), ("Square", "s"),
           ("Triangle up", "^"), ("Triangle down", "v"),
           ("Diamond", "D"), ("Pentagon", "p"), ("Hexagon", "h"),
           ("Star", "*"), ("Plus", "+"), ("Cross", "x"), ("Point", ".")]
WIDTHS = [0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0]
SIZES = [2, 3, 4, 5, 6, 8, 10, 12, 16]
FONT_SIZES = [6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28]
ALPHAS = [("100% (solid)", 1.0), ("90%", 0.9), ("75%", 0.75),
          ("50%", 0.5), ("25%", 0.25), ("10%", 0.1), ("0% (clear)", 0.0)]
LEGEND_LOCS = [("Best fit", "best"), ("Upper right", "upper right"),
               ("Upper left", "upper left"),
               ("Lower left", "lower left"),
               ("Lower right", "lower right"), ("Right", "right"),
               ("Center left", "center left"),
               ("Center right", "center right"),
               ("Lower center", "lower center"),
               ("Upper center", "upper center"), ("Center", "center")]
# Indices into axis_dialog's own lists (its state stores indices).
TICK_FORMATS = ["Auto", "Decimal", "Scientific (1.23e+05)",
                "Scientific (×10ⁿ)", "Engineering", "Percentage", "Plain"]
TICK_DIRS = ["Out", "In", "In & Out"]
FONTS = ["Default", "Arial", "Helvetica", "Times New Roman",
         "Courier New", "DejaVu Sans", "serif", "sans-serif", "monospace"]


# Hover help for the buttons here, keyed "Chart <group> <label>" so a
# plain "Line" or "Font" never picks up the Home tab's help.
_HELP = {
    "Axes Scale": ("Axis Scale", "Linear, logarithmic, symmetric-log or "
                   "logit scale for the axis chosen in the box above."),
    "Axes Limits…": ("Axis Limits", "Type the minimum and maximum of the "
                     "axis, or leave a box empty for automatic."),
    "Axes Reverse": ("Reverse Axis", "Runs the axis the other way, high "
                     "to low (binding energy in XPS)."),
    "Axes Ticks": ("Tick Marks", "Direction, length and count of the "
                   "major and minor ticks, and ticks on the far side."),
    "Axes Numbers": ("Tick Numbers", "How the axis numbers are written: "
                     "plain, scientific, percent, and how many decimals."),
    "Axes Labels": ("Tick Labels", "Size, angle and colour of the axis "
                    "numbers, or hide them."),
    "Axes Line": ("Axis Line", "Width and colour of the axis line, and "
                  "whether the far side is drawn too."),
    "Gridlines Major": ("Major Gridlines", "Lines across the plot at each "
                        "major tick of the chosen axis."),
    "Gridlines Minor": ("Minor Gridlines", "Fainter lines at the minor "
                        "ticks."),
    "Gridlines Style": ("Gridline Style", "Solid, dashed, dotted or "
                        "dash-dot gridlines."),
    "Gridlines Width": ("Gridline Width", "Thickness of the gridlines."),
    "Gridlines Colour": ("Gridline Colour", "Colour of the gridlines."),
    "Gridlines Opacity": ("Gridline Opacity", "How strongly the gridlines "
                          "show, from faint to solid."),
    "Legend Position": ("Legend Position", "Where the legend sits, inside "
                        "or outside the plot, or no legend."),
    "Legend Columns": ("Legend Columns", "Lay the legend entries out in "
                       "one or more columns."),
    "Legend Font": ("Legend Font", "Size, bold, italic and colour of the "
                    "legend text."),
    "Legend Frame": ("Legend Frame", "Box, shadow, rounded corners, "
                     "background, opacity and spacing of the legend."),
    "Legend Title…": ("Legend Title", "A heading above the legend "
                      "entries."),
    "Series Colour": ("Series Colour", "Colour of the series picked in the "
                      "box above, or of all of them."),
    "Series Line": ("Series Line Style", "Solid, dashed, dotted or no "
                    "line between the points."),
    "Series Width": ("Series Line Width", "Thickness of the series line."),
    "Series Marker": ("Series Markers", "Marker shape, size, hollow or "
                      "filled, and its fill and edge colours."),
    "Series Fill": ("Series Fill", "Fill the area under the series down "
                    "to zero, with its colour and opacity."),
    "Series Show/Hide": ("Show or Hide Series", "Hides the series picked "
                         "in the box above without removing it."),
    "Text Title Size": ("Chart Title Size", "Size and weight of the chart "
                        "title."),
    "Text Axis Titles": ("Axis Title Text", "Size, bold and italic of the "
                         "X and Y axis titles."),
    "Text Font": ("Chart Font", "Typeface of every text on the chart."),
    "Chart Area Plot Opacity": ("Plot Area Opacity", "How solid the "
                                "background behind the data is."),
    "Chart Area Chart Opacity": ("Chart Area Opacity", "How solid the "
                                 "background of the whole chart is; "
                                 "transparent for slides."),
    "Chart Area Layout": ("Chart Layout", "Fit the plot snugly to its "
                          "labels, or set the margins yourself."),
    "Chart Area Sketch": ("Sketch Style", "A hand-drawn look, for slides "
                          "and posters. Click again to turn it off."),
}


def _tag(group, rows):
    """Give each button in `rows` its own hover help (see _HELP)."""
    from . import tooltips
    for row in rows:
        for item in row:
            text = getattr(item, "text", lambda: "")()
            key = f"{group} {text}".replace("\n", " ")
            if key in _HELP:
                title, what = _HELP[key]
                tooltips.TIPS.setdefault("Chart " + key, (title, what, ""))
                item.setProperty("tip_key", "Chart " + key)
    return rows


def _ic(name):
    return icons.themed_icon(name, color="#444444")


def _swatch(color) -> QIcon:
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setPen(QPen(QColor("#777777"), 1))
    p.setBrush(QColor(color))
    p.drawRect(1, 1, 13, 13)
    p.end()
    return QIcon(pm)


def _line_icon(ls, width=1.6) -> QIcon:
    pm = QPixmap(40, 12)
    pm.fill(Qt.transparent)
    if ls != "None":
        p = QPainter(pm)
        pen = QPen(QColor("#333333"), width)
        pen.setStyle({"-": Qt.SolidLine, "--": Qt.DashLine,
                      ":": Qt.DotLine, "-.": Qt.DashDotLine}[ls])
        p.setPen(pen)
        p.drawLine(2, 6, 38, 6)
        p.end()
    return QIcon(pm)


# ── axes ────────────────────────────────────────────────────────────

def axis_state(ch, d) -> dict:
    """The Axis dialog's state for direction *d* ("x" / "y")."""
    props = getattr(ch, "_axis_props", None) or {}
    if d in props:
        st = copy.deepcopy(props[d])
        # Things also changed elsewhere (right-click menu, Add Chart
        # Element) are read from the axes so a stale copy cannot undo them.
        ax = ch._ax
        label = ax.get_xlabel() if d == "x" else ax.get_ylabel()
        st["title_text"] = label
        st["title_show"] = bool(label)
        st["scale"] = ax.get_xscale() if d == "x" else ax.get_yscale()
        st["invert"] = bool(ax.xaxis_inverted() if d == "x"
                            else ax.yaxis_inverted())
        return st
    from .axis_dialog import AxisPropertiesDialog
    dlg = AxisPropertiesDialog(ch, "Bottom" if d == "x" else "Left")
    try:
        dlg._switch_dir(d)
        return dlg._capture_widgets()
    finally:
        dlg.deleteLater()


def set_axis(ch, d, **changes) -> None:
    from .axis_dialog import AxisPropertiesDialog
    st = axis_state(ch, d)
    st.update(changes)
    props = dict(getattr(ch, "_axis_props", None) or {})
    props[d] = st
    ch._axis_props = props
    AxisPropertiesDialog._apply_dir_static(ch, d, st)
    if any(k.startswith("grid") for k in changes):
        look(ch).pop("grid", None)     # the axis state owns gridlines now


def recapture_axes(ch) -> None:
    """After a style preset: read the axes back so the saved axis state
    does not undo the preset when the file is reopened."""
    props = getattr(ch, "_axis_props", None) or {}
    for d in [d for d in props if d in ("x", "y")]:
        keep = {k: props[d][k] for k in ("scale", "limit_auto", "limit_min",
                                         "limit_max", "invert", "title_show",
                                         "title_text") if k in props[d]}
        del props[d]
        st = axis_state(ch, d)
        st.update(keep)
        props[d] = st
    ch._axis_props = props


class _Pick:
    """Which axis / series the small buttons act on."""

    def __init__(self, win):
        self.win = win
        self.axis = QComboBox()
        self.axis.addItems(["Horizontal (X)", "Vertical (Y)", "Both axes"])
        self.axis.setFocusPolicy(Qt.NoFocus)
        self.axis.setToolTip("The axis the buttons in this group change")
        self.series = QComboBox()
        self.series.setFocusPolicy(Qt.NoFocus)
        self.series.setMinimumWidth(130)
        self.series.setToolTip("The series the buttons in this group "
                               "change")

    def dirs(self):
        i = self.axis.currentIndex()
        return ["x"] if i == 0 else ["y"] if i == 1 else ["x", "y"]

    def series_indices(self, ch):
        idx = self.series.currentData()
        real = [i for i, s in enumerate(ch._series)
                if not s.get("is_trendline")]
        if idx is None or idx == -1:
            return real
        return [idx] if idx < len(ch._series) else real

    def refresh(self, ch):
        cur = self.series.currentData()
        self.series.blockSignals(True)
        self.series.clear()
        self.series.addItem("All series", -1)
        for i, s in enumerate(ch._series):
            name = s.get("label") or f"Series {i + 1}"
            if s.get("is_trendline"):
                name = f"{name} (trendline)"
            self.series.addItem(name, i)
        j = self.series.findData(cur)
        self.series.setCurrentIndex(j if j >= 0 else 0)
        self.series.blockSignals(False)


def _axes(win, pick, label, **changes):
    edit(win, label, lambda ch: [set_axis(ch, d, **changes)
                                 for d in pick.dirs()])


def _limits(win, pick):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    d = pick.dirs()[0]
    lo, hi = (ch._ax.get_xlim() if d == "x" else ch._ax.get_ylim())
    text, ok = QInputDialog.getText(
        win, "Axis Limits",
        "Minimum, maximum (leave empty for automatic):",
        text=f"{min(lo, hi):.6g}, {max(lo, hi):.6g}")
    if not ok:
        return
    text = text.strip()
    if not text:
        _axes(win, pick, "Axis Limits", limit_auto=True)
        return
    try:
        a, b = (float(v) for v in text.replace(";", ",").split(",")[:2])
    except ValueError:
        win._status_msg("Type two numbers: minimum, maximum", 3000)
        return
    _axes(win, pick, "Axis Limits", limit_auto=False,
          limit_min=min(a, b), limit_max=max(a, b))


def _toggle_axis(win, pick, key, label):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    on = not bool(axis_state(ch, pick.dirs()[0]).get(key))
    _axes(win, pick, label, **{key: on})


def _color(win, title, current="#000000"):
    c = QColorDialog.getColor(QColor(current), win, title)
    return c.name() if c.isValid() else None


def axes_group(tab, b, win, pick):
    w = win
    scale = QMenu(w)
    for s in ("linear", "log", "symlog", "logit"):
        scale.addAction({"linear": "Linear", "log": "Logarithmic",
                         "symlog": "Symmetric log",
                         "logit": "Logit (0 to 1)"}[s],
                        lambda s=s: _axes(w, pick, "Axis Scale", scale=s))
    ticks = QMenu(w)
    for i, name in enumerate(TICK_DIRS):
        ticks.addAction(f"Ticks {name}", lambda i=i: _axes(
            w, pick, "Tick Marks", major_dir=i, minor_dir=i))
    ticks.addSeparator()
    ticks.addAction("Show / Hide Major Ticks", lambda: _toggle_axis(
        w, pick, "major_show", "Major Ticks"))
    ticks.addAction("Show / Hide Minor Ticks", lambda: _toggle_axis(
        w, pick, "minor_show", "Minor Ticks"))
    ticks.addAction("Mirror on Far Side (box)", lambda: _toggle_axis(
        w, pick, "sec_tick_show", "Mirror Ticks"))
    count = ticks.addMenu("Number of Major Ticks")
    for n in (0, 3, 4, 5, 6, 8, 10, 12):
        count.addAction("Automatic" if n == 0 else str(n), lambda n=n: _axes(
            w, pick, "Tick Count", major_count=n))
    length = ticks.addMenu("Tick Length")
    for n in (2, 3.5, 5, 7, 10):
        length.addAction(f"{n:g} pt", lambda n=n: _axes(
            w, pick, "Tick Length", major_length=n, minor_length=n / 2))
    fmt = QMenu(w)
    for i, name in enumerate(TICK_FORMATS):
        fmt.addAction(name, lambda i=i: _axes(
            w, pick, "Number Format", tl_format=i))
    dec = fmt.addMenu("Decimal Places")
    for n in range(0, 7):
        dec.addAction(str(n), lambda n=n: _axes(
            w, pick, "Decimal Places", tl_decimals=n,
            tl_format=1))
    labels = QMenu(w)
    size = labels.addMenu("Label Size")
    for n in FONT_SIZES:
        size.addAction(f"{n} pt", lambda n=n: _axes(
            w, pick, "Tick Label Size", tl_size=n))
    rot = labels.addMenu("Label Angle")
    for n in (0, 30, 45, 60, 90):
        rot.addAction(f"{n}°", lambda n=n: _axes(
            w, pick, "Tick Label Angle", tl_rotation=n))
    labels.addAction("Label Colour…", lambda: _axis_color(
        w, pick, "tl_color", "Tick Label Colour"))
    labels.addAction("Show / Hide Labels", lambda: _toggle_axis(
        w, pick, "tl_show", "Tick Labels"))
    line = QMenu(w)
    for wd in WIDTHS[:7]:
        line.addAction(f"{wd:g} pt", lambda wd=wd: _axes(
            w, pick, "Axis Line Width", spine_width=wd,
            major_width=wd, sec_spine_width=wd))
    line.addSeparator()
    line.addAction("Axis Line Colour…", lambda: _axis_color(
        w, pick, "spine_color", "Axis Line Colour"))
    line.addAction("Show / Hide Axis Line", lambda: _toggle_axis(
        w, pick, "spine_show", "Axis Line"))
    line.addAction("Show / Hide Far-Side Line", lambda: _toggle_axis(
        w, pick, "sec_spine_show", "Far-Side Line"))
    tab.add_group("Axes", rows=_tag("Axes", [
        [pick.axis],
        [b.menu_act("Scale", _ic("mdi.math-log"), scale),
         b.act("Limits…", _ic("mdi.arrow-expand-horizontal"),
               lambda: _limits(w, pick)),
         b.act("Reverse", _ic("mdi.swap-horizontal"), lambda: _toggle_axis(
             w, pick, "invert", "Reverse Axis"))],
        [b.menu_act("Ticks", _ic("mdi.ruler"), ticks),
         b.menu_act("Numbers", _ic("mdi.numeric"), fmt),
         b.menu_act("Labels", _ic("mdi.format-size"), labels),
         b.menu_act("Line", _ic("mdi.border-left-variant"), line)]]),
        launcher=lambda: _open(w, "_open_axis_dialog",
                               "Bottom" if pick.dirs()[0] == "x" else "Left"))


def _axis_color(win, pick, key, title):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    c = _color(win, title, axis_state(ch, pick.dirs()[0]).get(key, "#000"))
    if c:
        _axes(win, pick, title, **{key: c})


def _open(win, method, *args):
    from .chart_ribbon import _call
    _call(win, method, *args)


# ── gridlines ───────────────────────────────────────────────────────

def grid_group(tab, b, win, pick):
    w = win
    style = QMenu(w)
    for i, (name, ls) in enumerate(LINE_STYLES[:4]):
        style.addAction(_line_icon(ls), name, lambda i=i: _axes(
            w, pick, "Gridline Style", grid_major_style=i,
            grid_minor_style=i))
    width = QMenu(w)
    for wd in (0.3, 0.5, 0.8, 1.0, 1.5, 2.0):
        width.addAction(f"{wd:g} pt", lambda wd=wd: _axes(
            w, pick, "Gridline Width", grid_major_width=wd,
            grid_minor_width=wd / 2))
    alpha = QMenu(w)
    for name, a in ALPHAS[:-1]:
        alpha.addAction(name, lambda a=a: _axes(
            w, pick, "Gridline Opacity", grid_major_alpha=a,
            grid_minor_alpha=a))
    color = QMenu(w)
    for c in ("#b0b0b0", "#d9d9d9", "#808080", "#000000", "#217346",
              "#4472c4"):
        color.addAction(_swatch(c), c, lambda c=c: _axes(
            w, pick, "Gridline Colour", grid_major_color=c,
            grid_minor_color=c))
    color.addAction("More Colours…", lambda: _axis_color(
        w, pick, "grid_major_color", "Gridline Colour"))
    tab.add_group("Gridlines", rows=_tag("Gridlines", [
        [b.act("Major", _ic("mdi.grid-large"), lambda: _toggle_axis(
            w, pick, "grid_major_show", "Major Gridlines")),
         b.act("Minor", _ic("mdi.grid"), lambda: _toggle_axis(
             w, pick, "grid_minor_show", "Minor Gridlines"))],
        [b.menu_act("Style", _ic("mdi.dots-horizontal"), style),
         b.menu_act("Width", _ic("mdi.format-line-weight"), width)],
        [b.menu_act("Colour", _ic("mdi.palette-outline"), color),
         b.menu_act("Opacity", _ic("mdi.opacity"), alpha)]]))


# ── legend ──────────────────────────────────────────────────────────

def rebuild_legend(ch) -> None:
    """Draw the legend again from ``_legend_props`` (as reopening the
    file would) at the position the tabs recorded."""
    from .graph import set_draggable
    ax = ch._ax
    old = ax.get_legend()
    if old is None:
        return
    lp = dict(getattr(ch, "_legend_props", None) or {})
    try:
        texts = old.get_texts()
        family = texts[0].get_fontfamily()[0] if texts else "sans-serif"
        size = lp.get("fontsize") or (texts[0].get_fontsize()
                                      if texts else 8)
    except Exception:
        family, size = "sans-serif", 8
    prop = {"family": family, "size": size}
    if lp.get("bold"):
        prop["weight"] = "bold"
    if lp.get("italic"):
        prop["style"] = "italic"
    kw = {"loc": look(ch).get("legend_loc", "best"), "prop": prop,
          "frameon": lp.get("frame_on", True),
          "framealpha": lp.get("frame_alpha", 0.8),
          "shadow": lp.get("shadow", False),
          "fancybox": lp.get("fancybox", True),
          "ncol": lp.get("ncol", 1),
          "markerscale": lp.get("markerscale", 1.0),
          "labelspacing": lp.get("labelspacing", 0.5),
          "columnspacing": lp.get("columnspacing", 2.0),
          "handlelength": lp.get("handlelength", 2.0),
          "handletextpad": lp.get("handletextpad", 0.8),
          "borderpad": lp.get("borderpad", 0.4)}
    if lp.get("title"):
        kw["title"] = lp["title"]
    leg = ch._install_legend(ax, **kw)
    if leg is None:
        return
    set_draggable(leg)
    for t in leg.get_texts():
        t.set_color(lp.get("label_color", "#000000"))
    fp = leg.get_frame()
    if fp is not None:
        fp.set_edgecolor(lp.get("edge_color", "#cccccc"))
        fp.set_facecolor(lp.get("face_color", "#ffffff"))


def _legend_set(win, label, **changes):
    def fn(ch):
        if ch._ax.get_legend() is None:
            from .chart_ribbon import _set_legend
            _set_legend(ch, look(ch).get("legend_loc", "best"))
        lp = dict(getattr(ch, "_legend_props", None) or {})
        for k, v in changes.items():
            if v == "toggle":
                v = not lp.get(k, k in ("frame_on", "fancybox"))
            lp[k] = v
        ch._legend_props = lp
        rebuild_legend(ch)
    edit(win, label, fn)


def _legend_loc(win, loc):
    def fn(ch):
        from .chart_ribbon import _set_legend
        _set_legend(ch, loc)
        rebuild_legend(ch)
    edit(win, "Legend Position", fn)


def _legend_title(win):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    cur = (getattr(ch, "_legend_props", None) or {}).get("title", "")
    t, ok = QInputDialog.getText(win, "Legend Title", "Title:", text=cur)
    if ok:
        _legend_set(win, "Legend Title", title=t)


def legend_group(tab, b, win):
    w = win
    pos = QMenu(w)
    from .chart_ribbon import _legend
    pos.addAction("None (hide legend)", lambda: _legend(w, None))
    pos.addSeparator()
    for name, loc in LEGEND_LOCS:
        pos.addAction(name, lambda loc=loc: _legend_loc(w, loc))
    cols = QMenu(w)
    for n in range(1, 7):
        cols.addAction(f"{n} column{'s' if n > 1 else ''}",
                       lambda n=n: _legend_set(w, "Legend Columns", ncol=n))
    font = QMenu(w)
    for n in FONT_SIZES:
        font.addAction(f"{n} pt", lambda n=n: _legend_set(
            w, "Legend Font Size", fontsize=n))
    font.addSeparator()
    font.addAction("Bold", lambda: _legend_set(w, "Legend Bold",
                                               bold="toggle"))
    font.addAction("Italic", lambda: _legend_set(w, "Legend Italic",
                                                 italic="toggle"))
    font.addAction("Text Colour…", lambda: _legend_color(
        w, "label_color", "Legend Text Colour"))
    frame = QMenu(w)
    frame.addAction("Frame On / Off", lambda: _legend_set(
        w, "Legend Frame", frame_on="toggle"))
    frame.addAction("Shadow On / Off", lambda: _legend_set(
        w, "Legend Shadow", shadow="toggle"))
    frame.addAction("Rounded Corners On / Off", lambda: _legend_set(
        w, "Legend Corners", fancybox="toggle"))
    op = frame.addMenu("Background Opacity")
    for name, a in ALPHAS:
        op.addAction(name, lambda a=a: _legend_set(
            w, "Legend Opacity", frame_alpha=a))
    frame.addAction("Background Colour…", lambda: _legend_color(
        w, "face_color", "Legend Background"))
    frame.addAction("Border Colour…", lambda: _legend_color(
        w, "edge_color", "Legend Border"))
    space = frame.addMenu("Spacing")
    for name, v in (("Compact", 0.2), ("Normal", 0.5), ("Roomy", 1.0)):
        space.addAction(name, lambda v=v: _legend_set(
            w, "Legend Spacing", labelspacing=v, borderpad=v * 0.8))
    tab.add_group("Legend", rows=_tag("Legend", [
        [b.menu_act("Position", _ic("mdi.format-list-bulleted-square"),
                    pos)],
        [b.menu_act("Columns", _ic("mdi.view-column-outline"), cols),
         b.menu_act("Font", _ic("mdi.format-font"), font)],
        [b.menu_act("Frame", _ic("mdi.card-outline"), frame),
         b.act("Title…", _ic("mdi.format-title"),
               lambda: _legend_title(w))]]),
        launcher=lambda: _open(w, "_open_legend_editor"))


def _legend_color(win, key, title):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    lp = getattr(ch, "_legend_props", None) or {}
    c = _color(win, title, lp.get(key, "#000000"))
    if c:
        _legend_set(win, title, **{key: c})


# ── series ──────────────────────────────────────────────────────────

def _series(win, pick, label, **spec):
    from .ai_charts import _style_one_series

    def fn(ch):
        for i in pick.series_indices(ch):
            try:
                _style_one_series(ch, i, dict(spec))
            except (ValueError, KeyError):
                pass
        rebuild_legend(ch)
    edit(win, label, fn)


def _series_color(win, pick, key="color", title="Series Colour"):
    c = _color(win, title, "#4472c4")
    if c:
        _series(win, pick, title, **{key: c})


def series_group(tab, b, win, pick):
    w = win
    color = QMenu(w)
    for c in PALETTES["Colorful"] + ["#000000", "#217346", "#c00000"]:
        color.addAction(_swatch(c), c, lambda c=c: _series(
            w, pick, "Series Colour", color=c))
    color.addAction("More Colours…", lambda: _series_color(w, pick))
    line = QMenu(w)
    for name, ls in LINE_STYLES:
        line.addAction(_line_icon(ls), name, lambda ls=ls: _series(
            w, pick, "Line Style", linestyle=ls))
    width = QMenu(w)
    for wd in WIDTHS:
        width.addAction(_line_icon("-", wd), f"{wd:g} pt",
                        lambda wd=wd: _series(w, pick, "Line Width",
                                              linewidth=wd))
    marker = QMenu(w)
    for name, m in MARKERS:
        marker.addAction(name, lambda m=m: _series(
            w, pick, "Marker", marker=m))
    msize = marker.addMenu("Marker Size")
    for n in SIZES:
        msize.addAction(f"{n} pt", lambda n=n: _series(
            w, pick, "Marker Size", markersize=n))
    marker.addAction("Hollow Markers", lambda: _series(
        w, pick, "Hollow Markers", markerfacecolor="none"))
    marker.addAction("Marker Fill Colour…", lambda: _series_color(
        w, pick, "markerfacecolor", "Marker Fill"))
    marker.addAction("Marker Edge Colour…", lambda: _series_color(
        w, pick, "markeredgecolor", "Marker Edge"))
    fill = QMenu(w)
    fill.addAction("No Fill", lambda: _series(
        w, pick, "Fill", fill_mode="none"))
    fill.addAction("Fill to Zero", lambda: _series(
        w, pick, "Fill", fill_mode="zero"))
    op = fill.addMenu("Fill Opacity")
    for name, a in ALPHAS[1:-1]:
        op.addAction(name, lambda a=a: _series(
            w, pick, "Fill Opacity", fill_alpha=a))
    fill.addAction("Fill Colour…", lambda: _series_color(
        w, pick, "fill_color", "Fill Colour"))
    tab.add_group("Series", rows=_tag("Series", [
        [pick.series],
        [b.menu_act("Colour", _ic("mdi.palette"), color),
         b.menu_act("Line", _ic("mdi.vector-polyline"), line),
         b.menu_act("Width", _ic("mdi.format-line-weight"), width)],
        [b.menu_act("Marker", _ic("mdi.circle-medium"), marker),
         b.menu_act("Fill", _ic("mdi.chart-areaspline-variant"), fill),
         b.act("Show/Hide", _ic("mdi.eye-off-outline"),
               lambda: _toggle_series(w, pick))]]),
        launcher=lambda: _open(w, "_open_plot_details"))


def _toggle_series(win, pick):
    _sheet, ch = selected_chart(win)
    if ch is None:
        return
    idx = pick.series_indices(ch)
    art = ch._series[idx[0]].get("artist") if idx else None
    on = not (art.get_visible() if hasattr(art, "get_visible") else True)
    _series(win, pick, "Show/Hide Series", visible=on)


# ── text and chart area ─────────────────────────────────────────────

def apply_text_look(ch, lk) -> None:
    ax = ch._ax
    if lk.get("title_size"):
        ax.title.set_fontsize(lk["title_size"])
    if lk.get("label_size"):
        ax.xaxis.label.set_fontsize(lk["label_size"])
        ax.yaxis.label.set_fontsize(lk["label_size"])
    if lk.get("tick_size"):
        ax.tick_params(labelsize=lk["tick_size"])
    if "title_bold" in lk:
        ax.title.set_fontweight("bold" if lk["title_bold"] else "normal")
    font = lk.get("font")
    if font and font != "Default":
        for t in (ax.title, ax.xaxis.label, ax.yaxis.label,
                  *ax.get_xticklabels(), *ax.get_yticklabels()):
            t.set_fontfamily(font)
    if "axes_alpha" in lk:
        ax.patch.set_alpha(lk["axes_alpha"])
    if "fig_alpha" in lk:
        ch._figure.patch.set_alpha(lk["fig_alpha"])
    if "sketch" in lk:
        from .general_properties import apply_sketch
        ch._sketch_on = bool(lk["sketch"])
        apply_sketch(ch, ch._sketch_on)


def _text(win, label, **changes):
    def fn(ch):
        lk = look(ch)
        for k, v in changes.items():
            if v == "toggle":
                v = not lk.get(k, False)
            lk[k] = v
        apply_text_look(ch, lk)
    edit(win, label, fn)


def _axis_titles(win, **changes):
    def fn(ch):
        for d in ("x", "y"):
            set_axis(ch, d, **changes)
    edit(win, "Axis Titles", fn)


def text_group(tab, b, win):
    w = win
    title = QMenu(w)
    for n in FONT_SIZES[3:]:
        title.addAction(f"{n} pt", lambda n=n: _text(
            w, "Title Size", title_size=n))
    title.addSeparator()
    title.addAction("Bold On / Off", lambda: _text(
        w, "Title Bold", title_bold="toggle"))
    axis = QMenu(w)
    for n in FONT_SIZES:
        axis.addAction(f"{n} pt", lambda n=n: _axis_titles(
            w, title_size=n))
    axis.addSeparator()
    axis.addAction("Bold", lambda: _axis_titles(w, title_bold=True))
    axis.addAction("Not Bold", lambda: _axis_titles(w, title_bold=False))
    axis.addAction("Italic", lambda: _axis_titles(w, title_italic=True))
    axis.addAction("Not Italic", lambda: _axis_titles(
        w, title_italic=False))
    font = QMenu(w)
    for f in FONTS:
        font.addAction(f, lambda f=f: _font(w, f))
    tab.add_group("Text", rows=_tag("Text", [
        [b.menu_act("Title Size", _ic("mdi.format-header-1"), title)],
        [b.menu_act("Axis Titles", _ic("mdi.format-size"), axis)],
        [b.menu_act("Font", _ic("mdi.format-font"), font)]]))


def _font(win, family):
    def fn(ch):
        look(ch)["font"] = family
        for d in ("x", "y"):
            set_axis(ch, d, title_font=family if family in (
                "Arial", "Times New Roman", "Courier New", "Helvetica")
                else "Default")
        apply_text_look(ch, look(ch))
    edit(win, "Chart Font", fn)


def _layout(win, tight):
    def fn(ch):
        if tight != bool(getattr(ch, "_tight_layout", False)):
            ch._toggle_tight_layout(tight)
    edit(win, "Chart Layout", fn)


def chart_group(tab, b, win):
    w = win
    plot = QMenu(w)
    for name, a in ALPHAS:
        plot.addAction(name, lambda a=a: _text(
            w, "Plot Area Opacity", axes_alpha=a))
    chart = QMenu(w)
    for name, a in ALPHAS:
        chart.addAction(name, lambda a=a: _text(
            w, "Chart Area Opacity", fig_alpha=a))
    layout = QMenu(w)
    layout.addAction("Tight Layout (fit labels automatically)",
                     lambda: _layout(w, True))
    layout.addAction("Fixed Margins", lambda: _layout(w, False))
    layout.addAction("Margins…", lambda: _open(w, "_open_margins_dialog"))
    tab.add_group("Chart Area", rows=_tag("Chart Area", [
        [b.menu_act("Plot Opacity", _ic("mdi.opacity"), plot)],
        [b.menu_act("Chart Opacity", _ic("mdi.checkerboard"), chart)],
        [b.menu_act("Layout", _ic("mdi.page-layout-body"), layout),
         b.act("Sketch", _ic("mdi.draw"), lambda: _text(
             w, "Sketch Style", sketch="toggle"),
             tip="Hand-drawn (xkcd-like) look on or off")]]),
        launcher=lambda: _open(w, "_open_general_props"))
