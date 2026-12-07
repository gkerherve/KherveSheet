"""The Plot tab offers every chart kind, each with its own drawn icon; the
Examples tab opens the Examples menu's files; the AI tab is gone.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def win():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w.show()
    yield w
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()


def _tab(w, name):
    from khervesheet.ribbon import Ribbon
    rb = w.findChild(Ribbon)
    names = [rb.tabText(i) for i in range(rb.count())]
    return rb, (rb.widget(names.index(name)) if name in names else None)


def _buttons(tab):
    from PyQt5.QtWidgets import QToolButton
    return [b for b in tab.findChildren(QToolButton) if b.defaultAction()]


def test_every_kind_is_on_the_plot_tab(win):
    from khervesheet.ribbon_plot import plotted_kinds
    from khervesheet.sheet import SheetWidget
    kinds = plotted_kinds()
    assert sorted(kinds) == sorted(SheetWidget.PLOT_TYPES)
    _rb, tab = _tab(win, "Plot")
    shown = {b.defaultAction().text() for b in _buttons(tab)}
    assert set(kinds) <= shown


def test_plot_button_inserts_its_kind(win, monkeypatch):
    seen = []
    monkeypatch.setattr(win, "_insert_chart", seen.append)
    _rb, tab = _tab(win, "Plot")
    btn = next(b for b in _buttons(tab)
               if b.defaultAction().text() == "Violin")
    btn.defaultAction().trigger()
    assert seen == ["Violin"]


def test_every_extra_kind_has_a_drawn_icon():
    from khervesheet import plot_icons
    from khervesheet.core.chart_kinds import NAMES
    for kind in NAMES:
        ic = plot_icons.icon(kind)
        assert ic is not None and not ic.pixmap(32, 32).toImage().isNull()


def test_examples_tab_opens_the_example_files(win):
    _rb, tab = _tab(win, "Examples")
    assert tab is not None
    btns = _buttons(tab)
    assert len(btns) >= 5

    def files(menu):
        n = 0
        for a in menu.actions():
            n += files(a.menu()) if a.menu() else (not a.isSeparator())
        return n
    for b in btns:
        assert b.menu() is not None and files(b.menu()) > 0, b.text()


def test_ai_tab_and_robot_are_gone(win):
    rb, tab = _tab(win, "AI")
    assert tab is None
    corner = rb.cornerWidget()
    from PyQt5.QtWidgets import QToolButton
    acts = [b.defaultAction() for b in corner.findChildren(QToolButton)]
    assert win._ai_chat_act not in acts
    _rb, hp = _tab(win, "Help")
    assert any(b.defaultAction().text().startswith("Connect to")
               for b in _buttons(hp))
