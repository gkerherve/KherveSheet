"""Drawing on the grid: shapes, connectors that join, and ink.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

Everything drawn is a vector ``EmbeddedShape`` floating over the cells
(saved in the workbook, never a picture):

* ``start(sheet, kind)`` turns the pointer into a cross: drag on the
  grid to draw that shape.  Shift keeps a square / 45° line, Alt (or
  "Snap to Cells") puts corners on cell gridlines, Esc or a right-click
  stops.  "Lock Drawing Mode" keeps the tool for several shapes.
* Lines, arrows, elbow and curved connectors glue to a shape's four
  connection sites (top, right, bottom, left) when an end is dropped on
  it; a glued end is green and follows the shape when it moves or is
  resized.  Moving the whole connector unglues it, as in Office.
* "freeform" is a pen: each stroke becomes a smooth path shape in the
  pen's colour and width (a highlighter is a wide translucent pen).
* "eraser" deletes the drawing under the pointer.

Moves, resizes and gluing are undoable (``ShapeGeometryCmd``).
"""
from __future__ import annotations

import math

from PyQt5.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt
from PyQt5.QtGui import (QColor, QPainter, QPainterPath, QPainterPathStroker,
                         QPen)
from PyQt5.QtWidgets import QUndoCommand, QWidget

from . import overlay
from .overlay_scroll import content_pos, scrolling, view_pos

SITES = ("n", "e", "s", "w")
_DIRS = {"n": (0.0, -1.0), "e": (1.0, 0.0), "s": (0.0, 1.0),
         "w": (-1.0, 0.0)}
_REACH = 14          # how close an end must come to a shape to glue

# The pen used for ink strokes (the Draw tab changes it).
PEN = {"color": "#000000", "width": 2.0}

# Pens offered on the Draw tab: label, colour (#AARRGGBB allowed), width.
PENS = (
    ("Black Pen", "#000000", 2.0),
    ("Red Pen", "#C00000", 2.0),
    ("Blue Pen", "#0070C0", 2.0),
    ("Green Pen", "#00B050", 2.0),
    ("Highlighter", "#80FFE600", 14.0),
)

_routing = False     # re-entrancy guard while connectors are re-routed


# ── Connector geometry ─────────────────────────────────────────────────

