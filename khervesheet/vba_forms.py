"""UserForms on screen: :class:`QtFormView` shows a form of
``core.vba.forms`` as a dialog of the window.

A modal form runs its own event loop inside the macro that showed it, so
all its handlers do is part of that macro's undo step.  The handlers of a
modeless form run on their own, each as one undo step.  A handler's error
cannot be raised into Qt: it is kept, the innermost loop ends, and the
macro waiting there raises it (``raise_failure``).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from PyQt5 import sip
from PyQt5.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QDialog,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QVBoxLayout, QWidget)

from .core.vba.forms import FormView
from .core.vba.interp import _Signal
from .core.vba.values import VbaError, to_str
from .vba_form_widgets import (SCALE, Canvas, caption_size, make_face, px)


class HandlerError(_Signal):
    """A run-time error in an event handler.  It stops everything: the
    ``On Error`` of the macro that showed the form is not asked, as in
    Excel."""

    def __init__(self, error):
        super().__init__(str(error))
        self.error = error


# ── what went wrong in a handler ─────────────────────────────────────
def _loops(win):
    return win.__dict__.setdefault("_form_loops", [])


def fail(win, exc):
    """Keep *exc* for the macro under way, and wake it."""
    if getattr(win, "_form_failure", None) is None:
        win._form_failure = HandlerError(exc) \
            if isinstance(exc, VbaError) else exc
    if _loops(win):
        _loops(win)[-1].quit()


def raise_failure(win):
    """In the macro: raise what a handler left."""
    exc = getattr(win, "_form_failure", None)
    if exc is not None:
        win._form_failure = None
        raise exc


def showing(win) -> bool:
    """A form is on screen."""
    return bool(getattr(win, "_form_views", None))


def close_all(win, interp=None):
    """Every form goes, no handler runs."""
    if interp is None:
        interp = getattr(getattr(win, "_macro_project", None), "_interp",
                         None)
    if interp is not None:
        interp.forms.end()
    for view in list(getattr(win, "_form_views", ())):
        view.close()


def dialog_parent(win) -> QWidget:
    """What a MsgBox opens over: the form in front, or the window."""
    return QApplication.activeModalWidget() or win


# ── keys ─────────────────────────────────────────────────────────────
_KEYS = {Qt.Key_Backspace: 8, Qt.Key_Tab: 9, Qt.Key_Backtab: 9,
         Qt.Key_Return: 13, Qt.Key_Enter: 13, Qt.Key_Shift: 16,
         Qt.Key_Control: 17, Qt.Key_Meta: 17, Qt.Key_Alt: 18,
         Qt.Key_Pause: 19, Qt.Key_CapsLock: 20, Qt.Key_Escape: 27,
         Qt.Key_Space: 32, Qt.Key_PageUp: 33, Qt.Key_PageDown: 34,
         Qt.Key_End: 35, Qt.Key_Home: 36, Qt.Key_Left: 37, Qt.Key_Up: 38,
         Qt.Key_Right: 39, Qt.Key_Down: 40, Qt.Key_Insert: 45,
         Qt.Key_Delete: 46, Qt.Key_Semicolon: 186, Qt.Key_Equal: 187,
         Qt.Key_Comma: 188, Qt.Key_Minus: 189, Qt.Key_Period: 190,
         Qt.Key_Slash: 191}


def key_code(ev) -> int:
    """The Windows virtual key of a key event."""
    k = ev.key()
    if k in _KEYS:
        return _KEYS[k]
    if Qt.Key_F1 <= k <= Qt.Key_F16:
        return 112 + k - Qt.Key_F1
    return k if 0x30 <= k <= 0x5A else 0


def shift_state(mods) -> int:
    return (1 if mods & Qt.ShiftModifier else 0) | \
        (2 if mods & (Qt.ControlModifier | Qt.MetaModifier) else 0) | \
        (4 if mods & Qt.AltModifier else 0)


_BUTTONS = {Qt.LeftButton: 1, Qt.RightButton: 2, Qt.MiddleButton: 4}


class FormDialog(QDialog):
    """The window of a form."""

    def __init__(self, view):
        super().__init__(view.win, Qt.Dialog | Qt.CustomizeWindowHint |
                         Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        self.view = view
        self.canvas = Canvas(view.form, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)

    def closeEvent(self, e):
        view = self.view
        if not view.gone:
            view.act(view.form, "QueryClose", view.form.user_close)
        if view.gone:
            e.accept()
        else:
            e.ignore()

    def keyPressEvent(self, e):         # Esc and Return are the form's
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            view = self.view
            view.act(view.form, "Click", view.form.user_escape
                     if e.key() == Qt.Key_Escape else view.form.user_enter)
        e.accept()

    def moveEvent(self, e):
        super().moveEvent(e)
        self.view.moved()


class _Watcher(QObject):
    """The event filter of a form's widgets."""

    def __init__(self, view):
        super().__init__()
        self.view = view

    def eventFilter(self, w, e):
        return self.view.event(w, e)


