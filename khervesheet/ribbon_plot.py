"""The Plot and Examples tabs of the ribbon.

Plot: every chart kind, one group per family. The family's best-known
kind is the large button (its arrow lists the whole family by name);
the others sit beside it as small icons, as in Excel's Charts group.

Examples: one large button per family of examples, in the way kTeX lays
out its Examples tab. Each opens the matching submenus of the Examples
menu, so the ribbon and the menu always list the same files.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtWidgets import QMenu

from . import example_icons, plot_icons
from .chart_menus import HINTS

#: (group caption, large kind, its label, rows of small kinds)
FAMILIES = [
    ("Line & Area", "Line", "Line", [
        ["Line+Symbol", "Smooth Line", "Area"],
        ["Stacked Area", "Step", "Stairs"],
        ["Log-Log", "Semi-Log X", "Semi-Log Y"]]),
    ("Column, Bar & Pie", "Bar", "Column", [
        ["Horizontal Bar", "Lollipop", "Pie"],
        ["Waterfall", "Pareto", "Doughnut"],
        ["Stem", "3D Pie"]]),
    ("Scatter", "Scatter", "Scatter", [
        ["Bubble"], ["Hexbin"], ["2D Histogram"]]),
    ("Statistics", "Histogram", "Histogram", [
        ["Box", "Violin", "ECDF"],
        ["Cumulative Histogram", "Density (KDE)"],
        ["Q-Q Plot", "Event Plot"]]),
    ("Signal", "Power Spectrum", "Spectrum", [
        ["Spectrogram", "Magnitude Spectrum"],
        ["Phase Spectrum", "Autocorrelation"]]),
    ("Polar", "Polar Line", "Polar", [
        ["Polar Scatter"], ["Polar Bar"], ["Radar"]]),
    ("3-D", "3D Surface", "Surface", [
        ["3D Line", "3D Scatter"],
        ["3D Bar", "3D Bars"],
        ["3D Wireframe", "3D Contour"]]),
    ("Maps & Fields", "Heatmap", "Heatmap", [
        ["Contour", "Filled Contour"],
        ["Pseudocolor", "Quiver (Gradient)"],
        ["Streamlines"]]),
]

#: Python example folders, gathered into families: (label, icon, folders)
PYTHON = [
    ("Physics", "physics", ["Physics", "Physics Simulations"]),
    ("Chemistry", "chemistry", ["Chemistry"]),
    ("Materials", "materials", ["Materials Science"]),
    ("Biology", "biology", ["Biology"]),
    ("Engineering\n& Signals", "engineering",
     ["Engineering", "Signal Processing"]),
    ("Data &\nStatistics", "data",
     ["Data Processing", "Statistics", "Curve Fitting"]),
    ("Maths &\nSimulation", "maths",
     ["Numerical Methods", "Solver", "Simulations"]),
    ("Finance", "finance", ["Finance Simulations"]),
    ("Live\nData", "live", ["Live Data"]),
]

#: Template folders, gathered the same way; the last takes any other.
TEMPLATES = [
    ("Business\n& Finance", "business", ["Business", "Finance", "Planners"]),
    ("Science\n& Maths", "science",
     ["Science", "Math", "Analysis", "Data Processing"]),
    ("Everyday", "everyday", ["Daily Life", "Education", "Reference"]),
]


def plotted_kinds() -> list:
    """Every kind the Plot tab offers, in tab order."""
    out = []
    for _cap, big, _lab, rows in FAMILIES:
        out.append(big)
        for row in rows:
            out += row
    return out


def build_plot(rb, b, w, ico: int) -> None:
    fns = w._plot_icon_fns
    tab = rb.add_tab("Plot")

    def act(kind, label="", menu=None):
        tip = f"Insert {kind} Chart"
        if HINTS.get(kind):
            tip += f"\n{HINTS[kind]}"
        return b.act(label or kind, fns[kind](ico),
                     lambda: w._plot_from_menu(kind), tip=tip, menu=menu)

    rec = b.act("Recommended\nCharts", _rec_icon(),
                lambda: w._plot_from_menu(w._last_plot_type),
                menu=w._plot_btn.menu(),
                tip="Insert the last chart kind used; the arrow lists "
                    "every kind")
    tab.add_group("Charts", large=[
        rec,
        b.act("Template", plot_icons.template_icon(),
              w._insert_chart_from_template,
              tip="Insert a chart from a saved chart template")])
    for caption, big, label, rows in FAMILIES:
        fam = QMenu(w)
        fam.setToolTipsVisible(True)
        for kind in [big] + [k for r in rows for k in r]:
            a = fam.addAction(fns[kind](ico), kind,
                              lambda _=False, k=kind: w._plot_from_menu(k))
            a.setToolTip(HINTS.get(kind, ""))
        tab.add_group(caption, large=[(act(big, menu=fam), label)],
                      rows=[[act(k) for k in row] for row in rows],
                      text=False)
    spark = w._sparkline_btn.menu()
    from . import excel_icons_home as xh
    tab.add_group("Sparklines", large=[
        (b.act("Sparkline", xh.sparkline(),
               w._insert_sparklines_bulk, menu=spark), "Sparkline")])


def _rec_icon():
    from . import excel_icons_home as xh
    return xh.recommended_charts()


# ── Examples ─────────────────────────────────────────────────────────
def _submenus(parent: QMenu | None) -> dict:
    from .ribbon import short
    if parent is None:
        return {}
    return {short(a.text()): a.menu() for a in parent.actions()
            if a.menu()}


def _one_menu(w, subs: list) -> QMenu | None:
    """The submenus as one menu (just the submenu when there is one)."""
    if not subs:
        return None
    if len(subs) == 1:
        return subs[0]
    m = QMenu(w)
    for sub in subs:
        m.addMenu(sub)
    return m


def _families(w, parent, families, catch_all: bool, skip=()) -> list:
    """(label, icon, menu) per family; folders no family names go to the
    last family when *catch_all*, else to a family of their own."""
    subs = _submenus(parent)
    named = {f for _l, _i, fs in families for f in fs} | set(skip)
    rest = [m for t, m in subs.items() if t not in named]
    out = []
    for i, (label, icon, folders) in enumerate(families):
        found = [subs[f] for f in folders if f in subs]
        if catch_all and i == len(families) - 1:
            found += rest
        out.append((label, icon, _one_menu(w, found)))
    if rest and not catch_all:
        out.append(("More", "worked", _one_menu(w, rest)))
    return [x for x in out if x[2] is not None]


def build_examples(rb, b, w) -> None:
    tab = rb.add_tab("Examples")

    def button(label, icon, menu):
        return (b.menu_act(label.replace("\n", " "),
                           example_icons.icon(icon), menu), label)

    worked = b.menu("Examples", "Worked Examples")
    if worked is not None:
        tab.add_group("Worked Examples", large=[
            button("Science\nWorkbooks", "worked", worked)])
    py = _families(w, b.menu("Examples", "Python Examples"), PYTHON, False)
    if py:
        tab.add_group("Python Examples",
                      large=[button(*f) for f in py])
    tpl_menu = b.menu("Examples", "Templates")
    tpl = _families(w, tpl_menu, TEMPLATES, True, skip=["My Templates"])
    mine = _submenus(tpl_menu).get("My Templates")
    if mine is not None:
        tpl.append(("My\nTemplates", "my_templates", mine))
    if tpl:
        tab.add_group("Templates", large=[button(*f) for f in tpl])
    ex = b.menu("Examples", "Exercises")
    if ex is not None:
        tab.add_group("Exercises", large=[
            button("Exercises", "exercises", ex)])
