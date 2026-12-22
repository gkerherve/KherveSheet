"""Reading the VBA project out of an Excel macro workbook (.xlsm / .xlsb /
.xls): the modules' names, kinds and source code.

An .xlsm keeps its macros in ``xl/vbaProject.bin``, an OLE compound file.
Its ``VBA/dir`` stream (compressed, MS-OVBA 2.4.1) lists the modules and
where each module's compressed source starts inside its own stream; the
``PROJECT`` stream says which modules are standard, class or document
(ThisWorkbook, Sheet1) modules.  The container is read by ``cfb`` (no
dependency).  :func:`read_exported` reads a module the Visual Basic Editor
exported (.bas / .cls / .frm).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import base64
import io
import os
import re
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class VbaFormatError(ValueError):
    """The VBA project could not be read."""


@dataclass
class VbaModule:
    name: str
    code: str                       # the source, Attribute lines removed
    kind: str = "standard"          # standard | class | document | form
    attributes: List[str] = field(default_factory=list)
    #: a form's designer storage, stream by stream, as it was read (see
    #: ``oforms``): kept so that saving the file loses nothing
    designer: Optional[Dict[str, bytes]] = None

    def layout(self):
        """The form's controls (:class:`oforms.Item`), None for a module
        that is not a form."""
        if self.kind != "form":
            return None
        from .oforms import read_layout
        return read_layout(self.designer or {}, self.name)

    def to_dict(self) -> dict:
        out = {"name": self.name, "code": self.code, "kind": self.kind,
               "attributes": list(self.attributes)}
        if self.designer:
            out["designer"] = {
                k: base64.b64encode(v).decode("ascii")
                for k, v in self.designer.items()}
        return out

    @classmethod
    def from_dict(cls, d: dict) -> "VbaModule":
        designer = {}
        for k, v in (d.get("designer") or {}).items():
            try:
                designer[k] = base64.b64decode(v)
            except (ValueError, TypeError):
                continue
        return cls(d.get("name", "Module1"), d.get("code", ""),
                   d.get("kind", "standard"), list(d.get("attributes") or []),
                   designer or None)


# ── MS-OVBA compression ──────────────────────────────────────────────
def decompress(data: bytes) -> bytes:
    """MS-OVBA 2.4.1 decompression of a CompressedContainer."""
    if not data:
        return b""
    if data[0] != 0x01:
        raise VbaFormatError("not a compressed VBA container")
    out = bytearray()
    pos, n = 1, len(data)
    while pos + 1 < n:
        header = data[pos] | (data[pos + 1] << 8)
        chunk_start = pos
        pos += 2
        size = (header & 0x0FFF) + 3
        compressed = (header >> 15) & 1
        chunk_end = min(chunk_start + size, n)
        if not compressed:
            out += data[pos:pos + 4096]
            pos += 4096
            continue
        start = len(out)
        while pos < chunk_end:
            flags = data[pos]
            pos += 1
            for bit in range(8):
                if pos >= chunk_end:
                    break
                if not (flags >> bit) & 1:
                    out.append(data[pos])
                    pos += 1
                    continue
                token = data[pos] | (data[pos + 1] << 8)
                pos += 2
                diff = len(out) - start
                bits = max((diff - 1).bit_length(), 4)
                length_mask = 0xFFFF >> bits
                length = (token & length_mask) + 3
                offset = (token >> (16 - bits)) + 1
                if offset > len(out) - start:
                    raise VbaFormatError("bad copy token")
                src = len(out) - offset
                for i in range(length):
                    out.append(out[src + i])
        pos = chunk_end
    return bytes(out)


def compress(data: bytes) -> bytes:
    """MS-OVBA 2.4.1 compression (greedy matcher), the inverse of
    :func:`decompress`."""
    out = bytearray(b"\x01")
    for start in range(0, len(data), 4096):
        chunk = data[start:start + 4096]
        body = bytearray()
        i, n = 0, len(chunk)
        while i < n:
            flag_pos = len(body)
            body.append(0)
            flags = 0
            for bit in range(8):
                if i >= n:
                    break
                bits = max((i - 1).bit_length(), 4) if i else 4
                max_len = (0xFFFF >> bits) + 3
                max_off = 1 << (16 - bits)
                best_len, best_off = 0, 0
                if i:
                    lo = max(0, i - max_off)
                    limit = min(max_len, n - i)
                    j = chunk.rfind(chunk[i:i + 3], lo, i + 2) \
                        if limit >= 3 else -1
                    while j >= lo and limit >= 3:
                        k = 0
                        while k < limit and chunk[j + k] == chunk[i + k]:
                            k += 1
                        if k > best_len:
                            best_len, best_off = k, i - j
                            if k == limit:
                                break
                        j = chunk.rfind(chunk[i:i + 3], lo, j + 2) \
                            if j > lo else -1
                if best_len >= 3:
                    token = ((best_off - 1) << (16 - bits)) | (best_len - 3)
                    body += bytes((token & 0xFF, token >> 8))
                    flags |= 1 << bit
                    i += best_len
                else:
                    body.append(chunk[i])
                    i += 1
            body[flag_pos] = flags
        if len(body) > 4096:
            # Does not compress: store raw (a raw chunk is always 4096).
            out += (0x3FFF).to_bytes(2, "little")
            out += chunk + b"\x00" * (4096 - len(chunk))
        else:
            header = 0xB000 | (len(body) + 2 - 3)
            out += header.to_bytes(2, "little") + body
    return bytes(out)


# ── The dir stream ───────────────────────────────────────────────────
def _records(data: bytes):
    pos, n = 0, len(data)
    while pos + 6 <= n:
        rid = int.from_bytes(data[pos:pos + 2], "little")
        size = int.from_bytes(data[pos + 2:pos + 6], "little")
        pos += 6
        if rid == 0x0009:           # PROJECTVERSION: size says 4, is 6
            size = 6
        yield rid, data[pos:pos + size]
        pos += size
        if rid == 0x0010:           # dir terminator
            return


def _parse_dir(data: bytes):
    codepage = 1252
    modules, cur = [], None
    for rid, body in _records(data):
        if rid == 0x0003 and len(body) >= 2:
            codepage = int.from_bytes(body[:2], "little")
        elif rid == 0x0019:
            cur = {"name": body, "stream": None, "offset": 0,
                   "kind": "standard"}
            modules.append(cur)
        elif cur is None:
            continue
        elif rid == 0x0047:
            cur["uname"] = body.decode("utf-16-le", "replace")
        elif rid == 0x001A:
            cur["stream"] = body
        elif rid == 0x0032:
            cur["ustream"] = body.decode("utf-16-le", "replace")
        elif rid == 0x0031 and len(body) >= 4:
            cur["offset"] = int.from_bytes(body[:4], "little")
        elif rid == 0x0022:
            cur["kind"] = "class"       # class or document; PROJECT says
    enc = _codec(codepage)
    for m in modules:
        m["name"] = m.get("uname") or m["name"].decode(enc, "replace")
        raw = m.get("ustream") or (m["stream"] or b"").decode(enc, "replace")
        m["stream"] = raw or m["name"]
    return modules, enc


def _codec(codepage: int) -> str:
    try:
        name = f"cp{codepage}"
        "".encode(name)
        return name
    except LookupError:
        return "cp1252"


def _project_kinds(text: str) -> dict:
    """Module name (lower case) → kind, from the PROJECT stream."""
    kinds = {}
    for line in text.splitlines():
        key, _, val = line.partition("=")
        key = key.strip().lower()
        val = val.strip()
        if key == "module":
            kinds[val.lower()] = "standard"
        elif key == "class":
            kinds[val.lower()] = "class"
        elif key == "document":
            kinds[val.split("/")[0].lower()] = "document"
        elif key == "baseclass":
            kinds[val.split("/")[0].lower()] = "form"
    return kinds


_ATTR = re.compile(r"^\s*Attribute\s+VB_", re.I)


def split_attributes(source: str):
    """(attribute lines, code) — Attribute VB_… lines are hidden by the
    Visual Basic Editor and kept here only to be written back."""
    attrs, code = [], []
    for line in source.splitlines():
        (attrs if _ATTR.match(line) and not code else code).append(line)
    return attrs, "\n".join(code).strip("\n") + ("\n" if code else "")


_HEADER_END = re.compile(r"^\s*End\s*$", re.I)


def read_exported(text: str, filename: str = "") -> VbaModule:
    """A module exported from the Visual Basic Editor (.bas, .cls, .frm):
    the VERSION / BEGIN … END header goes, Attribute lines are kept and
    VB_Name gives the module its name."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[0].lstrip("\ufeff").upper().startswith("VERSION "):
        i, depth = 1, 0
        while i < len(lines):
            ln = lines[i].strip()
            if re.match(r"Begin\b", ln, re.I):
                depth += 1
            elif _HEADER_END.match(ln) and depth:
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            elif depth == 0 and ln:
                break
            i += 1
        lines = lines[i:]
    attrs, code = split_attributes("\n".join(lines))
    name = ""
    for a in attrs:
        m = re.match(r'\s*Attribute\s+VB_Name\s*=\s*"([^"]*)"', a, re.I)
        if m:
            name = m.group(1)
    if not name:
        name = re.sub(r"\W", "_", os.path.splitext(os.path.basename(
            filename))[0]) or "Module1"
    ext = os.path.splitext(filename)[1].lower()
    kind = {".cls": "class", ".frm": "form"}.get(ext, "standard")
    return VbaModule(name, code, kind, attrs)


