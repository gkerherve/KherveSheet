# KherveSheet — Excel's form controls, in cells
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""Developer ▸ Insert: spin buttons, scroll bars, option buttons, list
boxes and group boxes.

Like the cell buttons, a control lives in a cell instead of floating
over the grid, so it saves, undoes and sits still with the data.  Each
writes into its **cell link** (Excel's word), which formulas read:

* ``spin``   — ▲▼ at the cell's right edge step a number between a
  minimum and a maximum; the link is the cell itself unless set.
* ``scroll`` — a bar across the cell: the arrows step, a click on the
  track jumps there (Excel's page change is the bar's page).
* ``option`` — a round button with a label; the option buttons that
  share a link form a group, and the link gets the number of the one
  chosen (1, 2, 3 … in reading order), as in Excel.
* ``list``   — a list to pick from (a range such as ``E2:E6`` or items
  separated by ``;``); the cell shows the item and the link gets its
  position, which is how Excel's list and combo boxes differ from a
  plain dropdown.
* ``group``  — a frame with a caption drawn around a range.

Any control can run a macro after it changes (Excel's Assign Macro).
In Design Mode clicks select the cell instead of working the control.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QCursor, QFont, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QLineEdit, QMenu, QUndoCommand, QVBoxLayout,
)

KINDS = {"spin": "Spin Button", "scroll": "Scroll Bar",
         "option": "Option Button", "list": "List Box",
         "group": "Group Box"}
ARROW_W = 16            # width of the ▲▼ / ◀ ▶ zones, in pixels


def default_spec(kind: str) -> dict:
    base = {"kind": kind, "link": "", "macro": ""}
    if kind in ("spin", "scroll"):
        base.update({"min": 0, "max": 100, "step": 1, "page": 10})
    elif kind == "option":
        base.update({"label": "Option"})
    elif kind == "list":
        base.update({"items": ""})
    elif kind == "group":
        base.update({"caption": "Group", "range": ""})
    return base


def normalise(spec: dict) -> dict:
    kind = (spec or {}).get("kind")
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {sorted(KINDS)}")
    out = default_spec(kind)
    out.update({k: v for k, v in spec.items() if v is not None})
    if kind in ("spin", "scroll"):
        for k in ("min", "max", "step", "page"):
            out[k] = float(out[k])
        if out["max"] <= out["min"]:
            raise ValueError("the maximum must be above the minimum")
        if out["step"] <= 0:
            raise ValueError("the change must be above 0")
    if kind == "option" and not out["link"]:
        raise ValueError("an option button needs a cell link: the "
                         "buttons that share it are one group")
    if kind == "list" and not str(out["items"]).strip():
        raise ValueError("a list box needs items: a range such as "
                         "E2:E6, or items separated by ;")
    if kind == "group":
        _box(out["range"])               # raises on a bad range
    return out


# ── cells and values ──────────────────────────────────────────────────
def _ref(row, col) -> str:
    from .core.refs import col_index_to_letter
    return f"{col_index_to_letter(col)}{row + 1}"


def _coords(ref: str) -> Tuple[int, int]:
    from .python_engine import parse_ref_coords
    r1, c1, _r2, _c2 = parse_ref_coords(ref.replace("$", ""))
    return r1, c1


def _box(ref: str) -> Tuple[int, int, int, int]:
    from .python_engine import parse_ref_coords
    r1, c1, r2, c2 = parse_ref_coords(ref.replace("$", ""))
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def link_of(spec, row, col) -> Tuple[int, int]:
    """Where the control's value goes: its link, else its own cell."""
    return _coords(spec["link"]) if spec.get("link") else (row, col)


def _text(sheet, r, c) -> str:
    it = sheet.table.item(r, c)
    return it.text() if it is not None else ""


def number(sheet, spec, row, col) -> float:
    r, c = link_of(spec, row, col)
    v = sheet._value(r, c) if hasattr(sheet, "_value") else None
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        try:
            v = float(_text(sheet, r, c).replace(",", ""))
        except ValueError:
            v = spec.get("min", 0)
    return float(v)


def items(sheet, spec) -> List[str]:
    src = str(spec.get("items", "")).strip()
    if not src:
        return []
    if ";" not in src:
        try:
            r1, c1, r2, c2 = _box(src)
        except Exception:
            return [src]
        return [_text(sheet, r, c) for r in range(r1, r2 + 1)
                for c in range(c1, c2 + 1)]
    return [p.strip() for p in src.split(";")]


def group(sheet, spec) -> List[Tuple[int, int]]:
    """The option buttons that share *spec*'s link, in reading order."""
    link = (spec.get("link") or "").replace("$", "").upper()
    return sorted(k for k, s in sheet._cell_controls.items()
                  if s.get("kind") == "option" and
                  (s.get("link") or "").replace("$", "").upper() == link)


def _write(sheet, r, c, text):
    from PyQt5.QtWidgets import QTableWidgetItem
    it = sheet.table.item(r, c)
    if it is None:
        sheet.table.setItem(r, c, QTableWidgetItem(text))
    elif it.text() != text:
        it.setText(text)


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else repr(round(x, 10))


def set_number(sheet, spec, row, col, value):
    lo, hi = spec["min"], spec["max"]
    value = min(max(value, lo), hi)
    _write(sheet, *link_of(spec, row, col), _fmt(value))


# ── undo for adding, changing and removing a control ──────────────────
class ControlCmd(QUndoCommand):
    """A control's spec changing (None: not there); *attr* is the
    sheet's dict, ``_cell_buttons`` for a button's."""

    def __init__(self, sheet, key, old, new, label, attr="_cell_controls"):
        super().__init__(label)
        self.sheet, self.key, self.old, self.new = sheet, key, old, new
        self.attr = attr

    def _set(self, spec):
        ctl = getattr(self.sheet, self.attr)
        if spec is None:
            ctl.pop(self.key, None)
        else:
            ctl[self.key] = dict(spec)
        self.sheet.table.viewport().update()

    def redo(self):
        self._set(self.new)

    def undo(self):
        self._set(self.old)


def put(sheet, row, col, spec: Optional[dict], label=None):
    """Add, change (or with None remove) the control at (row, col), as
    one undo step that also writes its starting value."""
    spec = normalise(spec) if spec is not None else None
    old = sheet._cell_controls.get((row, col))
    stack = sheet._undo_stack
    name = label or (f"Insert {KINDS[spec['kind']]}" if spec and not old
                     else "Format Control" if spec else "Delete Control")
    stack.beginMacro(name)
    try:
        stack.push(ControlCmd(sheet, (row, col), old, spec, name))
        if spec is not None and old is None:
            _first_value(sheet, spec, row, col)
    finally:
        stack.endMacro()
    return spec


def _first_value(sheet, spec, row, col):
    k = spec["kind"]
    if k in ("spin", "scroll"):
        r, c = link_of(spec, row, col)
        if not _text(sheet, r, c):
            _write(sheet, r, c, _fmt(spec["min"]))
    elif k == "option":
        _write(sheet, row, col, spec.get("label", "Option"))
        r, c = link_of(spec, row, col)
        if not _text(sheet, r, c):
            _write(sheet, r, c, "1")
    elif k == "list":
        opts = items(sheet, spec)
        if opts and not _text(sheet, row, col):
            _write(sheet, row, col, opts[0])
            if spec.get("link"):
                _write(sheet, *link_of(spec, row, col), "1")
    elif k == "group" and not spec.get("range"):
        spec["range"] = _ref(row, col)


# ── clicking ──────────────────────────────────────────────────────────
def _window(sheet):
    w = sheet.window()
    return w if hasattr(w, "_undo_stack") else None


def design_mode(sheet) -> bool:
    w = _window(sheet)
    return bool(w is not None and getattr(w, "_design_mode", False))


def _local(sheet, row, col):
    """The mouse position inside cell (row, col), and the cell's size."""
    t = sheet.table
    vp = t.viewport()
    pos = vp.mapFromGlobal(QCursor.pos())
    x0, y0 = t.columnViewportPosition(col), t.rowViewportPosition(row)
    return (pos.x() - x0, pos.y() - y0, t.columnWidth(col),
            t.rowHeight(row))


def click(sheet, row, col, where=None) -> bool:
    """Work the control at (row, col).  *where* is (x, y) inside the
    cell (from the mouse when None).  True when a control took it."""
    spec = getattr(sheet, "_cell_controls", {}).get((row, col))
    if not spec or design_mode(sheet):
        return False
    if where is None:
        x, y, w, h = _local(sheet, row, col)
    else:
        x, y = where
        w, h = sheet.table.columnWidth(col), sheet.table.rowHeight(row)
    kind = spec["kind"]
    if kind == "list":
        _pick(sheet, spec, row, col)
        return True
    if kind == "group":
        return False
    value = None
    if kind == "spin":
        if x < w - ARROW_W:
            return False                    # the cell itself: select it
        value = number(sheet, spec, row, col) + \
            (spec["step"] if y < h / 2 else -spec["step"])
    elif kind == "scroll":
        value = number(sheet, spec, row, col)
        left, right = _bar(spec, row, col, w)
        if x < left:
            return False
        if x < left + ARROW_W:
            value -= spec["step"]
        elif x >= right - ARROW_W:
            value += spec["step"]
        else:
            frac = (x - left - ARROW_W) / max(1, right - left - 2 * ARROW_W)
            v = spec["min"] + frac * (spec["max"] - spec["min"])
            value = spec["min"] + round((v - spec["min"]) / spec["step"]) \
                * spec["step"]
    stack = sheet._undo_stack
    stack.beginMacro(KINDS[kind])
    try:
        if value is not None:
            set_number(sheet, spec, row, col, value)
        else:                                       # an option button
            members = group(sheet, spec)
            _write(sheet, *link_of(spec, row, col),
                   str(members.index((row, col)) + 1))
    finally:
        stack.endMacro()
    sheet.table.viewport().update()
    run_macro(sheet, spec)
    return True


def _pick(sheet, spec, row, col):
    opts = items(sheet, spec)
    menu = QMenu(sheet.table)
    now = _text(sheet, row, col)
    for i, text in enumerate(opts):
        a = menu.addAction(text or " ")
        a.setCheckable(True)
        a.setChecked(text == now)
        a.setData(i)
    t = sheet.table
    at = t.viewport().mapToGlobal(QPointF(
        t.columnViewportPosition(col),
        t.rowViewportPosition(row) + t.rowHeight(row)).toPoint())
    act = menu.exec_(at)
    if act is not None:
        choose(sheet, row, col, act.data())


def choose(sheet, row, col, i):
    """Pick item *i* (0-based) of the list box at (row, col)."""
    spec = sheet._cell_controls[(row, col)]
    opts = items(sheet, spec)
    stack = sheet._undo_stack
    stack.beginMacro(KINDS["list"])
    try:
        _write(sheet, row, col, opts[i])
        if spec.get("link"):
            _write(sheet, *link_of(spec, row, col), str(i + 1))
    finally:
        stack.endMacro()
    run_macro(sheet, spec)


def run_macro(sheet, spec):
    name = (spec.get("macro") or "").strip()
    w = _window(sheet)
    if name and w is not None:
        from . import macros
        macros.run_macro(w, name)


# ── painting ──────────────────────────────────────────────────────────
def _bar(spec, row, col, w):
    """(left, right) of a scroll bar's track in the cell: the whole
    width, or the right part when the cell also shows its value."""
    own = not spec.get("link")
    return (min(44, w // 3) if own else 0), w


def frames(controls: Dict, key) -> List[Tuple[str, dict, tuple]]:
    """The group boxes whose frame passes through cell *key*."""
    out = []
    for anchor, spec in controls.items():
        if spec.get("kind") != "group" or not spec.get("range"):
            continue
        try:
            box = _box(spec["range"])
        except Exception:
            continue
        r, c = key
        if box[0] <= r <= box[2] and box[1] <= c <= box[3]:
            out.append((anchor, spec, box))
    return out


def paint(delegate, painter: QPainter, option, index) -> None:
    """Draw the control in this cell, over what the delegate painted."""
    controls = getattr(delegate, "_controls", None)
    if not controls:
        return
    key = (index.row(), index.column())
    rect = QRectF(option.rect)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    try:
        for _anchor, spec, box in frames(controls, key):
            _paint_frame(painter, rect, spec, box, key)
        spec = controls.get(key)
        if spec is not None:
            sheet = getattr(delegate, "_ctl_sheet", None)
            kind = spec["kind"]
            if kind == "spin":
                _redraw_text(painter, rect, delegate, index, 3,
                             ARROW_W + 3, Qt.AlignRight)
                _paint_spin(painter, rect)
            elif kind == "scroll" and sheet is not None:
                _paint_scroll(painter, rect, spec, sheet, *key)
            elif kind == "option" and sheet is not None:
                d = min(13.0, rect.height() - 6)
                _redraw_text(painter, rect, delegate, index, d + 9, 3,
                             Qt.AlignLeft)
                _paint_option(painter, rect, spec, sheet, *key)
            elif kind == "list":
                _redraw_text(painter, rect, delegate, index, 3,
                             ARROW_W + 3, Qt.AlignLeft)
                _paint_list(painter, rect)
    finally:
        painter.restore()


def _redraw_text(p, rect, delegate, index, left, right, align):
    """Paint the cell's text again, clear of the control's parts."""
    cf = getattr(delegate, "_formats", {}).get((index.row(),
                                                 index.column()))
    bg = QColor(cf.bg_color) if cf is not None and cf.bg_color else \
        QColor("#ffffff")
    p.fillRect(rect.adjusted(1, 1, -1, -1), bg)
    font = index.data(Qt.FontRole)
    if isinstance(font, QFont):
        p.setFont(font)
    fg = QColor(cf.font_color) if cf is not None and cf.font_color else \
        QColor("#202020")
    p.setPen(fg)
    text = index.data(Qt.DisplayRole)
    p.drawText(rect.adjusted(left, 0, -right, 0),
               int(align | Qt.AlignVCenter), "" if text is None
               else str(text))


_EDGE = QColor("#8a8a8a")
_FACE = QColor("#f3f3f3")


def _paint_spin(p, rect):
    r = QRectF(rect.right() - ARROW_W, rect.top() + 1, ARROW_W - 1,
               rect.height() - 2)
    p.setPen(QPen(_EDGE, 1))
    p.setBrush(_FACE)
    p.drawRect(r)
    mid = r.center().y()
    p.drawLine(QPointF(r.left(), mid), QPointF(r.right(), mid))
    p.setBrush(QColor("#404040"))
    p.setPen(Qt.NoPen)
    cx, s = r.center().x(), min(4.0, r.height() / 6)
    up_y = r.top() + (mid - r.top()) / 2
    dn_y = mid + (r.bottom() - mid) / 2
    p.drawPolygon(QPolygonF([QPointF(cx - s, up_y + s / 2),
                             QPointF(cx + s, up_y + s / 2),
                             QPointF(cx, up_y - s / 2)]))
    p.drawPolygon(QPolygonF([QPointF(cx - s, dn_y - s / 2),
                             QPointF(cx + s, dn_y - s / 2),
                             QPointF(cx, dn_y + s / 2)]))


def _paint_scroll(p, rect, spec, sheet, row, col):
    left, right = _bar(spec, row, col, int(rect.width()))
    p.fillRect(rect.adjusted(left, 0, 0, 0), QColor("#ffffff"))
    if left:
        p.fillRect(QRectF(rect.left(), rect.top(), left, rect.height()),
                   QColor("#ffffff"))
        p.setPen(QColor("#202020"))
        p.drawText(QRectF(rect.left() + 3, rect.top(), left - 5,
                          rect.height()), Qt.AlignVCenter | Qt.AlignRight,
                   _fmt(number(sheet, spec, row, col)))
    track = QRectF(rect.left() + left + 1, rect.top() + 2,
                   right - left - 2, rect.height() - 4)
    p.setPen(QPen(_EDGE, 1))
    p.setBrush(QColor("#e6e6e6"))
    p.drawRect(track)
    a = ARROW_W
    for x0, pointing in ((track.left(), -1), (track.right() - a, 1)):
        btn = QRectF(x0, track.top(), a, track.height())
        p.setPen(QPen(_EDGE, 1))
        p.setBrush(_FACE)
        p.drawRect(btn)
        cy, cx, s = btn.center().y(), btn.center().x(), 3.5
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#404040"))
        p.drawPolygon(QPolygonF([QPointF(cx - s * pointing, cy - s),
                                 QPointF(cx - s * pointing, cy + s),
                                 QPointF(cx + s * pointing, cy)]))
    span = spec["max"] - spec["min"]
    frac = (number(sheet, spec, row, col) - spec["min"]) / span
    frac = min(max(frac, 0.0), 1.0)
    room = track.width() - 2 * a
    thumb_w = max(10.0, min(room / 3, room * spec.get("page", 10) / span))
    x = track.left() + a + frac * (room - thumb_w)
    p.setPen(QPen(QColor("#6d6d6d"), 1))
    p.setBrush(QColor("#c2c2c2"))
    p.drawRoundedRect(QRectF(x, track.top() + 2, thumb_w,
                             track.height() - 4), 2, 2)


def _paint_option(p, rect, spec, sheet, row, col):
    members = group(sheet, spec)
    r, c = link_of(spec, row, col)
    try:
        chosen = int(float(_text(sheet, r, c)))
    except ValueError:
        chosen = 0
    on = (row, col) in members and members.index((row, col)) + 1 == chosen
    d = min(13.0, rect.height() - 6)
    circ = QRectF(rect.left() + 4, rect.center().y() - d / 2, d, d)
    p.setPen(QPen(QColor("#5a5a5a"), 1.2))
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(circ)
    if on:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1f1f1f"))
        p.drawEllipse(circ.adjusted(d * 0.27, d * 0.27, -d * 0.27,
                                    -d * 0.27))


def _paint_list(p, rect):
    r = QRectF(rect.right() - ARROW_W, rect.top() + 1, ARROW_W - 1,
               rect.height() - 2)
    p.setPen(QPen(_EDGE, 1))
    p.setBrush(_FACE)
    p.drawRect(r)
    for i in range(3):
        y = r.top() + r.height() * (0.3 + 0.2 * i)
        p.setPen(QPen(QColor("#404040"), 1.2))
        p.drawLine(QPointF(r.left() + 4, y), QPointF(r.right() - 4, y))


def _paint_frame(p, rect, spec, box, key):
    r, c = key
    r1, c1, r2, c2 = box
    m = 5.0                                # inset from the cell edges
    p.setPen(QPen(QColor("#9a9a9a"), 1))
    top = rect.top() + rect.height() / 2 if r == r1 else rect.top()
    bottom = rect.bottom() - m if r == r2 else rect.bottom() + 1
    left = rect.left() + m if c == c1 else rect.left()
    right = rect.right() - m if c == c2 else rect.right() + 1
    if r == r1:
        p.drawLine(QPointF(left, top), QPointF(right, top))
    if r == r2:
        p.drawLine(QPointF(left, bottom), QPointF(right, bottom))
    if c == c1:
        p.drawLine(QPointF(left, top), QPointF(left, bottom))
    if c == c2:
        p.drawLine(QPointF(right, top), QPointF(right, bottom))
    if (r, c) == (r1, c1) and spec.get("caption"):
        f = QFont(p.font())
        p.setFont(f)
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(spec["caption"]) + 6
        cap = QRectF(left + 6, rect.top(), w, rect.height())
        p.fillRect(QRectF(cap.left(), top - fm.height() / 2, w,
                          fm.height()), QColor("#ffffff"))
        p.setPen(QColor("#303030"))
        p.drawText(cap, Qt.AlignVCenter | Qt.AlignHCenter,
                   spec["caption"])


# ── the Format Control dialog ─────────────────────────────────────────
class ControlDialog(QDialog):
    """Excel's Format Control box for one control."""

    def __init__(self, parent, kind, spec=None):
        from .cell_buttons import ButtonDialog
        super().__init__(parent)
        self._with_picker = ButtonDialog._with_picker.__get__(self)
        self.pick_cell = ButtonDialog.pick_cell.__get__(self)
        self._picked = ButtonDialog._picked.__get__(self)
        self._sheet = ButtonDialog._sheet.__get__(self)
        self.kind = kind
        spec = dict(spec or default_spec(kind))
        self.setWindowTitle(f"Format Control — {KINDS[kind]}")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        lay.addLayout(form)
        self.fields = {}

        def line(key, label, tip="", pick=False):
            e = QLineEdit(str(spec.get(key, "")))
            if tip:
                e.setPlaceholderText(tip)
            self.fields[key] = e
            form.addRow(label, self._with_picker(e) if pick else e)

        def num(key, label, lo=-1e9, hi=1e9):
            b = QDoubleSpinBox()
            b.setRange(lo, hi)
            b.setDecimals(4)
            b.setValue(float(spec.get(key, 0)))
            self.fields[key] = b
            form.addRow(label, b)

        if kind in ("spin", "scroll"):
            num("min", "Minimum value:")
            num("max", "Maximum value:")
            num("step", "Incremental change:", 1e-9)
            if kind == "scroll":
                num("page", "Page change:", 1e-9)
        if kind == "option":
            line("label", "Label:")
        if kind == "list":
            line("items", "Input range:", "E2:E6, or Red; Green; Blue",
                 pick=True)
        if kind == "group":
            line("caption", "Caption:")
            line("range", "Range:", "e.g. B2:D6", pick=True)
        if kind != "group":
            tip = {"spin": "blank: the control's own cell",
                   "scroll": "blank: the control's own cell",
                   "option": "the buttons that share it are one group",
                   "list": "gets the position of the chosen item"}[kind]
            line("link", "Cell link:", tip, pick=True)
            self.macro = QComboBox()
            self.macro.setEditable(True)
            self.macro.addItem("")
            win = parent
            try:
                from . import macros
                self.macro.addItems(macros.project(win).macros())
                from . import python_macros
                self.macro.addItems(
                    [n for n, _m in python_macros.project(win).macros()])
            except Exception:
                pass
            self.macro.setCurrentText(spec.get("macro", ""))
            form.addRow("Run macro:", self.macro)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.error = None

    def spec(self) -> dict:
        out = {"kind": self.kind}
        for k, w in self.fields.items():
            out[k] = w.value() if isinstance(w, QDoubleSpinBox) else \
                w.text().strip()
        if hasattr(self, "macro"):
            out["macro"] = self.macro.currentText().strip()
        return out

    def _ok(self):
        try:
            normalise(self.spec())
        except Exception as exc:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Format Control", str(exc))
            return
        self.accept()


def insert(win, kind):
    """Developer ▸ Insert ▸ <kind> on the current cell."""
    s = win._active_sheet()
    if s is None:
        return None
    row, col = s.table.currentRow(), s.table.currentColumn()
    if row < 0 or col < 0:
        return None
    spec = default_spec(kind)
    if kind == "option":
        spec["link"] = _ref(row, col + 1)
        prev = [k for k, v in s._cell_controls.items()
                if v.get("kind") == "option"]
        if prev:
            spec["link"] = s._cell_controls[max(prev)]["link"]
        spec["label"] = f"Option {len(group(s, spec)) + 1}"
    if kind == "group":
        sel = s.table.selectedRanges()
        if sel:
            g = sel[0]
            spec["range"] = (f"{_ref(g.topRow(), g.leftColumn())}:"
                             f"{_ref(g.bottomRow(), g.rightColumn())}")
            row, col = g.topRow(), g.leftColumn()
    dlg = ControlDialog(win, kind, spec)
    if dlg.exec_() != QDialog.Accepted:
        return None
    return put(s, row, col, dlg.spec())


def properties(win, s, row, col) -> bool:
    """Format Control for the control at (row, col)."""
    spec = s._cell_controls.get((row, col))
    if spec is None:
        for anchor, g, _box_ in frames(s._cell_controls, (row, col)):
            spec, (row, col) = g, anchor
            break
    if spec is None:
        return False
    dlg = ControlDialog(win, spec["kind"], spec)
    if dlg.exec_() == QDialog.Accepted:
        new = dlg.spec()
        put(s, row, col, new)
        if new["kind"] == "option":
            _write(s, row, col, new.get("label", "Option"))
    return True


def to_save(sheet) -> dict:
    return {f"{r},{c}": v for (r, c), v in sheet._cell_controls.items()}


def load(sheet, data: dict) -> None:
    sheet._cell_controls.clear()
    for k, spec in (data or {}).items():
        r, c = map(int, k.split(","))
        sheet._cell_controls[(r, c)] = spec