class QtFormView(FormView):
    def __init__(self, win, form):
        super().__init__(form)
        self.watcher = _Watcher(self)
        self.win = win
        self.faces = {}                 # control → Face
        self.watched = {}               # widget → Face
        self.stale = set()              # lists to fill again
        self.refused = None             # the control Exit kept waiting
        self.moving = False             # we move the focus ourselves
        self.gone = False
        self.placed = False
        self.loop = None
        self.placing = False
        self.dialog = FormDialog(self)
        self.canvas = self.dialog.canvas
        self.timer = QTimer(self.watcher)
        self.timer.setSingleShot(True)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self.flush)
        self.moving = True
        self.build(form, self.canvas.body)
        self.moving = False
        self._watch_area(self.canvas.body, form)
        self.dress()

    # ── building ─────────────────────────────────────────────────────
    def build(self, box, parent):
        """The controls inside *box*, later ones in front."""
        for c in box.children:
            self.faces[c] = make_face(self, c, parent)
        if box is not self.form:
            self._watch_area(parent, box)

    def _watch_area(self, body, box):
        self.watched[body] = box
        body.setMouseTracking(True)
        body.installEventFilter(self.watcher)

    def watch(self, face):
        for w in {face.w, face.focus}:
            self.watched[w] = face
            w.installEventFilter(self.watcher)
        view = getattr(face.w, "viewport", None)
        if view is not None:
            self.watched[view()] = face
            view().installEventFilter(self.watcher)

    def remake(self, control):
        """A property that takes another widget (MultiLine, Style, a page
        more)."""
        old = self.faces.get(control)
        if old is None:
            return
        parent = old.w.parentWidget()
        was, self.moving = self.moving, True
        try:
            self._forget(control)
            self.faces[control] = make_face(self, control, parent)
            kids = control.parent.children
            for c in kids[kids.index(control) + 1:]:
                if c in self.faces:
                    self.faces[c].w.raise_()
        finally:
            self.moving = was

    def _forget(self, control):
        for c in [control, *control.walk()]:
            face = self.faces.pop(c, None)
            self.stale.discard(face)
            if face is not None and c is control:
                face.w.hide()
                face.w.deleteLater()
        self.watched = {w: f for w, f in self.watched.items()
                        if not sip.isdeleted(w) and (
                            f is self.form or getattr(f, "c", f) is not
                            control and getattr(f, "c", f) not in
                            list(control.walk()))}

    def _body(self, box):
        if box is self.form:
            return self.canvas.body
        for w, b in self.watched.items():
            if b is box:
                return w
        return None

    # ── the lists, filled once per turn ──────────────────────────────
    def later(self, face):
        self.stale.add(face)
        self.timer.start()

    def flush(self):
        todo, self.stale = self.stale, set()
        for face in todo:
            if face.stale and self.faces.get(face.c) is face:
                face.fill()

    # ── FormView: what the form tells ────────────────────────────────
    def dress(self):
        form = self.form
        self.dialog.setWindowTitle(to_str(form.prop("caption")))
        self.dialog.setFixedSize(max(px(form.prop("clientwidth")), 1),
                                 max(px(form.prop("clientheight")), 1))
        self.canvas.setEnabled(bool(form.prop("enabled")))
        self.canvas.style_()

    def open(self):
        views = self.win.__dict__.setdefault("_form_views", [])
        if self not in views:
            views.append(self)
        self.flush()
        modal = self.form.modal_now
        self.dialog.setWindowModality(Qt.ApplicationModal if modal
                                      else Qt.NonModal)
        self._place()
        self.moving = True              # Qt picks a first focus: not ours
        try:
            self.dialog.show()
            self.dialog.raise_()
            self.dialog.activateWindow()
        finally:
            self.moving = False

    def _place(self):
        """StartUpPosition: over the window, on the screen, or where Left
        and Top say."""
        d, form = self.dialog, self.form
        how = form.prop("startupposition")
        if self.placed:
            return
        self.placed = True
        if how == 0:
            self._move()
            return
        screen = (self.win.screen() if hasattr(self.win, "screen")
                  else QApplication.primaryScreen()).availableGeometry()
        area = self.win.frameGeometry() if how == 1 else screen
        x = area.x() + (area.width() - d.width()) // 2
        y = area.y() + (area.height() - d.height()) // 2
        if how == 3:
            x, y = screen.x() + 60, screen.y() + 60
        d.move(max(x, screen.x()), max(y, screen.y()))
        self.moved()

    def _move(self):
        self.placing = True
        try:
            self.dialog.move(px(self.form.prop("left")),
                             px(self.form.prop("top")))
        finally:
            self.placing = False

    def moved(self):
        """The window went elsewhere: Left and Top follow."""
        if self.placed and not self.placing:
            at = self.dialog.pos()
            self.form.props["left"] = at.x() / SCALE
            self.form.props["top"] = at.y() / SCALE

    def wait(self):
        raise_failure(self.win)
        # a handler may hide the form and show it again: a loop in a loop
        outer, loop = self.loop, QEventLoop()
        self.loop = loop
        _loops(self.win).append(loop)
        try:
            if self.form.visible and not self.gone:
                loop.exec_()
        finally:
            _loops(self.win).remove(loop)
            self.loop = outer
            if not self.gone:
                self.dialog.hide()
            self._off()
        raise_failure(self.win)

    def _off(self):
        views = getattr(self.win, "_form_views", [])
        if self in views:
            views.remove(self)

    def hide(self):
        self._off()
        if self.loop is not None:
            self.loop.quit()
        self.dialog.hide()

    def close(self):
        if self.gone:
            return
        self.gone = True
        self.timer.stop()
        self.hide()
        self.dialog.deleteLater()

    def changed(self, item, name):
        if self.gone:
            return
        if item is self.form:
            if name in ("left", "top"):
                self.placed = True
                self._move()
            else:
                self.dress()
            return
        face = self.faces.get(item)
        if face is None and item.kind == "Page":
            face, name = self.faces.get(item.parent), \
                "pages" if name in ("caption", "visible", "enabled",
                                    "accelerator") else "backcolor"
        if face is not None:
            face.changed(name)

    def added(self, control):
        body = self._body(control.parent)
        if body is None:
            return
        self.moving = True
        try:
            self.faces[control] = make_face(self, control, body)
        finally:
            self.moving = False

    def removed(self, control):
        self._forget(control)

    def focus(self, control):
        face = self.faces.get(control)
        if face is None:
            return
        was, self.moving = self.moving, True
        try:
            if not face.focus.hasFocus():
                face.focus.setFocus(Qt.OtherFocusReason)
            face.select_all()
        finally:
            self.moving = was

    def repaint(self):
        self.flush()
        self.dialog.repaint()
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def measure(self, control):
        return caption_size(control)

    def selection(self, control):
        face = self.faces.get(control)
        return face.selection() if face is not None else None

    # ── what the user does ───────────────────────────────────────────
    def act(self, source, event, fn):
        """Run *fn*, a ``user_…`` method: inside the macro under way, or
        as an undo step of its own for a modeless form."""
        if self.gone:
            return None
        win, out = self.win, []
        if getattr(win, "_macro_running", False):
            check = getattr(self.form.interp, "abort_check", None)
            if hasattr(check, "restart"):
                check.restart()         # the user was thinking, not it
            try:
                return fn()
            except (VbaError, _Signal) as exc:
                fail(win, exc)
            except RecursionError:
                fail(win, VbaError(28))
            return None
        from .macros import run_in_window
        name = self.form.name if source is self.form else source.name
        label = f"{self.form.name}: {name}_{event}"
        run_in_window(win, label, lambda _interp: out.append(fn()))
        return out[0] if out else None

    def heard(self, source, event) -> bool:
        return not self.gone and bool(self.form.handlers(source, event))

    def event(self, w, e) -> bool:
        """An event of one of the widgets; True: it goes no further."""
        try:
            face = self.watched.get(w)
        except RuntimeError:
            return False
        if face is None or self.gone:
            return False
        kind = e.type()
        c = getattr(face, "c", face)
        if kind == QEvent.FocusIn:
            self._focus_in(face, c, e)
        elif kind in (QEvent.KeyPress, QEvent.KeyRelease) and \
                w is getattr(face, "focus", None):
            return self._key(face, c, e)
        elif kind in _MOUSE:
            return self._mouse(face, c, w, e, _MOUSE[kind])
        return False

    def _focus_in(self, face, c, e):
        if self.moving or c is self.form or not c.takes_focus or \
                c is self.form.active or e.reason() in (
                    Qt.ActiveWindowFocusReason, Qt.PopupFocusReason):
            return
        self.refused = None
        if self.act(c, "Enter", c.user_focus) is False and not self.gone:
            self.refused = c
            back = self.faces.get(self.form.active)
            if back is not None:
                QTimer.singleShot(0, lambda: self.gone or
                                  self.focus(back.c))

    # keys ----------------------------------------------------------------
    def _key(self, face, c, e):
        code, shift = key_code(e), shift_state(e.modifiers())
        if e.type() == QEvent.KeyRelease:
            if code and self.heard(c, "KeyUp"):
                self.act(c, "KeyUp", lambda: c.user_keyup(code, shift))
            return False
        if code and self.heard(c, "KeyDown"):
            new = self.act(c, "KeyDown", lambda: c.user_keydown(code, shift))
            if self.gone or not new:
                return True
        if shift & 4 and self._accelerator(e):
            return True
        text = e.text()
        if len(text) == 1 and not shift & 6 and \
                self.heard(c, "KeyPress") and code not in (9, 46):
            new = self.act(c, "KeyPress", lambda: c.user_keypress(text))
            if self.gone or not new:
                return True
            if new != text and new.isprintable() and hasattr(face, "insert"):
                face.insert(new)
                return True
        return self._navigate(face, c, code, shift)

    def _navigate(self, face, c, code, shift) -> bool:
        """Tab, Return and Esc: the form's keys, not the widget's."""
        multi = c.kind == "TextBox" and c.prop("multiline")
        if code == 9 and not shift & 2:
            if multi and c.prop("tabkeybehavior"):
                return False
            self.step(c, -1 if shift & 1 else 1)
            return True
        if code == 27:
            self.act(self.form, "Click", self.form.user_escape)
            return True
        if code != 13:
            return False
        if multi and (c.prop("enterkeybehavior") or shift & 2):
            return False
        if c.kind == "CommandButton":
            self.act(c, "Click", c.user_click)
        elif not self.act(self.form, "Click", self.form.user_enter) and \
                not self.gone:
            self.step(c, 1)
        return True

    def step(self, c, way):
        """Tab: on to the next control, round at the end."""
        order = self.form.tab_order()
        if not order:
            return
        at = order.index(c) if c in order else -1 if way > 0 else 0
        to = order[(at + way) % len(order)]
        self.act(to, "Enter", to.user_focus)

    def _accelerator(self, e) -> bool:
        key = chr(e.key()).lower() if 0x20 < e.key() < 0x7F else ""
        kids = list(self.form.walk())
        for i, c in enumerate(kids):
            mark = c.prop("accelerator") if "accelerator" in c.DEFAULTS \
                else ""
            if not key or not mark or to_str(mark)[:1].lower() != key or \
                    not (c.prop("visible") and c.prop("enabled")):
                continue
            if c.kind == "Label":       # the control after it
                near = [k for k in c.parent.children if k.takes_focus and
                        k.prop("tabindex") > c.prop("tabindex")]
                if near:
                    to = min(near, key=lambda k: k.prop("tabindex"))
                    self.act(to, "Enter", to.user_focus)
            elif c.kind == "Page":
                self.act(c.parent, "Change", lambda: c.parent.user_page(
                    c.p_index()))
            else:
                self.act(c, "Click", c.user_click)
            return True
        return False

    # the mouse -----------------------------------------------------------
    def _mouse(self, face, c, w, e, event):
        name = {"MouseDbl": "DblClick"}.get(event, event)
        plain = c.kind in ("Label", "Image", "Frame", "Page", "UserForm")
        if name != "DblClick" and self.heard(c, name):
            x, y = e.x() / SCALE, e.y() / SCALE
            b = _BUTTONS.get(e.button(), 0)
            if name == "MouseMove":
                b = sum(v for k, v in _BUTTONS.items() if e.buttons() & k)
            args = (name, b, shift_state(e.modifiers()), x, y)
            self.act(c, name, (lambda: c.user_mouse(*args))
                     if hasattr(c, "user_mouse")
                     else lambda: self.form.fire(c, *args))
            if self.gone:
                return True
        if name == "DblClick":
            if self.heard(c, "DblClick") and e.button() == Qt.LeftButton:
                self.act(c, "DblClick", c.user_dblclick)
                return self.gone or plain
            return False
        if plain and name == "MouseUp" and e.button() == Qt.LeftButton and \
                w.rect().contains(e.pos()):
            if self.heard(c, "Click"):
                self.act(c, "Click", c.user_click)
            return True
        return plain                    # not the container's under it too

    # ── RefEdit: a range from the grid ───────────────────────────────
    def pick_range(self, face):
        """The form steps aside for a bar that follows the selection."""
        d = self.dialog
        self.moving = True
        d.hide()
        try:
            text = RangePicker(self.win, face.c.p_text()).pick()
        finally:
            d.show()
            d.raise_()
            d.activateWindow()
            self.moving = False
        if text is not None and not self.gone:
            self.act(face.c, "Change", lambda: face.c.user_text(text))
            face.value()


