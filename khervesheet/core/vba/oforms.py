"""UserForm layouts: the controls of a form as the Visual Basic Editor's
designer stored them (Microsoft's MS-OFORMS format).

A form is a storage of ``vbaProject.bin`` named after its module.  Its
``f`` stream has the form's own properties and one "site" per control
(name, position, tab order …), ``o`` the controls' properties one after
the other, ``\\x03VBFrame`` the window's caption and size.  A Frame, a
Page or a MultiPage has a storage of its own inside (``i04``), read the
same way; a MultiPage adds ``x``, the order of its pages.

:func:`read_layout` turns those streams into a tree of :class:`Item`,
whose ``props`` have VBA's names in lower case, sizes in points.  Only
what differs from the default is there.  A damaged stream costs the
controls after the damage, never an exception.

The same tables of fields serve ``oforms_write``, which goes the other
way.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re
import struct
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

FRAME_STREAM = "\x03VBFrame"
COMPOBJ = "\x01CompObj"

#: nested containers read at most (a damaged file could loop)
MAX_DEPTH = 16
MAX_CONTROLS = 5000


class FormFormatError(ValueError):
    """A form's designer data could not be read."""


@dataclass
class Item:
    """A control (or the form itself, or a Page)."""
    kind: str
    name: str = ""
    props: dict = field(default_factory=dict)
    children: List["Item"] = field(default_factory=list)

    def walk(self):
        for c in self.children:
            yield c
            yield from c.walk()


# ── the field tables ─────────────────────────────────────────────────
# (bit of the property mask, name, how it is stored):
#   B H h I i   a number in the data block
#   S           a string: its length there, its text in the extra block
#   A           an array of strings, the same way
#   P           a pair of int32 (size, position) in the extra block
#   -           the bit itself is the value
#   G           a picture, after the structure
#   F           a font, after the structure
FORM = [(1, "BackColor", "I"), (2, "ForeColor", "I"),
        (3, "NextAvailableID", "I"), (6, "BooleanProperties", "I"),
        (7, "BorderStyle", "B"), (8, "MousePointer", "B"),
        (9, "ScrollBars", "B"), (10, "DisplayedSize", "P"),
        (11, "LogicalSize", "P"), (12, "ScrollPosition", "P"),
        (13, "GroupCnt", "I"), (15, "MouseIcon", "G"), (16, "Cycle", "B"),
        (17, "SpecialEffect", "B"), (18, "BorderColor", "I"),
        (19, "Caption", "S"), (20, "Font", "F"), (21, "Picture", "G"),
        (22, "Zoom", "I"), (23, "PictureAlignment", "B"),
        (24, "PictureTiling", "-"), (25, "PictureSizeMode", "B"),
        (26, "ShapeCookie", "I"), (27, "DrawBuffer", "I")]
SITE = [(0, "Name", "S"), (1, "Tag", "S"), (2, "ID", "i"),
        (3, "HelpContextID", "i"), (4, "BitFlags", "I"),
        (5, "ObjectStreamSize", "I"), (6, "TabIndex", "h"),
        (7, "ClsidCacheIndex", "H"), (8, "Position", "P"),
        (9, "GroupID", "H"), (11, "ControlTipText", "S"),
        (12, "RuntimeLicKey", "S"), (13, "ControlSource", "S"),
        (14, "RowSource", "S")]
BUTTON = [(0, "ForeColor", "I"), (1, "BackColor", "I"), (2, "Bits", "I"),
          (3, "Caption", "S"), (4, "PicturePosition", "I"),
          (5, "Size", "P"), (6, "MousePointer", "B"), (7, "Picture", "G"),
          (8, "Accelerator", "H"), (9, "NoFocusOnClick", "-"),
          (10, "MouseIcon", "G")]
LABEL = [(0, "ForeColor", "I"), (1, "BackColor", "I"), (2, "Bits", "I"),
         (3, "Caption", "S"), (4, "PicturePosition", "I"),
         (5, "Size", "P"), (6, "MousePointer", "B"),
         (7, "BorderColor", "I"), (8, "BorderStyle", "H"),
         (9, "SpecialEffect", "H"), (10, "Picture", "G"),
         (11, "Accelerator", "H"), (12, "MouseIcon", "G")]
