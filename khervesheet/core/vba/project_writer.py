"""Writing a ``vbaProject.bin`` (MS-OVBA) from module source code, so a
workbook saved as .xlsm carries its macros back to Excel.

The project is written source-only: ``_VBA_PROJECT`` says there is no
compiled p-code, which makes Excel compile the source when it opens the
file.  When the workbook came from a file, that file's references (the
libraries its macros use) are kept.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os
import struct
import uuid
from typing import List, Optional

from .cfb import CompoundFile, write_compound
from .extract import VbaModule, _records, compress, decompress

ENC = "cp1252"

_REFS = [
    ("stdole", "*\\G{00020430-0000-0000-C000-000000000046}#2.0#0#"
               "C:\\Windows\\System32\\stdole2.tlb#OLE Automation"),
    ("Office", "*\\G{2DF8D04C-5BFA-101B-BDE5-00AA0044DE52}#2.0#0#"
               "C:\\Program Files\\Common Files\\Microsoft Shared\\OFFICE16"
               "\\MSO.DLL#Microsoft Office 16.0 Object Library"),
]
_FORMS_REF = ("MSForms", "*\\G{0D452EE1-E08F-101A-852E-02608C4D0BB4}#2.0#0#"
              "C:\\Windows\\System32\\FM20.DLL#Microsoft Forms 2.0 Object "
              "Library")
_FORMS_PACKAGE = "{AC9F2F90-E877-11CE-9F68-00AA00574A4F}"


def _rec(rid, body=b""):
    return struct.pack("<HI", rid, len(body)) + body


def _str_recs(rid, rid_u, text):
    return _rec(rid, text.encode(ENC, "replace")) + \
        _rec(rid_u, text.encode("utf-16-le"))


def _reference(name, libid):
    lib = libid.encode(ENC)
    body = struct.pack("<I", len(lib)) + lib + struct.pack("<IH", 0, 0)
    return (_str_recs(0x0016, 0x003E, name) +
            struct.pack("<HI", 0x000D, len(body)) + body)


def _original_references(original_bin: Optional[bytes]) -> Optional[bytes]:
    """The reference records of an existing project's dir stream."""
    if not original_bin:
        return None
    try:
        cf = CompoundFile(original_bin)
        root = next(p[:-3] for p in cf.listdir()
                    if p.endswith("vba/dir"))
        data = decompress(cf.read(root + "dir"))
    except Exception:
        return None
    out, pos, keep = bytearray(), 0, False
    for rid, body in _records(data):
        raw = data[pos:pos + 6 + len(body)]
        pos += 6 + len(body)
        if rid in (0x0016, 0x000D, 0x000E, 0x002F, 0x0033, 0x0030,
                   0x003E):
            keep = True
        if rid == 0x000F:            # PROJECTMODULES: the modules follow
            break
        if keep:
            out += raw
    return bytes(out) or None


def _attributes(m: VbaModule):
    attrs = [a for a in m.attributes
             if a.strip().lower().startswith("attribute vb_")
             and "." not in a.split("=")[0]]
    if any("vb_name" in a.lower() for a in attrs):
        attrs = [a for a in attrs if "vb_name" not in a.lower()]
    head = [f'Attribute VB_Name = "{m.name}"']
    if m.kind == "standard":
        return head
    if attrs:
        return head + attrs
    doc = m.kind == "document"
    if m.kind == "form":
        base = "".join("{%s}" % str(uuid.uuid4()).upper() for _ in "ab")
        return head + [
            f'Attribute VB_Base = "0{base}"',
            "Attribute VB_GlobalNameSpace = False",
            "Attribute VB_Creatable = False",
            "Attribute VB_PredeclaredId = True",
            "Attribute VB_Exposed = False",
            "Attribute VB_TemplateDerived = False",
            "Attribute VB_Customizable = False"]
    return head + [
        "Attribute VB_Base = \"0{00020820-0000-0000-C000-000000000046}\""
        if m.name.lower() == "thisworkbook" and doc else
        ("Attribute VB_Base = \"0{00020819-0000-0000-C000-000000000046}\""
         if doc else ""),
        "Attribute VB_GlobalNameSpace = False",
        "Attribute VB_Creatable = False",
        f"Attribute VB_PredeclaredId = {'True' if doc else 'False'}",
        f"Attribute VB_Exposed = {'True' if doc else 'False'}",
        "Attribute VB_TemplateDerived = False",
        "Attribute VB_Customizable = True",
    ]


def _source(m: VbaModule) -> bytes:
    lines = [a for a in _attributes(m) if a]
    code = m.code.replace("\r\n", "\n").rstrip("\n")
    text = "\r\n".join(lines + ([code] if code else [])) + "\r\n"
    return text.encode(ENC, "replace")