_MOUSE = {QEvent.MouseButtonPress: "MouseDown",
          QEvent.MouseButtonRelease: "MouseUp",
          QEvent.MouseMove: "MouseMove",
          QEvent.MouseButtonDblClick: "MouseDbl"}


class RangePicker(QDialog):
    """Select a range: its address, while the user drags on the grid.
    The cells cannot be edited meanwhile."""

    def __init__(self, win, text):
        super().__init__(win, Qt.Tool | Qt.WindowTitleHint |
                         Qt.WindowCloseButtonHint)
        self.win, self.loop, self.ok = win, None, False
        self.setWindowTitle("Select a range")
        lay = QHBoxLayout(self)
        lay.addWidget(QLabel("Range:"))
        self.edit = QLineEdit(to_str(text))
        self.edit.setMinimumWidth(200)
        lay.addWidget(self.edit, 1)
        ok = QPushButton("OK")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)
        self.finished.connect(self._done)

    def _done(self, code):
        self.ok = code == QDialog.Accepted
        if self.loop is not None:
            self.loop.quit()

    def _selected(self):
        s = self.win._workbook.current_sheet()
        ranges = s.table.selectedRanges() if s is not None else []
        if ranges:
            self.edit.setText(range_address(self.win, s, ranges[0]))

    def pick(self):
        sheets = self.win._workbook.all_sheets()
        was = [(s, s.table.editTriggers()) for s in sheets]
        for s in sheets:
            s.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            s.table.itemSelectionChanged.connect(self._selected)
        self.loop = QEventLoop()
        try:
            self.show()
            self.loop.exec_()
        finally:
            for s, triggers in was:
                s.table.setEditTriggers(triggers)
                s.table.itemSelectionChanged.disconnect(self._selected)
            self.deleteLater()
        return self.edit.text() if self.ok else None


def range_address(win, sheet, g) -> str:
    """``Sheet1!$A$1:$B$4``, as Excel's RefEdit writes it."""
    from .core.refs import col_index_to_letter as col_letter
    from .core.refs import quote_sheet_name
    name = quote_sheet_name(win._workbook.name_of_sheet(sheet))
    a = f"${col_letter(g.leftColumn())}${g.topRow() + 1}"
    b = f"${col_letter(g.rightColumn())}${g.bottomRow() + 1}"
    return f"{name}!{a}" + ("" if a == b else f":{b}")


__all__ = ["QtFormView", "FormDialog", "HandlerError", "RangePicker",
           "close_all", "dialog_parent", "fail", "raise_failure",
           "range_address", "showing"]
