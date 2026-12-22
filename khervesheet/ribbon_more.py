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

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAction, QCheckBox, QInputDialog, QLabel, QMenu, QVBoxLayout, QWidget,
)

from . import excel_icons as xi
from . import excel_icons_home as xh
from . import icons

_MARGINS = [   # Excel's presets, in mm
    ("Normal", {"top": 19.1, "bottom": 19.1, "left": 17.8, "right": 17.8}),
    ("Wide", {"top": 25.4, "bottom": 25.4, "left": 25.4, "right": 25.4}),
    ("Narrow", {"top": 19.1, "bottom": 19.1, "left": 6.4, "right": 6.4}),
]
_RECENT = ["SUM", "AVERAGE", "IF", "COUNT", "MAX", "MIN", "VLOOKUP",
           "XLOOKUP", "SUMIF", "ROUND"]


def _set(w, **kw) -> None:
    _state(w).update(**kw)
    from . import page_views
    page_views.refresh(w)


def _tick(menu, value) -> None:
    for a in menu.actions():
        if a.isCheckable():
            a.setChecked(a.data() == value)


def _state(w) -> dict:
    if not hasattr(w, "_page_setup_state") or w._page_setup_state is None:
        w._page_setup_state = {}
    return w._page_setup_state


def page_layout(rb, b, w, ic, accent, ico, grid, heads) -> None:
    pl = rb.add_tab("Page Layout")
    margins = QMenu(w)
    for name, m in _MARGINS:
        margins.addAction(name, lambda m=m: _set(w, margins=dict(m)))
    margins.addSeparator()
    margins.addAction("Custom Margins…", w._open_print_dialog)
    from . import page_icons
    orient = QMenu(w)
    for name in ("Portrait", "Landscape"):
        a = orient.addAction(page_icons.page(name == "Landscape"), name,
                             lambda n=name.lower(): _set(w, orientation=n))
        a.setCheckable(True)
        a.setData(name.lower())
    orient.aboutToShow.connect(lambda: _tick(orient, _state(w).get(
        "orientation", "portrait")))
    size = QMenu(w)
    from .printing import PAPER_SIZES
    for key, (pw, ph) in PAPER_SIZES.items():
        a = size.addAction(
            page_icons.paper(pw, ph),
            f"{key}\t{pw / 10:g} cm \u00d7 {ph / 10:g} cm",
            lambda k=key: _set(w, paper_key=k, paper_mm=None))
        a.setCheckable(True)
        a.setData(key)
    size.aboutToShow.connect(lambda: _tick(size, _state(w).get(
        "paper_key", "A4")))
    from .printing import FIT_MODES, fit_mode
    fit = QMenu(w)
    for key, text in FIT_MODES.items():
        a = fit.addAction(page_icons.fit(key), text,
                          lambda k=key: _set(w, fit=k,
                                             fit_to_page=bool(k)))
        a.setCheckable(True)
        a.setData(key)
    fit.aboutToShow.connect(lambda: _tick(fit, fit_mode(_state(w))))
    size.addSeparator()
    size.addAction("More Paper Sizes…", w._open_print_dialog)
    from .printing import clear_print_area, set_print_area
    area = QMenu(w)
    area.addAction("Set Print Area", lambda: set_print_area(
        w._active_sheet(), w._undo_stack))
    area.addAction("Clear Print Area", lambda: clear_print_area(
        w._active_sheet(), w._undo_stack))
    page_orient = b.menu_act("Orientation", xi.orientation(), orient)
    page_orient.setProperty("tip_key", "Page Orientation")
    pl.add_group("Page Setup", large=[
        b.menu_act("Margins", xi.margins(), margins),
        page_orient,
        b.menu_act("Size", xi.size(), size),
        b.menu_act("Print\nArea", xi.print_area(), area),
        b.act("Page\nSetup", xi.page_setup(), w._open_print_dialog)])
    # Excel's Scale to Fit: the print area (or the sheet) on one page.
    pl.add_group("Scale to Fit", large=[
        b.menu_act("Fit to\nPage", page_icons.fit("sheet", 32), fit)])
    pl.add_group("Sheet Options", large=[_sheet_option("Gridlines", grid),
                                         _sheet_option("Headings", heads)])
    pl.add_group("Arrange", large=[
        b.act("Bring\nForward", xi.bring_forward(), w._bring_forward),
        b.act("Send\nBackward", xi.send_backward(), w._send_backward)])