def _elbow_points(a: QPointF, b: QPointF, s1, s2):
    """Orthogonal route from a to b leaving/entering along the sites'
    sides (horizontal first when the ends are free and it is wider)."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    h1 = (s1 in ("e", "w")) if s1 else abs(dx) >= abs(dy)
    h2 = (s2 in ("e", "w")) if s2 else h1
    if h1 and h2:
        mx = (a.x() + b.x()) / 2
        return [a, QPointF(mx, a.y()), QPointF(mx, b.y()), b]
    if not h1 and not h2:
        my = (a.y() + b.y()) / 2
        return [a, QPointF(a.x(), my), QPointF(b.x(), my), b]
    if h1:
        return [a, QPointF(b.x(), a.y()), b]
    return [a, QPointF(a.x(), b.y()), b]


def _curve_controls(a: QPointF, b: QPointF, s1, s2):
    k = max(20.0, 0.5 * max(abs(b.x() - a.x()), abs(b.y() - a.y())))
    if s1:
        d = _DIRS[s1]
        c1 = QPointF(a.x() + d[0] * k, a.y() + d[1] * k)
    else:
        c1 = QPointF(a.x(), b.y())
    if s2:
        d = _DIRS[s2]
        c2 = QPointF(b.x() + d[0] * k, b.y() + d[1] * k)
    else:
        c2 = QPointF(b.x(), a.y())
    return c1, c2


def route_path(kind: str, a, b, sites=(None, None)):
    """(path, (from, to) for a head at a, (from, to) for a head at b)."""
    a, b = QPointF(a), QPointF(b)
    s1, s2 = sites
    path = QPainterPath(a)
    if kind in ("elbow", "elbow_arrow"):
        pts = _elbow_points(a, b, s1, s2)
        for q in pts[1:]:
            path.lineTo(q)
        return path, (pts[1], pts[0]), (pts[-2], pts[-1])
    if kind in ("curve", "curve_arrow"):
        c1, c2 = _curve_controls(a, b, s1, s2)
        path.cubicTo(c1, c2, b)
        # Point the heads along the curve's tangent at each end.
        t0 = c1 if c1 != a else (c2 if c2 != a else b)
        t1 = c2 if c2 != b else (c1 if c1 != b else a)
        return path, (t0, a), (t1, b)
    path.lineTo(b)
    return path, (b, a), (a, b)


def ink_path(points, rect: QRectF) -> QPainterPath:
    """A smooth path through ink *points* (0..1 of *rect*)."""
    pts = [QPointF(rect.left() + x * rect.width(),
                   rect.top() + y * rect.height()) for x, y in points]
    path = QPainterPath()
    if not pts:
        return path
    path.moveTo(pts[0])
    if len(pts) < 3:
        for q in pts[1:]:
            path.lineTo(q)
        return path
    # Quadratic curves through the midpoints: smooth, and it passes
    # close to every sample.
    for i in range(1, len(pts) - 1):
        mid = (pts[i] + pts[i + 1]) / 2
        path.quadTo(pts[i], mid)
    path.lineTo(pts[-1])
    return path


# ── Sites and gluing ───────────────────────────────────────────────────

def _host(widget):
    from .shapes import _find_sheet_widget
    try:
        return _find_sheet_widget(widget.parent())
    except RuntimeError:
        return None


def _glueable(w) -> bool:
    return (not w._is_segment() and w._shape_type != "freeform"
            and not w.isHidden())


def site_point(shape, site: str) -> QPointF:
    """A connection site of *shape*, in its parent's coordinates."""
    r = shape._content_rect()
    pts = {"n": QPointF(r.center().x(), r.top()),
           "e": QPointF(r.right(), r.center().y()),
           "s": QPointF(r.center().x(), r.bottom()),
           "w": QPointF(r.left(), r.center().y())}
    q = pts[site]
    if shape._rotation:
        c = QPointF(shape.rect().center())
        th = math.radians(shape._rotation)
        v = q - c
        q = c + QPointF(v.x() * math.cos(th) - v.y() * math.sin(th),
                        v.x() * math.sin(th) + v.y() * math.cos(th))
    return q + QPointF(shape.pos())


def rotated_site(shape, site: str) -> str:
    """The side a site faces once the shape is rotated."""
    if not shape._rotation:
        return site
    steps = int(round((shape._rotation % 360) / 90.0)) % 4
    return SITES[(SITES.index(site) + steps) % 4]


def find_site(host, pt, exclude=None):
    """(shape, site, point) of the connection site nearest *pt* on a
    shape under or just beside it, else None."""
    if host is None:
        return None
    best = None
    p = QPointF(pt)
    for w in reversed(getattr(host, "_shapes", [])):
        if w is exclude or not _glueable(w):
            continue
        box = QRectF(w.geometry()).adjusted(-_REACH, -_REACH,
                                            _REACH, _REACH)
        if not box.contains(p):
            continue
        for s in SITES:
            q = site_point(w, s)
            d = math.hypot(q.x() - p.x(), q.y() - p.y())
            if best is None or d < best[0]:
                best = (d, w, s, q)
    return best[1:] if best else None


def _by_uid(host, uid):
    for w in getattr(host, "_shapes", []):
        if w._uid == uid and not w.isHidden():
            return w
    return None


def glued_end(host, glue):
    """Where a glued end sits now, and the side it leaves from."""
    if not glue:
        return None
    w = _by_uid(host, glue[0])
    if w is None:
        return None
    return site_point(w, glue[1]), rotated_site(w, glue[1])


