"""Drawings on the grid as real Excel shapes: rectangles, ovals,
arrows, flowchart symbols…, connectors glued to the shapes they join,
and pen strokes as freeform paths — so a diagram stays a diagram (not a
picture) in Excel, and comes back as one.

openpyxl writes no shapes, so ``inject`` adds them to the saved package
(the sheet's drawing part, its relationship and content type).
``read_shapes`` parses them back from any .xlsx.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import os
import posixpath
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape

_EMU = 9525                       # EMU per screen pixel (96 dpi)
MARK = "kSheet"     # cNvPr descr of the shapes we write: "kSheet <id>"


def mark_id(descr):
    """The layer id in a shape's alt text, or None if not one of ours.
    (Alt text survives an Excel save; the cNvPr id may be renumbered.)"""
    head, _, tail = (descr or "").partition(" ")
    if head != MARK:
        return None
    try:
        return int(tail)
    except ValueError:
        return None

#: Our shape kinds → DrawingML preset geometries.
PRESET = {
    "rectangle": "rect", "text_box": "rect", "rounded_rect": "roundRect",
    "snip_corner_rect": "snip1Rect", "snip_diagonal_rect": "snip2DiagRect",
    "round_corner_rect": "round1Rect", "plaque": "plaque",
    "oval": "ellipse", "triangle": "triangle", "right_triangle": "rtTriangle",
    "parallelogram": "parallelogram", "trapezoid": "trapezoid",
    "diamond": "diamond", "pentagon": "pentagon", "hexagon": "hexagon",
    "heptagon": "heptagon", "octagon": "octagon", "decagon": "decagon",
    "dodecagon": "dodecagon", "cross": "plus", "heart": "heart",
    "lightning": "lightningBolt", "donut": "donut", "frame": "frame",
    "pie": "pie", "chord": "chord", "teardrop": "teardrop", "can": "can",
    "cube": "cube", "sun": "sun", "moon": "moon", "cloud": "cloud",
    "smiley": "smileyFace", "right_arrow": "rightArrow",
    "left_arrow": "leftArrow", "up_arrow": "upArrow",
    "down_arrow": "downArrow", "left_right_arrow": "leftRightArrow",
    "chevron": "chevron", "pentagon_arrow": "homePlate",
    "notched_arrow": "notchedRightArrow", "quad_arrow": "quadArrow",
    "eq_plus": "mathPlus", "eq_minus": "mathMinus",
    "eq_multiply": "mathMultiply", "eq_divide": "mathDivide",
    "eq_equal": "mathEqual", "eq_not_equal": "mathNotEqual",
    "fc_process": "flowChartProcess",
    "fc_alt_process": "flowChartAlternateProcess",
    "fc_decision": "flowChartDecision", "fc_terminator": "flowChartTerminator",
    "fc_data": "flowChartInputOutput",
    "fc_predefined": "flowChartPredefinedProcess",
    "fc_internal": "flowChartInternalStorage",
    "fc_document": "flowChartDocument",
    "fc_manual_input": "flowChartManualInput",
    "fc_manual_op": "flowChartManualOperation",
    "fc_preparation": "flowChartPreparation",
    "fc_connector": "flowChartConnector", "fc_delay": "flowChartDelay",
    "fc_display": "flowChartDisplay", "fc_card": "flowChartPunchedCard",
    "fc_merge": "flowChartMerge", "fc_extract": "flowChartExtract",
    "fc_or": "flowChartOr", "fc_summing": "flowChartSummingJunction",
    "fc_database": "flowChartMagneticDisk", "explosion": "irregularSeal1",
    "wave": "wave", "ribbon": "ribbon2", "vscroll": "verticalScroll",
    "hscroll": "horizontalScroll", "callout_rect": "wedgeRectCallout",
    "callout_rounded": "wedgeRoundRectCallout",
    "callout_oval": "wedgeEllipseCallout", "callout_cloud": "cloudCallout",
}
_KIND = {v: k for k, v in PRESET.items() if k != "text_box"}
_KIND.update({"flowChartProcess": "fc_process", "rect": "rectangle"})

_CONNECTOR = {"line": "straightConnector1", "arrow": "straightConnector1",
              "double_arrow": "straightConnector1",
              "elbow": "bentConnector3", "elbow_arrow": "bentConnector3",
              "curve": "curvedConnector3", "curve_arrow": "curvedConnector3"}
_DASH = {"dash": "dash", "dot": "sysDot", "dashdot": "dashDot"}
_DASH_BACK = {"dash": "dash", "sysDash": "dash", "lgDash": "dash",
              "dot": "dot", "sysDot": "dot", "dashDot": "dashdot",
              "lgDashDot": "dashdot", "sysDashDot": "dashdot"}

# Connection-site indexes of the presets, by our side names.
_SITES_RECT = {"n": 0, "w": 1, "s": 2, "e": 3}
_SITES_OVAL = {"n": 0, "w": 2, "s": 4, "e": 6}
_SITES_TRI = {"n": 0, "w": 1, "s": 3, "e": 5}


def _site_map(kind):
    if kind in ("oval", "fc_connector", "fc_or", "fc_summing"):
        return _SITES_OVAL
    if kind == "triangle":
        return _SITES_TRI
    return _SITES_RECT


NS = {
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
}
_DRAWING_REL = ("http://schemas.openxmlformats.org/officeDocument/2006/"
                "relationships/drawing")
_DRAWING_CT = "application/vnd.openxmlformats-officedocument.drawing+xml"


def can_write(shape) -> bool:
    k = shape._shape_type
    return k in PRESET or k in _CONNECTOR or k == "freeform"


# ── Writing ──────────────────────────────────────────────────────────
def _rgb(c):
    if not c:
        return None
    c = str(c).lstrip("#")
    if len(c) == 8:                        # #AARRGGBB (Qt)
        return c[2:].upper(), int(c[:2], 16)
    return (c.upper(), 255) if len(c) == 6 else None


def _fill_xml(c):
    rgb = _rgb(c)
    if rgb is None:
        return "<a:noFill/>"
    val, alpha = rgb
    a = "" if alpha >= 255 else f'<a:alpha val="{int(alpha / 255 * 100000)}"/>'
    return f'<a:solidFill><a:srgbClr val="{val}">{a}</a:srgbClr></a:solidFill>'


def _line_xml(shape, heads=""):
    w = float(shape._outline_width or 0)
    if w <= 0 or not shape._outline_color:
        return "<a:ln><a:noFill/></a:ln>"
    dash = _DASH.get(shape._dash)
    d = f'<a:prstDash val="{dash}"/>' if dash else ""
    return (f'<a:ln w="{int(w * 12700)}" cap="rnd">'
            f'{_fill_xml(shape._outline_color)}{d}<a:round/>{heads}</a:ln>')


def _anchor(sheet, x, y, w, h, body):
    from .xlsx_charts import _cell_at
    t = sheet.table
    cols = [t.columnWidth(c) for c in range(t.columnCount())]
    rows = [t.rowHeight(r) for r in range(t.rowCount())]
    c, dx = _cell_at(cols, max(0, int(x)))
    r, dy = _cell_at(rows, max(0, int(y)))
    return (f'<xdr:oneCellAnchor><xdr:from><xdr:col>{c}</xdr:col>'
            f'<xdr:colOff>{int(dx) * _EMU}</xdr:colOff><xdr:row>{r}</xdr:row>'
            f'<xdr:rowOff>{int(dy) * _EMU}</xdr:rowOff></xdr:from>'
            f'<xdr:ext cx="{max(1, int(w)) * _EMU}" cy="{max(1, int(h)) * _EMU}"/>'
            f'{body}<xdr:clientData/></xdr:oneCellAnchor>')


def _xfrm(x, y, w, h, rot=0.0, flip_h=False, flip_v=False):
    attrs = ""
    if rot:
        attrs += f' rot="{int(round(rot * 60000)) % 21600000}"'
    if flip_h:
        attrs += ' flipH="1"'
    if flip_v:
        attrs += ' flipV="1"'
    return (f'<a:xfrm{attrs}><a:off x="{int(x) * _EMU}" y="{int(y) * _EMU}"/>'
            f'<a:ext cx="{max(1, int(w)) * _EMU}" cy="{max(1, int(h)) * _EMU}"/>'
            '</a:xfrm>')


def _text_xml(shape):
    text = shape._text or ""
    if not text:
        return ('<xdr:txBody><a:bodyPr rtlCol="0" anchor="ctr"/><a:lstStyle/>'
                '<a:p><a:endParaRPr lang="en-US"/></a:p></xdr:txBody>')
    from PyQt5.QtCore import Qt
    al = int(shape._text_align)
    algn = "ctr" if al & int(Qt.AlignHCenter) else (
        "r" if al & int(Qt.AlignRight) else "l")
    sz = int(round(float(shape._font_size or 9) * 100))
    flags = ((' b="1"' if shape._bold else "")
             + (' i="1"' if shape._italic else "")
             + (' u="sng"' if shape._underline else ""))
    col = _fill_xml(shape._text_color or "#000000")
    paras = "".join(
        f'<a:p><a:pPr algn="{algn}"/><a:r><a:rPr lang="en-US" sz="{sz}"{flags}>'
        f'{col}</a:rPr><a:t>{escape(line)}</a:t></a:r></a:p>'
        for line in text.split("\n"))
    return (f'<xdr:txBody><a:bodyPr wrap="square" rtlCol="0" anchor="ctr"/>'
            f'<a:lstStyle/>{paras}</xdr:txBody>')


def _box(shape):
    """The shape's drawn rectangle on the unscrolled sheet."""
    r = shape._content_rect()
    return (shape.x() + r.x(), shape.y() + r.y(), r.width(), r.height())


