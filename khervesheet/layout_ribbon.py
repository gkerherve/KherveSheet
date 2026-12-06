"""The Layout ribbon tab: everything the publication Layout sheet tab
offers (which plots go in, their order, the grid, the gaps, the outer
margins, the figure size, shapes and export) as one ribbon, shown in
green while the Layout sheet tab is open, as Excel shows its contextual
tabs.

The Layout tab keeps its own controls as the record of its settings
(they are what it saves and renders from); the ribbon only mirrors
them, so a file opened later or a second window needs no extra state.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QMenu, QSpinBox,
    QWidget,
)

GREEN = "#217346"

# Outer-margin presets: (left, right, top, bottom) as figure fractions.
_MARGINS = [
    ("Normal", (0.10, 0.97, 0.94, 0.10)),
    ("Narrow", (0.06, 0.99, 0.97, 0.07)),
    ("Wide", (0.15, 0.92, 0.88, 0.15)),
    ("Room for a legend on the right", (0.10, 0.80, 0.94, 0.10)),
]

_HELP = {
    "Layout Plots": ("Plots in the Layout",
                     "Tick the charts the panel shows. Every chart of "
                     "every sheet is listed."),
    "Layout Plot": ("Selected Plot", "The plot that Move Earlier, Move "
                    "Later and Go to Chart act on. Clicking a plot in "
                    "the panel picks it too."),
    "Layout Earlier": ("Move Earlier", "Moves the selected plot one "
                       "place earlier in the grid."),
    "Layout Later": ("Move Later", "Moves the selected plot one place "
                     "later in the grid."),
    "Layout Refresh": ("Refresh Plots", "Collects the charts from every "
                       "sheet again, after you add or change one."),
    "Layout Go": ("Go to Chart", "Opens the sheet of the selected plot "
                  "and selects its chart, to edit it there. "
                  "Double-clicking a plot does the same."),
    "Layout Columns": ("Columns", "How many plots sit side by side "
                       "before a new row starts."),
    "Layout Order": ("Fill Order", "Fill the grid row by row, or column "
                     "by column."),
    "Layout H gap": ("Horizontal Gap", "Space between plots side by "
                     "side, as a fraction of a plot's width."),
    "Layout V gap": ("Vertical Gap", "Space between rows of plots, as a "
                     "fraction of a plot's height."),
    "Layout Margins": ("Margin Presets", "Ready-made outer margins."),
    "Layout Size": ("Figure Size Preset", "Journal sizes for the whole "
                    "panel: Nature, ACS, PNAS, A4 and more."),
    "Layout Width": ("Figure Width", "Width of the exported panel."),
    "Layout Height": ("Figure Height", "Height of the exported panel."),
    "Layout DPI": ("Resolution", "Dots per inch of an exported PNG. SVG "
                   "and PDF stay sharp at any size."),
    "Layout Export": ("Export Layout", "Saves the whole panel, shapes "
                      "included, as one SVG, PDF or PNG figure."),
}


def _tabs(win):
    wb = getattr(win, "_workbook", None)
    return getattr(wb, "tabs", None)


def layout_tab(win):
    """The Layout sheet tab when it is the one open, else None."""
    from .plot_layout import is_layout_tab
    tabs = _tabs(win)
    w = tabs.currentWidget() if tabs is not None else None
    return w if is_layout_tab(w) else None


# ── small labelled fields ───────────────────────────────────────────

def _field(label, editor, longest="") -> QWidget:
    """`label` then `editor`; the label is as wide as `longest` would be,
    so the fields of one column line up."""
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 8, 0)
    h.setSpacing(4)
    lab = QLabel(label)
    lab.setMinimumWidth(lab.fontMetrics().horizontalAdvance(
        longest or label) + 2)
    h.addWidget(lab)
    h.addWidget(editor)
    box.editor = editor
    return box


def _spin(lo, hi, step=None, decimals=None, suffix="", width=70):
    if decimals is None:
        sp = QSpinBox()
    else:
        sp = QDoubleSpinBox()
        sp.setDecimals(decimals)
    sp.setRange(lo, hi)
    if step:
        sp.setSingleStep(step)
    if suffix:
        sp.setSuffix(suffix)
    sp.setKeyboardTracking(False)
    sp.setFixedWidth(width)
    return sp


def _help(widget, key):
    from . import tooltips
    title, what = _HELP[key]
    tooltips.TIPS.setdefault(key, (title, what, ""))
    widget.setProperty("tip_key", key)
    if hasattr(widget, "editor"):
        widget.editor.setToolTip(tooltips.tip_for(key))
    return widget


# ── mirroring the Layout tab's controls ─────────────────────────────

def _value(w):
    return w.currentIndex() if isinstance(w, QComboBox) else w.value()


def _put(w, v) -> None:
    w.blockSignals(True)
    if isinstance(w, QComboBox):
        w.setCurrentIndex(int(v))
    else:
        w.setValue(v)
    w.blockSignals(False)


def _bind(win, attr, editor) -> None:
    """Send the ribbon editor's changes to the Layout tab's own control
    of the same name (which renders and is what gets saved)."""
    win._layout_fields[attr] = editor

    def changed(*_):
        tab = layout_tab(win)
        target = getattr(tab, attr, None) if tab is not None else None
        if target is None or _value(target) == _value(editor):
            return
        if isinstance(target, QComboBox):
            target.setCurrentIndex(editor.currentIndex())
        else:
            target.setValue(editor.value())
        sync(win)          # a size preset changes width and height too
    sig = (editor.currentIndexChanged if isinstance(editor, QComboBox)
           else editor.valueChanged)
    sig.connect(changed)


def sync(win) -> None:
    """Show the open Layout tab's settings in the ribbon."""
    tab = layout_tab(win)
    if tab is None or not hasattr(win, "_layout_fields"):
        return
    for attr, editor in win._layout_fields.items():
        src = getattr(tab, attr, None)
        if src is not None:
            _put(editor, _value(src))
    pick = win._layout_pick
    pick.blockSignals(True)
    pick.clear()
    for it in tab._items:
        pick.addItem(it["title"] if it["visible"]
                     else f"{it['title']} (hidden)")
    row = tab._list.currentRow()
    if row < 0 and tab._items:
        row = 0
    pick.setCurrentIndex(row)
    pick.blockSignals(False)


