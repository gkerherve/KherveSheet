"""Excel's Conditional Formatting: highlight rules, top/bottom rules,
data bars and colour scales over a range, kept per sheet.

A rule is a plain dict (saved as JSON with the sheet):
    {"r1", "c1", "r2", "c2",            # the range, 0-based, inclusive
     "type": "gt" | "lt" | "between" | "eq" | "text" | "dup" | "unique"
             | "ge" | "le" | "ne" | "notbetween"
             | "expr"                    # v1: a formula, as written for
                                         # the range's first cell
             | "top" | "bottom" | "above_avg" | "below_avg"
             | "scale" | "databar",
     "v1", "v2",                         # values for the comparisons
     "n",                                # count for top / bottom
     "fill", "font",                     # the highlight
     "colors": [...]}                    # scale stops / bar colour
The first rule (newest) that sets a property wins, as in Excel.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
from __future__ import annotations

import copy

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMenu, QMessageBox, QPushButton, QSpinBox, QUndoCommand,
    QVBoxLayout,
)

# Excel's highlight presets: label → (fill, font).
PRESETS = [
    ("Light Red Fill with Dark Red Text", "#FFC7CE", "#9C0006"),
    ("Yellow Fill with Dark Yellow Text", "#FFEB9C", "#9C5700"),
    ("Green Fill with Dark Green Text", "#C6EFCE", "#006100"),
    ("Light Red Fill", "#FFC7CE", None),
    ("Red Text", None, "#9C0006"),
]
SCALES = [
    ("Green - Yellow - Red", ["#63BE7B", "#FFEB84", "#F8696B"]),
    ("Red - Yellow - Green", ["#F8696B", "#FFEB84", "#63BE7B"]),
    ("Green - White - Red", ["#63BE7B", "#FFFFFF", "#F8696B"]),
    ("Red - White - Green", ["#F8696B", "#FFFFFF", "#63BE7B"]),
    ("Blue - White - Red", ["#5A8AC6", "#FFFFFF", "#F8696B"]),
    ("Green - White", ["#FFFFFF", "#63BE7B"]),
    ("White - Red", ["#FFFFFF", "#F8696B"]),
    ("Yellow - Green", ["#FFEF9C", "#63BE7B"]),
]
BARS = [("Blue", "#638EC6"), ("Green", "#63C384"), ("Red", "#FF555A"),
        ("Orange", "#FFB628"), ("Light Blue", "#008AEF"),
        ("Purple", "#D6007B")]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and \
        not isinstance(v, bool) else None


def _parse(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return text


class CondEngine(QObject):
    """Answers the delegate: which look does a cell get?  Statistics a
    rule needs (top-N, averages, duplicates, scale ends) are computed
    once per repaint."""

    def __init__(self, sheet):
        super().__init__(sheet)
        self.sheet = sheet
        self._stats: dict = {}
        sheet.table.viewport().installEventFilter(self)

    @property
    def rules(self) -> list:
        return self.sheet._cond_rules

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Paint:
            self._stats.clear()
        return False

    # ── values ──────────────────────────────────────────────────────
    def _val(self, r, c):
        try:
            v = self.sheet._value(r, c)
        except Exception:
            return None
        from .core.values import Blank
        if v is None or isinstance(v, Blank) or v == "":
            return None
        return v

    def _range_vals(self, rule):
        out = []
        for r in range(rule["r1"], rule["r2"] + 1):
            for c in range(rule["c1"], rule["c2"] + 1):
                out.append(self._val(r, c))
        return out

    def _stat(self, i, rule):
        st = self._stats.get(i)
        if st is not None:
            return st
        vals = self._range_vals(rule)
        nums = sorted(n for n in (_num(v) for v in vals) if n is not None)
        st = {"nums": nums}
        t = rule["type"]
        if t in ("top", "bottom") and nums:
            n = max(1, int(rule.get("n", 10)))
            if rule.get("percent"):
                n = max(1, int(len(nums) * n / 100))
            st["cut"] = nums[-n] if t == "top" else nums[min(n, len(nums)) - 1]
        if t in ("above_avg", "below_avg") and nums:
            st["avg"] = sum(nums) / len(nums)
        if t in ("dup", "unique"):
            counts: dict = {}
            for v in vals:
                if v is not None:
                    k = str(v).lower()
                    counts[k] = counts.get(k, 0) + 1
            st["counts"] = counts
        self._stats[i] = st
        return st

    # ── matching ────────────────────────────────────────────────────
    def _formula(self, rule, formula, r, c):
        """*formula*, written for the rule's first cell, at (r, c)."""
        key = ("f", formula, rule["r1"], rule["c1"], r, c)
        if key not in self._stats:
            from .core.compiler import run_formula
            from .core.refs import shift_formula
            try:
                self._stats[key] = run_formula(self.sheet, shift_formula(
                    formula, r - rule["r1"], c - rule["c1"]))
            except Exception:
                self._stats[key] = None
        return self._stats[key]

    def _with_values(self, rule, r, c):
        """*rule* with its bounds that are formulas worked out."""
        got = {k: self._formula(rule, rule[k], r, c) for k in ("v1", "v2")
               if isinstance(rule.get(k), str) and rule[k].startswith("=")}
        return {**rule, **got} if got else rule

    def _matches(self, i, rule, r, c) -> bool:
        v = self._val(r, c)
        t = rule["type"]
        if t == "expr":
            ok = self._formula(rule, rule["v1"], r, c)
            return bool(ok) if isinstance(ok, (bool, int, float)) else \
                str(ok).upper() == "TRUE"
        if t in ("gt", "lt", "ge", "le", "eq", "ne", "between",
                 "notbetween"):
            rule = self._with_values(rule, r, c)
        if t == "ne":
            return v is not None and not self._matches(
                i, {**rule, "type": "eq"}, r, c)
        n = _num(v)
        if t == "dup" or t == "unique":
            if v is None:
                return False
            k = self._stat(i, rule)["counts"].get(str(v).lower(), 0)
            return k > 1 if t == "dup" else k == 1
        if t == "text":
            return v is not None and str(rule.get("v1", "")).lower() in \
                str(v).lower()
        if t == "eq":
            want = _parse(rule.get("v1"))
            if isinstance(want, float):
                return n is not None and n == want
            return v is not None and str(v).lower() == str(want).lower()
        if n is None:
            return False
        if t == "gt":
            return n > float(rule["v1"])
        if t == "lt":
            return n < float(rule["v1"])
        if t == "ge":
            return n >= float(rule["v1"])
        if t == "le":
            return n <= float(rule["v1"])
        if t in ("between", "notbetween"):
            lo, hi = sorted((float(rule["v1"]), float(rule["v2"])))
            return (lo <= n <= hi) == (t == "between")
        st = self._stat(i, rule)
        if t == "top":
            return "cut" in st and n >= st["cut"]
        if t == "bottom":
            return "cut" in st and n <= st["cut"]
        if t == "above_avg":
            return "avg" in st and n > st["avg"]
        if t == "below_avg":
            return "avg" in st and n < st["avg"]
        return False

    @staticmethod
    def _inside(rule, r, c) -> bool:
        return rule["r1"] <= r <= rule["r2"] and rule["c1"] <= c <= rule["c2"]

    def look(self, r, c):
        """{"fill", "font"} for the cell, or None."""
        rules = self.rules
        if not rules:
            return None
        out: dict = {}
        for i, rule in enumerate(rules):
            if not self._inside(rule, r, c):
                continue
            t = rule["type"]
            try:
                if t == "scale":
                    if "fill" not in out:
                        col = self._scale(i, rule, r, c)
                        if col:
                            out["fill"] = col
                    continue
                if t == "databar":
                    continue
                if self._matches(i, rule, r, c):
                    if rule.get("fill") and "fill" not in out:
                        out["fill"] = rule["fill"]
                    if rule.get("font") and "font" not in out:
                        out["font"] = rule["font"]
            except (TypeError, ValueError, KeyError):
                continue
        return out or None

    def _scale(self, i, rule, r, c):
        n = _num(self._val(r, c))
        nums = self._stat(i, rule)["nums"]
        if n is None or not nums:
            return None
        lo, hi = nums[0], nums[-1]
        stops = [QColor(x) for x in rule["colors"]]
        f = 0.5 if hi == lo else (n - lo) / (hi - lo)
        if len(stops) == 3:
            mid = nums[len(nums) // 2] if len(nums) % 2 else \
                (nums[len(nums) // 2 - 1] + nums[len(nums) // 2]) / 2
            if n <= mid:
                a, b = stops[0], stops[1]
                f = 0.0 if mid == lo else (n - lo) / (mid - lo)
            else:
                a, b = stops[1], stops[2]
                f = 1.0 if hi == mid else (n - mid) / (hi - mid)
        else:
            a, b = stops[0], stops[-1]
        f = min(1.0, max(0.0, f))
        mix = QColor(int(a.red() + (b.red() - a.red()) * f),
                     int(a.green() + (b.green() - a.green()) * f),
                     int(a.blue() + (b.blue() - a.blue()) * f))
        return mix.name()

    def bar(self, r, c):
        """(fraction 0..1, colour) for a data bar, or None."""
        for i, rule in enumerate(self.rules):
            if rule["type"] != "databar" or not self._inside(rule, r, c):
                continue
            n = _num(self._val(r, c))
            nums = self._stat(i, rule)["nums"]
            if n is None or not nums:
                return None
            lo = min(0.0, nums[0])
            hi = nums[-1]
            if hi == lo:
                return 1.0, rule["colors"][0]
            return max(0.0, (n - lo) / (hi - lo)), rule["colors"][0]
        return None


class CondRulesCmd(QUndoCommand):
    def __init__(self, sheet, old, new, label):
        super().__init__(label)
        self.sheet, self.old, self.new = sheet, old, new

    def _set(self, rules):
        self.sheet._cond_rules[:] = copy.deepcopy(rules)
        self.sheet.table.viewport().update()

    def undo(self):
        self._set(self.old)

    def redo(self):
        self._set(self.new)


def _push(w, sheet, new, label):
    old = copy.deepcopy(sheet._cond_rules)
    cmd = CondRulesCmd(sheet, old, new, label)
    if w._undo_stack is not None:
        w._undo_stack.push(cmd)
    else:
        cmd.redo()


def _selection(w):
    s = w._active_sheet()
    if s is None:
        return None, None
    sel = s.table.selectedRanges()
    if sel:
        g = sel[0]
        return s, (g.topRow(), g.leftColumn(), g.bottomRow(),
                   g.rightColumn())
    r, c = s.table.currentRow(), s.table.currentColumn()
    return s, (r, c, r, c)


def add_rule(w, rule: dict, label="Conditional Formatting") -> None:
    s, rng = _selection(w)
    if s is None or rng[0] < 0:
        return
    rule = dict(rule)
    rule.update(r1=rng[0], c1=rng[1], r2=rng[2], c2=rng[3])
    # Newest rule first: it takes priority, as in Excel.
    _push(w, s, [rule] + copy.deepcopy(s._cond_rules), label)


# ── dialogs ─────────────────────────────────────────────────────────

class _RuleDialog(QDialog):
    """Excel's small rule dialog: 'Format cells that are GREATER THAN:
    [value] with [Light Red Fill with Dark Red Text]'."""

    def __init__(self, parent, title, prompt, fields=1, number=False,
                 default=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        v = QVBoxLayout(self)
        v.addWidget(QLabel(prompt))
        row = QHBoxLayout()
        self.e1 = self.e2 = self.spin = None
        if number:
            self.spin = QSpinBox()
            self.spin.setRange(1, 1000)
            self.spin.setValue(10)
            row.addWidget(self.spin)
        else:
            self.e1 = QLineEdit(str(default))
            row.addWidget(self.e1)
            if fields == 2:
                row.addWidget(QLabel("and"))
                self.e2 = QLineEdit()
                row.addWidget(self.e2)
        row.addWidget(QLabel("with"))
        self.style = QComboBox()
        for name, _f, _t in PRESETS:
            self.style.addItem(name)
        row.addWidget(self.style)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def look(self) -> dict:
        _n, fill, font = PRESETS[self.style.currentIndex()]
        return {"fill": fill, "font": font}


def _first_number(w):
    """Excel pre-fills the dialog with the selection's average."""
    s, rng = _selection(w)
    if s is None:
        return ""
    nums = []
    for r in range(rng[0], rng[2] + 1):
        for c in range(rng[1], rng[3] + 1):
            n = _num(s._value(r, c))
            if n is not None:
                nums.append(n)
    if not nums:
        return ""
    avg = sum(nums) / len(nums)
    return f"{avg:g}"


def _ask(w, kind: str) -> None:
    titles = {
        "gt": ("Greater Than", "Format cells that are GREATER THAN:"),
        "lt": ("Less Than", "Format cells that are LESS THAN:"),
        "between": ("Between", "Format cells that are BETWEEN:"),
        "eq": ("Equal To", "Format cells that are EQUAL TO:"),
        "text": ("Text That Contains",
                 "Format cells that contain the text:"),
        "top": ("Top 10 Items", "Format cells that rank in the TOP:"),
        "bottom": ("Bottom 10 Items",
                   "Format cells that rank in the BOTTOM:"),
    }
    title, prompt = titles[kind]
    numeric = kind in ("gt", "lt", "between", "eq")
    dlg = _RuleDialog(w, title, prompt,
                      fields=2 if kind == "between" else 1,
                      number=kind in ("top", "bottom"),
                      default=_first_number(w) if numeric else "")
    if dlg.exec_() != QDialog.Accepted:
        return
    rule = {"type": kind, **dlg.look()}
    if dlg.spin is not None:
        rule["n"] = dlg.spin.value()
    else:
        rule["v1"] = dlg.e1.text().strip()
        if dlg.e2 is not None:
            rule["v2"] = dlg.e2.text().strip()
        if kind in ("gt", "lt", "between"):
            try:
                float(rule["v1"])
                float(rule.get("v2", 0))
            except ValueError:
                QMessageBox.warning(w, title, "Enter a number.")
                return
    add_rule(w, rule)


def _ask_dup(w) -> None:
    dlg = QDialog(w)
    dlg.setWindowTitle("Duplicate Values")
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel("Format cells that contain:"))
    row = QHBoxLayout()
    which = QComboBox()
    which.addItems(["Duplicate", "Unique"])
    row.addWidget(which)
    row.addWidget(QLabel("values with"))
    style = QComboBox()
    style.addItems([p[0] for p in PRESETS])
    row.addWidget(style)
    v.addLayout(row)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    if dlg.exec_() == QDialog.Accepted:
        _n, fill, font = PRESETS[style.currentIndex()]
        add_rule(w, {"type": "dup" if which.currentIndex() == 0
                     else "unique", "fill": fill, "font": font})


def _describe(rule) -> str:
    from .sheet import col_index_to_letter as L
    rng = (f"{L(rule['c1'])}{rule['r1'] + 1}:"
           f"{L(rule['c2'])}{rule['r2'] + 1}")
    t = rule["type"]
    what = {
        "gt": f"Cell Value > {rule.get('v1')}",
        "lt": f"Cell Value < {rule.get('v1')}",
        "between": f"Cell Value between {rule.get('v1')} and "
                   f"{rule.get('v2')}",
        "eq": f"Cell Value = {rule.get('v1')}",
        "ne": f"Cell Value <> {rule.get('v1')}",
        "ge": f"Cell Value >= {rule.get('v1')}",
        "le": f"Cell Value <= {rule.get('v1')}",
        "notbetween": f"Cell Value not between {rule.get('v1')} and "
                      f"{rule.get('v2')}",
        "expr": f"Formula: {rule.get('v1')}",
        "text": f"Cell Value contains \"{rule.get('v1')}\"",
        "dup": "Duplicate Values", "unique": "Unique Values",
        "top": f"Top {rule.get('n')}", "bottom": f"Bottom {rule.get('n')}",
        "above_avg": "Above Average", "below_avg": "Below Average",
        "scale": "Graded Color Scale", "databar": "Data Bar",
    }.get(t, t)
    return f"{what}    —    {rng}"


def manage_rules(w) -> None:
    s = w._active_sheet()
    if s is None:
        return
    dlg = QDialog(w)
    dlg.setWindowTitle("Conditional Formatting Rules Manager")
    dlg.resize(520, 300)
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel("Rules for this sheet (top rule applies first):"))
    lst = QListWidget()
    rules = copy.deepcopy(s._cond_rules)

    def refill():
        lst.clear()
        for r in rules:
            lst.addItem(_describe(r))
    refill()
    v.addWidget(lst)
    row = QHBoxLayout()
    for label, fn in (
            ("Delete Rule", lambda: rules.pop(lst.currentRow())
             if lst.currentRow() >= 0 else None),
            ("Move Up", lambda: _move(rules, lst.currentRow(), -1)),
            ("Move Down", lambda: _move(rules, lst.currentRow(), +1))):
        b = QPushButton(label)
        b.clicked.connect(lambda _=False, fn=fn: (fn(), refill()))
        row.addWidget(b)
    row.addStretch(1)
    v.addLayout(row)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    if dlg.exec_() == QDialog.Accepted and rules != s._cond_rules:
        _push(w, s, rules, "Manage Rules")


def _move(rules, i, step):
    j = i + step
    if 0 <= i < len(rules) and 0 <= j < len(rules):
        rules[i], rules[j] = rules[j], rules[i]


def clear_rules(w, whole_sheet: bool) -> None:
    s, rng = _selection(w)
    if s is None:
        return
    if whole_sheet:
        new = []
    else:
        r1, c1, r2, c2 = rng
        new = [r for r in s._cond_rules
               if r["r2"] < r1 or r["r1"] > r2 or r["c2"] < c1
               or r["c1"] > c2]
    _push(w, s, new, "Clear Rules")


def _swatch(colors, bar=False):
    from PyQt5.QtGui import QIcon, QPainter, QPixmap
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    if bar:
        p.fillRect(1, 3, 12, 4, QColor(colors[0]))
        p.fillRect(1, 9, 7, 4, QColor(colors[0]))
    else:
        h = 16 // len(colors)
        for i, col in enumerate(colors):
            p.fillRect(0, i * h, 16, h + 1, QColor(col))
    p.end()
    return QIcon(pm)


def build_menu(w) -> QMenu:
    """Home ▸ Conditional Formatting ▾, laid out like Excel's."""
    m = QMenu(w)
    hl = m.addMenu("Highlight Cells Rules")
    for label, kind in (("Greater Than…", "gt"), ("Less Than…", "lt"),
                        ("Between…", "between"), ("Equal To…", "eq"),
                        ("Text that Contains…", "text")):
        hl.addAction(label, lambda k=kind: _ask(w, k))
    hl.addAction("Duplicate Values…", lambda: _ask_dup(w))
    tb = m.addMenu("Top/Bottom Rules")
    tb.addAction("Top 10 Items…", lambda: _ask(w, "top"))
    tb.addAction("Top 10%", lambda: add_rule(w, {
        "type": "top", "n": 10, "percent": True,
        "fill": PRESETS[0][1], "font": PRESETS[0][2]}))
    tb.addAction("Bottom 10 Items…", lambda: _ask(w, "bottom"))
    tb.addAction("Bottom 10%", lambda: add_rule(w, {
        "type": "bottom", "n": 10, "percent": True,
        "fill": PRESETS[0][1], "font": PRESETS[0][2]}))
    tb.addSeparator()
    tb.addAction("Above Average", lambda: add_rule(w, {
        "type": "above_avg", "fill": PRESETS[0][1], "font": PRESETS[0][2]}))
    tb.addAction("Below Average", lambda: add_rule(w, {
        "type": "below_avg", "fill": PRESETS[0][1], "font": PRESETS[0][2]}))
    db = m.addMenu("Data Bars")
    for name, col in BARS:
        db.addAction(_swatch([col], bar=True), name,
                     lambda c=col: add_rule(w, {"type": "databar",
                                                "colors": [c]}))
    cs = m.addMenu("Color Scales")
    for name, cols in SCALES:
        cs.addAction(_swatch(cols), name,
                     lambda c=cols: add_rule(w, {"type": "scale",
                                                 "colors": list(c)}))
    m.addSeparator()
    cl = m.addMenu("Clear Rules")
    cl.addAction("Clear Rules from Selected Cells",
                 lambda: clear_rules(w, False))
    cl.addAction("Clear Rules from Entire Sheet",
                 lambda: clear_rules(w, True))
    m.addAction("Manage Rules…", lambda: manage_rules(w))
    return m


def attach(sheet) -> None:
    """Give a sheet its rule list and the delegate its engine."""
    if not hasattr(sheet, "_cond_rules"):
        sheet._cond_rules = []
    sheet._fmt_delegate.cond_engine = CondEngine(sheet)
