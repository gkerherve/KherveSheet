"""Jumps inside a procedure: labels in nested blocks (the "continue"
label at the end of a loop body), ``On n GoTo`` and ``GoSub … Return``.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .parser import St
from .values import VbaError, to_long


def find_label(block, label):
    """(the statement list holding *label*, its index), searched through
    every nested block of a procedure body."""
    for i, st in enumerate(block):
        if st.kind == "label" and st.a[0] == label:
            return block, i
    for st in block:
        for part in _sub_blocks(st.a):
            got = find_label(part, label)
            if got is not None:
                return got
    return None


def _sub_blocks(values):
    for v in values:
        if isinstance(v, list):
            if v and all(isinstance(x, St) for x in v):
                yield v
            else:
                yield from _sub_blocks(v)
        elif isinstance(v, tuple):
            yield from _sub_blocks(v)


def exec_labelled(interp, body, labels, frame):
    """Run a block that holds labels: a GoTo to one of them lands here."""
    from .interp import GotoSignal
    i = 0
    while i < len(body):
        st = body[i]
        try:
            interp.exec_stmt(st, frame)
            i += 1
        except GotoSignal as g:
            if g.label not in labels:
                raise
            i = labels[g.label]
        except VbaError as e:
            if frame.on_error == "next" and not frame.in_handler:
                interp._fill_err(e, st)
                i += 1
                continue
            if not e.line:
                e.line = st.line
                e.proc = frame.proc.name if frame.proc else ""
            raise


def on_goto(interp, st, frame):
    """On n GoTo a, b, c: the n-th label; past the list, carry on."""
    from .interp import GotoSignal
    n = to_long(interp.eval(st.a[0], frame))
    if n < 0 or n > 255:
        raise VbaError(5)
    if 1 <= n <= len(st.a[1]):
        raise GotoSignal(st.a[1][n - 1])


def gosub(interp, st, frame):
    """GoSub label: run from the label until Return, then carry on after
    the GoSub."""
    from .interp import GotoSignal, ReturnSignal
    found = find_label(frame.proc.body, st.a[0]) if frame.proc else None
    if found is None:
        raise VbaError(1004, f"Label not defined: {st.a[0]}")
    block, i = found
    labels = interp._block_labels(block)
    frame.gosub_depth += 1
    try:
        while i < len(block):
            try:
                interp.exec_stmt(block[i], frame)
                i += 1
            except GotoSignal as g:
                if g.label not in labels:
                    raise
                i = labels[g.label]
    except ReturnSignal:
        return
    finally:
        frame.gosub_depth -= 1
    raise VbaError(3)          # fell off the block without a Return
