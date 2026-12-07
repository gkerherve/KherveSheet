"""Send feedback and the coffee mug sit on the title bar just before
Comments; the mail carries the version, the coffee box its QR code.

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
def win():
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from khervesheet.mainwindow import MainWindow
    w = MainWindow()
    w.resize(1400, 860)
    w.show()
    yield w
    if hasattr(w, "_ai_dock"):
        w._ai_dock._backend.shutdown()
    w.deleteLater()
    app.processEvents()


def test_buttons_sit_just_before_comments(win):
    tb = win._title_bar
    lay = tb.layout()
    order = [lay.indexOf(x) for x in (tb.feedback, tb.coffee, tb.comments,
                                      tb.share)]
    assert order == sorted(order) and min(order) >= 0
    assert tb.feedback.text() == "Send feedback"
    assert tb.coffee.toolTip().startswith("Buy me a coffee")
    assert tb.feedback.x() < tb.coffee.x() < tb.comments.x()


def test_feedback_mail_and_coffee_box(win, monkeypatch):
    from PyQt5.QtGui import QDesktopServices
    from PyQt5.QtWidgets import QLabel
    from khervesheet import __version__, feedback
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        lambda url: opened.append(url.toString()))
    win._title_bar.feedback.click()
    assert opened and opened[0].startswith(
        f"mailto:{feedback.FEEDBACK_EMAIL}")
    from urllib.parse import unquote
    mail = unquote(opened[0])
    assert "kSheet feedback" in mail and __version__ in mail
    dlg = feedback.coffee_dialog(win)
    pix = [lab.pixmap() for lab in dlg.findChildren(QLabel)
           if lab.pixmap() is not None and not lab.pixmap().isNull()]
    assert pix and pix[0].width() == 200
    assert any(feedback.COFFEE_URL in lab.text()
               for lab in dlg.findChildren(QLabel))
