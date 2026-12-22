"""Range.FormatConditions: conditional formats made by macros.

The rules are ``cond_format``'s dicts (``{"r1", "c1", "r2", "c2", "type",
"v1", "v2", "fill", "font", "colors"}``), the first one winning.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .objects import VbaObject
from .range_more import ItemList
from .values import EMPTY, MISSING, VbaError, to_bool, to_long, to_str

_OPS = {1: "between", 2: "notbetween", 3: "eq", 4: "ne", 5: "gt", 6: "lt",
        7: "ge", 8: "le"}
_OPS_BACK = {v: k for k, v in _OPS.items()}
_TYPES = {"expr": 2, "scale": 3, "databar": 4, "top": 5, "bottom": 5,
          "dup": 8, "unique": 8, "text": 9, "above_avg": 12,
          "below_avg": 12}


class FormatConditions(ItemList):
    def __init__(self, rng):
        self.rng = rng

    def items(self):
        out = []
        for rule in self.rng.host.cond_rules(self.rng.sheet):
            if any(rule["r1"] <= a[2] and rule["r2"] >= a[0] and
                   rule["c1"] <= a[3] and rule["c2"] >= a[1]
                   for a in self.rng.areas):
                out.append(FormatCondition(self.rng, rule))
        return out

    def _new(self, **rule):
        host, sheet = self.rng.host, self.rng.sheet
        rules = list(host.cond_rules(sheet))
        first = None
        for a in self.rng.areas:
            r1, c1, r2, c2 = a
            nr, nc = host.used_extent(sheet)
            made = {"r1": r1, "c1": c1, "r2": min(r2, max(nr + 1000, r1)),
                    "c2": min(c2, max(nc + 100, c1)), **rule}
            rules.append(made)
            first = first or made
        host.set_cond_rules(sheet, rules)
        return FormatCondition(self.rng, first)

    def m_add(self, type, operator=MISSING, formula1=MISSING,
              formula2=MISSING, string=MISSING, textoperator=MISSING,
              *a, **kw):
        kind = to_long(type)

        def val(f):
            return "" if f is MISSING else to_str(f)
        if kind == 1:
            op = _OPS.get(3 if operator is MISSING else to_long(operator))
            if op is None:
                raise VbaError(5)
            rule = {"type": op, "v1": _plain(val(formula1))}
            if op in ("between", "notbetween"):
                rule["v2"] = _plain(val(formula2))
            return self._new(**rule)
        if kind == 2:
            f = val(formula1)
            if not f.startswith("="):
                f = "=" + f
            return self._new(type="expr",
                             v1=self.rng.app.formula_in(f))
        if kind == 9:
            return self._new(type="text", v1=val(string))
        if kind in (10, 13, 16, 17):
            cell = self.rng._sub(*self.rng.box[:2],
                                 *self.rng.box[:2]).p_address(False, False)
            test = {10: f"=LEN(TRIM({cell}))=0", 13: f"=LEN(TRIM({cell}))>0",
                    16: f"=ISERROR({cell})", 17: f"=NOT(ISERROR({cell}))"}
            return self._new(type="expr", v1=test[kind])
        made = {3: self.m_addcolorscale, 4: self.m_adddatabar,
                5: self.m_addtop10, 8: self.m_adduniquevalues,
                12: self.m_addaboveaverage}.get(kind)
        if made is None:
            raise VbaError(1004, "This kind of conditional format is not "
                                 "supported in kSheet")
        return made()

    def m_addcolorscale(self, colorscaletype=3):
        n = 3 if colorscaletype is MISSING else to_long(colorscaletype)
        return self._new(type="scale", colors=["#F8696B", "#63BE7B"]
                         if n == 2 else ["#F8696B", "#FFEB84", "#63BE7B"])

    def m_adddatabar(self):
        return self._new(type="databar", colors=["#638EC6"])

    def m_addtop10(self):
        return self._new(type="top", n=10)

    def m_adduniquevalues(self):
        return self._new(type="unique")

    def m_addaboveaverage(self):
        return self._new(type="above_avg")

    def m_addiconsetcondition(self):
        raise VbaError(1004, "Icon sets are not supported in kSheet")

    def m_delete(self):
        host, sheet = self.rng.host, self.rng.sheet
        rules = list(host.cond_rules(sheet))
        for a in self.rng.areas:
            rules = [p for r in rules for p in _outside(r, a)]
        host.set_cond_rules(sheet, rules)
        return True


def _plain(text):
    """"=5" is the value 5; a formula with cells stays one."""
    from .values import parse_number
    if text.startswith("=") and (parse_number(text[1:]) is not None or
                                 text[1:2] == text[-1:] == '"'):
        return text[1:].strip('"')
    return text


def _outside(rule, a):
    """What is left of *rule* once area *a* is taken out of it."""
    r1, c1, r2, c2 = rule["r1"], rule["c1"], rule["r2"], rule["c2"]
    if r1 > a[2] or r2 < a[0] or c1 > a[3] or c2 < a[1]:
        return [rule]
    out = []
    for box in ((r1, c1, a[0] - 1, c2), (a[2] + 1, c1, r2, c2),
                (max(r1, a[0]), c1, min(r2, a[2]), a[1] - 1),
                (max(r1, a[0]), a[3] + 1, min(r2, a[2]), c2)):
        if box[0] <= box[2] and box[1] <= box[3]:
            new = dict(rule, r1=box[0], c1=box[1], r2=box[2], c2=box[3])
            if rule["type"] == "expr":
                from ..refs import shift_formula
                new["v1"] = shift_formula(rule["v1"], box[0] - r1,
                                          box[1] - c1)
            out.append(new)
    return out


class FormatCondition(VbaObject):
    IGNORED_SETS = frozenset({"stopiftrue", "scopetype", "textoperator",
                              "showvalue", "barfilltype", "direction"})

    def __init__(self, rng, rule):
        self.rng, self.rule = rng, rule

    def change(self, **props):
        host, sheet = self.rng.host, self.rng.sheet
        new = {**self.rule, **props}
        rules = [new if r is self.rule or r == self.rule else r
                 for r in host.cond_rules(sheet)]
        self.rule = new
        host.set_cond_rules(sheet, rules)

    def p_type(self):
        return _TYPES.get(self.rule["type"], 1)

    def p_operator(self):
        return _OPS_BACK.get(self.rule["type"], 3)

    def p_formula1(self):
        v = to_str(self.rule.get("v1", ""))
        return v if v.startswith("=") else "=" + v

    def p_formula2(self):
        v = to_str(self.rule.get("v2", ""))
        return v if v.startswith("=") else "=" + v

    def p_text(self):
        return self.rule.get("v1", "")

    def s_text(self, v):
        self.change(v1=to_str(v))

    def m_modify(self, type, operator=MISSING, formula1=MISSING,
                 formula2=MISSING):
        made = FormatConditions(self.rng).m_add(type, operator, formula1,
                                                formula2)
        keep = {k: v for k, v in self.rule.items() if k in ("fill", "font")}
        self.m_delete()
        made.change(**keep)
        self.rule = made.rule
        return self

    def m_delete(self):
        host, sheet = self.rng.host, self.rng.sheet
        host.set_cond_rules(sheet, [r for r in host.cond_rules(sheet)
                                    if r is not self.rule
                                    and r != self.rule])
        return True

    def _move(self, first):
        host, sheet = self.rng.host, self.rng.sheet
        rest = [r for r in host.cond_rules(sheet) if r != self.rule]
        host.set_cond_rules(sheet, [self.rule] + rest if first
                            else rest + [self.rule])
        return True

    def m_setfirstpriority(self):
        return self._move(True)

    def m_setlastpriority(self):
        return self._move(False)

    def p_priority(self):
        return self.rng.host.cond_rules(self.rng.sheet).index(self.rule) + 1

    def s_priority(self, v):
        self._move(to_long(v) == 1)

    def p_appliesto(self):
        r = self.rule
        return self.rng._sub(r["r1"], r["c1"], r["r2"], r["c2"])

    def p_interior(self):
        return _Look(self, "fill")

    def p_font(self):
        return _Look(self, "font")

    def p_borders(self, index=MISSING):
        from .excel import _Sink
        return _Sink("Borders")

    def p_barcolor(self):
        return _Look(self, "colors")

    def p_stopiftrue(self):
        return True

    # top / bottom, duplicates, averages, scales
    def s_rank(self, v):
        self.change(n=to_long(v))

    def p_rank(self):
        return self.rule.get("n", 10)

    def s_percent(self, v):
        self.change(percent=to_bool(v))

    def s_topbottom(self, v):
        self.change(type="top" if to_long(v) == 1 else "bottom")

    def s_dupeunique(self, v):
        self.change(type="dup" if to_long(v) == 1 else "unique")

    def s_abovebelow(self, v):
        self.change(type="below_avg" if to_long(v) in (1, 3)
                    else "above_avg")

    def p_colorscalecriteria(self, index=MISSING):
        c = _ScaleStops(self)
        return c if index is MISSING else c.m_item(index)

    def p_negativebarformat(self):
        from .excel import _Loose
        return _Loose("NegativeBarFormat")

    p_axiscolor = p_barborder = p_negativebarformat

    def p_minpoint(self):
        from .excel import _Loose
        return _Loose("ConditionValue")

    p_maxpoint = p_minpoint


class _ScaleStops(ItemList):
    def __init__(self, cond):
        self.cond = cond

    def items(self):
        return [_ScaleStop(self.cond, i)
                for i in range(len(self.cond.rule.get("colors") or []))]


class _ScaleStop(VbaObject):
    IGNORED_SETS = frozenset({"type", "value"})

    def __init__(self, cond, i):
        self.cond, self.i = cond, i

    def p_formatcolor(self):
        return _Look(self.cond, "colors", self.i)


class _Look(VbaObject):
    """The Font or Interior of a rule, or one of its colours."""

    IGNORED_SETS = frozenset({
        "bold", "italic", "underline", "strikethrough", "themecolor",
        "tintandshade", "pattern", "patterncolorindex", "fontstyle",
        "patterntintandshade", "patternthemecolor", "patterncolor"})

    def __init__(self, cond, key, i=0):
        self.cond, self.key, self.i = cond, key, i

    def _put(self, hexa):
        if self.key == "colors":
            colors = list(self.cond.rule.get("colors") or [None])
            colors[self.i] = hexa
            self.cond.change(colors=colors)
        else:
            self.cond.change(**{self.key: hexa})

    def _hex(self):
        v = self.cond.rule.get(self.key)
        return v[self.i] if isinstance(v, list) else v

    def p_color(self):
        from .excel_range import hex_to_color
        h = self._hex()
        return hex_to_color(h) if h else EMPTY

    def s_color(self, v):
        from .excel_range import color_to_hex
        self._put(color_to_hex(v))

    def p_colorindex(self):
        from .excel_range import PALETTE
        h = (self._hex() or "").lstrip("#").upper()
        return PALETTE.index(h) + 1 if h in PALETTE else -4142

    def s_colorindex(self, v):
        from .excel_range import PALETTE
        i = to_long(v)
        self._put("#" + PALETTE[i - 1] if 1 <= i <= 56 else None)
