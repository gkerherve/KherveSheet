# KherveSheet — Developer ▸ XML: import, export, refresh, maps
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Excel's XML group on the Developer tab.

**Import** reads an XML file into the sheet at the selected cell as an
Excel table and keeps an *XML map* of it (``core.xml_maps``): which
element is a row, which attributes and elements are the columns, and
the file it came from.  **Refresh Data** reads the file again into the
same table, **Export** writes the table out as XML in the same shape
(a range never imported is exported with its header row as the element
names), **Source** lists the maps and **Map Properties** says whether a
refresh overwrites or appends.  Maps are saved with the workbook; each
import, refresh and change is one undo step.

A value that starts with "=" is written with a leading space, so an
XML file cannot put formulas (or Python) into the sheet.
"""

from __future__ import annotations

import os
from typing import List, Optional

from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QLineEdit, QMessageBox, QPushButton, QRadioButton, QTreeWidget,
    QTreeWidgetItem, QUndoCommand, QVBoxLayout, QHBoxLayout, QLabel,
)

from .core import xml_maps as XM


def maps(sheet) -> list:
    if not hasattr(sheet, "_xml_maps"):
        sheet._xml_maps = []
    return sheet._xml_maps


class XmlMapsCmd(QUndoCommand):
    def __init__(self, sheet, old, new, label):
        super().__init__(label)
        self.sheet = sheet
        self.old = [dict(m) for m in old]
        self.new = [dict(m) for m in new]

    def redo(self):
        maps(self.sheet)[:] = [dict(m) for m in self.new]

    def undo(self):
        maps(self.sheet)[:] = [dict(m) for m in self.old]


def _sheet_name(win, s):
    return win._workbook.name_of_sheet(s)


def _safe(text: str) -> str:
    return " " + text if text.startswith("=") else text


def _unsafe(text: str) -> str:
    return text[1:] if text.startswith(" =") else text


def _table(s, mp):
    for t in getattr(s, "_tables", []):
        if t.name == mp.get("table"):
            return t
    return None


def map_at(s, row, col) -> Optional[dict]:
    """The map whose table holds (row, col), else the sheet's only one."""
    ms = maps(s)
    for mp in ms:
        t = _table(s, mp)
        if t is not None and t.contains(row, col):
            return mp
        r0, c0 = mp.get("anchor", (0, 0))
        if r0 <= row <= r0 + mp.get("rows", 0) and \
                c0 <= col < c0 + len(mp["columns"]):
            return mp
    return ms[0] if len(ms) == 1 else None


# ── import ────────────────────────────────────────────────────────────
def import_xml(win, path: Optional[str] = None, at=None):
    """Read XML file *path* into the active sheet at the current cell
    (or *at*), as a table with an XML map.  Returns the map."""
    if path is None:
        path, _ = QFileDialog.getOpenFileName(
            win, "Import XML", "", "XML files (*.xml);;All files (*)")
        if not path:
            return None
    s = win._active_sheet()
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        taken = {m["name"] for m in maps(s)}
        stem = XM.infer(data)["name"]
        name, n = stem, 2
        while name in taken:
            name, n = f"{stem}{n}", n + 1
        mp = XM.infer(data, name)
        rows = XM.read(data, mp)
    except Exception as exc:
        QMessageBox.warning(win, "Import XML",
                            f"This file could not be read as XML:\n{exc}")
        return None
    if not mp["columns"]:
        QMessageBox.warning(win, "Import XML",
                            "The file holds no values to import.")
        return None
    if at is None:
        at = (max(s.table.currentRow(), 0), max(s.table.currentColumn(), 0))
    r0, c0 = at
    mp.update({"source": os.path.abspath(path), "anchor": [r0, c0],
               "rows": len(rows), "refresh": "overwrite", "adjust": True})
    from .core import tables as T
    from .core.vba import excel_tables as X
    from . import tables_ui
    sheet = _sheet_name(win, s)
    r2 = r0 + max(len(rows), 1)
    c2 = c0 + len(mp["columns"]) - 1
    if any(T.overlaps(t, r0, c0, r2, c2) for t in s._tables):
        QMessageBox.warning(win, "Import XML",
                            "The data would overlap a table: select an "
                            "empty cell first.")
        return None

    def fn(app):
        heads = T.unique_columns(XM.header(c) for c in mp["columns"])
        cells = [(r0, c0 + i, h) for i, h in enumerate(heads)]
        for i, values in enumerate(rows):
            cells += [(r0 + 1 + i, c0 + j, _safe(v))
                      for j, v in enumerate(values) if v != ""]
        app.host.set_sources(sheet, cells)
        lo = X.create(app, sheet, r0, c0, r2, c2, X.XL_YES)
        mp["table"] = lo.t.name if hasattr(lo, "t") else \
            s._tables[-1].name
        app.host.flush()
        win._undo_stack.push(XmlMapsCmd(s, maps(s), maps(s) + [mp],
                                        "XML map"))
        if mp["adjust"]:
            _fit_widths(s, c0, c2)
    tables_ui.run(win, f"Import XML {os.path.basename(path)}", fn)
    win._status_msg(f"Imported {len(rows)} rows from "
                    f"{os.path.basename(path)} (map {mp['name']})", 6000)
    return mp


