"""Excel's default look for cells, and the extra cell drawing that
CellFormatDelegate delegates here: default alignment, indent, text
orientation, and conditional-format colours / data bars.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import glob
import os
from functools import lru_cache

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QFontMetrics

# Points one indent level moves the text (Excel: about 3 characters).
INDENT_PX = 9
VERTICAL = 255          # Excel's code for stacked ("Vertical Text")


@lru_cache(maxsize=1)
def excel_font_spec() -> tuple:
    """(family, size) of Excel's default font where it can be had:
    Aptos Narrow 12 (current Excel), else Calibri 11, else Arial 10."""
    db = QFontDatabase()
    fams = set(db.families())
    if "Aptos Narrow" not in fams:
        # Excel for Mac keeps Aptos in its own bundle; load it from there
        # when Excel is installed (nothing is shipped with KherveSheet).
        for pat in ("/Applications/Microsoft Excel.app/Contents/Resources/"
                    "DFonts/Aptos-Narrow*.ttf",
                    os.path.expanduser("~/Library/Fonts/Aptos-Narrow*.ttf"),
                    "C:/Windows/Fonts/Aptos-Narrow*.ttf"):
            for f in glob.glob(pat):
                QFontDatabase.addApplicationFont(f)
        fams = set(QFontDatabase().families())
    for fam, size in (("Aptos Narrow", 12), ("Calibri", 11),
                      ("Arial", 10)):
        if fam in fams:
            return fam, size
    return QFont().defaultFamily(), 10


def excel_font() -> QFont:
    fam, size = excel_font_spec()
    return QFont(fam, size)


def excel_font_size() -> int:
    return excel_font_spec()[1]


def _looks_numeric(text: str) -> bool:
    t = text.strip().replace(",", "").replace("$", "").replace("€", "")
    t = t.replace("£", "").replace("¥", "").replace("%", "").strip()
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1]
    if not t or t == "-":
        return False
    try:
        float(t)
        return True
    except ValueError:
        pass
    # Fractions ("1 1/2") and dates ("15/03/2023") read as numbers too.
    return all(ch.isdigit() or ch in " /:-." for ch in t) and any(
        ch.isdigit() for ch in t)


def default_alignment(text: str) -> int:
    """Excel's General alignment: numbers right, text left, errors and
    TRUE/FALSE centred — all on the bottom of the cell."""
    if text.startswith("#") and text.endswith(("!", "?", "A")):
        h = Qt.AlignHCenter
    elif text in ("TRUE", "FALSE"):
        h = Qt.AlignHCenter
    elif _looks_numeric(text):
        h = Qt.AlignRight
    else:
        h = Qt.AlignLeft
    return int(h | Qt.AlignBottom)


def style_option(delegate, option, index) -> None:
    """Called from the delegate's initStyleOption: default alignment,
    indent, rotation (text drawn later) and conditional colours."""
    key = (index.row(), index.column())
    al = index.data(Qt.TextAlignmentRole)
    if not al:
        option.displayAlignment = Qt.Alignment(
            default_alignment(option.text or ""))
    cf = delegate._formats.get(key)
    indent = getattr(cf, "indent", None) if cf is not None else None
    if indent:
        h = int(option.displayAlignment) & int(Qt.AlignHorizontal_Mask)
        if h & int(Qt.AlignRight):
            option.rect.adjust(0, 0, -INDENT_PX * indent, 0)
        else:
            option.rect.adjust(INDENT_PX * indent, 0, 0, 0)
    rot = getattr(cf, "rotation", None) if cf is not None else None
    if rot:
        option.text = ""                  # paint_rotated draws it
    engine = getattr(delegate, "cond_engine", None)
    if engine is not None:
        look = engine.look(*key)
        if look:
            if look.get("fill"):
                from PyQt5.QtGui import QBrush
                option.backgroundBrush = QBrush(QColor(look["fill"]))
            if look.get("font"):
                from PyQt5.QtGui import QPalette
                option.palette.setColor(QPalette.Text, QColor(look["font"]))
            if look.get("bold"):
                option.font.setBold(True)


def cond_fill(delegate, key):
    """The conditional fill colour of a cell, or None."""
    engine = getattr(delegate, "cond_engine", None)
    if engine is None:
        return None
    look = engine.look(*key)
    return QColor(look["fill"]) if look and look.get("fill") else None


def paint_under(delegate, painter, option, index) -> None:
    """Before the base paint: conditional data bars."""
    key = (index.row(), index.column())
    engine = getattr(delegate, "cond_engine", None)
    if engine is not None:
        bar = engine.bar(*key)
        if bar is not None:
            frac, color = bar
            r = QRectF(option.rect).adjusted(1, 2, -1, -2)
            r.setWidth(max(0.0, r.width() * frac))
            from PyQt5.QtGui import QLinearGradient
            g = QLinearGradient(r.topLeft(), r.topRight())
            c = QColor(color)
            g.setColorAt(0, c)
            c2 = QColor(color)
            c2.setAlpha(40)
            g.setColorAt(1, c2)
            painter.save()
            painter.fillRect(r, g)
            painter.setPen(QColor(color))
            painter.drawRect(r.adjusted(0, 0, -0.5, -0.5))
            painter.restore()


def paint_over(delegate, painter, option, index) -> None:
    """After the base paint: rotated / vertical text, filter arrows."""
    from .auto_filter import paint_button
    paint_button(delegate, painter, option, index)
    key = (index.row(), index.column())
    cf = delegate._formats.get(key)
    rot = getattr(cf, "rotation", None) if cf is not None else None
    if rot:
        _paint_rotated(painter, option, index, int(rot))


def _paint_rotated(painter, option, index, angle: int) -> None:
    text = index.data(Qt.DisplayRole)
    if text in (None, ""):
        return
    text = str(text)
    font = index.data(Qt.FontRole) or option.font
    color = index.data(Qt.ForegroundRole)
    color = QColor(color) if color else option.palette.text().color()
    rect = QRectF(option.rect)
    painter.save()
    painter.setClipRect(option.rect)
    painter.setFont(font)
    painter.setPen(color)
    fm = QFontMetrics(font)
    if angle == VERTICAL:
        h = fm.height()
        y = rect.bottom() - h * len(text)
        for ch in text:
            painter.drawText(QRectF(rect.left(), y, rect.width(), h),
                             Qt.AlignHCenter | Qt.AlignVCenter, ch)
            y += h
    else:
        painter.translate(rect.center())
        painter.rotate(-angle)
        w = fm.horizontalAdvance(text) + 4
        painter.drawText(QRectF(-w / 2, -fm.height() / 2, w, fm.height()),
                         Qt.AlignCenter, text)
    painter.restore()
