"""ksheet_author — a small, Qt-free library for authoring rich .ksheet
example files.

A ``.ksheet`` file is an HDF5 container.  Its loader
(``MainWindow._load_ksheet``) is pure ``h5py`` + JSON and re-evaluates
formulas itself on open, so a complete, richly-formatted workbook can be
written here without launching the GUI or rendering anything.

Typical use::

    from ksheet_author import Workbook, Series

    wb = Workbook()
    s = wb.add_sheet("Data")
    s.title_block("Projectile Motion", "A worked physics example")
    s.table(3, 0,
            headers=["t (s)", "height (m)"],
            rows=[[t, f"=100*A{r}-4.9*A{r}*A{r}"] for r, t in ...])
    s.note(0, 4, "Edit the launch speed in B1 — the chart updates.")
    s.chart([Series(x, y, "height", "Line", color="#4472c4")],
            at=(520, 40), title="Trajectory", xlabel="t", ylabel="h")
    s.equation(r"h(t) = v_0 t - \\tfrac12 g t^2", at=(520, 360))
    wb.save("examples/Projectile Motion.ksheet")

This module only depends on ``h5py``, ``numpy`` and the project's
``khervesheet.cellformat`` (imported for guaranteed-correct format
serialisation; that import pulls in ``PyQt5.QtCore`` but never needs a
``QApplication``).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import h5py

# Make the project importable when this script is run from anywhere.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from PyQt5.QtCore import Qt  # noqa: E402 — only QtCore constants, no app
from khervesheet.cellformat import (  # noqa: E402
    CellFormat, BorderSpec, formats_to_json,
)

# ── Constants the agent can use by name ──────────────────────────────

#: Friendly alignment names → Qt alignment bitmask (vertically centred).
ALIGN = {
    "left": int(Qt.AlignLeft | Qt.AlignVCenter),
    "center": int(Qt.AlignHCenter | Qt.AlignVCenter),
    "right": int(Qt.AlignRight | Qt.AlignVCenter),
}

#: Border line styles.
BORDER_STYLE = {
    "solid": int(Qt.SolidLine),
    "dash": int(Qt.DashLine),
    "dot": int(Qt.DotLine),
}

#: A pleasant, Excel-like palette for fills / accents.
PALETTE = {
    "header": "#4472c4",      # blue header fill
    "header_text": "#ffffff",
    "band": "#d9e1f2",        # light blue banding
    "band_alt": "#eef3fb",
    "good": "#c6efce",        # green
    "warn": "#ffeb9c",        # amber
    "bad": "#ffc7ce",         # red
    "note": "#fff2a8",        # yellow sticky note
    "accent": "#ed7d31",
    "grid": "#bfbfbf",
}

#: Valid chart plot types (see graph.py).
PLOT_TYPES = ("Line", "Scatter", "Line+Symbol", "Bar", "Step", "Stem",
              "Histogram", "Box")


def validate_latex(latex: str) -> None:
    """Raise ``ValueError`` if matplotlib mathtext cannot parse *latex*.

    Mathtext (not full LaTeX) renders the equations, so e.g. ``\\tfrac``
    is invalid.  Catching it here turns a silent blank render into a
    clear authoring-time error.  If matplotlib is unavailable the check
    is skipped.
    """
    try:
        from matplotlib.mathtext import MathTextParser
    except Exception:
        return
    try:
        MathTextParser("agg").parse(f"${latex}$")
    except Exception as exc:
        raise ValueError(
            f"Invalid mathtext equation {latex!r}: {exc}. "
            "Mathtext is not full LaTeX — avoid \\tfrac/\\dfrac/\\text; "
            "use \\frac and \\mathrm{}.") from exc


# ── Chart series ─────────────────────────────────────────────────────

@dataclass
class Series:
    """One data series for a chart.

    *x* / *y* are numeric sequences used for the initial render.  Extra
    keyword style attributes (``color``, ``linewidth``, ``linestyle``,
    ``marker``, ``markersize``, ``markerfacecolor``, ``markeredgecolor``)
    are written to the series ``props`` so they survive a round-trip.

    **Bind the series to the sheet so the plot is *live* (not a static
    snapshot).**  Set ``y_col`` to the 0-based source column holding Y,
    ``x_col`` to the column holding X (omit for a row-index X), and
    ``row_start`` / ``row_end`` to the 0-based, inclusive data-row bounds.
    When every series in a chart is bound this way, the chart re-reads
    those columns whenever a cell changes — so editing an input updates
    the curve.  The ``x`` / ``y`` arrays you pass must match what those
    columns evaluate to, so the first render and the live data agree.
    """

    x: Sequence[float]
    y: Sequence[float]
    label: str = "series"
    plot_type: str = "Line"
    color: Optional[str] = None
    linewidth: Optional[float] = None
    linestyle: Optional[str] = None
    marker: Optional[str] = None
    markersize: Optional[float] = None
    markerfacecolor: Optional[str] = None
    markeredgecolor: Optional[str] = None
    # Live data-binding (0-based column / inclusive row indices).
    x_col: Optional[int] = None
    y_col: Optional[int] = None
    row_start: Optional[int] = None
    row_end: Optional[int] = None

    def _props(self) -> dict:
        keys = ("color", "linewidth", "linestyle", "marker", "markersize",
                "markerfacecolor", "markeredgecolor")
        props = {k: getattr(self, k) for k in keys
                 if getattr(self, k) is not None}
        # Source mapping so the chart can re-read the sheet on edit.
        if self.x_col is not None:
            props["x_col"] = int(self.x_col)
        if self.row_start is not None:
            props["x_row_start"] = int(self.row_start)
            props["y_row_start"] = int(self.row_start)
        if self.row_end is not None:
            props["x_row_end"] = int(self.row_end)
            props["y_row_end"] = int(self.row_end)
        return props


#: The look every authored chart gets unless ``chart(look=...)`` says
#: otherwise: kSheet's Clean preset (no top/right frame, soft grey axes)
#: with a light grid both ways, a bold title and readable labels.  It is
#: stored as the chart's saved look, so kSheet applies it on open.
DEFAULT_LOOK = {"preset": "clean", "grid": "both", "title_size": 12,
                "title_bold": True, "label_size": 10, "tick_size": 9}
#: Look for spectra and other plots meant for a paper.
PUBLICATION_LOOK = {"preset": "publication", "title_size": 12,
                    "title_bold": True, "label_size": 10, "tick_size": 9}


# ── Sheet ────────────────────────────────────────────────────────────

class Sheet:
    """A single grid tab being authored."""

    def __init__(self, name: str):
        self.name = name
        self._cells: Dict[Tuple[int, int], str] = {}
        self._formats: Dict[Tuple[int, int], CellFormat] = {}
        self._merges: List[Tuple[int, int, int, int]] = []
        self._col_widths: Dict[int, int] = {}
        self._designations: Dict[int, str] = {}
        self._notes: Dict[str, dict] = {}
        self._links: Dict[str, str] = {}
        self._dropdowns: Dict[str, List[str]] = {}
        self._buttons: Dict[str, dict] = {}
        self._charts: List[dict] = []
        self._equations: List[dict] = []
        self._row_heights: Dict[int, int] = {}
        self._title = None
        self._explain = None
        self._max_row = 0
        self._max_col = 0

    # ── Cell content ─────────────────────────────────────────────────

    def set(self, row: int, col: int, value) -> "Sheet":
        """Write a literal value (string/number) to a cell."""
        self._cells[(row, col)] = "" if value is None else str(value)
        self._grow(row, col)
        return self

    def formula(self, row: int, col: int, expr: str) -> "Sheet":
        """Write a formula.  ``expr`` should start with ``=``."""
        if not expr.startswith("="):
            expr = "=" + expr
        self._cells[(row, col)] = expr
        self._grow(row, col)
        return self

    def _grow(self, row: int, col: int):
        self._max_row = max(self._max_row, row)
        self._max_col = max(self._max_col, col)

    # ── Formatting ───────────────────────────────────────────────────

    def fmt(self, row: int, col: int, *, bold=None, italic=None,
            underline=None, bg=None, font_color=None, font_family=None,
            font_size=None, align=None, number_format=None,
            wrap=None) -> "Sheet":
        """Apply visual formatting to one cell.

        *align* accepts ``"left"`` / ``"center"`` / ``"right"``.
        *bg* / *font_color* are hex strings like ``"#4472c4"``.
        """
        cf = self._formats.setdefault((row, col), CellFormat())
        if bold is not None:
            cf.bold = bold
        if italic is not None:
            cf.italic = italic
        if underline is not None:
            cf.underline = underline
        if bg is not None:
            cf.bg_color = bg
        if font_color is not None:
            cf.font_color = font_color
        if font_family is not None:
            cf.font_family = font_family
        if font_size is not None:
            cf.font_size = float(font_size)
        if align is not None:
            cf.alignment = ALIGN.get(align, align)
        if number_format is not None:
            cf.number_format = number_format
        if wrap is not None:
            cf.wrap_text = wrap
        self._grow(row, col)
        return self

    def fmt_range(self, r1, c1, r2, c2, **kw) -> "Sheet":
        """Apply :meth:`fmt` to every cell in a rectangular block."""
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                self.fmt(r, c, **kw)
        return self

    def box(self, r1, c1, r2, c2, *, color="#000000", width=1.0,
            style="solid", inner=False) -> "Sheet":
        """Draw borders around (and optionally inside) a block."""
        st = BORDER_STYLE.get(style, int(Qt.SolidLine))

        def edge(r, c, side):
            cf = self._formats.setdefault((r, c), CellFormat())
            setattr(cf, f"border_{side}",
                    BorderSpec(style=st, color=color, width=width))
            self._grow(r, c)

        for c in range(c1, c2 + 1):
            edge(r1, c, "top")
            edge(r2, c, "bottom")
        for r in range(r1, r2 + 1):
            edge(r, c1, "left")
            edge(r, c2, "right")
        if inner:
            for r in range(r1, r2 + 1):
                for c in range(c1, c2 + 1):
                    edge(r, c, "top")
                    edge(r, c, "bottom")
                    edge(r, c, "left")
                    edge(r, c, "right")
        return self

    def merge(self, row, col, row_span, col_span) -> "Sheet":
        """Merge a block of cells (anchor at top-left)."""
        self._merges.append((row, col, row_span, col_span))
        self._grow(row + row_span - 1, col + col_span - 1)
        return self

    def col_width(self, col: int, px: int) -> "Sheet":
        self._col_widths[col] = int(px)
        self._grow(0, col)
        return self

    def row_height(self, row: int, px: int) -> "Sheet":
        self._row_heights[row] = int(px)
        self._grow(row, 0)
        return self

    def designate(self, col: int, role: str) -> "Sheet":
        """Mark a column as ``"X"`` or ``"Y"`` (for chart axis hints)."""
        self._designations[col] = role
        self._grow(0, col)
        return self

    # ── High-level helpers ───────────────────────────────────────────

    def title_block(self, title: str, subtitle: str = "",
                    row: int = 0, col: int = 0, span: int = 6) -> "Sheet":
        """Big bold title with an optional subtitle line underneath.

        On save the house style (``ksheet_theme``) widens it into a
        banner across the sheet's used columns."""
        self._title = (row, col, span, bool(subtitle))
        self.set(row, col, title)
        self.fmt(row, col, bold=True, font_size=18,
                 font_color=PALETTE["header"])
        self.merge(row, col, 1, span)
        if subtitle:
            self.set(row + 1, col, subtitle)
            self.fmt(row + 1, col, italic=True, font_color="#555555")
            self.merge(row + 1, col, 1, span)
        return self

    def table(self, start_row: int, start_col: int, *,
              headers: Sequence[str],
              rows: Sequence[Sequence],
              number_format: Optional[str] = None,
              banded: bool = True,
              align_data: str = "right") -> "Sheet":
        """Write a styled table: filled bold header, banded rows, border.

        ``rows`` cells beginning with ``=`` are treated as formulas.
        Returns self; the block spans ``len(rows)+1`` rows.
        """
        ncol = len(headers)
        # Header.
        for j, h in enumerate(headers):
            c = start_col + j
            self.set(start_row, c, h)
            self.fmt(start_row, c, bold=True, bg=PALETTE["header"],
                     font_color=PALETTE["header_text"], align="center")
        # Body.
        for i, row in enumerate(rows):
            r = start_row + 1 + i
            band = (PALETTE["band_alt"] if (banded and i % 2) else None)
            for j in range(ncol):
                c = start_col + j
                val = row[j] if j < len(row) else ""
                if isinstance(val, str) and val.startswith("="):
                    self.formula(r, c, val)
                else:
                    self.set(r, c, val)
                kw = dict(align=align_data)
                if band:
                    kw["bg"] = band
                if number_format and j > 0:
                    kw["number_format"] = number_format
                self.fmt(r, c, **kw)
        # First column left-aligned (labels).
        for i in range(len(rows)):
            self.fmt(start_row + 1 + i, start_col, align="left")
        # Outer border.
        self.box(start_row, start_col,
                 start_row + len(rows), start_col + ncol - 1,
                 color=PALETTE["header"], width=1.0)
        return self

    # ── Annotations ──────────────────────────────────────────────────

    def note(self, row: int, col: int, text: str,
             kind: str = "note") -> "Sheet":
        """Attach a sticky note (``kind="note"`` = yellow rectangle) or a
        ``kind="comment"`` to a cell."""
        self._notes[f"{row},{col}"] = {"text": text, "kind": kind}
        self._grow(row, col)
        return self

    def explain(self, text: str, heading: str = "About this example"
                ) -> "Sheet":
        """A visible explanation panel (not a hover note): what the sheet
        shows, what to change, what to look for.  Placed on save to the
        right of the data and any =PY plot; paragraphs split on ``\n``."""
        self._explain = (heading, text)
        return self

    def link(self, row: int, col: int, url: str) -> "Sheet":
        self._links[f"{row},{col}"] = url
        self._grow(row, col)
        return self

    def dropdown(self, row: int, col: int,
                 options: Sequence[str]) -> "Sheet":
        self._dropdowns[f"{row},{col}"] = list(options)
        self._grow(row, col)
        return self

    def button(self, row: int, col: int, label: str, macro: str,
               span: int = 1, color: str = "#2563eb") -> "Sheet":
        """A cell button that runs the VBA macro *macro* when clicked."""
        self._buttons[f"{row},{col}"] = {
            "label": label, "macro": macro, "mode": "set", "target": "",
            "color": color}
        self.set(row, col, label)
        self.fmt(row, col, align="center", bold=True)
        if span > 1:
            self.merge(row, col, 1, span)
        self._grow(row, col + span - 1)
        return self

    # ── Embedded objects ─────────────────────────────────────────────

    def chart(self, series: Sequence[Series], *, at=(480, 40),
              size=(420, 300), title="", xlabel="X", ylabel="Y",
              grid=True, legend=True, xscale="linear",
              yscale="linear", look: Optional[dict] = None,
              categories: Optional[Sequence[str]] = None) -> "Sheet":
        """Add a matplotlib chart overlay built from *series*.

        *categories* labels the X ticks (bar charts of named items).
        *look* is the chart's saved look (``DEFAULT_LOOK`` when omitted;
        ``PUBLICATION_LOOK``, or ``{}`` for plain matplotlib).

        If **every** series sets ``y_col`` (see :class:`Series`), the
        chart is bound to the sheet and updates live when those columns
        change.  Mixing bound and unbound series is rejected, because the
        live-update path zips series to ``y_cols`` by position.
        """
        ser_dicts = []
        for s in series:
            props = s._props()
            # Lines a little heavier than matplotlib's 1.5 by default.
            if s.plot_type in ("Line", "Line+Symbol", "Step") and \
                    "linewidth" not in props:
                props["linewidth"] = 2.0
            ser_dicts.append({
                "x": np.asarray(s.x, dtype=float),
                "y": np.asarray(s.y, dtype=float),
                "label": s.label,
                "plot_type": s.plot_type,
                "props": props,
            })
        ch = {
            "series": ser_dicts,
            "pos_x": int(at[0]), "pos_y": int(at[1]),
            "width": int(size[0]), "height": int(size[1]),
            "title": title, "xlabel": xlabel, "ylabel": ylabel,
            "xscale": xscale, "yscale": yscale, "grid": bool(grid),
            "legend_visible": bool(legend),
            "look": dict(DEFAULT_LOOK if look is None else look),
        }
        if not grid and ch["look"].get("grid"):
            ch["look"]["grid"] = "none"
        bound = [s for s in series if s.y_col is not None]
        if bound:
            if len(bound) != len(series):
                raise ValueError(
                    "chart(): either all series must set y_col (live "
                    "data-binding) or none.")
            ch["y_cols"] = [int(s.y_col) for s in series]
            xcols = {s.x_col for s in series if s.x_col is not None}
            if len(xcols) == 1:
                ch["x_col"] = int(next(iter(xcols)))
        if not categories and bound and all(
                x.plot_type == "Bar" for x in series) and \
                all(x.x_col is None for x in series):
            categories = self._text_labels(series[0].row_start,
                                           series[0].row_end)
        if categories:
            ch["cat_labels"] = [str(c) for c in categories]
        self._charts.append(ch)
        return self

    def _text_labels(self, r0, r1):
        """Column A of rows *r0*..*r1* when every one is plain text (the
        names a bar chart's bars stand for), else None."""
        if r0 is None or r1 is None:
            return None
        out = []
        for r in range(int(r0), int(r1) + 1):
            v = self._cells.get((r, 0), "")
            v = "" if v is None else str(v)
            try:
                float(v)
                return None
            except ValueError:
                pass
            if not v or v.startswith("="):
                return None
            out.append(v)
        return out

    def equation(self, latex: str, *, at=None, fontsize=20,
                 color="#000000", bg_color=None, border_color=None,
                 border_width=1.0, size=None) -> "Sheet":
        """Embed a LaTeX equation (rendered with matplotlib **mathtext**).

        Note: mathtext is *not* full LaTeX — amsmath commands such as
        ``\\tfrac`` / ``\\dfrac`` and ``\\text{}`` are unsupported; use
        ``\\frac`` and ``\\mathrm{}`` instead.  The string is validated
        here and a ``ValueError`` is raised if mathtext cannot parse it,
        so bad markup fails at authoring time rather than rendering blank.
        """
        validate_latex(latex)
        d = {
            "latex": latex, "fontsize": int(fontsize), "color": color,
            "bg_color": bg_color, "border_color": border_color,
            "border_width": float(border_width),
            "group_id": None,
        }
        if at is None:          # stacked under the explanation on save
            d["auto"] = True
        else:
            d["pos_x"], d["pos_y"] = int(at[0]), int(at[1])
        if size is not None:
            d["width"], d["height"] = int(size[0]), int(size[1])
        self._equations.append(d)
        return self

    # ── HDF5 emission ────────────────────────────────────────────────

    def _dims(self, min_rows: int, min_cols: int) -> Tuple[int, int]:
        return (max(self._max_row + 1, min_rows),
                max(self._max_col + 1, min_cols))

    def _write(self, f: h5py.File, index: int,
               min_rows: int, min_cols: int):
        n_rows, n_cols = self._dims(min_rows, min_cols)
        sg = f.create_group(f"sheet_{index}")
        sg.attrs["name"] = self.name
        sg.attrs["rows"] = n_rows
        sg.attrs["cols"] = n_cols

        # Cells (row-major flat string array; formulas stored verbatim).
        data = [self._cells.get((r, c), "")
                for r in range(n_rows) for c in range(n_cols)]
        sg.create_dataset("cells", data=data, dtype=h5py.string_dtype())

        # Formats.
        fmt_json = formats_to_json(self._formats)
        if fmt_json:
            sg.attrs["cell_formats"] = fmt_json

        # Merges.
        if self._merges:
            sg.attrs["merged_ranges"] = json.dumps(
                [list(m) for m in self._merges])

        # Designations.
        if self._designations:
            sg.attrs["col_designations"] = json.dumps(
                {str(k): v for k, v in self._designations.items()})

        # Insert-ops (notes / links / dropdowns).
        iops = {}
        if self._notes:
            iops["notes"] = self._notes
        if self._links:
            iops["links"] = self._links
        if self._dropdowns:
            iops["dropdowns"] = self._dropdowns
        if self._buttons:
            iops["buttons"] = self._buttons
        if iops:
            sg.attrs["insert_ops"] = json.dumps(iops)

        if self._row_heights:
            sg.attrs["row_heights"] = json.dumps(
                {str(r): h for r, h in self._row_heights.items()
                 if r < n_rows})

        # Column widths (one per column; default 90 px).
        widths = [self._col_widths.get(c, 90) for c in range(n_cols)]
        sg.create_dataset("col_widths", data=widths)

        # Charts.
        sg.attrs["chart_count"] = len(self._charts)
        for ci, ch in enumerate(self._charts):
            cg = sg.create_group(f"chart_{ci}")
            cg.attrs["pos_x"] = ch["pos_x"]
            cg.attrs["pos_y"] = ch["pos_y"]
            cg.attrs["width"] = ch["width"]
            cg.attrs["height"] = ch["height"]
            cg.attrs["title"] = ch["title"]
            cg.attrs["xlabel"] = ch["xlabel"]
            cg.attrs["ylabel"] = ch["ylabel"]
            cg.attrs["xscale"] = ch["xscale"]
            cg.attrs["yscale"] = ch["yscale"]
            cg.attrs["grid"] = ch["grid"]
            cg.attrs["legend_visible"] = ch["legend_visible"]
            cg.attrs["legend_size"] = 9
            if ch.get("cat_labels"):
                cg.attrs["cat_labels"] = json.dumps(ch["cat_labels"])
            if ch.get("look"):
                cg.attrs["rest"] = json.dumps({"look": ch["look"]})
            # Live data-binding to sheet columns.
            if ch.get("x_col") is not None:
                cg.attrs["x_col"] = int(ch["x_col"])
            if ch.get("y_cols"):
                cg.attrs["y_cols"] = json.dumps(ch["y_cols"])
            cg.attrs["series_count"] = len(ch["series"])
            for ki, s in enumerate(ch["series"]):
                srg = cg.create_group(f"series_{ki}")
                srg.create_dataset("x", data=s["x"])
                srg.create_dataset("y", data=s["y"])
                srg.attrs["label"] = s["label"]
                srg.attrs["plot_type"] = s["plot_type"]
                if s["props"]:
                    srg.attrs["props"] = json.dumps(s["props"])

        # Images / shapes: none from this authoring API.
        sg.attrs["image_count"] = 0
        sg.attrs["shape_count"] = 0

        # Equations.
        sg.attrs["equation_count"] = len(self._equations)
        for ei, eq in enumerate(self._equations):
            eqg = sg.create_group(f"equation_{ei}")
            eqg.attrs["data"] = json.dumps(eq)


