"""Running macros against the Qt-free ``core.engine.Workbook`` (tests,
KherveCELL).  Formats live in a dict here; the engine keeps none.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .. import tables
from ..compiler import run_formula
from ..values import BLANK
from .excel import Host
from .values import VbaError


class EngineHost(Host):
    def __init__(self, workbook, name="Book1.xlsm", msgbox=None,
                 inputbox=None):
        self.wb = workbook
        self.name = name
        self.active = workbook.sheets[0].name if workbook.sheets else None
        self.sel = None
        self.formats = {}          # (sheet, r, c) → dict
        self.widths = {}
        self.heights = {}
        self.messages = []
        self._msgbox = msgbox
        self._inputbox = inputbox
        self.inputs = []
        #: called with each UserForm shown modally: a script playing the
        #: user (``form.named["button1"].user_click()``)
        self.on_form = None

    def _sheet(self, name):
        s = self.wb.sheet_by_name(name)
        if s is None:
            raise VbaError(9)
        return s

    def sheet_names(self):
        return self.wb.sheet_names()

    def active_sheet(self):
        if self.active not in self.wb.sheet_names():
            self.active = self.wb.sheet_names()[0]
        return self.active

    def activate_sheet(self, name):
        self.active = self._sheet(name).name
        self.sel = None

    def add_sheet(self, name=None, index=None):
        n = len(self.wb.sheets) + 1
        while name is None or self.wb.sheet_by_name(name) is not None:
            name = f"Sheet{n}"
            n += 1
        s = self.wb.add_sheet(name)
        if index is not None:
            self.wb.sheets.remove(s)
            self.wb.sheets.insert(index, s)
        return s.name

    def delete_sheet(self, name):
        if len(self.wb.sheets) == 1:
            raise VbaError(1004)
        self.wb.remove_sheet(name)

    def rename_sheet(self, old, new):
        try:
            self.wb.rename_sheet(old, new)
        except ValueError as exc:
            raise VbaError(1004, str(exc))
        if self.active == old:
            self.active = new

    def move_sheet(self, name, index):
        s = self._sheet(name)
        self.wb.sheets.remove(s)
        self.wb.sheets.insert(min(index, len(self.wb.sheets)), s)

    def value(self, sheet, r, c):
        v = self._sheet(sheet)._value(r, c)
        return None if v is BLANK else v

    def text(self, sheet, r, c):
        text = self._sheet(sheet).text(r, c)
        code = self.formats.get((sheet, r, c), {}).get(
            "excel_number_format")
        v = self.value(sheet, r, c) if code else None
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            from ..numbers import format_value
            from ..xlsx import number_format_from_xl
            ours = number_format_from_xl(code)
            if ours:
                return format_value(repr(v), ours)
        return text

    def source(self, sheet, r, c):
        return self._sheet(sheet).source(r, c)

    def set_sources(self, sheet, cells):
        s = self._sheet(sheet)
        for r, c, text in cells:
            s.set_cell(r, c, text)
        if self.on_change is not None:
            self.on_change(sheet, cells)

    def used_extent(self, sheet):
        s = self._sheet(sheet)
        if not s.sources:
            return 0, 0
        return (max(r for r, _c in s.sources) + 1,
                max(c for _r, c in s.sources) + 1)

    def get_format(self, sheet, r, c):
        return dict(self.formats.get((sheet, r, c), {}))

    def set_format(self, sheet, cells, props):
        for r, c in cells:
            f = self.formats.setdefault((sheet, r, c), {})
            props = dict(props)
            b = props.pop("borders", None)
            for side in (b or {}).get("sides", ()):
                if b.get("style") is None:
                    f.pop("b_" + side, None)
                else:
                    f["b_" + side] = {"style": b["style"],
                                      "color": b.get("color"),
                                      "line": b.get("line", 1)}
            for k, v in props.items():
                if v is None:
                    f.pop(k, None)
                else:
                    f[k] = v

    def clear_formats(self, sheet, cells):
        for r, c in cells:
            self.formats.pop((sheet, r, c), None)

    def store_of(self, sheet):
        s = self._sheet(sheet)
        if not hasattr(s, "_macro_store"):
            s._macro_store = {}
        return s._macro_store

    def names(self):
        return self.wb.defined_names

    def set_names(self, names):
        self.wb.defined_names.clear()
        self.wb.defined_names.update(names)
        self.wb.names_changed()

    def column_width(self, sheet, c):
        return self.widths.get((sheet, c), 8.43)

    def set_column_width(self, sheet, c, width):
        self.widths[(sheet, c)] = width

    def row_height(self, sheet, r):
        return self.heights.get((sheet, r), 15.0)

    def set_row_height(self, sheet, r, height):
        self.heights[(sheet, r)] = height

    def _move_cells(self, sheet, mapping):
        s = self._sheet(sheet)
        old = dict(s.sources)
        for (r, c) in list(old):
            s.set_cell(r, c, "")
        for (r, c), text in old.items():
            new = mapping(r, c)
            if new is not None:
                s.set_cell(new[0], new[1], text)

    def _move_block(self, sheet, mapping, axis=None, at=0, n=0):
        with self._quiet():
            self._move_cells(sheet, mapping)
        if axis:
            from ..names import shift
            tables.shift(self._sheet(sheet)._tables, axis, at, n)
            if shift(self.wb.defined_names, sheet, axis, at, n):
                self.wb.names_changed()
            self.tables_changed(sheet)

    def insert_rows(self, sheet, r, n):
        self._move_block(sheet, lambda rr, cc: (rr + n if rr >= r else rr,
                                                cc), "row", r, n)

    def delete_rows(self, sheet, r, n):
        self._move_block(sheet, lambda rr, cc: None if r <= rr < r + n
                         else (rr - n if rr >= r + n else rr, cc),
                         "row", r, -n)

    def insert_cols(self, sheet, c, n):
        self._move_block(sheet, lambda rr, cc: (rr, cc + n if cc >= c
                                                else cc), "col", c, n)

    def delete_cols(self, sheet, c, n):
        self._move_block(sheet, lambda rr, cc: None if c <= cc < c + n
                         else (rr, cc - n if cc >= c + n else cc),
                         "col", c, -n)

    def _quiet(self):
        """Moving cells is not typing: no table AutoExpansion."""
        wb = self.wb

        class _Quiet:
            def __enter__(self):
                self.was = wb.autoexpand
                wb.autoexpand = False

            def __exit__(self, *exc):
                wb.autoexpand = self.was
        return _Quiet()

    def insert_cells(self, sheet, r1, c1, r2, c2, shift):
        with self._quiet():
            super().insert_cells(sheet, r1, c1, r2, c2, shift)

    def delete_cells(self, sheet, r1, c1, r2, c2, shift):
        with self._quiet():
            super().delete_cells(sheet, r1, c1, r2, c2, shift)

    # ── Excel tables ─────────────────────────────────────────────────
    def tables(self, sheet):
        return self._sheet(sheet)._tables

    def all_tables(self):
        return [(n, t) for _s, n, t in self.wb.all_tables()]

    def tables_changed(self, sheet, gone=()):
        with self.wb._collect():
            self.wb.tables_changed(self._sheet(sheet), gone=gone)

    def formulas(self, sheet):
        s = self._sheet(sheet)
        return [(r, c, f) for (r, c), f in sorted(s._cell_formulas.items())]

    def selection(self):
        if self.sel is None or self.sel[0] != self.active_sheet():
            return (self.active_sheet(), 0, 0, 0, 0, 0, 0)
        return self.sel

    def select(self, sheet, r1, c1, r2, c2, ar, ac):
        self.active = sheet
        self.sel = (sheet, r1, c1, r2, c2, ar, ac)

    def msgbox(self, text, buttons, title):
        self.messages.append(text)
        if self._msgbox is not None:
            return self._msgbox(text, buttons, title)
        return 1 if buttons & 7 in (0, 1) else 6

    def inputbox(self, prompt, title, default):
        if self._inputbox is not None:
            return self._inputbox(prompt, title, default)
        if self.inputs:
            return self.inputs.pop(0)
        return default

    def evaluate(self, sheet, formula):
        return run_formula(self._sheet(sheet), formula)

    def function(self, name):
        s = self._sheet(self.active_sheet())
        ns = s._build_eval_ns()
        fn = ns.get(name) or ns.get(name.upper())
        return fn if callable(fn) else None

    def workbook_name(self):
        return self.name
