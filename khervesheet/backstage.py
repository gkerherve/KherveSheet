"""Excel's File tab: the backstage view, as kSlide has it.

Clicking File covers the window under the green title bar: a green
column at the left — ← back, Home, New, Open, Info, Save, Save As,
Print, Share, Export, Close — and the page of the chosen one beside it.
Save, Save As, Print and Close act at once; the others show a page of
big buttons. Esc or ← goes back to the workbook.

It only arranges the window's own commands and holds no state of the
workbook; the window builds it the first time File is clicked.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import os
import time

from PyQt5.QtCore import QEvent, QObject, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout,
    QWidget,
)

from . import backstage_icons, example_icons

PAGES = ("Home", "New", "Open", "Info")
ACTIONS = ("Save", "Save As", "Print")
MORE_PAGES = ("Share", "Export")
GREEN = "#217346"

#: Template folder → the Examples tab's icon for its family.
_TEMPLATE_ICON = {
    "Business": "business", "Finance": "finance", "Planners": "everyday",
    "Science": "science", "Math": "maths", "Analysis": "data",
    "Data Processing": "data", "Daily Life": "everyday",
    "Education": "exercises", "Reference": "worked",
}


class _Column(QWidget):
    """The green column down the left."""

    def __init__(self, colour: str, parent=None) -> None:
        super().__init__(parent)
        self.colour = QColor(colour)
        self.setFixedWidth(200)
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), self.colour)
        p.end()


def _nav_button(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.setObjectName("BackstageNav")
    return b


def _big(icon, text: str, slot, tip: str = "") -> QToolButton:
    b = QToolButton()
    b.setObjectName("BackstageBig")
    if icon is not None:
        b.setIcon(icon)
    b.setIconSize(QSize(40, 40))
    b.setText(text.replace("&", "&&"))
    b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    b.setFixedSize(QSize(150, 104))
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip or text.replace("\n", " "))
    b.clicked.connect(lambda _=False: slot())
    return b


def _heading(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("BackstageHeading")
    return lab


def _sub(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("BackstageSub")
    lab.setWordWrap(True)
    return lab


class _Grid(QWidget):
    """Big buttons in rows of *cols*."""

    def __init__(self, buttons: list, cols: int = 5) -> None:
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(10)
        buttons = [b for b in buttons if b is not None]
        for i, b in enumerate(buttons):
            g.addWidget(b, i // cols, i % cols)
        g.setColumnStretch(cols, 1)


def _greeting() -> str:
    h = time.localtime().tm_hour
    return ("Good morning" if h < 12 else
            "Good afternoon" if h < 18 else "Good evening")


def templates(base: str | None) -> list:
    """(category, [(name, path), …]) of the shipped templates."""
    if not base:
        return []
    tdir = os.path.join(base, "templates")
    if not os.path.isdir(tdir):
        return []
    out = []
    for cat in sorted(os.listdir(tdir)):
        cdir = os.path.join(tdir, cat)
        if not os.path.isdir(cdir):
            continue
        files = sorted(f for f in os.listdir(cdir)
                       if f.lower().endswith(".ksheet"))
        if files:
            out.append((cat, [(os.path.splitext(f)[0],
                               os.path.join(cdir, f)) for f in files]))
    return out


class Backstage(QWidget):
    """The File view over the window *win* (a MainWindow)."""

    closed = pyqtSignal()

    def __init__(self, win) -> None:
        super().__init__(win)
        self.win = win
        self.setObjectName("Backstage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        col = _Column(GREEN)
        cv = QVBoxLayout(col)
        cv.setContentsMargins(0, 8, 0, 12)
        cv.setSpacing(0)
        back = QPushButton("←")
        back.setObjectName("BackstageBack")
        back.setToolTip("Back to the workbook (Esc)")
        back.setCursor(Qt.PointingHandCursor)
        back.setFocusPolicy(Qt.NoFocus)
        back.clicked.connect(self.close_view)
        cv.addWidget(back)
        cv.addSpacing(8)
        self.nav: dict = {}
        for name in PAGES:
            self._nav(cv, name, page=True)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,90);")
        cv.addSpacing(8)
        cv.addWidget(line)
        cv.addSpacing(8)
        for name in ACTIONS:
            self._nav(cv, name, page=False)
        for name in MORE_PAGES:
            self._nav(cv, name, page=True)
        self._nav(cv, "Close", page=False)
        cv.addStretch(1)
        h.addWidget(col)
        self.stack = QStackedWidget()
        self.pages: dict = {}
        for name in PAGES + MORE_PAGES:
            page = QWidget()
            page.setObjectName("BackstagePage")
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
            self.pages[name] = (page, scroll)
            QVBoxLayout(page).setContentsMargins(40, 28, 40, 28)
        h.addWidget(self.stack, 1)
        self.current = "Home"
        self.hide()
        win.installEventFilter(_Follow(self))

    def _nav(self, lay, name: str, page: bool) -> None:
        b = _nav_button(name)
        b.setCheckable(page)
        if page:
            b.clicked.connect(lambda _=False, n=name: self.show_page(n))
        else:
            b.clicked.connect(lambda _=False, n=name: self._act(n))
        lay.addWidget(b)
        self.nav[name] = b

    # ── showing ────────────────────────────────────────────────────
    def _restyle(self) -> None:
        from . import theme
        dark = theme.is_dark()
        bg = "#1f1f1f" if dark else "#ffffff"
        text = "#f0f0f0" if dark else "#242424"
        accent = "#5fb37b" if dark else GREEN
        self.setStyleSheet(f"""
            QWidget#Backstage {{ background: {bg}; }}
            QWidget#BackstagePage, QWidget#BackstagePage QWidget {{
                background: {bg}; color: {text}; }}
            QScrollArea {{ background: {bg}; border: none; }}
            QPushButton#BackstageNav {{
                color: #ffffff; background: transparent; border: none;
                text-align: left; padding: 9px 22px; font-size: 14px; }}
            QPushButton#BackstageNav:hover {{
                background: rgba(255, 255, 255, 40); }}
            QPushButton#BackstageNav:checked {{
                background: rgba(0, 0, 0, 55); font-weight: 600; }}
            QPushButton#BackstageBack {{
                color: #ffffff; background: transparent; border: none;
                font-size: 22px; padding: 10px 18px; text-align: left; }}
            QPushButton#BackstageBack:hover {{
                background: rgba(255, 255, 255, 40); }}
            QToolButton#BackstageBig {{
                border: 1px solid rgba(128, 128, 128, 70);
                border-radius: 6px; padding: 6px; font-size: 12px; }}
            QToolButton#BackstageBig:hover {{
                background: rgba(128, 128, 128, 40);
                border-color: {accent}; }}
            QLabel#BackstageHeading {{ font-size: 26px; font-weight: 300;
                padding: 4px 0 10px 0; }}
            QLabel#BackstageSub {{ font-size: 15px; font-weight: 600;
                padding: 14px 0 6px 0; }}
            QLabel#BackstageKey {{ color: #8a8a8a; }}
            QListWidget#BackstageRecent {{ border: none; font-size: 13px; }}
            QListWidget#BackstageRecent::item {{ padding: 7px 4px; }}
            QListWidget#BackstageRecent::item:hover {{
                background: rgba(128, 128, 128, 40); }}
        """)

    def place(self) -> None:
        """Cover the window under the green title bar."""
        w = self.win
        top = 0
        bar = getattr(w, "_title_bar", None)
        tb = getattr(bar, "_toolbar", None) if bar is not None else None
        if tb is not None and tb.isVisible():
            top = tb.geometry().bottom() + 1
        self.setGeometry(0, top, w.width(), w.height() - top)

    def open_view(self, page: str = "Home") -> None:
        self._restyle()
        self.place()
        self.show_page(page)
        self.show()
        self.raise_()
        self.setFocus()

    def close_view(self) -> None:
        if self.isVisible():
            self.hide()
            self.closed.emit()

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.close_view()
            return
        super().keyPressEvent(ev)

    def _run(self, fn):
        """A button's slot: back to the workbook, then *fn*."""
        def go():
            self.close_view()
            fn()
        return go

    def _act(self, name: str) -> None:
        w = self.win
        {"Save": self._run(w._save_file),
         "Save As": self._run(w._save_file_as),
         "Print": self._run(w._open_print_dialog),
         "Close": self._run(w.close)}[name]()

    def show_page(self, name: str) -> None:
        self.current = name
        for n, b in self.nav.items():
            if b.isCheckable():
                b.setChecked(n == name)
        page, scroll = self.pages[name]
        lay = page.layout()
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        getattr(self, "_page_" + name.lower())(lay)
        lay.addStretch(1)
        self.stack.setCurrentWidget(scroll)

    # ── pieces ─────────────────────────────────────────────────────
    def _template_buttons(self, limit: int | None = None) -> list:
        w = self.win
        out = [_big(backstage_icons.icon("blank"), "Blank\nworkbook",
                    self._run(w._new_workbook)),
               _big(backstage_icons.icon("window"), "New\nwindow",
                    self._run(w._new_window))]
        if limit is not None:
            for cat, items in templates(w._examples_dir())[:limit]:
                name, path = items[0]
                out.append(self._template(cat, name, path))
        return out

    def _template(self, cat, name, path):
        return _big(example_icons.icon(_TEMPLATE_ICON.get(cat, "worked")),
                    _wrap(name), self._run(
                        lambda p=path: self.win._open_example_file(p)),
                    tip=f"{cat}: {name}")

    def _recent_list(self, lay, limit: int = 12) -> None:
        files = list(self.win._recent_files)[:limit]
        if not files:
            lay.addWidget(QLabel("No recent workbooks yet."))
            return
        lst = QListWidget()
        lst.setObjectName("BackstageRecent")
        for p in files:
            it = QListWidgetItem(
                backstage_icons.icon("blank"),
                f"{os.path.splitext(os.path.basename(p))[0]}    —    "
                f"{os.path.dirname(p)}")
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)
            lst.addItem(it)
        lst.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Rows are 7 px of padding above and below the text (the style).
        lay.addWidget(lst)
        lst.ensurePolished()
        row = max(lst.sizeHintForRow(0), lst.fontMetrics().height() + 18)
        lst.setFixedHeight(row * len(files) + 2 * lst.frameWidth() + 6)
        lst.itemClicked.connect(lambda it: self._run(
            lambda: self.win._open_recent(it.data(Qt.UserRole)))())

    def _live(self, name: str):
        live = getattr(self.win, "_live", None)
        if live is None:
            return None
        try:
            live._update_actions()
        except Exception:
            pass
        return getattr(live, name, None)

    def _live_button(self, icon, text, act_name):
        # Only what can be done now: Invite and Stop while sharing,
        # Share and Join while not.
        act = self._live(act_name)
        if act is None or not act.isVisible() or not act.isEnabled():
            return None
        return _big(backstage_icons.icon(icon), text, self._run(act.trigger),
                    tip=act.toolTip() or text.replace("\n", " "))

    # ── pages ──────────────────────────────────────────────────────
    def _page_home(self, lay) -> None:
        lay.addWidget(_heading(_greeting()))
        lay.addWidget(_sub("New"))
        lay.addWidget(_Grid(self._template_buttons(limit=3)))
        lay.addWidget(_sub("Recent"))
        self._recent_list(lay, 8)

    def _page_new(self, lay) -> None:
        lay.addWidget(_heading("New"))
        lay.addWidget(_Grid(self._template_buttons()))
        for cat, items in templates(self.win._examples_dir()):
            lay.addWidget(_sub(cat))
            lay.addWidget(_Grid([self._template(cat, n, p)
                                 for n, p in items]))

    def _page_open(self, lay) -> None:
        w = self.win
        lay.addWidget(_heading("Open"))
        lay.addWidget(_Grid([
            _big(backstage_icons.icon("open"), "Browse…",
                 self._run(w._open_file),
                 tip="Open a .ksheet, .xlsx or .csv file (Ctrl+O)"),
            _big(backstage_icons.icon("csv"), "Import\nText / CSV…",
                 self._run(w._import_text)),
            _big(backstage_icons.icon("xlsx"), "Import\nExcel…",
                 self._run(w._import_excel)),
            self._live_button("doc", "Open from\nKherveDOC…",
                              "kd_open_act")]))
        lay.addWidget(_sub("Recent"))
        self._recent_list(lay)

    def _info_rows(self) -> list:
        w = self.win
        path = getattr(w, "_current_file", None)
        sheets, charts = [], 0
        wb = getattr(w, "_workbook", None)
        if wb is not None:
            tabs = wb.tabs
            sheets = [tabs.tabText(i) for i in range(tabs.count())]
            charts = sum(len(getattr(s, "_charts", []))
                         for s in wb.all_sheets())
        rows = [("Workbook", os.path.basename(path) if path
                 else "Untitled (not saved yet)"),
                ("Location", os.path.dirname(path) if path else "—"),
                ("Sheets", f"{len(sheets)}: {', '.join(sheets)}"
                 if sheets else "—"),
                ("Charts", str(charts)),
                ("Changes", "All saved" if w._undo_stack.isClean()
                 else "Unsaved changes")]
        if path and os.path.exists(path):
            st = os.stat(path)
            rows.append(("Modified", time.strftime(
                "%d %b %Y %H:%M", time.localtime(st.st_mtime))))
            rows.append(("Size", f"{st.st_size / 1024:.0f} KB"))
        return rows

    def _page_info(self, lay) -> None:
        w = self.win
        lay.addWidget(_heading("Info"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(6)
        for r, (k, v) in enumerate(self._info_rows()):
            a = QLabel(k)
            a.setObjectName("BackstageKey")
            b = QLabel(v)
            b.setWordWrap(True)
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(a, r, 0, Qt.AlignTop)
            grid.addWidget(b, r, 1, Qt.AlignTop)
        grid.setColumnStretch(1, 1)
        holder = QWidget()
        holder.setLayout(grid)
        lay.addWidget(holder)
        lay.addWidget(_sub("Versions"))
        lay.addWidget(_Grid([
            _big(backstage_icons.icon("location"), "Open file\nlocation",
                 self._run(w._open_file_location)),
            _big(backstage_icons.icon("history"), "Version\nhistory…",
                 self._run(w._open_history)),
            _big(backstage_icons.icon("push"), "Push", self._run(w._vc_push),
                 tip="Send the saved versions to the Git remote"),
            _big(backstage_icons.icon("pull"), "Pull", self._run(w._vc_pull),
                 tip="Get the versions saved elsewhere from the Git remote"),
            _big(backstage_icons.icon("link"), "Configure\nremote…",
                 self._run(w._vc_configure_remote))]))

    def _page_share(self, lay) -> None:
        w = self.win
        lay.addWidget(_heading("Share"))
        live = [self._live_button("share", "Share on\nKherveDOC…",
                                  "kd_share_act"),
                self._live_button("invite", "Invite\npeople…",
                                  "invite_act"),
                self._live_button("doc", "Open from\nKherveDOC…",
                                  "kd_open_act"),
                self._live_button("network", "Share on this\nnetwork…",
                                  "share_act"),
                self._live_button("link", "Join by\nlink…", "join_act"),
                self._live_button("close", "Stop\nsharing", "stop_act")]
        if any(live):
            lay.addWidget(_sub("Edit together"))
            lay.addWidget(_Grid(live))
        lay.addWidget(_sub("Send a copy"))
        lay.addWidget(_Grid([
            _big(backstage_icons.icon("pdf"), "PDF…",
                 self._run(w._open_print_dialog),
                 tip="Print or export to PDF"),
            _big(backstage_icons.icon("xlsx"), "Excel\n(.xlsx)…",
                 self._run(w._export_excel)),
            _big(backstage_icons.icon("csv"), "CSV…",
                 self._run(w._export_csv)),
            _big(backstage_icons.icon("push"), "Push to the\nGit remote",
                 self._run(w._vc_push))]))
        lay.addWidget(_sub("AI assistants"))
        lay.addWidget(_Grid([
            _big(backstage_icons.icon("link"), "Connect to\nClaude…",
                 self._run(w._open_mcp_dialog),
                 tip="Let Claude Desktop, Claude Code or another assistant "
                     "work in this workbook")]))

    def _page_export(self, lay) -> None:
        w = self.win
        lay.addWidget(_heading("Export"))
        lay.addWidget(_Grid([
            _big(backstage_icons.icon("pdf"), "Create PDF…",
                 self._run(w._open_print_dialog),
                 tip="Opens Print, which exports to PDF"),
            _big(backstage_icons.icon("xlsx"), "Excel\n(.xlsx)…",
                 self._run(w._export_excel),
                 tip="Excel keeps everything kSheet puts in a workbook"),
            _big(backstage_icons.icon("csv"), "CSV…",
                 self._run(w._export_csv),
                 tip="The active sheet's values as comma-separated text")]))


def _wrap(name: str, width: int = 18) -> str:
    """A template name on at most two lines."""
    if len(name) <= width:
        return name
    words, lines, cur = name.split(), [], ""
    for wd in words:
        if cur and len(cur) + 1 + len(wd) > width:
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    lines.append(cur)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])[:width - 1] + "…"]
    return "\n".join(lines)


class _Follow(QObject):
    """Keep the view over the window as it is resized."""

    def __init__(self, view: Backstage) -> None:
        super().__init__(view)
        self.view = view

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and self.view.isVisible():
            self.view.place()
        return False


def show(win, page: str = "Home") -> Backstage:
    """Open the File view of *win*, building it the first time."""
    bs = getattr(win, "_backstage", None)
    if bs is None:
        bs = win._backstage = Backstage(win)
    bs.open_view(page)
    return bs