IMAGE = [(2, "AutoSize", "-"), (3, "BorderColor", "I"),
         (4, "BackColor", "I"), (5, "BorderStyle", "B"),
         (6, "MousePointer", "B"), (7, "PictureSizeMode", "B"),
         (8, "SpecialEffect", "B"), (9, "Size", "P"), (10, "Picture", "G"),
         (11, "PictureAlignment", "B"), (12, "PictureTiling", "-"),
         (13, "Bits", "I"), (14, "MouseIcon", "G")]
MORPH = [(0, "Bits", "I"), (1, "BackColor", "I"), (2, "ForeColor", "I"),
         (3, "MaxLength", "I"), (4, "BorderStyle", "B"),
         (5, "ScrollBars", "B"), (6, "DisplayStyle", "B"),
         (7, "MousePointer", "B"), (8, "Size", "P"),
         (9, "PasswordChar", "H"), (10, "ListWidth", "I"),
         (11, "BoundColumn", "H"), (12, "TextColumn", "h"),
         (13, "ColumnCount", "h"), (14, "ListRows", "H"),
         (15, "cColumnInfo", "H"), (16, "MatchEntry", "B"),
         (17, "ListStyle", "B"), (18, "ShowDropButtonWhen", "B"),
         (20, "DropButtonStyle", "B"), (21, "MultiSelect", "B"),
         (22, "Value", "S"), (23, "Caption", "S"),
         (24, "PicturePosition", "I"), (25, "BorderColor", "I"),
         (26, "SpecialEffect", "I"), (27, "MouseIcon", "G"),
         (28, "Picture", "G"), (29, "Accelerator", "H"),
         (32, "GroupName", "S")]
SCROLL = [(0, "ForeColor", "I"), (1, "BackColor", "I"), (2, "Bits", "I"),
          (3, "Size", "P"), (4, "MousePointer", "B"), (5, "Min", "i"),
          (6, "Max", "i"), (7, "Position", "i"), (9, "PrevEnabled", "I"),
          (10, "NextEnabled", "I"), (11, "SmallChange", "i"),
          (12, "LargeChange", "i"), (13, "Orientation", "i"),
          (14, "ProportionalThumb", "h"), (15, "Delay", "I"),
          (16, "MouseIcon", "G")]
SPIN = [(0, "ForeColor", "I"), (1, "BackColor", "I"), (2, "Bits", "I"),
        (3, "Size", "P"), (5, "Min", "i"), (6, "Max", "i"),
        (7, "Position", "i"), (8, "PrevEnabled", "I"),
        (9, "NextEnabled", "I"), (10, "SmallChange", "i"),
        (11, "Orientation", "i"), (12, "Delay", "I"),
        (13, "MouseIcon", "G"), (14, "MousePointer", "B")]
TABS = [(0, "ListIndex", "i"), (1, "BackColor", "I"), (2, "ForeColor", "I"),
        (4, "Size", "P"), (5, "Items", "A"), (6, "MousePointer", "B"),
        (8, "TabOrientation", "I"), (9, "TabStyle", "I"),
        (10, "MultiRow", "-"), (11, "TabFixedWidth", "I"),
        (12, "TabFixedHeight", "I"), (13, "NoTooltips", "-"),
        (15, "TipStrings", "A"), (17, "Names", "A"), (18, "Bits", "I"),
        (19, "NewVersion", "-"), (20, "TabsAllocated", "I"),
        (21, "Tags", "A"), (22, "TabData", "I"), (23, "Accelerators", "A"),
        (24, "MouseIcon", "G")]
TEXT = [(0, "FontName", "S"), (1, "FontEffects", "I"),
        (2, "FontHeight", "I"), (4, "FontCharSet", "B"),
        (5, "FontPitchAndFamily", "B"), (6, "ParagraphAlign", "B"),
        (7, "FontWeight", "H")]
COLUMN = [(0, "ColumnWidth", "I")]
PAGES = [(1, "PageCount", "I"), (2, "ID", "I")]

#: extra blocks not in the order of their mask bits
_EXTRA = {id(SITE): ("Name", "Tag", "Position", "ControlTipText",
                     "RuntimeLicKey", "ControlSource", "RowSource"),
          id(FORM): ("DisplayedSize", "LogicalSize", "ScrollPosition",
                     "Caption"),
          id(BUTTON): ("Caption", "Size"), id(LABEL): ("Caption", "Size"),
          id(MORPH): ("Size", "Value", "Caption", "GroupName")}
