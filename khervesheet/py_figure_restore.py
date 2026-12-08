"""Pictures loaded from a .ksheet that are =PY plots go back to their
cell, so running the cell again replaces the plot instead of stacking a
new one on top of the saved copies.

Files saved before the plots were tagged hold one untagged copy per
save, all at the same spot beside the cell: those copies are merged and
the one left is given back to the cell whose plot position it has.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations


def _py_cells(sheet) -> list:
    from .core.python import is_python_source
    return [rc for rc, f in getattr(sheet, "_cell_formulas", {}).items()
            if f and is_python_source(f)]


def _plot_spot(sheet, row, col) -> tuple:
    """Where ``_place_py_embed`` puts a cell's plot (unscrolled view)."""
    t = sheet.table
    return (max(0, t.columnViewportPosition(col) + t.columnWidth(col) + 4),
            max(0, t.rowViewportPosition(row)))


def _nearest_cell(sheet, pos, py_cells, reach=160):
    """The =PY cell whose plot spot is closest to *pos*, if near."""
    best, dist = None, reach
    for r, c in py_cells:
        x, y = _plot_spot(sheet, r, c)
        d = max(abs(x - pos[0]), abs(y - pos[1]))
        if d <= dist:
            best, dist = (r, c), d
    return best


def restore_images(sheet, img_dicts, viewport) -> None:
    from .embedded_image import EmbeddedImage
    if not hasattr(sheet, "_py_figures"):
        sheet._py_figures = {}
    py_cells = _py_cells(sheet)
    # Untagged pictures stacked exactly on one another are copies of a
    # plot saved again and again: keep the last of each stack.
    count, last_at = {}, {}
    for i, d in enumerate(img_dicts):
        if "py_cell" not in d:
            pos = (d["pos_x"], d["pos_y"])
            count[pos] = count.get(pos, 0) + 1
            last_at[pos] = i
    for i, d in enumerate(img_dicts):
        cell = d.get("py_cell")
        pos = (d["pos_x"], d["pos_y"])
        if cell is None:
            if count[pos] > 1 and last_at[pos] != i:
                continue                   # an older stacked copy
            if py_cells and count[pos] > 1:
                cell = _nearest_cell(sheet, pos, py_cells)
        img = EmbeddedImage.from_dict(d, viewport)
        sheet._images.append(img)
        if cell is not None:
            cell = tuple(cell)
            old = sheet._py_figures.pop(cell, None)
            if old is not None and old in sheet._images:
                sheet._images.remove(old)
                old.deleteLater()
            sheet._py_figures[cell] = img


def replace_py_plots(sheet) -> None:
    """Move every =PY plot to its cell's plot spot (after sizes load)."""
    figs = getattr(sheet, "_py_figures", None)
    if not figs:
        return
    t = sheet.table
    sx = t.horizontalScrollBar().value()
    sy = t.verticalScrollBar().value()
    for (r, c), img in list(figs.items()):
        try:
            if sx == 0 and sy == 0:
                img.move(*_plot_spot(sheet, r, c))
        except RuntimeError:
            continue
