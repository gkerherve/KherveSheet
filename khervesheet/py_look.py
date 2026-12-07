"""How Python (=PY) cells and code look.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

* A small "PY" tag at the left of a Python cell, as in Excel; the value
  sits beside it, never under it.  A looping cell's tag turns green and
  shows its period.
* A result that stays a Python object (an array, a DataFrame…) shows as
  a chip with a type icon; an error as a red chip.
* Code is coloured in a light, GitHub-like palette; cell references in
  ``ks("A1:B9")`` take the same colours as references in formulas.
"""
from __future__ import annotations

import re

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics,
                         QLinearGradient, QPainter, QPainterPath, QPen,
                         QSyntaxHighlighter, QTextCharFormat)

PY_BLUE = "#3776ab"
PY_BLUE_LIGHT = "#4b8bbe"
PY_YELLOW = "#ffd43b"

TAG_W = 20            # width of the PY tag
TAG_LOOP_W = 34       # width when it also shows the loop period
TEXT_PAD = 4          # gap between the tag and the value


def tag_width(loop_secs=None) -> int:
    return (TAG_LOOP_W if loop_secs else TAG_W) + TEXT_PAD


# ── Fonts ─────────────────────────────────────────────────────────────

_MONO = ("JetBrains Mono", "SF Mono", "Menlo", "Cascadia Code", "Consolas",
         "DejaVu Sans Mono", "Monaco")


def code_font(size: float = 11.0) -> QFont:
    """A good monospace font that exists on this machine."""
    fams = set(QFontDatabase().families())
    for name in _MONO:
        if name in fams:
            f = QFont(name)
            break
    else:
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setStyleHint(QFont.Monospace)
    f.setPointSizeF(size)
    return f


# ── The PY tag ────────────────────────────────────────────────────────

def _refresh_glyph(p, cx, cy, rad, color):
    import math
    from PyQt5.QtGui import QPolygonF
    p.save()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(color, max(1.0, rad * 0.4), Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad),
              int(100 * 16), int(-290 * 16))
    a = math.radians(100)
    ex, ey = cx + rad * math.cos(a), cy - rad * math.sin(a)
    h = rad * 0.75
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(ex + h, ey - h * 0.1),
                             QPointF(ex - h * 0.1, ey - h),
                             QPointF(ex - h * 0.2, ey + h * 0.4)]))
    p.restore()


def paint_py_tag(p: QPainter, cell: QRectF, loop_secs=None) -> None:
    """The "PY" tag at the left of a Python cell (green with the period
    while it loops)."""
    from .python_engine import fmt_loop_period
    cell = QRectF(cell)
    h = min(13.0, cell.height() - 4)
    if h < 7:
        return
    w = TAG_LOOP_W if loop_secs else TAG_W
    w = min(w, cell.width() - 4)
    r = QRectF(cell.left() + 3, cell.center().y() - h / 2, w - 3, h)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(r, 3, 3)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    if loop_secs:
        g.setColorAt(0, QColor("#2f9e5b"))
        g.setColorAt(1, QColor("#1e7a43"))
    else:
        g.setColorAt(0, QColor(PY_BLUE_LIGHT))
        g.setColorAt(1, QColor(PY_BLUE))
    p.fillPath(path, g)
    # Python's yellow as a thin band along the bottom.
    p.setClipPath(path)
    p.fillRect(QRectF(r.left(), r.bottom() - 2, r.width(), 2),
               QColor(PY_YELLOW))
    p.setClipping(False)
    f = QFont(p.font())
    f.setBold(True)
    f.setPointSizeF(max(5.5, h * 0.5))
    f.setLetterSpacing(QFont.PercentageSpacing, 104)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    text_r = r.adjusted(0, -1, 0, -1)
    if loop_secs:
        _refresh_glyph(p, r.left() + 6.5, r.center().y() - 0.5, 3.2,
                       QColor("#ffffff"))
        p.drawText(text_r.adjusted(11, 0, 0, 0), Qt.AlignCenter,
                   fmt_loop_period(loop_secs))
    else:
        p.drawText(text_r, Qt.AlignCenter, "PY")
    p.restore()


# ── Result chips (objects and errors) ─────────────────────────────────

_ICON_CACHE: dict = {}


def _type_icon(name: str, color: str):
    key = (name, color)
    if key not in _ICON_CACHE:
        try:
            from . import icons
            _ICON_CACHE[key] = icons.themed_icon(name, color=color).pixmap(
                24, 24)
        except Exception:
            _ICON_CACHE[key] = None
    return _ICON_CACHE[key]


def chip_kind(text) -> str | None:
    """"object", "error" or None for a Python cell's displayed text."""
    if not isinstance(text, str) or not text:
        return None
    if text.startswith("▮ "):
        return "object"
    if text.startswith("#PY") or text in ("#TIMEOUT", "#PYTHON!"):
        return "error"
    return None