#: pictures (and the form's font) after the structure, in this order
_STREAM = {id(FORM): ("MouseIcon", "Font", "Picture"),
           id(MORPH): ("MouseIcon", "Picture")}
_SIZES = {"B": 1, "H": 2, "h": 2, "I": 4, "i": 4, "S": 4, "A": 4,
          "G": 2, "F": 2}


def extra_order(spec):
    return _EXTRA.get(id(spec)) or [n for _b, n, how in spec
                                    if how in "SAP"]


def stream_order(spec):
    return _STREAM.get(id(spec)) or [n for _b, n, how in spec
                                     if how in "GF"]


#: ClsidCacheIndex → (kind, its field table)
CACHED = {7: ("Form", None), 12: ("Image", IMAGE), 14: ("Frame", None),
          15: ("Morph", MORPH), 16: ("SpinButton", SPIN),
          17: ("CommandButton", BUTTON), 18: ("TabStrip", TABS),
          21: ("Label", LABEL), 23: ("TextBox", MORPH),
          24: ("ListBox", MORPH), 25: ("ComboBox", MORPH),
          26: ("CheckBox", MORPH), 27: ("OptionButton", MORPH),
          28: ("ToggleButton", MORPH), 47: ("ScrollBar", SCROLL),
          57: ("MultiPage", None)}
CLSIDS = {"00024512-0000-0000-c000-000000000046": "RefEdit",
          "6e182020-f460-11ce-9bcd-00aa00608e01": "Frame",
          "46e31370-3f7a-11ce-bed6-00aa00611080": "MultiPage",
          "c62a69f0-16dc-11ce-9e98-00aa00574a4f": "Form"}
_DISPLAY = {1: "TextBox", 2: "ListBox", 3: "ComboBox", 4: "CheckBox",
            5: "OptionButton", 6: "ToggleButton", 7: "ComboBox"}

STDFONT = uuid.UUID("0be35203-8f91-11ce-9de3-00aa004bb851").bytes_le
STDPICTURE = uuid.UUID("0be35204-8f91-11ce-9de3-00aa004bb851").bytes_le
TEXTPROPS = uuid.UUID("afc20920-da4e-11ce-b943-00aa006887b4").bytes_le


# ── reading structures ───────────────────────────────────────────────
class Reader:
    def __init__(self, data: bytes, pos=0):
        self.data = data
        self.pos = pos

    def take(self, n) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise FormFormatError("the form's data stops short")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def num(self, code):
        return struct.unpack("<" + code, self.take(_SIZES[code]))[0]

    def align(self, n, base=0):
        over = (self.pos - base) % n
        if over:
            self.pos += n - over


def text(raw: bytes, compressed: bool) -> str:
    return raw.decode("latin-1" if compressed else "utf-16-le", "replace")


def _string(r: Reader, count, base):
    out = text(r.take(count & 0x7FFFFFFF), bool(count & 0x80000000))
    r.align(4, base)
    return out


def read_struct(r: Reader, spec, version=(0, 2), site=False) -> dict:
    """One property structure: header, mask, data block, extra block."""
    base = r.pos
    if site:
        if r.num("H") != 0:
            raise FormFormatError("not a control's site")
    elif (r.num("B"), r.num("B")) != version:
        raise FormFormatError("not a control's properties")
    size = r.num("H")
    end = r.pos + size
    if end > len(r.data):
        raise FormFormatError("the form's data stops short")
    mask = r.num("I")
    if spec is MORPH:
        mask |= r.num("I") << 32
    out = {}
    for bit, name, how in spec:
        if not mask >> bit & 1:
            continue
        if how == "-":
            out[name] = True
        elif how == "P":
            out[name] = None
        else:
            r.align(_SIZES[how], base)
            out[name] = r.num("I" if how in "SA" else
                              "H" if how in "GF" else how)
    r.align(4, base)
    kinds = {n: how for _b, n, how in spec}
    for name in extra_order(spec):
        if name not in out:
            continue
        if kinds[name] == "P":
            out[name] = struct.unpack("<ii", r.take(8))
        elif kinds[name] == "S":
            out[name] = _string(r, out[name], base)
        else:
            stop = r.pos + out[name]
            if stop > end:
                raise FormFormatError("the form's data stops short")
            items = []
            while r.pos < stop:
                items.append(_string(r, r.num("I"), base))
            out[name] = items
    r.pos = end
    for name in stream_order(spec):
        if name in out:
            out[name] = _font(r) if kinds[name] == "F" else _picture(r)
    return out


