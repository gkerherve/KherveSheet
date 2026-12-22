"""The Qt widgets a UserForm's controls are drawn with.

A :class:`Face` ties one control (core.vba.forms_controls) to its widget:
it draws the control's properties, and calls the control's ``user_…``
methods through ``view.act`` when the user does something.  Sizes on a
form are points at 96 dots per inch, as in Excel: 3 points are 4 pixels.

A form keeps Excel's light colours whatever the theme of the window: its
author chose colours to go with them.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from PyQt5.QtCore import QRect, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                             QFrame, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QPlainTextEdit, QPushButton,
                             QRadioButton, QScrollArea, QScrollBar,
                             QTabWidget, QToolButton, QTreeWidget,
                             QTreeWidgetItem, QWidget)

from .core.vba.forms_controls import _width
from .core.vba.values import NOTHING, NULL, to_str

SCALE = 4 / 3               # points → pixels
#: Windows' system colours, by index (&H80000005 is number 5)
_SYSTEM = ("#c8c8c8", "#008080", "#99b4d1", "#bfcddb", "#f0f0f0", "#ffffff",
           "#646464", "#000000", "#000000", "#000000", "#b4b4b4", "#f4f7fc",
           "#ababab", "#0078d7", "#ffffff", "#f0f0f0", "#a0a0a0", "#6d6d6d",
           "#000000", "#434e54", "#ffffff", "#696969", "#e3e3e3", "#000000",
           "#ffffe1")
_FONTS = {"ms sans serif": "Tahoma", "ms shell dlg": "Tahoma",
          "ms shell dlg 2": "Tahoma", "": "Tahoma"}
_CURSORS = {1: Qt.ArrowCursor, 2: Qt.CrossCursor, 3: Qt.IBeamCursor,
            6: Qt.SizeBDiagCursor, 7: Qt.SizeVerCursor,
            8: Qt.SizeFDiagCursor, 9: Qt.SizeHorCursor,
            10: Qt.UpArrowCursor, 11: Qt.WaitCursor,
            12: Qt.ForbiddenCursor, 13: Qt.BusyCursor,
            14: Qt.WhatsThisCursor, 15: Qt.SizeAllCursor}


def px(points) -> int:
    return int(round(float(points) * SCALE))


def colour(ole) -> str:
    """An OLE_COLOR (blue-green-red, or a system colour) as #rrggbb."""
    n = int(ole) & 0xFFFFFFFF
    if n & 0x80000000:
        i = n & 0xFF
        return _SYSTEM[i] if i < len(_SYSTEM) else "#f0f0f0"
    return f"#{n & 0xFF:02x}{n >> 8 & 0xFF:02x}{n >> 16 & 0xFF:02x}"


def qfont(font: dict) -> QFont:
    name = str(font.get("name", ""))
    f = QFont(_FONTS.get(name.lower(), name))
    f.setPixelSize(max(int(round(float(font.get("size", 8.25)) * SCALE)), 1))
    f.setBold(bool(font.get("bold")))
    f.setItalic(bool(font.get("italic")))
    f.setUnderline(bool(font.get("underline")))
    f.setStrikeOut(bool(font.get("strikethrough")))
    return f


def pixmap(picture):
    """The QPixmap of a Picture property, or None (none, or a format Qt
    does not read, such as WMF)."""
    data = getattr(picture, "data", picture)
    if picture is NOTHING or not isinstance(data, (bytes, bytearray)) or \
            not data:
        return None
    pm = QPixmap()
    return pm if pm.loadFromData(bytes(data)) else None


def border(control) -> str:
    """The CSS border of BorderStyle and SpecialEffect."""
    if control.prop("borderstyle") == 1:
        return f"1px solid {colour(control.prop('bordercolor'))}"
    return {1: "2px outset #d0d0d0", 2: "1px solid #7a7a7a",
            3: "2px groove #d8d8d8", 6: "2px ridge #d8d8d8"}.get(
        control.prop("specialeffect"), "none")


def with_mnemonic(text, key) -> str:
    """*text* for a Qt button: its accelerator underlined, a real & kept."""
    i = text.lower().find(key.lower()) if key else -1
    if i < 0:
        return text.replace("&", "&&")
    return text[:i].replace("&", "&&") + "&" + text[i:i + 1] + \
        text[i + 1:].replace("&", "&&")


def wrapped(text, font, width) -> str:
    """*text* broken into lines *width* pixels wide."""
    fm, out = QFontMetrics(font), []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cur = ""
        for word in line.split(" "):
            more = f"{cur} {word}" if cur else word
            if cur and fm.horizontalAdvance(more) > width:
                out.append(cur)
                cur = word
            else:
                cur = more
        out.append(cur)
    return "\n".join(out)


