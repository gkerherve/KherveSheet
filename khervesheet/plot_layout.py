"""Publication layout tab — aggregate every chart in the workbook.

``CombinedLayoutTab`` is always pinned to the right of the sheet tabs.
It lays every (visible) chart out as a subplot of a single matplotlib
figure, giving real ``wspace``/``hspace`` control and one chosen figure
size, so the whole layout exports as one clean vector file — the natural
choice for a publication panel figure.

It reproduces the source charts exactly by replaying the same serialized
dict (``EmbeddedChart.to_dict``) through :func:`render_chart`, which reuses
the very static helpers the live charts use, so properties round-trip
identically.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import numpy as np

from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import (
    FigureCanvasQTAgg as FigureCanvas,
)
from matplotlib.collections import PathCollection

from PyQt5.QtCore import Qt, QSize, QPointF, QRectF
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor, QPen
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QFrame, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QSpinBox, QDoubleSpinBox,
    QComboBox, QScrollArea, QFileDialog, QToolButton,
)


# Publication figure-size presets: (label, width_mm, height_mm).
# "Custom…" must stay last — it is the sentinel with zero size.
_SIZE_PRESETS = [
    ("Nature single (89×66 mm)", 89, 66),
    ("Nature double (183×137 mm)", 183, 137),
    ("ACS single (83×63 mm)", 83, 63),
    ("ACS double (178×102 mm)", 178, 102),
    ("PNAS double (178×120 mm)", 178, 120),
    ("2-column wide (190×120 mm)", 190, 120),
    ("A4 landscape (250×170 mm)", 250, 170),
    ("A4 portrait (170×250 mm)", 170, 250),
    ("Full page (190×230 mm)", 190, 230),
    ("Letter landscape (240×180 mm)", 240, 180),
    ("Square (120×120 mm)", 120, 120),
    ("Large square (180×180 mm)", 180, 180),
    ("Custom…", 0, 0),
]

# How subplots are filled into the grid.
_FILL_ORDERS = [("By row", "row"), ("By column", "col")]

_MM_PER_IN = 25.4


def _glyph_icon(kind, size=24):
    """Hand-drawn toolbar glyph (pure QPainter, no qtawesome dependency).

    The Layout strip must show its icons even when qtawesome is not
    installed — ``icons.themed_icon`` returns an empty icon in that case.
    Drawing the glyphs directly guarantees they always render, exactly
    like the app's custom plot/shape glyphs do."""
    from . import icons
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    c = QColor(icons.active_icon_color())
    s = float(size)
    pw = max(1.4, s * 0.08)
    pen = QPen(c, pw, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    if kind == "plots":              # bulleted checklist
        for fy in (0.28, 0.50, 0.72):
            y = s * fy
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(s * 0.22, y), s * 0.055, s * 0.055)
            p.setPen(pen)
            p.drawLine(QPointF(s * 0.38, y), QPointF(s * 0.82, y))
    elif kind == "grid":             # 2×2 tiles
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        side = s * 0.30
        for fx in (0.16, 0.54):
            for fy in (0.16, 0.54):
                p.drawRoundedRect(
                    QRectF(s * fx, s * fy, side, side), 2.0, 2.0)
    elif kind == "margins":          # dashed page frame + inner content
        dpen = QPen(c, max(1.0, pw * 0.7))
        dpen.setStyle(Qt.DashLine)
        p.setPen(dpen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76))
        p.setPen(pen)
        p.drawRect(QRectF(s * 0.30, s * 0.30, s * 0.40, s * 0.40))
    elif kind == "size":             # diagonal resize arrows
        p.setPen(pen)
        p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.76, s * 0.76))
        p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.24, s * 0.44))
        p.drawLine(QPointF(s * 0.24, s * 0.24), QPointF(s * 0.44, s * 0.24))
        p.drawLine(QPointF(s * 0.76, s * 0.76), QPointF(s * 0.76, s * 0.56))
        p.drawLine(QPointF(s * 0.76, s * 0.76), QPointF(s * 0.56, s * 0.76))
    elif kind == "export":           # tray with an up-arrow
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(s * 0.20, s * 0.56), QPointF(s * 0.20, s * 0.82))
        p.drawLine(QPointF(s * 0.20, s * 0.82), QPointF(s * 0.80, s * 0.82))
        p.drawLine(QPointF(s * 0.80, s * 0.82), QPointF(s * 0.80, s * 0.56))
        p.drawLine(QPointF(s * 0.50, s * 0.64), QPointF(s * 0.50, s * 0.18))
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.34, s * 0.34))
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.66, s * 0.34))
    elif kind == "text":             # capital T
        p.setPen(pen)
        p.drawLine(QPointF(s * 0.24, s * 0.28), QPointF(s * 0.76, s * 0.28))
        p.drawLine(QPointF(s * 0.50, s * 0.28), QPointF(s * 0.50, s * 0.74))
    elif kind == "dashboard":        # outer frame + four corner tiles
        fpen = QPen(c, max(1.0, pw * 0.7))
        p.setPen(fpen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        side = s * 0.22
        for fx in (0.18, 0.60):
            for fy in (0.18, 0.60):
                p.drawRoundedRect(
                    QRectF(s * fx, s * fy, side, side), 1.5, 1.5)

    p.end()
    return QIcon(pm)


def _is_3d(d):
    """The projection the chart's first series needs (None = plain)."""
    from .core.chart_kinds import projection
    for s in d.get("series", []):
        return projection(s.get("plot_type", ""))
    return None


def collect_charts(workbook):
    """Return ``[(title, dict, sheet, chart), ...]`` for every chart across
    all sheets, carrying the source sheet widget and chart object so the
    layout can navigate back to them.

    Titles fall back to ``"<sheet> · plot N"`` when a chart has no
    title set, so list entries stay distinguishable.
    """
    from .sheet import SheetWidget
    out = []
    for i in range(workbook.tabs.count()):
        w = workbook.tabs.widget(i)
        if not isinstance(w, SheetWidget):
            continue
        sheet_name = workbook.tabs.tabText(i)
        for ci, chart in enumerate(getattr(w, "_charts", [])):
            try:
                d = chart.to_dict()
            except Exception:
                continue
            title = d.get("title") or f"{sheet_name} · plot {ci + 1}"
            out.append((title, d, w, chart))
    return out


class _ShimChart:
    """Duck-typed stand-in for ``EmbeddedChart``.

    The static render helpers in ``graph``/``axis_dialog``/``trendline``/
    ``general_properties`` only ever touch a handful of attributes
    (``_ax``, ``_figure``, ``_canvas``, ``_series`` …).  Pointing those at
    an arbitrary figure+axes lets us replay a chart without building a
    live, draggable widget."""

    def __init__(self, fig, ax, canvas):
        self._figure = fig
        self._ax = ax
        self._canvas = canvas
        self._series = []
        self._fill_artists = []
        self._trendlines = []
        self._axis_props = {}
        self._general_props = None
        self._sketch_on = False
        self._source_sheet = None
        self._x_col = None
        self._y_cols = []

    def _remove_fill(self, series_idx):
        keep = []
        for idx, artist in self._fill_artists:
            if idx == series_idx:
                try:
                    artist.remove()
                except Exception:
                    pass
            else:
                keep.append((idx, artist))
        self._fill_artists = keep


def _apply_series_visuals(shim, series):
    """Restore per-series line/marker colours, sizes, visibility and
    fills — mirrors ``EmbeddedChart.from_dict``'s artist-styling block."""
    from .graph import EmbeddedChart
    for i, sd in enumerate(series):
        if i >= len(shim._series):
            break
        artist = shim._series[i].get("artist")
        if artist is not None:
            is_scatter = isinstance(artist, PathCollection)
            if is_scatter:
                if "color" in sd or "markerfacecolor" in sd:
                    c = sd.get("markerfacecolor", sd.get("color"))
                    try:
                        artist.set_facecolors(c)
                    except Exception:
                        pass
                if "markeredgecolor" in sd:
                    try:
                        artist.set_edgecolors(sd["markeredgecolor"])
                    except Exception:
                        pass
                if "markersize" in sd:
                    try:
                        artist.set_sizes([sd["markersize"] ** 2])
                    except Exception:
                        pass
                if "marker" in sd:
                    mk = sd["marker"]
                    shim._series[i]["marker"] = mk
                    if mk != "None":
                        from matplotlib.markers import MarkerStyle
                        marker = MarkerStyle(mk)
                        path = marker.get_path().transformed(
                            marker.get_transform())
                        artist.set_paths([path])
            else:
                if "linestyle" in sd and hasattr(artist, 'set_linestyle'):
                    artist.set_linestyle(sd["linestyle"])
                if "linewidth" in sd and hasattr(artist, 'set_linewidth'):
                    artist.set_linewidth(sd["linewidth"])
                if "color" in sd and hasattr(artist, 'set_color'):
                    artist.set_color(sd["color"])
                if "marker" in sd and hasattr(artist, 'set_marker'):
                    mk = sd["marker"]
                    artist.set_marker(mk if mk != "None" else "")
                if "markersize" in sd and hasattr(artist, 'set_markersize'):
                    artist.set_markersize(sd["markersize"])
                if "markerfacecolor" in sd and hasattr(
                        artist, 'set_markerfacecolor'):
                    artist.set_markerfacecolor(sd["markerfacecolor"])
                if "markeredgecolor" in sd and hasattr(
                        artist, 'set_markeredgecolor'):
                    artist.set_markeredgecolor(sd["markeredgecolor"])
            if sd.get("visible") is False and hasattr(artist, 'set_visible'):
                artist.set_visible(False)
        fm = sd.get("fill_mode", "none")
        if fm != "none":
            try:
                EmbeddedChart.apply_fill(
                    shim, i, fm, sd.get("fill_target", 0),
                    sd.get("fill_color", "#1f77b4"),
                    sd.get("fill_alpha", 0.3))
            except Exception:
                pass


def _apply_legend(ax, d, shim):
    """Restore the legend exactly as ``from_dict`` does."""
    leg_font = d.get("legend_font")
    leg_size = d.get("legend_size", 8)
    leg_visible = d.get("legend_visible", True)
    lp = d.get("legend_props", {})
    if not leg_visible:
        leg = ax.get_legend()
        if leg:
            leg.remove()
        return
    prop = {"family": leg_font or "sans-serif", "size": leg_size}
    if lp.get("bold"):
        prop["weight"] = "bold"
    if lp.get("italic"):
        prop["style"] = "italic"
    kw = {
        "loc": "best", "prop": prop,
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
        "borderpad": lp.get("borderpad", 0.4),
    }
    title = lp.get("title")
    if title:
        kw["title"] = title
    leg = ax.legend(**kw)
    if leg:
        lc = lp.get("label_color", "#000000")
        for t in leg.get_texts():
            t.set_color(lc)
        fp = leg.get_frame()
        if fp:
            fp.set_edgecolor(lp.get("edge_color", "#cccccc"))
            fp.set_facecolor(lp.get("face_color", "#ffffff"))
    if lp:
        shim._legend_props = dict(lp)


def render_chart(fig, ax, d):
    """Replay a serialized chart dict onto ``fig``/``ax`` so the result is
    visually identical to the source ``EmbeddedChart``."""
    from .graph import EmbeddedChart
    from .axis_dialog import AxisPropertiesDialog

    shim = _ShimChart(fig, ax, fig.canvas)
    series = d.get("series", [])

    for s in series:
        x = np.array(s["x"])
        y = np.array(s["y"])
        artist = EmbeddedChart._plot_one(
            ax, x, y, s["label"], s["plot_type"])
        shim._series.append({
            "x": x, "y": y, "label": s["label"],
            "plot_type": s["plot_type"], "artist": artist,
        })

    ax.set_title(d.get("title", ""))
    ax.set_xlabel(d.get("xlabel", "X"))
    ax.set_ylabel(d.get("ylabel", "Y"))

    top_lbl = d.get("top_label", "")
    right_lbl = d.get("right_label", "")
    if top_lbl:
        shim._top_label_text = top_lbl
        AxisPropertiesDialog._set_secondary_label(
            shim, "top", top_lbl, {"fontsize": 10})
    if right_lbl:
        shim._right_label_text = right_lbl
        AxisPropertiesDialog._set_secondary_label(
            shim, "right", right_lbl, {"fontsize": 10})

    axis_props = d.get("axis_props")
    if axis_props:
        shim._axis_props = axis_props
        for direction, st in axis_props.items():
            try:
                AxisPropertiesDialog._apply_dir_static(shim, direction, st)
            except Exception:
                pass
    else:
        try:
            ax.set_xscale(d.get("xscale", "linear"))
            ax.set_yscale(d.get("yscale", "linear"))
        except ValueError:
            pass
        ax.grid(d.get("grid", False))

    _apply_series_visuals(shim, series)
    for sd, sh in zip(series, shim._series):
        if sd.get("xerr") is not None or sd.get("yerr") is not None:
            sh["xerr"], sh["yerr"] = sd.get("xerr"), sd.get("yerr")
            EmbeddedChart.draw_errorbars(ax, sh)
    _apply_legend(ax, d, shim)

    tl_list = d.get("trendlines", [])
    if tl_list:
        from .trendline import TrendlineInfo, restore_trendline
        for td in tl_list:
            try:
                info = TrendlineInfo.from_dict(td)
                restore_trendline(shim, info)
                shim._trendlines.append(info)
            except Exception:
                pass

    gp = d.get("general_props")
    if gp:
        from .general_properties import apply_general_state
        try:
            apply_general_state(shim, gp)
        except Exception:
            pass

    # Annotations (text / arrow / line).
    for ad in d.get("annotations", []):
        try:
            _render_annotation(ax, ad)
        except Exception:
            pass

    return shim


def _render_annotation(ax, ad):
    """Replay a single serialized annotation dict onto *ax*."""
    atype = ad.get("type")
    if atype == "text":
        fs = ad.get("fontsize", 10)
        fw = ad.get("fontweight", "normal")
        fst = ad.get("fontstyle", "normal")
        tc = ad.get("color", "black")
        rot = ad.get("rotation", 0)
        bs = ad.get("bbox_style", "round")
        bfc = ad.get("bbox_fc", "wheat")
        ba = ad.get("bbox_alpha", 0.8)
        ax.annotate(
            ad["text"], xy=tuple(ad["xy"]),
            xytext=tuple(ad["xy"]),
            fontsize=fs, fontweight=fw, fontstyle=fst,
            color=tc, rotation=rot,
            ha='center', va='center',
            bbox=dict(boxstyle=f'{bs},pad=0.3', fc=bfc, alpha=ba))
    elif atype == "arrow":
        ac = ad.get("arrow_color", "black")
        alw = ad.get("arrow_lw", 1.5)
        als = ad.get("arrow_ls", "-")
        astyle = ad.get("arrow_style", "->")
        text = ad.get("text", "")
        ax.annotate(
            text, xy=tuple(ad["xy"]),
            xytext=tuple(ad.get("xytext", ad["xy"])),
            fontsize=9,
            arrowprops=dict(arrowstyle=astyle, color=ac,
                            lw=alw, linestyle=als),
            bbox=dict(boxstyle='round,pad=0.2', fc='white',
                      alpha=0.7)
            if text.strip() else None)
    elif atype == "line":
        if "xy" in ad and "xytext" in ad:
            ac = ad.get("arrow_color", "black")
            alw = ad.get("arrow_lw", 1.5)
            als = ad.get("arrow_ls", "-")
            ax.annotate(
                "", xy=tuple(ad["xy"]),
                xytext=tuple(ad["xytext"]),
                arrowprops=dict(arrowstyle='-', color=ac,
                                lw=alw, linestyle=als))
        else:
            # Legacy axhline/axvline.
            dirn = ad.get("direction", "horizontal")
            val = ad.get("value", 0)
            if dirn == "horizontal":
                ax.axhline(val, color='red', ls='--', lw=1.2)
            else:
                ax.axvline(val, color='red', ls='--', lw=1.2)


class _BaseLayoutTab(QWidget):
    """Shared scaffolding for the two layout tabs: a left control panel
    (plot list + reorder + grid/spacing/size controls) and a right
    content area that each subclass fills in."""

    _size_group_label = "Figure size"

    def __init__(self, workbook):
        super().__init__()
        self._workbook = workbook
        self._items = []          # [{title, dict, visible}]
        self._pending_plots = []  # deferred visibility from apply_settings
        self._suspend = False     # block re-render while repopulating
        self._shapes = []         # EmbeddedShapes drawn over the panel
        self._undo_stack = None   # set by MainWindow._wire_undo_to_sheets

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        strip = self._build_controls()
        row.addWidget(strip)
        row.addWidget(self._build_content(), stretch=1)

        # The ribbon's Layout tab carries every control now; the strip
        # and its cards stay hidden, their widgets holding the settings
        # the panel renders from and saves.
        strip.hide()
        self._STRIP_W = 0

    # "Show all" mode pins cards in two stacked columns: the left column
    # runs top-to-bottom, the right column holds Plots then Insert.
    _LEFT_STACK = ("arrange", "margins", "size")
    _RIGHT_STACK = ("plots", "insert")
    _PINNED = _LEFT_STACK + _RIGHT_STACK
    _CARD_W = 200             # panel width (px)
    _STRIP_W = 40

    # ── Controls: a vertical icon strip with ribbon-style flyouts ─────
    def _build_controls(self):
        from . import icons
        self._show_all = False
        self._cards = {}        # key -> floating QFrame
        self._buttons = {}      # key -> QToolButton

        strip = QFrame()
        strip.setObjectName("layoutToolStrip")
        strip.setFrameShape(QFrame.NoFrame)
        strip.setFixedWidth(self._STRIP_W)
        v = QVBoxLayout(strip)
        v.setContentsMargins(4, 6, 4, 6)
        v.setSpacing(4)

        # One reusable card per group: a floating child widget (not a
        # menu/popup) so the combo and spin boxes inside behave normally.
        # Used both as a single anchored flyout and pinned in a corner.
        group_specs = [
            ("plots", _glyph_icon("plots"), "Plots",
             self._build_plots_panel()),
            ("arrange", _glyph_icon("grid"), "Arrangement",
             self._build_arrange_panel()),
            ("margins", _glyph_icon("margins"), "Outer margins",
             self._build_margins_panel()),
            ("size", _glyph_icon("size"), self._size_group_label,
             self._build_size_panel()),
        ]
        for key, icon, title, panel in group_specs:
            self._cards[key] = self._make_card(title, panel)
            btn = self._flyout_button(icon, title, key)
            self._buttons[key] = btn
            v.addWidget(btn, alignment=Qt.AlignHCenter)

        # "Show all" pin toggle — pins the four group cards in the corners.
        self._pin_btn = QToolButton()
        self._pin_btn.setIcon(_glyph_icon("dashboard"))
        self._pin_btn.setIconSize(QSize(20, 20))
        self._pin_btn.setFixedSize(30, 30)
        self._pin_btn.setAutoRaise(True)
        self._pin_btn.setCheckable(True)
        self._pin_btn.setToolTip("Show all panels (pinned in the corners)")
        self._pin_btn.toggled.connect(self._set_show_all)
        v.addWidget(self._pin_btn, alignment=Qt.AlignHCenter)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        v.addWidget(line)

        # Insert card (single flyout only; not part of the corner set).
        self._cards["insert"] = self._make_card(
            "Insert shape", self._build_insert_panel())
        ins_btn = self._flyout_button(
            icons.shapes_button_icon(24), "Insert shape", "insert")
        self._buttons["insert"] = ins_btn
        v.addWidget(ins_btn, alignment=Qt.AlignHCenter)

        v.addStretch(1)

        export = QToolButton()
        export.setIcon(_glyph_icon("export"))
        export.setIconSize(QSize(20, 20))
        export.setFixedSize(30, 30)
        export.setAutoRaise(True)
        export.setToolTip("Export the layout to SVG / PDF / PNG")
        export.clicked.connect(self._export)
        v.addWidget(export, alignment=Qt.AlignHCenter)

        return strip

    def _make_card(self, title, panel):
        card = QFrame(self)
        card.setObjectName("layoutFlyout")
        card.setFixedWidth(self._CARD_W)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(10, 8, 10, 10)
        cv.setSpacing(6)
        lbl = QLabel(title)
        lbl.setObjectName("layoutFlyoutTitle")
        lbl.setStyleSheet("font-weight:bold;")
        cv.addWidget(lbl)
        cv.addWidget(panel)
        card.hide()
        return card

    def _flyout_button(self, icon, title, key):
        btn = QToolButton()
        btn.setIcon(icon)
        btn.setIconSize(QSize(20, 20))
        btn.setFixedSize(30, 30)
        btn.setAutoRaise(True)
        btn.setCheckable(True)
        btn.setToolTip(title)
        btn.clicked.connect(
            lambda _=False, b=btn, k=key: self._toggle_card(b, k))
        return btn

    def _toggle_card(self, btn, key):
        card = self._cards[key]
        if not btn.isChecked():
            card.hide()
            return
        for k, b in self._buttons.items():
            if b is not btn and b is not self._pin_btn:
                b.setChecked(False)
        for k, c in self._cards.items():
            if c is not card:
                c.hide()
        card.adjustSize()
        card.move(self._STRIP_W + 8, 8)
        card.show()
        card.raise_()

    def _set_show_all(self, on):
        self._show_all = on
        # While pinned, the per-group buttons are inert (use the cards).
        for key in self._PINNED:
            self._buttons[key].setEnabled(not on)
            if on:
                self._buttons[key].setChecked(False)
        if on:
            self._position_pinned_cards()
            for key in self._PINNED:
                self._cards[key].show()
                self._cards[key].raise_()
        else:
            for key in self._PINNED:
                self._cards[key].hide()

    def _position_pinned_cards(self):
        """Two stacked columns: left runs top-to-bottom (Arrangement,
        Margins, Size); right holds Plots then Insert."""
        if not getattr(self, "_cards", None):
            return
        w = self.width()
        m, gap = 8, 10
        left_x = self._STRIP_W + m
        right_x = max(left_x, w - self._CARD_W - m)
        for stack, x in ((self._LEFT_STACK, left_x),
                         (self._RIGHT_STACK, right_x)):
            y = m
            for key in stack:
                card = self._cards[key]
                card.adjustSize()
                card.move(x, y)
                y += card.height() + gap

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if getattr(self, "_show_all", False):
            self._position_pinned_cards()

    def showEvent(self, ev):
        super().showEvent(ev)
        if getattr(self, "_show_all", False):
            self._position_pinned_cards()
            for key in self._PINNED:
                self._cards[key].raise_()

    def _build_plots_panel(self):
        panel = QWidget()
        lv = QVBoxLayout(panel)
        lv.setContentsMargins(0, 0, 0, 0)
        self._list = QListWidget()
        self._list.setMaximumHeight(180)
        self._list.itemChanged.connect(self._on_item_changed)
        lv.addWidget(self._list)
        row = QHBoxLayout()
        up = QPushButton("↑")
        up.setToolTip("Move selected plot up")
        up.clicked.connect(lambda: self._move_selected(-1))
        down = QPushButton("↓")
        down.setToolTip("Move selected plot down")
        down.clicked.connect(lambda: self._move_selected(1))
        refresh = QPushButton("Refresh")
        refresh.setToolTip("Re-collect plots from all sheets")
        refresh.clicked.connect(self.rebuild_from_workbook)
        row.addWidget(up)
        row.addWidget(down)
        row.addStretch()
        row.addWidget(refresh)
        lv.addLayout(row)
        return panel

    def _build_arrange_panel(self):
        panel = QWidget()
        gform = QFormLayout(panel)
        gform.setContentsMargins(0, 0, 0, 0)
        self._cols = QSpinBox()
        self._cols.setRange(1, 8)
        self._cols.setValue(2)
        self._cols.valueChanged.connect(self._render)
        gform.addRow("Columns per row:", self._cols)
        self._fill_order = QComboBox()
        for label, _val in _FILL_ORDERS:
            self._fill_order.addItem(label)
        self._fill_order.currentIndexChanged.connect(self._render)
        gform.addRow("Fill order:", self._fill_order)
        self._wspace = QDoubleSpinBox()
        self._wspace.setRange(0.0, 2.0)
        self._wspace.setSingleStep(0.05)
        self._wspace.setValue(0.3)
        self._wspace.valueChanged.connect(self._render)
        gform.addRow("Horizontal gap:", self._wspace)
        self._hspace = QDoubleSpinBox()
        self._hspace.setRange(0.0, 2.0)
        self._hspace.setSingleStep(0.05)
        self._hspace.setValue(0.3)
        self._hspace.valueChanged.connect(self._render)
        gform.addRow("Vertical gap:", self._hspace)
        return panel

    def _build_margins_panel(self):
        panel = QWidget()
        mform = QFormLayout(panel)
        mform.setContentsMargins(0, 0, 0, 0)
        self._m_left = self._margin_spin(0.10)
        mform.addRow("Left:", self._m_left)
        self._m_right = self._margin_spin(0.97)
        mform.addRow("Right:", self._m_right)
        self._m_top = self._margin_spin(0.94)
        mform.addRow("Top:", self._m_top)
        self._m_bottom = self._margin_spin(0.10)
        mform.addRow("Bottom:", self._m_bottom)
        return panel

    def _build_size_panel(self):
        panel = QWidget()
        sform = QFormLayout(panel)
        sform.setContentsMargins(0, 0, 0, 0)
        self._size_preset = QComboBox()
        for label, _w, _h in _SIZE_PRESETS:
            self._size_preset.addItem(label)
        self._size_preset.currentIndexChanged.connect(self._on_preset)
        sform.addRow("Preset:", self._size_preset)
        self._width_mm = QDoubleSpinBox()
        self._width_mm.setRange(20, 600)
        self._width_mm.setValue(183)
        self._width_mm.setSuffix(" mm")
        self._width_mm.valueChanged.connect(self._render)
        sform.addRow("Width:", self._width_mm)
        self._height_mm = QDoubleSpinBox()
        self._height_mm.setRange(20, 600)
        self._height_mm.setValue(137)
        self._height_mm.setSuffix(" mm")
        self._height_mm.valueChanged.connect(self._render)
        sform.addRow("Height:", self._height_mm)
        self._dpi = QSpinBox()
        self._dpi.setRange(72, 1200)
        self._dpi.setValue(300)
        self._dpi.valueChanged.connect(self._render)
        sform.addRow("DPI:", self._dpi)
        return panel

    def _build_insert_panel(self):
        from . import icons
        from .shape_gallery import ShapeGalleryMenu
        panel = QWidget()
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(4)
        tools = [
            ("line", "Line", icons.shape_icon("line", 22)),
            ("arrow", "Arrow", icons.shape_icon("arrow", 22)),
            ("rectangle", "Rectangle", icons.shape_icon("rectangle", 22)),
            ("textbox", "Text box", _glyph_icon("text", 22)),
        ]
        for key, label, icon in tools:
            b = QPushButton(icon, "  " + label)
            b.setStyleSheet("text-align:left; padding:4px 8px;")
            b.clicked.connect(
                lambda _=False, k=key: self.insert_shape(k))
            pv.addWidget(b)
        more = QPushButton("  More shapes…")
        more.setStyleSheet("text-align:left; padding:4px 8px;")
        self._gallery_menu = ShapeGalleryMenu(self.insert_shape, more)
        more.setMenu(self._gallery_menu)
        pv.addWidget(more)
        return panel

    def _margin_spin(self, value):
        sb = QDoubleSpinBox()
        sb.setRange(0.0, 1.0)
        sb.setSingleStep(0.01)
        sb.setDecimals(2)
        sb.setValue(value)
        sb.valueChanged.connect(self._render)
        return sb

    def _on_preset(self, idx):
        if idx < 0 or idx >= len(_SIZE_PRESETS):
            return
        _label, w, h = _SIZE_PRESETS[idx]
        if w and h:
            prev = self._suspend
            self._suspend = True
            self._width_mm.setValue(w)
            self._height_mm.setValue(h)
            self._suspend = prev
            if not prev:
                self._render()

    # ── Settings (persisted in the .ksheet file) ─────────────────────
    def get_settings(self):
        return {
            "cols": self._cols.value(),
            "fill_order": self._fill_order.currentIndex(),
            "wspace": self._wspace.value(),
            "hspace": self._hspace.value(),
            "margins": {
                "left": self._m_left.value(),
                "right": self._m_right.value(),
                "top": self._m_top.value(),
                "bottom": self._m_bottom.value(),
            },
            "size_preset": self._size_preset.currentIndex(),
            "width_mm": self._width_mm.value(),
            "height_mm": self._height_mm.value(),
            "dpi": self._dpi.value(),
            "shapes": [s.to_dict() for s in self._shapes],
            "plots": [{"title": it["title"], "visible": it["visible"]}
                      for it in self._items],
        }

    def apply_settings(self, st):
        if not st:
            return
        self._suspend = True
        try:
            self._cols.setValue(int(st.get("cols", self._cols.value())))
            self._fill_order.setCurrentIndex(int(st.get("fill_order", 0)))
            self._wspace.setValue(
                float(st.get("wspace", self._wspace.value())))
            self._hspace.setValue(
                float(st.get("hspace", self._hspace.value())))
            m = st.get("margins", {})
            self._m_left.setValue(float(m.get("left", self._m_left.value())))
            self._m_right.setValue(
                float(m.get("right", self._m_right.value())))
            self._m_top.setValue(float(m.get("top", self._m_top.value())))
            self._m_bottom.setValue(
                float(m.get("bottom", self._m_bottom.value())))
            self._size_preset.setCurrentIndex(
                int(st.get("size_preset", self._size_preset.currentIndex())))
            self._width_mm.setValue(
                float(st.get("width_mm", self._width_mm.value())))
            self._height_mm.setValue(
                float(st.get("height_mm", self._height_mm.value())))
            self._dpi.setValue(int(st.get("dpi", self._dpi.value())))
        finally:
            self._suspend = False
        self._restore_shapes(st.get("shapes", []))
        # Defer plot visibility/order — _items is empty until the first
        # rebuild_from_workbook() call (triggered when the tab is shown).
        self._pending_plots = st.get("plots", [])
        self._apply_pending_plots()
        self._render()
        _notify_ribbon(self)

    def _restore_shapes(self, shape_dicts):
        from .shapes import EmbeddedShape
        for s in self._shapes:
            s.hide()
            s.setParent(None)
            s.deleteLater()
        self._shapes = []
        for sd in shape_dicts:
            try:
                shp = EmbeddedShape.from_dict(sd, self._canvas)
            except Exception:
                continue
            shp.show()
            self._shapes.append(shp)

    def _apply_pending_plots(self):
        """Apply deferred plot visibility/order if items exist."""
        pending = getattr(self, "_pending_plots", [])
        if not pending or not self._items:
            return
        lookup = {p["title"]: p["visible"] for p in pending}
        order = {p["title"]: i for i, p in enumerate(pending)}
        for it in self._items:
            if it["title"] in lookup:
                it["visible"] = lookup[it["title"]]
        self._items.sort(
            key=lambda it: order.get(it["title"], len(order)))
        self._repopulate_list()
        self._pending_plots = []

    # ── Plot list model ─────────────────────────────────────────────
    def rebuild_from_workbook(self):
        from collections import defaultdict
        collected = collect_charts(self._workbook)
        buckets = defaultdict(list)
        for t, d, sheet, chart in collected:
            buckets[t].append((d, sheet, chart))
        consumed = defaultdict(int)
        new_items = []

        def _item(title, entry, visible):
            d, sheet, chart = entry
            return {"title": title, "dict": d, "visible": visible,
                    "sheet": sheet, "chart": chart}

        # Preserve the user's existing order / visibility where titles match.
        for it in self._items:
            t = it["title"]
            lst = buckets.get(t, [])
            if consumed[t] < len(lst):
                new_items.append(_item(t, lst[consumed[t]], it["visible"]))
                consumed[t] += 1
        # Append any newly-created charts.
        for t, lst in buckets.items():
            while consumed[t] < len(lst):
                new_items.append(_item(t, lst[consumed[t]], True))
                consumed[t] += 1
        self._items = new_items
        self._apply_pending_plots()
        self._repopulate_list()
        self._render()
        _notify_ribbon(self)

    def _repopulate_list(self):
        self._suspend = True
        self._list.clear()
        for it in self._items:
            li = QListWidgetItem(it["title"])
            li.setFlags(li.flags() | Qt.ItemIsUserCheckable)
            li.setCheckState(Qt.Checked if it["visible"] else Qt.Unchecked)
            self._list.addItem(li)
        self._suspend = False

    def _on_item_changed(self, item):
        if self._suspend:
            return
        row = self._list.row(item)
        if 0 <= row < len(self._items):
            self._items[row]["visible"] = (
                item.checkState() == Qt.Checked)
            self._render()

    def _move_selected(self, delta):
        row = self._list.currentRow()
        new = row + delta
        if row < 0 or new < 0 or new >= len(self._items):
            return
        self._items[row], self._items[new] = (
            self._items[new], self._items[row])
        self._repopulate_list()
        self._list.setCurrentRow(new)
        self._render()

    def _visible_items(self):
        return [it for it in self._items if it["visible"]]

    def _figsize_in(self):
        return (self._width_mm.value() / _MM_PER_IN,
                self._height_mm.value() / _MM_PER_IN)

    # ── Shapes overlaid on the panel ─────────────────────────────────
    def overlay_host(self):
        """Shapes float as children of the figure canvas, so they stay
        pinned over the panel as the window scrolls/resizes."""
        return self._canvas

    def insert_shape(self, shape_type="rectangle"):
        """Create an EmbeddedShape over the panel (undoable).

        ``"textbox"`` is a borderless, fill-less rectangle that drops
        straight into inline text editing."""
        from .shapes import EmbeddedShape, InsertShapeCmd
        textbox = (shape_type == "textbox")
        key = "rectangle" if textbox else shape_type
        shape = EmbeddedShape(key, self._canvas)
        if textbox:
            shape._fill_color = None
            shape._outline_width = 0.0
        offset = len(self._shapes) * 24
        shape.move(40 + offset, 40 + offset)
        shape.show()
        shape.raise_()
        self._shapes.append(shape)
        if self._undo_stack is not None:
            self._undo_stack.push(
                InsertShapeCmd(self, shape, "Insert Shape"))
        if textbox:
            shape._begin_inline_edit()

    # ── To be implemented by subclasses ─────────────────────────────
    def _build_content(self):
        raise NotImplementedError

    def _render(self):
        raise NotImplementedError

    def _export(self):
        raise NotImplementedError


# Screen-only decoration of the Layout tab: none of this is part of the
# matplotlib figure, so savefig never sees it.
_PASTEBOARD_MARGIN = 24


def _pasteboard_color():
    from .theme import is_dark
    return QColor("#3a3a3a") if is_dark() else QColor("#e6e6e6")


def _figure_edge_color():
    from .theme import is_dark
    return QColor("#9a9a9a") if is_dark() else QColor("#8a8a8a")


class _FramedCanvas(FigureCanvas):
    """The layout's figure canvas with its edge outlined, so the whole
    Figure Size area (margins included) reads as a sheet."""

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p = QPainter(self)
        pen = QPen(_figure_edge_color())
        pen.setWidth(1)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()


class _Pasteboard(QWidget):
    """Grey surround that centres the canvas with a margin on every side,
    so the figure's edge stays visible even when it is scrolled."""

    def __init__(self, canvas):
        super().__init__()
        m = _PASTEBOARD_MARGIN
        outer = QVBoxLayout(self)
        outer.setContentsMargins(m, m, m, m)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        row.addWidget(canvas)
        row.addStretch(1)
        outer.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), _pasteboard_color())
        p.end()


