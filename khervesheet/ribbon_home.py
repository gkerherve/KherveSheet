"""The ribbon's Home tab, laid out like Excel's.

Clipboard (Paste ▾ | Cut, Copy, Format Painter), Font (face, size,
Grow / Shrink | B I U, borders, fill, font colour), Alignment (top /
middle / bottom, wrap | left / centre / right, merge), Number (format
list | currency ▾, %, comma, more / fewer decimals), Styles, Cells
(Insert / Delete / Format), Editing (AutoSum, Fill, Clear | Sort &
Filter, Find & Select). The commands Excel has there and KherveSheet
lacked — Format Painter, vertical alignment, Fill Down / Right, Delete,
Find, Go To — live here too.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QComboBox, QFontComboBox, QInputDialog, QMenu, QMessageBox,
    QTableWidgetSelectionRange, QToolButton,
)

from . import excel_icons_home as xh
from . import icons

# Excel's Number Format list: shown name → KherveSheet format string.
EXCEL_NUMBER_FORMATS = [
    ("General", "General"),
    ("Number", "0.00"),
    ("Currency", "Currency:$"),
    ("Accounting", "Accounting:$"),
    ("Short Date", "Date:%d/%m/%Y"),
    ("Long Date", "Date:%A, %d %B %Y"),
    ("Time", "Time:%H:%M:%S"),
    ("Percentage", "Percentage"),
    ("Fraction", "Fraction"),
    ("Scientific", "Sci:2"),
    ("Text", "Text"),
]

_EXCEL_SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36,
                48, 72]


def build_home(rb, b, w, ic, accent, ico) -> None:
    """Fill the Home tab. `b` is ribbon_tabs._Builder, `ic` its icon
    helper and `accent` its marker for accent-coloured icons."""
    fmt_cells = w._open_format_cells_dialog
    home = rb.add_tab("Home")

    # ── Clipboard ───────────────────────────────────────────────────
    paste_menu = QMenu(w)
    paste_menu.addAction(ic("mdi.content-paste"), "Paste", w._paste)
    paste_menu.addAction(ic("mdi.numeric"), "Paste Values",
                         w._paste_values)
    paste_menu.addAction(ic("mdi.swap-horizontal"), "Transpose",
                         w._transpose_selection)
    paste_menu.addSeparator()
    paste_menu.addAction("Paste Special…", lambda: _paste_special(w))
    paste = b.act("Paste", xh.paste(), w._paste,
                  menu=paste_menu, tip="Paste (Ctrl+V)")
    painter = b.act("Format Painter", xh.format_painter(),
                    lambda: _format_painter(w),
                    tip="Format Painter: copy the formatting of the "
                        "current cell, or the look of the selected chart, "
                        "then select the cells or click the chart to "
                        "apply it to")
    home.add_group("Clipboard", large=[paste], rows=[
        [b.act("Cut", xh.cut(), w._cut, tip="Cut (Ctrl+X)")],
        [b.act("Copy", xh.copy(), w._copy,
               tip="Copy (Ctrl+C)")],
        [painter]], text=False)

    # ── Font ────────────────────────────────────────────────────────
    font_combo = QFontComboBox()
    font_combo.setCurrentFont(w._font_combo.currentFont())
    font_combo.setFixedWidth(150)
    font_combo.currentFontChanged.connect(w._apply_font_family)
    size_combo = QComboBox()
    size_combo.setEditable(True)
    size_combo.setFixedWidth(52)
    for i in range(w._font_size.count()):
        size_combo.addItem(w._font_size.itemText(i))
    size_combo.setCurrentText(w._font_size.currentText())
    size_combo.currentTextChanged.connect(w._apply_font_size)
    for cb in (font_combo, size_combo):
        cb.setFocusPolicy(Qt.ClickFocus)
    w._font_combo, w._font_size = font_combo, size_combo
    font_combo.setProperty("tip_key", "font")
    size_combo.setProperty("tip_key", "size")
    grow = b.act("Increase Font Size", xh.grow_font(),
                 lambda: _step_font(w, +1), tip="Increase Font Size")
    shrink = b.act("Decrease Font Size", xh.shrink_font(),
                   lambda: _step_font(w, -1), tip="Decrease Font Size")

    def twin(old: QToolButton, slot_name: str) -> QToolButton:
        """A small ribbon copy of a classic-toolbar menu button."""
        t = QToolButton()
        t.setIcon(old.icon())
        t.setToolTip(old.toolTip())
        t.setMenu(old.menu())
        t.setPopupMode(old.popupMode())
        t.setAutoRaise(True)
        t.setFocusPolicy(Qt.NoFocus)
        t.setIconSize(QSize(16, 16))
        slot = getattr(w, slot_name, None) if slot_name else None
        if slot is not None:
            t.clicked.connect(slot)
        return t

    borders = twin(w._border_btn, "")
    fill = twin(w._fill_btn, "_apply_last_fill_color")
    fcolor = twin(w._font_color_btn, "_apply_last_font_color")
    w._fill_btn, w._font_color_btn = fill, fcolor
    for t, key in ((borders, "borders"), (fill, "fill"), (fcolor, "fcolor")):
        t.setProperty("tip_key", key)
    w._ico = 16
    for act, icon in ((w._bold_act, xh.bold()), (w._italic_act, xh.italic()),
                      (w._underline_act, xh.underline()),
                      (w._align_left_act, xh.align_left()),
                      (w._align_center_act, xh.align_center()),
                      (w._align_right_act, xh.align_right())):
        act.setIcon(icon)
    home.add_group("Font", rows=[
        [font_combo, size_combo, grow, shrink],
        [w._bold_act, w._italic_act, w._underline_act, borders, fill,
         fcolor]], text=False, launcher=fmt_cells)

    # ── Alignment ───────────────────────────────────────────────────
    top = b.act("Top Align", xh.align_top(),
                lambda: _set_valign(w, Qt.AlignTop))
    mid = b.act("Middle Align", xh.align_middle(),
                lambda: _set_valign(w, Qt.AlignVCenter))
    bot = b.act("Bottom Align", xh.align_bottom(),
                lambda: _set_valign(w, Qt.AlignBottom))
    wrap = b.find("Format", "Wrap Text")
    if wrap:
        wrap.setIcon(xh.wrap_text())
    merge_menu = QMenu(w)
    merge_menu.addAction(icons.merge_cells_icon(20), "Merge & Center",
                         w._merge_cells)
    merge_menu.addAction(icons.unmerge_cells_icon(20), "Unmerge Cells",
                         w._unmerge_cells)
    merge = b.act("Merge & Center", xh.merge_center(),
                  w._toggle_merge, menu=merge_menu)
    orient_menu = QMenu(w)
    for label, icon, angle in (
            ("Angle Counterclockwise", "mdi.format-text-rotation-angle-up",
             45),
            ("Angle Clockwise", "mdi.format-text-rotation-angle-down", -45),
            ("Vertical Text", "mdi.format-text-rotation-vertical", 255),
            ("Rotate Text Up", "mdi.format-text-rotation-up", 90),
            ("Rotate Text Down", "mdi.format-text-rotation-down", -90)):
        orient_menu.addAction(ic(icon), label,
                              lambda a=angle: _set_rotation(w, a))
    orient_menu.addSeparator()
    orient_menu.addAction("No Rotation", lambda: _set_rotation(w, None))
    orient = b.act("Orientation", xh.orientation(),
                   lambda: _set_rotation(w, 45), menu=orient_menu)
    dec_ind = b.act("Decrease Indent", xh.decrease_indent(),
                    lambda: _step_indent(w, -1))
    inc_ind = b.act("Increase Indent", xh.increase_indent(),
                    lambda: _step_indent(w, +1))
    home.add_group("Alignment", rows=[
        [top, mid, bot, orient],
        [w._align_left_act, w._align_center_act, w._align_right_act]
        + ([wrap] if wrap else []),
        [dec_ind, inc_ind, merge]], text=False, launcher=fmt_cells)

    # ── Number ──────────────────────────────────────────────────────
    num = QComboBox()
    for name, fmt in EXCEL_NUMBER_FORMATS:
        num.addItem(name, fmt)
    num.insertSeparator(num.count())
    num.addItem("More Number Formats…", None)
    num.setFixedWidth(150)
    num.setFocusPolicy(Qt.NoFocus)
    num.setProperty("tip_key", "number")

    def on_num(i: int) -> None:
        fmt = num.itemData(i)
        if fmt is None:
            fmt_cells()
        else:
            w._set_number_format(fmt)
    num.activated.connect(on_num)
    w._ribbon_number_combo = num
    cur_menu = QMenu(w)
    for label, sym in (("$ English (United States)", "$"),
                       ("£ English (United Kingdom)", "£"),
                       ("€ Euro", "€"), ("¥ Japanese", "¥"),
                       ("CHF Swiss", "CHF ")):
        cur_menu.addAction(label, lambda s=sym:
                           w._set_number_format("Accounting:" + s))
    cur_menu.addSeparator()
    cur_menu.addAction("More Accounting Formats…", fmt_cells)
    cur = b.act("Accounting Number Format", xh.accounting(),
                lambda: w._set_number_format("Accounting:$"),
                menu=cur_menu)
    pct = b.act("Percent Style", xh.percent(),
                lambda: w._set_number_format("Percent:0"),
                tip="Percent Style (Ctrl+Shift+%)")
    comma = b.act("Comma Style", xh.comma(),
                  lambda: w._set_number_format("Accounting:"),
                  tip="Comma Style: thousands separator, 2 decimals")
    from .ribbon_tabs import _step_decimals
    inc = b.act("Increase Decimal", xh.increase_decimal(),
                lambda: _step_decimals(w, +1))
    dec = b.act("Decrease Decimal", xh.decrease_decimal(),
                lambda: _step_decimals(w, -1))
    home.add_group("Number", rows=[[num], [cur, pct, comma, inc, dec]],
                   text=False, launcher=fmt_cells)
    _track_number_format(w, num)

    # ── Styles ──────────────────────────────────────────────────────
    from .cond_format import build_menu as cond_menu
    home.add_group("Styles", large=[
        b.menu_act("Conditional\nFormatting", xh.conditional_formatting(),
                   cond_menu(w)),
        b.menu_act("Format\nas Table", xh.format_as_table(),
                   _format_as_table_menu(w)),
        b.act("Cell\nStyles", xh.cell_styles(), fmt_cells)])

    # ── Cells ───────────────────────────────────────────────────────
    ins_cells = QMenu(w)
    ins_cells.addAction("Insert Cells…", lambda: _sheet_call(
        w, "_insert_cells"))
    ins_cells.addAction("Insert Sheet Rows", w._insert_row_above)
    ins_cells.addAction("Insert Sheet Columns", w._insert_column)
    ins_cells.addSeparator()
    ins_cells.addAction("Insert Sheet", lambda: w._workbook.add_sheet())
    del_cells = QMenu(w)
    del_cells.addAction("Delete Cells…", lambda: _sheet_call(
        w, "_delete_cells"))
    del_cells.addAction("Delete Sheet Rows", lambda: _sheet_call(
        w, "_delete_selected_rows"))
    del_cells.addAction("Delete Sheet Columns", lambda: _delete_columns(w))
    fmt_menu = QMenu(w)
    fmt_menu.addAction("Row Height…", w._format_row_height)
    fmt_menu.addAction("Column Width…", w._format_col_width)
    fmt_menu.addSeparator()
    fmt_menu.addAction("Format Cells…", fmt_cells)
    home.add_group("Cells", rows=[
        [b.menu_act("Insert", xh.insert_cells(), ins_cells)],
        [b.menu_act("Delete", xh.delete_cells(), del_cells)],
        [b.menu_act("Format", xh.format_cells(), fmt_menu)]])

    # ── Editing ─────────────────────────────────────────────────────
    from .ribbon_tabs import _autosum_menu
    fill_menu = QMenu(w)
    fill_menu.addAction(ic("mdi.arrow-down"), "Down",
                        lambda: _fill(w, "down"))
    fill_menu.addAction(ic("mdi.arrow-right"), "Right",
                        lambda: _fill(w, "right"))
    clear_menu = QMenu(w)
    clear_menu.addAction("Clear All", w._clear)
    clear_menu.addAction("Clear Formats", lambda: _clear_formats(w))
    clear_menu.addAction("Clear Contents", w._clear)
    sort_menu = QMenu(w)
    sort_menu.addAction(ic("mdi.sort-alphabetical-ascending"),
                        "Sort A to Z", w._sort_asc)
    sort_menu.addAction(ic("mdi.sort-alphabetical-descending"),
                        "Sort Z to A", w._sort_desc)
    from PyQt5.QtWidgets import QAction
    from .auto_filter import toggle_filter
    w._filter_act = QAction(xh.filter_large(), "Filter", w)
    w._filter_act.setShortcut("Ctrl+Shift+L")
    w._filter_act.setToolTip("Filter (Ctrl+Shift+L)")
    w._filter_act.triggered.connect(lambda: toggle_filter(w))
    w.addAction(w._filter_act)
    sort_menu.addSeparator()
    sort_menu.addAction(w._filter_act)
    find_menu = QMenu(w)
    find_menu.addAction(ic("mdi.magnify"), "Find…", lambda: _find(w))
    find_menu.addAction(ic("mdi.find-replace"), "Replace…",
                        lambda: _replace(w))
    find_menu.addAction(ic("mdi.arrow-right-bold"), "Go To…",
                        lambda: _goto(w))
    w._find_menu = find_menu
    home.add_group("Editing", small_first=True, large=[
        b.menu_act("Sort &&\nFilter", xh.sort_filter(), sort_menu),
        b.menu_act("Find &&\nSelect", xh.find_select(),
                   find_menu)], rows=[
        [b.act("AutoSum", xh.autosum_small(),
               lambda: w._autosum("SUM"), menu=_autosum_menu(w))],
        [b.menu_act("Fill", xh.fill_down(), fill_menu)],
        [b.menu_act("Clear", xh.clear(), clear_menu)]], text=False)

    home.add_group("Analysis", large=[
        b.act("Solver", xh.solver(), w._open_solver),
        b.act("Curve\nFitting", xh.curve_fitting(), w._open_fitting)])


# ── commands ────────────────────────────────────────────────────────

def _sheet_call(w, name: str) -> None:
    s = w._active_sheet()
    if s is not None:
        getattr(s, name)()


def _delete_columns(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    cols = sorted({i.column() for i in s.table.selectedIndexes()}
                  or {s.table.currentColumn()}, reverse=True)
    for c in cols:
        if c >= 0:
            s._delete_column(c)


def _step_font(w, step: int) -> None:
    """Excel's Grow / Shrink Font: the next size in its size list."""
    try:
        cur = float(w._font_size.currentText())
    except ValueError:
        cur = 11
    if step > 0:
        new = next((x for x in _EXCEL_SIZES if x > cur), _EXCEL_SIZES[-1])
    else:
        new = next((x for x in reversed(_EXCEL_SIZES) if x < cur),
                   _EXCEL_SIZES[0])
    w._font_size.setCurrentText(str(new))      # applies via the signal


