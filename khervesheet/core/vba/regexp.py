"""VBScript.RegExp: the regular expressions macros reach through
``CreateObject("VBScript.RegExp")`` or ``New RegExp``.

The pattern language is VBScript's (JavaScript-like), which Python's
``re`` reads almost unchanged; replacements use ``$1`` and ``$&``.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

from .objects import VbaObject
from .values import EMPTY, VbaError, to_bool, to_long, to_str


def _translate(pattern: str) -> str:
    r"""VBScript syntax Python spells differently: ``(?<name>`` stays
    unsupported in VBScript, so only ``\cX`` control escapes and a lone
    ``$`` at the end in multi-line mode need care; the rest is shared."""
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "\\" and i + 1 < len(pattern):
            nxt = pattern[i + 1]
            if nxt == "c" and i + 2 < len(pattern):          # \cJ
                out.append("\\x%02x" % (ord(pattern[i + 2].upper()) - 64))
                i += 3
                continue
            out.append(pattern[i:i + 2])
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _replacement(template: str, m) -> str:
    """$1…$99, $& (the match), $` and $' (before / after), $$."""
    s, out, i = m.string, [], 0
    while i < len(template):
        c = template[i]
        if c == "$" and i + 1 < len(template):
            n = template[i + 1]
            if n == "$":
                out.append("$")
                i += 2
                continue
            if n == "&":
                out.append(m.group(0))
                i += 2
                continue
            if n == "`":
                out.append(s[:m.start()])
                i += 2
                continue
            if n == "'":
                out.append(s[m.end():])
                i += 2
                continue
            if n.isdigit():
                j = i + 2 if (i + 2 < len(template) and
                              template[i + 2].isdigit() and
                              int(template[i + 1:i + 3]) <= m.re.groups) \
                    else i + 1
                k = int(template[i + 1:j + 1]) if j > i + 1 else int(n)
                if 0 < k <= m.re.groups:
                    out.append(m.group(k) or "")
                    i = j + 1
                    continue
        out.append(c)
        i += 1
    return "".join(out)


# VBScript's own numbers for a bad pattern
_ERRORS = (
    ("unterminated character set", 5019,
     "Expected ']' in regular expression"),
    ("missing )", 5020, "Expected ')' in regular expression"),
    ("unbalanced parenthesis", 5020, "Expected ')' in regular expression"),
    ("nothing to repeat", 5018, "Unexpected quantifier"),
    ("multiple repeat", 5018, "Unexpected quantifier"),
    ("bad character range", 5021, "Invalid range in character set"),
)


def _error_for(message):
    for text, number, description in _ERRORS:
        if text in message:
            return number, description
    return 5017, "Syntax error in regular expression"


class RegExp(VbaObject):
    def __init__(self):
        self.pattern = ""
        self.global_ = False
        self.ignore_case = False
        self.multi_line = False

    def type_name(self):
        return "IRegExp2"

    def _rx(self):
        flags = (re.I if self.ignore_case else 0) | \
            (re.M if self.multi_line else 0)
        try:
            return re.compile(_translate(self.pattern), flags)
        except re.error as e:
            raise VbaError(*_error_for(str(e))) from None

    # properties
    def p_pattern(self):
        return self.pattern

    def s_pattern(self, v):
        self.pattern = to_str(v)

    def p_global(self):
        return self.global_

    def s_global(self, v):
        self.global_ = to_bool(v)

    def p_ignorecase(self):
        return self.ignore_case

    def s_ignorecase(self, v):
        self.ignore_case = to_bool(v)

    def p_multiline(self):
        return self.multi_line

    def s_multiline(self, v):
        self.multi_line = to_bool(v)

    # methods
    def m_test(self, text):
        return self._rx().search(to_str(text)) is not None

    def m_execute(self, text):
        rx, s = self._rx(), to_str(text)
        if self.global_:
            found, pos = [], 0
            while pos <= len(s):
                m = rx.search(s, pos)
                if m is None:
                    break
                found.append(Match(m))
                pos = m.end() + (1 if m.end() == m.start() else 0)
        else:
            m = rx.search(s)
            found = [Match(m)] if m else []
        return MatchCollection(found)

    def m_replace(self, text, replacement):
        rx, s = self._rx(), to_str(text)
        rep = to_str(replacement) if replacement is not EMPTY else ""
        return rx.sub(lambda m: _replacement(rep, m), s,
                      count=0 if self.global_ else 1)


class MatchCollection(VbaObject):
    def __init__(self, items):
        self.items = items

    def type_name(self):
        return "IMatchCollection2"

    def p_count(self):
        return len(self.items)

    def p_item(self, i):
        i = to_long(i)
        if not 0 <= i < len(self.items):
            raise VbaError(5)
        return self.items[i]

    def default_get(self, args=()):
        if not args:
            raise VbaError(450)
        return self.p_item(args[0])

    def iterate(self):
        return list(self.items)


class Match(VbaObject):
    def __init__(self, m):
        self.m = m

    def type_name(self):
        return "IMatch2"

    def p_value(self):
        return self.m.group(0)

    def p_firstindex(self):
        return self.m.start()

    def p_length(self):
        return self.m.end() - self.m.start()

    def p_submatches(self):
        return SubMatches([g if g is not None else EMPTY
                           for g in self.m.groups()])

    def default_get(self, args=()):
        if args:
            raise VbaError(450)
        return self.p_value()


class SubMatches(VbaObject):
    def __init__(self, items):
        self.items = items

    def type_name(self):
        return "ISubMatches"

    def p_count(self):
        return len(self.items)

    def p_item(self, i):
        i = to_long(i)
        if not 0 <= i < len(self.items):
            raise VbaError(5)
        return self.items[i]

    def default_get(self, args=()):
        if not args:
            raise VbaError(450)
        return self.p_item(args[0])

    def iterate(self):
        return list(self.items)