def _sp(shape, sheet, sid):
    x, y, w, h = _box(shape)
    kind = shape._shape_type
    txbox = ' txBox="1"' if kind == "text_box" else ""
    if kind == "freeform":
        geom = _ink_geom(shape, w, h)
        fill = "<a:noFill/>"
    else:
        geom = (f'<a:prstGeom prst="{PRESET[kind]}"><a:avLst/>'
                '</a:prstGeom>')
        fill = _fill_xml(shape._fill_color)
    name = f"{kind.replace('_', ' ').title()} {sid}"
    macro = escape(getattr(shape, "_macro", "") or "", {'"': "&quot;"})
    if macro:
        macro = "[0]!" + macro
    body = (f'<xdr:sp macro="{macro}" textlink=""><xdr:nvSpPr>'
            f'<xdr:cNvPr id="{sid}" name="{escape(name)}" descr="{MARK} {sid}"/>'
            f'<xdr:cNvSpPr{txbox}/></xdr:nvSpPr><xdr:spPr>'
            f'{_xfrm(x, y, w, h, shape._rotation)}{geom}{fill}'
            f'{_line_xml(shape)}</xdr:spPr>{_text_xml(shape)}</xdr:sp>')
    return _anchor(sheet, x, y, w, h, body)


def _ink_geom(shape, w, h):
    pw, ph = max(1, int(w * _EMU)), max(1, int(h * _EMU))
    pts = shape._points or []
    if not pts:
        return '<a:prstGeom prst="line"><a:avLst/></a:prstGeom>'
    segs = [f'<a:moveTo><a:pt x="{int(pts[0][0] * pw)}" '
            f'y="{int(pts[0][1] * ph)}"/></a:moveTo>']
    for px, py in pts[1:]:
        segs.append(f'<a:lnTo><a:pt x="{int(px * pw)}" y="{int(py * ph)}"/>'
                    '</a:lnTo>')
    return ('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
            '<a:rect l="0" t="0" r="r" b="b"/><a:pathLst>'
            f'<a:path w="{pw}" h="{ph}" fill="none">{"".join(segs)}</a:path>'
            '</a:pathLst></a:custGeom>')