class Canvas(QScrollArea):
    """The inside of a form, a Frame or a Page: controls sit on ``body``,
    which scrolls when the container has scroll bars."""

    def __init__(self, box, parent=None):
        super().__init__(parent)
        self.box = box
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.NoFocus)
        self.body = _Body(self)
        self.setWidget(self.body)
        self.style_()

    def style_(self):
        box = self.box
        on = box.prop("scrollbars")
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if on & 1 else Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if on & 2 else Qt.ScrollBarAlwaysOff)
        self.body.back = QColor(colour(box.prop("backcolor")))
        self.body.picture = pixmap(box.prop("picture"))
        self.setStyleSheet("QScrollArea{background:transparent;"
                           "border:none}")
        self.fit()
        self.body.update()

    def fit(self):
        size = self.maximumViewportSize()
        self.body.resize(
            max(size.width(), px(self.box.prop("scrollwidth"))
                if self.box.prop("scrollbars") & 1 else 0),
            max(size.height(), px(self.box.prop("scrollheight"))
                if self.box.prop("scrollbars") & 2 else 0))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class _Body(QWidget):
    back = QColor("#f0f0f0")
    picture = None

    def __init__(self, canvas):
        super().__init__()
        self.box = canvas.box

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), self.back)
        if self.picture is not None:
            paint_picture(p, self.rect(), self.picture, self.box)


def paint_picture(p, rect, pm, c):
    """A picture as PictureSizeMode, PictureAlignment and PictureTiling
    say."""
    mode = c.prop("picturesizemode")
    # a stored picture's pixels are 96 to the inch, as the form's are
    size = pm.size()
    if mode == 1:
        size = rect.size()
    elif mode == 3:
        size = size.scaled(rect.size(), Qt.KeepAspectRatio)
    if c.prop("picturetiling") and mode == 0:
        p.drawTiledPixmap(rect, pm)
        return
    a = c.prop("picturealignment")
    dx, dy = rect.width() - size.width(), rect.height() - size.height()
    x = {0: 0, 3: 0, 2: dx // 2}.get(a, dx)
    y = {0: 0, 1: 0, 2: dy // 2}.get(a, dy)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setClipRect(rect)
    p.drawPixmap(QRect(rect.x() + x, rect.y() + y, size.width(),
                       size.height()), pm)


# ── one control, one widget ──────────────────────────────────────────
class Face:
    """The base: geometry, colours, font, tooltip.  ``w`` is the widget,
    ``focus`` the part of it that takes the keyboard."""

    def __init__(self, view, control, parent):
        self.view, self.c = view, control
        self.quiet = False          # we are changing the widget ourselves
        self.w = self.make(parent)
        self.focus = getattr(self, "focus", self.w)
        self.focus.setFocusPolicy(
            Qt.NoFocus if not control.takes_focus else
            Qt.TabFocus if control.prop("takefocusonclick") is False
            else Qt.StrongFocus)
        view.watch(self)
        self.place()
        self.draw()

    def make(self, parent) -> QWidget:
        return QWidget(parent)

    def act(self, event, fn):
        """Run what the user did, then show what became of it."""
        self.view.act(self.c, event, fn)
        if self.view.faces.get(self.c) is self:
            self.quietly(self.value)

    def quietly(self, fn, *args):
        was, self.quiet = self.quiet, True
        try:
            fn(*args)
        finally:
            self.quiet = was

    def place(self):
        c = self.c
        x, y = px(c.prop("left")), px(c.prop("top"))
        self.w.setGeometry(x, y, max(px(c.prop("left") + c.prop("width"))
                                     - x, 0),
                           max(px(c.prop("top") + c.prop("height")) - y, 0))

    def draw(self):
        c = self.c
        self.w.setFont(qfont(c.font))
        if self.focus is not self.w:
            self.focus.setFont(self.w.font())
        self.w.setStyleSheet(self.css())
        self.w.setToolTip(to_str(c.prop("controltiptext")))
        self.w.setEnabled(bool(c.prop("enabled")))
        self.w.setVisible(bool(c.prop("visible")))
        cur = _CURSORS.get(c.prop("mousepointer"))
        self.w.unsetCursor() if cur is None else self.w.setCursor(cur)
        self.quietly(self.value)

    def back(self) -> str:
        return "transparent" if self.c.prop("backstyle") == 0 else \
            colour(self.c.prop("backcolor"))

    def fore(self) -> str:
        return colour(self.c.prop("forecolor"))

    def css(self) -> str:
        return ""

    def value(self):
        """Show the control's value."""

    def changed(self, name):
        if name in ("left", "top", "width", "height"):
            self.place()
        elif name in ("value", "selstart"):
            self.quietly(self.value)
        elif name == "zorder":
            self.w.raise_()
        elif name == "zorderback":
            self.w.lower()
        else:
            self.draw()

    def selection(self):
        return None

    def select_all(self):
        """The keyboard came in: EnterFieldBehavior."""


class LabelFace(Face):
    def make(self, parent):
        w = QLabel(parent)
        w.setTextFormat(Qt.PlainText)
        w.setMouseTracking(True)
        return w

    def css(self):
        return (f"QLabel{{background:{self.back()};color:{self.fore()};"
                f"border:{border(self.c)};padding:0px}}"
                f"QLabel:disabled{{color:#a0a0a0}}")

    def value(self):
        c = self.c
        across = {2: Qt.AlignHCenter, 3: Qt.AlignRight}.get(
            c.prop("textalign"), Qt.AlignLeft)
        pm = pixmap(c.prop("picture"))
        if pm is not None:
            self.w.setPixmap(pm)
            self.w.setAlignment(Qt.AlignCenter)
            return
        self.w.setWordWrap(bool(c.prop("wordwrap")))
        self.w.setAlignment(across | Qt.AlignTop)
        self.w.setText(to_str(c.prop("caption")))


class _Picture(QWidget):
    pm = None

    def __init__(self, c, parent):
        super().__init__(parent)
        self.c = c
        self.setMouseTracking(True)

    def paintEvent(self, _e):
        c, p = self.c, QPainter(self)
        if c.prop("backstyle") != 0:
            p.fillRect(self.rect(), QColor(colour(c.prop("backcolor"))))
        if self.pm is not None:
            paint_picture(p, self.rect(), self.pm, c)
        if c.prop("borderstyle") == 1:
            p.setPen(QColor(colour(c.prop("bordercolor"))))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))