def _picture(r: Reader) -> bytes:
    if r.take(16) != STDPICTURE:
        raise FormFormatError("not a picture")
    if r.num("I") != 0x746C:
        raise FormFormatError("not a picture")
    return r.take(r.num("I"))


def _font(r: Reader) -> dict:
    guid = r.take(16)
    if guid == TEXTPROPS:
        return font_of(read_struct(r, TEXT))
    if guid != STDFONT:
        raise FormFormatError("not a font")
    r.take(1)                                   # version
    charset, flags, weight, height, n = struct.unpack("<HBHIB", r.take(10))
    out = {"name": r.take(n).decode("cp1252", "replace"),
           "size": round(height / 10000, 2)}
    if weight >= 600:
        out["bold"] = True
    for bit, key in ((2, "italic"), (4, "underline"), (8, "strikethrough")):
        if flags & bit:
            out[key] = True
    if charset not in (0, 1):
        out["charset"] = charset
    return out


def font_of(raw: dict) -> dict:
    """A TextProps as ``{name, size, bold …}`` (what is set)."""
    out = {}
    if raw.get("FontName"):
        out["name"] = raw["FontName"]
    if raw.get("FontHeight"):
        out["size"] = round(raw["FontHeight"] / 20, 2)
    fx = raw.get("FontEffects", 0)
    if fx & 1 or raw.get("FontWeight", 400) >= 600:
        out["bold"] = True
    for bit, key in ((2, "italic"), (4, "underline"), (8, "strikethrough")):
        if fx & bit:
            out[key] = True
    if raw.get("FontCharSet", 0) not in (0, 1):
        out["charset"] = raw["FontCharSet"]
    return out


# ── from raw fields to VBA's properties ──────────────────────────────
def points(himetric) -> float:
    """1/100 mm as points; the designer's grid (¼ pt) is given back
    exactly: 11.99 was 12."""
    pt = himetric * 72 / 2540
    near = round(pt * 4) / 4
    return near if abs(pt - near) < 0.035 else round(pt, 2)


def signed(color) -> int:
    """A colour as VBA's Long (system colours are negative)."""
    return color - (1 << 32) if color & 0x80000000 else color


#: bit of VariousPropertyBits → (property, value when set)
BITS = {0x2: "enabled", 0x4: "locked", 0x8: "backstyle",
        0x400: "columnheads", 0x800: "integralheight",
        0x1000: "matchrequired", 0x2000: "alignment",
        0x80000: "dragbehavior", 0x100000: "enterkeybehavior",
        0x200000: "enterfieldbehavior", 0x400000: "tabkeybehavior",
        0x800000: "wordwrap", 0x4000000: "selectionmargin",
        0x8000000: "autowordselect", 0x10000000: "autosize",
        0x20000000: "hideselection", 0x40000000: "autotab",
        0x80000000: "multiline"}
_AS_NUMBER = {"backstyle", "dragbehavior", "enterfieldbehavior"}
DEFAULT_BITS = {id(MORPH): 0x2C80081B, id(LABEL): 0x0080001B}
SITE_DEFAULT = 0x33

_PLAIN = {"MousePointer": "mousepointer", "BorderStyle": "borderstyle",
          "SpecialEffect": "specialeffect", "PicturePosition":
          "pictureposition", "PictureSizeMode": "picturesizemode",
          "PictureAlignment": "picturealignment", "PictureTiling":
          "picturetiling", "MaxLength": "maxlength", "ScrollBars":
          "scrollbars", "BoundColumn": "boundcolumn", "TextColumn":
          "textcolumn", "ColumnCount": "columncount", "ListRows":
          "listrows", "MatchEntry": "matchentry", "ListStyle": "liststyle",
          "ShowDropButtonWhen": "showdropbuttonwhen", "DropButtonStyle":
          "dropbuttonstyle", "GroupName": "groupname", "Min": "min",
          "Max": "max", "SmallChange": "smallchange", "LargeChange":
          "largechange", "Orientation": "orientation", "Delay": "delay",
          "TabOrientation": "taborientation", "TabStyle": "style",
          "MultiRow": "multirow", "Picture": "picture", "MouseIcon":
          "mouseicon", "Caption": "caption", "AutoSize": "autosize",
          "Cycle": "cycle", "Zoom": "zoom"}


