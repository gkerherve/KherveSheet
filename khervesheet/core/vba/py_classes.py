"""Python classes as VBA class modules (for :mod:`from_python`).

A class converted from VBA (``class Dictionary(VbaClass)``) goes back
to the class module it came from: the fields set in ``__init__`` are
the module's declarations, ``Class_Initialize`` runs the rest, the
``_get_X`` / ``_let_X`` / ``_set_X`` methods are ``Property Get / Let
/ Set X`` and ``_default`` is the default member.  A plain Python class
whose ``__init__`` takes no arguments converts the same way; one that
needs constructor arguments has no VBA equivalent.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import ast
import re

_PROP = re.compile(r"_(get|let|set)_(\w+)\Z")


def is_module_class(node: ast.ClassDef) -> bool:
    """A class that becomes a class module (not a Type's Record, not an
    Enum's constants)."""
    bases = [b.id for b in node.bases if isinstance(b, ast.Name)]
    return bases in ([], ["VbaClass"], ["object"]) and \
        len(bases) == len(node.bases) and not is_enum(node)


def is_enum(node: ast.ClassDef) -> bool:
    """``class Colour: Red = 0; Green = Red + 1`` — a converted Enum."""
    if node.bases:
        return False
    body = [st for st in node.body if not (
        isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant))]
    return bool(body) and all(
        isinstance(st, ast.Assign) and len(st.targets) == 1 and
        isinstance(st.targets[0], ast.Name) for st in body)


def enum_lines(conv, node):
    """The VBA ``Public Enum … End Enum`` for *node*."""
    from .from_python import vname
    out = [f"Public Enum {node.name}"]
    prev = None
    for st in node.body:
        if not isinstance(st, ast.Assign):
            continue
        name, v = st.targets[0].id, st.value
        # "Fail = Pass + 1" is VBA's own numbering
        auto = isinstance(v, ast.BinOp) and isinstance(v.op, ast.Add) and \
            isinstance(v.left, ast.Name) and v.left.id == prev and \
            isinstance(v.right, ast.Constant) and v.right.value == 1
        first0 = prev is None and isinstance(v, ast.Constant) and \
            v.value == 0
        out.append(f"    {vname(name)}" if auto or first0 else
                   f"    {vname(name)} = {conv.expr(v)}")
        prev = name
    out.append("End Enum")
    return out


def _field_type(value, objects):
    """A field's VBA type from the value ``__init__`` gives it."""
    if isinstance(value, ast.Constant):
        v = value.value
        if isinstance(v, bool):
            return "Boolean"
        if isinstance(v, int):
            return "Long"
        if isinstance(v, float):
            return "Double"
        if isinstance(v, str):
            return "String"
        return "Object" if objects else "Variant"
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        f = value.func.id
        if f == "CDate":
            return "Date"
        if f == "New" and value.args and \
                isinstance(value.args[0], ast.Constant):
            return str(value.args[0].value)
    return "Object" if objects else "Variant"


def _is_plain_default(value):
    """A value VBA gives a declared field by itself (no Class_Initialize
    line needed)."""
    if isinstance(value, ast.Constant):
        return value.value in (None, 0, 0.0, "", False)
    if isinstance(value, ast.Name):
        return value.id in ("Empty", "None")
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        if value.func.id == "CDate" and len(value.args) == 1 and \
                isinstance(value.args[0], ast.Constant) and \
                value.args[0].value == 0:
            return True
        if value.func.id == "NewArray" and not value.args:
            return True
    return False


