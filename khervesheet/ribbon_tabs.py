"""Fill the Excel-style ribbon from MainWindow's menus and toolbars.

Commands are the window's own menu actions (found by menu path), so
checkable state — Gridlines, Normal / Page Layout, Wrap Text — stays
shared between the menus and the ribbon. Widgets that only lived on the
classic toolbars (font combo, colour buttons, chart button) get ribbon
twins that take over the window's attribute names.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAction, QMenu, QToolBar, QToolButton,
)

from . import excel_icons_home as xh
from . import icons
from .ribbon import Ribbon, accent_color, short

ACCENT = object()      # "colour this icon with the theme accent"
_accented: list = []   # (action, mdi name) recoloured on theme change

_ICO = 32


def _ic(name: str, color=""):
    if color is ACCENT:
        icon = icons.themed_icon(name, color=accent_color())
        icon._accent_name = name
        return icon
    return icons.themed_icon(name, color=color)


def retheme(rb: Ribbon) -> None:
    """Follow a theme change: ribbon colours and accent icons."""
    accent = accent_color()
    rb.apply_accent(accent)
    for act, name in _accented:
        act.setIcon(icons.themed_icon(name, color=accent))
    # A new theme changes button padding; size the buttons again so the
    # labels are not elided ("For…as Table").
    from PyQt5.QtCore import QTimer

    def refit():
        for btn in rb.findChildren(QToolButton):
            btn.ensurePolished()
            btn.setMinimumWidth(0)
            btn.setMinimumWidth(btn.sizeHint().width())
    QTimer.singleShot(0, refit)


class _Builder:
    def __init__(self, win):
        self.w = win
        self._menus = {short(a.text()): a.menu()
                       for a in win.menuBar().actions() if a.menu()}

    # ── lookup ──────────────────────────────────────────────────────
    def menu(self, *path: str) -> QMenu | None:
        m = self._menus.get(path[0])
        for name in path[1:]:
            if m is None:
                return None
            m = next((a.menu() for a in m.actions()
                      if a.menu() and short(a.text()) == name), None)
        return m

    def find(self, *path: str, icon=None, text: str | None = None):
        """The existing menu action at path, given a ribbon icon."""
        m = self.menu(*path[:-1])
        if m is None:
            return None
        for a in m.actions():
            if short(a.text()) == path[-1]:
                if icon is not None:
                    a.setIcon(icon)
                if text:
                    a.setIconText(text)
                return a
        return None

    def act(self, text: str, icon, slot=None, *, menu: QMenu | None = None,
            menu_only: bool = False, checkable: bool = False,
            tip: str = "") -> QAction:
        a = QAction(icon, text, self.w)
        if getattr(icon, "_accent_name", None):
            _accented.append((a, icon._accent_name))
        if slot is not None:
            a.triggered.connect(lambda _=False, s=slot: s())
        a.setCheckable(checkable)
        if tip:
            a.setToolTip(tip)
        if menu is not None:
            a.setProperty("ribbon_menu", menu)
            a.setProperty("ribbon_menu_only", menu_only)
        return a

    def menu_act(self, text: str, icon, menu: QMenu | None) -> QAction:
        """A button that only opens a menu (Excel's Sort & Filter ▾)."""
        if menu is None:
            menu = QMenu(self.w)
        return self.act(text, icon, menu=menu, menu_only=True)


def _checkbox_act(b, w, xh):
    """Insert ▸ Checkbox: lit on a checkbox cell, where it removes it."""
    a = b.act("Checkbox", xh.checkbox_small(), w._insert_checkbox,
              checkable=True,
              tip="Put a checkbox in the cell (ticked = 1, empty = 0).\n"
                  "On a checkbox cell, click again to remove it.")
    w._checkbox_act = a
    return a


def build_ribbon(win) -> Ribbon:
    """Build the ribbon, hide the classic toolbars, return the ribbon."""
    b = _Builder(win)
    rb = Ribbon()
    w = win

    # File button → the File menu; Excel has no menu bar, so on Windows
    # and Linux the bar goes (macOS keeps its global one).
    # File opens the backstage over the window, as in Excel and kSlide.
    from . import backstage
    file_btn = rb.set_file_menu(b.menu("File"))
    file_btn.setMenu(None)
    file_btn.setPopupMode(QToolButton.DelayedPopup)
    file_btn.setToolTip("File: new, open, save, share and export")
    file_btn.clicked.connect(lambda: backstage.show(w))

    collapse = b.act("Collapse the Ribbon", _ic("mdi.chevron-up"),
                     lambda: rb.set_collapsed(not rb.is_collapsed()),
                     tip="Collapse the Ribbon (double-click a tab)")
    rb.collapsedChanged.connect(lambda c: collapse.setIcon(
        _ic("mdi.chevron-down" if c else "mdi.chevron-up")))
    # Save / Undo / Redo live in the green title bar, as in Excel.
    rb.set_quick_access([collapse])

    from .ribbon_home import build_home
    build_home(rb, b, w, _ic, ACCENT, _ICO)

    # ── Insert ──────────────────────────────────────────────────────
    ins = rb.add_tab("Insert")
    ins.add_group("Tables", large=[
        b.act("Table", xh.table(), lambda: _insert_table(w),
              tip="Create Table (Ctrl+T)"),
        b.act("Pivot /\nTranspose", xh.pivot(),
              w._transpose_selection)])
    ins.add_group("Illustrations", large=[
        b.act("Pictures", xh.pictures(), w._insert_image),
        b.menu_act("Shapes", xh.shapes(),
                   w._shapes_btn.menu())])
    fns = w._plot_icon_fns

    def chart(kind: str, label: str = "") -> QAction:
        return b.act(label or kind, fns[kind](_ICO),
                     lambda: w._plot_from_menu(kind),
                     tip=f"Insert {kind} Chart")
    others = QMenu(w)
    for kind in ("Step", "Stem", "Heatmap", "3D Surface", "Doughnut",
                 "3D Pie"):
        if kind in fns:
            others.addAction(fns[kind](20), kind,
                             lambda k=kind: w._plot_from_menu(k))
    others.addSeparator()
    from .chart_menus import add_kind_menus
    add_kind_menus(others, w._plot_from_menu)
    others.addSeparator()
    others.addAction("From Template…", w._insert_chart_from_template)
    rec = b.act("Recommended\nCharts", xh.recommended_charts(),
                lambda: w._plot_from_menu(w._last_plot_type),
                menu=w._plot_btn.menu())
    ins.add_group("Charts", large=[rec], rows=[
        [chart("Line"), chart("Bar"), chart("Pie")],
        [chart("Scatter"), chart("Line+Symbol"), chart("Histogram")],
        [chart("Box"), b.menu_act("More", xh.more_charts(),
                                  others)]], text=False)
    spark = w._sparkline_btn.menu()
    ins.add_group("Sparklines", large=[
        (b.act("Sparkline", xh.sparkline(),
               w._insert_sparklines_bulk, menu=spark), "Line")])
    ins.add_group("Controls", rows=[
        [_checkbox_act(b, w, xh)],
        [b.act("Button", xh.button_small(), w._insert_button)],
        [b.act("Dropdown", xh.dropdown_small(), w._insert_dropdown)]])
    ins.add_group("Links", large=[
        b.act("Link", xh.link(), w._insert_link,
              tip="Insert Link (Ctrl+K)")])
    ins.add_group("Comments", large=[
        b.act("Comment", xh.comment(), w._insert_comment),
        b.act("Note", xh.note(), w._insert_note)])
    ins.add_group("Symbols", large=[
        b.menu_act("Equation", xh.equation(),
                   w._equation_btn.menu()),
        b.menu_act("Symbol", xh.symbol(), w._symbol_btn.menu()),
        b.menu_act("Emoji", xh.emoji(), b.menu("Insert",
                                                          "Emoji"))])

    # ── Plot: every chart kind, by family ───────────────────────────
    from . import ribbon_plot
    ribbon_plot.build_plot(rb, b, w, _ICO)

    # ── Draw ────────────────────────────────────────────────────────
    from .ribbon_draw import build_draw
    build_draw(rb, b, w, _ic, ACCENT)

    # ── Page Layout ─────────────────────────────────────────────────
    grid = b.find("View", "Gridlines", icon=_ic("mdi.grid"))
    heads = b.find("View", "Headings", icon=_ic("mdi.format-header-pound"))
    from . import ribbon_more
    ribbon_more.page_layout(rb, b, w, _ic, ACCENT, _ICO, grid, heads)

    # ── Formulas ────────────────────────────────────────────────────
    ribbon_more.formulas(rb, b, w, _ic, ACCENT)

    # ── Data ────────────────────────────────────────────────────────
    da = rb.add_tab("Data")
    imp = b.menu("File", "Import")
    da.add_group("Get & Transform Data", large=[
        b.menu_act("Get\nData", xh.get_data(), imp)],
        rows=[[b.act("From Text/CSV", xh.from_text(),
                     w._import_text)],
              [b.act("From Excel", xh.from_workbook(),
                     w._import_excel)]])
    ribbon_more.data_sort_filter(da, b, w, _ic)
    da.add_group("Data Tools", large=[
        b.menu_act("Set Column\nAs X / Y", xh.set_xy(),
                   b.menu("Data", "Set Column As"))])
    da.add_group("Analyze", large=[
        b.act("Solver", xh.solver(), w._open_solver),
        b.act("Curve\nFitting", xh.curve_fitting(), w._open_fitting),
        b.act("Statistics", xh.statistics(),
              w._show_statistics),
        b.menu_act("Science\nTools", xh.science(),
                   w._science_btn.menu())])

    # ── Review ──────────────────────────────────────────────────────
    rv = rb.add_tab("Review")
    rv.add_group("Proofing", large=[
        b.act("Spelling", _ic("mdi.spellcheck", ACCENT), w._spell_check,
              tip="Spelling (F7)")],
        rows=[[(w._spell_live_act, "Check as You Type")]])
    rv.add_group("Comments", large=[
        b.act("New\nComment", xh.comment(), w._insert_comment),
        b.act("New\nNote", xh.note(), w._insert_note)])
    rv.add_group("Version History", large=[
        b.act("History", _ic("mdi.history"), w._open_history)],
        rows=[[b.act("Push", _ic("mdi.cloud-upload-outline"), w._vc_push)],
              [b.act("Pull", _ic("mdi.cloud-download-outline"),
                     w._vc_pull)]])
    share = b.menu("File", "Live Sharing")
    if share is not None:
        rv.add_group("Share", large=[
            b.menu_act("Share", _ic("mdi.account-multiple-plus", ACCENT),
                       share)])

    # ── View ────────────────────────────────────────────────────────
    ribbon_more.view(rb, b, w, _ic, grid, heads)
    ribbon_more.developer(rb, b, w, _ic, xh)

    # ── Examples / Help ─────────────────────────────────────────────
    ribbon_plot.build_examples(rb, b, w)
    hp = rb.add_tab("Help")
    hp.add_group("Help", large=[
        b.act("User\nGuide", _ic("mdi.book-open-variant", ACCENT),
              w._open_user_guide),
        b.act("Python\nHelp", _ic("mdi.language-python"),
              w._show_python_help)])
    # Claude reaches the workbook from its own app (MCP); the chat box
    # stays in the AI menu (Ctrl+Shift+A) for a local model.
    hp.add_group("AI", large=[
        b.act("Connect to\nClaude", _ic("mdi.lan-connect", ACCENT),
              w._open_mcp_dialog,
              tip="Let Claude Desktop, Claude Code or another assistant "
                  "work in this workbook")])
    from . import __version__
    from .feedback import coffee_icon, send_feedback, show_coffee
    hp.add_group("Feedback", large=[
        b.act("Send\nFeedback", _ic("mdi.email-edit-outline", ACCENT),
              lambda: send_feedback(__version__),
              tip="Email your feedback, with the version filled in"),
        b.act("Buy me\na Coffee", coffee_icon(),
              lambda: show_coffee(w),
              tip="Support kSheet: shows a QR code and the link")])
    hp.add_group("About", large=[
        b.act("Check for\nUpdates", _ic("mdi.update"),
              w._check_for_updates),
        b.act("About", _ic("mdi.information-outline"), w._show_about)])

    # Swap the classic toolbars for one bar holding the ribbon.
    for bar in w.findChildren(QToolBar):
        if bar.parent() is w:
            w.removeToolBar(bar)
            bar.hide()
    from . import title_bar
    title_bar.install(w)
    bar = QToolBar("Ribbon", w)
    bar.setObjectName("RibbonBar")
    bar.setMovable(False)
    bar.setFloatable(False)
    bar.setStyleSheet("QToolBar#RibbonBar { padding: 0; margin: 0; "
                      "border: none; spacing: 0; }")
    bar.addWidget(rb)
    w.addToolBar(Qt.TopToolBarArea, bar)
    if sys.platform != "darwin":
        _keep_shortcuts(w)
        w.menuBar().hide()
    rb.setCurrentIndex(0)
    # Chart Design and Format: shown only while a chart is selected.
    from . import chart_ribbon
    chart_ribbon.build(rb, b, w)
    # Layout: shown only while the Layout sheet tab is open.
    from . import layout_ribbon
    layout_ribbon.build(rb, b, w)

    from . import tooltips
    tooltips.apply(rb)
    # Icons drawn for a white ribbon turn light on the dark one.
    from . import theme
    theme.follow_theme(rb)
    return rb


def _merge_menu(w) -> QMenu:
    m = QMenu(w)
    m.addAction(icons.merge_cells_icon(20), "Merge & Center", w._merge_cells)
    m.addAction(icons.unmerge_cells_icon(20), "Unmerge Cells",
                w._unmerge_cells)
    return m


def _autosum_menu(w) -> QMenu:
    m = QMenu(w)
    for fn, label in (("SUM", "Sum"), ("AVERAGE", "Average"),
                      ("COUNT", "Count Numbers"), ("MAX", "Max"),
                      ("MIN", "Min")):
        m.addAction(label, lambda f=fn: w._autosum(f))
    m.addSeparator()
    m.addAction("More Functions…", w._open_insert_function_dialog)
    return m


def _category_rows(b: _Builder):
    """Excel's category buttons (Financial ▾, Logical ▾, …) taken from
    the Formulas menu, three to a row."""
    fm = b.menu("Formulas")
    if fm is None:
        return []
    glyph = {"Math": "mdi.calculator-variant", "Stat": "mdi.chart-bar",
             "Logic": "mdi.help-rhombus-outline", "Text": "mdi.format-text",
             "Date": "mdi.calendar-clock", "Look": "mdi.magnify",
             "Financ": "mdi.cash", "Eng": "mdi.cog-outline",
             "Info": "mdi.information-outline", "Trig": "mdi.math-sin"}
    btns = []
    for a in fm.actions():
        if not a.menu():
            continue
        name = short(a.text())
        icon = next((v for k, v in glyph.items() if name.startswith(k)),
                    "mdi.function")
        btn = b.menu_act(name, _ic(icon), a.menu())
        btn.setProperty("tip_category", True)
        btns.append(btn)
    rows = [[], [], []]
    for i, btn in enumerate(btns):
        rows[i % 3].append(btn)
    return rows


def _step_decimals(w, step: int) -> None:
    """Increase / Decrease Decimal over the 0, 0.0 … 0.0000 formats."""
    s = w._active_sheet()
    if s is None:
        return
    cur = getattr(s, "_col_formats", {}).get(s.table.currentColumn())
    cur = cur or "0.00"
    places = len(cur.split(".")[1]) if cur.startswith("0.") else 0
    places = max(0, min(4, places + step))
    w._set_number_format("0" if places == 0 else "0." + "0" * places)


def _keep_shortcuts(w) -> None:
    """With the menu bar hidden its actions' shortcuts stop firing;
    adding them to the window keeps Ctrl+S, Ctrl+Z, … alive."""
    def walk(menu: QMenu):
        for a in menu.actions():
            if a.menu():
                walk(a.menu())
            elif not a.shortcut().isEmpty():
                w.addAction(a)
    for a in w.menuBar().actions():
        if a.menu():
            walk(a.menu())


def _insert_table(w):
    from .tables_ui import insert_table
    insert_table(w)