def formulas(rb, b, w, ic, accent) -> None:
    from .ribbon_tabs import _autosum_menu
    fo = rb.add_tab("Formulas")
    recent = QMenu(w)
    for fn in _RECENT:
        recent.addAction(fn, lambda f=fn: w._insert_function(f))
    large = [
        b.act("Insert\nFunction", xi.insert_function(),
              w._open_insert_function_dialog,
              tip="Insert Function (Shift+F3)"),
        b.act("AutoSum", xi.autosum(), lambda: w._autosum("SUM"),
              menu=_autosum_menu(w)),
        b.menu_act("Recently\nUsed", xi.recently_used(), recent)]
    glyph = {"Financ": xi.financial, "Logic": xi.logical,
             "Text": xi.text, "Date": xi.date_time,
             "Look": xi.lookup, "Math": xi.math_trig,
             "Stat": xi.statistical, "Eng": xi.engineering,
             "Info": xi.information}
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
            btn = b.menu_act(label, glyph[k](), menu)
            btn.setProperty("tip_category", True)
            large.append(btn)
    large.append(b.menu_act("More\nFunctions", xi.more_functions(), more))
    fo.add_group("Function Library", large=large)
    from .names_ui import open_manager
    from . import icons
    names = b.act("Name\nManager", icons.themed_icon("mdi.tag-outline"),
                  lambda: open_manager(w), tip="Name Manager (Ctrl+F3)")
    names.setShortcut("Ctrl+F3")
    w.addAction(names)
    fo.add_group("Defined Names", large=[names])
    w._show_formulas_act = QAction(xi.show_formulas(), "Show\nFormulas", w)
    w._show_formulas_act.setCheckable(True)
    w._show_formulas_act.setShortcut("Ctrl+`")
    w._show_formulas_act.toggled.connect(lambda on: show_formulas(w, on))
    w.addAction(w._show_formulas_act)
    fo.add_group("Formula Auditing", large=[w._show_formulas_act])
    calc = b.act("Calculate\nNow", xi.calculate_now(),
                 lambda: calculate_now(w), tip="Calculate Now (F9)")
    calc.setShortcut("F9")
    w.addAction(calc)
    fo.add_group("Calculation", large=[calc])
    fo.add_group("Python", large=[
        b.act("Python\nCell", xi.python_cell(),
              w._insert_python_cell)])


def data_sort_filter(da, b, w, ic) -> None:
    from .auto_filter import apply_rows
    da.add_group("Sort & Filter", large=[w._filter_act], rows=[
        [b.act("Sort A to Z", xh.sort_az(),
               w._sort_asc),
         b.act("Clear", xh.filter_clear(),
               lambda: _clear_filter(w), tip="Clear the filter criteria")],
        [b.act("Sort Z to A", xh.sort_za(),
               w._sort_desc),
         b.act("Reapply", xh.filter_reapply(),
               lambda: (w._active_sheet() and apply_rows(
                   w._active_sheet())), tip="Reapply the filter")]])


def view(rb, b, w, ic, grid, heads) -> None:
    vw = rb.add_tab("View")
    from . import page_views as pv
    views = [b.find("View", "Normal", icon=pv.normal_icon(32)),
             b.find("View", "Page Break Preview", icon=pv.page_break_icon(32),
                    text="Page Break\nPreview"),
             b.find("View", "Page Layout", icon=pv.page_layout_icon(32),
                    text="Page\nLayout")]
    vw.add_group("Workbook Views", large=[a for a in views if a])
    vw.add_group("Show", rows=[[_check(grid, "Gridlines")],
                               [_check(heads, "Headings")]])
    vw.add_group("Zoom", large=[
        b.act("Zoom", xi.zoom(), lambda: _zoom_dialog(w)),
        b.act("Zoom to\n100%", xi.zoom_100(), w._zoom_reset),
        b.act("Zoom to\nSelection", xi.zoom_selection(),
              lambda: zoom_to_selection(w))])
    vw.add_group("Window", large=[
        b.act("New\nWindow", ic("mdi.dock-window"), w._new_window)])
    from . import excel_icons_dev as xd
    vw.add_group("Macros", large=[
        b.act("Macros", xd.macros(), w._open_macros,
              tip="View, run, create or delete the workbook's VBA macros "
                  "(Alt+F8)"),
        b.act("Visual\nBasic", xd.visual_basic(),
              w._open_vba_editor,
              tip="Open the Visual Basic editor to write or change "
                  "macros (Alt+F11)")])