class CombinedLayoutTab(_BaseLayoutTab):
    """All charts as subplots of one figure — a single exportable panel."""

    _size_group_label = "Figure size (whole panel)"

    def _build_content(self):
        self._figure = Figure(figsize=(7.2, 5.4), dpi=100)
        self._canvas = _FramedCanvas(self._figure)
        # Clicking empty canvas (not a shape) clears the shape selection,
        # so a deselected shape's handles/box don't linger.
        self._canvas.installEventFilter(self)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        # The figure sits on a grey pasteboard, like a page in a page-layout
        # view, so its limits show. The canvas keeps its chosen (fixed) size;
        # the pasteboard fills the viewport and centres it.
        scroll.setWidgetResizable(True)
        scroll.setWidget(_Pasteboard(self._canvas))
        self._scroll = scroll
        # Double-clicking a subplot jumps to its source sheet + chart.
        self._ax_items = {}
        self._canvas.mpl_connect("button_press_event", self._on_plot_click)
        return scroll

    def _on_plot_click(self, event):
        it = self._ax_items.get(event.inaxes)
        if it is None:
            return
        if getattr(event, "dblclick", False):
            self._open_source_plot(it)
            return
        # A click picks the plot for the ribbon's Earlier / Later.
        if it in self._items:
            self._list.setCurrentRow(self._items.index(it))
            _notify_ribbon(self)

    def _open_source_plot(self, item):
        """Switch to the chart's source sheet and select it."""
        sheet = item.get("sheet")
        chart = item.get("chart")
        wb = self._workbook
        if sheet is not None and wb.tabs.indexOf(sheet) >= 0:
            wb.tabs.setCurrentWidget(sheet)
        if chart is None or sheet is None:
            return
        if chart not in getattr(sheet, "_charts", []):
            return  # stale (chart was deleted) — Refresh will fix it
        for c in getattr(sheet, "_charts", []):
            if getattr(c, "_selected", False) and c is not chart:
                c._selected = False
                c.update()
        chart._selected = True
        chart.raise_()
        chart.update()

    def eventFilter(self, obj, ev):
        from PyQt5.QtCore import QEvent
        if (obj is getattr(self, "_canvas", None)
                and ev.type() == QEvent.MouseButtonPress):
            from . import overlay
            overlay.deselect_all(self)
        return super().eventFilter(obj, ev)

    def _render(self):
        if self._suspend:
            return
        fig = self._figure
        fig.clear()
        self._ax_items = {}
        items = self._visible_items()
        w_in, h_in = self._figsize_in()
        fig.set_size_inches(w_in, h_in)
        # Show on screen at a viewable scale; export uses full DPI.
        # Fixed (not minimum) so the panel keeps its size when the window
        # is resized rather than stretching to fill the viewport.
        self._canvas.setFixedSize(int(w_in * 96), int(h_in * 96))
        if not items:
            ax = fig.add_subplot(111)
            ax.text(0.5, 0.5, "No plots yet — create charts in the sheets,\n"
                    "then press Refresh.", ha="center", va="center",
                    transform=ax.transAxes, color="#888888")
            ax.axis("off")
            self._canvas.draw_idle()
            return
        n = len(items)
        cols = min(self._cols.value(), n)
        rows = (n + cols - 1) // cols
        order = _FILL_ORDERS[self._fill_order.currentIndex()][1]
        for i, it in enumerate(items):
            d = it["dict"]
            if order == "col":
                pos = (i % rows) * cols + (i // rows) + 1
            else:
                pos = i + 1
            kw = {"projection": _is_3d(d)} if _is_3d(d) else {}
            ax = fig.add_subplot(rows, cols, pos, **kw)
            self._ax_items[ax] = it
            try:
                render_chart(fig, ax, d)
            except Exception:
                ax.text(0.5, 0.5, "render error", ha="center",
                        va="center", transform=ax.transAxes)
        fig.subplots_adjust(
            left=self._m_left.value(), right=self._m_right.value(),
            top=self._m_top.value(), bottom=self._m_bottom.value(),
            wspace=self._wspace.value(), hspace=self._hspace.value())
        self._canvas.draw_idle()

    def _export(self):
        if not self._visible_items() and not self._shapes:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Layout", "",
            "SVG (*.svg);;PDF (*.pdf);;PNG (*.png)")
        if not path:
            return
        fmt = path.rsplit(".", 1)[-1].lower()
        # Bake the overlay shapes into the figure as vector artists so they
        # appear in the exported file, then strip them back off afterward
        # (the interactive Qt shapes stay the on-screen source of truth).
        baked = _bake_shapes(self._figure, self._canvas, self._shapes)
        try:
            try:
                self._figure.savefig(path, format=fmt, dpi=self._dpi.value())
            except Exception:
                self._figure.savefig(path, dpi=self._dpi.value())
        finally:
            for art in baked:
                try:
                    art.remove()
                except Exception:
                    pass
            self._canvas.draw_idle()