def _encrypt(data: bytes, project_id: str) -> str:
    """MS-OVBA 2.4.3.2 data encryption (CMG / DPB / GC values)."""
    seed = os.urandom(1)[0]
    version = 2
    key = sum(project_id.encode(ENC)) & 0xFF
    out = [seed, seed ^ version, seed ^ key]
    unenc1, enc1, enc2 = key, seed ^ key, seed ^ version
    payload = bytes([7] * ((seed & 6) // 2)) + \
        struct.pack("<I", len(data)) + data
    for i, b in enumerate(payload):
        e = b ^ ((enc2 + unenc1) & 0xFF)
        out.append(e)
        enc2, enc1, unenc1 = enc1, e, b
    return "".join(f"{b:02X}" for b in out)


def build_vba_project(modules: List[VbaModule],
                      original_bin: Optional[bytes] = None,
                      project_name: str = "VBAProject") -> bytes:
    """A vbaProject.bin holding *modules*."""
    mods = [m for m in modules if m.kind in ("standard", "class",
                                             "document", "form")]
    # Excel needs ThisWorkbook among the document modules
    if not any(m.name.lower() == "thisworkbook" for m in mods):
        mods.insert(0, VbaModule("ThisWorkbook", "", "document"))
    project_id = "{" + str(uuid.uuid4()).upper() + "}"

    d = bytearray()
    d += _rec(0x0001, struct.pack("<I", 1))           # SysKind: Win32
    d += _rec(0x004A, struct.pack("<I", 2))           # compat version
    d += _rec(0x0002, struct.pack("<I", 0x409))       # LCID
    d += _rec(0x0014, struct.pack("<I", 0x409))       # LCID invoke
    d += _rec(0x0003, struct.pack("<H", 1252))        # code page
    d += _rec(0x0004, project_name.encode(ENC))
    d += _str_recs(0x0005, 0x0040, "")                # doc string
    d += _str_recs(0x0006, 0x003D, "")                # help file
    d += _rec(0x0007, struct.pack("<I", 0))           # help context
    d += _rec(0x0008, struct.pack("<I", 0))           # lib flags
    d += struct.pack("<HIIH", 0x0009, 4, 1, 0)        # version 1.0
    d += _str_recs(0x000C, 0x003C, "")                # constants
    refs = _original_references(original_bin)
    if refs is None:
        refs = b"".join(_reference(n, lib) for n, lib in _REFS)
    forms = [m for m in mods if m.kind == "form"]
    if forms and _FORMS_REF[1][:43].encode(ENC) not in refs:
        refs += _reference(*_FORMS_REF)
    d += refs
    d += _rec(0x000F, struct.pack("<H", len(mods)))
    d += _rec(0x0013, struct.pack("<H", 0xFFFF))
    streams = {}
    for m in mods:
        d += _str_recs(0x0019, 0x0047, m.name)
        d += _str_recs(0x001A, 0x0032, m.name)
        d += _str_recs(0x001C, 0x0048, "")
        d += _rec(0x0031, struct.pack("<I", 0))       # source at 0
        d += _rec(0x001E, struct.pack("<I", 0))
        d += _rec(0x002C, struct.pack("<H", 0xFFFF))
        d += _rec(0x0021 if m.kind == "standard" else 0x0022)
        d += _rec(0x002B)
        streams["VBA/" + m.name] = compress(_source(m))
    for m in forms:                 # the layouts, as they were read
        designer = m.designer
        if not designer:
            from .oforms import Item
            from .oforms_write import build
            designer = build(Item("UserForm", m.name))
        for path, body in designer.items():
            streams[f"{m.name}/{path}"] = body
    d += _rec(0x0010)
    streams["VBA/dir"] = compress(bytes(d))
    streams["VBA/_VBA_PROJECT"] = b"\xcc\x61\xff\xff\x00\x00\x00"

    lines = [f'ID="{project_id}"']
    for m in mods:
        if m.kind == "document":
            lines.append(f"Document={m.name}/&H00000000")
        elif m.kind == "class":
            lines.append(f"Class={m.name}")
        elif m.kind == "form":
            if m is forms[0]:
                lines.append(f"Package={_FORMS_PACKAGE}")
            lines.append(f"BaseClass={m.name}")
        else:
            lines.append(f"Module={m.name}")
    lines += [f'Name="{project_name}"', 'HelpContextID="0"',
              'VersionCompatible32="393222000"',
              f'CMG="{_encrypt(bytes(4), project_id)}"',
              f'DPB="{_encrypt(bytes(1), project_id)}"',
              f'GC="{_encrypt(bytes([0xFF]), project_id)}"',
              "", "[Host Extender Info]",
              "&H00000001={3832D640-CF90-11CF-8E43-00A0C911005A};VBE;"
              "&H00000000", "", "[Workspace]"]
    lines += [f"{m.name}=0, 0, 0, 0, C" for m in mods]
    streams["PROJECT"] = ("\r\n".join(lines) + "\r\n").encode(ENC)
    wm = bytearray()
    for m in mods:
        wm += m.name.encode(ENC) + b"\0" + m.name.encode("utf-16-le") + \
            b"\0\0"
    wm += b"\0\0"
    streams["PROJECTwm"] = bytes(wm)
    return write_compound(streams)
