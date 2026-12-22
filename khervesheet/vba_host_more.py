"""The live window behind the rest of a macro's objects: hidden rows and
sheets, merged cells, notes, links, drop-down lists, conditional formats,
filters, charts, names, timers, file dialogs, other workbooks.

Everything goes through the grid's own undo commands, inside the macro's
one undo step.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import copy
import os

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QFileDialog, QUndoCommand

from .core.vba.values import VbaError

#: What of a chart's spec is changed on the chart itself; a change to
#: anything else draws the chart again.
_IN_PLACE = {"title", "xLabel", "yLabel", "legend", "grid", "width",
             "height", "left", "top", "xMin", "xMax", "yMin", "yMax",
             "logX", "logY", "name", "xltype", "row", "col", "dx", "dy"}


class AttrCmd(QUndoCommand):
    """One dict of a sheet's extras (links, drop-downs) before / after."""

    def __init__(self, sheet, attr, before, after, label):
        super().__init__(label)
        self.s, self.attr = sheet, attr
        self.before, self.after = before, after

    def _put(self, new):
        d = getattr(self.s, self.attr)
        for rc in set(d) | set(new):
            if d.get(rc) != new.get(rc):
                self._cell(rc, new.get(rc))
        d.clear()
        d.update(copy.deepcopy(new))
        self.s.table.viewport().update()

    def _cell(self, rc, value):
        from PyQt5.QtCore import Qt
        from PyQt5.QtGui import QBrush, QColor
        it = self.s.table.item(*rc)
        t = self.s.table
        was = t.blockSignals(True)
        try:
            if self.attr == "_cell_dropdowns":
                if value is not None:
                    from .insert_ops import mark_dropdown_cell
                    mark_dropdown_cell(self.s, *rc)
                elif it is not None:
                    it.setFlags(it.flags() | Qt.ItemIsEditable)
            elif it is not None:
                f = it.font()
                f.setUnderline(value is not None)
                it.setFont(f)
                it.setForeground(QColor("#0563C1") if value is not None
                                 else QBrush())
        finally:
            t.blockSignals(was)

    def redo(self):
        self._put(self.after)

    def undo(self):
        self._put(self.before)


class SheetVisibleCmd(QUndoCommand):
    """Hide or show a sheet's tab (0 hidden, 2 very hidden, -1 shown)."""

    def __init__(self, wb, sheet, state):
        super().__init__("Unhide Sheet" if state == -1 else "Hide Sheet")
        self.wb, self.s = wb, sheet
        self.old, self.new = getattr(sheet, "_tab_state", -1), state

    def redo(self):
        self.wb.set_tab_state(self.s, self.new)

    def undo(self):
        self.wb.set_tab_state(self.s, self.old)


class ChartSpecCmd(QUndoCommand):
    """Titles, legend, size, axis ends … of a chart, before / after."""

    def __init__(self, chart, before, after):
        super().__init__("Macro: chart")
        self.chart, self.before, self.after = chart, before, after

    def redo(self):
        apply_look(self.chart, self.after, self.before)

    def undo(self):
        apply_look(self.chart, self.before, self.after)


def apply_look(chart, spec, was):
    """Bring *chart* from the look *was* to *spec*, touching only what
    differs, so styling done by hand stays."""
    ax = chart._ax

    def new(*keys):
        return any(spec.get(k) != was.get(k) for k in keys)
    if new("title"):
        ax.set_title(spec.get("title") or "")
    if new("xLabel"):
        ax.set_xlabel(spec.get("xLabel") or "")
    if new("yLabel"):
        ax.set_ylabel(spec.get("yLabel") or "")
    if new("grid"):
        ax.grid(bool(spec.get("grid")))
    if new("legend"):
        if spec.get("legend"):
            from .ai_charts import _apply_legend
            _apply_legend(chart, {})
        elif ax.get_legend() is not None:
            ax.get_legend().remove()
    for k, fn in (("logX", ax.set_xscale), ("logY", ax.set_yscale)):
        if new(k):
            fn("log" if spec.get(k) else "linear")
    if new("xMin", "xMax", "yMin", "yMax"):
        for a in "xy":
            if new(a + "Min", a + "Max"):
                ax.autoscale(True, a)
        ax.autoscale_view()
        from .core.charts import set_limits
        set_limits(ax, spec)
    if new("width", "height"):
        chart.resize(int(spec["width"]), int(spec["height"]))
    if new("row", "col", "dx", "dy"):
        chart.move(*position(chart._source_sheet.table, spec))
    chart._macro_name = spec.get("name")
    chart._canvas.draw_idle()


