"""Excel's look and feel for the grid: headers, cursors, the fill handle,
coloured formula references and typing that shows in the cell and the
formula bar at once.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from functools import lru_cache

from PyQt5.QtCore import QCoreApplication, QPoint, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import (QBrush, QColor, QCursor, QFontMetrics,
                         QInputMethodEvent, QPainter, QPainterPath, QPen,
                         QPixmap, QSyntaxHighlighter, QTextCharFormat,
                         QTextFormat)
from PyQt5.QtWidgets import QHeaderView, QWidget

# Excel's reference colours, in the order it hands them out.
REF_COLORS = ["#4472c4", "#c0504d", "#7030a0", "#00b050", "#ed7d31",
              "#0070c0", "#c00000", "#7f6000"]

#: The tint over selected cells (the active cell stays white).


def ref_color(i: int) -> str:
    return REF_COLORS[i % len(REF_COLORS)]


# ── Cursors ──────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def cell_cursor() -> QCursor:
    """Excel's fat white plus with a black outline (over cells)."""
    s = 22
    pm = QPixmap(s, s)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, False)
    arm, w = 9, 3          # half-length, half-width
    c = s // 2
    path = QPainterPath()
    path.addRect(QRectF(c - w, c - arm, 2 * w + 1, 2 * arm + 1))
    path.addRect(QRectF(c - arm, c - w, 2 * arm + 1, 2 * w + 1))
    path = path.simplified()
    p.setPen(QPen(QColor("#000000"), 1))
    p.setBrush(QColor("#ffffff"))
    p.drawPath(path)
    p.end()
    return QCursor(pm, c, c)


@lru_cache(maxsize=1)
def fill_cursor() -> QCursor:
    """Excel's thin black plus (over the fill handle)."""
    s = 17
    pm = QPixmap(s, s)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    c = s // 2
    p.fillRect(c - 1, 1, 2, s - 2, QColor("#000000"))
    p.fillRect(1, c - 1, s - 2, 2, QColor("#000000"))
    p.end()
    return QCursor(pm, c, c)


# ── Fill handle and reference ranges (drawn by the selection overlay) ─
HANDLE = 7


