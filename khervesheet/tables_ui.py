"""Excel tables on the desktop grid: Insert ▸ Table (Ctrl+T), the Table
menu on a table's cells, painting a table style under the cells' own
formats, AutoExpansion while typing, and the undo command that puts a
sheet's tables back.

The table operations themselves (add a row, totals row, resize, convert
to range …) are the ones macros use (``core.vba.excel_tables``), run
through :class:`vba_host.DesktopHost`, so the user and a macro change a
table the same way and each change is one undo step.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from types import SimpleNamespace

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QIcon, QPen, QPixmap, QPainter
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog,
    QLabel, QLineEdit, QMessageBox, QUndoCommand, QVBoxLayout,
)

from .core import tables as T


# ── state and undo ───────────────────────────────────────────────────
def sheets_of(s) -> list:
    wb = s._workbook()
    return wb.all_sheets() if wb is not None else [s]


def snapshot(s) -> list:
    return [t.to_dict() for t in s._tables]


def refresh(s, gone=()) -> None:
    """Formulas with structured references worked out again; repaint."""
    sheets = sheets_of(s)
    T.refresh_formulas(sheets, gone)
    for x in sheets:
        x.table.viewport().update()


def restore(s, snap) -> None:
    gone = [t.name for t in s._tables]
    s._tables[:] = [T.Table.from_dict(d) for d in snap]
    refresh(s, gone)
    rows(s)


def rows(s) -> None:
    """Rows hidden or shown again for the tables' filters."""
    from .auto_filter import apply_rows
    apply_rows(s)


class TablesCmd(QUndoCommand):
    """A sheet's tables before and after a change."""

    def __init__(self, sheet, before, after, label="Table"):
        super().__init__(label)
        self.s, self.before, self.after = sheet, before, after
        self._first = True

    def undo(self):
        restore(self.s, self.before)

    def redo(self):
        if self._first:
            self._first = False
            return
        restore(self.s, self.after)


def full_state(sheet) -> tuple:
    """The sheet's tables and the workbook's defined names: what moves
    along when rows or columns are inserted or deleted."""
    from .core.names import to_list
    wb = sheet._workbook()
    return snapshot(sheet), to_list(getattr(wb, "defined_names", None) or {}
                                    if wb is not None else {})


def shift_for(sheet, axis, at, n):
    """Rows / columns inserted or deleted: move the tables and the names
    and return (before, after) for the command to undo and redo with."""
    before = full_state(sheet)
    if not before[0] and not before[1]:
        return None
    T.shift(sheet._tables, axis, at, n)
    if before[1]:
        from .core.names import shift
        wb = sheet._workbook()
        if shift(wb.defined_names, wb.name_of_sheet(sheet), axis, at, n):
            wb.names_changed()
    after = full_state(sheet)
    if before == after:
        return None
    if before[0] != after[0]:
        refresh(sheet, [d["name"] for d in before[0]])
    return before, after


def put(sheet, pair, which) -> None:
    if pair is None:
        return
    tables, names = pair[which]
    if tables != snapshot(sheet):
        restore(sheet, tables)
    if pair[0][1] != pair[1][1]:
        from .core.names import from_list
        wb = sheet._workbook()
        wb.defined_names.clear()
        wb.defined_names.update(from_list(names))
        wb.names_changed()


# ── typing ───────────────────────────────────────────────────────────
def after_edit(s, row, col, source, typed) -> None:
    """A cell changed on a sheet with tables.  When the user typed it:
    AutoExpansion and calculated columns; a header cell retyped renames
    its column in every formula (Excel).  Column names always follow the
    header cells."""
    stack = s._undo_stack
    if typed and source:
        before = snapshot(s)
        grew = T.grow_for_entry(s._tables, row, col, source)
        if grew is not None:
            if stack is not None:
                stack.push(TablesCmd(s, before, snapshot(s),
                                     "Table AutoExpansion"))
            fill = [(r, c, f) for r, c, f in T.calculated_fill(
                grew, lambda r, c: s._cell_formulas.get(
                    (r, c), s.cell_text(r, c)), row)
                if not s.cell_text(r, c)]
            if fill:
                _write(s, fill, "Fill calculated column")
            T.sync_columns(grew, s.cell_text)
            refresh(s)
            return
    t = T.table_at(s._tables, row, col)
    if t is None or not (t.header and row == t.r1):
        return
    old = list(t.columns)
    if not T.sync_columns(t, s.cell_text):
        return
    if typed:
        for a, b in zip(old, t.columns):
            if a != b:
                _rename_column(s, t, a, b)
    refresh(s)