def reroute(conn) -> None:
    """Put a connector's glued ends back on their shapes."""
    global _routing
    host = _host(conn)
    if host is None:
        return
    ends = [QPointF(conn._endpoint_parent(0)),
            QPointF(conn._endpoint_parent(1))]
    changed = False
    for i in (0, 1):
        hit = glued_end(host, conn._glue[i])
        if hit is not None:
            ends[i] = hit[0]
            changed = True
    if not changed:
        return
    _routing = True
    try:
        conn._set_endpoints_parent(ends[0], ends[1])
    finally:
        _routing = False


def shape_moved(shape) -> None:
    """A shape moved or was resized: its connectors follow it."""
    if _routing or _restoring or shape._is_segment():
        return
    host = _host(shape)
    if host is None or scrolling(host):
        return
    uid = shape._uid
    for c in list(getattr(host, "_shapes", [])):
        if c._is_segment() and any(g and g[0] == uid for g in c._glue):
            reroute(c)


_lit = None          # shape currently showing its connection sites


def _light(shape, site=None) -> None:
    global _lit
    if _lit is not None and _lit is not shape:
        try:
            _lit._show_sites = None
            _lit.update()
        except RuntimeError:
            pass
    _lit = shape
    if shape is not None:
        shape._show_sites = site or True
        shape.update()


def paint_sites(shape, p: QPainter) -> None:
    """Small connection-site markers on a shape (called from its
    paintEvent while a connector end hovers over it)."""
    lit = getattr(shape, "_show_sites", None)
    if not lit:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    for s in SITES:
        q = site_point(shape, s) - QPointF(shape.pos())
        hot = lit == s
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.setBrush(QColor("#2d8a4e" if hot else "#606060"))
        p.drawEllipse(q, 4.5 if hot else 3.5, 4.5 if hot else 3.5)
    p.restore()


def snap_to_cells(table, pt) -> QPoint:
    """The nearest cell corner to *pt* (viewport coordinates)."""
    x, y = int(round(pt.x())), int(round(pt.y()))
    c = table.columnAt(x)
    r = table.rowAt(y)
    if c >= 0:
        left = table.columnViewportPosition(c)
        right = left + table.columnWidth(c)
        x = left if x - left <= right - x else right
    if r >= 0:
        top = table.rowViewportPosition(r)
        bottom = top + table.rowHeight(r)
        y = top if y - top <= bottom - y else bottom
    return QPoint(x, y)


def _snap_on(host, mods) -> bool:
    return bool(mods & Qt.AltModifier) or bool(getattr(host, "_draw_snap",
                                                       False))


def snap_end(seg, pt, mods) -> QPoint:
    """While an end of *seg* is dragged: onto a shape's site when one is
    near (it lights up), else onto the cell grid when snapping."""
    host = _host(seg)
    hit = find_site(host, pt, exclude=seg)
    if hit is not None:
        _light(hit[0], hit[1])
        return hit[2].toPoint()
    _light(None)
    if host is not None and hasattr(host, "table") and _snap_on(host, mods):
        return snap_to_cells(host.table, pt)
    return QPoint(pt)


# ── Undo of moves, resizes and gluing ─────────────────────────────────

_restoring = False


def geometry_snapshot(widget):
    """Where every floating object beside *widget* is (sheet positions,
    so a scroll in between does not matter)."""
    host = _host(widget)
    items = overlay.all_overlays(host) if host is not None else [widget]
    snap = {}
    for w in items:
        try:
            pos = content_pos(host, w.pos()) if host is not None \
                else QPoint(w.pos())
            rec = [pos, w.size()]
            if getattr(w, "_is_segment", lambda: False)():
                rec += [QPointF(w._lp1), QPointF(w._lp2),
                        [list(g) if g else None for g in w._glue]]
            snap[w] = rec
        except RuntimeError:
            pass
    return snap