def _object_icon(label: str) -> str:
    low = label.lower()
    if low.startswith(("dataframe", "series")):
        return "mdi.table"
    if low.startswith(("ndarray", "list", "tuple", "matrix")):
        return "mdi.code-brackets"
    if low.startswith("dict"):
        return "mdi.code-braces"
    if low.startswith(("figure", "axes")):
        return "mdi.chart-line"
    if low.startswith(("function", "builtin_function", "method", "type")):
        return "mdi.function-variant"
    return "mdi.cube-outline"


def chip_width(text: str, kind: str, font: QFont) -> float:
    """The width a chip needs to show its whole label."""
    label = text[2:] if kind == "object" else text
    return 6 + 12 + 4 + QFontMetrics(font).horizontalAdvance(label) + 8


def paint_chip(p: QPainter, area: QRectF, text: str, kind: str,
               font: QFont) -> None:
    """A rounded chip with a type icon in *area* (the value's place)."""
    if kind == "object":
        label = text[2:]
        bg, edge, fg = "#eaf2fb", "#b6cde6", "#1f4e79"
        icon = _type_icon(_object_icon(label), fg)
    else:
        label = text
        bg, edge, fg = "#fdecea", "#f0b3ad", "#b42318"
        icon = _type_icon("mdi.alert-circle-outline", fg)
    area = QRectF(area)
    h = min(16.0, area.height() - 3)
    if h < 8 or area.width() < 16:
        return
    fm = QFontMetrics(font)
    ic = h - 4
    w = min(area.width() - 1, 6 + ic + 4 + fm.horizontalAdvance(label) + 7)
    r = QRectF(area.left(), area.center().y() - h / 2, w, h)
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(QPen(QColor(edge), 1))
    p.setBrush(QColor(bg))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), h / 2, h / 2)
    x = r.left() + 6
    if icon is not None and not icon.isNull():
        p.drawPixmap(QRectF(x, r.center().y() - ic / 2, ic, ic).toRect(),
                     icon)
    x += ic + 4
    p.setFont(font)
    p.setPen(QColor(fg))
    tr = QRectF(x, r.top(), r.right() - x - 5, r.height())
    p.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft,
               fm.elidedText(label, Qt.ElideRight, int(tr.width())))
    p.restore()


# ── Syntax colours ────────────────────────────────────────────────────

_KEYWORDS = set((
    "and as assert async await break class continue def del elif else "
    "except finally for from global if import in is lambda nonlocal not or "
    "pass raise return try while with yield match case").split())
_CONSTANTS = {"None", "True", "False", "self", "cls"}
_BUILTINS = set((
    "abs all any bool dict dir enumerate filter float format getattr "
    "hasattr int isinstance len list map max min next object open print "
    "range repr reversed round set sorted str sum tuple type zip").split())
_SHEET_FNS = {"ks", "ks_set", "ks_image", "xl", "cell", "write"}
_LIBS = {"np", "plt", "pd", "scipy", "math"}

_TOKENS = re.compile(r"""
    (?P<comment>\#[^\n]*)
  | (?P<string>[rRbBfFuU]{0,2}(?:"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))
  | (?P<deco>@[A-Za-z_][\w.]*)
  | (?P<number>\b(?:0[xX][0-9a-fA-F_]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?j?)
               |\.\d+(?:[eE][+-]?\d+)?)
  | (?P<word>[A-Za-z_]\w*)
""", re.VERBOSE)
_TRIPLE = re.compile(r'[rRbBfFuU]{0,2}("""|\'\'\')')
_REF = re.compile(r"(?:[A-Za-z_][\w ]*!)?\$?[A-Za-z]{1,3}\$?\d+"
                  r"(?::\$?[A-Za-z]{1,3}\$?\d+)?")


def _fmt(color, bold=False, italic=False, bg=None):
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Bold)
    if italic:
        f.setFontItalic(True)
    if bg:
        f.setBackground(QColor(bg))
    return f