def _control_props(kind, spec, raw) -> dict:
    out = {}
    for key, name in _PLAIN.items():
        if key in raw:
            out[name] = raw[key]
    for key in ("BackColor", "ForeColor", "BorderColor"):
        if key in raw:
            out[key.lower()] = signed(raw[key])
    if raw.get("Size"):
        out["width"], out["height"] = map(points, raw["Size"])
    if "Bits" in raw:
        for bit, name in BITS.items():
            on = bool(raw["Bits"] & bit)
            if on == bool(DEFAULT_BITS.get(id(spec), 0x1B) & bit):
                continue
            if name == "alignment":
                out[name] = 0 if on else 1
            else:
                out[name] = int(on) if name in _AS_NUMBER else on
    for key in ("Accelerator", "PasswordChar"):
        if raw.get(key):
            out[key.lower()] = chr(raw[key])
    if raw.get("NoFocusOnClick"):
        out["takefocusonclick"] = False
    if "ListWidth" in raw:
        out["listwidth"] = points(raw["ListWidth"])
    if kind == "ComboBox" and raw.get("DisplayStyle") == 7:
        out["style"] = 2
    if kind in ("SpinButton", "ScrollBar"):
        if "Position" in raw:
            out["value"] = raw["Position"]
    elif kind in ("CheckBox", "OptionButton", "ToggleButton"):
        v = raw.get("Value", "")
        out["value"] = None if v == "" else v not in ("0", "False")
        if raw.get("MultiSelect"):
            out["triplestate"] = True
    else:
        if "Value" in raw:
            out["value"] = raw["Value"]
        if "MultiSelect" in raw:
            out["multiselect"] = raw["MultiSelect"]
    if kind == "TabStrip":
        out["tabs"] = _tabs(raw)
        out["value"] = max(raw.get("ListIndex", 0), 0)
    return out


def _tabs(raw):
    names = raw.get("Names") or []
    out = []
    for i, caption in enumerate(raw.get("Items") or []):
        t = {"caption": caption,
             "name": names[i] if i < len(names) else f"Tab{i + 1}"}
        for key, name in (("TipStrings", "controltiptext"),
                          ("Tags", "tag"), ("Accelerators", "accelerator")):
            vals = raw.get(key) or []
            if i < len(vals) and vals[i]:
                t[name] = vals[i]
        flags = raw.get("_flags") or []
        if i < len(flags):
            if not flags[i] & 1:
                t["visible"] = False
            if not flags[i] & 2:
                t["enabled"] = False
        out.append(t)
    return out


def read_control(r: Reader, kind, spec) -> dict:
    """The properties at *r* of a control that keeps them in ``o``."""
    raw = read_struct(r, spec)
    if spec is MORPH and kind == "Morph":
        kind = _DISPLAY.get(raw.get("DisplayStyle", 1), "TextBox")
    props = _control_props(kind, spec, raw)
    if spec in (BUTTON, LABEL, MORPH, TABS):
        tp = read_struct(r, TEXT)
        font = font_of(tp)
        if font:
            props["font"] = font
        align = {2: 3, 3: 2}.get(tp.get("ParagraphAlign"))
        if align and spec in (LABEL, MORPH):
            props["textalign"] = align
    if raw.get("cColumnInfo"):
        widths = []
        for _ in range(raw["cColumnInfo"]):
            w = read_struct(r, COLUMN).get("ColumnWidth")
            widths.append("" if w is None else f"{points(w):g} pt")
        props["columnwidths"] = ";".join(widths)
    if spec is TABS:
        n = len(raw.get("Items") or [])
        raw["_flags"] = [r.num("I") for _ in range(n)
                         if r.pos + 4 <= len(r.data)]
        props["tabs"] = _tabs(raw)
    props["_kind"] = kind
    return props


# ── a container: its f, o (and x) streams ────────────────────────────
def _class_table(r: Reader):
    """The class ids of controls that are not Microsoft Forms' own."""
    out = []
    for _ in range(r.num("H")):
        if r.num("H") != 0:
            raise FormFormatError("bad class table")
        size = r.num("H")
        body = r.take(size)
        mask = struct.unpack_from("<I", body)[0] if size >= 4 else 0
        n = sum(1 for bit in (0, 1, 3) if mask >> bit & 1)
        guid = body[-16 * n:][:16] if n and mask & 1 else b""
        out.append(str(uuid.UUID(bytes_le=guid)) if len(guid) == 16
                   else "")
    return out


