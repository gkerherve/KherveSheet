"""VBA source → a syntax tree the interpreter walks.

Expressions are tuples whose first item names the node:
``("lit", v)``, ``("name", lname)``, ``("member", obj|None, lname)``,
``("call", target, args)`` with args ``[(name|None, expr|None)]``,
``("bin", op, a, b)``, ``("un", op, a)``, ``("bracket", text)``,
``("new", lname)``, ``("typeof", expr, lname)``.

Statements are :class:`St` with a ``kind`` and its fields in ``a``.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .cond import preprocess
from .lexer import Tok, VbaSyntaxError, tokenize


class St:
    __slots__ = ("kind", "a", "line")

    def __init__(self, kind, line, *a):
        self.kind = kind
        self.a = a
        self.line = line

    def __repr__(self):
        return f"St({self.kind}, {self.a!r})"


@dataclass
class Param:
    name: str
    byref: bool = True
    optional: bool = False
    default: object = None          # expression or None
    paramarray: bool = False
    type: str = "variant"
    is_array: bool = False


@dataclass
class Proc:
    name: str                       # as written
    kind: str                       # sub function get let set
    params: List[Param]
    body: list
    rtype: str = "variant"
    private: bool = False
    static: bool = False
    module: str = ""
    line: int = 0
    lib: str = ""                   # a Declare: the DLL it names
    alias: str = ""                 # … and the entry point in it


@dataclass
class Module:
    name: str
    kind: str = "standard"
    procs: Dict[str, Proc] = field(default_factory=dict)       # sub/func
    props: Dict[str, Dict[str, Proc]] = field(default_factory=dict)
    decls: list = field(default_factory=list)
    explicit: bool = False
    text_compare: bool = False
    option_base: int = 0
    types: Dict[str, list] = field(default_factory=dict)
    enums: Dict[str, Dict[str, int]] = field(default_factory=dict)
    public_names: set = field(default_factory=set)
    events: set = field(default_factory=set)
    withevents: set = field(default_factory=set)    # WithEvents variables
    implements: list = field(default_factory=list)  # interfaces
    predeclared: bool = False       # Attribute VB_PredeclaredId = True
    member_ids: Dict[int, str] = field(default_factory=dict)

    @property
    def is_class(self) -> bool:
        """Its code belongs to objects: a class module, or a form."""
        return self.kind in ("class", "form")


_STATEMENT_WORDS = {
    "dim", "private", "public", "global", "static", "const", "set", "let",
    "call", "if", "for", "do", "while", "select", "with", "exit", "goto",
    "on", "resume", "redim", "erase", "end", "stop", "option", "sub",
    "function", "property", "type", "enum", "declare", "attribute",
    "implements", "event", "raiseevent", "friend", "else", "elseif",
    "next", "loop", "wend", "case", "deftype", "defint", "deflng",
    "defdbl", "defstr", "defbool", "defvar", "defsng", "defcur",
    "defdate", "defobj", "defbyte", "lset", "rset", "open", "close",
    "print", "line", "input", "write", "get", "put", "seek", "lock",
    "unlock", "width", "kill", "mkdir", "rmdir", "chdir", "chdrive",
    "name", "filecopy", "beep", "date", "time", "randomize", "load",
    "unload", "appactivate", "sendkeys", "mid", "gosub", "return",
}

# Statement words that are also names a macro may use as a variable or
# call as a function: "Name = …", "Width.…", "Get(…)" are not statements.
_SOFT_WORDS = {"date", "time", "name", "width", "line", "input", "get",
               "put", "seek", "write", "load", "unload", "open", "close",
               "lock", "unlock", "kill", "mkdir", "rmdir", "chdir",
               "chdrive", "filecopy", "sendkeys", "appactivate", "beep",
               "reset",
               "randomize", "print", "return", "stop", "rem", "erase",
               "attribute"}

_TYPES = {"integer", "long", "longlong", "longptr", "single", "double",
          "currency", "decimal", "string", "boolean", "date", "byte",
          "variant", "object"}

_CMP = {"=", "<>", "<", ">", "<=", ">="}


class Parser:
    def __init__(self, source: str, module: str = "Module1"):
        self.mod_name = module
        self.member_ids = {}            # VB_UserMemId → member name
        self.withevents = set()
        self.implements = []
        self.toks = tokenize(preprocess(source, module), module)
        self.i = 0

    # ── token helpers ────────────────────────────────────────────────
    @property
    def tok(self) -> Tok:
        return self.toks[self.i]

    def peek(self, k=1) -> Tok:
        j = min(self.i + k, len(self.toks) - 1)
        return self.toks[j]

    def next(self) -> Tok:
        t = self.toks[self.i]
        if t.kind != "eof":
            self.i += 1
        return t

    def error(self, msg, tok=None):
        tok = tok or self.tok
        return VbaSyntaxError(msg, tok.line, self.mod_name)

    def expect_op(self, op):
        if not self.tok.is_op(op):
            raise self.error(f"Expected: {op}")
        return self.next()

    def expect_kw(self, *words):
        if not self.tok.is_kw(*words):
            raise self.error(f"Expected: {words[0].title()}")
        return self.next()

    def accept_kw(self, *words):
        if self.tok.is_kw(*words):
            return self.next()
        return None

    def accept_op(self, *ops):
        if self.tok.is_op(*ops):
            return self.next()
        return None

    def ident(self) -> str:
        t = self.tok
        if t.kind == "id":
            self.next()
            return t.value
        if t.kind == "bracket":
            self.next()
            return t.value
        raise self.error("Expected: identifier")

    def at_eos(self):
        t = self.tok
        return t.kind in ("nl", "eof") or t.is_op(":")

    def end_statement(self):
        if self.tok.is_op(":") or self.tok.kind == "nl":
            self.next()
        elif self.tok.kind != "eof":
            raise self.error("Expected: end of statement")

    def skip_newlines(self):
        while self.tok.kind == "nl" or self.tok.is_op(":"):
            self.next()

    # ── module ───────────────────────────────────────────────────────
    def parse_module(self, kind="standard") -> Module:
        mod = Module(self.mod_name, kind)
        while True:
            self.skip_newlines()
            t = self.tok
            if t.kind == "eof":
                break
            if t.is_kw("attribute"):
                self._read_attribute()
                continue
            if t.is_kw("option"):
                self.next()
                w = self.ident().lower()
                if w == "explicit":
                    mod.explicit = True
                elif w == "base":
                    mod.option_base = int(self.next().value)
                elif w == "compare":
                    mod.text_compare = self.ident().lower() == "text"
                elif w == "private":
                    self.ident()
                self.end_statement()
                continue
            if t.kind == "id" and t.value.lower().startswith("def") and \
                    t.value.lower() in _STATEMENT_WORDS:
                self._skip_line()
                continue
            if t.is_kw("implements"):
                nxt = self.peek()
                if nxt.kind == "id":
                    self.implements.append(nxt.value.lower())
                self._skip_line()
                continue
            private = False
            scope = None
            if t.is_kw("private", "public", "global", "friend"):
                scope = self.next().value.lower()
                private = scope == "private"
            static = bool(self.accept_kw("static"))
            t = self.tok
            if t.is_kw("sub", "function", "property"):
                proc = self.parse_proc(private, static)
                key = proc.name.lower()
                if proc.kind in ("get", "let", "set"):
                    mod.props.setdefault(key, {})[proc.kind] = proc
                else:
                    if key in mod.procs:
                        raise VbaSyntaxError(
                            f"Ambiguous name detected: {proc.name}",
                            proc.line, self.mod_name)
                    mod.procs[key] = proc
                continue
            if t.is_kw("type"):
                self.next()
                tname = self.ident().lower()
                mod.types[tname] = self.parse_type_body()
                continue
            if t.is_kw("enum"):
                self.next()
                name = self.ident().lower()
                mod.enums[name] = self.parse_enum_body()
                continue
            if t.is_kw("event"):
                self.next()
                mod.events.add(self.ident().lower())
                self._skip_line()
                continue
            if t.is_kw("declare"):
                proc = self.parse_declare(private)
                mod.procs.setdefault(proc.name.lower(), proc)
                continue
            # module-level variables and constants
            if scope or static or t.is_kw("dim", "const"):
                kind_kw = scope or ("static" if static else None)
                if t.is_kw("dim"):
                    self.next()
                st = self.parse_decl(kind_kw or "dim", self.tok.line)
                if scope in ("public", "global"):
                    for name in st.a[0]:
                        mod.public_names.add(name[0].lower())
                mod.decls.append(st)
                self.end_statement()
                continue
            raise self.error("Invalid outside procedure")
        mod.member_ids = self.member_ids
        mod.withevents = self.withevents
        mod.implements = self.implements
        return mod

    def _skip_line(self):
        while self.tok.kind not in ("nl", "eof"):
            self.next()

    def parse_type_body(self):
        fields = []
        while True:
            self.skip_newlines()
            if self.tok.is_kw("end"):
                self.next()
                self.expect_kw("type")
                return fields
            if self.tok.kind == "eof":
                raise self.error("Expected: End Type")
            name = self.ident()
            dims = None
            if self.accept_op("("):
                dims = [] if self.tok.is_op(")") else self.parse_dims()
                self.expect_op(")")
            typ = self.parse_as()
            fields.append((name.lower(), dims, typ[0], typ[1]))
            self.end_statement()

    def parse_enum_body(self):
        vals, nxt = {}, 0
        while True:
            self.skip_newlines()
            if self.tok.is_kw("end"):
                self.next()
                self.expect_kw("enum")
                return vals
            if self.tok.kind == "eof":
                raise self.error("Expected: End Enum")
            name = self.ident().lower()
            if self.accept_op("="):
                expr = self.parse_expr()
                vals[name] = ("expr", expr)
                nxt = None
            else:
                vals[name] = ("next", nxt)
            nxt = (nxt + 1) if isinstance(nxt, int) else None
            self.end_statement()

    def parse_proc(self, private, static) -> Proc:
        line = self.tok.line
        kw = self.next().value.lower()
        kind = kw
        if kw == "property":
            kind = self.ident().lower()     # get let set
            if kind not in ("get", "let", "set"):
                raise self.error("Expected: Get or Let or Set")
        name = self.ident()
        params = []
        if self.accept_op("("):
            if not self.tok.is_op(")"):
                while True:
                    params.append(self.parse_param())
                    if not self.accept_op(","):
                        break
            self.expect_op(")")
        rtype = "variant"
        if self.tok.is_kw("as"):
            rtype = self.parse_as()[0]
        self.end_statement()
        end_word = "property" if kw == "property" else kw
        body = self.parse_block(("end " + end_word,))
        self.next()     # End
        self.next()     # Sub / Function / Property
        return Proc(name, kind if kw != "sub" else "sub", params, body,
                    rtype, private, static, self.mod_name, line)

    def parse_declare(self, private) -> Proc:
        """``Declare [PtrSafe] Function Name Lib "x" [Alias "y"] (…)
        [As T]``: a procedure in a DLL, run by :mod:`winapi`."""
        line = self.tok.line
        self.next()                                  # Declare
        self.accept_kw("ptrsafe")
        kw = self.ident().lower()
        if kw not in ("function", "sub"):
            raise self.error("Expected: Sub or Function")
        name = self.ident().rstrip("$%&#@!")
        self.expect_kw("lib")
        lib = self.next().value
        alias = name
        if self.accept_kw("alias"):
            alias = self.next().value
        params = []
        if self.accept_op("("):
            if not self.tok.is_op(")"):
                while True:
                    params.append(self.parse_param())
                    if not self.accept_op(","):
                        break
            self.expect_op(")")
        rtype = self.parse_as()[0] if self.tok.is_kw("as") else "variant"
        self.end_statement()
        for p in params:
            if p.type == "string":
                p.byref = True     # a DLL fills a ByVal String buffer
        return Proc(name, kw, params, [], rtype, private, False,
                    self.mod_name, line, lib=str(lib), alias=str(alias))

    def parse_param(self) -> Param:
        p = Param("")
        while True:
            if self.accept_kw("optional"):
                p.optional = True
            elif self.accept_kw("byval"):
                p.byref = False
            elif self.accept_kw("byref"):
                p.byref = True
            elif self.accept_kw("paramarray"):
                p.paramarray = True
            else:
                break
        p.name = self.ident()
        if self.accept_op("("):
            self.expect_op(")")
            p.is_array = True
        if self.tok.is_kw("as"):
            p.type = self.parse_as()[0]
        if self.accept_op("="):
            p.default = self.parse_expr()
        return p

    def parse_as(self):
        """``As [New] Type`` → (type name lower, is_new)."""
        self.expect_kw("as")
        new = bool(self.accept_kw("new"))
        name = self.ident()
        while self.accept_op("."):
            name = self.ident()          # Excel.Range → range
        if self.accept_op("*"):          # String * 10
            self.parse_primary()
        if self.tok.is_op("(") and self.peek().is_op(")"):
            self.next()                  # Function F() As String()
            self.next()
        return name.lower(), new

    # ── blocks ───────────────────────────────────────────────────────
    def _at_terminator(self, terms):
        t = self.tok
        if t.kind != "id":
            return False
        w = t.value.lower()
        if w == "end":
            nx = self.peek()
            two = "end " + nx.value.lower() if nx.kind == "id" else "end"
            return two in terms
        if w in ("else", "elseif", "case", "loop", "next", "wend"):
            return w in terms
        return False

    _UNCLOSED = (("end if", "Block If without End If"),
                 ("next", "For without Next"),
                 ("loop", "Do without Loop"),
                 ("wend", "While without Wend"),
                 ("end select", "Select Case without End Select"),
                 ("end with", "With without End With"))

    def _unclosed(self, terms):
        """Excel's message for a block that is never closed."""
        for key, msg in self._UNCLOSED:
            if key in terms:
                return msg
        return "Expected: " + " or ".join(x.title() for x in terms)

    def parse_block(self, terms):
        body = []
        while True:
            self.skip_newlines()
            if self.tok.kind == "eof":
                raise self.error(self._unclosed(terms))
            if self._at_terminator(terms):
                return body
            t = self.tok
            if t.kind == "id" and t.value.lower() == "end":
                two = self.peek()
                if two.kind == "id" and two.value.lower() in (
                        "sub", "function", "property") and \
                        "end " + two.value.lower() not in terms:
                    raise self.error(self._unclosed(terms))
            # label "Name:" or a line number
            t = self.tok
            if t.kind == "id" and self.peek().is_op(":") and \
                    t.value.lower() not in _STATEMENT_WORDS and \
                    (self.i == 0 or self.toks[self.i - 1].kind == "nl"):
                body.append(St("label", t.line, t.value.lower()))
                self.next()
                self.next()
                continue
            if t.kind == "num" and isinstance(t.value, int) and \
                    (self.i == 0 or self.toks[self.i - 1].kind == "nl"):
                body.append(St("label", t.line, str(t.value)))
                self.next()
                continue
            st = self.parse_statement()
            if st is not None:
                body.append(st)
            if not self._at_terminator(terms):
                self.end_statement()

    # ── statements ───────────────────────────────────────────────────
    def parse_statement(self):
        t = self.tok
        line = t.line
        if t.kind == "id":
            w = t.value.lower()
            h = getattr(self, "st_" + w, None)
            if h is not None:
                nxt = self.peek()
                if w in _SOFT_WORDS and (nxt.is_op("=", "(") or
                                         nxt.is_op(".") and not nxt.space):
                    return self.parse_simple(line)
                return h(line)
        return self.parse_simple(line)

    def parse_simple(self, line, is_call_kw=False):
        # after Call the parentheses always hold the arguments
        target = self.parse_postfix(head=not is_call_kw)
        if self.tok.is_op("=") and not is_call_kw:
            self.next()
            return St("assign", line, target, self.parse_expr(), False)
        # Debug.Print a; b
        if target[0] == "member" and target[2] == "print" and \
                target[1] == ("name", "debug"):
            return St("print", line, self.parse_print_items())
        if self.at_eos() or self.tok.is_kw("else"):
            if target[0] == "call":
                return St("call", line, target[1], target[2])
            return St("call", line, target, [])
        args = self.parse_args(stop_on_eos=True)
        return St("call", line, target, args)

    def parse_print_items(self):
        items = []
        while not self.at_eos():
            if self.accept_op(";"):
                items.append(("sep", ";"))
                continue
            if self.accept_op(","):
                items.append(("sep", ","))
                continue
            items.append(("expr", self.parse_expr()))
        return items

    def st_rem(self, line):
        self._skip_line()
        return None

    def st_attribute(self, line):
        self._read_attribute()
        return None

    def _read_attribute(self):
        """``Attribute Item.VB_UserMemId = 0`` makes Item the default
        member; ``= -4`` makes NewEnum what For Each walks."""
        self.next()
        toks = []
        while self.tok.kind not in ("nl", "eof"):
            toks.append(self.next())
        if len(toks) >= 5 and toks[1].is_op(".") and \
                str(toks[2].value).lower() == "vb_usermemid" and \
                toks[3].is_op("="):
            neg = toks[4].is_op("-")
            num = toks[5] if neg and len(toks) > 5 else toks[4]
            if num.kind == "num":
                n = -num.value if neg else num.value
                self.member_ids[int(n)] = str(toks[0].value).lower()

    def st_call(self, line):
        self.next()
        return self.parse_simple(line, is_call_kw=True)

    def st_let(self, line):
        self.next()
        target = self.parse_postfix(head=True)
        self.expect_op("=")
        return St("assign", line, target, self.parse_expr(), False)

    def st_set(self, line):
        self.next()
        target = self.parse_postfix(head=True)
        self.expect_op("=")
        return St("assign", line, target, self.parse_expr(), True)

    def st_dim(self, line):
        self.next()
        return self.parse_decl("dim", line)

    def st_static(self, line):
        self.next()
        return self.parse_decl("static", line)

    def st_private(self, line):
        self.next()
        self.accept_kw("dim")
        return self.parse_decl("dim", line)

    st_public = st_private
    st_global = st_private

    def st_const(self, line):
        return self.parse_decl("dim", line)

    def parse_decl(self, scope, line):
        if self.accept_kw("const"):
            items = []
            while True:
                name = self.ident()
                if self.tok.is_kw("as"):
                    self.parse_as()
                self.expect_op("=")
                items.append((name, self.parse_expr()))
                if not self.accept_op(","):
                    break
            return St("const", line, items)
        items = []
        while True:
            withevents = bool(self.accept_kw("withevents"))
            name = self.ident()
            if withevents:
                self.withevents.add(name.lower())
            dims = None
            if self.accept_op("("):
                dims = [] if self.tok.is_op(")") else self.parse_dims()
                self.expect_op(")")
            typ, new = ("variant", False)
            if self.tok.is_kw("as"):
                typ, new = self.parse_as()
            items.append((name, dims, typ, new))
            if not self.accept_op(","):
                break
        return St("dim", line, items, scope)

    def parse_dims(self):
        dims = []
        while True:
            a = self.parse_expr()
            if self.accept_kw("to"):
                dims.append((a, self.parse_expr()))
            else:
                dims.append((None, a))
            if not self.accept_op(","):
                return dims

    def st_redim(self, line):
        self.next()
        preserve = bool(self.accept_kw("preserve"))
        items = []
        while True:
            target, dims = self._redim_target()
            if self.tok.is_kw("as"):
                self.parse_as()
            items.append((target, dims))
            if not self.accept_op(","):
                break
        return St("redim", line, preserve, items)

    def _redim_target(self):
        """``arr(1 To n)``, ``This.items(n)``, ``.buf(0 To 9)`` or
        ``List(i).Elements(n)``: (the array's expression, its bounds).
        The last parenthesis holds the bounds, earlier ones are calls."""
        if self.accept_op("."):
            e = ("member", None, self.ident().lower())
        else:
            e = ("name", self.ident().lower())
        while True:
            if self.accept_op("."):
                e = ("member", e, self.ident().lower())
                continue
            if not self.tok.is_op("("):
                raise self.error("Expected: (")
            if self._next_after_paren().is_op(".", "("):
                self.next()
                args = self.parse_args()
                self.expect_op(")")
                e = ("call", e, args)
                continue
            self.next()
            dims = self.parse_dims()
            self.expect_op(")")
            return e, dims

    def _next_after_paren(self):
        depth, j = 0, self.i
        while j < len(self.toks) - 1:
            t = self.toks[j]
            if t.kind in ("nl", "eof"):
                break
            if t.is_op("("):
                depth += 1
            elif t.is_op(")"):
                depth -= 1
                if depth == 0:
                    return self.toks[j + 1]
            j += 1
        return self.toks[j]

    def st_erase(self, line):
        self.next()
        targets = []
        while True:
            targets.append(self.parse_postfix(no_call=True))
            if self.tok.is_op("(") and self.peek().is_op(")"):
                self.next()              # Erase arr()
                self.next()
            if not self.accept_op(","):
                return St("erase", line, targets)

    def st_if(self, line):
        self.next()
        cond = self.parse_expr()
        self.expect_kw("then")
        if not (self.tok.kind == "nl" or self.tok.kind == "eof"):
            # single-line If
            then = self._inline_statements(("else",))
            other = []
            if self.accept_kw("else"):
                other = self._inline_statements(())
            return St("if", line, [(cond, then)], other)
        arms = []
        body = self.parse_block(("elseif", "else", "end if"))
        arms.append((cond, body))
        other = []
        while True:
            if self.accept_kw("elseif"):
                c = self.parse_expr()
                self.expect_kw("then")
                arms.append((c, self.parse_block(("elseif", "else",
                                                  "end if"))))
                continue
            if self.accept_kw("else"):
                other = self.parse_block(("end if",))
                continue
            break
        self.next()
        self.next()
        return St("if", line, arms, other)

    def _inline_statements(self, stops):
        out = []
        while True:
            if self.tok.kind in ("nl", "eof"):
                return out
            if self.tok.is_kw(*stops):
                return out
            if self.accept_op(":"):
                continue
            t = self.tok
            if t.kind == "num" and isinstance(t.value, int):
                self.next()             # If x Then 100  → GoTo 100
                out.append(St("goto", t.line, str(t.value)))
                continue
            st = self.parse_statement()
            if st is not None:
                out.append(st)

    def st_for(self, line):
        self.next()
        if self.accept_kw("each"):
            var = self.parse_postfix(head=True)
            self.expect_kw("in")
            coll = self.parse_expr()
            self.end_statement()
            body = self.parse_block(("next",))
            self._parse_next()
            return St("foreach", line, var, coll, body)
        var = self.parse_postfix(head=True, no_call=True)
        self.expect_op("=")
        start = self.parse_expr()
        self.expect_kw("to")
        end = self.parse_expr()
        step = None
        if self.accept_kw("step"):
            step = self.parse_expr()
        self.end_statement()
        body = self.parse_block(("next",))
        self._parse_next()
        return St("for", line, var, start, end, step, body)

    def _parse_next(self):
        self.expect_kw("next")
        if not self.at_eos():
            self.parse_postfix(head=True, no_call=True)
            # "Next j, i" closes two loops: rewrite as Next j : Next i
            if self.tok.is_op(","):
                self.toks[self.i] = Tok("id", "Next", self.tok.line)
                self.toks.insert(self.i, Tok("op", ":", self.tok.line))

    def st_do(self, line):
        self.next()
        pre = None
        if self.tok.is_kw("while", "until"):
            pre = (self.next().value.lower(), self.parse_expr())
        self.end_statement()
        body = self.parse_block(("loop",))
        self.next()
        post = None
        if self.tok.is_kw("while", "until"):
            post = (self.next().value.lower(), self.parse_expr())
        return St("do", line, pre, post, body)

    def st_while(self, line):
        self.next()
        cond = self.parse_expr()
        self.end_statement()
        body = self.parse_block(("wend",))
        self.next()
        return St("do", line, ("while", cond), None, body)

    def st_select(self, line):
        self.next()
        self.expect_kw("case")
        subject = self.parse_expr()
        self.end_statement()
        arms, other = [], None
        while True:
            self.skip_newlines()
            if self.tok.is_kw("end"):
                self.next()
                self.expect_kw("select")
                return St("select", line, subject, arms, other or [])
            self.expect_kw("case")
            if self.accept_kw("else"):
                self.accept_op(":")
                other = self.parse_block(("case", "end select"))
                continue
            conds = []
            while True:
                if self.accept_kw("is"):
                    op = self.next()
                    if not (op.kind == "op" and op.value in _CMP):
                        raise self.error("Expected: comparison operator")
                    conds.append(("is", op.value, self.parse_expr()))
                else:
                    a = self.parse_expr()
                    if self.accept_kw("to"):
                        conds.append(("range", a, self.parse_expr()))
                    else:
                        conds.append(("eq", a))
                if not self.accept_op(","):
                    break
            arms.append((conds, self.parse_block(("case", "end select"))))

    def st_with(self, line):
        self.next()
        obj = self.parse_expr()
        self.end_statement()
        body = self.parse_block(("end with",))
        self.next()
        self.next()
        return St("with", line, obj, body)

    def st_exit(self, line):
        self.next()
        what = self.ident().lower()
        return St("exit", line, what)

    def st_end(self, line):
        self.next()
        return St("end", line)

    def st_stop(self, line):
        self.next()
        return St("end", line)

    def st_goto(self, line):
        self.next()
        t = self.next()
        return St("goto", line, str(t.value).lower())

    def st_gosub(self, line):
        self.next()
        t = self.next()
        return St("gosub", line, str(t.value).lower())

    def st_return(self, line):
        self.next()
        return St("return", line)

    def st_on(self, line):
        self.next()
        if self.accept_kw("local"):
            pass
        if not self.tok.is_kw("error"):
            # On n GoTo a, b, c: jump to the n-th label
            expr = self.parse_expr()
            if not self.accept_kw("goto"):
                if self.tok.is_kw("gosub"):
                    raise self.error("On … GoSub is not supported")
                raise self.error("Expected: GoTo or GoSub")
            labels = [str(self.next().value).lower()]
            while self.accept_op(","):
                labels.append(str(self.next().value).lower())
            return St("ongoto", line, expr, labels)
        self.expect_kw("error")
        if self.accept_kw("resume"):
            self.expect_kw("next")
            return St("onerror", line, "next", None)
        self.expect_kw("goto")
        t = self.next()
        if t.kind == "num" and t.value == 0:
            return St("onerror", line, "off", None)
        if t.kind == "op" and t.value == "-":
            self.next()
            return St("onerror", line, "off", None)
        return St("onerror", line, "goto", str(t.value).lower())

    def st_resume(self, line):
        self.next()
        if self.accept_kw("next"):
            return St("resume", line, "next")
        if self.at_eos():
            return St("resume", line, None)
        t = self.next()
        return St("resume", line, str(t.value).lower())

    def st_randomize(self, line):
        self.next()
        if not self.at_eos():
            self.parse_expr()
        return St("call", line, ("name", "randomize"), [])

    def st_beep(self, line):
        self.next()
        return None

    def st_raiseevent(self, line):
        self.next()
        name = self.ident().lower()
        args = []
        if self.accept_op("("):
            if not self.tok.is_op(")"):
                args = self.parse_args()
            self.expect_op(")")
        return St("raiseevent", line, name, args)

    def st_lset(self, line):
        self.next()
        target = self.parse_postfix(head=True)
        self.expect_op("=")
        return St("assign", line, target, self.parse_expr(), False)

    st_rset = st_lset

    def st_mid(self, line):
        # Mid(s, start[, len]) = text, or a variable called mid
        if self.peek().is_op("="):
            target = ("name", self.next().value.lower())
            self.next()
            return St("assign", line, target, self.parse_expr(), False)
        self.next()
        self.expect_op("(")
        args = self.parse_args()
        self.expect_op(")")
        self.expect_op("=")
        return St("midassign", line, args, self.parse_expr())

    def _unsupported(self, line):
        word = self.tok.value
        self._skip_line()
        return St("unsupported", line, word)

    st_get = st_put = st_seek = st_lock = st_unlock = st_appactivate = \
        st_sendkeys = st_width = _unsupported

    def _load(self, line):
        """Load UserForm1, Unload Me."""
        word = self.next().value.lower()
        return St("call", line, ("name", word), [(None, self.parse_expr())])

    st_load = st_unload = _load

    # ── files: Open, Close, Print #, Write #, Input #, Line Input # ──
    def _file_number(self):
        self.accept_op("#")
        return self.parse_expr()

    def st_open(self, line):
        self.next()
        path = self.parse_expr()
        mode = "random"
        if self.accept_kw("for"):
            mode = self.ident().lower()
            if mode not in ("input", "output", "append", "binary",
                            "random"):
                raise self.error("Expected: Input or Output or Append "
                                 "or Binary or Random")
        if self.accept_kw("access"):
            self.ident()
            if self.tok.is_kw("write"):
                self.next()
        while self.tok.is_kw("shared", "lock"):
            self.next()
            while self.tok.is_kw("read", "write"):
                self.next()
        self.expect_kw("as")
        num = self._file_number()
        reclen = None
        if self.tok.is_kw("len"):
            self.next()
            self.expect_op("=")
            reclen = self.parse_expr()
        return St("file", line, "open", (path, mode, num, reclen))

    def st_close(self, line):
        self.next()
        nums = []
        while not self.at_eos():
            nums.append(self._file_number())
            if not self.accept_op(","):
                break
        return St("file", line, "close", nums)

    st_reset = st_close

    def st_print(self, line):
        self.next()
        if not self.tok.is_op("#"):
            raise self.error("Expected: #")
        num = self._file_number()
        self.accept_op(",")
        return St("file", line, "print", (num, self.parse_print_items()))

    def st_write(self, line):
        self.next()
        num = self._file_number()
        self.accept_op(",")
        return St("file", line, "write", (num, self.parse_print_items()))

    def _targets(self):
        out = [self.parse_postfix(no_call=False)]
        while self.accept_op(","):
            out.append(self.parse_postfix(no_call=False))
        return out

    def st_input(self, line):
        self.next()
        num = self._file_number()
        self.expect_op(",")
        return St("file", line, "input", (num, self._targets()))

    def st_line(self, line):
        self.next()
        self.expect_kw("input")
        num = self._file_number()
        self.expect_op(",")
        return St("file", line, "lineinput", (num, self.parse_postfix()))

    def _path_statement(self, line):
        op = self.next().value.lower()
        return St("file", line, op, (self.parse_expr(),))

    st_kill = st_mkdir = st_rmdir = st_chdir = st_chdrive = _path_statement

    def st_filecopy(self, line):
        self.next()
        src = self.parse_expr()
        self.expect_op(",")
        return St("file", line, "filecopy", (src, self.parse_expr()))

    def st_name(self, line):
        self.next()
        old = self.parse_expr()
        self.expect_kw("as")
        return St("file", line, "name", (old, self.parse_expr()))

    # ── expressions ──────────────────────────────────────────────────
    def parse_args(self, stop_on_eos=False):
        """Argument list; a missing argument is ``(None, None)``."""
        args = []
        if self.tok.is_op(")"):
            return args
        while True:
            if self.tok.is_op(",") or (stop_on_eos and self.at_eos()):
                args.append((None, None))
            else:
                name = None
                if self.tok.kind == "id" and self.peek().is_op(":="):
                    name = self.next().value.lower()
                    self.next()
                self.accept_kw("byval")   # ByVal x:= is allowed
                args.append((name, self.parse_expr()))
            if not self.accept_op(","):
                return args

    def parse_expr(self):
        return self.parse_imp()

    def _binary(self, sub, ops=None, kws=None):
        left = sub()
        while True:
            t = self.tok
            if ops and t.kind == "op" and t.value in ops:
                op = self.next().value
            elif kws and t.kind == "id" and t.value.lower() in kws:
                op = self.next().value.lower()
            else:
                return left
            left = ("bin", op, left, sub())

    def parse_imp(self):
        return self._binary(self.parse_eqv, kws=("imp",))

    def parse_eqv(self):
        return self._binary(self.parse_xor, kws=("eqv",))

    def parse_xor(self):
        return self._binary(self.parse_or, kws=("xor",))

    def parse_or(self):
        return self._binary(self.parse_and, kws=("or", "orelse"))

    def parse_and(self):
        return self._binary(self.parse_not, kws=("and", "andalso"))

    def parse_not(self):
        if self.tok.is_kw("not"):
            self.next()
            return ("un", "not", self.parse_not())
        return self.parse_cmp()

    def parse_cmp(self):
        left = self.parse_concat()
        while True:
            t = self.tok
            if t.kind == "op" and t.value in _CMP:
                op = self.next().value
            elif t.is_kw("like", "is"):
                op = self.next().value.lower()
                if op == "is" and self.accept_kw("not"):
                    op = "isnot"
            else:
                return left
            left = ("bin", op, left, self.parse_concat())

    def parse_concat(self):
        return self._binary(self.parse_add, ops=("&",))

    def parse_add(self):
        return self._binary(self.parse_mod, ops=("+", "-"))

    def parse_mod(self):
        return self._binary(self.parse_intdiv, kws=("mod",))

    def parse_intdiv(self):
        return self._binary(self.parse_mul, ops=("\\",))

    def parse_mul(self):
        return self._binary(self.parse_unary, ops=("*", "/"))

    def parse_unary(self):
        if self.tok.is_op("-"):
            self.next()
            return ("un", "-", self.parse_unary())
        if self.tok.is_op("+"):
            self.next()
            return self.parse_unary()
        return self.parse_pow()

    def parse_pow(self):
        left = self.parse_postfix()
        while self.tok.is_op("^"):
            self.next()
            if self.tok.is_op("-"):
                self.next()
                right = ("un", "-", self.parse_postfix())
            else:
                right = self.parse_postfix()
            left = ("bin", "^", left, right)
        return left

    def parse_primary(self):
        t = self.tok
        if t.kind in ("num", "str", "date"):
            self.next()
            return ("lit", t.value)
        if t.kind == "bracket":
            self.next()
            return ("bracket", t.value)
        if t.is_op("("):
            self.next()
            e = self.parse_expr()
            self.expect_op(")")
            return ("paren", e)
        if t.is_op("."):
            # member of the With object
            self.next()
            return ("member", None, self.ident().lower())
        if t.is_op("!"):
            self.next()
            return ("call", ("withobj",), [(None, ("lit", self.ident()))])
        if t.is_op("#") and self.peek().kind in ("num", "id"):
            self.next()                  # a file number: Input(1, #1)
            return self.parse_primary()
        if t.kind == "id":
            w = t.value.lower()
            if w == "new":
                self.next()
                name = self.ident()
                while self.accept_op("."):
                    name = self.ident()
                return ("new", name.lower())
            if w == "typeof":
                self.next()
                e = self.parse_postfix()
                self.expect_kw("is")
                name = self.ident()
                while self.accept_op("."):
                    name = self.ident()
                return ("typeof", e, name.lower())
            if w == "addressof":
                self.next()
                return ("lit", self.ident())
            if w == "not":               # "a + Not b": VBA allows it
                self.next()
                return ("un", "not", self.parse_not())
            if w in ("true", "false"):
                self.next()
                return ("lit", w == "true")
            if w in ("nothing", "empty", "null", "me"):
                self.next()
                return ("const", w)
            self.next()
            return ("name", w)
        raise self.error("Expected: expression")

    def _paren_holds_list(self):
        """True when the "(" here holds a top-level "," or ":=" and is
        followed by "." — "Foo _\n (a, b).Bar" is a call, not a value."""
        depth, j, listy = 0, self.i, False
        while j < len(self.toks):
            t = self.toks[j]
            if t.kind in ("nl", "eof"):
                return False
            if t.is_op("("):
                depth += 1
            elif t.is_op(")"):
                depth -= 1
                if depth == 0:
                    return listy and self.toks[j + 1].is_op(".")
            elif depth == 1 and t.is_op(",", ":="):
                listy = True
            j += 1
        return False

    def parse_postfix(self, head=False, no_call=False):
        e = self.parse_primary()
        while True:
            t = self.tok
            if t.is_op("."):
                # "MsgBox .Name" inside With: the call takes .Name
                if head and t.space and e[0] in ("name", "member"):
                    return e
                self.next()
                name = self.tok
                if name.kind not in ("id", "bracket"):
                    raise self.error("Expected: identifier")
                self.next()
                e = ("member", e, str(name.value).lower())
                continue
            if t.is_op("!") and self.peek().kind in ("id", "bracket"):
                self.next()
                key = self.next().value
                e = ("call", e, [(None, ("lit", key))])
                continue
            if t.is_op("(") and not no_call:
                # "Foo (x)" at the start of a statement is a call with a
                # parenthesised argument, not Foo(x).
                if head and t.space and e[0] in ("name", "member") \
                        and not self._paren_holds_list():
                    return e
                self.next()
                args = self.parse_args()
                self.expect_op(")")
                e = ("call", e, args)
                continue
            return e


def parse_module(source: str, name: str = "Module1",
                 kind: str = "standard") -> Module:
    return Parser(source, name).parse_module(kind)
