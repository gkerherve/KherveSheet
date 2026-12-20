"""Python's dicts, list appends and comprehensions as VBA (for
:mod:`from_python`).

A dict is a ``Scripting.Dictionary``: ``d = {}`` creates one,
``d[k]`` reads and writes ``d(k)``, ``k in d`` is ``d.Exists(k)``,
``len(d)`` is ``d.Count``, ``for k, v in d.items()`` walks ``d.Keys``,
``del d[k]`` is ``d.Remove k`` and ``x = d.get(k, 0)`` an If.  A list
grows with ``ReDim Preserve`` (``xs = []`` is ``Array()``, whose
UBound is -1), and a list comprehension assigned to a name becomes the
loop that fills it.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import ast


def is_dict_value(e) -> bool:
    """``{}``, ``{"a": 1}``, ``dict()``."""
    if isinstance(e, ast.Dict):
        return True
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and \
        e.func.id == "dict" and not e.args and not e.keywords


def dict_names(fn) -> set:
    """The names *fn* assigns a dict to."""
    return {n.targets[0].id for n in ast.walk(fn)
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and
            isinstance(n.targets[0], ast.Name) and is_dict_value(n.value)}


def appended_names(fn) -> set:
    """The names *fn* calls ``.append`` on (lists)."""
    return {n.func.value.id for n in ast.walk(fn)
            if isinstance(n, ast.Call) and
            isinstance(n.func, ast.Attribute) and n.func.attr == "append"
            and isinstance(n.func.value, ast.Name)}


def is_dict(conv, e) -> bool:
    return isinstance(e, ast.Name) and e.id in conv.dicts


def assign(conv, t, v) -> bool:
    """``d = {…}``, ``ys = [… for …]``, ``x = d.get(k, dflt)``: True
    when handled here."""
    from .from_python import vname
    if isinstance(t, ast.Name) and is_dict_value(v):
        name = vname(t.id)
        conv.objects.add(t.id)
        conv.emit(f'Set {name} = CreateObject("Scripting.Dictionary")')
        if isinstance(v, ast.Dict):
            for k, x in zip(v.keys, v.values):
                if k is None:
                    raise _unsupported("dict unpacking")
                conv.emit(f"{name}.Add {conv.expr(k)}, {conv.expr(x)}")
        return True
    if isinstance(t, ast.Name) and isinstance(v, ast.ListComp):
        comprehension(conv, t.id, v)
        return True
    if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and \
            v.func.attr == "get" and is_dict(conv, v.func.value) and \
            len(v.args) in (1, 2):
        d = conv.expr(v.func.value)
        k = conv.expr(v.args[0])
        left = conv.target(t)
        dflt = conv.expr(v.args[1]) if len(v.args) == 2 else "Empty"
        conv.emit(f"If {d}.Exists({k}) Then")
        conv.emit(f"    {left} = {d}({k})")
        conv.emit("Else")
        conv.emit(f"    {left} = {dflt}")
        conv.emit("End If")
        return True
    return False


def comprehension(conv, name, comp):
    """``ys = [f(x) for x in xs if c]`` as the loop that fills ys."""
    from .from_python import vname
    if len(comp.generators) != 1 or comp.generators[0].is_async:
        raise _unsupported("nested comprehension")
    g = comp.generators[0]
    conv.lists.add(name)
    conv.appended.add(name)
    ys = vname(name)
    conv.emit(f"{ys} = Array()")
    loop = ast.For(target=g.target, iter=g.iter, orelse=[],
                   body=[], lineno=comp.lineno)
    add = ast.Expr(value=ast.Call(
        func=ast.Attribute(value=ast.Name(id=name, ctx=ast.Load()),
                           attr="append", ctx=ast.Load()),
        args=[comp.elt], keywords=[]), lineno=comp.lineno)
    body = [add]
    for cond in reversed(g.ifs):
        body = [ast.If(test=cond, body=body, orelse=[], lineno=comp.lineno)]
    loop.body = body
    for node in ast.walk(loop):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            conv.locals.add(node.id)
    conv.s_For(loop)


def append(conv, owner, args) -> bool:
    """``xs.append(v)``: grow the array by one."""
    if len(args) != 1 or not isinstance(owner, ast.Name):
        return False
    xs = conv.expr(owner)
    conv.emit(f"ReDim Preserve {xs}(UBound({xs}) + 1)")
    val = conv.expr(args[0])
    conv.emit(f"Set {xs}(UBound({xs})) = {val}" if conv.obj_value(args[0])
              else f"{xs}(UBound({xs})) = {val}")
    return True


def call(conv, owner, attr, args):
    """``d.keys()`` and friends as an expression, else None."""
    if not is_dict(conv, owner):
        return None
    d = conv.expr(owner)
    if attr == "keys" and not args:
        return f"{d}.Keys"
    if attr == "values" and not args:
        return f"{d}.Items"
    return None


def length(conv, e):
    """``len(d)`` → ``d.Count``, else None."""
    return f"{conv.expr(e)}.Count" if is_dict(conv, e) else None


def contains(conv, key, d, negate):
    """``k in d`` → ``d.Exists(k)``, else None."""
    if not is_dict(conv, d):
        return None
    test = f"{conv.expr(d)}.Exists({conv.expr(key)})"
    return f"Not {test}" if negate else test


def for_loop(conv, st) -> bool:
    """``for k in d`` / ``d.keys()`` / ``d.values()`` / ``d.items()``."""
    from .from_python import vname
    it = st.iter
    method = None
    if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and \
            not it.args and it.func.attr in ("keys", "values", "items"):
        method, it = it.func.attr, it.func.value
    if not is_dict(conv, it):
        return False
    d = conv.expr(it)
    if method == "items":
        tgt = st.target
        if not (isinstance(tgt, ast.Tuple) and len(tgt.elts) == 2 and
                all(isinstance(x, ast.Name) for x in tgt.elts)):
            raise _unsupported("items target")
        k, v = (vname(x.id) for x in tgt.elts)
        conv.locals.update(x.id for x in tgt.elts)
        conv.emit(f"For Each {k} In {d}.Keys")
        conv.ind += 1
        conv.emit(f"{v} = {d}({k})")
        conv.ind -= 1
    else:
        if not isinstance(st.target, ast.Name):
            raise _unsupported("for target")
        k = vname(st.target.id)
        src = f"{d}.Items" if method == "values" else f"{d}.Keys"
        conv.emit(f"For Each {k} In {src}")
    cont = conv.continue_label(st.body)
    conv.loops.append("For")
    conv.block(st.body)
    conv.loops.pop()
    if cont:
        conv.emit_label(cont)
    conv.emit(f"Next {k}")
    return True


def delete(conv, st) -> bool:
    """``del d[k]`` → ``d.Remove k``."""
    done = False
    for t in st.targets:
        if isinstance(t, ast.Subscript) and is_dict(conv, t.value):
            conv.emit(f"{conv.expr(t.value)}.Remove {conv.expr(t.slice)}")
            done = True
        else:
            raise _unsupported("del")
    return done


def _unsupported(what):
    from .from_python import _Unsupported
    return _Unsupported(what)


__all__ = ["append", "assign", "call", "comprehension", "contains",
           "delete", "dict_names", "appended_names", "for_loop", "length",
           "is_dict_value"]