def _set_valign(w, flag) -> None:
    """Top / Middle / Bottom: change the vertical part of the alignment,
    keep the horizontal one."""
    s = w._active_sheet()
    if s is None:
        return
    keys = w._selected_cell_keys()
    old = w._push_format_undo(s, keys)
    vmask = int(Qt.AlignTop | Qt.AlignVCenter | Qt.AlignBottom)
    s.table.blockSignals(True)
    for it in w._selected_items():
        a = int(it.textAlignment()) or int(Qt.AlignLeft)
        a = (a & ~vmask) | int(flag)
        it.setTextAlignment(a)
        w._cell_fmt(s, it.row(), it.column()).alignment = a
    s.table.blockSignals(False)
    w._finish_format_undo(s, old, "Alignment")


def _set_formats(w, s, new: dict, label: str) -> None:
    """Give each cell in `new` that CellFormat (None = no format),
    repaint, and push one undo step."""
    from .sheet import FormatCellsCmd, _snapshot_format
    old = {k: _snapshot_format(s._cell_formats.get(k)) for k in new}
    cmd = FormatCellsCmd(s, old, new, label)
    cmd._apply(new)
    if w._undo_stack is not None:
        w._undo_stack.push(cmd)          # its first redo is a no-op


def _change_cells(w, label: str, change) -> None:
    """Apply `change(CellFormat)` to a copy of each selected cell's
    format and push it as one undo step."""
    s = w._active_sheet()
    if s is None:
        return
    from .cellformat import CellFormat
    from .sheet import _snapshot_format
    new = {}
    for k in w._selected_cell_keys():
        cf = _snapshot_format(s._cell_formats.get(k)) or CellFormat()
        change(cf)
        new[k] = None if cf.is_empty() else cf
    _set_formats(w, s, new, label)