def notify(tab) -> None:
    """The Layout tab changed by itself (a file loaded, a plot clicked)."""
    try:
        win = tab.window()
    except RuntimeError:
        return
    if hasattr(win, "_layout_fields"):
        QTimer.singleShot(0, lambda: sync(win))


# ── commands ────────────────────────────────────────────────────────

def _with_tab(win, fn):
    tab = layout_tab(win)
    if tab is not None:
        fn(tab)
        sync(win)


def _select(tab, row):
    if 0 <= row < len(tab._items):
        tab._list.setCurrentRow(row)


def _move(win, delta):
    def fn(tab):
        _select(tab, win._layout_pick.currentIndex())
        tab._move_selected(delta)
    _with_tab(win, fn)


def _set_visible(tab, row, on):
    item = tab._list.item(row)
    if item is not None:
        item.setCheckState(Qt.Checked if on else Qt.Unchecked)


def _show_all(win, on):
    def fn(tab):
        tab._suspend = True
        for i in range(len(tab._items)):
            _set_visible(tab, i, on)
            tab._items[i]["visible"] = on
        tab._suspend = False
        tab._render()
    _with_tab(win, fn)


def _plots_menu(win, menu: QMenu) -> None:
    menu.clear()
    tab = layout_tab(win)
    if tab is None:
        return
    if not tab._items:
        menu.addAction("No charts yet: make one on a sheet").setEnabled(
            False)
    for i, it in enumerate(tab._items):
        a = menu.addAction(it["title"])
        a.setCheckable(True)
        a.setChecked(it["visible"])
        a.toggled.connect(lambda on, i=i: _with_tab(
            win, lambda t: _set_visible(t, i, on)))
    menu.addSeparator()
    menu.addAction("Show All", lambda: _show_all(win, True))
    menu.addAction("Hide All", lambda: _show_all(win, False))
    menu.addSeparator()
    menu.addAction("Refresh Plots", lambda: _with_tab(
        win, lambda t: t.rebuild_from_workbook()))


def _margins(win, vals):
    def fn(tab):
        tab._suspend = True
        for attr, v in zip(("_m_left", "_m_right", "_m_top", "_m_bottom"),
                           vals):
            getattr(tab, attr).setValue(v)
        tab._suspend = False
        tab._render()
    _with_tab(win, fn)


def _go_to_chart(win):
    tab = layout_tab(win)
    row = win._layout_pick.currentIndex()
    if tab is not None and 0 <= row < len(tab._items):
        tab._open_source_plot(tab._items[row])


# ── building ────────────────────────────────────────────────────────