def _cxn(shape, sheet, sid, ids):
    from .shapes import _HEAD_END, _HEAD_START
    p1 = shape._endpoint_parent(0)
    p2 = shape._endpoint_parent(1)
    x, y = min(p1.x(), p2.x()), min(p1.y(), p2.y())
    w, h = abs(p2.x() - p1.x()), abs(p2.y() - p1.y())
    kind = shape._shape_type
    heads = ""
    if kind in _HEAD_START:
        heads += '<a:headEnd type="triangle"/>'
    if kind in _HEAD_END:
        heads += '<a:tailEnd type="triangle"/>'
    glue = ""
    for tag, g in (("stCxn", shape._glue[0]), ("endCxn", shape._glue[1])):
        if g and g[0] in ids:
            target_id, target_kind = ids[g[0]]
            idx = _site_map(target_kind).get(g[1], 0)
            glue += f'<a:{tag} id="{target_id}" idx="{idx}"/>'
    name = f"{kind.replace('_', ' ').title()} {sid}"
    body = (f'<xdr:cxnSp macro=""><xdr:nvCxnSpPr>'
            f'<xdr:cNvPr id="{sid}" name="{escape(name)}" descr="{MARK} {sid}"/>'
            f'<xdr:cNvCxnSpPr>{glue}</xdr:cNvCxnSpPr></xdr:nvCxnSpPr>'
            f'<xdr:spPr>{_xfrm(x, y, w, h, 0, p2.x() < p1.x(), p2.y() < p1.y())}'
            f'<a:prstGeom prst="{_CONNECTOR[kind]}"><a:avLst/></a:prstGeom>'
            f'{_line_xml(shape, heads)}</xdr:spPr></xdr:cxnSp>')
    return _anchor(sheet, x, y, max(w, 1), max(h, 1), body)