def _same(a, b) -> bool:
    if a.keys() != b.keys():
        return False
    return all(a[k] == b[k] for k in a)


class ShapeGeometryCmd(QUndoCommand):
    """Positions/sizes (and connector ends) of drawings, before → after."""

    def __init__(self, host, before, after, label="Move Shape"):
        super().__init__(label)
        self._host = host
        self._before = before
        self._after = after
        self._first = True

    def _apply(self, state):
        global _restoring
        _restoring = True
        try:
            for w, rec in state.items():
                pos = view_pos(self._host, rec[0]) if self._host is not None \
                    else rec[0]
                w.setGeometry(QRect(pos, rec[1]))
                if len(rec) > 2:
                    w._lp1, w._lp2 = QPointF(rec[2]), QPointF(rec[3])
                    w._glue = [list(g) if g else None for g in rec[4]]
                w.update()
        finally:
            _restoring = False

    def undo(self):
        self._apply(self._before)

    def redo(self):
        if self._first:
            self._first = False
            return
        self._apply(self._after)


def finish_drag(shape, before, drag_ep) -> None:
    """After a shape was dragged: glue/unglue connector ends, then record
    the move for undo."""
    _light(None)
    host = _host(shape)
    if shape._is_segment():
        rec = before.get(shape)
        moved = rec is not None and (
            content_pos(host, shape.pos()) != rec[0]
            if host is not None else shape.pos() != rec[0])
        if drag_ep is not None:
            end = shape._endpoint_parent(drag_ep)
            hit = find_site(host, end, exclude=shape)
            shape._glue[drag_ep] = [hit[0]._uid, hit[1]] if hit else None
            reroute(shape)
        elif moved:
            # Dragging the whole connector pulls it off its shapes —
            # unless they moved along with it.
            for i in (0, 1):
                hit = glued_end(host, shape._glue[i])
                end = QPointF(shape._endpoint_parent(i))
                if hit is None or (hit[0] - end).manhattanLength() > 2:
                    shape._glue[i] = None
        shape.update()
    after = geometry_snapshot(shape)
    if _same(before, after) or host is None:
        return
    stack = getattr(host, "_undo_stack", None)
    if stack is None:
        return
    label = "Move Shape"
    if drag_ep is not None:
        label = "Move Connector End"
    elif shape.size() != before.get(shape, [None, shape.size()])[1]:
        label = "Resize Shape"
    stack.push(ShapeGeometryCmd(host, before, after, label))


# ── The drawing tool ──────────────────────────────────────────────────

def _is_segment_kind(kind: str) -> bool:
    from .shapes import _SEGMENT_TYPES
    return kind in _SEGMENT_TYPES