def build(rb, b, w) -> None:
    from . import icons, tooltips
    from .plot_layout import _FILL_ORDERS, _SIZE_PRESETS, _glyph_icon
    from .shape_gallery import ShapeGalleryMenu
    w._layout_fields = {}
    tab = rb.add_tab("Layout")

    # Plots
    plots = QMenu(w)
    plots.aboutToShow.connect(lambda: _plots_menu(w, plots))
    w._layout_pick = QComboBox()
    w._layout_pick.setFixedWidth(170)
    w._layout_pick.currentIndexChanged.connect(lambda i: _with_tab(
        w, lambda t: _select(t, i)) if i >= 0 else None)
    pick = _help(_field("Plot", w._layout_pick), "Layout Plot")
    earlier = b.act("Earlier", icons.themed_icon("mdi.arrow-left"),
                    lambda: _move(w, -1))
    later = b.act("Later", icons.themed_icon("mdi.arrow-right"),
                  lambda: _move(w, 1))
    refresh = b.act("Refresh", icons.themed_icon("mdi.refresh"),
                    lambda: _with_tab(w, lambda t: t.rebuild_from_workbook()))
    go = b.act("Go to Chart", icons.themed_icon("mdi.open-in-app"),
               lambda: _go_to_chart(w))
    for a, k in ((earlier, "Layout Earlier"), (later, "Layout Later"),
                 (refresh, "Layout Refresh"), (go, "Layout Go")):
        a.setProperty("tip_key", k)
        tooltips.TIPS.setdefault(k, (*_HELP[k], ""))
    show = b.menu_act("Plots", _glyph_icon("plots", 32), plots)
    show.setProperty("tip_key", "Layout Plots")
    tooltips.TIPS.setdefault("Layout Plots", (*_HELP["Layout Plots"], ""))
    tab.add_group("Plots", large=[show], rows=[
        [pick], [earlier, later], [refresh, go]])

    # Arrange
    cols = _spin(1, 8, width=56)
    order = QComboBox()
    order.addItems([label for label, _v in _FILL_ORDERS])
    order.setFixedWidth(100)
    hgap = _spin(0.0, 2.0, 0.05, 2, width=64)
    vgap = _spin(0.0, 2.0, 0.05, 2, width=64)
    for attr, ed in (("_cols", cols), ("_fill_order", order),
                     ("_wspace", hgap), ("_hspace", vgap)):
        _bind(w, attr, ed)
    tab.add_group("Arrange", rows=[
        [_help(_field("Columns", cols), "Layout Columns"),
         _help(_field("Order", order, "V gap"), "Layout Order")],
        [_help(_field("H gap", hgap, "Columns"), "Layout H gap"),
         _help(_field("V gap", vgap, "V gap"), "Layout V gap")]])

    # Margins
    marg = QMenu(w)
    for label, vals in _MARGINS:
        marg.addAction(label, lambda v=vals: _margins(w, v))
    fields = []
    for attr, label in (("_m_left", "Left"), ("_m_right", "Right"),
                        ("_m_top", "Top"), ("_m_bottom", "Bottom")):
        ed = _spin(0.0, 1.0, 0.01, 2, width=62)
        _bind(w, attr, ed)
        fields.append(_field(label, ed, "Bottom"))
    presets = b.menu_act("Presets", _glyph_icon("margins", 20), marg)
    presets.setProperty("tip_key", "Layout Margins")
    tooltips.TIPS.setdefault("Layout Margins", (*_HELP["Layout Margins"],
                                                ""))
    tab.add_group("Margins", rows=[fields[:2], fields[2:], [presets]])

    # Figure size
    size = QComboBox()
    size.addItems([label for label, _w, _h in _SIZE_PRESETS])
    size.setFixedWidth(190)
    width = _spin(20, 600, 1, 1, " mm", 96)
    height = _spin(20, 600, 1, 1, " mm", 96)
    dpi = _spin(72, 1200, 50, None, "", 70)
    for attr, ed in (("_size_preset", size), ("_width_mm", width),
                     ("_height_mm", height), ("_dpi", dpi)):
        _bind(w, attr, ed)
    tab.add_group("Figure Size", rows=[
        [_help(_field("Preset", size, "Height"), "Layout Size")],
        [_help(_field("Width", width, "Height"), "Layout Width"),
         _help(_field("DPI", dpi), "Layout DPI")],
        [_help(_field("Height", height), "Layout Height")]])

    # Insert
    def insert(kind):
        _with_tab(w, lambda t: t.insert_shape(kind))
    gallery = ShapeGalleryMenu(insert, w)
    tab.add_group("Insert", rows=[
        [b.act("Line", icons.shape_icon("line", 20),
               lambda: insert("line")),
         b.act("Arrow", icons.shape_icon("arrow", 20),
               lambda: insert("arrow"))],
        [b.act("Rectangle", icons.shape_icon("rectangle", 20),
               lambda: insert("rectangle")),
         b.act("Text Box", _glyph_icon("text", 20),
               lambda: insert("textbox"))],
        [b.menu_act("More Shapes", icons.shapes_button_icon(20), gallery)]])

    # Export
    export = b.act("Export\nFigure", _glyph_icon("export", 32),
                   lambda: _with_tab(w, lambda t: t._export()))
    export.setProperty("tip_key", "Layout Export")
    tooltips.TIPS.setdefault("Layout Export", (*_HELP["Layout Export"], ""))
    tab.add_group("Export", large=[export])

    w._layout_ribbon = tab
    i = rb.indexOf(tab)
    rb.setTabVisible(i, False)
    rb.tabBar().setTabTextColor(i, QColor(GREEN))
    w._layout_ribbon_shown = False


def update(win) -> None:
    """Show the Layout ribbon tab while the Layout sheet tab is open."""
    rb = getattr(win, "_ribbon", None)
    tab = getattr(win, "_layout_ribbon", None)
    if rb is None or tab is None:
        return
    try:
        show = layout_tab(win) is not None
    except RuntimeError:
        return
    if show:
        sync(win)
    if show == win._layout_ribbon_shown:
        return
    win._layout_ribbon_shown = show
    was_open = rb.currentWidget() is tab    # before hiding moves it
    rb.setTabVisible(rb.indexOf(tab), show)
    if show:
        rb.setCurrentWidget(tab)
    elif was_open:
        rb.setCurrentIndex(0)
