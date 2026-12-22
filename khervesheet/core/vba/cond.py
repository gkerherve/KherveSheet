"""Conditional compilation: ``#Const``, ``#If … Then``, ``#ElseIf``,
``#Else`` and ``#End If``, applied to the source before it is parsed.

kSheet compiles as 64-bit Excel for Windows does (VBA7, Win64), since
that is the branch most published macros are written and tested for.
Lines that are not compiled become blank, so line numbers still match
the code the user sees.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import re

from .lexer import VbaSyntaxError, tokenize

#: Excel's own compiler constants (True is -1, as in VBA).
PREDEFINED = {"vba6": -1, "vba7": -1, "win16": 0, "win32": -1,
              "win64": -1, "mac": 0}

_DIRECTIVE = re.compile(r"^\s*#\s*(const|if|elseif|else|end\s*if)\b(.*)$",
                        re.I)


def _strip_comment(text: str) -> str:
    out, quoted = [], False
    for ch in text:
        if ch == '"':
            quoted = not quoted
        elif ch == "'" and not quoted:
            break
        out.append(ch)
    return "".join(out)


class _Expr:
    """A compiler-constant expression: literals, constants, arithmetic,
    comparisons, & and the logical operators (bitwise, as in VBA)."""

    def __init__(self, text, consts, line, module):
        self.toks = [t for t in tokenize(text, module) if t.kind != "nl"]
        self.i = 0
        self.consts = consts
        self.line, self.module = line, module

    def error(self):
        return VbaSyntaxError("Syntax error", self.line, self.module)

    @property
    def tok(self):
        return self.toks[self.i]

    def eat_kw(self, *words):
        if self.tok.is_kw(*words):
            self.i += 1
            return True
        return False

    def eat_op(self, *ops):
        if self.tok.is_op(*ops):
            op = self.tok.value
            self.i += 1
            return op
        return None

    def value(self):
        v = self.imp()
        if self.tok.kind != "eof":
            raise self.error()
        return v

    def imp(self):
        v = self.logic()
        while True:
            if self.eat_kw("eqv"):
                v = ~(_int(v) ^ _int(self.logic()))
            elif self.eat_kw("imp"):
                v = ~_int(v) | _int(self.logic())
            else:
                return v

    def logic(self):
        v = self.and_()
        while True:
            if self.eat_kw("or"):
                v = _int(v) | _int(self.and_())
            elif self.eat_kw("xor"):
                v = _int(v) ^ _int(self.and_())
            else:
                return v

    def and_(self):
        v = self.not_()
        while self.eat_kw("and"):
            v = _int(v) & _int(self.not_())
        return v

    def not_(self):
        if self.eat_kw("not"):
            return ~_int(self.not_())
        return self.cmp()

    def cmp(self):
        v = self.concat()
        while True:
            op = self.eat_op("=", "<>", "<", ">", "<=", ">=")
            if op is None:
                return v
            w = self.concat()
            if isinstance(v, str) != isinstance(w, str):
                v, w = str(v), str(w)
            r = {"=": v == w, "<>": v != w, "<": v < w, ">": v > w,
                 "<=": v <= w, ">=": v >= w}[op]
            v = -1 if r else 0

    def concat(self):
        v = self.add()
        while self.eat_op("&"):
            v = f"{_text(v)}{_text(self.add())}"
        return v

    def add(self):
        v = self.mul()
        while True:
            op = self.eat_op("+", "-")
            if op is None:
                return v
            w = self.mul()
            v = v + w if op == "+" else v - w

    def mul(self):
        v = self.unary()
        while True:
            op = self.eat_op("*", "/", "\\")
            if op is None:
                return v
            w = self.unary()
            if w == 0 and op != "*":
                raise VbaSyntaxError("Division by zero", self.line,
                                     self.module)
            v = v * w if op == "*" else (v / w if op == "/"
                                         else int(v) // int(w))

    def unary(self):
        if self.eat_op("-"):
            return -self.unary()
        if self.eat_op("+"):
            return self.unary()
        return self.atom()

    def atom(self):
        t = self.tok
        if t.is_op("("):
            self.i += 1
            v = self.imp()
            if not self.eat_op(")"):
                raise self.error()
            return v
        if t.kind in ("num", "str"):
            self.i += 1
            return t.value
        if t.kind == "id":
            self.i += 1
            w = t.value.lower().rstrip("$%&#@!")
            if w == "true":
                return -1
            if w in ("false", "empty", "nothing", "null"):
                return 0
            return self.consts.get(w, 0)   # an unknown constant is Empty
        raise self.error()


def _int(v) -> int:
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            return 0
    return int(round(v))


def _text(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def preprocess(source: str, module: str = "Module1",
               consts: dict = None) -> str:
    """*source* with its conditional compilation applied: directives and
    the lines of branches not taken are blanked, line numbers kept."""
    if "#" not in source:
        return source
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not any(_DIRECTIVE.match(ln) for ln in lines):
        return source
    env = dict(PREDEFINED)
    env.update({k.lower(): v for k, v in (consts or {}).items()})
    # stack entries: [this block active?, a branch already taken?,
    #                 the enclosing block active?, line of the #If]
    stack = []
    active = True
    out = []
    cont = False                    # inside a continued (" _") line
    for no, ln in enumerate(lines, 1):
        m = None if cont else _DIRECTIVE.match(ln)
        if m is None:
            out.append(ln if active else "")
            body = _strip_comment(ln).rstrip()
            cont = body.endswith(" _") or body == "_"
            continue
        out.append("")
        k = no                      # a directive that goes on (" _")
        while _strip_comment(ln).rstrip().endswith(" _") and k < len(lines):
            ln = _strip_comment(ln).rstrip()[:-1] + lines[k]
            lines[k] = ""
            k += 1
        if k > no:
            m = _DIRECTIVE.match(ln) or m
        word = re.sub(r"\s+", " ", m.group(1).lower())
        rest = _strip_comment(m.group(2)).strip()
        if word == "const":
            if not active:
                continue
            name, eq, expr = rest.partition("=")
            name = name.strip().lower().rstrip("$%&#@!")
            if not eq or not re.match(r"^[a-z_]\w*$", name, re.I):
                raise VbaSyntaxError("Syntax error", no, module)
            env[name] = _Expr(expr, env, no, module).value()
        elif word in ("if", "elseif"):
            if not re.search(r"\bthen\s*$", rest, re.I):
                raise VbaSyntaxError("Expected: Then", no, module)
            expr = re.sub(r"\bthen\s*$", "", rest, flags=re.I)
            if word == "if":
                stack.append([False, False, active, no])
                top = stack[-1]
            else:
                if not stack:
                    raise VbaSyntaxError("#ElseIf without #If", no, module)
                top = stack[-1]
            if top[2] and not top[1]:
                top[0] = bool(_int(_Expr(expr, env, no, module).value()))
                top[1] = top[0]
            else:
                top[0] = False
            active = top[0]
        elif word == "else":
            if not stack:
                raise VbaSyntaxError("#Else without #If", no, module)
            top = stack[-1]
            top[0] = top[2] and not top[1]
            top[1] = True
            active = top[0]
        else:                                           # #End If
            if not stack:
                raise VbaSyntaxError("#End If without #If", no, module)
            active = stack.pop()[2]
    if stack:
        raise VbaSyntaxError("#If block without #End If", stack[-1][3],
                             module)
    return "\n".join(out)
