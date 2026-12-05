"""Page Layout, Formulas, Data and View tabs, laid out like Excel's,
and the commands they add: Margins / Orientation / Size / Print Area,
Recently Used functions, Show Formulas, Calculate Now, Filter Clear /
Reapply, Zoom, Zoom to 100%, Zoom to Selection.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtWidgets import QAction, QInputDialog, QMenu

from . import icons

_MARGINS = [   # Excel's presets, in mm
    ("Normal", {"top": 19.1, "bottom": 19.1, "left": 17.8, "right": 17.8}),
    ("Wide", {"top": 25.4, "bottom": 25.4, "left": 25.4, "right": 25.4}),
    ("Narrow", {"top": 19.1, "bottom": 19.1, "left": 6.4, "right": 6.4}),
]
_RECENT = ["SUM", "AVERAGE", "IF", "COUNT", "MAX", "MIN", "VLOOKUP",
           "XLOOKUP", "SUMIF", "ROUND"]


def _state(w) -> dict:
    if not hasattr(w, "_page_setup_state") or w._page_setup_state is None:
        w._page_setup_state = {}
    return w._page_setup_state


def page_layout(rb, b, w, ic, accent, ico, grid, heads) -> None:
    pl = rb.add_tab("Page Layout")
    margins = QMenu(w)
    for name, m in _MARGINS:
        margins.addAction(name, lambda m=m: _state(w).update(margins=dict(m)))
    margins.addSeparator()
    margins.addAction("Custom Margins…", w._open_print_dialog)
    orient = QMenu(w)
    for name in ("Portrait", "Landscape"):
        orient.addAction(name, lambda n=name.lower():
                         _state(w).update(orientation=n))
    size = QMenu(w)
    from .printing import PAPER_SIZES
    for key in PAPER_SIZES:
        size.addAction(key, lambda k=key: _state(w).update(paper_key=k))
    size.addSeparator()
    size.addAction("More Paper Sizes…", w._open_print_dialog)
    from .printing import clear_print_area, set_print_area
    area = QMenu(w)
    area.addAction("Set Print Area", lambda: set_print_area(
        w._active_sheet(), w._undo_stack))
    area.addAction("Clear Print Area", lambda: clear_print_area(
        w._active_sheet(), w._undo_stack))
    page_orient = b.menu_act("Orientation", ic("mdi.phone-rotate-landscape"),
                             orient)
    page_orient.setProperty("tip_key", "Page Orientation")
    pl.add_group("Page Setup", large=[
        b.menu_act("Margins", ic("mdi.border-outside"), margins),
        page_orient,
        b.menu_act("Size", ic("mdi.file-outline"), size),
        b.menu_act("Print\nArea", ic("mdi.file-table-outline"), area),
        b.act("Page\nSetup", icons.print_icon(ico), w._open_print_dialog)])
    pl.add_group("Sheet Options", rows=[[grid], [heads]])
    pl.add_group("Arrange", rows=[
        [b.act("Bring Forward", ic("mdi.arrange-bring-forward"),
               w._bring_forward)],
        [b.act("Send Backward", ic("mdi.arrange-send-backward"),
               w._send_backward)]])


def formulas(rb, b, w, ic, accent) -> None:
    from .ribbon_tabs import _autosum_menu
    fo = rb.add_tab("Formulas")
    recent = QMenu(w)
    for fn in _RECENT:
        recent.addAction(fn, lambda f=fn: w._insert_function(f))
    large = [
        b.act("Insert\nFunction", ic("mdi.function-variant", accent),
              w._open_insert_function_dialog,
              tip="Insert Function (Shift+F3)"),
        b.act("AutoSum", ic("mdi.sigma"), lambda: w._insert_function("SUM"),
              menu=_autosum_menu(w)),
        b.menu_act("Recently\nUsed", ic("mdi.star-outline"), recent)]
    glyph = {"Financ": "mdi.cash", "Logic": "mdi.help-rhombus-outline",
             "Text": "mdi.format-text", "Date": "mdi.calendar-clock",
             "Look": "mdi.magnify", "Math": "mdi.calculator-variant",
             "Stat": "mdi.chart-bar", "Eng": "mdi.cog-outline",
             "Info": "mdi.information-outline"}
    order = ["Financ", "Logic", "Text", "Date", "Look", "Math"]
    fm = b.menu("Formulas")
    cats = {}
    more = QMenu(w)
    from .ribbon import short
    for a in (fm.actions() if fm else []):
        if not a.menu():
            continue
        name = short(a.text())
        key = next((k for k in order if name.startswith(k)), None)
        if key is not None:
            cats[key] = (name, a.menu())
        else:
            more.addMenu(a.menu()).setText(name)
    for k in order:
        if k in cats:
            name, menu = cats[k]
            label = name.replace(" & ", " &&\n").replace("Lookup &&\n",
                                                          "Lookup &&\n")
            btn = b.menu_act(label, ic(glyph[k]), menu)
            btn.setProperty("tip_category", True)
            large.append(btn)
    large.append(b.menu_act("More\nFunctions", ic("mdi.dots-horizontal"),
                            more))
    fo.add_group("Function Library", large=large)
    w._show_formulas_act = QAction(ic("mdi.function"), "Show\nFormulas", w)
    w._show_formulas_act.setCheckable(True)
    w._show_formulas_act.setShortcut("Ctrl+`")
    w._show_formulas_act.toggled.connect(lambda on: show_formulas(w, on))
    w.addAction(w._show_formulas_act)
    fo.add_group("Formula Auditing", large=[w._show_formulas_act])
    calc = b.act("Calculate\nNow", ic("mdi.calculator"),
                 lambda: calculate_now(w), tip="Calculate Now (F9)")
    calc.setShortcut("F9")
    w.addAction(calc)
    fo.add_group("Calculation", large=[calc])
    fo.add_group("Python", large=[
        b.act("Python\nCell", ic("mdi.language-python", accent),
              w._insert_python_cell)])


def data_sort_filter(da, b, w, ic) -> None:
    from .auto_filter import apply_rows
    da.add_group("Sort & Filter", large=[w._filter_act], rows=[
        [b.act("Sort A to Z", ic("mdi.sort-alphabetical-ascending"),
               w._sort_asc),
         b.act("Clear", ic("mdi.filter-remove-outline"),
               lambda: _clear_filter(w), tip="Clear the filter criteria")],
        [b.act("Sort Z to A", ic("mdi.sort-alphabetical-descending"),
               w._sort_desc),
         b.act("Reapply", ic("mdi.refresh"),
               lambda: (w._active_sheet() and apply_rows(
                   w._active_sheet())), tip="Reapply the filter")]])


def view(rb, b, w, ic, grid, heads) -> None:
    vw = rb.add_tab("View")
    normal = b.find("View", "Normal", icon=ic("mdi.grid-large"))
    page = b.find("View", "Page Layout", icon=ic("mdi.file-document"))
    vw.add_group("Workbook Views", large=[a for a in (normal, page) if a])
    vw.add_group("Show", rows=[[grid], [heads]])
    vw.add_group("Zoom", large=[
        b.act("Zoom", icons.zoom_in_icon(32), lambda: _zoom_dialog(w)),
        b.act("Zoom to\n100%", ic("mdi.magnify-scan"), w._zoom_reset),
        b.act("Zoom to\nSelection", ic("mdi.selection-search"),
              lambda: zoom_to_selection(w))])
    vw.add_group("Window", large=[
        b.act("New\nWindow", ic("mdi.dock-window"), w._new_window)])


# ── commands ────────────────────────────────────────────────────────

def _clear_filter(w) -> None:
    s = w._active_sheet()
    if s is None or not s._filter:
        return
    import copy
    from .auto_filter import _push
    new = copy.deepcopy(s._filter)
    new["hidden"] = {}
    _push(w, s, new, "Clear Filter")


def show_formulas(w, on: bool) -> None:
    """Ctrl+`: formulas in the cells instead of their results."""
    for s in w._workbook.all_sheets():
        cells = list(s._cell_formulas.items())
        if on:
            s.table.blockSignals(True)
            for (r, c), f in cells:
                it = s.table.item(r, c)
                if it is not None:
                    it.setText(f)
            s.table.blockSignals(False)
        else:
            s._apply_cell_sources([(r, c, f) for (r, c), f in cells])
        s._showing_formulas = on
        s.table.viewport().update()


def calculate_now(w) -> None:
    """F9: evaluate every formula again."""
    for s in w._workbook.all_sheets():
        cells = [(r, c, f) for (r, c), f in s._cell_formulas.items()
                 if not str(f).lstrip().upper().startswith("=PY")]
        if cells and not getattr(s, "_showing_formulas", False):
            s._apply_cell_sources(cells)


def _zoom_dialog(w) -> None:
    cur = w._zoom_slider.value()
    pct, ok = QInputDialog.getItem(
        w, "Zoom", "Magnification:",
        ["200%", "100%", "75%", "50%", "25%", f"Custom: {cur}%"], 1, True)
    if not ok:
        return
    digits = "".join(ch for ch in pct if ch.isdigit())
    if digits:
        w._zoom_slider.setValue(max(10, min(200, int(digits))))


def zoom_to_selection(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    sel = s.table.selectedRanges()
    if not sel:
        return
    g = sel[0]
    t = s.table
    f = w._zoom_slider.value() / 100.0
    width = sum(t.columnWidth(c) for c in range(g.leftColumn(),
                                                g.rightColumn() + 1)) / f
    height = sum(t.rowHeight(r) for r in range(g.topRow(),
                                               g.bottomRow() + 1)) / f
    vp = t.viewport()
    pct = int(min(vp.width() / max(width, 1), vp.height() / max(height, 1))
              * 100)
    w._zoom_slider.setValue(max(10, min(200, pct)))
    t.scrollTo(t.model().index(g.topRow(), g.leftColumn()),
               t.PositionAtTop)
