"""Cell formatting — background colour, borders, and delegate.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from PyQt5.QtCore import Qt, QPoint, QRect, QRectF, QModelIndex
from PyQt5.QtGui import (QPen, QColor, QPainter, QFont, QFontMetrics,
                         QPolygon, QPalette, QBrush)
from PyQt5.QtWidgets import (
    QStyledItemDelegate, QStyleOptionViewItem, QTableWidget,
    QStyle,
)


# ── Data classes ────────────────────────────────────────────────────

@dataclass
class BorderSpec:
    """Specification for a single cell edge border."""
    style: int = Qt.SolidLine   # Qt.SolidLine, Qt.DashLine, etc.
    color: str = "#000000"
    width: float = 1.0

    def to_dict(self) -> dict:
        return {"style": self.style, "color": self.color,
                "width": self.width}

    @classmethod
    def from_dict(cls, d: dict) -> BorderSpec:
        return cls(style=int(d.get("style", Qt.SolidLine)),
                   color=d.get("color", "#000000"),
                   width=float(d.get("width", 1.0)))


@dataclass
class CellFormat:
    """Per-cell visual formatting (fill, borders, font, alignment)."""
    bg_color: Optional[str] = None
    border_top: Optional[BorderSpec] = None
    border_bottom: Optional[BorderSpec] = None
    border_left: Optional[BorderSpec] = None
    border_right: Optional[BorderSpec] = None
    # Font properties.
    bold: Optional[bool] = None
    italic: Optional[bool] = None
    underline: Optional[bool] = None
    font_family: Optional[str] = None
    font_size: Optional[float] = None
    font_color: Optional[str] = None
    alignment: Optional[int] = None
    number_format: Optional[str] = None
    wrap_text: Optional[bool] = None
    # Indent level (Excel's Increase Indent) and text orientation in
    # degrees, -90…90, or 255 for stacked vertical text.
    indent: Optional[int] = None
    rotation: Optional[int] = None

    def is_empty(self) -> bool:
        return (self.bg_color is None
                and self.border_top is None
                and self.border_bottom is None
                and self.border_left is None
                and self.border_right is None
                and self.bold is None
                and self.italic is None
                and self.underline is None
                and self.font_family is None
                and self.font_size is None
                and self.font_color is None
                and self.alignment is None
                and self.number_format is None
                and self.wrap_text is None
                and not self.indent
                and not self.rotation)

    def to_dict(self) -> dict:
        d: dict = {}
        if self.bg_color:
            d["bg"] = self.bg_color
        for side in ("top", "bottom", "left", "right"):
            b = getattr(self, f"border_{side}")
            if b is not None:
                d[f"b_{side}"] = b.to_dict()
        if self.bold is not None:
            d["bold"] = self.bold
        if self.italic is not None:
            d["italic"] = self.italic
        if self.underline is not None:
            d["underline"] = self.underline
        if self.font_family is not None:
            d["font_family"] = self.font_family
        if self.font_size is not None:
            d["font_size"] = self.font_size
        if self.font_color is not None:
            d["font_color"] = self.font_color
        if self.alignment is not None:
            d["alignment"] = int(self.alignment)
        if self.number_format is not None:
            d["number_format"] = self.number_format
        if self.wrap_text is not None:
            d["wrap_text"] = self.wrap_text
        if self.indent:
            d["indent"] = int(self.indent)
        if self.rotation:
            d["rotation"] = int(self.rotation)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> CellFormat:
        cf = cls()
        cf.bg_color = d.get("bg")
        for side in ("top", "bottom", "left", "right"):
            bd = d.get(f"b_{side}")
            if bd:
                setattr(cf, f"border_{side}", BorderSpec.from_dict(bd))
        cf.bold = d.get("bold")
        cf.italic = d.get("italic")
        cf.underline = d.get("underline")
        cf.font_family = d.get("font_family")
        cf.font_size = d.get("font_size")
        if cf.font_size is not None:
            cf.font_size = float(cf.font_size)
        cf.font_color = d.get("font_color")
        cf.alignment = d.get("alignment")
        if cf.alignment is not None:
            cf.alignment = int(cf.alignment)
        cf.number_format = d.get("number_format")
        cf.wrap_text = d.get("wrap_text")
        cf.indent = int(d["indent"]) if d.get("indent") else None
        cf.rotation = int(d["rotation"]) if d.get("rotation") else None
        return cf


# ── Serialisation helpers ───────────────────────────────────────────

def formats_to_json(formats: Dict[Tuple[int, int], CellFormat]) -> str:
    """Serialise cell formats dict to JSON string."""
    out = {}
    for (r, c), cf in formats.items():
        if not cf.is_empty():
            out[f"{r},{c}"] = cf.to_dict()
    return json.dumps(out) if out else ""


def formats_from_json(s: str) -> Dict[Tuple[int, int], CellFormat]:
    """Deserialise cell formats dict from JSON string."""
    if not s:
        return {}
    raw = json.loads(s)
    result: Dict[Tuple[int, int], CellFormat] = {}
    for key, val in raw.items():
        r, c = key.split(",")
        result[(int(r), int(c))] = CellFormat.from_dict(val)
    return result


# ── Delegate ────────────────────────────────────────────────────────

class CellFormatDelegate(QStyledItemDelegate):
    """Draws cell borders stored in a shared *formats* dict.

    Background colour is handled via QTableWidgetItem.setBackground()
    for performance; only borders need custom painting.
    """

    # Called with each new in-cell editor (the sheet's Excel key modes).
    editor_hook = None

    #: Called as ``hook(editor, event)`` when an editor loses focus;
    #: returning True stops the default commit-and-close.
    focus_out_hook = None

    def createEditor(self, parent, option, index):
        ed = super().createEditor(parent, option, index)
        from PyQt5.QtWidgets import QLineEdit
        if isinstance(ed, QLineEdit):
            from .excel_grid import style_cell_editor
            style_cell_editor(ed)
        if self.editor_hook is not None and ed is not None:
            self.editor_hook(ed)
        return ed

    #: ``hook(index) -> str | None``: the text to edit instead of the
    #: shown value (a formula cell is edited as its formula).
    editor_text_hook = None

    def setEditorData(self, editor, index):
        hook = self.editor_text_hook
        text = hook(index) if hook is not None else None
        from PyQt5.QtWidgets import QLineEdit
        if text is not None and isinstance(editor, QLineEdit):
            editor.setText(text)
            return
        super().setEditorData(editor, index)

    def eventFilter(self, editor, event):
        from PyQt5.QtCore import QEvent
        if (event.type() == QEvent.FocusOut
                and self.focus_out_hook is not None):
            try:
                if self.focus_out_hook(editor, event):
                    return False      # the editor still sees its focus-out
            except RuntimeError:
                pass
        return super().eventFilter(editor, event)

    # Cycling colours for formula reference highlights (Excel-like).
    REF_COLORS = [
        "#4472c4",   # blue
        "#ed7d31",   # orange
        "#a5a5a5",   # grey
        "#ffc000",   # gold
        "#5b9bd5",   # light blue
        "#70ad47",   # green
        "#e74c3c",   # red
        "#9b59b6",   # purple
    ]

    def __init__(self, formats: Dict[Tuple[int, int], CellFormat],
                 parent=None):
        super().__init__(parent)
        self._formats = formats
        # Formula reference highlights: {(row, col): color_hex}
        self._ref_highlights: Dict[Tuple[int, int], str] = {}
        # Sparklines: {(row, col): {"col": int, "r1": int, "r2": int,
        #              "type": "line"|"bar"|"winloss", "color": str}}
        self._sparklines: Dict[Tuple[int, int], dict] = {}
        # Notes: {(row, col): str} — pointer set by SheetWidget
        self._notes: Dict[Tuple[int, int], str] = {}
        # Dropdowns: {(row, col): list[str]} — pointer set by SheetWidget
        self._dropdowns: Dict[Tuple[int, int], list] = {}
        # Cell buttons: {(row, col): spec} — pointer set by SheetWidget.
        # The face is painted here; the label is the cell's own text.
        self._buttons: Dict[Tuple[int, int], dict] = {}
        # Cell formulas: {(row, col): "=..."} — pointer set by SheetWidget.
        # Used to give Python (=PY) cells a tint and a "PY" badge.
        self._cell_formulas: Dict[Tuple[int, int], str] = {}
        # Python loop intervals: {(row, col): seconds} — pointer set by
        # SheetWidget; drives the loop marker on the PY badge.
        self._py_loops: Dict[Tuple[int, int], int] = {}
        # Live spell-check: when True, misspelled words get a red wavy
        # underline.  Toggled from the Tools menu.
        self._spell_enabled: bool = False

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        from .excel_style import style_option
        style_option(self, option, index)
        # A checkbox cell holds "TRUE"/"FALSE" so formulas and =PY cells
        # can read it, but the tick already says which — drawing the
        # word next to the box is noise.  Hide the text, keep the value.
        if index.data(Qt.CheckStateRole) is not None:
            option.text = ""
        # A Python cell's value sits right of its PY tag; an object or
        # an error is drawn as a chip instead of plain text.
        key = (index.row(), index.column())
        # Text too wide for a column whose neighbour is filled is cut at
        # the cell's edge, as in Excel ("Large or"): Qt would wrap it at
        # the spaces and show one line of the middle, or add an ellipsis.
        cf = self._formats.get(key)
        if not (cf and cf.wrap_text):
            option.features &= ~QStyleOptionViewItem.WrapText
            option.textElideMode = Qt.ElideNone
        if key not in self._buttons:
            self._keep_readable(option)
        if self._is_py(key):
            from .py_look import chip_kind, tag_width
            option.rect = option.rect.adjusted(
                tag_width(self._py_loops.get(key)), 0, 0, 0)
            if chip_kind(option.text):
                option.text = ""

    @staticmethod
    def _keep_readable(option) -> None:
        """On dark cells, text that would vanish against the cell (black
        on dark grey, light on a pale fill) is drawn readable instead."""
        from . import theme
        if not theme.is_dark():
            return
        bb = option.backgroundBrush
        bg = bb.color() if bb.style() != Qt.NoBrush else theme.qc("cell")
        fg = option.palette.color(QPalette.Text)
        col = theme.readable(fg, bg)
        if col != fg:
            option.palette.setColor(QPalette.Text, col)
            option.palette.setColor(QPalette.HighlightedText, col)

    def _is_py(self, key) -> bool:
        fm = self._cell_formulas.get(key)
        return isinstance(fm, str) and fm.lstrip()[:3].upper() == "=PY"

    def paint(self, painter: QPainter,
              option: QStyleOptionViewItem,
              index: QModelIndex):
        try:
            self._paint_impl(painter, option, index)
            if getattr(self, "_controls", None):
                from .form_controls import paint as paint_controls
                paint_controls(self, painter, option, index)
        except Exception:
            # Never let an exception escape paint() — Qt calls qFatal
            # on unhandled exceptions in paint events, aborting the app.
            super().paint(painter, option, index)

    def _paint_impl(self, painter, option, index):
        key = (index.row(), index.column())

        # Python (=PY) cells get a faint blue tint + a "PY" tag.
        is_py = self._is_py(key)
        py_tint = QColor(55, 118, 171, 14) if is_py else None

        # Formula reference tints and outlines: the selection overlay.

        # Green tint for Python cells (under the text, like a fill).
        if py_tint is not None:
            painter.save()
            painter.fillRect(option.rect, py_tint)
            painter.restore()

        # Strip the built-in selection highlight completely: paint the
        # cell background ourselves, then let the base class draw only
        # the text/icon on top.  A 10 % translucent tint replaces the
        # opaque fill.  The selection border is drawn by a viewport
        # overlay (_SelectionOverlay).
        btn = self._buttons.get(key)
        if btn is not None:
            from .cell_buttons import paint_button, label_color
            paint_button(painter, option.rect, btn)
            # Hand the base class a palette whose text colour reads
            # against the face, and no selection styling to fight with.
            opt_b = QStyleOptionViewItem(option)
            opt_b.state &= ~(QStyle.State_Selected | QStyle.State_HasFocus)
            pal = QPalette(opt_b.palette)
            col = label_color(btn)
            pal.setBrush(QPalette.Text, col)
            pal.setBrush(QPalette.HighlightedText, col)
            pal.setBrush(QPalette.Highlight, QColor(0, 0, 0, 0))
            opt_b.palette = pal
            opt_b.backgroundBrush = QBrush(Qt.NoBrush)
            super().paint(painter, opt_b, index)
            cf_b = self._formats.get(key)
            if cf_b is not None:
                self._draw_borders(painter, option.rect, cf_b)
            return

        from .excel_style import paint_over, paint_under
        from .tables_ui import look_at, paint_lines, text_option
        tlook = look_at(self, key)
        selected = bool(option.state & QStyle.State_Selected)
        if not selected:
            cfill = getattr(self, "cond_engine", None) and \
                self.cond_engine.look(*key)
            if cfill and cfill.get("fill"):
                painter.fillRect(option.rect, QColor(cfill["fill"]))
            elif tlook and tlook["bg"] and \
                    index.data(Qt.BackgroundRole) is None:
                painter.fillRect(option.rect, QColor(tlook["bg"]))
        option = text_option(option, index, tlook)
        paint_under(self, painter, option, index)
        if selected:
            # 1) Fill the cell rect with the normal (unselected) bg.
            painter.save()
            from .excel_style import cond_fill
            item_bg = cond_fill(self, key) or index.data(Qt.BackgroundRole) \
                or (tlook and tlook["bg"])
            if item_bg and QColor(item_bg).isValid():
                painter.fillRect(option.rect, QColor(item_bg))
            else:
                painter.fillRect(option.rect, option.palette.base())
            # 1b) Re-apply the Python green tint over the base fill.
            if py_tint is not None:
                painter.fillRect(option.rect, py_tint)
            # 2) Excel's grey selection tint; the active cell stays clear.
            view = self.parent()
            is_current = (view is not None and hasattr(view, "currentIndex")
                          and view.currentIndex() == index)
            if not is_current:
                from .theme import selection_tint
                painter.fillRect(option.rect, selection_tint())
            painter.restore()
            # 3) Draw text/decoration without any selection styling.
            opt2 = QStyleOptionViewItem(option)
            opt2.state &= ~(QStyle.State_Selected | QStyle.State_HasFocus)
            pal = QPalette(opt2.palette)
            pal.setBrush(QPalette.Highlight, QColor(0, 0, 0, 0))
            pal.setBrush(QPalette.HighlightedText, pal.text())
            opt2.palette = pal
            opt2.backgroundBrush = QBrush(Qt.NoBrush)
            super().paint(painter, opt2, index)
        else:
            if is_py:
                # The base paint covers only the part right of the tag;
                # the cell's own fill goes under the tag too.
                bg = index.data(Qt.BackgroundRole)
                if bg is not None and QColor(bg).isValid():
                    painter.fillRect(option.rect, QColor(bg))
                    painter.fillRect(option.rect, py_tint)
            super().paint(painter, option, index)

        paint_lines(painter, option.rect, tlook)
        paint_over(self, painter, option, index)

        # ── Text overflow into empty right-hand neighbours ────────
        self._paint_overflow(painter, option, index)

        # ── Live spell-check underlines (not on Python output) ────
        if self._spell_enabled and not is_py:
            self._paint_spell(painter, option, index)

        # Draw cell format borders.
        cf = self._formats.get(key)
        if cf is not None:
            self._draw_borders(painter, option.rect, cf)

        # Draw sparkline if present.
        spark = self._sparklines.get(key)
        if spark:
            self._paint_sparkline(painter, option.rect, spark)

        # Draw note indicator (red triangle, top-right corner).
        if key in self._notes:
            painter.save()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#ff0000"))
            r = option.rect
            tri_size = 6
            triangle = QPolygon([
                QPoint(r.right() - tri_size, r.top()),
                QPoint(r.right(), r.top()),
                QPoint(r.right(), r.top() + tri_size),
            ])
            painter.drawPolygon(triangle)
            painter.restore()

        # Draw dropdown arrow indicator (small ▼, right edge).
        if key in self._dropdowns:
            painter.save()
            r = option.rect
            arrow_w = 12
            arrow_rect = QRect(r.right() - arrow_w, r.top(),
                               arrow_w, r.height())
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#666666"))
            cx = arrow_rect.center().x()
            cy = arrow_rect.center().y()
            triangle = QPolygon([
                QPoint(cx - 3, cy - 2),
                QPoint(cx + 3, cy - 2),
                QPoint(cx, cy + 2),
            ])
            painter.drawPolygon(triangle)
            painter.restore()

        # The Python "PY" tag at the LEFT of the cell (Excel), and the
        # chip for an object or error result beside it.
        if is_py:
            from .py_look import chip_kind, paint_chip, paint_py_tag, \
                tag_width
            loop = self._py_loops.get(key)
            paint_py_tag(painter, QRectF(option.rect), loop)
            text = index.data(Qt.DisplayRole)
            kind = chip_kind(text)
            if kind:
                from .py_look import chip_width
                font = index.data(Qt.FontRole) or option.font
                area = QRectF(option.rect).adjusted(
                    tag_width(loop), 0, -2, 0)
                need = chip_width(str(text), kind, font)
                if need > area.width():
                    # Like long text: run on over empty cells to the right.
                    area.setRight(area.right() + self._free_right(
                        index, need - area.width()))
                    painter.save()
                    painter.fillRect(QRectF(option.rect.right() + 1,
                                            option.rect.top(),
                                            area.right() - option.rect.right(),
                                            option.rect.height()),
                                     self._empty_cell_color())
                    painter.restore()
                paint_chip(painter, area, str(text), kind, font)

        # Formula references are outlined as whole ranges by the
        # selection overlay (excel_grid.paint_ref_ranges).

    def _paint_sparkline(self, painter: QPainter, rect, spark: dict):
        """Render a tiny chart inside the cell rect."""
        table = self.parent()
        if not isinstance(table, QTableWidget):
            return
        col = spark.get("col")
        r1 = spark.get("r1", 0)
        r2 = spark.get("r2", table.rowCount() - 1)
        if col is None:
            return

        # Collect numeric values from the source range.
        vals = []
        for r in range(r1, r2 + 1):
            it = table.item(r, col)
            if it and it.text():
                try:
                    vals.append(float(it.text()))
                except (ValueError, TypeError):
                    vals.append(0.0)
            else:
                vals.append(0.0)
        if not vals:
            return

        color = QColor(spark.get("color", "#4472c4"))
        neg_color = QColor(spark.get("neg_color", "#e74c3c"))
        spark_type = spark.get("type", "line")
        pad = 2
        area = rect.adjusted(pad, pad, -pad, -pad)
        if area.width() < 4 or area.height() < 4:
            return

        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.Antialiasing, True)

        vmin = min(vals)
        vmax = max(vals)
        if vmax == vmin:
            vmax = vmin + 1  # avoid division by zero

        n = len(vals)
        h = area.height()
        w = area.width()

        if spark_type == "bar":
            bar_w = max(1, w / n)
            zero_y = area.bottom() - h * (0 - vmin) / (vmax - vmin)
            if vmin >= 0:
                zero_y = area.bottom()
            for i, v in enumerate(vals):
                x = area.left() + i * bar_w
                frac = (v - vmin) / (vmax - vmin)
                bar_h = frac * h
                if vmin < 0:
                    # Bars grow from zero line.
                    y_top = zero_y - (v / (vmax - vmin)) * h
                    bar_h_abs = abs(v / (vmax - vmin)) * h
                    c = neg_color if v < 0 else color
                    painter.fillRect(
                        int(x), int(min(y_top, zero_y)),
                        int(bar_w - 1) or 1, int(bar_h_abs) or 1, c)
                else:
                    y_top = area.bottom() - bar_h
                    painter.fillRect(
                        int(x), int(y_top),
                        int(bar_w - 1) or 1, int(bar_h) or 1, color)

        elif spark_type == "winloss":
            bar_w = max(1, w / n)
            mid_y = area.top() + h / 2
            for i, v in enumerate(vals):
                x = area.left() + i * bar_w
                c = color if v >= 0 else neg_color
                if v >= 0:
                    painter.fillRect(
                        int(x), int(area.top()),
                        int(bar_w - 1) or 1, int(h / 2), c)
                else:
                    painter.fillRect(
                        int(x), int(mid_y),
                        int(bar_w - 1) or 1, int(h / 2), c)

        else:  # line (default)
            pen = QPen(color, 1.5)
            painter.setPen(pen)
            points = []
            for i, v in enumerate(vals):
                x = area.left() + (i / max(n - 1, 1)) * w
                frac = (v - vmin) / (vmax - vmin)
                y = area.bottom() - frac * h
                points.append((x, y))
            for i in range(len(points) - 1):
                x1, y1 = points[i]
                x2, y2 = points[i + 1]
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            # Mark min/max points.
            min_i = vals.index(min(vals))
            max_i = vals.index(max(vals))
            for idx, c in ((min_i, neg_color), (max_i, QColor("#70ad47"))):
                px, py = points[idx]
                painter.setBrush(c)
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(int(px) - 2, int(py) - 2, 4, 4)

        painter.restore()

    def _paint_spell(self, painter, option, index):
        """Underline misspelled words in the cell with a red wavy line."""
        from . import spellcheck
        text = index.data(Qt.DisplayRole)
        if not spellcheck.should_check(text) or not spellcheck.available():
            return
        # Wrapped multi-line text isn't laid out single-line here; skip
        # so underlines never land in the wrong place.
        cf = self._formats.get((index.row(), index.column()))
        if cf and (cf.wrap_text or cf.rotation):
            return
        font = index.data(Qt.FontRole) or option.font
        fm = QFontMetrics(font)
        text_rect = option.rect.adjusted(3, 0, -3, 0)
        if cf and cf.indent:
            text_rect.adjust(9 * cf.indent, 0, 0, 0)
        from .excel_style import default_alignment
        align = int(index.data(Qt.TextAlignmentRole) or
                    default_alignment(text))
        # Underline sits just below the text baseline, clamped in cell.
        if align & int(Qt.AlignBottom):
            base = text_rect.bottom() - fm.descent() - 1
        elif align & int(Qt.AlignTop):
            base = text_rect.top() + 1 + fm.ascent()
        else:
            base = text_rect.center().y() + fm.ascent() // 2
        y = min(base + 2, text_rect.bottom() - 1)
        painter.save()
        painter.setClipRect(option.rect)
        pen = QPen(QColor("#e53935"), 1.0)
        painter.setPen(pen)
        painter.setRenderHint(QPainter.Antialiasing, True)
        for _s, _e, word, x0, x1 in spellcheck.iter_word_spans(
                text, fm, text_rect.left(), text_rect.width(), align):
            if x1 <= text_rect.left() or x0 >= text_rect.right():
                continue
            if spellcheck.is_misspelled(word):
                self._draw_wavy(painter, x0, x1, y)
        painter.restore()

    @staticmethod
    def _draw_wavy(painter, x0, x1, y):
        """Draw a small red zig-zag between x0 and x1 at height y."""
        from PyQt5.QtCore import QPointF
        from PyQt5.QtGui import QPainterPath
        step = 2.0          # half-wavelength in px
        amp = 1.2           # amplitude
        path = QPainterPath()
        path.moveTo(x0, y)
        x = float(x0)
        up = True
        while x < x1:
            x_next = min(x + step, x1)
            path.lineTo(x_next, y - amp if up else y + amp)
            up = not up
            x = x_next
        painter.drawPath(path)

    def _free_right(self, index, need) -> int:
        """Up to *need* pixels of empty cells right of *index*."""
        table = self.parent()
        if not isinstance(table, QTableWidget):
            return 0
        row, col = index.row(), index.column()
        got = 0
        for nc in range(col + 1, table.columnCount()):
            item = table.item(row, nc)
            if (item and item.text()) or (row, nc) in self._cell_formulas:
                break
            got += table.columnWidth(nc)
            if got >= need:
                break
        return int(min(got, need + 2))

    def _paint_overflow(self, painter, option, index):
        """If this cell's text is wider than the column, paint the
        overflow portion across empty cells to the right."""
        table = self.parent()
        if not isinstance(table, QTableWidget):
            return
        row, col = index.row(), index.column()

        # Check if wrap-text is enabled — overflow doesn't apply.
        cf = self._formats.get((row, col))
        if cf and cf.wrap_text:
            return

        text = index.data(Qt.DisplayRole)
        if not text:
            return
        tag = 0                      # a =PY cell's text starts after its tag
        if self._is_py((row, col)):
            from .py_look import chip_kind, tag_width
            if chip_kind(text):
                return               # the chip is elided in the cell
            tag = tag_width(self._py_loops.get((row, col)))

        # Measure text width.
        font = index.data(Qt.FontRole) or option.font
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(text) + tag
        cell_w = option.rect.width() - 6  # 3px padding each side

        if text_w <= cell_w:
            return

        # Count how many empty columns to the right we can spill into.
        total_w = option.rect.width()
        max_col = table.columnCount()
        for nc in range(col + 1, max_col):
            item = table.item(row, nc)
            if item and item.text():
                break
            total_w += table.columnWidth(nc)
            if total_w >= text_w + 6:
                break

        if total_w <= option.rect.width():
            return

        # Paint overflow text with an extended rect.
        painter.save()
        overflow_rect = QRect(option.rect)
        overflow_rect.setWidth(total_w)
        overflow_rect.setLeft(overflow_rect.left() + tag)
        painter.setClipRect(overflow_rect)
        # Fill background (use cell bg or white).
        bg = index.data(Qt.BackgroundRole)
        bg_col = QBrush(bg).color() if bg else self._empty_cell_color()
        painter.fillRect(overflow_rect, bg_col)
        # Draw text.
        from . import theme
        fg = index.data(Qt.ForegroundRole)
        ink = fg.color() if fg else theme.qc("cell_text")
        painter.setPen(QPen(theme.readable(ink, bg_col)
                            if theme.is_dark() else ink))
        painter.setFont(font)
        align = int(index.data(Qt.TextAlignmentRole) or
                    (Qt.AlignLeft | Qt.AlignVCenter))
        text_rect = overflow_rect.adjusted(3, 0, -3, 0)
        painter.drawText(text_rect, align, text)
        painter.restore()

    @staticmethod
    def _empty_cell_color() -> QColor:
        from . import theme
        return theme.qc("cell")

    def _draw_borders(self, painter, rect, cf):
        """Draw cell format borders."""
        try:
            self._draw_borders_impl(painter, rect, cf)
        except Exception:
            pass  # never let a bad border spec crash the paint event

    def _draw_borders_impl(self, painter, rect, cf):
        """Draw cell format borders (implementation)."""
        painter.save()
        # Expand clip rect so thick borders aren't clipped at cell edges
        max_w = max(
            (cf.border_top.width if cf.border_top else 0),
            (cf.border_bottom.width if cf.border_bottom else 0),
            (cf.border_left.width if cf.border_left else 0),
            (cf.border_right.width if cf.border_right else 0),
        )
        margin = int(max_w / 2) + 1
        painter.setClipRect(rect.adjusted(-margin, -margin, margin, margin))
        from . import theme
        dark = theme.is_dark()
        under = QColor(cf.bg_color) if cf.bg_color else theme.qc("cell")

        def ink(spec):
            # A black border would vanish on a dark cell.
            col = QColor(spec.color)
            return theme.readable(col, under) if dark else col
        if cf.border_top:
            pen = QPen(ink(cf.border_top),
                       cf.border_top.width,
                       Qt.PenStyle(cf.border_top.style))
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            y = rect.top()
            painter.drawLine(rect.left(), y, rect.right(), y)
        if cf.border_bottom:
            pen = QPen(ink(cf.border_bottom),
                       cf.border_bottom.width,
                       Qt.PenStyle(cf.border_bottom.style))
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            y = rect.bottom()
            painter.drawLine(rect.left(), y, rect.right(), y)
        if cf.border_left:
            pen = QPen(ink(cf.border_left),
                       cf.border_left.width,
                       Qt.PenStyle(cf.border_left.style))
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            x = rect.left()
            painter.drawLine(x, rect.top(), x, rect.bottom())
        if cf.border_right:
            pen = QPen(ink(cf.border_right),
                       cf.border_right.width,
                       Qt.PenStyle(cf.border_right.style))
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            x = rect.right()
            painter.drawLine(x, rect.top(), x, rect.bottom())
        painter.restore()
