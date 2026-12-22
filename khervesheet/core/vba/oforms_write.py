"""Writing a UserForm's designer storage (MS-OFORMS), the inverse of
``oforms.read_layout``: for forms made here rather than in Excel's
Visual Basic Editor, so that they are saved like any other.

    form = Item("UserForm", "AskName", {"caption": "Your name",
        "clientwidth": 200, "clientheight": 90}, [
        Item("Label", "Label1", {"caption": "Name:", "left": 8, …}), …])
    module = VbaModule("AskName", code, "form", designer=build(form))

Sizes are in points.  A form read from a file keeps its own streams and
never comes through here.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import struct
import uuid
from typing import Dict

from .oforms import (BITS, BUTTON, COLUMN, COMPOBJ, DEFAULT_BITS, FORM,
                     FRAME_STREAM, IMAGE, LABEL, MORPH, PAGES, SCROLL, SITE,
                     SPIN, STDFONT, STDPICTURE, TABS, TEXT, Item,
                     _PLAIN, _SIZES, extra_order, stream_order)

#: kind → (its index in the class cache, field table)
_KINDS = {"Image": (12, IMAGE), "SpinButton": (16, SPIN),
          "CommandButton": (17, BUTTON), "TabStrip": (18, TABS),
          "Label": (21, LABEL), "TextBox": (23, MORPH),
          "ListBox": (24, MORPH), "ComboBox": (25, MORPH),
          "CheckBox": (26, MORPH), "OptionButton": (27, MORPH),
          "ToggleButton": (28, MORPH), "ScrollBar": (47, SCROLL),
          "RefEdit": (0x8000, MORPH), "Frame": (14, None),
          "MultiPage": (57, None), "Page": (7, None)}
_DISPLAY = {"TextBox": 1, "ListBox": 2, "ComboBox": 3, "CheckBox": 4,
            "OptionButton": 5, "ToggleButton": 6, "RefEdit": 1}
_TABLES = {id(FORM): (0, 4)}

#: the class table of a form with a RefEdit, which is Excel's control
_REFEDIT_CLASS = bytes.fromhex(
    "00003800" "4b00000000000000" "1245020000000000c000000000000046"
    "121dd28b42ecce119e0d00aa006002f3" "1845020000000000c000000000000046")

_CLASSES = {
    "Frame": ("6e182020-f460-11ce-9bcd-00aa00608e01",
              "Microsoft Forms 2.0 Frame", "Forms.Frame.1"),
    "Page": ("c62a69f0-16dc-11ce-9e98-00aa00574a4f",
             "Microsoft Forms 2.0 Form", "Forms.Form.1"),
    "MultiPage": ("46e31370-3f7a-11ce-bed6-00aa00611080",
                  "Microsoft Forms 2.0 Form", "Forms.MultiPage.1"),
    "UserForm": ("", "Microsoft Forms 2.0 Form", "")}


def himetric(pt) -> int:
    return int(round(pt * 2540 / 72))


def _bytes(s):
    """(count with its "one byte per character" flag, the bytes)"""
    try:
        raw = s.encode("latin-1")
        return len(raw) | 0x80000000, raw
    except UnicodeEncodeError:
        raw = s.encode("utf-16-le")
        return len(raw), raw


def _pad(b, n=4):
    return b + b"\0" * (-len(b) % n)


def pack(spec, raw, site=False) -> bytes:
    """A property structure holding *raw*'s fields."""
    mask, data, extra = 0, bytearray(), {}
    head = 12 if spec is MORPH else 8

    def put(code, value):
        size = _SIZES[code]
        while (head + len(data)) % size:
            data.append(0)
        data.extend(struct.pack("<" + code, value))
    for bit, name, how in spec:
        value = raw.get(name)
        if value is None or how == "-" and not value:
            continue
        mask |= 1 << bit
        if how == "-":
            continue
        if how == "P":
            extra[name] = struct.pack("<ii", *value)
        elif how == "S":
            count, body = _bytes(value)
            put("I", count)
            extra[name] = _pad(body)
        elif how == "A":
            body = b""
            for s in value:
                count, chars = _bytes(s)
                body += struct.pack("<I", count) + _pad(chars)
            put("I", len(body))
            extra[name] = body
        elif how in "GF":
            put("H", 0xFFFF)
        else:
            put(how, value)
    body = struct.pack("<Q" if spec is MORPH else "<I", mask) + \
        _pad(bytes(data)) + b"".join(extra[n] for n in extra_order(spec)
                                     if n in extra)
    head = b"\0\0" if site else bytes(_TABLES.get(id(spec), (0, 2)))
    out = head + struct.pack("<H", len(body)) + body
    for name in stream_order(spec):
        value = raw.get(name)
        if value is None:
            continue
        out += _font(value) if name == "Font" else \
            STDPICTURE + struct.pack("<II", 0x746C, len(value)) + value
    return out