def _sites(r: Reader):
    count, _size = r.num("I"), r.num("I")
    if count > MAX_CONTROLS:
        raise FormFormatError("too many controls")
    base, left = r.pos, count
    while left > 0:
        r.num("B")                              # depth
        n = r.num("B")
        if n & 0x80:
            r.num("B")
            n &= 0x7F
        left -= max(n, 1)
    r.align(4, base)
    return count


class _Tree:
    def __init__(self, streams):
        self.streams = {k.lower(): v for k, v in streams.items()}
        self.problems = []
        self.made = 0

    def stream(self, path):
        return self.streams.get(path.lower(), b"")

    def container(self, item: Item, path: str, depth=0):
        """Fill *item* from the storage at *path* ("" or "i04/")."""
        if depth > MAX_DEPTH:
            self.problems.append("containers nested too deep")
            return
        try:
            self._container(item, path, depth)
        except (FormFormatError, struct.error) as exc:
            self.problems.append(f"{path}f: {exc}")

    def _container(self, item, path, depth):
        r = Reader(self.stream(path + "f"))
        raw = read_struct(r, FORM, (0, 4))
        flags = raw.get("BooleanProperties", 4)
        size = raw.pop("DisplayedSize", None)
        props = _control_props(item.kind, FORM, raw)
        if size:
            props["width"], props["height"] = map(points, size)
        if not flags & 4:
            props["enabled"] = False
        if raw.get("Font"):
            props["font"] = raw["Font"]
        if raw.get("LogicalSize"):
            props["scrollwidth"], props["scrollheight"] = map(
                points, raw["LogicalSize"])
        if raw.get("ScrollPosition"):
            props["scrollleft"], props["scrolltop"] = map(
                points, raw["ScrollPosition"])
        for key, value in props.items():
            item.props.setdefault(key, value)
        classes = [] if flags & 0x8000 else _class_table(r)
        count = _sites(r)
        o = Reader(self.stream(path + "o"))
        for _ in range(count):
            site = read_struct(r, SITE, site=True)
            self.made += 1
            if self.made > MAX_CONTROLS:
                raise FormFormatError("too many controls")
            child = self._child(site, classes, o, path, depth)
            item.children.append(child)
        if item.kind == "MultiPage":
            self._pages(item, path)

    def _child(self, site, classes, o, path, depth) -> Item:
        index = site.get("ClsidCacheIndex", 0x7FFF)
        if index & 0x8000:
            i = index & 0x7FFF
            clsid = classes[i] if i < len(classes) else ""
            kind = CLSIDS.get(clsid, "Unknown")
            spec = MORPH if kind == "RefEdit" else None
        else:
            clsid = ""
            kind, spec = CACHED.get(index, ("Unknown", None))
        child = Item(kind, site.get("Name", ""), _site_props(site))
        if clsid and kind == "Unknown":
            child.props["clsid"] = clsid
        n = site.get("ObjectStreamSize", 0)
        if spec is not None:
            start = o.pos
            try:
                body = Reader(o.data[start:start + n])
                for key, value in read_control(body, kind, spec).items():
                    if key == "_kind":
                        child.kind = value
                    else:
                        child.props.setdefault(key, value)
            except (FormFormatError, struct.error) as exc:
                self.problems.append(f"{path}{child.name}: {exc}")
            o.pos = start + n
        elif kind in ("Frame", "MultiPage", "Form"):
            if kind == "Form":
                child.kind = "Page"
            child.props["_id"] = site.get("ID", 0)
            self.container(child, f"{path}i{site.get('ID', 0):02d}/",
                           depth + 1)
        else:
            o.pos += n if site.get("BitFlags", SITE_DEFAULT) & 0x10 else 0
        return child

    def _pages(self, item, path):
        """A MultiPage's children: its pages in order, captioned as the
        tab strip says."""
        strip = next((c for c in item.children if c.kind == "TabStrip"),
                     None)
        pages = [c for c in item.children if c.kind == "Page"]
        order = self._page_ids(path)
        if order:
            pages.sort(key=lambda p: order.index(p.props.get("_id"))
                       if p.props.get("_id") in order else len(order))
        for page in pages:            # hidden there: just not in front
            page.props.pop("visible", None)
        if strip is not None:
            for key in ("font", "taborientation", "style", "multirow",
                        "value"):
                if key in strip.props:
                    item.props.setdefault(key, strip.props[key])
            for page, tab in zip(pages, strip.props.get("tabs", ())):
                page.props["caption"] = tab["caption"]
                for key in ("controltiptext", "accelerator", "visible",
                            "enabled", "tag"):
                    if key in tab:
                        page.props[key] = tab[key]
        item.children = pages

    def _page_ids(self, path):
        data = self.stream(path + "x")
        r, out = Reader(data), []
        try:
            while r.pos + 8 <= len(data):
                start = r.pos
                n = struct.unpack_from("<H", data, start + 2)[0]
                last = start + 4 + n
                raw = read_struct(r, PAGES)
                r.pos = last
                if "PageCount" in raw:
                    out = [r.num("i") for _ in range(min(
                        raw["PageCount"], (len(data) - last) // 4))]
                    break
        except (FormFormatError, struct.error):
            return []
        return out


def _site_props(site) -> dict:
    out = {}
    if site.get("Position"):
        out["left"], out["top"] = map(points, site["Position"])
    for key in ("Tag", "TabIndex", "ControlTipText", "ControlSource",
                "RowSource", "HelpContextID"):
        if key in site:
            out[key.lower()] = site[key]
    flags = site.get("BitFlags", SITE_DEFAULT)
    if not flags & 1:
        out["tabstop"] = False
    if not flags & 2:
        out["visible"] = False
    if flags & 4:
        out["default"] = True
    if flags & 8:
        out["cancel"] = True
    return out


# ── the window: \x03VBFrame ──────────────────────────────────────────
_LINE = re.compile(r"^\s*(\w+)\s*=\s*(.*?)\s*$")


def read_frame(data: bytes) -> dict:
    """Caption, size (points), StartUpPosition … of the form's window."""
    out = {}
    for line in data.decode("cp1252", "replace").splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        key, val = m.group(1).lower(), m.group(2)
        if val.startswith('"'):
            q = re.match(r'"((?:[^"]|"")*)"', val)
            val = q.group(1).replace('""', '"') if q else val.strip('"')
        else:
            q = re.match(r"-?\d+", val)
            if not q:
                continue
            val = int(q.group())
        if key in ("clientheight", "clientwidth", "clientleft",
                   "clienttop"):
            if isinstance(val, int):
                out[key] = round(val / 20, 2)
        elif key == "showmodal":
            out[key] = bool(val)
        elif key in ("caption", "startupposition", "tag", "enabled",
                     "righttoleft", "whatsthishelp", "helpcontextid"):
            out[key] = val
    return out


def read_layout(streams: Dict[str, bytes], name="UserForm1") -> Item:
    """The form whose designer storage holds *streams* (paths inside it:
    ``f``, ``o``, ``i04/f`` …).  What could not be read is described in
    ``props["_problems"]``."""
    tree = _Tree(streams)
    form = Item("UserForm", name)
    if tree.stream("f"):
        tree.container(form, "")
    else:
        tree.problems.append("the form has no layout")
    form.props.pop("caption", None)
    size = form.props.pop("width", None), form.props.pop("height", None)
    form.props.update(read_frame(tree.stream(FRAME_STREAM)))
    if size[0] is not None:
        form.props.setdefault("clientwidth", size[0])
        form.props.setdefault("clientheight", size[1])
    for c in form.walk():
        c.props.pop("_id", None)
    if tree.problems:
        form.props["_problems"] = tree.problems
    return form


# ── finding the storages ─────────────────────────────────────────────
def designer_streams(cf, name, prefix="") -> Optional[Dict[str, bytes]]:
    """The designer storage of form *name* in a compound file, its
    streams by the path inside it; None when it has none."""
    head = f"{prefix}{name}/".lower()
    out = {}
    for path in cf.stream_names():
        if path.lower().startswith(head):
            try:
                out[path[len(head):]] = cf.read(path)
            except ValueError:
                continue
    return out or None


def read_frx(data: bytes) -> Optional[Dict[str, bytes]]:
    """The designer streams of an exported form's ``.frx`` file."""
    from .cfb import SIGNATURE, CompoundFile
    at = data.find(SIGNATURE, 0, 4096)
    if at < 0:
        return None
    try:
        cf = CompoundFile(data[at:])
        return {p: cf.read(p) for p in cf.stream_names()}
    except (ValueError, struct.error, IndexError):
        return None


__all__ = ["Item", "FormFormatError", "read_layout", "read_frame",
           "designer_streams", "read_frx"]
