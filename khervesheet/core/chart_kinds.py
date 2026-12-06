"""The rest of matplotlib's plot types, drawn one series at a time.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

``core.charts.plot_one`` draws the original types (Line, Scatter, Bar…);
everything else matplotlib offers is here, with no Qt, so the desktop
chart, the tool layer and KherveCELL all draw them the same way.

Each kind takes either a series (*x*, *y*) or, for the MATRIX kinds, a
2-D array in *y* (the selected block of cells).  ``draw`` returns one
artist, or an :class:`ArtistGroup` when a kind is made of several, so a
caller can recolour, hide or remove a series without knowing its kind.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np

# (name, menu group, input): input is "xy", "y" (values only) or "matrix".
KINDS = [
    # Lines and areas
    ("Area", "Line & Area", "xy"),
    ("Stacked Area", "Line & Area", "xy"),
    ("Smooth Line", "Line & Area", "xy"),
    ("Stairs", "Line & Area", "xy"),
    ("Log-Log", "Line & Area", "xy"),
    ("Semi-Log X", "Line & Area", "xy"),
    ("Semi-Log Y", "Line & Area", "xy"),
    # Columns and bars
    ("Horizontal Bar", "Bar & Column", "xy"),
    ("Lollipop", "Bar & Column", "xy"),
    ("Waterfall", "Bar & Column", "xy"),
    ("Pareto", "Bar & Column", "y"),
    # Scatter and density
    ("Bubble", "Scatter & Density", "xy"),
    ("Hexbin", "Scatter & Density", "xy"),
    ("2D Histogram", "Scatter & Density", "xy"),
    # Statistics
    ("Violin", "Statistics", "y"),
    ("ECDF", "Statistics", "y"),
    ("Cumulative Histogram", "Statistics", "y"),
    ("Density (KDE)", "Statistics", "y"),
    ("Q-Q Plot", "Statistics", "y"),
    ("Event Plot", "Statistics", "y"),
    # Signal processing
    ("Spectrogram", "Signal", "xy"),
    ("Power Spectrum", "Signal", "xy"),
    ("Magnitude Spectrum", "Signal", "xy"),
    ("Phase Spectrum", "Signal", "xy"),
    ("Autocorrelation", "Signal", "y"),
    # Polar
    ("Polar Line", "Polar", "xy"),
    ("Polar Scatter", "Polar", "xy"),
    ("Polar Bar", "Polar", "xy"),
    ("Radar", "Polar", "xy"),
    # 3-D series (each series one slice deeper)
    ("3D Line", "3-D", "xy"),
    ("3D Scatter", "3-D", "xy"),
    ("3D Bar", "3-D", "xy"),
    # Fields: the selection read as a grid of values
    ("Contour", "Matrix", "matrix"),
    ("Filled Contour", "Matrix", "matrix"),
    ("Pseudocolor", "Matrix", "matrix"),
    ("Quiver (Gradient)", "Matrix", "matrix"),
    ("Streamlines", "Matrix", "matrix"),
    ("3D Wireframe", "Matrix", "matrix"),
    ("3D Contour", "Matrix", "matrix"),
    ("3D Bars", "Matrix", "matrix"),
]

NAMES = [k[0] for k in KINDS]
GROUPS: Dict[str, List[str]] = {}
for _name, _group, _inp in KINDS:
    GROUPS.setdefault(_group, []).append(_name)

#: Every kind that reads a 2-D block instead of series.
MATRIX_TYPES = {"Heatmap", "3D Surface"} | {
    n for n, _g, i in KINDS if i == "matrix"}
#: Kinds that ignore X (they draw the Y values alone).
NO_X = {n for n, _g, i in KINDS if i == "y"} | {"Histogram", "Box"}
#: Kinds whose axes are not plain x/y.
_PROJ = {"3D Surface": "3d", "3D Line": "3d", "3D Scatter": "3d",
         "3D Bar": "3d", "3D Wireframe": "3d", "3D Contour": "3d",
         "3D Bars": "3d", "Polar Line": "polar", "Polar Scatter": "polar",
         "Polar Bar": "polar", "Radar": "polar"}
#: Kinds without a meaningful legend entry.
NO_LEGEND = set(MATRIX_TYPES) | {"Hexbin", "2D Histogram", "Spectrogram",
                                 "Pareto"}

#: Kinds whose axis limits the chart must not recompute from raw x/y
#: (the drawing transforms the data, or the axes are not x/y).
OWN_LIMITS = set(NAMES) - {"Area", "Smooth Line", "Stairs", "Lollipop",
                            "Bubble", "Log-Log", "Semi-Log X",
                            "Semi-Log Y"} | {"Heatmap", "3D Surface"}

_CMAP = "viridis"


def projection(kind: str) -> Optional[str]:
    """``"3d"``, ``"polar"`` or None for plain axes."""
    return _PROJ.get(kind)


def axes_projection(ax) -> Optional[str]:
    """The projection an existing axes has, in the same terms."""
    name = getattr(ax, "name", "rectilinear")
    return name if name in ("3d", "polar") else None


class ArtistGroup:
    """Several artists that make up one series, handled as one.

    Children may be artists or matplotlib containers (a BarContainer
    stays in ``ax.containers`` so the legend finds it; removing the group
    removes it from there too)."""

    def __init__(self, children, label=""):
        self.children = [c for c in children if c is not None]
        self._label = label

    def _artists(self):
        for c in self.children:
            if isinstance(c, (tuple, list)):
                for a in c:
                    if a is not None:
                        yield a
            else:
                yield c

    def _each(self, method, *args):
        for a in self._artists():
            fn = getattr(a, method, None)
            if fn is not None:
                try:
                    fn(*args)
                except Exception:
                    pass

    def remove(self):
        for c in self.children:
            try:
                c.remove()
            except Exception:
                if isinstance(c, (tuple, list)):
                    for a in c:
                        try:
                            a.remove()
                        except Exception:
                            pass

    def set_color(self, color):
        self._each("set_color", color)

    def set_facecolor(self, color):
        self._each("set_facecolor", color)

    @staticmethod
    def _one_color(value):
        """A single RGBA tuple from whatever an artist reports."""
        from matplotlib.colors import to_rgba
        try:
            arr = np.asarray(value, dtype=float)
            if arr.ndim == 2:
                if not len(arr):
                    return None
                arr = arr[0]
            if arr.ndim == 1 and len(arr) in (3, 4):
                return to_rgba(arr)
        except (TypeError, ValueError):
            pass
        try:
            return to_rgba(value)
        except (TypeError, ValueError):
            return None

    def _first_color(self, getter):
        for a in self._artists():
            fn = getattr(a, getter, None)
            if fn is None:
                continue
            try:
                c = self._one_color(fn())
            except Exception:
                c = None
            if c is not None:
                return c
        return None

    def get_facecolor(self):
        return self._first_color("get_facecolor")

    def get_color(self):
        return (self._first_color("get_color")
                or self._first_color("get_facecolor"))

    def set_alpha(self, alpha):
        self._each("set_alpha", alpha)

    def set_visible(self, visible):
        self._each("set_visible", visible)

    def get_visible(self):
        return any(a.get_visible() for a in self._artists()
                   if hasattr(a, "get_visible"))

    def set_linewidth(self, width):
        self._each("set_linewidth", width)

    def get_label(self):
        return self._label

    def set_label(self, label):
        self._label = label
        first = next(iter(self._artists()), None)
        if first is not None and hasattr(first, "set_label"):
            first.set_label(label)

    def __iter__(self):
        return iter(list(self._artists()))

    def __len__(self):
        return len(list(self._artists()))


# ── helpers ───────────────────────────────────────────────────────────
def _clean_xy(x, y):
    y = np.asarray(y, dtype=float).ravel()
    if x is None or len(np.atleast_1d(x)) != len(y):
        x = np.arange(len(y), dtype=float)
    x = np.asarray(x, dtype=float).ravel()
    ok = ~(np.isnan(x) | np.isnan(y))
    return x[ok], y[ok]


def _clean_y(y):
    y = np.asarray(y, dtype=float).ravel()
    return y[~np.isnan(y)]


def _slot(ax, label) -> int:
    """A stable index for *label* on *ax*: the depth of a 3-D series, the
    position of a violin, the row of an event plot."""
    slots = ax.__dict__.setdefault("_ks_slots", {})
    if label not in slots:
        slots[label] = len(slots)
    return slots[label]


def _next_color(ax):
    try:
        return ax._get_lines.get_next_color()
    except Exception:
        return "#1f77b4"


def _sample_rate(x) -> float:
    x = np.asarray(x, dtype=float)
    if len(x) > 1:
        d = np.diff(x)
        d = d[np.isfinite(d) & (d > 0)]
        if len(d):
            return 1.0 / float(np.median(d))
    return 1.0


def _matrix(y):
    z = np.atleast_2d(np.asarray(y, dtype=float))
    return np.nan_to_num(z, nan=0.0)


# ── drawing ───────────────────────────────────────────────────────────
def draw(ax, x, y, label, kind):
    """Draw one series (or one matrix) of *kind* on *ax*."""
    fn = _DRAW.get(kind)
    if fn is None:
        return None
    return fn(ax, x, y, label)


def _area(ax, x, y, label):
    x, y = _clean_xy(x, y)
    color = _next_color(ax)
    line, = ax.plot(x, y, color=color, linewidth=1.2, label=label)
    fill = ax.fill_between(x, 0, y, color=color, alpha=0.3,
                           label="_nolegend_")
    return ArtistGroup([line, fill], label)


def _stacked_area(ax, x, y, label):
    x, y = _clean_xy(x, y)
    stack = ax.__dict__.setdefault("_ks_stack", {})
    stack[label] = (x, y)
    base = np.zeros_like(y)
    for other, (ox, oy) in stack.items():
        if other == label:
            break
        if len(ox) > 1:
            order = np.argsort(ox)
            base = base + np.interp(x, ox[order], oy[order])
        elif len(oy) == len(y):
            base = base + oy
    color = _next_color(ax)
    top = base + y
    fill = ax.fill_between(x, base, top, color=color, alpha=0.75,
                           linewidth=0, label=label)
    line, = ax.plot(x, top, color=color, linewidth=0.8,
                    label="_nolegend_")
    return ArtistGroup([fill, line], label)


def _smooth(ax, x, y, label):
    x, y = _clean_xy(x, y)
    order = np.argsort(x)
    xs, ys = x[order], y[order]
    keep = np.concatenate([[True], np.diff(xs) > 0]) if len(xs) else xs
    xs, ys = xs[keep], ys[keep]
    if len(xs) >= 4:
        try:
            from scipy.interpolate import make_interp_spline
            fine = np.linspace(xs[0], xs[-1], max(300, 10 * len(xs)))
            ys_f = make_interp_spline(xs, ys, k=3)(fine)
            line, = ax.plot(fine, ys_f, linewidth=1.5, label=label)
            return line
        except Exception:
            pass
    line, = ax.plot(xs, ys, linewidth=1.5, label=label)
    return line


def _stairs(ax, x, y, label):
    x, y = _clean_xy(x, y)
    if len(x) > 1:
        mid = (x[:-1] + x[1:]) / 2.0
        edges = np.concatenate([[x[0] - (mid[0] - x[0])], mid,
                                [x[-1] + (x[-1] - mid[-1])]])
    else:
        edges = np.array([x[0] - 0.5, x[0] + 0.5]) if len(x) else [0, 1]
    return ax.stairs(y, edges, label=label, linewidth=1.5)


def _scaled(scale_x, scale_y):
    def fn(ax, x, y, label):
        x, y = _clean_xy(x, y)
        line, = ax.plot(x, y, linewidth=1.2, label=label)
        for axis, on in (("x", scale_x), ("y", scale_y)):
            if on:
                try:
                    getattr(ax, f"set_{axis}scale")("log")
                except ValueError:
                    pass
        return line
    return fn


def _hbar(ax, x, y, label):
    x, y = _clean_xy(x, y)
    bars = ax.barh(x, y, height=0.8 * (_sample_rate(x) ** -1
                                       if len(x) > 1 else 1.0),
                   label=label)
    return ArtistGroup([bars], label)


def _lollipop(ax, x, y, label):
    x, y = _clean_xy(x, y)
    color = _next_color(ax)
    stems = ax.vlines(x, 0, y, color=color, linewidth=1.5,
                      label="_nolegend_")
    heads = ax.scatter(x, y, s=60, color=color, zorder=3, label=label,
                       edgecolors="white", linewidths=1)
    return ArtistGroup([stems, heads], label)


def _waterfall(ax, x, y, label):
    x, y = _clean_xy(x, y)
    bottoms = np.concatenate([[0.0], np.cumsum(y)[:-1]])
    colors = np.where(y >= 0, "#2e9e5b", "#d64541")
    bars = ax.bar(x, y, bottom=bottoms, color=colors, label=label,
                  edgecolor="white", width=0.7)
    total = float(np.sum(y))
    step = (x[1] - x[0]) if len(x) > 1 else 1.0
    tot = ax.bar([x[-1] + step if len(x) else 0], [total],
                 color="#3b6fb6", width=0.7, label="_nolegend_",
                 edgecolor="white")
    tops = bottoms + y
    links = ax.hlines(tops[:-1], x[:-1] + 0.35, x[1:] - 0.35,
                      colors="#888888", linewidth=0.8) if len(x) > 1 \
        else None
    return ArtistGroup([bars, tot, links], label)


def _pareto(ax, x, y, label):
    y = _clean_y(y)
    order = np.argsort(-y)
    ys = y[order]
    pos = np.arange(len(ys))
    color = _next_color(ax)
    bars = ax.bar(pos, ys, color=color, label=label, width=0.75)
    total = float(np.sum(ys)) or 1.0
    cum = np.cumsum(ys) / total * 100.0
    peak = float(np.max(ys)) if len(ys) else 1.0
    line, = ax.plot(pos, cum * peak / 100.0, color="#d64541", marker="o",
                    markersize=4, linewidth=1.5, label="Cumulative %")
    sec = ax.secondary_yaxis(
        "right", functions=(lambda v, p=peak: v / p * 100.0,
                            lambda v, p=peak: v * p / 100.0))
    sec.set_ylabel("Cumulative %")
    if len(pos) <= 20:
        ax.set_xticks(pos)
        ax.set_xticklabels([str(i + 1) for i in order])
    return ArtistGroup([bars, line, sec], label)


def _bubble(ax, x, y, label):
    x, y = _clean_xy(x, y)
    mag = np.abs(y)
    span = float(np.max(mag)) if len(mag) and np.max(mag) > 0 else 1.0
    sizes = 20 + 380 * (mag / span)
    return ax.scatter(x, y, s=sizes, alpha=0.55, edgecolors="white",
                      linewidths=1, label=label)


def _hexbin(ax, x, y, label):
    x, y = _clean_xy(x, y)
    return ax.hexbin(x, y, gridsize=25, cmap=_CMAP, mincnt=1,
                     label=label)


def _hist2d(ax, x, y, label):
    x, y = _clean_xy(x, y)
    *_rest, mesh = ax.hist2d(x, y, bins=30, cmap=_CMAP, cmin=1)
    mesh.set_label(label)
    return mesh


def _violin(ax, x, y, label):
    y = _clean_y(y)
    if len(y) < 2:
        return None
    pos = _slot(ax, label) + 1
    parts = ax.violinplot([y], positions=[pos], showmeans=True,
                          showmedians=False, widths=0.8)
    color = _next_color(ax)
    kids = []
    for body in parts.get("bodies", []):
        body.set_facecolor(color)
        body.set_edgecolor(color)
        body.set_alpha(0.55)
        kids.append(body)
    for key in ("cmeans", "cmins", "cmaxes", "cbars", "cmedians"):
        if key in parts:
            parts[key].set_color(color)
            kids.append(parts[key])
    if kids:
        kids[0].set_label(label)
    return ArtistGroup(kids, label)


def _ecdf(ax, x, y, label):
    y = _clean_y(y)
    try:
        return ax.ecdf(y, label=label)
    except AttributeError:                         # matplotlib < 3.8
        ys = np.sort(y)
        line, = ax.step(ys, np.arange(1, len(ys) + 1) / len(ys),
                        where="post", label=label)
        return line


def _cum_hist(ax, x, y, label):
    y = _clean_y(y)
    *_rest, patches = ax.hist(y, bins="auto", cumulative=True,
                              density=True, histtype="step",
                              linewidth=1.5, label=label)
    return ArtistGroup(list(patches), label)


def _kde(ax, x, y, label):
    y = _clean_y(y)
    if len(y) < 2:
        return None
    lo, hi = float(np.min(y)), float(np.max(y))
    pad = (hi - lo) * 0.15 or 1.0
    grid = np.linspace(lo - pad, hi + pad, 400)
    try:
        from scipy.stats import gaussian_kde
        dens = gaussian_kde(y)(grid)
    except Exception:
        bw = 1.06 * float(np.std(y)) * len(y) ** (-0.2) or 1.0
        dens = np.exp(-0.5 * ((grid[:, None] - y[None, :]) / bw) ** 2)
        dens = dens.sum(axis=1) / (len(y) * bw * math.sqrt(2 * math.pi))
    color = _next_color(ax)
    line, = ax.plot(grid, dens, color=color, linewidth=1.5, label=label)
    fill = ax.fill_between(grid, 0, dens, color=color, alpha=0.25,
                           label="_nolegend_")
    rug = ax.plot(y, np.zeros_like(y), "|", color=color, markersize=8,
                  label="_nolegend_")[0]
    return ArtistGroup([line, fill, rug], label)


def _qq(ax, x, y, label):
    y = _clean_y(y)
    if len(y) < 3:
        return None
    try:
        from scipy.stats import probplot
        (osm, osr), (slope, icpt, _r) = probplot(y, dist="norm")
    except Exception:
        osr = np.sort(y)
        n = len(osr)
        from statistics import NormalDist
        nd = NormalDist()
        osm = np.array([nd.inv_cdf((i + 0.5) / n) for i in range(n)])
        slope, icpt = np.polyfit(osm, osr, 1)
    color = _next_color(ax)
    pts = ax.scatter(osm, osr, s=18, color=color, label=label)
    ref, = ax.plot(osm, slope * np.asarray(osm) + icpt, color="#d64541",
                   linewidth=1.2, label="_nolegend_")
    return ArtistGroup([pts, ref], label)


def _events(ax, x, y, label):
    y = _clean_y(y)
    row = _slot(ax, label)
    coll = ax.eventplot([y], lineoffsets=[row], linelengths=0.8,
                        colors=[_next_color(ax)])
    if coll:
        coll[0].set_label(label)
    return ArtistGroup(list(coll), label)


def _specgram(ax, x, y, label):
    x, y = _clean_xy(x, y)
    if len(y) < 16:
        return None
    nfft = int(min(256, 2 ** int(math.log2(max(16, len(y) // 8)))))
    *_r, im = ax.specgram(y, NFFT=nfft, Fs=_sample_rate(x),
                          noverlap=nfft // 2, cmap="magma")
    im.set_label(label)
    return im


def _spectrum(method):
    def fn(ax, x, y, label):
        x, y = _clean_xy(x, y)
        if len(y) < 4:
            return None
        out = getattr(ax, method)(y, Fs=_sample_rate(x), label=label)
        return out[-1]
    return fn


def _psd(ax, x, y, label):
    x, y = _clean_xy(x, y)
    if len(y) < 4:
        return None
    nfft = int(min(256, 2 ** int(math.log2(max(4, len(y))))))
    _p, _f, line = ax.psd(y, NFFT=nfft, Fs=_sample_rate(x), label=label,
                          return_line=True)
    return line[0] if isinstance(line, list) else line


def _acorr(ax, x, y, label):
    y = _clean_y(y)
    if len(y) < 3:
        return None
    y = y - float(np.mean(y))
    lags = min(len(y) - 1, 50)
    _l, _c, coll, base = ax.acorr(y, maxlags=lags, usevlines=True,
                                  normed=True, label=label)
    return ArtistGroup([coll, base], label)


def _theta(x):
    x = np.asarray(x, dtype=float)
    if len(x) and float(np.nanmax(np.abs(x))) > 2 * math.pi + 0.1:
        return np.deg2rad(x)
    return x


def _polar_line(ax, x, y, label):
    x, y = _clean_xy(x, y)
    line, = ax.plot(_theta(x), y, linewidth=1.5, label=label)
    return line


def _polar_scatter(ax, x, y, label):
    x, y = _clean_xy(x, y)
    return ax.scatter(_theta(x), y, s=25, alpha=0.8, label=label)


def _polar_bar(ax, x, y, label):
    x, y = _clean_xy(x, y)
    n = max(len(y), 1)
    theta = np.linspace(0, 2 * math.pi, n, endpoint=False)
    bars = ax.bar(theta, y, width=2 * math.pi / n * 0.9, alpha=0.75,
                  edgecolor="white", label=label)
    return ArtistGroup([bars], label)


def _radar(ax, x, y, label):
    x, y = _clean_xy(x, y)
    n = len(y)
    if n < 3:
        return None
    theta = np.linspace(0, 2 * math.pi, n, endpoint=False)
    tt = np.concatenate([theta, theta[:1]])
    yy = np.concatenate([y, y[:1]])
    color = _next_color(ax)
    line, = ax.plot(tt, yy, color=color, linewidth=1.8, marker="o",
                    markersize=4, label=label)
    fill, = ax.fill(tt, yy, color=color, alpha=0.2, label="_nolegend_")
    ax.set_xticks(theta)
    ax.set_xticklabels([f"{v:g}" for v in x])
    return ArtistGroup([line, fill], label)


def _line3d(ax, x, y, label):
    x, y = _clean_xy(x, y)
    depth = _slot(ax, label)
    line, = ax.plot(x, np.full_like(x, depth), y, linewidth=1.5,
                    label=label)
    return line


def _scatter3d(ax, x, y, label):
    x, y = _clean_xy(x, y)
    depth = _slot(ax, label)
    return ax.scatter(x, np.full_like(x, depth), y, s=18, label=label,
                      depthshade=True)


def _bar3d(ax, x, y, label):
    x, y = _clean_xy(x, y)
    depth = _slot(ax, label)
    step = (1.0 / _sample_rate(x)) if len(x) > 1 else 1.0
    color = _next_color(ax)
    col = ax.bar3d(x - 0.4 * step, np.full_like(x, depth) - 0.3,
                   np.zeros_like(y), 0.8 * step, 0.6, y, color=color,
                   shade=True, label=label)
    return col


def _grid(z):
    rows, cols = z.shape
    return np.meshgrid(np.arange(cols), np.arange(rows))


def _contour(ax, x, y, label):
    z = _matrix(y)
    if min(z.shape) < 2:
        return None
    cs = ax.contour(z, levels=10, cmap=_CMAP, linewidths=1.2)
    texts = ax.clabel(cs, inline=True, fontsize=7, fmt="%.3g")
    return ArtistGroup([cs] + list(texts), label)


def _contourf(ax, x, y, label):
    z = _matrix(y)
    if min(z.shape) < 2:
        return None
    filled = ax.contourf(z, levels=14, cmap=_CMAP)
    lines = ax.contour(z, levels=14, colors="k", linewidths=0.4,
                       alpha=0.5)
    return ArtistGroup([filled, lines], label)


def _pcolor(ax, x, y, label):
    z = _matrix(y)
    edges = "white" if max(z.shape) <= 15 else "face"
    mesh = ax.pcolormesh(z, cmap=_CMAP, shading="auto",
                         edgecolors=edges, linewidth=0.3)
    ax.set_aspect("auto")
    return mesh


def _quiver(ax, x, y, label):
    z = _matrix(y)
    if min(z.shape) < 2:
        return None
    gy, gx = np.gradient(z)
    X, Y = _grid(z)
    mag = np.hypot(gx, gy)
    back = ax.imshow(z, origin="lower", cmap="Greys", alpha=0.25,
                     aspect="auto")
    q = ax.quiver(X, Y, gx, gy, mag, cmap=_CMAP, angles="xy")
    return ArtistGroup([back, q], label)


def _stream(ax, x, y, label):
    z = _matrix(y)
    if min(z.shape) < 2:
        return None
    gy, gx = np.gradient(z)
    X, Y = _grid(z)
    mag = np.hypot(gx, gy)
    back = ax.imshow(z, origin="lower", cmap="Greys", alpha=0.25,
                     aspect="auto")
    st = ax.streamplot(X.astype(float), Y.astype(float), gx, gy,
                       color=mag, cmap=_CMAP, density=1.2,
                       linewidth=1.0)
    return ArtistGroup([back, st.lines, st.arrows], label)


def _wire(ax, x, y, label):
    z = _matrix(y)
    X, Y = _grid(z)
    step = max(1, max(z.shape) // 40)
    return ax.plot_wireframe(X, Y, z, rstride=step, cstride=step,
                             linewidth=0.7, color="#2b6cb0")


def _contour3d(ax, x, y, label):
    z = _matrix(y)
    if min(z.shape) < 2:
        return None
    X, Y = _grid(z)
    return ax.contour(X, Y, z, levels=20, cmap=_CMAP)


def _bars3d(ax, x, y, label):
    z = _matrix(y)
    X, Y = _grid(z)
    xs, ys, zs = X.ravel(), Y.ravel(), z.ravel()
    from matplotlib import colormaps
    span = (float(zs.max() - zs.min()) or 1.0) if len(zs) else 1.0
    colors = colormaps[_CMAP]((zs - zs.min()) / span) if len(zs) else None
    return ax.bar3d(xs - 0.35, ys - 0.35, np.zeros_like(zs),
                    0.7, 0.7, zs, color=colors, shade=True)


_DRAW = {
    "Area": _area, "Stacked Area": _stacked_area, "Smooth Line": _smooth,
    "Stairs": _stairs, "Log-Log": _scaled(True, True),
    "Semi-Log X": _scaled(True, False), "Semi-Log Y": _scaled(False, True),
    "Horizontal Bar": _hbar, "Lollipop": _lollipop,
    "Waterfall": _waterfall, "Pareto": _pareto, "Bubble": _bubble,
    "Hexbin": _hexbin, "2D Histogram": _hist2d, "Violin": _violin,
    "ECDF": _ecdf, "Cumulative Histogram": _cum_hist,
    "Density (KDE)": _kde, "Q-Q Plot": _qq, "Event Plot": _events,
    "Spectrogram": _specgram, "Power Spectrum": _psd,
    "Magnitude Spectrum": _spectrum("magnitude_spectrum"),
    "Phase Spectrum": _spectrum("phase_spectrum"),
    "Autocorrelation": _acorr, "Polar Line": _polar_line,
    "Polar Scatter": _polar_scatter, "Polar Bar": _polar_bar,
    "Radar": _radar, "3D Line": _line3d, "3D Scatter": _scatter3d,
    "3D Bar": _bar3d, "Contour": _contour, "Filled Contour": _contourf,
    "Pseudocolor": _pcolor, "Quiver (Gradient)": _quiver,
    "Streamlines": _stream, "3D Wireframe": _wire,
    "3D Contour": _contour3d, "3D Bars": _bars3d,
}
assert set(_DRAW) == set(NAMES)

#: A Material Design icon name (qtawesome ``mdi.<name>``) for each kind.
ICONS = {
    "Area": "chart-areaspline-variant", "Stacked Area": "chart-areaspline",
    "Smooth Line": "chart-bell-curve", "Stairs": "stairs",
    "Log-Log": "math-log", "Semi-Log X": "math-log",
    "Semi-Log Y": "math-log", "Horizontal Bar": "chart-gantt",
    "Lollipop": "chart-timeline-variant", "Waterfall": "chart-bar",
    "Pareto": "chart-bar", "Bubble": "chart-bubble",
    "Hexbin": "chart-scatter-plot-hexbin", "2D Histogram": "view-grid",
    "Violin": "chart-bell-curve", "ECDF": "chart-bell-curve-cumulative",
    "Cumulative Histogram": "chart-bell-curve-cumulative",
    "Density (KDE)": "chart-bell-curve", "Q-Q Plot": "chart-ppf",
    "Event Plot": "chart-timeline-variant", "Spectrogram": "waves",
    "Power Spectrum": "sine-wave", "Magnitude Spectrum": "sine-wave",
    "Phase Spectrum": "sine-wave", "Autocorrelation": "chart-histogram",
    "Polar Line": "chart-arc", "Polar Scatter": "chart-arc",
    "Polar Bar": "chart-donut-variant", "Radar": "radar",
    "3D Line": "axis-arrow", "3D Scatter": "cube-scan",
    "3D Bar": "cube-outline", "Contour": "chart-multiline",
    "Filled Contour": "chart-line-stacked", "Pseudocolor": "grid",
    "Quiver (Gradient)": "arrow-top-right", "Streamlines": "weather-windy",
    "3D Wireframe": "cube-outline", "3D Contour": "cube-scan",
    "3D Bars": "chart-bar",
}
