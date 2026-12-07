# Copyright (C) 2026 Gwilherm Kerherve
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Dark cells: text stays readable against the cell it sits on."""
from PyQt5.QtGui import QColor

from khervesheet import theme

DARK_CELL = QColor(theme.DARK["cell"])


def test_black_text_on_a_dark_cell_turns_light():
    out = theme.readable(QColor("#000000"), DARK_CELL)
    assert out.name() == theme.DARK["cell_text"]


def test_coloured_text_is_kept():
    for c in ("#ff0000", "#3a9b68", "#ffc000"):
        assert theme.readable(QColor(c), DARK_CELL).name() == c


def test_light_text_on_a_pale_fill_turns_black():
    out = theme.readable(QColor(theme.DARK["cell_text"]), QColor("#ffff00"))
    assert out.name() == "#000000"


def test_white_on_a_dark_fill_is_kept():
    assert theme.readable(QColor("#ffffff"),
                          QColor("#217346")).name() == "#ffffff"