# ── Workbook ─────────────────────────────────────────────────────────

class Workbook:
    """A collection of sheets that serialises to a ``.ksheet`` file."""

    def __init__(self, min_rows: int = 40, min_cols: int = 14,
                 theme: Optional[str] = None):
        """*theme* names a ``ksheet_theme.THEMES`` entry; by default one
        is picked from the file name, and ``"none"`` skips the house
        style."""
        self.theme = theme
        self.sheets: List[Sheet] = []
        self.min_rows = min_rows
        self.min_cols = min_cols
        self.modules: List[dict] = []       # VBA, see add_module

    def add_module(self, name: str, code: str, kind: str = "standard"
                   ) -> "Workbook":
        """A VBA module (*kind* "standard", "class" or "document": the
        code behind the sheet called *name*, or ThisWorkbook)."""
        self.modules.append({"name": name, "code": code, "kind": kind})
        return self

    def add_form(self, layout, code: str) -> "Workbook":
        """A UserForm: *layout* is a ``core.vba.oforms.Item``, sizes in
        points (needs the khervesheet package)."""
        import base64
        import sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        from khervesheet.core.vba.oforms_write import build
        self.add_module(layout.name, code, "form")
        self.modules[-1]["designer"] = {
            k: base64.b64encode(v).decode("ascii")
            for k, v in build(layout).items()}
        return self

    def add_sheet(self, name: str) -> Sheet:
        s = Sheet(name)
        self.sheets.append(s)
        return s

    def save(self, path: str):
        """Write the workbook to *path* (creates parent dirs)."""
        if not self.sheets:
            raise ValueError("Workbook has no sheets.")
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        if self.theme != "none":
            from ksheet_theme import apply_house_style, pick_theme
            theme = self.theme or pick_theme(os.path.basename(path))
            from ksheet_theme import audit
            problems = []
            for sheet in self.sheets:
                apply_house_style(sheet, theme)
                problems += [f"{sheet.name}: {p}" for p in audit(sheet)]
            if not self.modules and \
                    not any(s._equations for s in self.sheets):
                problems.append("no equation anywhere (Sheet.equation)")
            self.problems = problems
            for p in problems:
                print(f"LAYOUT {os.path.basename(path)}: {p}")
            if problems and os.environ.get("KSHEET_STRICT"):
                raise ValueError(f"{path}: " + "; ".join(problems))
        with h5py.File(path, "w") as f:
            f.attrs["format"] = "ksheet"
            f.attrs["version"] = 1
            f.attrs["sheet_count"] = len(self.sheets)
            if self.modules:
                f.attrs["vba_project"] = json.dumps(
                    {"modules": self.modules, "codenames": {}})
            for i, sheet in enumerate(self.sheets):
                sheet._write(f, i, self.min_rows, self.min_cols)
        return path
