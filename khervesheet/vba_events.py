"""Events for macros in the window: what the user does (editing cells,
moving the selection, changing sheet, double-clicking, saving, closing)
runs the handlers the workbook's sheets and ThisWorkbook have for it, as
Excel does: Worksheet_Change, Worksheet_SelectionChange, Workbook_BeforeSave …

A handler's own changes are one undo step after the edit's; a handler
that changes nothing leaves none.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from PyQt5 import sip
from PyQt5.QtCore import QObject, QTimer

from .core.vba.excel_events import fire, handler_names, target
from .core.vba.values import VbaError


def names(win) -> set:
    """The handlers the workbook has, none while macros are disabled."""
    proj = getattr(win, "_macro_project", None)
    if not proj or getattr(win, "_macros_blocked", False):
        return set()
    key = tuple(m.code for m in proj.modules if m.kind == "document")
    got = getattr(proj, "_handler_cache", None)
    if got is None or got[0] != key:
        got = proj._handler_cache = (key, handler_names(proj.modules))
    return got[1]


def wanted(win, event, sheet=True) -> bool:
    if getattr(win, "_macro_running", False):
        return False
    have = names(win)
    if not have:
        return False
    if sheet:
        return "worksheet_" + event.lower() in have or \
            "workbook_sheet" + event.lower() in have
    return "workbook_" + event.lower() in have


def run(win, event, sheet=None, args=None, cancel=False) -> bool:
    """Run *event*'s handlers on *sheet* (a grid; None: the workbook's).
    *args(app, sheet name)* gives their arguments.  True when a handler
    set Cancel."""
    if not wanted(win, event, sheet is not None):
        return False
    from . import macros
    name = win._workbook.name_of_sheet(sheet) if sheet is not None else None
    out = [False]

    def go(interp):
        app = interp.app
        given = args(app, name) if args is not None else []
        out[0] = fire(app, name, event, given, cancel)
    macros.run_in_window(win, f"{event} event", go)
    return out[0]


def written(cmd):
    """``[(sheet, cells)]`` an undo step wrote, for Worksheet_Change."""
    out = {}

    def look(c):
        kind = type(c).__name__
        if kind == "CellEditCmd":
            out.setdefault(c.sheet, []).append((c.row, c.col))
        elif kind == "BulkCellEditCmd":
            out.setdefault(c.sheet, []).extend(
                (x[0], x[1]) for x in c.changes)
        elif kind == "_BulkWriteUndo":
            out.setdefault(c._sheet, []).extend(c._new)
        elif kind == "DeleteRowsCmd":
            out.setdefault(c.sheet, []).extend(
                (r, 0) for r, _cells in c.rows_data)
        for i in range(c.childCount()):
            look(c.child(i))
    look(cmd)
    return list(out.items())


class EventHub(QObject):
    """Watches one window."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.stack = win._undo_stack
        self.count = self.stack.count()
        self.top = None
        self.last = None                # the sheet that was in front
        self.todo = []
        self.sel = QTimer(self)
        self.sel.setSingleShot(True)
        self.sel.setInterval(20)
        self.sel.timeout.connect(self._selected)
        self.stack.indexChanged.connect(self._moved)

    # edits ---------------------------------------------------------------
    def _moved(self, index):
        """A step was pushed (not undone or redone): tell the sheet."""
        if sip.isdeleted(self.stack):
            return                      # the window is going away
        count = self.stack.count()
        pushed = index == count and index > 0 and (
            count > self.count or self.top is None or
            sip.isdeleted(self.top))
        self.count = count
        self.top = self.stack.command(count - 1) if count else None
        if pushed and self.top is not None and wanted(self.win, "Change"):
            hit = written(self.top)
            if hit:
                self.todo += hit
                QTimer.singleShot(0, self._changed)

    def _changed(self):
        todo, self.todo = self.todo, []
        for sheet, cells in todo:
            if sip.isdeleted(sheet):
                continue
            run(self.win, "Change", sheet,
                lambda app, name, cells=cells: [target(app, name, cells)])

    # selection, sheets ---------------------------------------------------
    def wire(self, sheet):
        if getattr(sheet, "_events_wired", False):
            return
        sheet._events_wired = True
        sheet.table.itemSelectionChanged.connect(self._selecting)
        sheet.table.cellDoubleClicked.connect(
            lambda r, c, s=sheet: self._double(s, r, c))

    def _selecting(self):
        if wanted(self.win, "SelectionChange"):
            self.sel.start()

    def _selected(self):
        s = self.win._workbook.current_sheet()
        if s is not None:
            run(self.win, "SelectionChange", s,
                lambda app, name: [app.p_selection()])

    def _double(self, sheet, r, c):
        if run(self.win, "BeforeDoubleClick", sheet,
               lambda app, name: [target(app, name, [(r, c)])], cancel=True):
            # Cancel: leave the editor the double-click opened
            QTimer.singleShot(0, sheet.table.setFocus)

    def sheet_shown(self):
        s = self.win._workbook.current_sheet()
        was, self.last = self.last, s
        if s is was or s is None:
            return
        if was is not None and not sip.isdeleted(was) and \
                self.win._workbook.tabs.indexOf(was) >= 0:
            run(self.win, "Deactivate", was)
            run(self.win, "Activate", s)


def hub(win) -> EventHub:
    h = getattr(win, "_event_hub", None)
    if h is None:
        h = win._event_hub = EventHub(win)
    return h


def wire(win):
    """Called whenever the window's sheets change."""
    h = hub(win)
    for s in win._workbook.all_sheets():
        h.wire(s)
    h.sheet_shown()


__all__ = ["wire", "run", "wanted", "names", "written", "EventHub",
           "VbaError"]
