"""Excel's "Search" box in the title bar: type what you want to do and
it lists the ribbon commands that do it (Enter runs one) and the user
guide pages that explain it (Enter opens the guide at that page).

The index is built once, lazily, from the live ribbon — every button
and every entry of the menus behind them — plus the menu bar and the
headings and text of userguide.html.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass, field

from PyQt5.QtCore import QEvent, QPoint, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAction, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QToolButton, QWidget,
)

from . import icons


@dataclass
class Entry:
    kind: str                  # "action" or "help"
    title: str                 # what the list shows
    path: str                  # "Home ▸ Number" or the guide chapter
    words: str                 # lower-case text matched against
    body: str = ""             # longer text (tip / paragraph), lower case
    action: QAction | None = None
    anchor: str = ""
    icon: object = field(default=None, repr=False)


# ── the index ───────────────────────────────────────────────────────

def _clean(text: str) -> str:
    from .ribbon import short
    return " ".join(short(text or "").replace("…", "").split())


def ribbon_entries(win) -> list[Entry]:
    """Every command reachable from the ribbon and the menu bar."""
    from . import tooltips
    out: list[Entry] = []
    seen: set[int] = set()

    def tip_text(label):
        t = tooltips.TIPS.get(label)
        return (t[1] + " " + t[2]).lower() if t else ""

    def add(act, path, label=None):
        if act is None or act.isSeparator() or id(act) in seen:
            return
        label = label or _clean(act.text())
        if not label or label.startswith("("):
            return
        seen.add(id(act))
        sub = _menu_of(act)
        if sub is not None:
            walk(sub, f"{path} ▸ {label}" if path else label)
        key = act.property("tip_key") or label
        out.append(Entry("action", label, path,
                         (label + " " + path).lower(),
                         tip_text(key) + " " + (act.toolTip() or "").lower()
                         if "<" not in (act.toolTip() or "")
                         else tip_text(key),
                         action=act, icon=act.icon()))

    def walk(menu, path):
        for a in menu.actions():
            add(a, path)

    rb = getattr(win, "_ribbon", None)
    if rb is not None:
        for i in range(rb.count()):
            tab = rb.widget(i)
            tname = rb.tabText(i)
            for b in tab.findChildren(QToolButton):
                act = b.defaultAction()
                if act is None:
                    continue
                group = _group_of(b)
                add(act, f"{tname} ▸ {group}" if group else tname)
    mb = win.menuBar() if hasattr(win, "menuBar") else None
    if mb is not None:
        for a in mb.actions():
            if a.menu() is not None:
                walk(a.menu(), _clean(a.text()))
    return out


def _menu_of(act):
    """The menu behind an action: its own, or the ribbon button's."""
    return act.menu() or act.property("ribbon_menu")


def _menu_only(act) -> bool:
    if act.menu() is not None:
        return act.receivers(act.triggered) == 0
    return bool(act.property("ribbon_menu_only"))


def _group_of(button) -> str:
    """The caption under the ribbon group holding `button`."""
    w = button.parentWidget()
    while w is not None:
        cap = w.findChild(QLabel, "RibbonCaption",
                          Qt.FindDirectChildrenOnly) if w else None
        if cap is None:
            for lab in w.findChildren(QLabel, "RibbonCaption"):
                if lab.parentWidget() is w:
                    cap = lab
                    break
        if cap is not None:
            return cap.text()
        w = w.parentWidget()
    return ""


_TAG = re.compile(r"<[^>]+>")