def anchors_for(sheet, shapes, first_id=1000):
    """DrawingML anchors (strings) for the *shapes* of *sheet*."""
    from .shapes import _SEGMENT_TYPES
    ids, out = {}, []
    nid = first_id
    for sh in shapes:
        ids[sh._uid] = (nid, sh._shape_type)
        nid += 1
    for sh in shapes:
        sid = ids[sh._uid][0]
        try:
            if sh._shape_type in _SEGMENT_TYPES:
                out.append(_cxn(sh, sheet, sid, ids))
            else:
                out.append(_sp(sh, sheet, sid))
        except Exception:
            import traceback
            traceback.print_exc()
    return out


# ── Adding them to the saved package ─────────────────────────────────
def _rels_path(part):
    return posixpath.join(posixpath.dirname(part), "_rels",
                          posixpath.basename(part) + ".rels")


def _resolve(base_part, target):
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(base_part),
                                             target))


def _sheet_parts(files):
    """{sheet name: worksheet part} from workbook.xml and its rels."""
    wb = ET.fromstring(files["xl/workbook.xml"])
    rels = ET.fromstring(files["xl/_rels/workbook.xml.rels"])
    targets = {r.get("Id"): _resolve("xl/workbook.xml", r.get("Target"))
               for r in rels.findall("pr:Relationship", NS)}
    out = {}
    for sh in wb.iter(f"{{{NS['s']}}}sheet"):
        out[sh.get("name")] = targets.get(sh.get(f"{{{NS['r']}}}id"))
    return out


_DRAWING_HEAD = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/'
    'spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/'
    'drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/'
    'officeDocument/2006/relationships">')
# Elements that must follow <drawing> in a worksheet (CT_Worksheet order).
_AFTER_DRAWING = ("legacyDrawing", "legacyDrawingHF", "drawingHF",
                  "picture", "oleObjects", "controls", "webPublishItems",
                  "tableParts", "extLst")


def _append(xml: str, body: str) -> str:
    """*body* (xdr:-prefixed anchors) added at the end of an existing
    drawing part, whatever prefix that part gives its root (openpyxl
    writes the spreadsheetDrawing namespace as the default one)."""
    m = list(re.finditer(r"</(?:[\w.-]+:)?wsDr\s*>", xml))
    if not m:
        raise ValueError("drawing part without a wsDr root")
    close = m[-1].start()
    root = re.search(r"<(?:[\w.-]+:)?wsDr\b[^>]*>", xml)
    decl = ""
    for p in ("xdr", "a", "r"):
        if f'xmlns:{p}="' not in root.group(0):
            decl += f' xmlns:{p}="{NS[p]}"'
    end = root.end() - (2 if root.group(0).endswith("/>") else 1)
    return xml[:end] + decl + xml[end:close] + body + xml[close:]


