# Copyright (C) 2026 Gwilherm Kerherve
# Licensed under the GNU General Public License v3.0 (see LICENSE).
"""The KherveSheet application mark: app_icon.png (1024 px), the Kherve
family icon kCAD set — a steel-grey solid (a spreadsheet tile with a green
cell and a bar chart) on kSheet's green, the name in bold white beneath.
tools/generate_icon.py builds the .ico / .icns from it. Should the picture
be missing, the older vector mark in ``kmark`` is drawn instead."""

import os

_PICTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "app_icon.png")


def paint(size: int):
    """Render the mark at *size* px (QPixmap)."""
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QPixmap
    image = QPixmap(_PICTURE)
    if image.isNull():
        from .kmark import paint as _paint
        return _paint(size, "sheet")
    return image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
