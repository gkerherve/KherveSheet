"""Send feedback and Buy me a coffee, as kSlide and kTeX have them: on
the title bar just before Comments, and in Help.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import platform
from pathlib import Path
from urllib.parse import quote

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QUrl
from PyQt5.QtGui import (
    QColor, QDesktopServices, QIcon, QPainter, QPainterPath, QPen, QPixmap,
    QPolygonF,
)
from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

FEEDBACK_EMAIL = "g.kerherve@ic.ac.uk"
COFFEE_URL = "https://buymeacoffee.com/gkerherve"
_QR = Path(__file__).with_name("buymeacoffee_qr.png")


def feedback_url(version: str = "") -> QUrl:
    """A new mail to the author, with the version and the system filled
    in."""
    body = (f"\n\n—\nkSheet {version}\n{platform.system()} "
            f"{platform.release()} ({platform.machine()})")
    return QUrl(f"mailto:{FEEDBACK_EMAIL}?subject={quote('kSheet feedback')}"
                f"&body={quote(body)}")


def send_feedback(version: str = "") -> None:
    QDesktopServices.openUrl(feedback_url(version))


def coffee_dialog(parent=None) -> QDialog:
    """The QR code and the link."""
    dlg = QDialog(parent)
    dlg.setWindowTitle("Buy me a coffee")
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel("kSheet is free. If it helps you, you can buy me a "
                       "coffee — thank you!"))
    qr = QLabel()
    qr.setAlignment(Qt.AlignCenter)
    pix = QPixmap(str(_QR))
    if not pix.isNull():
        qr.setPixmap(pix.scaled(200, 200, Qt.KeepAspectRatio,
                                Qt.SmoothTransformation))
    v.addWidget(qr)
    link = QLabel('Scan the code with your phone, or open '
                  f'<a href="{COFFEE_URL}">buymeacoffee.com/gkerherve</a>.')
    link.setOpenExternalLinks(True)
    v.addWidget(link)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    return dlg


def show_coffee(parent=None) -> None:
    coffee_dialog(parent).exec_()


def coffee_icon(ink: str = "#1f1f1f") -> QIcon:
    """A yellow takeaway cup with a lid and steam, on a 24-unit grid."""
    icon = QIcon()
    for px in (18, 24, 36, 48, 72):
        pm = QPixmap(px, px)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(px / 24, px / 24)
        pen = QPen(QColor(ink), 1.4)
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(QColor("#ffdd00"))
        p.drawPolygon(QPolygonF([QPointF(6, 9), QPointF(18, 9),
                                 QPointF(16.5, 21), QPointF(7.5, 21)]))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(5, 6.5, 14, 2.5), 1, 1)
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for x in (9.5, 13.5):
            path = QPainterPath(QPointF(x, 5))
            path.cubicTo(QPointF(x - 1, 3.8), QPointF(x + 1, 3),
                         QPointF(x, 1.5))
            p.drawPath(path)
        p.drawLine(QPointF(7.8, 13), QPointF(16.2, 13))
        p.drawLine(QPointF(7.5, 16.5), QPointF(16.5, 16.5))
        p.end()
        icon.addPixmap(pm)
    return icon
