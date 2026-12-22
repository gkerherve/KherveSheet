"""Names (Excel's Name Manager) for macros: Names, Name.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .. import names as N
from .objects import VbaObject
from .range_more import ItemList
from .values import MISSING, VbaError, to_str


def _bare(name):
    """'Sheet1'!Data → Data (kSheet's names are the workbook's)."""
    return to_str(name).rpartition("!")[2]


class Names(ItemList):
    def __init__(self, app):
        self.app = app

    def items(self):
        return [Name(self.app, n) for n, _r in sorted(
            self.app.host.names().values(), key=lambda x: x[0].lower())]

    def m_item(self, index=MISSING, indexlocal=MISSING, refersto=MISSING):
        if isinstance(index, str):
            index = _bare(index)
        return super().m_item(index)

    def m_add(self, name=MISSING, refersto=MISSING, visible=MISSING,
              macrotype=MISSING, shortcutkey=MISSING, category=MISSING,
              namelocal=MISSING, referstolocal=MISSING,
              categorylocal=MISSING, referstor1c1=MISSING,
              referstor1c1local=MISSING):
        name = _bare(namelocal if name is MISSING else name)
        ref = refersto if refersto is not MISSING else referstolocal
        if not N.valid(name):
            raise VbaError(1004, "The name that you entered is not valid.")
        if ref is MISSING and referstor1c1 is not MISSING:
            from .r1c1 import r1c1_to_a1
            ref = r1c1_to_a1(to_str(referstor1c1), 0, 0)
        _store(self.app, name, ref)
        return Name(self.app, name)


def _store(app, name, ref):
    from .excel_range import Range, parse_address
    if isinstance(ref, Range):
        text = ref.refers_to()
    else:
        text = N.normalise(to_str(ref))
        parsed = parse_address(text[1:])
        if parsed is not None and parsed[0] is None:
            text = app.make_range(app.host.active_sheet(),
                                  text[1:]).refers_to()
        elif parsed is None:
            text = app.formula_in(text)
    d = dict(app.host.names())
    d[name.lower()] = (name, text)
    app.host.set_names(d)


class Name(VbaObject):
    IGNORED_SETS = frozenset({"visible", "comment", "category"})

    def __init__(self, app, name):
        self.app, self.key = app, name.lower()

    def _entry(self):
        e = self.app.host.names().get(self.key)
        if e is None:
            raise VbaError(1004)
        return e

    def p_name(self):
        return self._entry()[0]

    p_namelocal = p_name

    def s_name(self, v):
        _old, ref = self._entry()
        self.m_delete()
        self.key = to_str(v).lower()
        _store(self.app, to_str(v), ref)

    def p_refersto(self):
        return self._entry()[1]

    p_referstolocal = p_value = p_refersto

    def s_refersto(self, v):
        _store(self.app, self._entry()[0], v)

    def p_refersrange(self):
        return self.app.make_range(self.app.host.active_sheet(),
                                   self._entry()[1][1:])

    p_referstorange = p_refersrange

    def p_visible(self):
        return True

    def p_parent(self):
        return self.app.workbook

    def default_get(self, args=()):
        return self.p_refersto()

    def m_delete(self):
        d = dict(self.app.host.names())
        d.pop(self.key, None)
        self.app.host.set_names(d)
        return True