def _font(f) -> bytes:
    name = f.get("name", "Tahoma").encode("cp1252", "replace")[:255]
    flags = sum(bit for bit, key in ((2, "italic"), (4, "underline"),
                                     (8, "strikethrough")) if f.get(key))
    return STDFONT + struct.pack(
        "<BHBHIB", 1, 0, flags, 700 if f.get("bold") else 400,
        int(round(f.get("size", 8.25) * 10000)), len(name)) + name


def _text_props(p, align=None) -> bytes:
    f = p.get("font") or {}
    fx = sum(bit for bit, key in ((1, "bold"), (2, "italic"),
                                  (4, "underline"), (8, "strikethrough"))
             if f.get(key))
    return pack(TEXT, {
        "FontName": f.get("name", "Tahoma"), "FontEffects": fx or None,
        "FontHeight": int(round(f.get("size", 8.25) * 20)),
        "FontCharSet": f.get("charset", 0), "FontPitchAndFamily": 2,
        "ParagraphAlign": align,
        "FontWeight": 700 if f.get("bold") else None})


def _raw(item: Item, spec) -> dict:
    """The structure's fields for *item*'s properties."""
    p, out = item.props, {}
    for key, name in _PLAIN.items():
        if name in p:
            out[key] = p[name]
    for key in ("BackColor", "ForeColor", "BorderColor"):
        if key.lower() in p:
            out[key] = p[key.lower()] & 0xFFFFFFFF
    if spec is FORM:
        return out
    out["Size"] = (himetric(p.get("width", 72)), himetric(
        p.get("height", 18)))
    base = bits = DEFAULT_BITS.get(id(spec), 0x1B)
    for bit, name in BITS.items():
        if name in p:
            on = not p[name] if name == "alignment" else bool(p[name])
            bits = bits | bit if on else bits & ~bit
    if spec is MORPH and item.kind in ("ComboBox",):
        bits |= 0x4000 if p.get("style", 0) == 0 else 0
    if bits != base or spec is MORPH:
        out["Bits"] = bits
    for key in ("Accelerator", "PasswordChar"):
        if p.get(key.lower()):
            out[key] = ord(p[key.lower()][0])
    if p.get("takefocusonclick") is False:
        out["NoFocusOnClick"] = True
    if "listwidth" in p:
        out["ListWidth"] = himetric(p["listwidth"])
    kind = item.kind
    if kind in ("SpinButton", "ScrollBar"):
        out["Position"] = p.get("value")
    elif spec is MORPH:
        out["DisplayStyle"] = 7 if kind == "ComboBox" and \
            p.get("style") == 2 else _DISPLAY[kind]
        if kind in ("CheckBox", "OptionButton", "ToggleButton"):
            v = p.get("value", False)
            out["Value"] = "" if v is None else str(int(bool(v)))
            out["MultiSelect"] = 1 if p.get("triplestate") else None
            out.setdefault("BackColor", 0x8000000F)
            out.setdefault("ForeColor", 0x80000012)
        else:
            out["Value"] = p.get("value")
            out["MultiSelect"] = p.get("multiselect")
        if kind == "ComboBox":
            out.setdefault("ShowDropButtonWhen", 2)
            out.setdefault("MatchEntry", 1)
        elif kind == "ListBox":
            out.setdefault("ScrollBars", 3)
            out.setdefault("MatchEntry", 0)
        if p.get("columnwidths"):
            out["cColumnInfo"] = len(p["columnwidths"].split(";"))
    elif kind == "TabStrip":
        tabs = p.get("tabs") or []
        out.update({
            "ListIndex": p.get("value", 0),
            "Items": [t.get("caption", "") for t in tabs],
            "TipStrings": [t.get("controltiptext", "") for t in tabs],
            "Names": [t.get("name", f"Tab{i}") for i, t in
                      enumerate(tabs, 1)],
            "NewVersion": True, "TabsAllocated": len(tabs),
            "Tags": [t.get("tag", "") for t in tabs],
            "TabData": len(tabs),
            "Accelerators": [t.get("accelerator", "") for t in tabs]})
        out.pop("Caption", None)
    return out


