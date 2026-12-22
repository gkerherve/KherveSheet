"""What a workbook keeps beside its cells, as macros reach it: hidden
rows and columns, merged cells, notes, links, dropdown lists, conditional
formats, the filter, charts, defined names, timers.

``HostStore`` is the in-memory version every :class:`excel.Host` starts
from; the desktop window overrides each pair with the live grid's own
feature (and its undo step).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations


class HostStore:
    #: called with (sheet, cells) after a macro wrote cells
    on_change = None

    # ── where it is kept ─────────────────────────────────────────────
    def store_of(self, sheet):
        """The dict of *sheet*'s extras."""
        stores = self.__dict__.setdefault("_stores", {})
        return stores.setdefault(sheet, {})

    def book_store(self):
        return self.__dict__.setdefault("_book_store", {})

    # ── rows, columns and sheets out of sight ────────────────────────
    def hidden(self, sheet, axis):
        """Hidden "rows" or "cols" (by hand; a filter's are apart)."""
        return self.store_of(sheet).setdefault("hidden_" + axis, set())

    def set_hidden(self, sheet, axis, indexes, on):
        h = self.hidden(sheet, axis)
        (h.update if on else h.difference_update)(indexes)

    def sheet_visible(self, sheet):
        """-1 visible, 0 hidden, 2 very hidden."""
        return self.store_of(sheet).get("visible", -1)

    def set_sheet_visible(self, sheet, state):
        self.store_of(sheet)["visible"] = state

    # ── merged cells ─────────────────────────────────────────────────
    def merged(self, sheet):
        """``[(r1, c1, r2, c2)]``"""
        return self.store_of(sheet).setdefault("merged", [])

    def merge(self, sheet, r1, c1, r2, c2):
        self.unmerge(sheet, r1, c1, r2, c2)
        self.set_sources(sheet, [
            (r, c, "") for r in range(r1, r2 + 1)
            for c in range(c1, c2 + 1)
            if (r, c) != (r1, c1) and self.source(sheet, r, c)])
        self.merged(sheet).append((r1, c1, r2, c2))

    def unmerge(self, sheet, r1, c1, r2, c2):
        m = self.merged(sheet)
        m[:] = [b for b in m if b[2] < r1 or b[0] > r2 or b[3] < c1
                or b[1] > c2]

    # ── sizes ────────────────────────────────────────────────────────
    def autofit(self, sheet, axis, first, last):
        """Fit columns ("cols") or rows to their text."""
        if axis != "cols":
            return
        nr, nc = self.used_extent(sheet)
        for c in range(first, min(last, nc - 1) + 1):
            longest = max((len(self.text(sheet, r, c) or "")
                           for r in range(nr)), default=0)
            if longest:
                self.set_column_width(sheet, c, min(longest + 0.71, 255.0))

    # ── notes, links, dropdown lists ─────────────────────────────────
    def notes(self, sheet):
        """``{(r, c): text}``"""
        return self.store_of(sheet).setdefault("notes", {})

    def set_note(self, sheet, r, c, text):
        """Write a cell's note; None takes it off."""
        if text is None:
            self.notes(sheet).pop((r, c), None)
        else:
            self.notes(sheet)[(r, c)] = text

    def links(self, sheet):
        """``{(r, c): address}`` ("#Sheet2!A1" inside the workbook)."""
        return self.store_of(sheet).setdefault("links", {})

    def set_link(self, sheet, r, c, address):
        if address is None:
            self.links(sheet).pop((r, c), None)
        else:
            self.links(sheet)[(r, c)] = address

    def dropdowns(self, sheet):
        """``{(r, c): [items]}``"""
        return self.store_of(sheet).setdefault("dropdowns", {})

    def set_dropdown(self, sheet, cells, items):
        d = self.dropdowns(sheet)
        for rc in cells:
            if items is None:
                d.pop(rc, None)
            else:
                d[rc] = list(items)

    def validations(self, sheet):
        """Rules other than lists: ``[{box, type, operator, …}]``; kept
        for the macro to read back, not enforced on typing."""
        return self.store_of(sheet).setdefault("validations", [])

    # ── conditional formats, the filter ──────────────────────────────
    def cond_rules(self, sheet):
        """The rules (``cond_format`` dicts), the first one winning."""
        return self.store_of(sheet).setdefault("cond", [])

    def set_cond_rules(self, sheet, rules):
        self.store_of(sheet)["cond"] = rules

    def filter(self, sheet):
        """None, or {"r1", "c1", "r2", "c2", "hidden": {"col": [texts]}}"""
        return self.store_of(sheet).get("filter")

    def set_filter(self, sheet, state):
        self.store_of(sheet)["filter"] = state

    def filtered_rows(self, sheet):
        """Rows the sheet's filter hides."""
        f = self.filter(sheet)
        if not f:
            return set()
        from ..tables import BLANK, filter_key
        gone = {int(c): {filter_key(v) for v in vals}
                for c, vals in f.get("hidden", {}).items() if vals}
        return {r for r in range(f["r1"] + 1, f["r2"] + 1)
                if any(filter_key(self.text(sheet, r, c) or BLANK) in k
                       for c, k in gone.items())}

    # ── charts: specs as core.charts draws them, plus "name" ─────────
    def charts(self, sheet):
        return self.store_of(sheet).setdefault("charts", [])

    def add_chart(self, sheet, spec):
        self.charts(sheet).append(spec)

    def chart_changed(self, sheet, spec):
        """*spec*, one of ``charts(sheet)``, was edited in place."""

    def remove_chart(self, sheet, spec):
        c = self.charts(sheet)
        c[:] = [s for s in c if s is not spec]

    def export_chart(self, sheet, spec, path, fmt):
        """Draw the chart into an image file."""
        from matplotlib.figure import Figure
        from ..charts import draw_chart
        w, h = int(spec.get("width") or 480), int(spec.get("height") or 300)
        fig = Figure(figsize=(w / 96, h / 96), dpi=96)
        draw_chart(fig, spec, lambda ref: self.read_ref(sheet, ref), [])
        fig.savefig(path, format=fmt, dpi=192)

    def read_ref(self, sheet, ref):
        from .excel_range import parse_address
        s, areas = parse_address(ref)
        s = s or sheet
        out = []
        for r1, c1, r2, c2 in areas:
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    v = self.value(s, r, c)
                    out.append(None if v == "" and isinstance(v, str)
                               else v)
        return out

    # ── defined names ────────────────────────────────────────────────
    def names(self):
        """core.names' dict: lower-case name → (name, "=refers to")."""
        return self.book_store().setdefault("names", {})

    def set_names(self, names):
        self.book_store()["names"] = names

    # ── time, files, windows ─────────────────────────────────────────
    def ontime(self, seconds, name, cancel=False):
        """Run macro *name* in *seconds*; the engine only records it."""
        t = self.book_store().setdefault("timers", [])
        if cancel:
            t[:] = [x for x in t if x[1].lower() != name.lower()]
        else:
            t.append((seconds, name))

    def pick_files(self, kind, title, filters, initial, multi):
        """Ask for files: *kind* "open", "save" or "folder"; *filters*
        ``[(label, "*.txt;*.csv")]``.  None when cancelled."""
        return None

    def book_opened(self, app):
        """A macro opened or made another workbook (its Application)."""

    def saved_as(self, path, copy=False):
        raise NotImplementedError

    def export_pdf(self, sheet, path):
        raise NotImplementedError