def read_vba_project(data: bytes) -> List[VbaModule]:
    """The modules of a ``vbaProject.bin`` (or a legacy .xls)."""
    from .cfb import CfbError, CompoundFile
    try:
        cf = CompoundFile(bytes(data))
    except (CfbError, Exception) as exc:
        raise VbaFormatError(f"not a VBA project: {exc}") from exc
    root = _vba_root(cf)
    try:
        dir_data = decompress(cf.read(root + "dir"))
    except CfbError as exc:
        raise VbaFormatError(str(exc)) from exc
    modules, enc = _parse_dir(dir_data)
    kinds = {}
    proj = root[:-len("VBA/")] + "PROJECT"
    if cf.exists(proj):
        kinds = _project_kinds(cf.read(proj).decode(enc, "replace"))
    out = []
    for m in modules:
        path = root + m["stream"]
        if not cf.exists(path):
            continue
        stream = cf.read(path)
        try:
            src = decompress(stream[m["offset"]:]).decode(enc, "replace")
        except VbaFormatError:
            continue
        attrs, code = split_attributes(src.replace("\r\n", "\n"))
        kind = kinds.get(m["name"].lower(), m["kind"])
        designer = None
        if kind == "form":
            from .oforms import designer_streams
            designer = designer_streams(cf, m["stream"], root[:-len("VBA/")])
        out.append(VbaModule(m["name"], code, kind, attrs, designer))
    return out


