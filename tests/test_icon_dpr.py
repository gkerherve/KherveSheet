"""Ribbon icons keep their size on a plain monitor beside a Retina one.

The theme's icon engine must hand Qt exactly the pixels it asks for. It
used to call QIcon.pixmap(size), which under AA_UseHighDpiPixmaps is
scaled by the application's ratio (that of its sharpest screen): on a
1x monitor next to a 2x one each icon came back twice too big and the
ribbon fell apart when the window was dragged across.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os
import subprocess
import sys

_PROBE = r"""
from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication
QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
app = QApplication([])
assert app.devicePixelRatio() == 2.0, app.devicePixelRatio()
from khervesheet import excel_icons_home as xh, theme
eng = theme._DarkAware(xh.paste())
for s in (16, 32, 64):
    pm = eng.pixmap(QSize(s, s), QIcon.Normal, QIcon.Off)
    assert pm.width() == s, (s, pm.width())
print("ok")
"""


def test_engine_returns_the_pixels_asked_for():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="2")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = subprocess.run([sys.executable, "-c", _PROBE], cwd=root, env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.strip().endswith("ok"), out.stderr[-2000:]