def _write(s, cells, label) -> None:
    """Write ``(r, c, source)`` to *s* as one undo step."""
    from .sheet import BulkCellEditCmd
    changes = [(r, c, s._cell_formulas.get((r, c), s.cell_text(r, c)), src)
               for r, c, src in cells]
    s._apply_cell_sources(cells)
    if s._undo_stack is not None and changes:
        cmd = BulkCellEditCmd(s, changes, label)
        s._undo_stack.push(cmd)


def _rename_column(s, t, old, new) -> None:
    for x in sheets_of(s):
        edits = []
        for (r, c), f in list(x._cell_formulas.items()):
            g = T.rename_column_in_formula(f, t, old, new, x, r, c,
                                           x._tables)
            if g != f:
                edits.append((r, c, g))
        if edits:
            _write(x, edits, "Rename table column")


# ── operations through the macro host ────────────────────────────────
def run(win, label, fn):
    """Run ``fn(app)`` against the window as one undo step; a refusal
    (overlap, bad name …) is shown, not raised."""
    from .core.vba.values import VbaError
    from .vba_host import DesktopHost
    host = DesktopHost(win)
    app = SimpleNamespace(host=host, sheet_object=lambda name: None)
    host.begin(label)
    try:
        return fn(app)
    except VbaError as exc:
        QMessageBox.warning(win, "Table", exc.description or str(exc))
    finally:
        host.end()


def _active(win):
    s = win._active_sheet() if hasattr(win, "_active_sheet") else None
    return s


def _sheet_name(s):
    wb = s._workbook()
    return wb.name_of_sheet(s) if wb is not None else ""


class CreateTableDialog(QDialog):
    def __init__(self, parent, ref, header):
        super().__init__(parent)
        self.setWindowTitle("Create Table")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.ref = QLineEdit(ref)
        form.addRow(QLabel("Where is the data for your table?"))
        form.addRow(self.ref)
        lay.addLayout(form)
        self.header = QCheckBox("My table has headers")
        self.header.setChecked(header)
        lay.addWidget(self.header)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


def _parse_ref(text):
    from .ai_tools import parse_a1
    text = text.replace("$", "").split("!")[-1].strip()
    a, _, b = text.partition(":")
    r1, c1 = parse_a1(a)
    r2, c2 = parse_a1(b) if b else (r1, c1)
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def insert_table(win, style=T.DEFAULT_STYLE) -> None:
    """Insert ▸ Table: the selection (one cell: the data around it)."""
    from .sort_ops import current_region
    s = _active(win)
    if s is None:
        return
    rngs = s.table.selectedRanges()
    if rngs and (rngs[0].rowCount() > 1 or rngs[0].columnCount() > 1):
        g = rngs[0]
        r1, c1, r2, c2 = (g.topRow(), g.leftColumn(), g.bottomRow(),
                          g.rightColumn())
    else:
        r = max(s.table.currentRow(), 0)
        c = max(s.table.currentColumn(), 0)
        r1, c1, r2, c2 = current_region(s, r, c)
    if T.table_at(s._tables, r1, c1):
        QMessageBox.information(win, "Table",
                                "The selection is already in a table.")
        return
    guess = T.guess_header(lambda r, c: _plain(s, r, c), r1, c1, r2, c2)
    dlg = CreateTableDialog(win, "$" + T.a1_range(r1, c1, r2, c2, True)
                            .lstrip("$"), guess)
    if dlg.exec_() != QDialog.Accepted:
        return
    try:
        r1, c1, r2, c2 = _parse_ref(dlg.ref.text())
    except Exception:
        QMessageBox.warning(win, "Table", "That reference isn't valid.")
        return
    from .core.vba import excel_tables as X
    name = _sheet_name(s)
    has = X.XL_YES if dlg.header.isChecked() else X.XL_NO
    run(win, "Insert Table",
        lambda app: X.create(app, name, r1, c1, r2, c2, has,
                             style=style))
    s.table.viewport().update()