def paint_fill_handle(p: QPainter, cell: QRect, color: QColor) -> QRect:
    """The square at the selection's bottom-right corner, white-edged."""
    h = HANDLE
    r = QRect(cell.right() - h // 2, cell.bottom() - h // 2, h, h)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ffffff"))
    p.drawRect(r.adjusted(-1, -1, 1, 1))
    p.setBrush(color)
    p.drawRect(r)
    p.restore()
    return r


def paint_ref_ranges(p: QPainter, sheet) -> None:
    """Outline each reference of the formula being typed in its colour,
    with Excel's tint and the small squares at the corners."""
    tokens = getattr(sheet, "_ref_tokens", None) or []
    if not getattr(sheet, "_ref_highlight_active", False) or not tokens:
        return
    t = sheet.table
    p.save()
    p.setRenderHint(QPainter.Antialiasing, False)
    for i, tok in enumerate(tokens):
        x1 = t.columnViewportPosition(tok["c1"])
        y1 = t.rowViewportPosition(tok["r1"])
        if x1 < 0 and y1 < 0:
            continue
        x2 = t.columnViewportPosition(tok["c2"]) + t.columnWidth(tok["c2"])
        y2 = t.rowViewportPosition(tok["r2"]) + t.rowHeight(tok["r2"])
        rect = QRect(x1, y1, x2 - x1 - 1, y2 - y1 - 1)
        col = QColor(tok.get("color") or ref_color(i))
        fill = QColor(col)
        fill.setAlpha(28)
        p.fillRect(rect, fill)
        p.setPen(QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(rect.adjusted(1, 1, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        for cx, cy in ((rect.left(), rect.top()), (rect.right(), rect.top()),
                       (rect.left(), rect.bottom()),
                       (rect.right(), rect.bottom())):
            p.drawRect(cx - 2, cy - 2, 5, 5)
    p.restore()


# ── Headers ──────────────────────────────────────────────────────────
class ExcelHeaderView(QHeaderView):
    """Row / column headers drawn the way Excel draws them: the headers
    of the selection turn grey with green text and a green edge next to
    the grid, and a fully selected row or column a shade darker."""

    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setHighlightSections(True)
        self.setDefaultAlignment(Qt.AlignCenter)

    def _state(self, logical: int) -> int:
        """0 = not selected, 1 = part of the selection, 2 = all of it."""
        view = self.parent()
        sm = view.selectionModel() if view is not None else None
        if sm is None:
            return 0
        horiz = self.orientation() == Qt.Horizontal
        root = view.rootIndex()
        if horiz:
            if sm.isColumnSelected(logical, root):
                return 2
            if sm.columnIntersectsSelection(logical, root):
                return 1
            cur = view.currentIndex()
            return 1 if cur.isValid() and cur.column() == logical else 0
        if sm.isRowSelected(logical, root):
            return 2
        if sm.rowIntersectsSelection(logical, root):
            return 1
        cur = view.currentIndex()
        return 1 if cur.isValid() and cur.row() == logical else 0

    def paintSection(self, painter, rect, logical):
        state = self._state(logical)
        if state == 0:
            super().paintSection(painter, rect, logical)
            return
        pal = self.palette()
        dark = pal.window().color().lightness() < 128
        accent = pal.highlight().color()
        if dark:
            bg = QColor("#4a4a4a" if state == 2 else "#3d3d3d")
            fg = accent.lighter(150)
        else:
            bg = QColor("#d2d2d2" if state == 2 else "#e1e1e1")
            fg = accent
        painter.save()
        painter.fillRect(rect, bg)
        painter.setPen(QPen(QColor("#9b9b9b" if not dark else "#5a5a5a"), 1))
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        # The green edge next to the grid.
        if self.orientation() == Qt.Horizontal:
            painter.fillRect(QRect(rect.left(), rect.bottom() - 1,
                                   rect.width(), 2), accent)
        else:
            painter.fillRect(QRect(rect.right() - 1, rect.top(), 2,
                                   rect.height()), accent)
        model = self.model()
        text = ""
        if model is not None:
            text = str(model.headerData(logical, self.orientation(),
                                        Qt.DisplayRole) or "")
        font = self.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(rect, Qt.AlignCenter, text)
        painter.restore()


# ── Formula text colouring ───────────────────────────────────────────
def token_spans(sheet, text: str):
    """[(start, length, QColor)] for each cell reference in *text*."""
    if not text.startswith("="):
        return []
    try:
        toks = sheet._parse_ref_tokens(text)
    except Exception:
        return []
    return [(t["span"][0], t["span"][1] - t["span"][0], QColor(ref_color(i)))
            for i, t in enumerate(toks)]


def color_line_edit(editor, spans) -> None:
    """Colour parts of a QLineEdit's text (Qt has no API for it; an input
    method event carrying text formats is the usual way)."""
    if getattr(editor, "_ks_coloring", False):
        return
    editor._ks_coloring = True
    try:
        pos = editor.cursorPosition()
        attrs = []
        for start, length, color in spans:
            fmt = QTextCharFormat()
            fmt.setForeground(QBrush(color))
            # PyQt must be handed the base QTextFormat, or Qt's
            # qvariant_cast drops it and nothing is coloured.
            attrs.append(QInputMethodEvent.Attribute(
                QInputMethodEvent.TextFormat, start - pos, length,
                QTextFormat(fmt)))
        QCoreApplication.sendEvent(editor, QInputMethodEvent("", attrs))
    except RuntimeError:
        pass
    finally:
        try:
            editor._ks_coloring = False
        except RuntimeError:
            pass


class FormulaRefHighlighter(QSyntaxHighlighter):
    """Colours the references of a formula in the formula bar."""

    def __init__(self, sheet, document):
        super().__init__(document)
        self._sheet = sheet

    def highlightBlock(self, text):
        bar = getattr(self._sheet, "_formula_bar", None)
        if bar is not None and getattr(bar, "_python_mode", False):
            return
        if self.currentBlock().blockNumber() != 0:
            return
        for start, length, color in token_spans(self._sheet, text):
            fmt = QTextCharFormat()
            fmt.setForeground(QBrush(color))
            self.setFormat(start, length, fmt)


# ── The cell shows what the formula bar is editing ───────────────────
class CellEditMirror(QWidget):
    """While the formula bar is being edited, the cell shows the same
    text (references coloured, with a caret), as in Excel."""

    def __init__(self, sheet):
        super().__init__(sheet.table.viewport())
        self._sheet = sheet
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._cell = None
        self._text = ""
        self._caret = 0
        self._blink = True
        self._timer = QTimer(self)
        self._timer.setInterval(530)
        self._timer.timeout.connect(self._toggle)
        self.hide()

    def _toggle(self):
        self._blink = not self._blink
        self.update()

    def sync(self):
        """Show or hide, following the formula bar."""
        s = self._sheet
        bar = s._formula_bar
        try:
            editing = bar.hasFocus() or s._formula_entry_cell is not None
        except RuntimeError:
            return
        if (not editing or getattr(bar, "_python_mode", False)
                or s._find_inline_editor() is not None):
            self.stop()
            return
        cell = s._formula_entry_cell
        if cell is None:
            r, c = s.table.currentRow(), s.table.currentColumn()
            if r < 0 or c < 0:
                self.stop()
                return
            cell = (r, c)
        text = bar.text()
        stored = s._cell_formulas.get(cell)
        if stored is None:
            it = s.table.item(*cell)
            stored = it.text() if it is not None else ""
        if text == stored and s._formula_entry_cell is None:
            self.stop()
            return
        self.show_text(cell, text.split("\n", 1)[0],
                       min(bar.cursorPosition(), len(text)))

    def show_text(self, cell, text, caret):
        t = self._sheet.table
        rect = t.visualRect(t.model().index(*cell))
        if rect.isNull():
            self.stop()
            return
        self._cell, self._text, self._caret = cell, text, caret
        fm = QFontMetrics(t.font())
        want = fm.horizontalAdvance(text) + 10
        width = max(rect.width(), min(want, t.viewport().width() - rect.x()))
        self.setGeometry(rect.x(), rect.y(), width, rect.height())
        self._blink = True
        if not self._timer.isActive():
            self._timer.start()
        self.show()
        self.raise_()
        self.update()

    def stop(self):
        self._timer.stop()
        self._cell = None
        if self.isVisible():
            self.hide()

    def paintEvent(self, _event):
        p = QPainter(self)
        r = self.rect()
        from . import theme
        p.fillRect(r, theme.qc("cell"))
        ink = theme.qc("cell_text")
        accent = self.palette().highlight().color()
        p.setPen(QPen(accent, 2))
        p.drawRect(r.adjusted(1, 1, -1, -1))
        t = self._sheet.table
        p.setFont(t.font())
        fm = QFontMetrics(t.font())
        x0 = 4
        base = (r.height() + fm.ascent() - fm.descent()) // 2
        spans = token_spans(self._sheet, self._text)
        colors = {}
        for start, length, color in spans:
            for k in range(start, start + length):
                colors[k] = color
        x = x0
        i = 0
        text = self._text
        while i < len(text):
            color = colors.get(i)
            j = i + 1
            while j < len(text) and colors.get(j) == color:
                j += 1
            chunk = text[i:j]
            p.setPen(color if color is not None else ink)
            p.drawText(QPoint(x, base), chunk)
            x += fm.horizontalAdvance(chunk)
            i = j
        if self._blink:
            cx = x0 + fm.horizontalAdvance(text[:self._caret])
            p.setPen(QPen(ink, 1))
            p.drawLine(cx, 3, cx, r.height() - 4)
        p.end()


def grow_editor(sheet, editor) -> None:
    """Widen the in-cell editor to the right as its text outgrows the
    cell, as Excel does."""
    t = sheet.table
    idx = t.currentIndex()
    if not idx.isValid():
        return
    rect = t.visualRect(idx)
    fm = QFontMetrics(editor.font())
    want = fm.horizontalAdvance(editor.text()) + 12
    width = max(rect.width(), min(want, t.viewport().width() - rect.x()))
    if width != editor.width():
        editor.resize(width, editor.height())


def style_cell_editor(editor) -> None:
    """Excel's in-cell editor: the cell's colours, no frame of its own
    (the selection border frames it), the cell's font."""
    from . import theme
    editor.setFrame(False)
    editor.setStyleSheet(
        f"QLineEdit {{ background: {theme.c('cell')};"
        f" color: {theme.c('cell_text')};"
        " border: none; padding: 0 2px;"
        f" selection-background-color: {theme.c('edit_sel')};"
        f" selection-color: {theme.c('cell_text')}; }}")


def paint_spill_range(p, sheet) -> None:
    """Excel's blue border around a Python result spilled over several
    cells, while the active cell is inside it."""
    from PyQt5.QtGui import QPen
    t = sheet.table
    r, c = t.currentRow(), t.currentColumn()
    for (ar, ac), cells in (getattr(sheet, "_py_spills", None) or {}).items():
        if not cells or r < ar or c < ac:
            continue
        r2 = max(rr for rr, _ in cells)
        c2 = max(max(cc for _, cc in cells), ac)
        r2 = max(r2, ar)
        if not (r <= r2 and c <= c2):
            continue
        m = t.model()
        rect = t.visualRect(m.index(ar, ac)).united(
            t.visualRect(m.index(r2, c2)))
        if rect.isNull():
            return
        p.save()
        p.setPen(QPen(QColor("#4472C4"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(rect.adjusted(0, 0, -1, -1))
        p.restore()
        return