class PythonHighlighter(QSyntaxHighlighter):
    """Python colouring for the formula bar and the pop-out editor."""

    STYLES = {
        "keyword": _fmt("#cf222e", bold=True),
        "constant": _fmt("#0550ae", bold=True),
        "builtin": _fmt("#8a4600"),
        "sheet": _fmt(PY_BLUE, bold=True),
        "lib": _fmt("#116329"),
        "defname": _fmt("#8250df", bold=True),
        "call": _fmt("#6639ba"),
        "string": _fmt("#0a3069"),
        "number": _fmt("#0550ae"),
        "comment": _fmt("#6e7781", italic=True),
        "deco": _fmt("#8250df"),
        "marker": _fmt("#ffffff", bold=True, bg=PY_BLUE),
    }

    #: GitHub's dark palette, for the formula bar on the dark theme.
    DARK_STYLES = {
        "keyword": _fmt("#ff7b72", bold=True),
        "constant": _fmt("#79c0ff", bold=True),
        "builtin": _fmt("#ffa657"),
        "sheet": _fmt("#79b8ff", bold=True),
        "lib": _fmt("#7ee787"),
        "defname": _fmt("#d2a8ff", bold=True),
        "call": _fmt("#d2a8ff"),
        "string": _fmt("#a5d6ff"),
        "number": _fmt("#79c0ff"),
        "comment": _fmt("#8b949e", italic=True),
        "deco": _fmt("#d2a8ff"),
        "marker": _fmt("#ffffff", bold=True, bg=PY_BLUE),
    }

    def __init__(self, document, follow_theme: bool = False):
        """*follow_theme*: use the dark palette while the app is dark
        (the formula bar; the pop-out editor stays light)."""
        super().__init__(document)
        self._follow_theme = follow_theme

    def _styles(self):
        if self._follow_theme:
            from . import theme
            if theme.is_dark():
                return self.DARK_STYLES
        return self.STYLES

    def _ref_fmt(self, i):
        from .excel_grid import ref_color
        return _fmt(QColor(ref_color(i)).name(), bold=True)

    def highlightBlock(self, text):
        # An exception escaping here aborts the app (Qt virtual).
        try:
            self._highlight(text)
        except Exception:
            pass

    def _highlight(self, text):
        st = self._styles()
        start = 0
        # Inside a triple-quoted string carried over from the last line?
        prev = self.previousBlockState()
        if prev in (1, 2):
            q = '"""' if prev == 1 else "'''"
            end = text.find(q)
            if end < 0:
                self.setFormat(0, len(text), st["string"])
                self.setCurrentBlockState(prev)
                return
            self.setFormat(0, end + 3, st["string"])
            start = end + 3
        self.setCurrentBlockState(0)
        if self.currentBlock().blockNumber() == 0 \
                and text.strip().upper() == "=PY":
            self.setFormat(0, len(text), st["marker"])
            return
        refs = 0
        prev_word = ""
        pos = start
        while pos < len(text):
            m = _TOKENS.search(text, pos)
            if m is None:
                break
            tm = _TRIPLE.match(text, m.start()) \
                if m.lastgroup == "string" else None
            if tm:
                a, q = m.start(), tm.group(1)
                end = text.find(q, tm.end())
                if end < 0:
                    self.setFormat(a, len(text) - a, st["string"])
                    self.setCurrentBlockState(1 if q == '"""' else 2)
                    return
                self.setFormat(a, end + 3 - a, st["string"])
                pos = end + 3
                continue
            kind = m.lastgroup
            a, b = m.start(), m.end()
            if kind == "word":
                word = m.group()
                after = text[b:b + 1]
                if word in _KEYWORDS:
                    self.setFormat(a, b - a, st["keyword"])
                elif word in _CONSTANTS:
                    self.setFormat(a, b - a, st["constant"])
                elif prev_word in ("def", "class"):
                    self.setFormat(a, b - a, st["defname"])
                elif word in _SHEET_FNS and after == "(":
                    self.setFormat(a, b - a, st["sheet"])
                elif word in _LIBS:
                    self.setFormat(a, b - a, st["lib"])
                elif word in _BUILTINS and after == "(":
                    self.setFormat(a, b - a, st["builtin"])
                elif after == "(":
                    self.setFormat(a, b - a, st["call"])
                prev_word = word
            elif kind == "string":
                self.setFormat(a, b - a, st["string"])
                # ks("A1:B9"): colour the reference like a formula's.
                before = text[:a].rstrip()
                if before.endswith("(") and re.search(
                        r"\b(?:ks|ks_set|xl|cell|write)\s*\($", before):
                    body = m.group()
                    q = body.find(body[-1]) if body[-1] in "\"'" else -1
                    inner_a = a + q + 1 if q >= 0 else a
                    rm = _REF.fullmatch(text[inner_a:b - 1])
                    if rm:
                        self.setFormat(inner_a, b - 1 - inner_a,
                                       self._ref_fmt(refs))
                        refs += 1
                prev_word = ""
            else:
                self.setFormat(a, b - a, st[kind])
                prev_word = ""
            pos = max(b, pos + 1)


def py_tag_icon(height: int = 16):
    """The PY tag as an icon (the formula bar's fx button in Python
    mode)."""
    from PyQt5.QtGui import QIcon, QPixmap
    pm = QPixmap(TAG_W * 2, height * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    paint_py_tag(p, QRectF(-2, 0, TAG_W + 2, height))
    p.end()
    return QIcon(pm)


def bar_style() -> str:
    """The formula bar in a Python cell: a code look with a Python-blue
    edge, light or dark with the theme."""
    from . import theme
    if theme.is_dark():
        bg, fg, sel = "#161b22", "#e6edf3", "#264f78"
    else:
        bg, fg, sel = "#fbfcfe", "#1f2328", "#cfe3ff"
    return (f"QPlainTextEdit{{background:{bg};color:{fg};"
            "border:none;border-left:3px solid " + PY_BLUE + ";"
            f"selection-background-color:{sel};selection-color:{fg};}}")

