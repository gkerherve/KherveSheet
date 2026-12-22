"""Excel's events: the ``Worksheet_Change`` of a sheet's own module, the
``Workbook_SheetChange`` of ThisWorkbook, and the like.

``fire`` finds the handlers and runs them; the window calls it for what
the user does, ``Application`` for what a macro does.  Nothing happens
while ``Application.EnableEvents`` is False.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

#: A handler that sets off itself is stopped at this depth.
MAX_DEPTH = 12

_HANDLER = re.compile(
    r"^\s*(?:Private\s+|Public\s+)?Sub\s+((?:Worksheet|Workbook)_\w+)",
    re.I | re.M)


def handler_names(modules) -> set:
    """Lower-case names of the event handlers in the document modules'
    code (a quick look, so that windows without any stay quick)."""
    return {n.lower() for m in modules if m.kind == "document"
            for n in _HANDLER.findall(m.code)}


def handlers(app, sheet, event):
    """``[(module, proc, for_workbook)]`` for *event* on *sheet* (None:
    the workbook's own events)."""
    it = app.interp
    out = []
    if it is None or app is not app.root:
        return out
    for mod in it.modules.values():
        if mod.kind != "document":
            continue
        if mod.name.lower() == "thisworkbook":
            name = ("workbook_sheet" if sheet is not None else
                    "workbook_") + event.lower()
            whole = True
        elif sheet is not None:
            name, whole = "worksheet_" + event.lower(), False
        else:
            continue
        proc = mod.procs.get(name)
        if proc is None:
            continue
        if not whole:
            obj = app.document_object(mod.name)
            if obj is None or obj.name != sheet:
                continue
        out.append((mod, proc, whole))
    out.sort(key=lambda h: h[2])            # the sheet's, then the book's
    return out


def fire(app, sheet, event, args=(), cancel=False) -> bool:
    """Run the handlers of *event*.  With *cancel* they get a Cancel
    argument, last; True when one set it."""
    app = app.root
    if not app.enable_events or getattr(app, "_event_depth", 0) >= MAX_DEPTH:
        return False
    stopped = [False]
    app._event_depth = getattr(app, "_event_depth", 0) + 1
    try:
        for _mod, proc, whole in handlers(app, sheet, event):
            given = list(args)
            if whole and sheet is not None:
                given.insert(0, app.sheet_object(sheet))
            if cancel:
                given.append(stopped[0])
            n = len(proc.params)
            setters = None
            if cancel and n == len(given) and proc.params[-1].byref:
                setters = [(proc.params[-1].name.lower(),
                            lambda v: stopped.__setitem__(0, bool(v)))]
            app.interp.call_proc(proc, given[:n], {}, setters=setters)
    finally:
        app._event_depth -= 1
    return stopped[0]


def changed(app, sheet, cells):
    """A macro wrote *cells*: Worksheet_Change, when there is one."""
    if cells and handlers(app, sheet, "Change"):
        fire(app, sheet, "Change", [target(app, sheet, cells)])


def target(app, sheet, cells):
    from .excel_range import Range, _boxes
    return Range(app.root, sheet, _boxes([(rc[0], rc[1]) for rc in cells]))