def position(table, spec):
    row = min(int(spec.get("row") or 0), table.rowCount() - 1)
    col = min(int(spec.get("col") or 0), table.columnCount() - 1)
    return (table.columnViewportPosition(col) + int(spec.get("dx") or 0),
            table.rowViewportPosition(row) + int(spec.get("dy") or 0))


class HostMore:
    """The part of DesktopHost for objects other than cells."""

    # ── what has no place of its own on the grid ─────────────────────
    def store_of(self, sheet):
        s = self._sheet(sheet)
        if not hasattr(s, "_macro_store"):
            s._macro_store = {}
        return s._macro_store

    def book_store(self):
        if not hasattr(self.wb, "_macro_store"):
            self.wb.__dict__["_macro_store"] = {}
        return self.wb.__dict__["_macro_store"]

    def push(self, cmd):
        """Do *cmd*, on the undo stack when there is one."""
        if self.undo is not None:
            self.undo.push(cmd)
        else:
            cmd.redo()

    # ── hidden rows, columns, sheets ─────────────────────────────────
    def hidden(self, sheet, axis):
        from .header_menus import _hidden
        return set(_hidden(self._sheet(sheet))[axis])

    def set_hidden(self, sheet, axis, indexes, on):
        from .header_menus import HideCmd
        s = self._sheet(sheet)
        now = self.hidden(sheet, axis)
        n = s.table.rowCount() if axis == "rows" else s.table.columnCount()
        idx = [i for i in indexes if i < n and (i in now) != on]
        if idx:
            self.push(HideCmd(s, axis, idx, on))

    def sheet_visible(self, sheet):
        return getattr(self._sheet(sheet), "_tab_state", -1)

    def set_sheet_visible(self, sheet, state):
        if state != self.sheet_visible(sheet):
            self.push(SheetVisibleCmd(self.wb, self._sheet(sheet), state))

    # ── merged cells ─────────────────────────────────────────────────
    def merged(self, sheet):
        return [(r, c, r + rs - 1, c + cs - 1) for r, c, rs, cs in
                self._sheet(sheet)._merged_ranges]

    def _with_selection(self, sheet, box, fn):
        """Run one of the sheet's own commands, which work on the
        selection, and put the selection back."""
        s = self._sheet(sheet)
        was = self.selection()
        self.select(sheet, *box, box[0], box[1])
        try:
            fn(s)
        finally:
            self.select(*was)

    def merge(self, sheet, r1, c1, r2, c2):
        self.flush()
        self.unmerge(sheet, r1, c1, r2, c2)
        self.touch()
        self._with_selection(sheet, (r1, c1, r2, c2),
                             lambda s: s.merge_selection())

    def unmerge(self, sheet, r1, c1, r2, c2):
        hit = [b for b in self.merged(sheet) if not (
            b[2] < r1 or b[0] > r2 or b[3] < c1 or b[1] > c2)]
        if not hit:
            return
        self.touch()
        for b in hit:
            self._with_selection(sheet, b, lambda s: s.unmerge_selection())

    def autofit(self, sheet, axis, first, last):
        t = self._sheet(sheet).table
        if axis == "cols":
            _r, nc = self.used_extent(sheet)
            for c in range(first, min(last, nc - 1) + 1):
                px = t.sizeHintForColumn(c)
                if px > 0:
                    self._resize(sheet, c, min(px + 6, 1500), "col")
        else:
            nr, _c = self.used_extent(sheet)
            for r in range(first, min(last, nr - 1) + 1):
                px = max(t.sizeHintForRow(r),
                         t.verticalHeader().defaultSectionSize())
                if px != t.rowHeight(r):
                    self._resize(sheet, r, px, "row")

    # ── notes, links, lists ──────────────────────────────────────────
    def notes(self, sheet):
        return {rc: n.get("text", "") if isinstance(n, dict) else str(n)
                for rc, n in self._sheet(sheet)._cell_notes.items()}

    def set_note(self, sheet, r, c, text):
        from .undo_commands import NoteCmd
        s = self._sheet(sheet)
        old = s._cell_notes.get((r, c))
        if old is None and text is None:
            return
        self.push(NoteCmd(s, r, c, old, None if text is None else
                          {"text": text, "kind": "note"}))

    def links(self, sheet):
        return self._sheet(sheet)._cell_links

    def set_link(self, sheet, r, c, address):
        self._set_attr(sheet, "_cell_links", [(r, c)], address,
                       "Macro: link")

    def dropdowns(self, sheet):
        return self._sheet(sheet)._cell_dropdowns

    def set_dropdown(self, sheet, cells, items):
        self._set_attr(sheet, "_cell_dropdowns", list(cells),
                       None if items is None else list(items),
                       "Macro: data validation")

    def _set_attr(self, sheet, attr, cells, value, label):
        s = self._sheet(sheet)
        before = dict(getattr(s, attr))
        after = dict(before)
        for rc in cells:
            if value is None:
                after.pop(rc, None)
            else:
                after[rc] = value
        if after != before:
            self.flush()
            self.push(AttrCmd(s, attr, before, after, label))

    # ── conditional formats, filter ──────────────────────────────────
    def cond_rules(self, sheet):
        return self._sheet(sheet)._cond_rules

    def set_cond_rules(self, sheet, rules):
        from .cond_format import CondRulesCmd
        s = self._sheet(sheet)
        self.push(CondRulesCmd(s, copy.deepcopy(s._cond_rules),
                               copy.deepcopy(rules),
                               "Macro: conditional format"))

    def filter(self, sheet):
        return self._sheet(sheet)._filter

    def set_filter(self, sheet, state):
        from .auto_filter import FilterCmd
        s = self._sheet(sheet)
        self.flush()
        self.push(FilterCmd(s, copy.deepcopy(s._filter),
                            copy.deepcopy(state), "Macro: filter"))

    def filtered_rows(self, sheet):
        return set(getattr(self._sheet(sheet), "_filter_rows", ()))

    # ── charts ───────────────────────────────────────────────────────
    # During a run each chart is its spec; the windows follow at the end
    # (or when the macro lets the screen update).
    def charts(self, sheet):
        s = self._sheet(sheet)
        if s not in self._charts:
            from .collab.charts import spec_from_chart
            rows = []
            for i, ch in enumerate(s._charts):
                spec = spec_from_chart(ch, sheet)
                if spec is None:
                    spec = {"type": "Line", "series": [], "row": 0,
                            "col": 0, "width": ch.width(),
                            "height": ch.height(),
                            "title": ch._ax.get_title(), "_other": True}
                spec["name"] = getattr(ch, "_macro_name", None) or \
                    f"Chart {i + 1}"
                for k in ("xMin", "xMax", "yMin", "yMax"):
                    v = (getattr(ch, "_macro_limits", None) or {}).get(k)
                    if v is not None:
                        spec[k] = v
                rows.append([ch, copy.deepcopy(spec), spec])
            self._charts[s] = rows
        return [r[2] for r in self._charts[s]]

    def add_chart(self, sheet, spec):
        self.charts(sheet)
        self._charts[self._sheet(sheet)].append([None, None, spec])

    def remove_chart(self, sheet, spec):
        self.charts(sheet)
        rows = self._charts[self._sheet(sheet)]
        for row in list(rows):
            if row[2] is spec:
                rows.remove(row)
                if row[0] is not None:
                    from .undo_commands import DeleteChartCmd
                    self.push(DeleteChartCmd(self._sheet(sheet), row[0]))

    def flush_charts(self):
        """Bring the chart windows to what the macro made of them."""
        from .collab.charts import chart_from_spec
        from .undo_commands import DeleteChartCmd, InsertChartCmd
        for s, rows in list(self._charts.items()):
            for row in rows:
                ch, before, spec = row
                if spec == before:
                    continue
                diff = {k for k in set(spec) | set(before or {})
                        if spec.get(k) != (before or {}).get(k)}
                if ch is not None and (diff <= _IN_PLACE or
                                       spec.get("_other")):
                    self.push(ChartSpecCmd(ch, before,
                                           copy.deepcopy(spec)))
                else:
                    new = chart_from_spec(s, {**spec, "series": [
                        x for x in spec.get("series") or []
                        if x.get("ref")]})
                    if new is None:
                        continue            # nothing to plot yet
                    if ch is not None:
                        self.push(DeleteChartCmd(s, ch))
                    if self.undo is not None:
                        self.undo.push(InsertChartCmd(s, new))
                    row[0] = ch = new
                ch._macro_name = spec.get("name")
                ch._macro_limits = {k: spec.get(k) for k in
                                    ("xMin", "xMax", "yMin", "yMax")}
                row[1] = copy.deepcopy(spec)

    # ── names ────────────────────────────────────────────────────────
    def names(self):
        return self.wb.defined_names

    def set_names(self, names):
        from .core.names import to_list
        from .names_ui import NamesCmd
        self.flush()
        self.push(NamesCmd(self.wb, to_list(self.wb.defined_names),
                           to_list(names), "Macro: names"))

    # ── timers ───────────────────────────────────────────────────────
    def ontime(self, seconds, name, cancel=False):
        timers = self.win.__dict__.setdefault("_vba_timers", {})
        old = timers.pop(name.lower(), None)
        if old is not None:
            old.stop()
        if cancel:
            return
        t = timers[name.lower()] = QTimer(self.win)
        t.setSingleShot(True)
        win = self.win

        def due():
            if getattr(win, "_macro_running", False):
                t.start(200)                # after the one under way
                return
            if timers.get(name.lower()) is t:
                del timers[name.lower()]
            from .macros import run_macro
            run_macro(win, name)
        t.timeout.connect(due)
        t.start(int(min(seconds, 86400 * 20) * 1000))

    # ── files ────────────────────────────────────────────────────────
    def pick_files(self, kind, title, filters, initial, multi):
        flt = ";;".join(f"{label} ({pat.replace(';', ' ')})"
                        if "(" not in label else label
                        for label, pat in filters) or "All Files (*)"
        if kind == "folder":
            got = QFileDialog.getExistingDirectory(self.win, title, initial)
            return [got] if got else None
        if kind == "save":
            got, _f = QFileDialog.getSaveFileName(self.win, title, initial,
                                                  flt)
            return [got] if got else None
        if multi:
            got, _f = QFileDialog.getOpenFileNames(self.win, title,
                                                   initial, flt)
            return got or None
        got, _f = QFileDialog.getOpenFileName(self.win, title, initial, flt)
        return [got] if got else None

    def saved_as(self, path, copy=False):
        self.flush()
        self.flush_charts()
        low = path.lower()
        if low.endswith(".ksheet"):
            self.win._save_to_ksheet(path)
        elif low.endswith((".csv", ".txt", ".prn", ".tsv")):
            from .core.vba.excel_books import write_text
            write_text(self, self.active_sheet(), path,
                       "," if low.endswith(".csv") else "\t")
        else:
            self.win._save_to_excel(path)
        if not os.path.exists(path):
            raise VbaError(1004, f"Cannot write to '{path}'.")
        if not copy:
            self.win._current_file = path
            if hasattr(self.win, "_update_title"):
                self.win._update_title()

    def export_pdf(self, sheet, path):
        from PyQt5.QtPrintSupport import QPrinter

        from .printing import SheetRenderer, _make_printer
        self.flush()
        self.flush_charts()
        page = self.store_of(sheet).get("page")
        landscape = page is not None and \
            page.values.get("orientation") == 2
        side = "landscape" if landscape else "portrait"
        printer = _make_printer(side)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(path)
        SheetRenderer(self._sheet(sheet), orientation=side,
                      sheet_name=sheet).render(printer)
        if not os.path.exists(path):
            raise VbaError(1004, f"Cannot write to '{path}'.")


def show_books(win, app):
    """Workbooks a macro left open get a window each, as in Excel."""
    left, app.books[1:] = app.books[1:], []
    app.current = app
    if not left:
        return []
    import tempfile
    out = []
    for book in left:
        host = book.host
        path = host.path
        fresh = not path or host.dirty
        if fresh:
            path = os.path.join(tempfile.mkdtemp(prefix="ksheet_"),
                                os.path.splitext(host.name)[0] + ".xlsx")
            host.write(path, host.path)
        new = type(win)()
        new.show()
        new._open_path(path, add_recent=not fresh)
        if fresh:
            new._current_file = host.path or None
            new._update_title()
        out.append(new)
    keep = win.__dict__.setdefault("_macro_windows", [])
    keep += out
    return out


__all__ = ["HostMore", "SheetVisibleCmd", "ChartSpecCmd", "AttrCmd",
           "show_books"]