def _step_indent(w, step: int) -> None:
    def change(cf):
        cf.indent = max(0, min(15, (cf.indent or 0) + step)) or None
        # Excel indents from the side the text is aligned to; a cell
        # with no alignment gets Left, as Excel does.
        if cf.indent and not cf.alignment:
            cf.alignment = int(Qt.AlignLeft | Qt.AlignBottom)
    _change_cells(w, "Indent", change)


def _set_rotation(w, angle) -> None:
    def change(cf):
        cf.rotation = angle
    _change_cells(w, "Orientation", change)


def _clear_formats(w) -> None:
    s = w._active_sheet()
    if s is not None:
        _set_formats(w, s, {k: None for k in w._selected_cell_keys()},
                     "Clear Formats")


def _fill(w, direction: str) -> None:
    """Fill Down / Right: copy the first row (column) of the selection
    into the rest, shifting formula references — the drag-fill's copy."""
    s = w._active_sheet()
    if s is None:
        return
    sel = s.table.selectedRanges()
    if not sel:
        return
    r = sel[0]
    if direction == "down":
        if r.rowCount() < 2:
            return
        s._fill_anchor_range = QTableWidgetSelectionRange(
            r.topRow(), r.leftColumn(), r.topRow(), r.rightColumn())
        s._fill_end_row = r.bottomRow()
        s._fill_end_col = r.rightColumn()
        s._apply_fill_down()
    else:
        if r.columnCount() < 2:
            return
        s._fill_anchor_range = QTableWidgetSelectionRange(
            r.topRow(), r.leftColumn(), r.bottomRow(), r.leftColumn())
        s._fill_end_row = r.bottomRow()
        s._fill_end_col = r.rightColumn()
        s._apply_fill_right()
    s._fill_anchor_range = None


