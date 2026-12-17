"""Excel's green title bar: AutoSave switch, Home, Save, Undo ▾ and
Redo on the left, the document name in the middle, and Send feedback,
the coffee mug, Comments, Share and Search on the right.

On macOS the native title bar is made transparent (through the
Objective-C runtime, no extra package) so the strip takes its place
beside the window buttons; elsewhere it sits right under the title bar.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import ctypes
import os
import sys

from PyQt5.QtCore import (
    QEvent, QObject, QRectF, QSettings, QSize, Qt, QTimer, pyqtSignal,
)
from PyQt5.QtGui import QColor, QCursor, QPainter
from PyQt5.QtWidgets import (
    QAbstractButton, QHBoxLayout, QLabel, QMenu, QToolBar, QToolButton,
    QWidget,
)

from . import icons

GREEN = "#217346"
_H = 38
_MAC_LIGHTS = 78         # room for the window's close / minimise / zoom


def _white(name: str):
    try:
        import qtawesome as qta
        return qta.icon(name, color="#ffffff",
                        color_disabled=QColor(255, 255, 255, 110))
    except Exception:
        return icons.themed_icon(name, color="#ffffff")


class _Switch(QAbstractButton):
    """Excel's little on/off switch (white outline, white knob)."""
    toggledByUser = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(34, 18)
        self.clicked.connect(lambda: self.toggledByUser.emit(
            self.isChecked()))

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isChecked()
        p.setPen(QColor("#ffffff"))
        p.setBrush(QColor("#ffffff") if on else Qt.NoBrush)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.right() - d - 3 if on else r.left() + 3
        p.setPen(Qt.NoPen)
        from . import theme
        p.setBrush(QColor(theme.c("title")) if on else QColor("#ffffff"))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class ExcelTitleBar(QWidget):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setObjectName("ExcelTitleBar")
        self.setFixedHeight(_H)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._style()
        h = QHBoxLayout(self)
        h.setContentsMargins(_MAC_LIGHTS if sys.platform == "darwin" else 8,
                             0, 8, 0)
        h.setSpacing(4)

        # AutoSave
        lab = QLabel("AutoSave")
        f = lab.font()
        f.setPointSize(12)
        lab.setFont(f)
        h.addWidget(lab)
        self.autosave = _Switch()
        self.autosave.setToolTip(
            "AutoSave: save the workbook a few seconds after each change")
        self.autosave.setChecked(
            QSettings("KherveSheet", "KherveSheet").value(
                "autosave", False, type=bool))
        self.autosave.toggledByUser.connect(self._on_autosave)
        h.addWidget(self.autosave)
        h.addSpacing(6)

        home = QMenu(self)
        home.addAction(_icon("mdi.file-outline"), "New", win._new_workbook)
        home.addAction(_icon("mdi.folder-open-outline"), "Open…",
                       win._open_file)
        self._recent = home.addMenu("Recent")
        self._recent.aboutToShow.connect(self._fill_recent)
        self.home = self._btn("mdi.home-outline", "Home", menu=home)
        self.save = self._btn("mdi.content-save-outline", "Save (Ctrl+S)",
                              win._save_file)
        stack = win._undo_stack
        self.undo = self._btn("mdi.undo", "Undo", stack.undo)
        undo_list = QMenu(self)
        undo_list.aboutToShow.connect(lambda: self._fill_undo(undo_list))
        self.undo_more = self._btn("mdi.chevron-down", "Undo history",
                                   menu=undo_list, small=True)
        self.redo = self._btn("mdi.redo", "Redo", stack.redo)
        for b in (self.home, self.save, self.undo, self.undo_more,
                  self.redo):
            h.addWidget(b)
        stack.canUndoChanged.connect(self._sync_undo)
        stack.canRedoChanged.connect(self._sync_undo)
        self._sync_undo()

        h.addStretch(1)
        # Centred on the whole window, as in Excel (placed in resizeEvent).
        self.title = QLabel("", self)
        tf = self.title.font()
        tf.setPointSize(13)
        self.title.setFont(tf)
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)

        # Send feedback and the coffee mug (as in kSlide and kTeX), then
        # Excel's order: Comments, Share, and a round search button that
        # opens the search field.
        from . import __version__
        from .feedback import (FEEDBACK_EMAIL, coffee_icon, send_feedback,
                               show_coffee)
        self.feedback = QToolButton()
        self.feedback.setObjectName("TitleFeedback")
        self.feedback.setText("Send feedback")
        self.feedback.setToolTip(f"Email your feedback to {FEEDBACK_EMAIL}")
        self.feedback.setFocusPolicy(Qt.NoFocus)
        self.feedback.setFixedHeight(24)
        self.feedback.clicked.connect(lambda: send_feedback(__version__))
        h.addWidget(self.feedback)
        self.coffee = QToolButton()
        self.coffee.setObjectName("TitleCoffee")
        self.coffee.setIcon(coffee_icon("#ffffff"))   # white lines on green
        self.coffee.setIconSize(QSize(24, 24))
        self.coffee.setFixedSize(30, 30)
        self.coffee.setToolTip(
            "Buy me a coffee: support kSheet (shows a QR code)")
        self.coffee.setFocusPolicy(Qt.NoFocus)
        self.coffee.clicked.connect(lambda: show_coffee(self.window()))
        h.addWidget(self.coffee)
        h.addSpacing(4)
        from .comments_pane import toggle as toggle_comments
        self.comments = QToolButton()
        self.comments.setObjectName("TitleComments")
        self.comments.setIcon(_white("mdi.message-outline"))
        self.comments.setIconSize(QSize(22, 22))
        self.comments.setFocusPolicy(Qt.NoFocus)
        self.comments.setFixedSize(34, 30)
        self.comments.clicked.connect(lambda: toggle_comments(win))
        h.addWidget(self.comments)
        h.addSpacing(6)
        self.share = QToolButton()
        self.share.setObjectName("TitleShare")
        self.share.setText("Share  \u2304")
        from . import theme
        self.share.setIcon(_icon("mdi.export-variant",
                                 "#f0f0f0" if theme.is_dark()
                                 else "#1f1f1f"))
        self.share.setIconSize(QSize(20, 20))
        self.share.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.share.setFocusPolicy(Qt.NoFocus)
        self.share.setFixedHeight(30)
        live = _find_menu(win, "File", "Live Sharing")
        if live is not None:
            self.share.setMenu(live)
            self.share.setPopupMode(QToolButton.InstantPopup)
        else:
            self.share.setEnabled(False)
        h.addWidget(self.share)
        h.addSpacing(8)
        from .title_search import SearchBox
        self.search = SearchBox(win, self)
        h.addWidget(self.search)
        self.search_btn = QToolButton()
        self.search_btn.setObjectName("TitleSearchButton")
        self.search_btn.setIcon(_white("mdi.magnify"))
        self.search_btn.setIconSize(QSize(20, 20))
        self.search_btn.setFocusPolicy(Qt.NoFocus)
        self.search_btn.setFixedSize(32, 32)
        h.addWidget(self.search_btn)
        self.search.set_collapsible(self.search_btn)
        self._help_tips()

        # AutoSave: save a moment after the last change.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(2500)
        self._timer.timeout.connect(self._autosave_now)
        stack.indexChanged.connect(lambda _i: self._changed())

    # ── widgets ─────────────────────────────────────────────────────
    def _style(self) -> None:
        from . import theme
        dark = theme.is_dark()
        title = theme.c("title")
        pill = "#3c3c3c" if dark else "#d4e6da"
        pill_hover = "#4a4a4a" if dark else "#e6f1ea"
        pill_text = "#f0f0f0" if dark else "#1f1f1f"
        pill_edge = "rgba(255,255,255,0.3)" if dark else \
            "rgba(255,255,255,0.9)"
        self.setStyleSheet(f"""
            QWidget#ExcelTitleBar {{ background: {title}; }}
            QLabel {{ color: #ffffff; background: transparent; }}
            QToolButton {{ border: none; padding: 3px; border-radius: 4px;
                           color: #ffffff; background: transparent; }}
            QToolButton:hover {{ background: rgba(255,255,255,0.18); }}
            QToolButton:disabled {{ color: rgba(255,255,255,0.5); }}
            QToolButton::menu-indicator {{ image: none; }}
            QToolButton#TitleShare {{ background: {pill};
                color: {pill_text}; font-size: 14px;
                border: 1px solid {pill_edge};
                padding: 2px 6px 2px 10px; border-radius: 15px; }}
            QToolButton#TitleShare:hover {{ background: {pill_hover}; }}
            QToolButton#TitleShare::menu-indicator {{ image: none; }}
            QToolButton#TitleFeedback {{
                border: 1px solid rgba(255,255,255,0.67);
                border-radius: 11px; padding: 1px 10px; font-size: 12px; }}
            QToolButton#TitleCoffee {{ border-radius: 15px; }}
            QToolButton#TitleSearchButton {{ border-radius: 16px;
                border: 1px solid rgba(255,255,255,0.35);
                background: rgba(0,0,0,0.06); }}
            QToolButton#TitleSearchButton:hover {{
                background: rgba(255,255,255,0.18); }}
        """)

    def restyle(self) -> None:
        """Follow a switch between the light and dark themes."""
        from . import theme
        self._style()
        self.share.setIcon(_icon("mdi.export-variant",
                                 "#f0f0f0" if theme.is_dark()
                                 else "#1f1f1f"))
        self.autosave.update()
        tb = getattr(self, "_toolbar", None)
        if tb is not None:
            tb.setStyleSheet(_toolbar_qss())
        # Recolour the native bar only once the window has one (a window
        # still being built, or the offscreen test platform, has none).
        from PyQt5.QtGui import QGuiApplication
        if (sys.platform == "darwin" and self.win.isVisible()
                and QGuiApplication.platformName() == "cocoa"):
            _mac_unified_title(self.win)

    def _help_tips(self) -> None:
        """The same long hover help as the ribbon buttons."""
        from .tooltips import tip_for
        for w, key, sc in (
                (self.autosave, "AutoSave", ""),
                (self.home, "Home", ""),
                (self.save, "Save", "Ctrl+S"),
                (self.undo, "Undo", "Ctrl+Z"),
                (self.undo_more, "Undo history", ""),
                (self.redo, "Redo", "Ctrl+Y"),
                (self.search.edit, "Search", "Alt+Q"),
                (self.search_btn, "Search", "Alt+Q"),
                (self.share, "Share", ""),
                (self.comments, "Comments", "")):
            tip = tip_for(key, sc)
            if tip:
                w.setToolTip(tip)

    def _btn(self, icon, tip, slot=None, menu=None, small=False):
        b = QToolButton()
        b.setIcon(_white(icon))
        b.setIconSize(QSize(12, 12) if small else QSize(20, 20))
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.NoFocus)
        b.setAutoRaise(True)
        if menu is not None:
            b.setMenu(menu)
            b.setPopupMode(QToolButton.InstantPopup)
        if slot is not None:
            b.clicked.connect(slot)
        return b

    def set_title(self, name: str) -> None:
        self.title.setText(name)
        self._place_title()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place_title()

    def _place_title(self) -> None:
        w = self.title.sizeHint().width() + 20
        self.title.setGeometry((self.width() - w) // 2, 0, w, self.height())
        self.title.lower()

    def _sync_undo(self, *_):
        try:
            st = self.win._undo_stack
            can_undo, can_redo = st.canUndo(), st.canRedo()
        except RuntimeError:              # window closing
            return
        self.undo.setEnabled(can_undo)
        self.undo_more.setEnabled(can_undo)
        self.redo.setEnabled(can_redo)

    def _fill_undo(self, menu: QMenu) -> None:
        """Excel's Undo ▾: the last changes, newest first; picking one
        undoes back to (and including) it."""
        menu.clear()
        st = self.win._undo_stack
        for i in range(st.index() - 1, max(-1, st.index() - 16), -1):
            menu.addAction(st.text(i) or "Change",
                           lambda i=i: st.setIndex(i))

    def _fill_recent(self) -> None:
        self._recent.clear()
        paths = QSettings("KherveSheet", "KherveSheet").value(
            "recent_files", []) or []
        if isinstance(paths, str):
            paths = [paths]
        for p in paths[:10]:
            self._recent.addAction(os.path.basename(p),
                                   lambda p=p: self.win._open_recent(p))
        if not paths:
            self._recent.addAction("(no recent workbooks)").setEnabled(False)

    # ── AutoSave ────────────────────────────────────────────────────
    def _on_autosave(self, on: bool) -> None:
        if on and not self.win._current_file:
            # Like Excel: AutoSave needs a saved file — ask for a name.
            if not self.win._save_file_as():
                self.autosave.setChecked(False)
                on = False
        QSettings("KherveSheet", "KherveSheet").setValue("autosave", on)

    def _changed(self) -> None:
        if self.autosave.isChecked() and self.win._current_file:
            self._timer.start()

    def _autosave_now(self) -> None:
        path = self.win._current_file or ""
        if (self.autosave.isChecked() and path.lower().endswith(
                (".ksheet", ".csv"))
                and not self.win._undo_stack.isClean()):
            self.win._save_file()

    # ── window dragging (the strip replaces the title bar) ─────────
    def toggle_zoom(self) -> None:
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()


class _DragFilter(QObject):
    """Drag the window from any empty part of the strip; double-click
    there zooms.

    Installed on the strip, on its non-interactive children (labels,
    plain containers) and on the QToolBar holding it, so a press is
    caught wherever it lands, not only when it bubbles up to the strip.
    Buttons and the search field are left alone.

    The window follows the mouse in Qt. AppKit's own drag
    (performWindowDragWithEvent:) cannot be started from here: Qt 5 on
    the Mac queues mouse events, so when the press reaches a widget
    [NSApp currentEvent] is already a later event (mouse-up, -exited,
    -dragged) and the native drag never starts; and Qt 5.15 has no
    startSystemMove on the Mac."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self._offset = None
        # The window follows the cursor on a steady ~60 Hz tick, not on
        # each mouse-move event: Qt 5 on the Mac delivers moves late and
        # in bursts while the window moves, so following them made the
        # drag shake and stutter.
        self._tick = QTimer(self)
        self._tick.setInterval(15)
        self._tick.timeout.connect(self._follow)

    def _start(self) -> None:
        self._offset = QCursor.pos() - self.bar.win.pos()
        self._tick.start()

    def _stop(self) -> None:
        self._offset = None
        self._tick.stop()

    def _follow(self) -> None:
        from PyQt5.QtWidgets import QApplication
        win = self.bar.win
        if (self._offset is None or win.isMaximized()
                or not QApplication.mouseButtons() & Qt.LeftButton):
            self._stop()
            return
        to = QCursor.pos() - self._offset
        if to != win.pos():
            win.move(to)

    def watch(self, obj) -> None:
        obj.installEventFilter(self)

    def _in_search(self, obj, ev) -> bool:
        search = self.bar.search
        w = obj
        if obj is self.bar or obj is getattr(self.bar, "_toolbar", None):
            w = obj.childAt(ev.pos())
        while w is not None:
            if w is search:
                return True
            w = w.parentWidget()
        return False

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            if self._in_search(obj, ev):
                self.bar.search.focus_search()
                return True
            self._stop()
            if sys.platform == "darwin" and _mac_native_drag(self.bar.win):
                return True
            wh = self.bar.win.windowHandle()
            if (sys.platform != "darwin" and wh is not None
                    and hasattr(wh, "startSystemMove")
                    and wh.startSystemMove()):
                return True
            self._start()
            return True
        if t == QEvent.MouseMove and self._offset is not None:
            return True
        if t == QEvent.MouseButtonRelease and self._offset is not None:
            self._follow()
            self._stop()
            return True
        if (t == QEvent.MouseButtonDblClick
                and ev.button() == Qt.LeftButton):
            if self._in_search(obj, ev):
                return False
            self._stop()
            self.bar.toggle_zoom()
            return True
        return False


def _icon(name, color=""):
    return icons.themed_icon(name, color=color)


def _find_menu(win, *path):
    from .ribbon import short
    m = next((a.menu() for a in win.menuBar().actions()
              if a.menu() and short(a.text()) == path[0]), None)
    for name in path[1:]:
        if m is None:
            return None
        m = next((a.menu() for a in m.actions()
                  if a.menu() and short(a.text()) == name), None)
    return m


def _toolbar_qss() -> str:
    from . import theme
    return ("QToolBar#ExcelTitleToolBar { padding: 0; margin: 0;"
            f" border: none; spacing: 0; background: {theme.c('title')}; }}")


def install(win) -> ExcelTitleBar:
    """Put the strip above the ribbon; on macOS, under the window's own
    buttons in place of its title bar."""
    bar = ExcelTitleBar(win)
    tb = QToolBar("Title", win)
    tb.setObjectName("ExcelTitleToolBar")
    tb.setMovable(False)
    tb.setFloatable(False)
    tb.setStyleSheet(_toolbar_qss())
    tb.addWidget(bar)
    bar._toolbar = tb
    drag = _DragFilter(bar)
    bar._drag_filter = drag
    for w in [tb, bar] + bar.findChildren(QWidget):
        if w is tb or w is bar or not (
                w.isWindow() or isinstance(w, (QAbstractButton, QMenu))
                or drag._in_search(w, None)):
            drag.watch(w)
    win.addToolBar(Qt.TopToolBarArea, tb)
    win.addToolBarBreak(Qt.TopToolBarArea)
    win._title_bar = bar
    if sys.platform == "darwin":
        win.installEventFilter(_ShowHook(win))
    return bar


class _ShowHook(QObject):
    """Keep the native title bar merged with the green one.

    The first merge waits for the window's first real show (earlier,
    AppKit keeps the bar opaque; a window never shown, as in tests, is
    not touched). After that Qt turns the bar opaque white again each
    time the main window re-lays itself out (its unified-toolbar code
    resets ``titlebarAppearsTransparent``) — opening a file, New, leaving
    full screen — so after those events the bar is checked and merged
    again if needed."""

    _EVENTS = (QEvent.Show, QEvent.LayoutRequest, QEvent.Resize,
               QEvent.WindowStateChange, QEvent.WindowActivate)

    def __init__(self, win):
        super().__init__(win)
        self._pending = False

    def eventFilter(self, obj, ev):
        if obj.isWindow() and ev.type() in self._EVENTS \
                and not self._pending:
            from PyQt5.QtGui import QGuiApplication
            if QGuiApplication.platformName() == "cocoa":
                self._pending = True
                QTimer.singleShot(0, lambda: self._check(obj))
        return False

    def _check(self, win):
        self._pending = False
        try:
            if _is_transparent(win) is not True:
                _merge_if_alive(win)
        except RuntimeError:              # window gone
            pass


def _is_transparent(win):
    """Whether the native title bar is see-through (None if unknown)."""
    from PyQt5 import sip
    if sip.isdeleted(win) or not win.isVisible():
        return None
    try:
        objc, fn, sel = _objc()
        view = ctypes.c_void_p(int(win.winId()))
        window = fn(ctypes.c_void_p)(view, sel("window"))
        if not window:
            return None
        return bool(fn(ctypes.c_bool)(window,
                                      sel("titlebarAppearsTransparent")))
    except Exception:
        return None


def _objc():
    import ctypes.util
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value

    def fn(res, *args):
        return ctypes.CFUNCTYPE(res, ctypes.c_void_p, ctypes.c_void_p,
                                *args)(send)

    def sel(n):
        return objc.sel_registerName(n.encode())
    return objc, fn, sel


class _NSPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def _mac_native_drag(win) -> bool:
    """Hand the drag to macOS ([NSWindow performWindowDragWithEvent:]),
    which moves the window smoothly, snaps and crosses Spaces, as a real
    title bar does. Qt 5 delivers the press late, so [NSApp currentEvent]
    is no longer the mouse-down; a mouse-down at the cursor is made
    instead. Only while the left button is still held. False if it could
    not start (the window then follows the cursor in Qt)."""
    from PyQt5.QtGui import QGuiApplication
    if QGuiApplication.platformName() != "cocoa":
        return False
    try:
        objc, fn, sel = _objc()
        NSEvent = objc.objc_getClass(b"NSEvent")
        if not fn(ctypes.c_ulong)(NSEvent, sel("pressedMouseButtons")) & 1:
            return False
        view = ctypes.c_void_p(int(win.winId()))
        window = fn(ctypes.c_void_p)(view, sel("window"))
        if not window:
            return False
        loc = fn(_NSPoint)(window, sel("mouseLocationOutsideOfEventStream"))
        number = fn(ctypes.c_long)(window, sel("windowNumber"))
        info = fn(ctypes.c_void_p)(objc.objc_getClass(b"NSProcessInfo"),
                                   sel("processInfo"))
        now = fn(ctypes.c_double)(info, sel("systemUptime"))
        make = fn(ctypes.c_void_p, ctypes.c_ulong, _NSPoint, ctypes.c_ulong,
                  ctypes.c_double, ctypes.c_long, ctypes.c_void_p,
                  ctypes.c_long, ctypes.c_long, ctypes.c_float)
        # NSEventTypeLeftMouseDown = 1
        event = make(NSEvent, sel("mouseEventWithType:location:"
                                  "modifierFlags:timestamp:windowNumber:"
                                  "context:eventNumber:clickCount:pressure:"),
                     1, loc, 0, now, number, None, 0, 1, 1.0)
        if not event:
            return False
        fn(None, ctypes.c_void_p)(window, sel("performWindowDragWithEvent:"),
                                  event)
        return True
    except Exception:
        return False


def _merge_if_alive(win) -> None:
    from PyQt5 import sip
    if sip.isdeleted(win) or not win.isVisible():
        return
    _mac_unified_title(win)


def _mac_unified_title(win) -> None:
    """Transparent, title-less native bar with the content beneath it,
    and the window background in Excel green."""
    try:
        objc, fn, sel = _objc()
        view = ctypes.c_void_p(int(win.winId()))
        window = fn(ctypes.c_void_p)(view, sel("window"))
        if not window:
            return
        fn(None, ctypes.c_bool)(window, sel("setTitlebarAppearsTransparent:"),
                                True)
        fn(None, ctypes.c_long)(window, sel("setTitleVisibility:"), 1)
        mask = fn(ctypes.c_ulong)(window, sel("styleMask"))
        fn(None, ctypes.c_ulong)(window, sel("setStyleMask:"),
                                 mask | (1 << 15))   # full-size content
        from . import theme
        c = QColor(theme.c("title"))
        ns_color = fn(ctypes.c_void_p, ctypes.c_double, ctypes.c_double,
                      ctypes.c_double, ctypes.c_double)(
            objc.objc_getClass(b"NSColor"),
            sel("colorWithSRGBRed:green:blue:alpha:"),
            c.redF(), c.greenF(), c.blueF(), 1.0)
        fn(None, ctypes.c_void_p)(window, sel("setBackgroundColor:"),
                                  ns_color)
    except Exception:                    # never block start-up on this
        pass