def _bake_shapes(fig, canvas, shapes):
    """Add matplotlib artists mirroring each overlay *shape* onto *fig*,
    placed in figure-fraction coordinates so they line up with the panel.

    Returns the list of added artists so the caller can remove them after
    saving.  Rich-text (HTML) runs are flattened to plain text — matplotlib
    cannot render arbitrary HTML.
    """
    from matplotlib import patches, lines
    from matplotlib.transforms import Affine2D
    from . import shape_defs

    W = max(1, canvas.width())
    H = max(1, canvas.height())
    added = []

    for sh in shapes:
        st = sh._shape_type
        x0 = sh.x() / W
        x1 = (sh.x() + sh.width()) / W
        y_top = 1.0 - sh.y() / H
        y_bot = 1.0 - (sh.y() + sh.height()) / H
        w = x1 - x0
        h = y_top - y_bot
        cx, cy = (x0 + x1) / 2.0, (y_bot + y_top) / 2.0

        edge = sh._outline_color or "#000000"
        lw = max(0.4, float(sh._outline_width) * 0.75)
        face = sh._fill_color if (sh._fill_color and not
                                  shape_defs.is_line(st)) else "none"

        tf = fig.transFigure
        if sh._rotation:
            tf = Affine2D().rotate_deg_around(
                cx, cy, -float(sh._rotation)) + fig.transFigure

        artists = []
        if getattr(sh, "_is_segment", lambda: False)():
            # Free two-endpoint line/arrow: map its actual endpoints.
            e1x = (sh.x() + sh._lp1.x()) / W
            e1y = 1.0 - (sh.y() + sh._lp1.y()) / H
            e2x = (sh.x() + sh._lp2.x()) / W
            e2y = 1.0 - (sh.y() + sh._lp2.y()) / H
            if st in ("arrow", "double_arrow"):
                style = "<|-|>" if st == "double_arrow" else "-|>"
                artists.append(patches.FancyArrowPatch(
                    (e1x, e1y), (e2x, e2y), transform=fig.transFigure,
                    arrowstyle=style, mutation_scale=14,
                    color=edge, lw=lw, shrinkA=0, shrinkB=0))
            else:
                artists.append(lines.Line2D(
                    [e1x, e2x], [e1y, e2y], transform=fig.transFigure,
                    color=edge, lw=lw))
        elif shape_defs.is_line(st):
            if st == "arrow":
                artists.append(patches.FancyArrowPatch(
                    (x0, cy), (x1, cy), transform=tf,
                    arrowstyle="-|>", mutation_scale=14,
                    color=edge, lw=lw, shrinkA=0, shrinkB=0))
            else:
                artists.append(lines.Line2D(
                    [x0, x1], [cy, cy], transform=tf,
                    color=edge, lw=lw))
        elif st == "oval":
            artists.append(patches.Ellipse(
                (cx, cy), w, h, transform=tf,
                facecolor=face, edgecolor=edge,
                lw=lw if sh._outline_width > 0 else 0))
        elif st == "triangle":
            artists.append(patches.Polygon(
                [(cx, y_top), (x0, y_bot), (x1, y_bot)], closed=True,
                transform=tf, facecolor=face, edgecolor=edge,
                lw=lw if sh._outline_width > 0 else 0))
        else:
            artists.append(patches.Rectangle(
                (x0, y_bot), w, h, transform=tf,
                facecolor=face, edgecolor=edge,
                lw=lw if sh._outline_width > 0 else 0))

        for art in artists:
            fig.add_artist(art)
            added.append(art)

        if sh._text:
            t = fig.text(
                cx, cy, sh._text, transform=tf,
                ha="center", va="center",
                color=sh._text_color, fontsize=sh._font_size,
                rotation=-float(sh._rotation),
                fontweight="bold" if sh._bold else "normal",
                fontstyle="italic" if sh._italic else "normal")
            added.append(t)

    return added


def _notify_ribbon(tab):
    from . import layout_ribbon
    layout_ribbon.notify(tab)


def is_layout_tab(widget):
    return isinstance(widget, _BaseLayoutTab)