class ImageFace(Face):
    def make(self, parent):
        return _Picture(self.c, parent)

    def value(self):
        self.w.pm = pixmap(self.c.prop("picture"))
        self.w.update()


# ── buttons ──────────────────────────────────────────────────────────
class ButtonFace(Face):
    def make(self, parent):
        w = QPushButton(parent)
        w.setAutoDefault(False)
        w.clicked.connect(self._clicked)
        return w

    def _clicked(self, *_):
        if self.view.refused is self.c:     # Exit kept the focus away
            self.view.refused = None
            self.quietly(self.value)
            return
        self.act("Click", self.c.user_click)

    def css(self):
        c = self.c
        plain = c.prop("backcolor") == -2147483633
        back = "#e1e1e1" if plain else self.back()
        edge = "#0078d7" if c.prop("default") else "#adadad"
        hover = "background:#e5f1fb;" if plain else ""
        down = "background:#cce4f7;" if plain else ""
        return (f"QPushButton{{background:{back};color:{self.fore()};"
                f"border:1px solid {edge};border-radius:2px;padding:0px;"
                f"min-width:0px;min-height:0px}}"
                f"QPushButton:hover{{{hover}border-color:#0078d7}}"
                f"QPushButton:focus{{border:1px solid #005499}}"
                f"QPushButton:pressed,QPushButton:checked"
                f"{{{down}border:1px solid #005499}}"
                f"QPushButton:disabled{{color:#a0a0a0}}")

    def caption(self, room):
        c = self.c
        text = to_str(c.prop("caption"))
        if c.prop("wordwrap"):
            text = wrapped(text, self.w.font(), self.w.width() - room)
        self.w.setText(with_mnemonic(text, c.prop("accelerator")))

    def value(self):
        self.caption(6)
        pm = pixmap(self.c.prop("picture"))
        self.w.setIcon(QIcon() if pm is None else QIcon(pm))
        if pm is not None:
            self.w.setIconSize(pm.size())

    def place(self):
        super().place()
        self.quietly(self.value)


class ToggleFace(ButtonFace):
    def make(self, parent):
        w = super().make(parent)
        w.setCheckable(True)
        return w

    def value(self):
        super().value()
        self.w.setChecked(self.c.value is True)


class CheckFace(ButtonFace):
    CLASS = QCheckBox

    def make(self, parent):
        w = self.CLASS(parent)
        w.setAutoExclusive(False)       # the control keeps its group
        w.clicked.connect(self._clicked)
        return w

    def css(self):
        name = self.CLASS.__name__
        return (f"{name}{{background:{self.back()};color:{self.fore()};"
                f"spacing:3px;padding:0px}}"
                f"{name}:disabled{{color:#a0a0a0}}")

    def value(self):
        self.caption(22)
        v = self.c.value
        self.w.setLayoutDirection(Qt.RightToLeft if self.c.prop("alignment")
                                  == 0 else Qt.LeftToRight)
        if self.CLASS is QCheckBox:
            self.w.setTristate(v is NULL)
            self.w.setCheckState(Qt.PartiallyChecked if v is NULL else
                                 Qt.Checked if v else Qt.Unchecked)
        else:
            self.w.setChecked(v is True)


