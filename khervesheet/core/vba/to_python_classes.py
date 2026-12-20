"""VBA → Python, the parts about whole modules (for :mod:`to_python`):
class modules as Python classes, Enums, Declare statements, and which
ByRef parameters each procedure changes (those come back to the
caller).  A mixin of ``to_python.Converter``.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from . import to_python as _tp


class ModuleParts:
    """Mixed into ``to_python.Converter``."""

    def emit_enum(self, ename, members):
        """``Enum Colour … End Enum`` as a class of constants, each also a
        plain name (VBA reads ``Colour.Red`` and ``Red``)."""
        self.emit()
        self.emit()
        self.emit(f"class {self.capital(ename)}:")
        self.ind += 1
        self.emit(f"# Enum {self.cased(ename)}")
        prev = None
        for m, (how, val) in members.items():
            name = self.var(m)
            if how == "next":
                v = str(val) if prev is None and val is not None \
                    else f"{prev} + 1" if prev is not None else "0"
            else:
                v = self.expr(val)
            self.emit(f"{name} = {v}")
            prev = name
        self.ind -= 1
        self.emit()
        for m in members:
            self.emit(f"{self.var(m)} = {self.capital(ename)}.{self.var(m)}")

    def declare(self, p):
        """``Declare Function GetTickCount Lib "kernel32" …``"""
        self.emit()
        self.emit(f"# Declare {p.name} in {p.lib}: kSheet answers the "
                  f"usual Windows calls in Python")
        text = _tp._declare_text(self.source, p.line)
        if text:
            self.emit(f"# VBA: {text}")     # From Python puts it back
        self.emit(f"{self.var(p.name.lower())} = Declared("
                  f"{_tp._str_lit(p.lib)}, {_tp._str_lit(p.alias or p.name)})")

    def sorted_procs(self):
        allp = list(self.procs.values()) + [
            q for kinds in self.own_props.values() for q in kinds.values()]
        return sorted({id(q): q for q in allp}.values(),
                      key=lambda q: q.line)

    def find_byref(self, procs):
        """The ByRef parameters each Sub (and Private Function) changes,
        itself or by passing them on to one that does: those come back
        to the caller (a Sub returns them, a Function returns them after
        its result)."""
        cands = [p for p in procs if not p.lib and (
            p.kind == "sub" or (p.kind == "function" and p.private))]
        while True:
            grew = False
            for p in cands:
                changed = _tp._assigned(p.body) | self._passed_on(p.body)
                outs = [i for i, prm in enumerate(p.params)
                        if prm.byref and not prm.paramarray and
                        not prm.is_array and prm.name.lower() in changed]
                if outs and outs != self.byref_out.get(p.name.lower()):
                    self.byref_out[p.name.lower()] = outs
                    grew = True
            if not grew:
                return

    def _passed_on(self, body):
        """Names given to a procedure in a position it changes."""
        out = set()
        for target, args in _tp._calls_in(body):
            if target[0] != "name" or target[1] not in self.byref_out:
                continue
            proc = self.procs.get(target[1])
            if proc is None:
                continue
            pnames = [q.name.lower() for q in proc.params]
            for n, (name, a) in enumerate(args):
                idx = pnames.index(name) if name in pnames else n
                if idx in self.byref_out[target[1]] and a is not None \
                        and a[0] == "name":
                    out.add(a[1])
        return out

    def out_targets(self, low, args, outs):
        """What each changed ByRef argument is written back to ("_"
        when the caller passed something other than a variable)."""
        proc = self.procs[low]
        pnames = [prm.name.lower() for prm in proc.params]
        by_index = {}
        for n, (name, a) in enumerate(args):
            idx = pnames.index(name) if name in pnames else n
            by_index[idx] = a
        targets = []
        for i in outs:
            a = by_index.get(i)
            if a is not None and a[0] == "name" and \
                    (self.is_var(a[1]) or not self.is_proc(a[1])
                     and a[1] not in _tp._app_members()):
                targets.append(self.name_expr(a[1], False))
            else:
                targets.append("_")
        return targets

    def byref_function(self, e):
        """A call of a Function that hands back ByRef parameters."""
        if e[0] != "call" or e[1][0] != "name":
            return None
        low = e[1][1]
        p = self.procs.get(low)
        if p is None or p.kind != "function" or low not in self.byref_out \
                or self.is_var(low):
            return None
        return low

    def convert_class(self, mod, decls):
        """A class module as a Python class: fields set in __init__
        (which then runs Class_Initialize), procedures as methods,
        Properties as properties."""
        consts = [d for d in decls if d.kind == "const"]
        if consts:
            self.emit()
        for d in consts:
            self.comments_before(d.line)
            for name, e in d.a[0]:
                self.module_vars[name.lower()] = "const"
                self.emit(f"{self.var(name.lower())} = {self.expr(e)}")
        first = min((d.line for d in decls), default=None) or min(
            (q.line for q in self.sorted_procs()), default=10 ** 9)
        self.comments_before(first - 1)
        self.emit()
        self.emit()
        self.emit(f"class {self.name}(VbaClass):")
        self.ind += 1
        self.emit(f'"""Class module {self.name}."""')
        ids = getattr(mod, "member_ids", {}) or {}
        if 0 in ids:
            self.emit(f'_default = "{self.member_name(ids[0])}"')
        if -4 in ids:
            self.emit(f'_enum = "{self.member_name(ids[-4])}"')
        fields = []
        for d in decls:
            if d.kind == "dim":
                for name, dims, typ, new in d.a[0]:
                    self.module_vars[name.lower()] = typ
                    if dims is not None:
                        self.module_arrays.add(name.lower())
                    fields.append((d, name, dims, typ, new))
            elif d.kind != "const":
                self.todo(d.kind, d.line)
        init = "class_initialize" in self.procs
        if fields or init:
            self.emit()
            self.emit("def __init__(self):")
            self.ind += 1
            for d, name, dims, typ, new in fields:
                self.comments_before(d.line)
                low = name.lower()
                value = self.new_array(dims) if dims is not None \
                    else self.default(typ, new)
                self.emit(f"self.{self.var(low)} = {value}")
            if init:
                self.emit("self.Class_Initialize()")
            self.ind -= 1
        procs = self.sorted_procs()
        self.find_byref(procs)
        ends = _tp._end_lines(self.source)
        for p in procs:
            end = next((e for e in ends if e > p.line), None)
            self.emit()
            self.comments_before(p.line, upto_inclusive=False)
            if p.lib:
                self.declare(p)
                continue
            self.proc(p, end)
        for low, kinds in self.own_props.items():
            name = self.var(low)
            get, let, set_ = (kinds.get(k) for k in ("get", "let", "set"))
            indexed = (get is not None and get.params) or any(
                q is not None and len(q.params) > 1 for q in (let, set_))
            parts = [f"_{k}_{name}" if kinds.get(k) is not None else "None"
                     for k in ("get", "let", "set")]
            while parts and parts[-1] == "None":
                parts.pop()
            self.emit()
            self.emit(f"{name} = {'IndexedProperty' if indexed else 'Property'}"
                      f"({', '.join(parts)})")
        self.comments_before(10 ** 9)
        self.ind -= 1
        code = "\n".join(self.out).rstrip() + "\n"
        return _tp.Result(code, self.todos, [])

    def member_name(self, low):
        return self.var(low)


__all__ = ["ModuleParts"]
