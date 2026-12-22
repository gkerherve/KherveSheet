"""Defined names on the desktop: typing one in the Name Box (goes to it,
or names the selection), Formulas ▸ Name Manager (Ctrl+F3), and undo.

The names themselves are ``core.names``, kept in the workbook's
``defined_names``, saved in the .ksheet and as Excel's own names.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QUndoCommand,
    QVBoxLayout,
)

from .core import names as N
from .core.refs import col_index_to_letter, quote_sheet_name


class NamesCmd(QUndoCommand):
    """The workbook's defined names before and after a change."""

    def __init__(self, wb, before, after, label="Define Name"):
        super().__init__(label)
        self.wb, self.before, self.after = wb, before, after

    def _put(self, items):
        d = self.wb.defined_names
        if N.to_list(d) == items:
            return
        d.clear()
        d.update(N.from_list(items))
        self.wb.names_changed()

    def redo(self):
        self._put(self.after)

    def undo(self):
        self._put(self.before)


def change(sheet, edit, label="Define Name") -> None:
    """Apply ``edit(names)`` to the workbook's names, undoably."""
    wb = sheet._workbook()
    before = N.to_list(wb.defined_names)
    new = dict(wb.defined_names)
    edit(new)
    cmd = NamesCmd(wb, before, N.to_list(new), label)
    if sheet._undo_stack is not None:
        sheet._undo_stack.push(cmd)
    else:
        cmd.redo()


def selection_ref(sheet) -> str:
    """The selection as a name's reference: ``=Sheet1!$A$1:$B$9``."""
    sel = sheet.table.selectedRanges()
    if sel:
        g = sel[0]
        box = (g.topRow(), g.leftColumn(), g.bottomRow(), g.rightColumn())
    else:
        r, c = sheet.table.currentRow(), sheet.table.currentColumn()
        box = (max(r, 0), max(c, 0), max(r, 0), max(c, 0))
    a = f"${col_index_to_letter(box[1])}${box[0] + 1}"
    b = f"${col_index_to_letter(box[3])}${box[2] + 1}"
    name = sheet._workbook().name_of_sheet(sheet)
    return f"={quote_sheet_name(name)}!{a if a == b else a + ':' + b}"


def name_box(sheet, text: str) -> bool:
    """A word typed in the Name Box: go to that name, or give it to the
    selected cells.  False when it cannot be a name."""
    text = text.strip()
    wb = sheet._workbook()
    if wb is None or not N.valid(text):
        return False
    hit = wb.defined_names.get(text.lower())
    if hit is None:
        ref = selection_ref(sheet)
        change(sheet, lambda d: d.__setitem__(text.lower(), (text, ref)),
               f"Define Name {text}")
        return True
    where, _, ref = hit[1][1:].rpartition("!")
    target = wb.sheet_by_name(where) if where else sheet
    from .ribbon_home import goto_ref
    if target is None:
        return False
    if target is not sheet:
        wb.tabs.setCurrentWidget(target)
    return goto_ref(target, ref)


class NameManager(QDialog):
    """Formulas ▸ Name Manager: every name, what it refers to; new, edit,
    delete."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.sheet = win._active_sheet()
        self.wb = self.sheet._workbook()
        self.setWindowTitle("Name Manager")
        self.resize(480, 340)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        for text, slot in (("New…", self.new), ("Edit…", self.edit),
                           ("Delete", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Name", "Refers To"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.doubleClicked.connect(lambda _i: self.edit())
        lay.addWidget(self.table)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.fill()

    def fill(self):
        items = sorted(N.to_list(self.wb.defined_names),
                       key=lambda x: x[0].lower())
        self.table.setRowCount(len(items))
        for i, (n, r) in enumerate(items):
            self.table.setItem(i, 0, QTableWidgetItem(n))
            self.table.setItem(i, 1, QTableWidgetItem(r))

    def _picked(self):
        r = self.table.currentRow()
        return self.table.item(r, 0).text() if r >= 0 else None

    def _ask(self, name, refers):
        d = QDialog(self)
        d.setWindowTitle("Name")
        form = QFormLayout(d)
        n, r = QLineEdit(name), QLineEdit(refers)
        r.setMinimumWidth(260)
        form.addRow("Name:", n)
        form.addRow("Refers to:", r)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        form.addRow(bb)
        while d.exec_() == QDialog.Accepted:
            if N.valid(n.text().strip()) and r.text().strip("= "):
                return n.text().strip(), N.normalise(r.text())
            QMessageBox.warning(d, "Name", "A name starts with a letter, "
                                "has no spaces and is not a cell such as "
                                "A1.")
        return None

    def new(self):
        self._store(None, self._ask("", selection_ref(self.sheet)))

    def edit(self):
        old = self._picked()
        if old:
            self._store(old, self._ask(
                old, self.wb.defined_names[old.lower()][1]))

    def _store(self, old, got):
        if got is None:
            return

        def put(d):
            if old:
                d.pop(old.lower(), None)
            d[got[0].lower()] = got
        change(self.sheet, put, f"Define Name {got[0]}")
        self.fill()

    def delete(self):
        old = self._picked()
        if old:
            change(self.sheet, lambda d: d.pop(old.lower(), None),
                   f"Delete Name {old}")
            self.fill()


def open_manager(win) -> None:
    if win._active_sheet() is not None:
        NameManager(win).exec_()