class OptionFace(CheckFace):
    CLASS = QRadioButton


# ── text ─────────────────────────────────────────────────────────────
def _box_css(face, name):
    return (f"{name}{{background:{face.back()};color:{face.fore()};"
            f"border:{border(face.c)};border-radius:0px;padding:0px 1px;"
            f"min-height:0px;min-width:0px;"
            f"selection-background-color:#0078d7;selection-color:white}}"
            f"{name}:disabled{{color:#a0a0a0}}")


_ALIGN = {2: Qt.AlignHCenter, 3: Qt.AlignRight}


class TextFace(Face):
    """One line of text, or several (MultiLine)."""

    def make(self, parent):
        self.multi = bool(self.c.prop("multiline"))
        if self.multi:
            w = QPlainTextEdit(parent)
            w.setTabChangesFocus(False)
            w.document().setDocumentMargin(1)
            w.textChanged.connect(self._typed)
        else:
            w = QLineEdit(parent)
            w.textEdited.connect(self._typed)
        w.setContextMenuPolicy(Qt.NoContextMenu)
        return w

    def css(self):
        return _box_css(self, type(self.w).__name__)

    def _text(self):
        return self.w.toPlainText().replace("\n", "\r\n") if self.multi \
            else self.w.text()

    def _typed(self, *_):
        if not self.quiet:
            self.act("Change", lambda: self.c.user_text(self._text()))

    def draw(self):
        c = self.c
        if bool(c.prop("multiline")) != self.multi:
            self.view.remake(c)
            return
        limit = c.prop("maxlength")
        self.w.setReadOnly(bool(c.prop("locked")))
        if self.multi:
            bars = c.prop("scrollbars")
            on, off = Qt.ScrollBarAsNeeded, Qt.ScrollBarAlwaysOff
            self.w.setVerticalScrollBarPolicy(on if bars & 2 else off)
            self.w.setHorizontalScrollBarPolicy(on if bars & 1 else off)
            self.w.setLineWrapMode(QPlainTextEdit.WidgetWidth if
                                   c.prop("wordwrap") else
                                   QPlainTextEdit.NoWrap)
        else:
            self.w.setMaxLength(limit if limit > 0 else 32767)
            self.w.setEchoMode(QLineEdit.Password if c.prop("passwordchar")
                               else QLineEdit.Normal)
            self.w.setAlignment(_ALIGN.get(c.prop("textalign"),
                                           Qt.AlignLeft) | Qt.AlignVCenter)
        super().draw()

    def value(self):
        text = to_str(self.c.p_text())
        if text != self._text():
            if self.multi:
                self.w.setPlainText(text.replace("\r\n", "\n"))
            else:
                self.w.setText(text)

    def changed(self, name):
        super().changed(name)
        if name == "selstart":
            c = self.c
            self.select(c.props.get("selstart", 0),
                        c.props.get("sellength", 0))

    def select(self, start, length):
        if not self.multi:
            self.w.setSelection(start, length)
            if not length:
                self.w.setCursorPosition(start)
            return
        text = to_str(self.c.p_text())
        a = start - text.count("\r\n", 0, start)
        end = start + length
        b = end - text.count("\r\n", 0, end)
        cur = self.w.textCursor()
        cur.setPosition(a)
        cur.setPosition(b, cur.KeepAnchor)
        self.w.setTextCursor(cur)

    def selection(self):
        if not self.multi:
            return _line_selection(self.w)
        cur, text = self.w.textCursor(), self.w.toPlainText()
        a, b = cur.selectionStart(), cur.selectionEnd()
        a, b = a + text.count("\n", 0, a), b + text.count("\n", 0, b)
        return a, b - a

    def insert(self, text):
        if self.multi:
            self.w.insertPlainText(text)
        else:
            self.w.insert(text)         # no textEdited from code
            self._typed()

    def select_all(self):
        if not self.multi and self.c.prop("enterfieldbehavior") == 0:
            self.w.selectAll()


def _line_selection(edit):
    if edit.hasSelectedText():
        return edit.selectionStart(), len(edit.selectedText())
    return edit.cursorPosition(), 0


