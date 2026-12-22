"""Compound File Binary (MS-CFB) — the OLE container a vbaProject.bin and
a legacy .xls are: read its streams, and write a new one.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import struct
from typing import Dict, List, Optional

SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FREESECT, ENDOFCHAIN, FATSECT, DIFSECT = (0xFFFFFFFF, 0xFFFFFFFE,
                                          0xFFFFFFFD, 0xFFFFFFFC)
NOSTREAM = 0xFFFFFFFF


class CfbError(ValueError):
    pass


class CompoundFile:
    """The streams of a compound file, by path (``"VBA/dir"``)."""

    def __init__(self, data: bytes):
        if data[:8] != SIGNATURE:
            raise CfbError("not a compound file")
        self.data = data
        (self.sector_shift, self.mini_shift) = struct.unpack_from(
            "<HH", data, 0x1E)
        self.sector = 1 << self.sector_shift
        self.mini = 1 << self.mini_shift
        (n_dir, n_fat, first_dir, _tx, self.cutoff, first_minifat, n_minifat,
         first_difat, n_difat) = struct.unpack_from("<IIIIIIIII", data, 0x28)
        difat = list(struct.unpack_from("<109I", data, 0x4C))
        sect = first_difat
        per = self.sector // 4 - 1
        guard = 0
        while sect not in (ENDOFCHAIN, FREESECT) and guard < 100000:
            vals = struct.unpack_from(f"<{per + 1}I", data,
                                      self._off(sect))
            difat.extend(vals[:per])
            sect = vals[per]
            guard += 1
        fat_sectors = [s for s in difat if s not in (FREESECT, ENDOFCHAIN)]
        fat_sectors = fat_sectors[:n_fat] if n_fat else fat_sectors
        per_sector = self.sector // 4
        self.fat = []
        for s in fat_sectors:
            self.fat.extend(struct.unpack_from(f"<{per_sector}I", data,
                                               self._off(s)))
        dir_data = self._chain_bytes(first_dir)
        self.entries = []
        for i in range(len(dir_data) // 128):
            self.entries.append(self._entry(dir_data[i * 128:(i + 1) * 128]))
        root = self.entries[0]
        self.ministream = self._chain_bytes(root["start"])[:root["size"]] \
            if root["start"] != ENDOFCHAIN else b""
        mf = self._chain_bytes(first_minifat) if n_minifat else b""
        self.minifat = list(struct.unpack_from(f"<{len(mf) // 4}I", mf)) \
            if mf else []
        self.paths: Dict[str, dict] = {}
        self._walk(root["child"], "")

    def _off(self, sect):
        return (sect + 1) * self.sector

    def _chain(self, start, table):
        out, seen = [], set()
        s = start
        while s not in (ENDOFCHAIN, FREESECT) and s < len(table):
            if s in seen:
                raise CfbError("sector chain loops")
            seen.add(s)
            out.append(s)
            s = table[s]
        return out

    def _chain_bytes(self, start):
        return b"".join(self.data[self._off(s):self._off(s) + self.sector]
                        for s in self._chain(start, self.fat))

    @staticmethod
    def _entry(raw):
        nlen = struct.unpack_from("<H", raw, 0x40)[0]
        name = raw[:max(0, nlen - 2)].decode("utf-16-le", "replace")
        typ = raw[0x42]
        left, right, child = struct.unpack_from("<III", raw, 0x44)
        start, size = struct.unpack_from("<IQ", raw, 0x74)
        return {"name": name, "type": typ, "left": left, "right": right,
                "child": child, "start": start, "size": size & 0xFFFFFFFF
                if size >> 32 else size}

    def _walk(self, idx, prefix, depth=0):
        stack = [idx]
        seen = set()
        while stack:
            i = stack.pop()
            if i == NOSTREAM or i >= len(self.entries) or i in seen:
                continue
            seen.add(i)
            e = self.entries[i]
            stack.append(e["left"])
            stack.append(e["right"])
            path = prefix + e["name"]
            self.paths[path.lower()] = e
            if e["type"] == 1 and depth < 32:
                self._walk(e["child"], path + "/", depth + 1)

    def listdir(self) -> List[str]:
        return sorted(p for p, e in self.paths.items() if e["type"] == 2)

    def exists(self, path) -> bool:
        return path.lower() in self.paths

    def read(self, path) -> bytes:
        e = self.paths.get(path.lower())
        if e is None or e["type"] != 2:
            raise CfbError(f"no stream {path}")
        size = e["size"]
        if size < self.cutoff:
            out = b"".join(
                self.ministream[s * self.mini:(s + 1) * self.mini]
                for s in self._chain(e["start"], self.minifat))
        else:
            out = self._chain_bytes(e["start"])
        return out[:size]

    def stream_names(self):
        """Paths as they were written (case kept)."""
        out = []

        def walk(idx, prefix, depth=0):
            stack, seen = [idx], set()
            while stack:
                i = stack.pop()
                if i == NOSTREAM or i >= len(self.entries) or i in seen:
                    continue
                seen.add(i)
                e = self.entries[i]
                stack += [e["left"], e["right"]]
                if e["type"] == 2:
                    out.append(prefix + e["name"])
                elif e["type"] == 1 and depth < 32:
                    walk(e["child"], prefix + e["name"] + "/", depth + 1)
        walk(self.entries[0]["child"], "")
        return out


# ── writing ──────────────────────────────────────────────────────────
def _name_key(name):
    """CFB's sibling order: shorter names first, then upper-cased."""
    return (len(name), name.upper())