def _object(item: Item, spec) -> bytes:
    """What goes into ``o`` for *item*."""
    p = item.props
    out = pack(spec, _raw(item, spec))
    if spec in (BUTTON, LABEL, MORPH, TABS):
        align = {2: 3, 3: 2}.get(p.get("textalign"))
        if align is None and spec is BUTTON:
            align = 3
        out += _text_props(p, align)
    if spec is MORPH and p.get("columnwidths"):
        for w in p["columnwidths"].split(";"):
            w = w.strip().lower().replace("pt", "").strip()
            out += pack(COLUMN, {"ColumnWidth": himetric(float(w))
                                 if w else None})
    if spec is TABS:
        for t in p.get("tabs") or []:
            out += struct.pack("<I", (1 if t.get("visible", True) else 0) |
                               (2 if t.get("enabled", True) else 0))
    return out


class _Builder:
    def __init__(self):
        self.streams: Dict[str, bytes] = {}
        self.last_id = 0

    def new_id(self):
        self.last_id += 1
        return self.last_id

    def container(self, item: Item, path: str):
        p = item.props
        kids = list(item.children)
        ids = [self.new_id() for _ in kids]
        if item.kind == "MultiPage":
            kids.insert(0, Item("TabStrip", "", {
                "width": p.get("width", 150), "height": p.get("height", 80),
                "value": p.get("value", 0), "font": p.get("font"),
                **{key: p[key] for key in ("style", "taborientation",
                                           "multirow", "backcolor",
                                           "forecolor") if key in p},
                "tabs": [{"caption": k.props.get("caption", k.name),
                          "name": f"Tab{i}", **{
                              key: k.props[key] for key in
                              ("accelerator", "controltiptext", "visible",
                               "enabled") if key in k.props}}
                         for i, k in enumerate(item.children, 1)]}))
            ids.insert(0, self.new_id())
        o, sites = b"", b""
        refedit = any(k.kind == "RefEdit" for k in kids)
        front = p.get("value", 0) or 0
        for tab, (kid, number) in enumerate(zip(kids, ids)):
            cache, spec = _KINDS[kid.kind]
            body = b""
            if spec is not None:
                body = _object(kid, spec)
                o += body
            else:
                self.container(kid, f"{path}i{number:02d}/")
            k = kid.props
            flags = 0x33 if spec is not None else 0x23
            if k.get("tabstop") is False:
                flags &= ~1
            hidden = k.get("visible") is False if kid.kind != "Page" else \
                tab - 1 != front
            flags = flags & ~2 if hidden else flags
            flags |= 4 * bool(k.get("default")) + 8 * bool(k.get("cancel"))
            sites += pack(SITE, {
                "Name": kid.name or None, "Tag": k.get("tag"),
                "ID": number, "BitFlags": flags,
                "HelpContextID": k.get("helpcontextid"),
                "ObjectStreamSize": len(body) if spec is not None else None,
                "TabIndex": k.get("tabindex", tab), "ClsidCacheIndex": cache,
                "Position": (himetric(k.get("left", 0)),
                             himetric(k.get("top", 0))),
                "ControlTipText": k.get("controltiptext"),
                "ControlSource": k.get("controlsource"),
                "RowSource": k.get("rowsource")}, site=True)
        raw = _raw(item, FORM)
        for key in ("Caption", "Bits", "AutoSize", "Orientation"):
            if item.kind != "Frame" or key != "Caption":
                raw.pop(key, None)
        size = (himetric(p.get("clientwidth", p.get("width", 240))),
                himetric(p.get("clientheight", p.get("height", 180))))
        raw.update({
            "NextAvailableID": self.last_id + 1,
            "BooleanProperties": (4 if p.get("enabled", True) else 0) |
            (0xC000 if item.kind == "MultiPage" else 0),
            "DisplayedSize": size,
            "LogicalSize": (himetric(p.get("scrollwidth", 0)),
                            himetric(p.get("scrollheight", 0))),
            "Font": p.get("font"), "ShapeCookie": 1, "DrawBuffer": 32000})
        f = pack(FORM, raw)
        if item.kind != "MultiPage":
            f += struct.pack("<H", int(refedit))
            if refedit:
                f += _REFEDIT_CLASS
        depths = _pad(b"".join(b"\0\x01" for _ in kids))
        f += struct.pack("<II", len(kids), len(depths) + len(sites)) + \
            depths + sites
        self.streams[path + "f"] = f
        self.streams[path + "o"] = o
        self.streams[path + COMPOBJ] = _compobj(item.kind)
        if item.kind == "MultiPage":
            n = len(kids) - 1
            self.streams[path + "x"] = pack(PAGES, {}) * (n + 1) + \
                pack(PAGES, {"PageCount": n, "ID": ids[0]}) + \
                struct.pack(f"<{n}i", *ids[1:])


