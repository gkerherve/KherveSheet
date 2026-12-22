"""Tokens of Visual Basic for Applications source.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

from .values import VbaInt


class VbaSyntaxError(Exception):
    """Source that is not VBA, with the line it was found on (1-based)."""

    def __init__(self, message, line=0, module=""):
        super().__init__(message)
        self.message = message
        self.line = line
        self.module = module

    def __str__(self):
        where = f"{self.module}, line {self.line}: " if self.line else ""
        return f"Compile error: {where}{self.message}"


@dataclass
class Tok:
    kind: str           # num str date id op nl eof bracket
    value: object
    line: int
    space: bool = False  # whitespace right before this token

    def is_op(self, *ops):
        return self.kind == "op" and self.value in ops

    def is_kw(self, *words):
        return self.kind == "id" and self.value.lower() in words

    def __repr__(self):
        return f"{self.kind}:{self.value!r}"


_OPS = ("<=", ">=", "<>", ":=", "+", "-", "*", "/", "\\", "^", "&", "=",
        "<", ">", "(", ")", ",", ".", ":", "!", ";", "#")
_NUM = re.compile(
    r"(?:\d+\.?\d*|\.\d+)(?:[eEdD][+-]?\d+)?[%&!#@^]?")
_HEX = re.compile(r"&[hH]([0-9A-Fa-f]+)[&^%]?")
_OCT = re.compile(r"&[oO]?([0-7]+)&?")
_ID = re.compile(r"[A-Za-z_ªµºÀ-￿][A-Za-z0-9_ªµºÀ-￿]*")
# "n& = 1", "If n& < 9 Then": after these, & ends a Long name and
# cannot be the concatenation operator.
_AMP_SUFFIX = re.compile(r"[ \t]*(?:$|[=,)<>:'\n*/\\^]|"
                         r"(?:then|to|step|and|or|xor|mod|eqv|imp|is|"
                         r"like|else)\b)",
                         re.I | re.M)
_DATE = re.compile(r"#([^#\n]{3,40})#")
_DATE_FORMATS = ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%m-%d-%Y",
                 "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p",
                 "%H:%M:%S", "%I:%M:%S %p", "%H:%M", "%I:%M %p",
                 "%B %d, %Y", "%d %B %Y", "%b %d, %Y")


def parse_date_literal(text: str):
    text = text.strip()
    for fmt in _DATE_FORMATS:
        try:
            d = _dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
        if fmt.startswith("%H") or fmt.startswith("%I"):
            return _dt.datetime(1899, 12, 30, d.hour, d.minute, d.second)
        return d
    return None


def tokenize(src: str, module: str = ""):
    """The tokens of *src*; a line continuation (" _" at the end of a
    line) joins lines, comments are dropped, each line ends in ``nl``."""
    toks = []
    i, n, line = 0, len(src), 1
    space = False
    src = src.replace("\r\n", "\n").replace("\r", "\n")
    while i < n:
        ch = src[i]
        if ch in " \t ":
            i += 1
            space = True
            continue
        if ch == "_" and (i + 1 >= n or src[i + 1] in " \t\n") \
                and (i == 0 or src[i - 1] in " \t"):
            # line continuation: skip to the next line
            j = i + 1
            while j < n and src[j] in " \t":
                j += 1
            if j >= n or src[j] == "\n":
                i = j + 1
                line += 1
                space = True
                continue
        if ch == "\n":
            toks.append(Tok("nl", None, line))
            line += 1
            i += 1
            space = False
            continue
        if ch == "'":
            while i < n and src[i] != "\n":
                # a comment can continue with " _" too
                if src[i] == "_" and src[i - 1] in " \t" and \
                        src[i + 1:i + 2] == "\n":
                    line += 1
                    i += 2
                    continue
                i += 1
            continue
        if ch == '"':
            j, buf = i + 1, []
            while True:
                if j >= n or src[j] == "\n":
                    raise VbaSyntaxError("Expected: end of string", line,
                                         module)
                if src[j] == '"':
                    if src[j + 1:j + 2] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    break
                buf.append(src[j])
                j += 1
            toks.append(Tok("str", "".join(buf), line, space))
            i = j + 1
            space = False
            continue
        if ch == "[":
            j = src.find("]", i)
            if j < 0:
                raise VbaSyntaxError("Expected: ]", line, module)
            toks.append(Tok("bracket", src[i + 1:j], line, space))
            i = j + 1
            space = False
            continue
        if ch == "#":
            m = _DATE.match(src, i)
            if m:
                d = parse_date_literal(m.group(1))
                if d is not None:
                    toks.append(Tok("date", d, line, space))
                    i = m.end()
                    space = False
                    continue
        if ch == "&":
            m = _HEX.match(src, i)
            if m:
                v = int(m.group(1), 16)
                small = len(m.group(1)) <= 4 and \
                    not m.group(0).endswith(("&", "^"))
                if small and v >= 0x8000:
                    v -= 0x10000          # &HFFFF is an Integer: -1
                elif v >= 0x80000000 and len(m.group(1)) <= 8:
                    v -= 0x100000000
                toks.append(Tok("num", VbaInt(v) if small else v, line,
                                space))
                i = m.end()
                space = False
                continue
            if src[i + 1:i + 2] in ("o", "O"):
                m = _OCT.match(src, i)
                if m:
                    toks.append(Tok("num", int(m.group(1), 8), line, space))
                    i = m.end()
                    space = False
                    continue
        if ch.isdigit() or (ch == "." and src[i + 1:i + 2].isdigit()
                            and not (toks and toks[-1].kind in ("id", "str")
                                     and not space)
                            and not (toks and toks[-1].is_op(")"))):
            m = _NUM.match(src, i)
            text = m.group(0)
            suffix = text[-1] if text[-1] in "%&!#@^" else ""
            body = text[:-1] if suffix else text
            body = body.replace("d", "e").replace("D", "e")
            if suffix in ("%", "&", "^") or (not suffix and "." not in body
                                             and "e" not in body.lower()):
                v = int(float(body)) if ("e" in body.lower()) else int(body)
                if suffix == "%" or (not suffix and v <= 32767):
                    v = VbaInt(v)         # 5 is an Integer, 40000 a Long
            else:
                v = float(body)
            toks.append(Tok("num", v, line, space))
            i = m.end()
            space = False
            continue
        m = _ID.match(src, i)
        if m:
            word = m.group(0)
            j = m.end()
            # type-declaration character: x$, n%, total&, v#
            if j < n and src[j] in "$%&#@!" and \
                    not (src[j] == "!" and j + 1 < n and
                         (src[j + 1].isalpha() or src[j + 1] == "[")) and \
                    not (src[j] == "&" and j + 1 < n and
                         src[j + 1] in "hHoO") and \
                    not (src[j] == "#" and _DATE.match(src, j)):
                if src[j] != "&" or (j + 1 < n and src[j + 1] not in
                                     " \t\"(") or j + 1 >= n or \
                        _AMP_SUFFIX.match(src, j + 1):
                    j += 1
            if word.lower() == "rem" and (not toks or toks[-1].kind == "nl"
                                          or toks[-1].is_op(":")):
                while i < n and src[i] != "\n":
                    i += 1
                continue
            toks.append(Tok("id", word, line, space))
            i = j
            space = False
            continue
        for op in _OPS:
            if src.startswith(op, i):
                toks.append(Tok("op", op, line, space))
                i += len(op)
                break
        else:
            raise VbaSyntaxError(f"Invalid character {ch!r}", line, module)
        space = False
    toks.append(Tok("nl", None, line))
    toks.append(Tok("eof", None, line))
    return toks