def write_compound(streams: Dict[str, bytes]) -> bytes:
    """A version-3 compound file (512-byte sectors) holding *streams*,
    keyed by path with "/" between storages."""
    SECTOR, MINI, CUTOFF = 512, 64, 4096

    # the tree: storages and streams
    root = {"name": "Root Entry", "type": 5, "kids": {}}
    for path, data in streams.items():
        parts = path.split("/")
        node = root
        for part in parts[:-1]:
            node = node["kids"].setdefault(part.upper(), {
                "name": part, "type": 1, "kids": {}})
        if parts[-1] == "\x01CompObj" and len(parts) > 1 and \
                len(data) >= 28:
            node["clsid"] = data[12:28]     # a form's Frame, Page …
        node["kids"][parts[-1].upper()] = {"name": parts[-1], "type": 2,
                                           "data": data, "kids": {}}
    entries = []

    def add(node):
        node["id"] = len(entries)
        entries.append(node)
        kids = sorted(node["kids"].values(), key=lambda k: _name_key(
            k["name"]))
        for k in kids:
            add(k)
        node["child"] = _balanced(kids)
    add(root)

    # mini stream for small streams, regular sectors for the rest
    mini_data = bytearray()
    minifat = []
    big = []
    for e in entries:
        if e["type"] != 2:
            continue
        data = e["data"]
        if len(data) < CUTOFF:
            if not data:
                e["start"] = ENDOFCHAIN
                continue
            start = len(mini_data) // MINI
            n = (len(data) + MINI - 1) // MINI
            e["start"] = start
            minifat.extend(range(start + 1, start + n))
            minifat.append(ENDOFCHAIN)
            mini_data += data + b"\0" * (n * MINI - len(data))
        else:
            big.append(e)

    sectors = []          # sector contents, in order
    fat = []

    def place(blob):
        if not blob:
            return ENDOFCHAIN
        n = (len(blob) + SECTOR - 1) // SECTOR
        start = len(sectors)
        for i in range(n):
            chunk = blob[i * SECTOR:(i + 1) * SECTOR]
            sectors.append(chunk + b"\0" * (SECTOR - len(chunk)))
            fat.append(start + i + 1 if i < n - 1 else ENDOFCHAIN)
        return start

    for e in big:
        e["start"] = place(e["data"])
    root["start"] = place(bytes(mini_data)) if mini_data else ENDOFCHAIN
    root["size"] = len(mini_data)
    mf_blob = struct.pack(f"<{len(minifat)}I", *minifat) if minifat else b""
    first_minifat = place(mf_blob) if mf_blob else ENDOFCHAIN
    n_minifat = (len(mf_blob) + SECTOR - 1) // SECTOR

    dir_blob = bytearray()
    for e in entries:
        dir_blob += _dir_entry(e)
    while len(dir_blob) % SECTOR:
        dir_blob += _dir_entry(None)
    first_dir = place(bytes(dir_blob))

    # FAT sectors: enough to cover every sector, themselves included
    n_fat = 1
    while True:
        total = len(sectors) + n_fat
        if n_fat * (SECTOR // 4) >= total:
            break
        n_fat += 1
    if n_fat > 109:
        raise CfbError("project too large to write")
    fat_start = len(sectors)
    fat.extend([FATSECT] * n_fat)
    fat += [FREESECT] * (n_fat * (SECTOR // 4) - len(fat))
    fat_blob = struct.pack(f"<{len(fat)}I", *fat)
    for i in range(n_fat):
        sectors.append(fat_blob[i * SECTOR:(i + 1) * SECTOR])

    header = bytearray(512)
    header[:8] = SIGNATURE
    struct.pack_into("<HHHHH", header, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<IIIIIIIII", header, 0x28, 0, n_fat, first_dir, 0,
                     CUTOFF, first_minifat, n_minifat, ENDOFCHAIN, 0)
    difat = list(range(fat_start, fat_start + n_fat)) + \
        [FREESECT] * (109 - n_fat)
    struct.pack_into("<109I", header, 0x4C, *difat)
    return bytes(header) + b"".join(sectors)


def _balanced(kids):
    """Make *kids* (sorted) a balanced binary tree; returns its root id.
    All black: a valid red-black tree when balanced this way."""
    def build(lo, hi):
        if lo > hi:
            return NOSTREAM
        mid = (lo + hi) // 2
        k = kids[mid]
        k["left"] = build(lo, mid - 1)
        k["right"] = build(mid + 1, hi)
        return k["id"]
    for k in kids:
        k.setdefault("left", NOSTREAM)
        k.setdefault("right", NOSTREAM)
    return build(0, len(kids) - 1)


def _dir_entry(e: Optional[dict]) -> bytes:
    raw = bytearray(128)
    if e is None:
        struct.pack_into("<III", raw, 0x44, NOSTREAM, NOSTREAM, NOSTREAM)
        return bytes(raw)
    name = e["name"].encode("utf-16-le")[:62]
    raw[:len(name)] = name
    struct.pack_into("<H", raw, 0x40, len(name) + 2)
    raw[0x42] = e["type"]
    raw[0x43] = 1                         # black
    raw[0x50:0x60] = e.get("clsid") or bytes(16)
    struct.pack_into("<III", raw, 0x44, e.get("left", NOSTREAM),
                     e.get("right", NOSTREAM), e.get("child", NOSTREAM))
    if e["type"] == 2:
        struct.pack_into("<IQ", raw, 0x74, e.get("start", ENDOFCHAIN),
                         len(e["data"]))
    elif e["type"] == 5:
        struct.pack_into("<IQ", raw, 0x74, e.get("start", ENDOFCHAIN),
                         e.get("size", 0))
    return bytes(raw)