class RefEditFace(TextFace):
    """A box for a range, with the button that picks it on the grid."""

    def make(self, parent):
        self.multi = False
        box = QWidget(parent)
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.edit = self.focus = QLineEdit(box)
        self.edit.textEdited.connect(self._typed)
        pick = QToolButton(box)
        pick.setText("…")
        pick.setFocusPolicy(Qt.NoFocus)
        pick.setToolTip("Select the range on the sheet")
        pick.clicked.connect(lambda: self.view.pick_range(self))
        pick.setFixedWidth(18)
        lay.addWidget(self.edit, 1)
        lay.addWidget(pick)
        return box

    def css(self):
        return _box_css(self, "QLineEdit")

    def draw(self):
        self.edit.setReadOnly(bool(self.c.prop("locked")))
        Face.draw(self)

    def _text(self):
        return self.edit.text()

    def value(self):
        if to_str(self.c.p_text()) != self.edit.text():
            self.edit.setText(to_str(self.c.p_text()))

    def select(self, start, length):
        self.edit.setSelection(start, length)

    def selection(self):
        return _line_selection(self.edit)

    def insert(self, text):
        self.edit.insert(text)
        self._typed()

    def select_all(self):
        self.edit.selectAll()


# ── lists ────────────────────────────────────────────────────────────
def _fill_tree(tree, c, checks=False):
    """The rows of a list control in *tree*, a column for each of its
    own, as wide as ColumnWidths says."""
    n = c.columns()
    tree.clear()
    tree.setColumnCount(n)
    heads = bool(c.prop("columnheads"))
    tree.setHeaderHidden(not heads)
    if heads:
        tree.setHeaderLabels((c.titles + [""] * n)[:n])
    align = _ALIGN.get(c.prop("textalign"), Qt.AlignLeft) | Qt.AlignVCenter
    items = []
    for r in range(len(c.rows)):
        it = QTreeWidgetItem([c.display(r, k) for k in range(n)])
        for k in range(n):
            it.setTextAlignment(k, int(align))
        if checks:
            it.setCheckState(0, Qt.Unchecked)
        items.append(it)
    tree.addTopLevelItems(items)
    widths = to_str(c.prop("columnwidths")).replace(",", ".").split(";")
    given = [_width(w) for w in widths] + [None] * n
    head = tree.header()
    head.setMinimumSectionSize(0)
    head.setStretchLastSection(given[n - 1] is None)
    head.setSectionResizeMode(QHeaderView.Interactive)
    left = [k for k in range(n) if given[k] is None]
    room = tree.viewport().width() - sum(px(w) for w in given[:n] if w)
    each = max(room // len(left) if left else 0, px(72) if n > 1 else 20)
    for k in range(n):
        w = given[k]
        tree.setColumnHidden(k, w == 0)
        if w != 0:
            tree.setColumnWidth(k, each if w is None else px(w))


def _tree(parent=None):
    t = QTreeWidget(parent)
    t.setRootIsDecorated(False)
    t.setIndentation(0)
    t.setUniformRowHeights(True)
    t.setItemsExpandable(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAllColumnsShowFocus(True)
    return t


_TREE_ITEMS = ("QTreeWidget::item{padding:0px;border:none}"
               "QTreeWidget::item:selected{background:#0078d7;color:white}"
               "QHeaderView::section{background:#f0f0f0;color:black;"
               "border:none;border-right:1px solid #c0c0c0;"
               "border-bottom:1px solid #c0c0c0;padding:1px 2px}")


class ListFace(Face):
    def make(self, parent):
        w = _tree(parent)
        w.itemSelectionChanged.connect(self._picked)
        self.stale = False
        self.rows()
        self.w = w
        self.fill()
        return w

    def rows(self):
        """The list changed: drawn again once, however many AddItems."""
        self.stale = True
        self.view.later(self)

    def fill(self):
        self.stale = False
        w = self.w
        w.setSelectionMode({1: QAbstractItemView.MultiSelection,
                            2: QAbstractItemView.ExtendedSelection}.get(
            self.c.prop("multiselect"), QAbstractItemView.SingleSelection))
        top = w.verticalScrollBar().value()
        self.quietly(_fill_tree, w, self.c, self.c.prop("liststyle") == 1)
        self.quietly(self.value)
        w.verticalScrollBar().setValue(top)

    def css(self):
        return _box_css(self, "QTreeWidget") + _TREE_ITEMS

    def changed(self, name):
        if name == "list" or name in ("columncount", "columnwidths",
                                      "columnheads", "liststyle",
                                      "textalign", "multiselect"):
            self.rows()
        elif name == "topindex":
            it = self.w.topLevelItem(self.c.prop("topindex"))
            if it is not None:
                self.w.scrollToItem(it, QAbstractItemView.PositionAtTop)
        else:
            super().changed(name)

    def value(self):
        if self.stale:
            return                      # with the rows
        c, w = self.c, self.w
        on = c.picked if c.multi() else {c.index}
        for r in range(w.topLevelItemCount()):
            it = w.topLevelItem(r)
            if it.isSelected() != (r in on):
                it.setSelected(r in on)
            if c.prop("liststyle") == 1:
                it.setCheckState(0, Qt.Checked if r in on else Qt.Unchecked)
        if not c.multi() and c.index >= 0:
            w.setCurrentItem(w.topLevelItem(c.index))

    def _picked(self):
        if self.quiet or self.stale:
            return
        w = self.w
        rows = [w.indexOfTopLevelItem(i) for i in w.selectedItems()]
        if self.c.multi():
            self.act("Change", lambda: self.c.user_select(rows))
        elif rows:
            self.act("Click", lambda: self.c.user_pick(rows[0]))


class _Combo(QComboBox):
    face = None

    def showPopup(self):
        f = self.face
        if f is not None and not f.dropping:
            f.act("DropButtonClick", lambda: f.c.fire("DropButtonClick"))
            f.view.flush()
        self.drop()

    def drop(self):
        view = self.view()
        wide = max(self.width(), px(self.face.c.prop("listwidth")))
        view.setMinimumWidth(wide)
        super().showPopup()

    def wheelEvent(self, e):
        e.ignore()                      # as Excel: no change by accident


class ComboFace(Face):
    def make(self, parent):
        self.dropping = False
        self.editable = self.c.prop("style") == 0
        w = _Combo(parent)
        w.face = self
        w.setEditable(self.editable)
        self.tree = _tree()
        w.setModel(self.tree.model())
        w.setView(self.tree)
        w.activated.connect(self._picked)
        if self.editable:
            w.setCompleter(None)
            w.setInsertPolicy(QComboBox.NoInsert)
            w.lineEdit().textEdited.connect(self._typed)
            w.lineEdit().setContextMenuPolicy(Qt.NoContextMenu)
            self.focus = w.lineEdit()
            self.last = ""
        self.stale = False
        self.w = w
        self.fill()
        return w

    rows = ListFace.rows

    def fill(self):
        self.stale = False
        self.quietly(_fill_tree, self.tree, self.c)
        self.w.setModelColumn(min(self.c._text_column(),
                                  self.c.columns() - 1))
        self.w.setMaxVisibleItems(max(self.c.prop("listrows"), 1))
        self.quietly(self.value)

    def draw(self):
        if (self.c.prop("style") == 0) != self.editable:
            self.view.remake(self.c)
            return
        if self.editable:
            self.w.lineEdit().setReadOnly(bool(self.c.prop("locked")))
            self.w.lineEdit().setAlignment(_ALIGN.get(
                self.c.prop("textalign"), Qt.AlignLeft) | Qt.AlignVCenter)
        super().draw()

    def css(self):
        return (_box_css(self, "QComboBox") +
                f"QComboBox QLineEdit{{background:{self.back()};"
                f"color:{self.fore()};border:none;padding:0px 1px;"
                f"min-height:0px}}"
                f"QComboBox QTreeWidget{{background:white;color:black;"
                f"border:1px solid #7a7a7a}}" + _TREE_ITEMS)

    def changed(self, name):
        if name == "list" or name in ("columncount", "columnwidths",
                                      "columnheads", "textcolumn",
                                      "listrows"):
            self.rows()
        elif name == "dropdown":
            self.view.flush()
            self.dropping = True
            try:
                self.w.drop()
            finally:
                self.dropping = False
        else:
            super().changed(name)
            if name == "selstart" and self.editable:
                c = self.c
                self.w.lineEdit().setSelection(
                    c.props.get("selstart", 0), c.props.get("sellength", 0))

    def value(self):
        c = self.c
        if self.stale:
            return
        if self.w.currentIndex() != c.index:
            self.w.setCurrentIndex(c.index)
        if self.editable:
            edit = self.w.lineEdit()
            if edit.text() != to_str(c.typed):
                edit.setText(to_str(c.typed))
            self.last = edit.text()

    def _picked(self, row):
        if not self.quiet:
            self.act("Change", lambda: self.c.user_pick(row))

    def _typed(self, text):
        """What was typed, completed from the list (MatchEntry)."""
        if self.quiet:
            return
        n, c = len(text), self.c
        edit = self.w.lineEdit()
        if n > len(self.last) and c.prop("matchentry") != 2 and \
                edit.cursorPosition() == n:
            k = c._text_column()
            for r in range(len(c.rows)):
                full = c.display(r, k)
                if len(full) > n and full.lower().startswith(text.lower()):
                    text += full[n:]
                    break
        self.last = text[:n]
        self.act("Change", lambda: c.user_text(text))
        if self.view.faces.get(c) is self and len(text) > n and \
                edit.text().lower() == text.lower():
            edit.setSelection(n, len(text) - n)
            self.last = text[:n]

    def insert(self, text):
        self.w.lineEdit().insert(text)
        self._typed(self.w.lineEdit().text())

    def selection(self):
        return _line_selection(self.w.lineEdit()) if self.editable else None

    def select_all(self):
        if self.editable and self.c.prop("enterfieldbehavior") == 0:
            self.w.lineEdit().selectAll()


# ── numbers ──────────────────────────────────────────────────────────
class _Spin(QWidget):
    def __init__(self, parent, spin):
        super().__init__(parent)
        self.up, self.down = QToolButton(self), QToolButton(self)
        for b, way in ((self.up, True), (self.down, False)):
            b.setFocusPolicy(Qt.NoFocus)
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _=False, way=way: spin(way))
        self.vertical = True

    def turn(self, vertical):
        self.vertical = vertical
        self.up.setArrowType(Qt.UpArrow if vertical else Qt.RightArrow)
        self.down.setArrowType(Qt.DownArrow if vertical else Qt.LeftArrow)
        w, h = self.width(), self.height()
        if vertical:
            self.up.setGeometry(0, 0, w, h // 2)
            self.down.setGeometry(0, h // 2, w, h - h // 2)
        else:
            self.down.setGeometry(0, 0, w // 2, h)
            self.up.setGeometry(w // 2, 0, w - w // 2, h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.turn(self.vertical)


class SpinFace(Face):
    def make(self, parent):
        return _Spin(parent, self._spin)

    def _spin(self, up):
        self.act("SpinUp", lambda: self.c.user_spin(up))

    def css(self):
        return ("QToolButton{background:#e1e1e1;color:black;"
                "border:1px solid #adadad;padding:0px;margin:0px}"
                "QToolButton:pressed{background:#cce4f7}")

    def place(self):
        super().place()
        self.w.turn(self.c.vertical())

    def draw(self):
        super().draw()
        self.w.turn(self.c.vertical())
        ms = max(int(self.c.prop("delay")), 10)
        for b in (self.w.up, self.w.down):
            b.setAutoRepeatDelay(ms * 5)
            b.setAutoRepeatInterval(ms)


class ScrollFace(Face):
    def make(self, parent):
        w = QScrollBar(Qt.Vertical if self.c.vertical() else Qt.Horizontal,
                       parent)
        w.valueChanged.connect(self._moved)
        w.sliderReleased.connect(self._moved)
        return w

    def _v(self, v):
        """The bar's value ↔ the control's (Max may be under Min)."""
        c = self.c
        lo, hi = c.prop("min"), c.prop("max")
        return v if lo <= hi else lo + hi - v

    def _moved(self, *_):
        if not self.quiet:
            v, drag = self._v(self.w.value()), self.w.isSliderDown()
            self.view.act(self.c, "Scroll" if drag else "Change",
                          lambda: self.c.user_scroll(v, drag))

    def place(self):
        super().place()
        self.w.setOrientation(Qt.Vertical if self.c.vertical()
                              else Qt.Horizontal)

    def value(self):
        c, w = self.c, self.w
        lo, hi = sorted((c.prop("min"), c.prop("max")))
        w.setRange(lo, hi)
        w.setSingleStep(max(abs(c.prop("smallchange")), 1))
        w.setPageStep(max(abs(c.prop("largechange")), 1))
        w.setValue(self._v(c.value))


# ── containers ───────────────────────────────────────────────────────
class _FrameBox(QWidget):
    def __init__(self, c, parent):
        super().__init__(parent)
        self.c = c

    def paintEvent(self, _e):
        c, p = self.c, QPainter(self)
        p.fillRect(self.rect(), QColor(colour(c.prop("backcolor"))))
        text = to_str(c.prop("caption"))
        fm = QFontMetrics(self.font())
        top = fm.height() // 2 if text else 0
        r = self.rect().adjusted(0, top, -1, -1)
        if c.prop("borderstyle") == 1:
            p.setPen(QColor(colour(c.prop("bordercolor"))))
            p.drawRect(r)
        elif c.prop("specialeffect") != 0:
            p.setPen(QColor("#ffffff"))
            p.drawRect(r.adjusted(1, 1, 0, 0))
            p.setPen(QColor("#a0a0a0"))
            p.drawRect(r.adjusted(0, 0, -1, -1))


class FrameFace(Face):
    def make(self, parent):
        w = _FrameBox(self.c, parent)
        self.canvas = Canvas(self.c, w)
        self.title = QLabel(w)          # over the canvas and the line
        self.title.setTextFormat(Qt.PlainText)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.w = w
        self.view.build(self.c, self.canvas.body)
        return w

    def place(self):
        super().place()
        top = px(7.5) if self.c.prop("caption") else 2
        self.canvas.setGeometry(2, top, max(self.w.width() - 4, 0),
                                max(self.w.height() - top - 2, 0))

    def value(self):
        self.canvas.style_()
        text = to_str(self.c.prop("caption"))
        self.title.setText(text)
        self.title.setFont(self.w.font())
        self.title.setStyleSheet(
            f"QLabel{{background:{colour(self.c.prop('backcolor'))};"
            f"color:{self.fore() if self.c.prop('enabled') else '#a0a0a0'};"
            f"padding:0px 2px}}")
        self.title.adjustSize()
        self.title.move(7, 0)
        self.title.setVisible(bool(text))
        self.title.raise_()
        self.w.update()

    def draw(self):
        super().draw()
        self.place()


class TabsFace(Face):
    """MultiPage (a canvas behind each tab) and TabStrip (none: its
    controls lie on top of it)."""

    def make(self, parent):
        w = QTabWidget(parent)
        w.setUsesScrollButtons(True)
        self.w = w
        self.canvases = []
        self.fill()
        w.currentChanged.connect(self._turned)
        w.tabBar().setFocusPolicy(Qt.NoFocus)
        return w

    def fill(self):
        w, c = self.w, self.c
        for p in c.pages():
            if c.kind == "MultiPage":
                page = Canvas(p, w)
                self.view.build(p, page.body)
                self.canvases.append(page)
            else:
                page = QWidget(w)
            i = w.addTab(page, with_mnemonic(to_str(p.prop("caption")),
                                             p.prop("accelerator")))
            w.setTabEnabled(i, bool(p.prop("enabled")))
            if not p.prop("visible"):
                w.setTabVisible(i, False)
            w.setTabToolTip(i, to_str(p.prop("controltiptext")))

    def css(self):
        back = colour(self.c.prop("backcolor"))
        return (f"QTabWidget::pane{{border:1px solid #c0c0c0;"
                f"background:{back};top:-1px}}"
                "QTabWidget::tab-bar{left:0px}"
                "QTabBar::tab{background:#e8e8e8;color:black;"
                "border:1px solid #c0c0c0;padding:2px 7px;margin:0px;"
                "min-width:0px;min-height:0px}"
                "QTabBar::tab:selected{background:white;"
                "border-bottom-color:white}"
                "QTabBar::tab:disabled{color:#a0a0a0}")

    def draw(self):
        c = self.c
        self.w.setTabPosition({1: QTabWidget.South, 2: QTabWidget.West,
                               3: QTabWidget.East}.get(
            c.prop("taborientation"), QTabWidget.North))
        self.w.tabBar().setFont(qfont(c.font))
        self.w.tabBar().setVisible(c.prop("style") != 2)
        for page in self.canvases:
            page.style_()
        super().draw()

    def changed(self, name):
        if name == "pages":
            self.view.remake(self.c)
        else:
            super().changed(name)

    def value(self):
        if self.w.currentIndex() != self.c.value:
            self.w.setCurrentIndex(self.c.value)

    def _turned(self, i):
        if not self.quiet and i >= 0 and i != self.c.value:
            self.act("Change", lambda: self.c.user_page(i))


class UnknownFace(Face):
    """A control of another library: its place, and its name."""

    def make(self, parent):
        w = QLabel(self.c.name, parent)
        w.setAlignment(Qt.AlignCenter)
        w.setStyleSheet("")
        return w

    def css(self):
        return ("QLabel{border:1px dashed #a0a0a0;color:#808080;"
                "background:transparent}")


FACES = {"Label": LabelFace, "Image": ImageFace,
         "CommandButton": ButtonFace, "ToggleButton": ToggleFace,
         "CheckBox": CheckFace, "OptionButton": OptionFace,
         "TextBox": TextFace, "RefEdit": RefEditFace, "ListBox": ListFace,
         "ComboBox": ComboFace, "SpinButton": SpinFace,
         "ScrollBar": ScrollFace, "Frame": FrameFace, "MultiPage": TabsFace,
         "TabStrip": TabsFace}


def make_face(view, control, parent) -> Face:
    return FACES.get(control.kind, UnknownFace)(view, control, parent)


def caption_size(control):
    """(width, height) in points that fit a caption, for AutoSize."""
    f = qfont(control.font)
    text = to_str(control.prop("caption"))
    if control.kind == "Label" and control.prop("wordwrap"):
        text = wrapped(text, f, max(px(control.prop("width")), 10))
    fm = QFontMetrics(f)
    size = fm.size(0, text or " ")
    more = QSize(20, 4) if control.kind in ("CheckBox", "OptionButton") \
        else QSize(10, 8) if control.kind != "Label" else QSize(2, 0)
    size += more
    return size.width() / SCALE, size.height() / SCALE


__all__ = ["Face", "Canvas", "make_face", "caption_size", "colour",
           "qfont", "pixmap", "px", "SCALE", "with_mnemonic", "wrapped"]