def class_module(parent, node: ast.ClassDef):
    """(VBA code, todos) of the class module for *node*."""
    from .from_python import Converter, _Unsupported, vname
    c = Converter(parent.source, node.name)
    c.in_class = True
    c.classes = parent.classes
    c.types = parent.types
    lo, hi = node.lineno, node.end_lineno or node.lineno
    c.comments = {k: v for k, v in parent.comments.items() if lo <= k <= hi}

    default = enum = None
    props = set()
    consts = []
    methods = []
    init = None
    for st in node.body:
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and \
                isinstance(st.targets[0], ast.Name):
            name, v = st.targets[0].id, st.value
            if name in ("_default", "_enum") and \
                    isinstance(v, ast.Constant):
                if name == "_default":
                    default = str(v.value)
                else:
                    enum = str(v.value)
                continue
            if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                    v.func.id in ("Property", "IndexedProperty"):
                props.add(name)
                continue
            consts.append((name, v))
            continue
        if isinstance(st, ast.FunctionDef):
            if st.name == "__init__":
                init = st
            else:
                methods.append(st)
            continue
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant):
            continue                        # the docstring
        raise _Unsupported("class body")

    # fields: what __init__ sets on self
    fields, setup, has_init = [], [], False
    if init is not None:
        if len(init.args.args) > 1 or init.args.vararg:
            raise _Unsupported("constructor arguments")
        for st in init.body:
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and \
                    isinstance(st.targets[0], ast.Attribute) and \
                    isinstance(st.targets[0].value, ast.Name) and \
                    st.targets[0].value.id == "self":
                fields.append((st.targets[0].attr, st.value, st.lineno))
                if not _is_plain_default(st.value):
                    setup.append(st)
                continue
            if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) \
                    and isinstance(st.value.func, ast.Attribute) and \
                    st.value.func.attr == "Class_Initialize":
                has_init = True
                continue
            if isinstance(st, ast.Expr) and \
                    isinstance(st.value, ast.Constant):
                continue
            setup.append(st)

    # which fields hold objects (Set, Is Nothing)
    obj_fields = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            t = n.targets[0]
            if isinstance(t, ast.Attribute) and \
                    isinstance(t.value, ast.Name) and t.value.id == "self" \
                    and c.obj_value(n.value):
                obj_fields.add(t.attr)
        if isinstance(n, ast.Compare) and \
                isinstance(n.left, ast.Attribute) and \
                isinstance(n.left.value, ast.Name) and \
                n.left.value.id == "self" and \
                any(isinstance(o, (ast.Is, ast.IsNot)) for o in n.ops):
            obj_fields.add(n.left.attr)
    c.objects |= obj_fields
    c.fields_obj = obj_fields
    c.obj_funcs = parent.obj_funcs

    head = [f"' {node.name}: converted from Python by kSheet.", ""]
    doc = ast.get_docstring(node)
    if doc and not doc.startswith("Class module "):
        head += [f"' {ln}" for ln in doc.split("\n")] + [""]
    head.append("Option Explicit")
    decls = []
    for name, v in consts:
        decls.append(f"Private Const {vname(name)} = {c.expr(v)}")
    for name, v, line in fields:
        for k in sorted(k for k in c.comments if k <= line):
            decls.append(f"' {c.comments.pop(k)}")
        dims = ""
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id == "NewArray":
            dims = "()"
        typ = _field_type(v, name in obj_fields)
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in parent.types and not v.args:
            typ = v.func.id
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                v.func.id in parent.classes and not v.args:
            typ = v.func.id
        decls.append(f"Public {vname(name)}{dims} As {typ}")

    if setup and not has_init:
        # the rest of __init__ is the class's own Class_Initialize
        methods.insert(0, ast.FunctionDef(
            name="Class_Initialize", args=init.args, body=setup,
            decorator_list=[], returns=None, lineno=init.lineno,
            end_lineno=init.end_lineno, type_params=[]))
        setup = []
    elif setup:
        for m in methods:
            if m.name == "Class_Initialize":
                m.body[:0] = setup
                break

    c.functions = {m.name for m in methods}
    for m in methods:
        pm = _PROP.match(m.name)
        kind, vba = (pm.group(1), vname(pm.group(2))) if pm else \
            ("method", vname(m.name))
        method = [kind, vba]
        if default and vba == vname(default) and kind in ("get", "method"):
            method.append(f"Attribute {vba}.VB_UserMemId = 0")
        elif enum and vba == vname(enum) and kind in ("get", "method"):
            method.append(f"Attribute {vba}.VB_UserMemId = -4")
        c.emit("")
        c.comments_before(m.lineno - 1)
        mark = len(c.out)
        c.method = tuple(method)
        try:
            c.function(m)
        except _Unsupported:
            del c.out[mark:]
            c.ind = 0
            c.method = None
            c.todo(m)
    c.comments_before(10 ** 9)
    lines = head + ([""] + decls if decls else []) + c.out
    text = "\n".join(lines).rstrip() + "\n"
    text = re.sub(r"\n{3,}", "\n\n", text)
    for k in [k for k in parent.comments if lo <= k <= hi]:
        parent.comments.pop(k)
    return text, c.todos


def _gives_objects(fn, objish):
    """Every value *fn* returns is an object (a function that sometimes
    gives text is a Variant: its callers say Set themselves)."""
    values = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Return) and n.value is not None:
            v = n.value
            if isinstance(v, ast.Tuple) and v.elts:
                v = v.elts[0]               # return result, i (ByRef)
            values.append(v)
    if not values:
        return False
    sets = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and \
                isinstance(n.targets[0], ast.Name):
            v = n.value
            if not (isinstance(v, ast.Constant) and v.value is None):
                sets.setdefault(n.targets[0].id, []).append(v)
    # the variables that only ever hold objects (Spec = New X; r = Spec)
    objvars = set()
    while True:
        more = {k for k, vals in sets.items() if k not in objvars and
                all(objish(x, objvars) for x in vals)}
        if not more:
            break
        objvars |= more
    seen = False
    for v in values:
        if objish(v, objvars):
            seen = True
        elif not (isinstance(v, ast.Constant) and v.value is None):
            return False
    return seen


def object_functions(trees, classes) -> set:
    """Names of the functions, methods and Properties in *trees* that
    return an object (``New X``, a class's instance, ``CreateObject``,
    ``self`` or another of them), so their callers assign with Set."""
    funcs = [n for t in trees for n in ast.walk(t)
             if isinstance(n, ast.FunctionDef)]
    names = set()

    def objish(e, assigned):
        if isinstance(e, ast.Name):
            return e.id == "self" or e.id in assigned
        if isinstance(e, ast.Call):
            f = e.func
            if isinstance(f, ast.Name):
                return f.id in ("New", "CreateObject", "GetObject") or \
                    f.id in classes or f.id in names
            if isinstance(f, ast.Attribute):
                return f.attr in names
        if isinstance(e, ast.Attribute):
            return e.attr in names
        return False

    while True:
        grew = False
        for fn in funcs:
            pm = _PROP.match(fn.name)
            name = pm.group(2) if pm else fn.name
            if name in names or (pm and pm.group(1) != "get"):
                continue
            if _gives_objects(fn, objish):
                names.add(name)
                grew = True
        if not grew:
            return names


__all__ = ["class_module", "is_module_class", "object_functions"]
