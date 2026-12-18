"""Turning an .xlsx package into an .xlsm: the vbaProject.bin part, its
relationship and content types, and the code names that tie document
modules (ThisWorkbook, Sheet1 …) to the workbook and its sheets.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Dict, Optional

MACRO_MAIN = "application/vnd.ms-excel.sheet.macroEnabled.main+xml"
PLAIN_MAIN = ("application/vnd.openxmlformats-officedocument."
              "spreadsheetml.sheet.main+xml")
VBA_TYPE = "application/vnd.ms-office.vbaProject"
VBA_REL = "http://schemas.microsoft.com/office/2006/relationships/vbaProject"


def _esc(s):
    return (s.replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def _unesc(s):
    return (s.replace("&quot;", '"').replace("&lt;", "<")
            .replace("&gt;", ">").replace("&apos;", "'")
            .replace("&amp;", "&"))


def _set_code_name(xml: str, tag: str, code: str) -> str:
    """Put codeName="…" on <tag> (sheetPr / workbookPr), adding it."""
    m = re.search(rf"<{tag}\b[^>]*?(/?)>", xml)
    if m:
        el = m.group(0)
        if "codeName=" in el:
            new = re.sub(r'codeName="[^"]*"', f'codeName="{_esc(code)}"', el)
        else:
            new = el.replace(f"<{tag}", f'<{tag} codeName="{_esc(code)}"', 1)
        return xml[:m.start()] + new + xml[m.end():]
    return None


def add_vba(xlsx: bytes, vba_bin: bytes,
            codenames: Optional[Dict[str, str]] = None) -> bytes:
    """*xlsx* (bytes) as an .xlsm holding *vba_bin*; *codenames* maps a
    sheet's code name to its name (Sheet1 → "Data")."""
    src = zipfile.ZipFile(io.BytesIO(xlsx))
    parts = {n: src.read(n) for n in src.namelist()}
    src.close()

    ct = parts["[Content_Types].xml"].decode("utf-8")
    ct = ct.replace(PLAIN_MAIN, MACRO_MAIN)
    ct = re.sub(r'<Override\b[^>]*PartName="/xl/vbaProject\.bin"[^>]*/>',
                "", ct)
    if 'Extension="bin"' not in ct:
        ct = ct.replace("</Types>", f'<Default Extension="bin" '
                                    f'ContentType="{VBA_TYPE}"/></Types>')
    ct = ct.replace("</Types>", f'<Override PartName="/xl/vbaProject.bin" '
                                f'ContentType="{VBA_TYPE}"/></Types>')
    parts["[Content_Types].xml"] = ct.encode("utf-8")

    rels_name = "xl/_rels/workbook.xml.rels"
    rels = parts[rels_name].decode("utf-8")
    rels = re.sub(r'<Relationship\b[^>]*Target="vbaProject\.bin"[^>]*/>', "",
                  rels)
    ids = {int(x) for x in re.findall(r'Id="rId(\d+)"', rels)}
    rid = f"rId{max(ids, default=0) + 1}"
    rels = rels.replace("</Relationships>",
                        f'<Relationship Id="{rid}" Type="{VBA_REL}" '
                        f'Target="vbaProject.bin"/></Relationships>')
    parts[rels_name] = rels.encode("utf-8")
    parts["xl/vbaProject.bin"] = vba_bin

    # code names: the workbook is ThisWorkbook, each sheet its own
    wb_xml = parts["xl/workbook.xml"].decode("utf-8")
    new = _set_code_name(wb_xml, "workbookPr", "ThisWorkbook")
    if new is None:
        new = re.sub(r"(<workbook\b[^>]*>)",
                     r'\1<workbookPr codeName="ThisWorkbook"/>', wb_xml,
                     count=1)
    parts["xl/workbook.xml"] = new.encode("utf-8")
    by_name = {v: k for k, v in (codenames or {}).items()}
    targets = {}
    for m in re.finditer(r"<Relationship\b[^>]*>", rels):
        tag = m.group(0)
        i = re.search(r'\bId="([^"]+)"', tag)
        t = re.search(r'\bTarget="([^"]+)"', tag)
        if i and t:
            p = t.group(1).lstrip("/")
            targets[i.group(1)] = p if p.startswith("xl/") else "xl/" + p
    used = set(by_name.values())
    n = 0
    for m in re.finditer(r"<sheet\b[^>]*>", new):
        tag = m.group(0)
        name = re.search(r'\bname="([^"]*)"', tag)
        rid_m = re.search(r'\br:id="([^"]+)"', tag)
        if not name or not rid_m:
            continue
        part = targets.get(rid_m.group(1))
        if part not in parts:
            continue
        sheet = _unesc(name.group(1))
        code = by_name.get(sheet)
        if code is None:
            n += 1
            while f"Sheet{n}" in used:
                n += 1
            code = f"Sheet{n}"
            used.add(code)
        xml = parts[part].decode("utf-8")
        out = _set_code_name(xml, "sheetPr", code)
        if out is None:
            out = re.sub(r"(<worksheet\b[^>]*>)",
                         rf'\1<sheetPr codeName="{_esc(code)}"/>', xml,
                         count=1)
        parts[part] = out.encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        order = ["[Content_Types].xml"] + [p for p in parts
                                           if p != "[Content_Types].xml"]
        for p in order:
            zf.writestr(p, parts[p])
    return buf.getvalue()


def sheet_codenames(xlsx: bytes) -> Dict[str, str]:
    from .extract import codenames_from_package
    return codenames_from_package(xlsx)
