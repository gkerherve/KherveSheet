"""Menus of the extra matplotlib chart kinds, grouped by family.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .core import chart_kinds
from . import icons

#: One-line hints shown as the menu item's status tip / tooltip.
HINTS = {
    "Area": "Line filled down to zero",
    "Stacked Area": "Each series stacked on the ones before it",
    "Smooth Line": "Cubic spline through the points",
    "Stairs": "Steps centred on each X value",
    "Log-Log": "Line with both axes logarithmic",
    "Semi-Log X": "Line with a logarithmic X axis",
    "Semi-Log Y": "Line with a logarithmic Y axis",
    "Horizontal Bar": "Bars running left to right",
    "Lollipop": "A stem and a dot for each value",
    "Waterfall": "Running total: rises green, falls red, total blue",
    "Pareto": "Values sorted largest first plus the cumulative %",
    "Bubble": "Scatter with marker size by value",
    "Hexbin": "Point density in hexagonal cells",
    "2D Histogram": "Point density on a square grid",
    "Violin": "Distribution shape of each series",
    "ECDF": "Empirical cumulative distribution",
    "Cumulative Histogram": "Normalised cumulative histogram",
    "Density (KDE)": "Smoothed probability density",
    "Q-Q Plot": "Quantiles against a normal distribution",
    "Event Plot": "A tick for each value, one row per series",
    "Spectrogram": "Frequency content over time (X = time)",
    "Power Spectrum": "Power spectral density (Welch)",
    "Magnitude Spectrum": "FFT magnitude",
    "Phase Spectrum": "FFT phase",
    "Autocorrelation": "Correlation of the series with itself",
    "Polar Line": "X is the angle (degrees or radians), Y the radius",
    "Polar Scatter": "Points on polar axes",
    "Polar Bar": "Rose / wind-rose bars",
    "Radar": "Spider chart: one spoke per row",
    "3D Line": "Each series as a line one step deeper",
    "3D Scatter": "Each series as points one step deeper",
    "3D Bar": "Each series as a row of 3-D columns",
    "Contour": "Labelled contour lines of the selected block",
    "Filled Contour": "Filled contour map of the selected block",
    "Pseudocolor": "Colour mesh of the selected block",
    "Quiver (Gradient)": "Arrows of the block's gradient",
    "Streamlines": "Flow lines of the block's gradient",
    "3D Wireframe": "Wire mesh of the selected block",
    "3D Contour": "Contour lines in 3-D",
    "3D Bars": "One 3-D column per cell of the block",
}


def kind_icon(kind: str, size: int = 0):
    """The drawn icon of an extra chart kind (a themed glyph if none)."""
    from . import plot_icons
    drawn = plot_icons.icon(kind)
    if drawn is not None:
        return drawn
    name = chart_kinds.ICONS.get(kind, "chart-line")
    return icons.themed_icon(f"mdi.{name}")


def add_kind_menus(menu, on_pick):
    """Add one submenu per chart family to *menu*; *on_pick(kind)* runs
    when an entry is chosen."""
    for group, kinds in chart_kinds.GROUPS.items():
        sub = menu.addMenu(group)
        for kind in kinds:
            act = sub.addAction(kind_icon(kind), kind,
                                lambda _=False, k=kind: on_pick(k))
            hint = HINTS.get(kind, "")
            act.setStatusTip(hint)
            act.setToolTip(hint)
        sub.setToolTipsVisible(True)
    return menu