def format_menu(win):
    """Home ▸ Format as Table: Excel's style gallery.  A style picked
    inside a table restyles it; elsewhere it makes the selection a table
    in that style."""
    from PyQt5.QtWidgets import (QGridLayout, QMenu, QToolButton, QWidget,
                                 QWidgetAction)
    menu = QMenu(win)

    def build():
        menu.clear()
        for group in ("Light", "Medium", "Dark"):
            menu.addSection(group)
            box = QWidget()
            grid = QGridLayout(box)
            grid.setContentsMargins(6, 2, 6, 2)
            grid.setSpacing(3)
            names = [n for n in T.style_names() if group in n]
            for i, name in enumerate(names):
                btn = QToolButton()
                btn.setIcon(_style_icon(name))
                btn.setIconSize(QPixmap(28, 20).size())
                btn.setAutoRaise(True)
                btn.setToolTip(name.replace("TableStyle", "Table Style "))
                btn.clicked.connect(
                    lambda _=False, n=name: (menu.close(),
                                             format_as_table(win, n)))
                grid.addWidget(btn, i // 7, i % 7)
            act = QWidgetAction(menu)
            act.setDefaultWidget(box)
            menu.addAction(act)

    menu.aboutToShow.connect(build)
    return menu


def format_as_table(win, style) -> None:
    s = _active(win)
    if s is None:
        return
    t = T.table_at(s._tables, max(s.table.currentRow(), 0),
                   max(s.table.currentColumn(), 0))
    if t is not None:
        sheet = _sheet_name(s)
        run(win, "Table style", lambda app: _set_style(app, sheet, t, style))
        return
    insert_table(win, style)


def _plain(s, r, c):
    v = s._value(r, c)
    from .core.values import BLANK
    return None if v is BLANK else v


# ── the Table menu (right-click in a table) ──────────────────────────
def add_menu(menu, s, row, col) -> None:
    t = T.table_at(s._tables, row, col)
    if t is None:
        return
    from .core.vba import excel_tables as X
    win = s.window()
    sheet = _sheet_name(s)
    sub = menu.addMenu("Table")

    def op(label, fn):
        return lambda _=False: run(win, label, fn)

    if t.in_body(row, col):
        k = row - t.body_r1 + 1
        sub.addAction("Insert Table Row Above",
                      op("Insert table row",
                         lambda app: X.add_row(app, t, k)))
        sub.addAction("Delete Table Row",
                      op("Delete table row",
                         lambda app: X.delete_row(app, t, row)))
    sub.addAction("Insert Table Column to the Left",
                  op("Insert table column",
                     lambda app: X.add_column(app, t, col - t.c1 + 1)))
    if t.col_count > 1:
        sub.addAction("Delete Table Column",
                      op("Delete table column",
                         lambda app: X.delete_column(app, t, col - t.c1)))
    sub.addSeparator()

    def toggle(label, attr, fn=None):
        a = sub.addAction(label)
        a.setCheckable(True)
        a.setChecked(getattr(t, attr))
        if fn is None:
            def fn(app, on):
                setattr(t, attr, on)
                app.host.tables_changed(sheet)
        a.triggered.connect(lambda on: run(win, label,
                                           lambda app: fn(app, on)))

    toggle("Header Row", "header",
           lambda app, on: X.show_headers(app, t, on))
    toggle("Total Row", "totals",
           lambda app, on: X.show_totals(app, t, on))
    if t.header:
        a = sub.addAction("Filter Button")
        a.setCheckable(True)
        a.setChecked(t.filter_button)
        a.triggered.connect(lambda on: _buttons(win, s, t, on))
    toggle("Banded Rows", "banded_rows")
    toggle("Banded Columns", "banded_cols")
    toggle("First Column", "first_col")
    toggle("Last Column", "last_col")
    styles = sub.addMenu("Table Style")
    for group in ("Light", "Medium", "Dark"):
        g = styles.addMenu(group)
        for name in T.style_names():
            if group not in name:
                continue
            a = g.addAction(_style_icon(name), name.replace("TableStyle",
                                                            ""))
            a.setCheckable(True)
            a.setChecked(name == t.style)
            a.triggered.connect(
                lambda _=False, n=name: run(win, "Table style",
                                            lambda app: _set_style(
                                                app, sheet, t, n)))
    none = styles.addAction("None")
    none.triggered.connect(lambda: run(win, "Table style",
                                       lambda app: _set_style(
                                           app, sheet, t, "")))
    sub.addSeparator()
    sub.addAction("Rename Table…", lambda: _rename(win, t))
    sub.addAction("Resize Table…", lambda: _resize(win, s, t))
    sub.addAction("Convert to Range",
                  op("Convert to range", lambda app: X.unlist(app, t)))


def _buttons(win, s, t, on):
    from .auto_filter import set_buttons
    set_buttons(win, s, t, on)


def _set_style(app, sheet, t, name):
    t.style = name
    app.host.tables_changed(sheet)


def _rename(win, t):
    from .core.vba import excel_tables as X
    new, ok = QInputDialog.getText(win, "Rename Table", "Table Name:",
                                   text=t.name)
    if ok and new.strip() and new.strip() != t.name:
        run(win, "Rename table", lambda app: X.rename(app, t, new.strip()))


def _resize(win, s, t):
    from .core.vba import excel_tables as X
    from .core.vba.excel_range import Range
    text, ok = QInputDialog.getText(
        win, "Resize Table", "Select the new data range for your table:",
        text="$" + T.a1_range(t.r1, t.c1, t.r2, t.c2, True).lstrip("$"))
    if not ok:
        return
    try:
        box = _parse_ref(text)
    except Exception:
        QMessageBox.warning(win, "Table", "That reference isn't valid.")
        return
    sheet = _sheet_name(s)
    run(win, "Resize table",
        lambda app: X.resize(app, t, Range(app, sheet, [box])))


def _style_icon(name) -> QIcon:
    look = T.style_look(name)
    pm = QPixmap(28, 20)
    pm.fill(QColor("white"))
    p = QPainter(pm)
    rows = 5
    h = 20 / rows
    for i in range(rows):
        if i == 0:
            bg = look["header_bg"]
        else:
            bg = look["band"] if i % 2 == 1 else look["body"]
        if bg:
            p.fillRect(0, round(i * h), 28, round(h) + 1, QColor(bg))
        if look["line"] and (look["hlines"] or look["grid"]):
            p.setPen(QPen(QColor(look["line"]), 1))
            p.drawLine(0, round((i + 1) * h) - 1, 27, round((i + 1) * h) - 1)
    if look["header_line"]:
        p.setPen(QPen(QColor(look["header_line"]), 1))
        p.drawLine(0, round(h), 27, round(h))
    p.setPen(QPen(QColor("#A0A0A0"), 1))
    p.drawRect(0, 0, 27, 19)
    p.end()
    return QIcon(pm)


# ── painting ─────────────────────────────────────────────────────────
def look_at(delegate, key):
    tables = getattr(delegate, "_tables", None)
    if not tables:
        return None
    t = T.table_at(tables, *key)
    return T.cell_look(t, *key) if t is not None else None


def text_option(option, index, look):
    """*option* with the table style's text colour and bold, where the
    cell has none of its own."""
    from PyQt5.QtGui import QPalette
    from PyQt5.QtWidgets import QStyleOptionViewItem
    if look is None or (not look["fg"] and not look["bold"]):
        return option
    opt = QStyleOptionViewItem(option)
    if look["fg"] and index.data(Qt.ForegroundRole) is None:
        pal = QPalette(opt.palette)
        pal.setColor(QPalette.Text, QColor(look["fg"]))
        opt.palette = pal
    if look["bold"] and index.data(Qt.FontRole) is None:
        f = opt.font
        f.setBold(True)
        opt.font = f
    return opt


def paint_lines(painter, rect, look) -> None:
    if not look or not look["lines"]:
        return
    painter.save()
    for side, color in look["lines"].items():
        painter.setPen(QPen(QColor(color), 1))
        if side == "top":
            painter.drawLine(rect.topLeft(), rect.topRight())
        elif side == "bottom":
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        elif side == "left":
            painter.drawLine(rect.topLeft(), rect.bottomLeft())
        else:
            painter.drawLine(rect.topRight(), rect.bottomRight())
    painter.restore()


# ── saving ───────────────────────────────────────────────────────────
def save(s) -> list:
    return snapshot(s)


def load(s, specs) -> None:
    s._tables[:] = [T.from_file(d, s.cell_text) for d in specs or ()]
    refresh(s)
    rows(s)