def _fit_widths(s, c1, c2):
    from .sheet import ResizeSectionsCmd
    t = s.table
    fm = t.fontMetrics()
    old, new = {}, {}
    for c in range(c1, c2 + 1):
        widest = max((fm.horizontalAdvance(t.item(r, c).text())
                      for r in range(min(t.rowCount(), 2000))
                      if t.item(r, c) is not None), default=0)
        # room for the header's filter arrow too
        want = min(max(widest + 34, t.columnWidth(c)), 400)
        if want != t.columnWidth(c):
            old[c], new[c] = t.columnWidth(c), want
    if new:
        s._undo_stack.push(ResizeSectionsCmd(s, old, new, "col",
                                             "Fit XML columns"))


# ── refresh ───────────────────────────────────────────────────────────
def refresh(win, mp: Optional[dict] = None) -> bool:
    """Read the map's file again into its table."""
    s = win._active_sheet()
    if mp is None:
        mp = map_at(s, s.table.currentRow(), s.table.currentColumn())
    if mp is None:
        QMessageBox.information(win, "Refresh Data",
                                "Select a cell of an imported XML table.")
        return False
    try:
        with open(mp["source"], "rb") as fh:
            rows = XM.read(fh.read(), mp)
    except Exception as exc:
        QMessageBox.warning(win, "Refresh Data",
                            f"{mp.get('source')} could not be read:\n{exc}")
        return False
    from .core.vba import excel_tables as X
    from .core.vba.excel_tables import _range
    from . import tables_ui
    sheet = _sheet_name(win, s)
    t = _table(s, mp)
    r0, c0 = mp["anchor"]
    ncol = len(mp["columns"])
    old_n = (t.r2 - t.r1 - (1 if t.totals else 0)) if t is not None \
        else mp.get("rows", 0)
    append = mp.get("refresh") == "append"
    start = r0 + 1 + (old_n if append else 0)
    total = (old_n if append else 0) + len(rows)

    def fn(app):
        cells = []
        if not append:
            cells += [(r0 + 1 + i, c0 + j, "")
                      for i in range(old_n) for j in range(ncol)]
        new = {(start + i, c0 + j): _safe(v)
               for i, values in enumerate(rows)
               for j, v in enumerate(values)}
        cells = [(r, c, new.pop((r, c), v)) for r, c, v in cells]
        cells += [(r, c, v) for (r, c), v in new.items()]
        app.host.set_sources(sheet, cells)
        if t is not None:
            X.resize(app, t, _range(app, sheet, t.r1, t.c1,
                                    t.r1 + max(total, 1) +
                                    (1 if t.totals else 0), t.c2))
        app.host.flush()
        new_maps = [dict(m, rows=total) if m is mp else m for m in maps(s)]
        win._undo_stack.push(XmlMapsCmd(s, maps(s), new_maps, "XML map"))
    tables_ui.run(win, f"Refresh XML {mp['name']}", fn)
    win._status_msg(f"{mp['name']}: {len(rows)} rows read from "
                    f"{os.path.basename(mp['source'])}", 5000)
    return True


# ── export ────────────────────────────────────────────────────────────
def _region(s, row, col):
    """The block of filled cells around (row, col): header + rows."""
    t = s.table

    def filled(r, c):
        it = t.item(r, c)
        return it is not None and it.text() != ""
    if not filled(row, col):
        return None
    c1 = col
    while c1 > 0 and filled(row, c1 - 1):
        c1 -= 1
    c2 = col
    while c2 + 1 < t.columnCount() and filled(row, c2 + 1):
        c2 += 1
    r1 = row
    while r1 > 0 and any(filled(r1 - 1, c) for c in range(c1, c2 + 1)):
        r1 -= 1
    r2 = row
    while r2 + 1 < t.rowCount() and any(filled(r2 + 1, c)
                                        for c in range(c1, c2 + 1)):
        r2 += 1
    return r1, c1, r2, c2


def export_rows(s, mp=None, row=None, col=None):
    """(map, rows) to export: a map's table, else the region around the
    cell with its header row as element names."""
    if mp is not None:
        t = _table(s, mp)
        if t is not None:
            box = (t.r1, t.c1, t.r2 - (1 if t.totals else 0), t.c2)
        else:
            r0, c0 = mp["anchor"]
            box = (r0, c0, r0 + mp.get("rows", 0),
                   c0 + len(mp["columns"]) - 1)
    else:
        box = _region(s, row, col)
        if box is None:
            return None, []
        mp = XM.from_header([s.cell_text(box[0], c)
                             for c in range(box[1], box[3] + 1)])
    r1, c1, r2, c2 = box
    rows = [[_value(s, r, c) for c in range(c1, c2 + 1)]
            for r in range(r1 + 1, r2 + 1)]
    return mp, rows


def _value(s, r, c) -> str:
    """A cell as XML text: the number behind "3.00", a formula's
    result, else the text."""
    from .collab.model import _number_source, cell_source
    if (r, c) in s._cell_formulas:
        v = s._value(r, c)
        if isinstance(v, float) and not isinstance(v, bool):
            return _number_source(v)
        return s.cell_text(r, c)
    return _unsafe(cell_source(s, r, c))