def _vba_root(cf) -> str:
    """The storage path holding ``dir``, with a trailing "/" (``VBA/`` in
    a vbaProject.bin, ``_VBA_PROJECT_CUR/VBA/`` in a legacy .xls)."""
    for path in cf.listdir():
        parts = path.split("/")
        if parts[-1] == "dir" and len(parts) >= 2 and parts[-2] == "vba":
            return path[:-3]
    raise VbaFormatError("no VBA/dir stream")


def vba_bin_from_package(path_or_bytes) -> Optional[bytes]:
    """The raw ``vbaProject.bin`` of an .xlsm / .xlsb / .xltm, or None."""
    src = (io.BytesIO(path_or_bytes)
           if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes)
    try:
        with zipfile.ZipFile(src) as zf:
            for name in zf.namelist():
                if name.lower().endswith("vbaproject.bin"):
                    return zf.read(name)
    except zipfile.BadZipFile:
        return None
    return None


def read_macros(path_or_bytes) -> List[VbaModule]:
    """The VBA modules of an Excel file: an .xlsm-style package or a
    legacy .xls (the compound file itself).  [] when there are none."""
    data = path_or_bytes
    if not isinstance(data, (bytes, bytearray)):
        with open(path_or_bytes, "rb") as fh:
            data = fh.read()
    if data[:4] == b"PK\x03\x04":
        blob = vba_bin_from_package(bytes(data))
        if blob is None:
            return []
        return read_vba_project(blob)
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        try:
            return read_vba_project(bytes(data))
        except VbaFormatError:
            return []
    return []


def codenames_from_package(path_or_bytes) -> dict:
    """{code name: sheet name} of an .xlsm (Sheet1 → "Data" …), read from
    each worksheet's ``<sheetPr codeName=…>``."""
    src = (io.BytesIO(path_or_bytes)
           if isinstance(path_or_bytes, (bytes, bytearray)) else path_or_bytes)
    out = {}
    try:
        with zipfile.ZipFile(src) as zf:
            names = set(zf.namelist())
            wb = zf.read("xl/workbook.xml").decode("utf-8", "replace")
            rels = zf.read("xl/_rels/workbook.xml.rels").decode(
                "utf-8", "replace") if "xl/_rels/workbook.xml.rels" in names \
                else ""
            targets = {}
            for m in re.finditer(r"<Relationship\b[^>]*>", rels):
                tag = m.group(0)
                rid = re.search(r'\bId="([^"]+)"', tag)
                tgt = re.search(r'\bTarget="([^"]+)"', tag)
                if rid and tgt:
                    t = tgt.group(1).lstrip("/")
                    targets[rid.group(1)] = t if t.startswith("xl/") \
                        else "xl/" + t
            for m in re.finditer(r"<sheet\b[^>]*>", wb):
                tag = m.group(0)
                name = re.search(r'\bname="([^"]*)"', tag)
                rid = re.search(r'\br:id="([^"]+)"', tag) or \
                    re.search(r'\b\w+:id="([^"]+)"', tag)
                if not name or not rid:
                    continue
                part = targets.get(rid.group(1))
                if part not in names:
                    continue
                head = zf.read(part)[:4000].decode("utf-8", "replace")
                cn = re.search(r'<sheetPr\b[^>]*\bcodeName="([^"]+)"', head)
                if cn:
                    sheet = (name.group(1).replace("&amp;", "&")
                             .replace("&lt;", "<").replace("&gt;", ">")
                             .replace("&quot;", '"').replace("&apos;", "'"))
                    out[cn.group(1)] = sheet
    except (zipfile.BadZipFile, KeyError, OSError):
        return out
    return out