def guide_entries(path: str) -> list[Entry]:
    """One entry per chapter (h2) and per topic (h3) of the guide, with
    the topic's text for full-text matches."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return []
    out: list[Entry] = []
    chapter, chap_id = "", ""
    pat = re.compile(r'<(h2|h3)([^>]*)>(.*?)</\1>', re.S)
    marks = list(pat.finditer(text))
    sec_ids = [(m.start(), m.group(1)) for m in
               re.finditer(r'<section id="([^"]+)"', text)]

    def section_at(pos):
        cur = ""
        for start, sid in sec_ids:
            if start > pos:
                break
            cur = sid
        return cur

    for i, m in enumerate(marks):
        level, attrs, inner = m.group(1), m.group(2), m.group(3)
        title = _html.unescape(_TAG.sub("", inner)).strip()
        if title.lower() == "contents":
            continue
        idm = re.search(r'id="([^"]+)"', attrs)
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = _html.unescape(_TAG.sub(" ", text[m.end():end]))
        body = " ".join(body.split()).lower()
        if level == "h2":
            chapter = re.sub(r"^\d+\.\s*", "", title)
            chap_id = section_at(m.start())
            out.append(Entry("help", chapter, "User Guide",
                             chapter.lower(), body[:4000],
                             anchor=chap_id))
        else:
            out.append(Entry("help", title, f"User Guide ▸ {chapter}",
                             (title + " " + chapter).lower(), body[:4000],
                             anchor=idm.group(1) if idm else chap_id))
    return out


def score(e: Entry, q: str) -> int:
    """Higher is better; 0 means no match. Every word of the query must
    be found somewhere."""
    q = q.strip().lower()
    if not q:
        return 0
    title = e.title.lower()
    words = q.split()
    if not all(w in e.words or w in e.body for w in words):
        return 0
    s = 0
    if title == q:
        s += 400
    elif title.startswith(q):
        s += 250
    elif any(t.startswith(q) for t in re.split(r"[\s&/▸-]+", title)):
        s += 180
    elif q in title:
        s += 140
    s += sum(40 for w in words if w in e.words)
    s += sum(8 for w in words if w in e.body)
    if e.kind == "help":
        s -= 30          # commands first, as in Excel
    return max(s, 1)


def search(entries: list[Entry], q: str, limit: int = 8) -> list[Entry]:
    ranked = sorted(((score(e, q), i, e) for i, e in enumerate(entries)),
                    key=lambda t: (-t[0], t[1]))
    acts, helps, seen = [], [], set()
    for s, _i, e in ranked:
        if s <= 0:
            break
        key = (e.kind, e.title, e.path if e.kind == "help" else "")
        if key in seen:
            continue
        seen.add(key)
        (acts if e.kind == "action" else helps).append(e)
    return acts[:limit] + helps[:max(3, limit // 2)]


# ── the box ─────────────────────────────────────────────────────────

_PATH = Qt.UserRole + 1


class _RowDelegate(QStyledItemDelegate):
    """A result: its name, and under it where it lives, in grey."""

    def paint(self, p, opt, idx):
        path = idx.data(_PATH)
        if not path:
            return super().paint(p, opt, idx)
        o = QStyleOptionViewItem(opt)
        self.initStyleOption(o, idx)
        title = o.text
        o.text = ""
        st = o.widget.style()
        st.drawControl(QStyle.CE_ItemViewItem, o, p, o.widget)
        r = opt.rect.adjusted(38, 3, -8, -3)
        p.save()
        p.setPen(o.palette.text().color() if idx.data(Qt.ForegroundRole)
                 is None else idx.data(Qt.ForegroundRole).color())
        p.drawText(r, Qt.AlignLeft | Qt.AlignTop, title)
        f = QFont(o.font)
        f.setPointSizeF(max(8.0, f.pointSizeF() - 1.5))
        p.setFont(f)
        p.setPen(QColor("#767676"))
        p.drawText(r, Qt.AlignLeft | Qt.AlignBottom, path)
        p.restore()


class SearchBox(QWidget):
    """The rounded field in the green bar, and its results list."""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self._entries: list[Entry] | None = None
        self.setObjectName("TitleSearch")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(26)
        self.setMinimumWidth(220)
        self.setMaximumWidth(340)
        self.setStyleSheet("""
            QWidget#TitleSearch { background: rgba(255,255,255,0.22);
                border-radius: 6px; }
            QWidget#TitleSearch[focused="true"] { background: #ffffff; }
            QLineEdit { border: none; background: transparent;
                color: #ffffff; font-size: 12px; }
            QLineEdit[focused="true"] { color: #1f1f1f; }
        """)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 0, 6, 0)
        h.setSpacing(4)
        self.glass = QLabel()
        h.addWidget(self.glass)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Search (⌥Q)" if _mac()
                                     else "Search (Alt+Q)")
        self.edit.setClearButtonEnabled(True)
        h.addWidget(self.edit, 1)
        self._set_focused(False)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._update)
        self.edit.returnPressed.connect(self._run_current)

        self.popup = QListWidget(self)
        self.popup.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint)
        self.popup.setAttribute(Qt.WA_ShowWithoutActivating)
        self.popup.setFocusPolicy(Qt.NoFocus)
        self.popup.setIconSize(QSize(18, 18))
        self.popup.setStyleSheet("""
            QListWidget { background: #ffffff; border: 1px solid #c8c8c8;
                outline: none; padding: 4px 0; font-size: 12px; }
            QListWidget::item { padding: 2px 10px; color: #1f1f1f; }
            QListWidget::item:selected { background: #e1efe6;
                color: #1f1f1f; }
            QListWidget::item:disabled { color: #217346;
                font-weight: bold; padding-top: 8px; }
        """)
        self.popup.itemClicked.connect(self._run_item)
        self.popup.setItemDelegate(_RowDelegate(self.popup))

        sc = QAction(win)
        sc.setShortcuts(["Alt+Q", "Ctrl+Alt+Q"])
        sc.setShortcutContext(Qt.ApplicationShortcut)
        sc.triggered.connect(self.focus_search)
        win.addAction(sc)

    # look
    def _set_focused(self, on: bool) -> None:
        for w in (self, self.edit):
            w.setProperty("focused", "true" if on else "false")
            w.style().unpolish(w)
            w.style().polish(w)
        self.glass.setPixmap(icons.themed_icon(
            "mdi.magnify", color="#444444" if on else "#ffffff"
        ).pixmap(16, 16))

    def set_collapsible(self, button) -> None:
        """Show only *button* (a round magnifier) until it is clicked or
        Alt+Q is pressed, as Excel does; fold back when focus leaves."""
        self._button = button
        button.clicked.connect(self.focus_search)
        self.hide()

    def _collapse(self) -> None:
        button = getattr(self, "_button", None)
        try:
            if button is None or self.edit.hasFocus():
                return
            self.hide()
            button.show()
        except RuntimeError:              # closing down
            pass

    def focus_search(self) -> None:
        button = getattr(self, "_button", None)
        if button is not None and not self.isVisible():
            button.hide()
            self.show()
        self.edit.setFocus(Qt.ShortcutFocusReason)
        self.edit.selectAll()

    # index
    def entries(self) -> list[Entry]:
        if self._entries is None:
            from . import resources
            self._entries = (ribbon_entries(self.win)
                             + guide_entries(
                                 resources.package_file("userguide.html")))
        return self._entries

    # results
    def _update(self, text: str) -> None:
        self.popup.clear()
        q = text.strip()
        if not q:
            self.popup.hide()
            return
        found = search(self.entries(), q)
        acts = [e for e in found if e.kind == "action"]
        helps = [e for e in found if e.kind == "help"]
        if acts:
            self._header("Actions")
            for e in acts:
                self._row(e, e.icon, f"{e.title}", e.path)
        if helps:
            self._header("Help")
            for e in helps:
                self._row(e, icons.themed_icon("mdi.help-circle-outline",
                                               color="#217346"),
                          e.title, e.path)
        self._header("Get help on “%s”" % q, selectable=True)
        last = self.popup.item(self.popup.count() - 1)
        last.setData(Qt.UserRole, Entry("help", q, "User Guide",
                                        q.lower(), anchor=""))
        last.setIcon(icons.themed_icon("mdi.book-open-variant",
                                       color="#217346"))
        self._select_first()
        self._show_popup()

    def _header(self, text: str, selectable: bool = False) -> None:
        it = QListWidgetItem(text)
        if not selectable:
            it.setFlags(Qt.NoItemFlags)
        self.popup.addItem(it)

    def _row(self, e: Entry, icon, title: str, path: str) -> None:
        it = QListWidgetItem(title)
        if icon is not None and not icon.isNull():
            it.setIcon(icon)
        it.setData(Qt.UserRole, e)
        it.setData(_PATH, path)
        it.setSizeHint(QSize(0, 38))
        if e.action is not None and not e.action.isEnabled():
            it.setForeground(QColor("#9a9a9a"))
        self.popup.addItem(it)

    def _selectable(self):
        return [i for i in range(self.popup.count())
                if self.popup.item(i).flags() & Qt.ItemIsEnabled]

    def _select_first(self) -> None:
        rows = self._selectable()
        if rows:
            self.popup.setCurrentRow(rows[0])

    def _move(self, step: int) -> None:
        rows = self._selectable()
        if not rows:
            return
        cur = self.popup.currentRow()
        pos = rows.index(cur) if cur in rows else -1
        self.popup.setCurrentRow(rows[(pos + step) % len(rows)])

    def _show_popup(self) -> None:
        width = max(self.width(), 360)
        rows = sum(self.popup.sizeHintForRow(i) or 20
                   for i in range(self.popup.count()))
        self.popup.resize(width, min(rows + 12, 520))
        at = self.mapToGlobal(QPoint(self.width() - width, self.height() + 2))
        self.popup.move(at)
        self.popup.show()
        self.popup.raise_()

    def _run_current(self) -> None:
        it = self.popup.currentItem()
        if it is not None and self.popup.isVisible():
            self._run_item(it)

    def _run_item(self, it) -> None:
        e = it.data(Qt.UserRole)
        if not isinstance(e, Entry):
            return
        self.popup.hide()
        self.edit.clear()
        self.edit.clearFocus()
        if e.kind == "action" and e.action is not None:
            if _menu_of(e.action) is not None and _menu_only(e.action):
                _menu_of(e.action).exec_(self.mapToGlobal(
                    QPoint(0, self.height())))
            elif e.action.isEnabled():
                e.action.trigger()
            return
        open_guide(self.win, e.anchor, e.title if not e.anchor else "")

    # keys and focus
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.FocusIn:
            self._set_focused(True)
        elif t == QEvent.FocusOut:
            try:
                self._set_focused(False)
                self.popup.hide()
                QTimer.singleShot(200, self._collapse)
            except RuntimeError:          # closing down
                pass
        elif t == QEvent.KeyPress:
            k = ev.key()
            if k == Qt.Key_Down:
                self._move(1)
                return True
            if k == Qt.Key_Up:
                self._move(-1)
                return True
            if k == Qt.Key_Escape:
                self.popup.hide()
                self.edit.clear()
                self.edit.clearFocus()
                return True
        return False


def _mac() -> bool:
    import sys
    return sys.platform == "darwin"


# ── the guide window ────────────────────────────────────────────────

class GuideWindow(QMainWindow):
    """The user guide inside KherveSheet, opened at a topic."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("kSheet User Guide")
        self.resize(980, 760)
        from . import resources
        self._url = QUrl.fromLocalFile(
            resources.package_file("userguide.html"))
        try:
            from PyQt5.QtWebEngineWidgets import QWebEngineView
            self.view = QWebEngineView(self)
            self._web = True
        except Exception:
            from PyQt5.QtWidgets import QTextBrowser
            self.view = QTextBrowser(self)
            self.view.setOpenExternalLinks(True)
            self._web = False
        self.setCentralWidget(self.view)
        self._find = QLineEdit(self)
        self._find.setPlaceholderText("Find in the guide")
        self._find.returnPressed.connect(
            lambda: self.find_text(self._find.text()))
        tb = self.addToolBar("Find")
        tb.setMovable(False)
        tb.addWidget(self._find)

    def show_topic(self, anchor: str = "", text: str = "") -> None:
        url = QUrl(self._url)
        if anchor:
            url.setFragment(anchor)
        if self._web:
            self.view.load(url)
            if text:
                self.view.loadFinished.connect(
                    lambda ok, t=text: self.find_text(t))
        else:
            self.view.setSource(url)
            if anchor:
                self.view.scrollToAnchor(anchor)
            if text:
                self.find_text(text)
        self._find.setText(text)
        self.show()
        self.raise_()
        self.activateWindow()

    def find_text(self, text: str) -> None:
        if not text:
            return
        if self._web:
            self.view.findText(text)
        else:
            self.view.find(text)


def open_guide(win, anchor: str = "", text: str = "") -> None:
    g = getattr(win, "_guide_window", None)
    try:
        if g is not None:
            g.isVisible()
    except RuntimeError:
        g = None
    if g is None:
        g = GuideWindow(win)
        win._guide_window = g
    g.show_topic(anchor, text)