class DrawCanvas(QWidget):
    """A see-through layer over the grid that turns drags into shapes
    while a drawing tool is active."""

    def __init__(self, sheet, kind: str, sticky: bool = False):
        vp = sheet.table.viewport()
        super().__init__(vp)
        self._sheet = sheet
        self.kind = kind
        self.sticky = sticky
        self._p0 = self._p1 = None
        self._hit0 = self._hit1 = None
        self._ink = []
        self._erasing = False
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(_tool_cursor(kind))
        self.setGeometry(vp.rect())
        vp.installEventFilter(self)
        self.show()
        self.raise_()
        self.setFocus()

    # keep covering the viewport
    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def _snap(self, pos, mods, origin=None):
        pt = QPointF(pos)
        if origin is not None and mods & Qt.ShiftModifier:
            pt = self._constrain(origin, pt)
        if _snap_on(self._sheet, mods):
            return QPointF(snap_to_cells(self._sheet.table, pt))
        return pt

    def _constrain(self, a: QPointF, b: QPointF) -> QPointF:
        dx, dy = b.x() - a.x(), b.y() - a.y()
        if _is_segment_kind(self.kind):
            ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
            ln = math.hypot(dx, dy)
            return QPointF(a.x() + ln * math.cos(ang),
                           a.y() + ln * math.sin(ang))
        side = max(abs(dx), abs(dy))
        return QPointF(a.x() + math.copysign(side, dx or 1),
                       a.y() + math.copysign(side, dy or 1))

    # ── mouse ──────────────────────────────────────────────────────
    def mousePressEvent(self, ev):
        if ev.button() == Qt.RightButton:
            stop(self._sheet)
            return
        if ev.button() != Qt.LeftButton:
            return
        if self.kind == "eraser":
            self._erasing = True
            stack = getattr(self._sheet, "_undo_stack", None)
            if stack is not None:
                stack.beginMacro("Erase")
            self._erase_at(ev.pos())
            return
        if self.kind == "freeform":
            self._ink = [QPointF(ev.pos())]
            return
        p = self._snap(ev.pos(), ev.modifiers())
        if _is_segment_kind(self.kind):
            self._hit0 = find_site(self._sheet, p)
            if self._hit0 is not None:
                p = self._hit0[2]
        self._p0 = self._p1 = p
        self.update()

    def mouseMoveEvent(self, ev):
        if self.kind == "eraser":
            if self._erasing:
                self._erase_at(ev.pos())
            return
        if self.kind == "freeform":
            if self._ink:
                last = self._ink[-1]
                q = QPointF(ev.pos())
                if math.hypot(q.x() - last.x(), q.y() - last.y()) >= 1.5:
                    self._ink.append(q)
                    self.update()
            return
        self._track(ev)

    def _track(self, ev):
        """The far end follows the pointer (onto a site for lines)."""
        if _is_segment_kind(self.kind):
            p = (self._snap(ev.pos(), ev.modifiers(), self._p0)
                 if self._p0 is not None else QPointF(ev.pos()))
            hit = find_site(self._sheet, p)
            _light(hit[0] if hit else None, hit[1] if hit else None)
            if self._p0 is not None:
                self._hit1 = hit
                self._p1 = hit[2] if hit else p
                self.update()
            return
        if self._p0 is not None:
            self._p1 = self._snap(ev.pos(), ev.modifiers(), self._p0)
            self.update()

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        if self.kind == "eraser":
            if self._erasing:
                self._erasing = False
                stack = getattr(self._sheet, "_undo_stack", None)
                if stack is not None:
                    stack.endMacro()
            return
        if self.kind == "freeform":
            ink, self._ink = self._ink, []
            q = QPointF(ev.pos())
            if ink and q != ink[-1]:
                ink.append(q)
            self.update()
            if len(ink) >= 2:
                _make_ink(self._sheet, ink)
            return
        if self._p0 is None:
            return
        self._track(ev)
        p0, p1 = self._p0, self._p1 or self._p0
        hit0, hit1 = self._hit0, self._hit1
        self._p0 = self._p1 = self._hit0 = self._hit1 = None
        _light(None)
        self.update()
        shape = _make_shape(self._sheet, self.kind, p0, p1, hit0, hit1)
        if not self.sticky:
            stop(self._sheet)
        if shape is not None and self.kind == "text_box":
            shape._begin_inline_edit()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            stop(self._sheet)
            return
        super().keyPressEvent(ev)

    def wheelEvent(self, ev):
        ev.ignore()          # let the grid scroll under the pen

    # ── preview ────────────────────────────────────────────────────
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self.kind == "freeform" and len(self._ink) > 1:
            pen = QPen(QColor(PEN["color"]), PEN["width"], Qt.SolidLine,
                       Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            path = QPainterPath(self._ink[0])
            for q in self._ink[1:]:
                path.lineTo(q)
            p.drawPath(path)
        elif self._p0 is not None and self._p1 is not None:
            from . import shape_defs
            pen = QPen(QColor("#3078c6"), 1.5)
            p.setPen(pen)
            if _is_segment_kind(self.kind):
                sites = (self._hit0[1] if self._hit0 else None,
                         self._hit1[1] if self._hit1 else None)
                path, start, end = route_path(self.kind, self._p0,
                                              self._p1, sites)
                p.drawPath(path)
                from .shapes import _HEAD_END, _HEAD_START
                if self.kind in _HEAD_END:
                    shape_defs._draw_arrowhead(p, end[0], end[1], 11)
                if self.kind in _HEAD_START:
                    shape_defs._draw_arrowhead(p, start[0], start[1], 11)
            else:
                r = QRectF(self._p0, self._p1).normalized()
                p.setBrush(QColor(48, 120, 198, 28))
                pen.setStyle(Qt.DashLine)
                p.setPen(pen)
                key = "rectangle" if self.kind == "text_box" else self.kind
                shape_defs.draw_shape(p, r, key)
        p.end()

    # ── eraser ─────────────────────────────────────────────────────
    def _erase_at(self, pos):
        for w in reversed(list(getattr(self._sheet, "_shapes", []))):
            if not w.isHidden() and _hits(w, QPointF(pos)):
                w._delete()
                return


def _hits(w, pt: QPointF) -> bool:
    """Is *pt* (parent coordinates) on the drawing *w*?"""
    local = pt - QPointF(w.pos())
    if not QRectF(w.rect()).adjusted(-4, -4, 4, 4).contains(local):
        return False
    if w._is_segment():
        path = w._route(w._lp1, w._lp2)[0]
    elif w._shape_type == "freeform":
        path = ink_path(w._points, w._content_rect())
    else:
        return True
    stroker = QPainterPathStroker()
    stroker.setWidth(max(10.0, float(w._outline_width or 1) + 8))
    return stroker.createStroke(path).contains(local)


def _tool_cursor(kind):
    if kind == "eraser":
        return Qt.PointingHandCursor
    return Qt.CrossCursor


def _add(sheet, shape, label):
    from .shapes import InsertShapeCmd
    shape.show()
    shape.raise_()
    sheet._shapes.append(shape)
    canvas = getattr(sheet, "_draw_canvas", None)
    if canvas is not None:
        canvas.raise_()
    stack = getattr(sheet, "_undo_stack", None)
    if stack is not None:
        stack.push(InsertShapeCmd(sheet, shape, label))


def _make_shape(sheet, kind, p0: QPointF, p1: QPointF, hit0, hit1):
    """The shape a drag from p0 to p1 draws (a click gives the default
    size)."""
    from . import shape_defs
    from .shapes import _PAD, EmbeddedShape
    vp = sheet.table.viewport()
    key = "rectangle" if kind == "text_box" else kind
    shape = EmbeddedShape(key, vp)
    shape.hide()
    if shape._is_segment():
        if math.hypot(p1.x() - p0.x(), p1.y() - p0.y()) < 4:
            p1 = QPointF(p0.x() + 140, p0.y() + (60 if key not in (
                "line", "arrow", "double_arrow") else 0))
            hit1 = None
        shape._outline_width = 1.5
        shape._glue = [[hit0[0]._uid, hit0[1]] if hit0 else None,
                       [hit1[0]._uid, hit1[1]] if hit1 else None]
        shape._set_endpoints_parent(p0, p1)
    else:
        r = QRectF(p0, p1).normalized()
        if r.width() < 6 and r.height() < 6:
            r = QRectF(p0, p0 + QPointF(144, 88))
        r = r.adjusted(-_PAD, -_PAD, _PAD, _PAD).toRect()
        r.setWidth(max(r.width(), shape.minimumWidth()))
        r.setHeight(max(r.height(), shape.minimumHeight()))
        shape.setGeometry(r)
        if kind == "text_box":
            shape._fill_color = "#FFFFFF"
            shape._outline_width = 0.0
        else:
            # Office's default look: blue fill, darker outline.
            shape._fill_color = "#4472C4"
            shape._outline_color = "#2F528F"
            shape._outline_width = 1.0
            shape._text_color = "#FFFFFF"
            shape._text_align = int(Qt.AlignHCenter | Qt.AlignVCenter)
    overlay.deselect_all(sheet)
    shape._selected = True
    _add(sheet, shape, f"Draw {shape_defs.label_for(key)}"
         if kind != "text_box" else "Draw Text Box")
    return shape


def _make_ink(sheet, ink) -> None:
    from .shapes import _PAD, EmbeddedShape
    vp = sheet.table.viewport()
    w = float(PEN["width"])
    xs = [q.x() for q in ink]
    ys = [q.y() for q in ink]
    m = w / 2 + _PAD + 1
    geo = QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m,
                 max(ys) - min(ys) + 2 * m)
    shape = EmbeddedShape("freeform", vp)
    shape.hide()
    g = geo.toRect()
    if g.width() < shape.minimumWidth():
        g.adjust(-(shape.minimumWidth() - g.width()) // 2, 0, 0, 0)
        g.setWidth(shape.minimumWidth())
    if g.height() < shape.minimumHeight():
        g.adjust(0, -(shape.minimumHeight() - g.height()) // 2, 0, 0)
        g.setHeight(shape.minimumHeight())
    shape._fill_color = None
    shape._outline_color = PEN["color"]
    shape._outline_width = w
    shape.setGeometry(g)
    inner = shape._content_rect()
    off = QPointF(g.topLeft())
    shape._points = [((q.x() - off.x() - inner.left()) / inner.width(),
                      (q.y() - off.y() - inner.top()) / inner.height())
                     for q in _simplify(ink)]
    _add(sheet, shape, "Ink")


def _simplify(pts, tol: float = 0.8):
    """Drop samples that add nothing (Ramer–Douglas–Peucker)."""
    if len(pts) < 3:
        return list(pts)
    a, b = pts[0], pts[-1]
    dx, dy = b.x() - a.x(), b.y() - a.y()
    ln = math.hypot(dx, dy) or 1e-9
    far, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        q = pts[i]
        d = abs(dy * q.x() - dx * q.y() + b.x() * a.y() - b.y() * a.x()) / ln
        if d > far:
            far, idx = d, i
    if far <= tol:
        return [a, b]
    return _simplify(pts[:idx + 1], tol)[:-1] + _simplify(pts[idx:], tol)


# ── Mode on/off ───────────────────────────────────────────────────────

def start(sheet, kind: str, sticky: bool | None = None) -> None:
    """Draw *kind* on *sheet* (a shape key, "text_box", "freeform" or
    "eraser")."""
    stop(sheet)
    if sticky is None:
        sticky = bool(getattr(sheet, "_draw_lock", False)) or kind in (
            "freeform", "eraser")
    sheet._draw_canvas = DrawCanvas(sheet, kind, sticky)
    win = sheet.window()
    if hasattr(win, "_status_msg"):
        tips = {"freeform": "Pen: drag to draw — Esc to stop",
                "eraser": "Eraser: drag over a drawing to delete it — "
                          "Esc to stop"}
        win._status_msg(tips.get(kind, (
            "Drag to draw — Shift: square / 45°, Alt: snap to cells, "
            "Esc: cancel")))


def stop(sheet) -> None:
    canvas = getattr(sheet, "_draw_canvas", None)
    sheet._draw_canvas = None
    _light(None)
    if canvas is not None:
        try:
            canvas.parentWidget().removeEventFilter(canvas)
            canvas.hide()
            canvas.deleteLater()
        except RuntimeError:
            pass
        win = sheet.window()
        if hasattr(win, "_status_msg"):
            win._status_msg("Ready")


def active(sheet):
    canvas = getattr(sheet, "_draw_canvas", None)
    return canvas.kind if canvas is not None else None