def export_xml(win, path: Optional[str] = None):
    s = win._active_sheet()
    row, col = s.table.currentRow(), s.table.currentColumn()
    mp, rows = export_rows(s, map_at(s, row, col), row, col)
    if mp is None:
        QMessageBox.information(win, "Export XML",
                                "Select a cell of the table to export.")
        return None
    if path is None:
        path, _ = QFileDialog.getSaveFileName(
            win, "Export XML", f"{mp['root']}.xml", "XML files (*.xml)")
        if not path:
            return None
    with open(path, "wb") as fh:
        fh.write(XM.write(mp, rows))
    win._status_msg(f"Exported {len(rows)} rows to {path}", 6000)
    return path


# ── Source and Map Properties ─────────────────────────────────────────
class SourceDialog(QDialog):
    """Excel's XML Source pane, as a box: the maps and their columns."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("XML Source")
        self.resize(460, 380)
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["XML map", "Cells"])
        self.tree.setColumnWidth(0, 300)
        lay.addWidget(self.tree)
        row = QHBoxLayout()
        for text, slot in (("Import…", self._import),
                           ("Refresh", self._refresh),
                           ("Properties…", self._props),
                           ("Delete", self._delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill()

    def _fill(self):
        from .core.refs import col_index_to_letter as L
        self.tree.clear()
        s = self.win._active_sheet()
        for mp in maps(s):
            r0, c0 = mp["anchor"]
            top = QTreeWidgetItem([
                f"{mp['name']}  ({mp['root']} › {mp['row']})",
                f"{L(c0)}{r0 + 1}:{L(c0 + len(mp['columns']) - 1)}"
                f"{r0 + 1 + mp.get('rows', 0)}"])
            top.setData(0, 256, mp["name"])
            top.setToolTip(0, mp.get("source", ""))
            for i, col in enumerate(mp["columns"]):
                top.addChild(QTreeWidgetItem([col, f"{L(c0 + i)}"]))
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        if not maps(s):
            self.tree.addTopLevelItem(QTreeWidgetItem(
                ["No XML maps on this sheet: Import… to add one", ""]))

    def _chosen(self):
        it = self.tree.currentItem()
        while it is not None and it.parent() is not None:
            it = it.parent()
        name = it.data(0, 256) if it is not None else None
        s = self.win._active_sheet()
        return next((m for m in maps(s) if m["name"] == name), None)

    def _import(self):
        import_xml(self.win)
        self._fill()

    def _refresh(self):
        mp = self._chosen()
        if mp is not None:
            refresh(self.win, mp)
            self._fill()

    def _props(self):
        mp = self._chosen()
        if mp is not None:
            map_properties(self.win, mp)
            self._fill()

    def _delete(self):
        mp = self._chosen()
        if mp is None:
            return
        s = self.win._active_sheet()
        self.win._undo_stack.push(XmlMapsCmd(
            s, maps(s), [m for m in maps(s) if m is not mp],
            f"Delete XML map {mp['name']}"))
        self._fill()


def source_dialog(win):
    SourceDialog(win).exec_()


class MapPropertiesDialog(QDialog):
    def __init__(self, win, mp):
        super().__init__(win)
        self.setWindowTitle("XML Map Properties")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(mp["name"])
        form.addRow("Name:", self.name)
        src = QLabel(mp.get("source", ""))
        src.setWordWrap(True)
        form.addRow("Source file:", src)
        lay.addLayout(form)
        self.adjust = QCheckBox("Adjust column width")
        self.adjust.setChecked(bool(mp.get("adjust", True)))
        lay.addWidget(self.adjust)
        lay.addWidget(QLabel("When refreshing or importing data:"))
        self.over = QRadioButton("Overwrite existing data with new data")
        self.app = QRadioButton("Append new data to existing XML tables")
        (self.app if mp.get("refresh") == "append" else
         self.over).setChecked(True)
        lay.addWidget(self.over)
        lay.addWidget(self.app)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self) -> dict:
        return {"name": self.name.text().strip() or "Map",
                "adjust": self.adjust.isChecked(),
                "refresh": "append" if self.app.isChecked()
                else "overwrite"}


def map_properties(win, mp: Optional[dict] = None):
    s = win._active_sheet()
    if mp is None:
        mp = map_at(s, s.table.currentRow(), s.table.currentColumn())
    if mp is None:
        QMessageBox.information(win, "Map Properties",
                                "Select a cell of an imported XML table.")
        return False
    dlg = MapPropertiesDialog(win, mp)
    if dlg.exec_() != QDialog.Accepted:
        return False
    change = dlg.values()
    win._undo_stack.push(XmlMapsCmd(
        s, maps(s), [dict(m, **change) if m is mp else m for m in maps(s)],
        "XML map properties"))
    return True


def to_save(sheet) -> List[dict]:
    return [dict(m) for m in maps(sheet)]


def load(sheet, data) -> None:
    maps(sheet)[:] = [dict(m) for m in (data or [])]