def _compobj(kind) -> bytes:
    guid, user, prog = _CLASSES[kind]

    def s(text):
        raw = text.encode("ascii") + b"\0" if text else b""
        return struct.pack("<I", len(raw)) + raw
    return struct.pack("<HHII", 1, 0xFFFE, 0xA03, 0xFFFFFFFF) + (
        uuid.UUID(guid).bytes_le if guid else bytes(16)) + s(user) + \
        s("Embedded Object") + s(prog) + \
        struct.pack("<I", 0x71B239F4) + bytes(12)


def frame_text(form: Item) -> bytes:
    p = form.props

    def tw(key, default):
        return int(round(p.get(key, default) * 20))
    caption = str(p.get("caption", form.name)).replace('"', '""')
    lines = ["VERSION 5.00",
             "Begin {C62A69F0-16DC-11CE-9E98-00AA00574A4F} "
             f"{form.name} ",
             f'   Caption         =   "{caption}"',
             f"   ClientHeight    =   {tw('clientheight', 180)}",
             f"   ClientLeft      =   {tw('clientleft', 5.25)}",
             f"   ClientTop       =   {tw('clienttop', 21.75)}",
             f"   ClientWidth     =   {tw('clientwidth', 240)}"]
    if p.get("showmodal") is False:
        lines.append("   ShowModal       =   0   'False")
    lines += [f"   StartUpPosition =   {p.get('startupposition', 1)}",
              "   TypeInfoVer     =   1", "End", ""]
    return "\r\n".join(lines).encode("cp1252", "replace")


def build(form: Item) -> Dict[str, bytes]:
    """The designer streams of *form* (paths inside its storage)."""
    b = _Builder()
    b.container(form, "")
    b.streams[FRAME_STREAM] = frame_text(form)
    return b.streams


__all__ = ["build", "pack", "himetric"]
