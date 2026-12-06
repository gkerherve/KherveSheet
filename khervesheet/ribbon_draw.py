"""The Draw tab: pens, lines and connectors, shapes, and their format.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

from PyQt5.QtWidgets import QColorDialog, QMenu

from . import drawing, icons, overlay


def _sheet(w):
    host = w._active_shape_host()
    return host if host is not None and hasattr(host, "table") else None


def _tool(w, kind):
    s = _sheet(w)
    if s is None:
        w._insert_shape(kind)
        return
    drawing.start(s, kind)


def _pen(w, color, width):
    drawing.PEN.update(color=color, width=width)
    _tool(w, "freeform")


def _select(w):
    s = _sheet(w)
    if s is not None:
        drawing.stop(s)


def _selected(w):
    host = w._active_shape_host()
    return [o for o in getattr(host, "_shapes", []) or []
            if getattr(o, "_selected", False) and not o.isHidden()]


def _restyle(w, label, change):
    """Apply *change(shape)* to every selected drawing, one undo step."""
    shapes = _selected(w)
    if not shapes:
        w._status_msg("Select a drawing first", 3000)
        return
    stack = w._undo_stack
    if stack is not None:
        stack.beginMacro(label)
    try:
        for sh in shapes:
            before = sh._style_dict()
            change(sh)
            sh.update()
            sh._push_change(before, label)
    finally:
        if stack is not None:
            stack.endMacro()


def _color_menu(w, label, setter, allow_none=False):
    menu = QMenu(w)
    built = []

    def build():
        if built:
            return
        built.append(True)
        menu.addAction(w._build_color_palette(
            menu, lambda c: _restyle(w, label, lambda sh: setter(sh, c))))
        menu.addSeparator()
        if allow_none:
            menu.addAction("No Fill", lambda: _restyle(
                w, label, lambda sh: setter(sh, None)))

        def more():
            c = QColorDialog.getColor(parent=w)
            if c.isValid():
                _restyle(w, label, lambda sh: setter(sh, c.name()))
        menu.addAction("More Colors…", more)
    menu.aboutToShow.connect(build)
    return menu


def _set_fill(sh, c):
    sh._fill_color = c


def _set_outline(sh, c):
    sh._outline_color = c or "#000000"
    if not sh._outline_width:
        sh._outline_width = 1.0


def _weight_menu(w):
    menu = QMenu(w)
    for pt in (0.75, 1.0, 1.5, 2.25, 3.0, 4.5, 6.0):
        menu.addAction(f"{pt:g} pt", lambda v=pt: _restyle(
            w, "Line Weight",
            lambda sh: setattr(sh, "_outline_width", v)))
    menu.addSeparator()
    menu.addAction("No Outline", lambda: _restyle(
        w, "Line Weight", lambda sh: setattr(sh, "_outline_width", 0.0)))
    return menu


def _dash_menu(w):
    menu = QMenu(w)
    for key, label in (("solid", "Solid"), ("dash", "Dash"),
                       ("dot", "Dot"), ("dashdot", "Dash Dot")):
        menu.addAction(label, lambda k=key: _restyle(
            w, "Dash Type", lambda sh: setattr(sh, "_dash", k)))
    return menu


def _arrange(w, fn):
    shapes = _selected(w)
    if not shapes:
        w._status_msg("Select a drawing first", 3000)
        return
    for sh in shapes:
        fn(sh)


def _group(w):
    shapes = _selected(w)
    if len(shapes) < 2:
        w._status_msg("Select two or more drawings (Ctrl+click)", 3000)
        return
    overlay.group_selected(shapes[0])


def _toggle(w, attr):
    def flip(on):
        s = _sheet(w)
        for i in range(w._workbook.tabs.count()):
            t = w._workbook.tabs.widget(i)
            if hasattr(t, "_shapes"):
                setattr(t, attr, bool(on))
        if s is not None and attr == "_draw_lock":
            canvas = getattr(s, "_draw_canvas", None)
            if canvas is not None:
                canvas.sticky = bool(on) or canvas.kind in (
                    "freeform", "eraser")
    return flip


def build_draw(rb, b, w, _ic, accent) -> None:
    dr = rb.add_tab("Draw")

    def tool(text, icon, kind, tip=""):
        return b.act(text, icon, lambda: _tool(w, kind), tip=tip or text)

    pens = []
    for label, color, width in drawing.PENS:
        name = "mdi.marker" if width > 6 else "mdi.pen"
        shown = color if len(color) == 7 else "#" + color[3:]
        pens.append(b.act(label, _ic(name, shown),
                          lambda c=color, wd=width: _pen(w, c, wd),
                          tip=f"{label}: drag on the grid to draw"))
    dr.add_group("Drawing Tools", large=[
        b.act("Select", _ic("mdi.cursor-default"), lambda: _select(w),
              tip="Stop drawing (Esc)"),
        (pens[0], "Pen"),
        (pens[4], "Highlighter"),
        b.act("Eraser", _ic("mdi.eraser"), lambda: _tool(w, "eraser"),
              tip="Eraser: drag over a drawing to delete it")],
        rows=[[pens[1]], [pens[2]], [pens[3]]], small_first=False)

    lines = [
        tool("Line", _ic("mdi.vector-line"), "line"),
        tool("Arrow", _ic("mdi.arrow-top-right"), "arrow"),
        tool("Double Arrow", _ic("mdi.arrow-left-right"), "double_arrow"),
        tool("Elbow Connector", icons.shape_icon("elbow", 20), "elbow"),
        tool("Elbow Arrow", icons.shape_icon("elbow_arrow", 20),
             "elbow_arrow"),
        tool("Curved Connector", _ic("mdi.vector-curve"), "curve"),
    ]
    dr.add_group("Lines & Connectors", large=[
        (lines[1], "Arrow"),
        (b.act("Elbow\nArrow", icons.shape_icon("elbow_arrow", 32),
               lambda: _tool(w, "elbow_arrow"),
               tip="Elbow arrow: drop its ends on shapes to join them"),
         "Elbow\nArrow")],
        rows=[[lines[0], lines[2]], [lines[3], lines[5]],
              [tool("Curved Arrow", icons.shape_icon("curve_arrow", 20),
                    "curve_arrow")]], text=False)

    shapes = [
        tool("Rectangle", _ic("mdi.rectangle-outline"), "rectangle"),
        tool("Rounded Rectangle", _ic("mdi.square-rounded-outline"),
             "rounded_rect"),
        tool("Oval", _ic("mdi.ellipse-outline"), "oval"),
        tool("Triangle", _ic("mdi.triangle-outline"), "triangle"),
        tool("Diamond", _ic("mdi.rhombus-outline"), "diamond"),
    ]
    dr.add_group("Shapes", large=[
        b.act("Text\nBox", _ic("mdi.format-text", accent),
              lambda: _tool(w, "text_box"), tip="Draw a text box"),
        b.menu_act("More\nShapes", icons.shapes_button_icon(32),
                   w._shapes_btn.menu())],
        rows=[[shapes[0], shapes[1]], [shapes[2], shapes[3]],
              [shapes[4]]], text=False)

    lock = b.act("Lock Drawing Mode", _ic("mdi.lock-outline"),
                 checkable=True,
                 tip="Keep the tool to draw several shapes")
    lock.toggled.connect(_toggle(w, "_draw_lock"))
    snap = b.act("Snap to Cells", _ic("mdi.grid"), checkable=True,
                 tip="Corners and ends land on cell gridlines (or hold "
                     "Alt)")
    snap.toggled.connect(_toggle(w, "_draw_snap"))
    dr.add_group("Options", rows=[[lock], [snap]])

    fill = b.act("Shape Fill", _ic("mdi.format-color-fill"),
                 menu=_color_menu(w, "Shape Fill", _set_fill, True),
                 menu_only=True)
    outline = b.act("Shape Outline", _ic("mdi.border-color"),
                    menu=_color_menu(w, "Shape Outline", _set_outline),
                    menu_only=True)
    weight = b.act("Weight", _ic("mdi.format-line-weight"),
                   menu=_weight_menu(w), menu_only=True)
    dashes = b.act("Dashes", _ic("mdi.dots-horizontal"),
                   menu=_dash_menu(w), menu_only=True)
    dr.add_group("Shape Format", rows=[[fill, weight], [outline, dashes]])

    dr.add_group("Arrange", large=[
        b.act("Bring to\nFront", _ic("mdi.arrange-bring-to-front"),
              lambda: _arrange(w, overlay.bring_to_front)),
        b.act("Send to\nBack", _ic("mdi.arrange-send-to-back"),
              lambda: _arrange(w, overlay.send_to_back))],
        rows=[[b.act("Group", _ic("mdi.group"), lambda: _group(w))],
              [b.act("Ungroup", _ic("mdi.ungroup"),
                     lambda: _arrange(w, overlay.ungroup))]])