def _format_painter(w) -> None:
    """Copy the selected chart's look, or else the current cell's
    format; the next chart clicked, or the next selection, receives it."""
    s = w._active_sheet()
    if s is None:
        return
    from .chart_ribbon import selected_chart
    _sheet, chart = selected_chart(w)
    if chart is not None:
        from . import chart_painter
        chart_painter.pick(w, chart)
        return
    from .cellformat import CellFormat
    r, c = s.table.currentRow(), s.table.currentColumn()
    src = s._cell_formats.get((r, c))
    snap = src.to_dict() if src is not None else {}
    num_fmt = s._col_formats.get(c)
    s.table.viewport().setCursor(Qt.CrossCursor)

    def apply() -> None:
        try:
            s.table.itemSelectionChanged.disconnect(apply)
        except TypeError:
            pass
        s.table.viewport().unsetCursor()
        _set_formats(w, s, {
            k: CellFormat.from_dict(dict(snap)) if snap else None
            for k in w._selected_cell_keys()}, "Format Painter")
        if num_fmt is not None:
            w._set_number_format(num_fmt)

    s.table.itemSelectionChanged.connect(apply)


def _paste_special(w) -> None:
    choice, ok = QInputDialog.getItem(
        w, "Paste Special", "Paste:", ["All", "Values", "Transpose"], 0,
        False)
    if ok:
        {"All": w._paste, "Values": w._paste_values,
         "Transpose": w._transpose_selection}[choice]()


