"""File opens the backstage view: every page builds, its buttons run the
window's own commands, Esc and ← go back to the workbook.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def win(monkeypatch):
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w._recent_files = ["/tmp/nowhere/Recent Book.ksheet"]
    w.resize(1400, 860)
    w.show()
    yield w
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()


def _file_button(w):
    from PyQt5.QtCore import Qt
    from khervesheet.ribbon import Ribbon
    return w.findChild(Ribbon).cornerWidget(Qt.TopLeftCorner)


def _big(bs, text):
    from PyQt5.QtWidgets import QToolButton
    page, _scroll = bs.pages[bs.current]
    return next(b for b in page.findChildren(QToolButton)
                if b.text().replace("\n", " ").startswith(text))


def test_file_button_opens_the_view(win):
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    btn = _file_button(win)
    assert btn.menu() is None
    btn.click()
    bs = win._backstage
    assert bs.isVisible() and bs.current == "Home"
    assert bs.geometry().top() > 0              # under the title bar
    QTest.keyClick(bs, Qt.Key_Escape)
    assert not bs.isVisible()


def test_every_page_builds(win):
    from khervesheet import backstage
    bs = backstage.show(win)
    for page in backstage.PAGES + backstage.MORE_PAGES:
        bs.show_page(page)
        assert bs.nav[page].isChecked()
    bs.show_page("New")
    assert _big(bs, "Blank workbook")


def test_buttons_run_the_window_commands(win, monkeypatch):
    from khervesheet import backstage
    seen = []
    for name in ("_export_csv", "_export_excel", "_save_file",
                 "_open_recent", "_open_file"):
        monkeypatch.setattr(win, name,
                            lambda *a, n=name: seen.append((n,) + a))
    bs = backstage.show(win, "Export")
    _big(bs, "CSV").click()
    assert seen[-1] == ("_export_csv",) and not bs.isVisible()
    bs.open_view("Export")
    _big(bs, "Excel").click()
    assert seen[-1] == ("_export_excel",)
    bs.open_view("Home")
    bs.nav["Save"].click()
    assert seen[-1] == ("_save_file",)
    bs.open_view("Open")
    _big(bs, "Browse").click()
    assert seen[-1] == ("_open_file",)
    bs.open_view("Home")
    from PyQt5.QtWidgets import QListWidget
    page, _ = bs.pages["Home"]
    lst = page.findChild(QListWidget)
    lst.itemClicked.emit(lst.item(0))
    assert seen[-1] == ("_open_recent", "/tmp/nowhere/Recent Book.ksheet")