def inject(path, per_sheet: dict) -> None:
    """Add DrawingML *per_sheet* {sheet name: [anchor xml]} to the saved
    workbook at *path*."""
    per_sheet = {k: v for k, v in per_sheet.items() if v}
    if not per_sheet:
        return
    with zipfile.ZipFile(path) as zf:
        files = {n: zf.read(n) for n in zf.namelist()}
    parts = _sheet_parts(files)
    ct = files["[Content_Types].xml"].decode("utf-8")
    for name, anchors in per_sheet.items():
        ws_part = parts.get(name)
        if not ws_part or ws_part not in files:
            continue
        rels_part = _rels_path(ws_part)
        rels = files.get(rels_part, b"").decode("utf-8")
        drawing = None
        for m in re.finditer(r"<Relationship\b[^>]*>", rels):
            tag = m.group(0)
            if 'relationships/drawing"' in tag:
                t = re.search(r'Target="([^"]+)"', tag).group(1)
                drawing = _resolve(ws_part, t)
        body = "".join(anchors)
        if drawing and drawing in files:
            files[drawing] = _append(files[drawing].decode("utf-8"),
                                     body).encode()
            continue
        n = 1
        while f"xl/drawings/drawing{n}.xml" in files:
            n += 1
        drawing = f"xl/drawings/drawing{n}.xml"
        files[drawing] = (_DRAWING_HEAD + body + "</xdr:wsDr>").encode()
        ct = ct.replace("</Types>", f'<Override PartName="/{drawing}" '
                        f'ContentType="{_DRAWING_CT}"/></Types>')
        rid = "rIdKs1"
        rel = (f'<Relationship Id="{rid}" Type="{_DRAWING_REL}" '
               f'Target="/{drawing}"/>')
        if rels:
            rels = rels.replace("</Relationships>", rel + "</Relationships>")
        else:
            rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/'
                    f'package/2006/relationships">{rel}</Relationships>')
        files[rels_part] = rels.encode()
        ws = files[ws_part].decode("utf-8")
        tag = f'<drawing r:id="{rid}"/>'
        if 'xmlns:r="' not in ws[:600]:
            tag = (f'<drawing xmlns:r="{NS["r"]}" r:id="{rid}"/>')
        pos = None
        for after in _AFTER_DRAWING:
            m = re.search(rf"<{after}\b", ws)
            if m:
                pos = m.start() if pos is None else min(pos, m.start())
        if pos is None:
            pos = ws.rfind("</worksheet>")
        files[ws_part] = (ws[:pos] + tag + ws[pos:]).encode()
    files["[Content_Types].xml"] = ct.encode()
    fd, tmp = tempfile.mkstemp(suffix=".xlsx",
                               dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


# ── Reading ──────────────────────────────────────────────────────────
def _q(tag):
    p, t = tag.split(":")
    return f"{{{NS[p]}}}{t}"


def _color(node):
    if node is None:
        return None
    srgb = node.find("a:srgbClr", NS)
    if srgb is not None and srgb.get("val"):
        return "#" + srgb.get("val").upper()
    return None


def _style_from(shape, sppr, nv_txt=None):
    fill = sppr.find("a:solidFill", NS)
    if sppr.find("a:noFill", NS) is not None:
        shape._fill_color = None
    elif fill is not None:
        shape._fill_color = _color(fill) or shape._fill_color
    ln = sppr.find("a:ln", NS)
    if ln is not None:
        if ln.find("a:noFill", NS) is not None:
            shape._outline_width = 0.0
        else:
            shape._outline_color = _color(ln.find("a:solidFill", NS)) \
                or shape._outline_color or "#000000"
            if ln.get("w"):
                shape._outline_width = max(0.25, int(ln.get("w")) / 12700.0)
        pd = ln.find("a:prstDash", NS)
        if pd is not None:
            shape._dash = _DASH_BACK.get(pd.get("val"), "solid")
    xf = sppr.find("a:xfrm", NS)
    if xf is not None and xf.get("rot"):
        shape._rotation = int(xf.get("rot")) / 60000.0


def _text_from(shape, sp):
    tx = sp.find("xdr:txBody", NS)
    if tx is None:
        return
    lines = []
    for p in tx.findall("a:p", NS):
        lines.append("".join(t.text or "" for t in p.findall(".//a:t", NS)))
    shape._text = "\n".join(lines).strip("\n")
    rpr = tx.find(".//a:rPr", NS)
    if rpr is not None:
        if rpr.get("sz"):
            shape._font_size = int(rpr.get("sz")) / 100.0
        shape._bold = rpr.get("b") == "1"
        shape._italic = rpr.get("i") == "1"
        shape._underline = rpr.get("u") not in (None, "none")
        col = _color(rpr.find("a:solidFill", NS))
        if col:
            shape._text_color = col
    ppr = tx.find(".//a:pPr", NS)
    if ppr is not None:
        from PyQt5.QtCore import Qt
        shape._text_align = int({"ctr": Qt.AlignHCenter, "r": Qt.AlignRight}
                                .get(ppr.get("algn"), Qt.AlignLeft))


def _ink_points(sppr):
    """0..1 points of a custom-geometry path (a pen stroke), or []."""
    path = sppr.find("a:custGeom/a:pathLst/a:path", NS)
    if path is None:
        return []
    pw = float(path.get("w") or 0) or None
    ph = float(path.get("h") or 0) or None
    pts = [(float(p.get("x")), float(p.get("y")))
           for p in path.iter(_q("a:pt"))]
    if not pts:
        return []
    pw = pw or max(x for x, _ in pts) or 1.0
    ph = ph or max(y for _, y in pts) or 1.0
    return [(x / pw, y / ph) for x, y in pts]


def read_shapes(sheet, d_root, anchor_box, skip=()) -> int:
    """Recreate the shapes and connectors of a drawing part on *sheet*.
    *anchor_box(anc)* gives an anchor's (x, y, w, h) in pixels."""
    from PyQt5.QtCore import QPointF
    from .shapes import _PAD, EmbeddedShape
    vp = sheet.table.viewport()
    made, by_id, conns = 0, {}, []
    if not hasattr(sheet, "_shapes"):
        sheet._shapes = []
    for anc in list(d_root):
        box = anchor_box(anc)
        if box is None:
            continue
        x, y, w, h = box
        for el in list(anc):
            tag = el.tag.split("}")[-1]
            if tag not in ("sp", "cxnSp"):
                continue
            nv = el.find("xdr:nvSpPr/xdr:cNvPr", NS)
            if nv is None:
                nv = el.find("xdr:nvCxnSpPr/xdr:cNvPr", NS)
            if nv is not None and mark_id(nv.get("descr")) in skip:
                continue
            sppr = el.find("xdr:spPr", NS)
            if sppr is None:
                continue
            prst = sppr.find("a:prstGeom", NS)
            geom = prst.get("prst") if prst is not None else None
            if tag == "cxnSp" or (geom or "").endswith("Connector1") \
                    or geom == "line":
                conns.append((el, sppr, geom, x, y, w, h))
                continue
            kind = _KIND.get(geom or "rect", "rectangle")
            nvsp = el.find("xdr:nvSpPr/xdr:cNvSpPr", NS)
            if nvsp is not None and nvsp.get("txBox") == "1":
                kind = "text_box"
            points = _ink_points(sppr)
            if points:
                kind = "freeform"
            shape = EmbeddedShape(kind, vp)
            _style_from(shape, sppr)
            if points:
                shape._points = points
                shape._fill_color = None
            _text_from(shape, el)
            if el.get("macro"):
                from .xlsx_buttons import macro_name
                shape._apply_style({"macro": macro_name(el.get("macro"))})
            shape.move(int(x) - _PAD, int(y) - _PAD)
            shape.resize(max(12, int(w) + 2 * _PAD), max(12, int(h) + 2 * _PAD))
            shape.show()
            sheet._shapes.append(shape)
            if nv is not None:
                by_id[nv.get("id")] = shape
            made += 1
    for el, sppr, geom, x, y, w, h in conns:
        xf = sppr.find("a:xfrm", NS)
        fh = xf is not None and xf.get("flipH") == "1"
        fv = xf is not None and xf.get("flipV") == "1"
        p1 = QPointF(x + (w if fh else 0), y + (h if fv else 0))
        p2 = QPointF(x + (0 if fh else w), y + (0 if fv else h))
        ln = sppr.find("a:ln", NS)
        tail = ln is not None and ln.find("a:tailEnd", NS) is not None \
            and ln.find("a:tailEnd", NS).get("type") not in (None, "none")
        head = ln is not None and ln.find("a:headEnd", NS) is not None \
            and ln.find("a:headEnd", NS).get("type") not in (None, "none")
        base = ("elbow" if (geom or "").startswith("bent") else
                "curve" if (geom or "").startswith("curved") else "line")
        if base == "line":
            kind = "double_arrow" if head and tail else (
                "arrow" if head or tail else "line")
            if head and not tail:
                p1, p2 = p2, p1
        else:
            kind = base + ("_arrow" if head or tail else "")
            if head and not tail:
                p1, p2 = p2, p1
        shape = EmbeddedShape(kind, vp)
        _style_from(shape, sppr)
        shape._fill_color = None
        glue = [None, None]
        cnv = el.find("xdr:nvCxnSpPr/xdr:cNvCxnSpPr", NS)
        if cnv is not None:
            for i, tag in enumerate(("a:stCxn", "a:endCxn")):
                c = cnv.find(tag, NS)
                target = by_id.get(c.get("id")) if c is not None else None
                if target is not None:
                    smap = _site_map(target._shape_type)
                    idx = int(c.get("idx") or 0)
                    site = next((s for s, v in smap.items() if v == idx),
                                "e")
                    glue[i] = [target._uid, site]
            if head and not tail:
                glue.reverse()
        shape._glue = glue
        try:
            from .drawing import site_point
            for i in (0, 1):
                if glue[i]:
                    t = next(s for s in sheet._shapes
                             if s._uid == glue[i][0])
                    q = site_point(t, glue[i][1])
                    if i == 0:
                        p1 = q
                    else:
                        p2 = q
        except Exception:
            pass
        shape._set_endpoints_parent(p1, p2)
        shape.show()
        sheet._shapes.append(shape)
        made += 1
    return made