def developer(rb, b, w, ic, xh) -> None:
    """Excel's Developer tab: Code, Add-ins, Controls and XML."""
    from . import developer as D
    from . import excel_icons_dev as xd
    acts = D.actions(w)
    dv = rb.add_tab("Developer")
    dv.add_group("Code", large=[
        (b.act("Visual Basic", xd.visual_basic(),
               w._open_vba_editor,
               tip="Open the Visual Basic editor to write or change "
                   "macros (Alt+F11)"), "Visual\nBasic"),
        b.act("Python", xd.python_editor(), w._open_python_editor,
              tip="The workbook's Python: shared modules, Python macros "
                  "and every =PY cell, with a console; convert VBA to "
                  "Python and back"),
        b.act("Macros", xd.macros(), w._open_macros,
              tip="View, run, create or delete the workbook's VBA and "
                  "Python macros (Alt+F8)")],
        rows=[[acts["record"]], [acts["relative"]], [acts["security"]]])
    dv.add_group("Add-ins", large=[acts["addins"]])
    insert = b.menu_act("Insert", xd.insert_controls(),
                        acts["insert_menu"])
    insert.setToolTip("Put a form control in the selected cell: button, "
                      "check box, spin button, list box, option button, "
                      "group box or scroll bar")
    dv.add_group("Controls", large=[insert, (acts["design"], "Design\nMode")],
                 rows=[[acts["properties"]], [acts["view_code"]]])
    dv.add_group("XML", large=[acts["xml_source"]],
                 rows=[[acts["xml_props"]], [acts["xml_refresh"]],
                       [acts["xml_import"], acts["xml_export"]]])


def _check(act: QAction, text: str, key: str = "") -> QCheckBox:
    """A ribbon checkbox that stays in step with a checkable action."""
    box = QCheckBox(text)
    box.setFocusPolicy(Qt.NoFocus)
    box.setChecked(act.isChecked())
    box.toggled.connect(lambda on: act.isChecked() != on and act.trigger())
    act.toggled.connect(box.setChecked)
    from . import tooltips
    tip = tooltips.tip_for(key or text)
    if tip:
        box.setToolTip(tip)
    return box


def _sheet_option(title: str, act: QAction) -> QWidget:
    """Excel's Sheet Options column: a title over a View checkbox."""
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(6, 4, 6, 0)
    v.setSpacing(4)
    v.addWidget(QLabel(title))
    v.addWidget(_check(act, "View", title))
    v.addStretch(1)
    return w


# ── commands ────────────────────────────────────────────────────────

def _clear_filter(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    from .core.tables import table_at
    tab = table_at(getattr(s, "_tables", None) or (),
                   s.table.currentRow(), s.table.currentColumn())
    if tab is not None and tab.filters:
        from .tables_ui import TablesCmd, rows, snapshot
        before = snapshot(s)
        tab.filters.clear()
        rows(s)
        s._undo_stack.push(TablesCmd(s, before, snapshot(s),
                                     "Clear Filter"))
        return
    if not s._filter:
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
        ["400%", "200%", "100%", "75%", "50%", "25%", f"Custom: {cur}%"],
        2, True)
    if not ok:
        return
    digits = "".join(ch for ch in pct if ch.isdigit())
    if digits:
        w._zoom_slider.setValue(max(10, min(400, int(digits))))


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
    w._zoom_slider.setValue(max(10, min(400, pct)))
    t.scrollTo(t.model().index(g.topRow(), g.leftColumn()),
               t.PositionAtTop)
