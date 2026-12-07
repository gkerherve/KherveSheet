"""The look of figures drawn by Python (=PY) cells: kSheet's own style,
close to the Clean preset of embedded charts — Office colours, no top or
right frame, a light grid, heavier lines and a frameless legend.

It is applied only while a cell runs (``with figure_style():``), so it
never leaks into embedded charts, and anything a cell sets itself
(``plt.style.use``, ``color=``, ``ax.grid(False)``) still wins.  No Qt:
KherveCELL runs it too.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import contextlib

#: Office's chart colours, in Excel's order.
PALETTE = ("#4472C4", "#ED7D31", "#A5A5A5", "#FFC000", "#5B9BD5",
           "#70AD47", "#264478", "#9E480E", "#636363", "#997300")

STYLE = {
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#666666",
    "axes.linewidth": 0.9,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": "#e3e3e3",
    "grid.linewidth": 0.7,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlepad": 8,
    "axes.labelsize": 10,
    "axes.labelcolor": "#333333",
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "xtick.color": "#555555",
    "ytick.color": "#555555",
    "lines.linewidth": 2.0,
    "lines.markersize": 5,
    "patch.edgecolor": "white",
    "legend.frameon": False,
    "legend.fontsize": 9,
    "figure.facecolor": "white",
    "figure.titlesize": 13,
    "figure.titleweight": "bold",
    "image.cmap": "viridis",
}


@contextlib.contextmanager
def figure_style():
    """matplotlib's settings for the duration of a cell's run."""
    try:
        import matplotlib as mpl
        from cycler import cycler
    except Exception:                      # no matplotlib: nothing to do
        yield
        return
    rc = dict(STYLE)
    rc["axes.prop_cycle"] = cycler(color=list(PALETTE))
    with mpl.rc_context(rc):
        yield
