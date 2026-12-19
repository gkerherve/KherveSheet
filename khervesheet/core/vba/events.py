"""Class events: ``Event``, ``RaiseEvent`` and ``WithEvents``.

``Set x = New Thing`` on a variable declared ``WithEvents`` makes the
declaring module listen: a ``RaiseEvent Changed(…)`` inside that Thing
runs ``x_Changed(…)`` there, ByRef arguments and all (the usual way to
cancel).

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations


def listen(source, owner, module, name, store):
    """*module*'s ``<name>_<Event>`` handlers, run on *owner*, now hear
    *source*.  ``store`` is where the variable lives: a listener whose
    variable no longer holds *source* is dropped when an event fires."""
    for entry in source.listeners:
        if entry[2] == name and entry[3] is store:
            return
    source.listeners.append((owner, module, name, store))


def raise_event(interp, st, frame):
    from .objects import ClassInstance
    source = frame.me
    if not isinstance(source, ClassInstance):
        return
    event, raw = st.a
    live = [e for e in source.listeners if e[3].get(e[2]) is source]
    source.listeners[:] = live
    for owner, mod, var, _store in live:
        handler = mod.procs.get(f"{var}_{event}")
        if handler is None:
            continue
        pos, kw = interp.eval_args(raw, frame)
        setters = interp._byref_setters(handler, raw, frame)
        interp.call_proc(handler, pos, kw, me=owner, setters=setters)