def _all_cells(s):
    t = s.table
    for r in range(t.rowCount()):
        for c in range(t.columnCount()):
            it = t.item(r, c)
            if it is not None and it.text():
                yield r, c, it


def _find(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    text, ok = QInputDialog.getText(w, "Find", "Find what:",
                                    text=getattr(w, "_last_find", ""))
    if not ok or not text:
        return
    w._last_find = text
    start = (s.table.currentRow(), s.table.currentColumn())
    hits = [(r, c) for r, c, it in _all_cells(s)
            if text.lower() in it.text().lower()
            or text.lower() in str(s._cell_formulas.get((r, c), "")).lower()]
    if not hits:
        QMessageBox.information(w, "Find",
                                f"KherveSheet cannot find “{text}”.")
        return
    nxt = next((h for h in hits if h > start), hits[0])
    s.table.setCurrentCell(*nxt)


def cell_source(s, r, c) -> str:
    """What the user would have typed: the formula, else the exact
    number behind a formatted display, else the text."""
    f = s._cell_formulas.get((r, c))
    if f:
        return f
    it = s.table.item(r, c)
    text = it.text() if it else ""
    known = getattr(s, "_precise", {}).get((r, c))
    if known is not None and known[0] == text:
        v = known[1]
        return str(int(v)) if v == int(v) and abs(v) < 1e15 else repr(v)
    return text


def edit_cells(w, s, changes, label: str) -> None:
    """Apply [(row, col, old, new)] as typed sources, one undo step."""
    changes = [ch for ch in changes if ch[2] != ch[3]]
    if not changes:
        return
    from .sheet import BulkCellEditCmd
    s._apply_cell_sources([(r, c, new) for r, c, _o, new in changes])
    if w._undo_stack is not None:
        w._undo_stack.push(BulkCellEditCmd(s, changes, label))


def _replace(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    what, ok = QInputDialog.getText(w, "Replace", "Find what:")
    if not ok or not what:
        return
    rep, ok = QInputDialog.getText(w, "Replace", "Replace with:")
    if not ok:
        return
    changes = []
    for r, c, _it in list(_all_cells(s)):
        src = cell_source(s, r, c)
        if what in src:
            changes.append((r, c, src, src.replace(what, rep)))
    edit_cells(w, s, changes, "Replace")
    n = len(changes)
    QMessageBox.information(w, "Replace",
                            f"All done. KherveSheet made {n} replacement"
                            f"{'' if n == 1 else 's'}.")


def _goto(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    ref, ok = QInputDialog.getText(w, "Go To", "Reference:")
    if not ok or not ref.strip():
        return
    if not goto_ref(s, ref):
        QMessageBox.warning(w, "Go To", "Reference isn't valid.")


def goto_ref(s, ref: str) -> bool:
    """Select a cell (B12) or range (A1:D20) — Go To and the Name Box."""
    import re
    m = re.fullmatch(r"\s*\$?([A-Za-z]+)\$?(\d+)"
                     r"(?::\$?([A-Za-z]+)\$?(\d+))?\s*", ref)
    if not m:
        return False

    def col(letters: str) -> int:
        n = 0
        for ch in letters.upper():
            n = n * 26 + ord(ch) - 64
        return n - 1
    r1, c1 = int(m.group(2)) - 1, col(m.group(1))
    s.table.setCurrentCell(r1, c1)
    if m.group(3):
        r2, c2 = int(m.group(4)) - 1, col(m.group(3))
        s.table.clearSelection()
        s.table.setRangeSelected(QTableWidgetSelectionRange(
            min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)), True)
    s.table.setFocus()
    return True


def _track_number_format(w, combo: QComboBox) -> None:
    """Show the current cell's format in the list, as Excel does."""
    by_fmt = {fmt: name for name, fmt in EXCEL_NUMBER_FORMATS}
    legacy = {"0": "Number", "0.0": "Number", "0.000": "Number",
              "0.0000": "Number", "Scientific": "Scientific",
              "Currency": "Currency", "Date": "Short Date",
              "Time": "Time", "Percent:0": "Percentage"}

    def refresh(*_):
        s = w._active_sheet()
        if s is None:
            return
        fmt = s._col_formats.get(s.table.currentColumn()) or "General"
        name = by_fmt.get(fmt) or legacy.get(fmt)
        if name is None:
            head = fmt.split(":", 1)[0]
            name = {"Currency": "Currency", "Accounting": "Accounting",
                    "Date": "Short Date", "Time": "Time",
                    "Sci": "Scientific"}.get(head, "General")
        i = combo.findText(name)
        if i >= 0 and i != combo.currentIndex():
            combo.setCurrentIndex(i)

    w._refresh_number_combo = refresh
    from PyQt5.QtCore import QTimer
    timer = QTimer(combo)
    timer.setInterval(300)
    timer.timeout.connect(refresh)
    timer.start()


def _format_as_table_menu(w):
    from .tables_ui import format_menu
    return format_menu(w)
