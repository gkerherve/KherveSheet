"""fit_example_kit — one layout and one =PY fit program shared by every
example in ``examples/python/Curve Fitting/``.

Each example is a :class:`FitSpec`: the data, the parameter table, the
line shapes, the background and a few lines of example-specific code.
:func:`build` lays them out the same way every time:

- columns A/B: the data (x, y);
- D:E  settings (data ranges, fit window, background, extra inputs);
- G:J  results written by the fit (R², reduced chi², derived values);
- D:J  the parameter table (Value / ± / Min / Max / Vary / Expr) and,
  under it, a visible "How this fit works" block;
- K3   the =PY cell; its single plot sits to its right, beside the data,
  and the governing equations sit under the plot.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from ksheet_author import Workbook, PALETTE  # noqa: E402

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "python", "Curve Fitting")

#: Line shapes a spec can ask for, as they appear in the =PY cell.
SHAPES = {
    "gl": '''def gl(x, h, E, F, m):
    """GL(m) Gaussian-Lorentzian sum: height h, centre E, FWHM F,
    Lorentzian fraction m (0 = pure Gaussian, 1 = pure Lorentzian)."""
    u = (x - E) / F
    return h * ((1 - m) * np.exp(-4 * np.log(2) * u**2) + m / (1 + 4 * u**2))
''',
    "ds": '''def ds(x, h, E, g, a, w):
    """Doniach-Sunjic metallic line, convolved with a Gaussian of FWHM w
    (instrument): h = height before broadening, position E, Lorentzian
    half width g,
    asymmetry a (0 = symmetric). Tail towards higher BE."""
    d = np.min(np.abs(np.diff(x)))          # the data's own step
    xx = x.min() + d * np.arange(-int(4 / d), int((x.max() - x.min() + 4) / d) + 1)
    t = np.arctan((E - xx) / g)
    f = np.cos(np.pi * a / 2 + (1 - a) * t) / (g*g + (xx - E)**2) ** ((1 - a) / 2)
    u = d * np.arange(-int(3 / d), int(3 / d) + 1)   # fixed +/-3 eV kernel
    k = np.exp(-4 * np.log(2) * (u / w) ** 2)
    f = np.convolve(f, k / k.sum(), "same")
    return h * np.interp(x, xx, f) * g ** (1 - a) / np.cos(np.pi * a / 2)
''',
    "voigt": '''from scipy.special import voigt_profile
def voigt(x, A, E, s, g):
    """Voigt: AREA A, centre E, Gaussian sigma s, Lorentzian HWHM g."""
    return A * voigt_profile(x - E, s, g)
''',
    "lor": '''def lor(x, h, x0, G):
    """Lorentzian: height h, centre x0, FWHM G."""
    return h / (1 + 4 * ((x - x0) / G) ** 2)
''',
    "gau": '''def gau(x, h, x0, F):
    """Gaussian: height h, centre x0, FWHM F."""
    return h * np.exp(-4 * np.log(2) * ((x - x0) / F) ** 2)
''',
}

SHIRLEY = '''def background(p):
    """Active Shirley background: at energy E it rises in proportion to
    the fitted peak area at LOWER binding energy. Its two end levels,
    bg_lo and bg_hi, are fitted with the peaks."""
    q = p.valuesdict()
    c = cumulative_trapezoid(sum(parts(p, x).values()), x, initial=0)
    return q["bg_lo"] + (q["bg_hi"] - q["bg_lo"]) * c / c[-1]
'''

TEMPLATE = r'''# __TITLE__ -- fitted with lmfit.
# Everything you can change lives in the cells: the fit window (E6:E7),
# and the parameter table below row 12 (Value / Min / Max / Vary / Expr).
# Press Ctrl+Enter on this cell to fit again; the fitted values, their
# 1-sigma uncertainties and the results block are written back.
import numpy as np, matplotlib.pyplot as plt, lmfit
from scipy.integrate import cumulative_trapezoid

# -- 1. the data inside the fit window ---------------------------------
xa = np.array(ks(str(ks("E4"))), float)
ya = np.array(ks(str(ks("E5"))), float)
ok = np.isfinite(xa) & np.isfinite(ya)
xa, ya = xa[ok], ya[ok]
o = np.argsort(xa); xa, ya = xa[o], ya[o]
lo, hi = sorted((float(ks("E6")), float(ks("E7"))))
win = (xa >= lo) & (xa <= hi)
x, y = xa[win], ya[win]
__EXTRA__
# -- 2. the parameter table -> lmfit.Parameters ------------------------
cols = [ks("%s13:%s52" % (c, c)) for c in "DEFGHIJ"]
def cell(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return None
    return None if str(v).strip() == "" else v
P, names = lmfit.Parameters(), []
for nm, v, _, mn, mx, vy, ex in zip(*cols):
    if cell(nm) is None:
        break                      # the table ends at the first blank row
    kw = {"value": float(v), "vary": cell(vy) is None or bool(float(vy))}
    if cell(mn) is not None: kw["min"] = float(mn)
    if cell(mx) is not None: kw["max"] = float(mx)
    if cell(ex) is not None: kw["expr"] = str(ex)   # linked to others
    P.add(str(nm).strip(), **kw); names.append(str(nm).strip())

# -- 3. line shapes and the model --------------------------------------
__SHAPES__
def parts(p, x):
    """Every component on its own, background excluded."""
    p = p.valuesdict()
__PARTS__

# -- 4. background ------------------------------------------------------
__BACKGROUND__

# -- 5. fit (least squares) ---------------------------------------------
def model(p):
    return sum(parts(p, x).values()) + background(p)
out = lmfit.minimize(lambda p: (model(p) - y) / __SIGMA__, P)
P = out.params
fit, bg = model(P), background(P)
res = y - fit
r2 = 1 - np.sum(res**2) / np.sum((y - y.mean())**2)

# -- 6. write the results back into the sheet ---------------------------
def pm(name, nd=3, unit=""):
    """'value +/- 1-sigma' for a fitted parameter."""
    q = P[name]
    e = "" if q.stderr is None else " ± %.*f" % (nd, q.stderr)
    return "%.*f%s%s" % (nd, q.value, e, unit)
def err(q):
    if q.expr: return "linked"
    if not q.vary: return "fixed"
    return "n/a" if q.stderr is None else "± %.2g" % q.stderr
ks_set("E13", [float("%.6g" % P[n].value) for n in names])
ks_set("F13", [err(P[n]) for n in names])
comp = parts(P, x)
area = {k: abs(np.trapezoid(v, x)) for k, v in comp.items()}
results = [("R²", "%.5f" % r2), ("Reduced χ²", "%.3g" % out.redchi)]
__DERIVED__
ks_set("G4", [k for k, _ in results][:6])
ks_set("I4", [v for _, v in results][:6])

# -- 7. one plot: residuals on top, data + components + envelope below --
plt.rcParams.update({"font.size": 12, "axes.titlesize": 11.5})
fig, (axr, ax) = plt.subplots(2, 1, figsize=(5.8, 4.7), sharex=True,
    gridspec_kw={"height_ratios": [1, 4], "hspace": 0.06})
colors = ["#2563eb", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#0891b2"]
ax.plot(xa, ya, "o", ms=2.4, color="#334155", alpha=0.75, label="data")
if __SHOW_BG__:
    ax.plot(x, bg, "--", lw=1, color="#64748b", label="__BG_NAME__")
for (k, v), c in zip(comp.items(), colors):
    ax.fill_between(x, bg, bg + v, color=c, alpha=0.28, lw=0)
    ax.plot(x, bg + v, lw=1, color=c, label=k)
ax.plot(x, fit, lw=1.6, color="#be123c", label="envelope")
axr.plot(x, res, lw=0.8, color="#64748b")
axr.axhline(0, color="#be123c", lw=0.8)
axr.set_ylabel("resid.")
axr.set_title("__PLOT_TITLE__   (R² = %.4f)" % r2)
ax.set_xlabel("__XLABEL__"); ax.set_ylabel("__YLABEL__")
if __LOGY__:
    ax.set_yscale("log")
if __REVERSED__:
    ax.set_xlim(hi, lo)       # XPS convention: binding energy decreasing
else:
    ax.set_xlim(lo, hi)
ax.legend(fontsize=10.5, frameon=False, loc="__LEGEND__")
fig.subplots_adjust(left=0.15, right=0.97, top=0.92, bottom=0.12)
fig'''


@dataclass
class FitSpec:
    file: str                      # file name without .ksheet
    title: str
    subtitle: str
    x: np.ndarray
    y: np.ndarray
    xhead: str                     # column A header
    yhead: str                     # column B header
    window: Tuple[float, float]
    params: List[tuple]            # (name, value, min, max, vary, expr)
    shapes: Sequence[str]
    parts: str                     # body of parts(): returns a dict
    background: str                # "shirley" or an expression of p
    bg_name: str
    derived: str                   # code appending to ``results``
    explain: List[str]             # one line per row
    equations: List[str]
    plot_title: str
    xlabel: str
    ylabel: str
    reversed_x: bool = False
    logy: bool = False
    legend: str = "upper right"
    sigma: str = "np.sqrt(np.maximum(y, 1.0))"   # Poisson counting
    extra_inputs: List[tuple] = field(default_factory=list)  # (label, v, var)
    theme: str = ""


def _background_code(spec: FitSpec) -> str:
    if spec.background == "shirley":
        return SHIRLEY.rstrip()
    return ("def background(p):\n    p = p.valuesdict()\n"
            "    return (%s) + 0 * x" % spec.background)


def program(spec: FitSpec) -> str:
    extra = ""
    for i, (label, _v, var) in enumerate(spec.extra_inputs):
        extra += '%s = float(ks("E%d"))   # %s\n' % (var, 9 + i, label)
    parts = "\n".join("    " + ln for ln in spec.parts.strip().splitlines())
    rep = {
        "__TITLE__": spec.title,
        "__EXTRA__": extra,
        "__SHAPES__": "".join(SHAPES[s] for s in spec.shapes).rstrip(),
        "__PARTS__": parts,
        "__BACKGROUND__": _background_code(spec),
        "__DERIVED__": spec.derived.strip(),
        "__SIGMA__": spec.sigma,
        "__SHOW_BG__": "True",
        "__BG_NAME__": spec.bg_name,
        "__PLOT_TITLE__": spec.plot_title,
        "__XLABEL__": spec.xlabel,
        "__YLABEL__": spec.ylabel,
        "__LOGY__": str(spec.logy),
        "__REVERSED__": str(spec.reversed_x),
        "__LEGEND__": spec.legend,
    }
    code = TEMPLATE
    for k, v in rep.items():
        code = code.replace(k, v)
    return code


# Column widths (px) — kept narrow enough that the plot starts near x=900.
WIDTHS = {0: 78, 1: 82, 2: 18, 3: 118, 4: 96, 5: 84, 6: 70, 7: 70,
          8: 66, 9: 150, 10: 30}


def prepare(spec: FitSpec) -> FitSpec:
    """Add the Shirley end levels (bg_lo, bg_hi) to the table."""
    if spec.background == "shirley" and \
            not any(p[0] == "bg_lo" for p in spec.params):
        w = (spec.x >= min(spec.window)) & (spec.x <= max(spec.window))
        xs, ys = spec.x[w], spec.y[w]
        lo = float(np.median(ys[np.argsort(xs)][:5]))
        hi = float(np.median(ys[np.argsort(xs)][-5:]))
        spec.params = list(spec.params) + [
            ("bg_lo", round(lo), "", "", 1, ""),
            ("bg_hi", round(hi), "", "", 1, "")]
    return spec


def build(spec: FitSpec) -> str:
    prepare(spec)
    n = spec.x.size
    first = 3                                   # data start (row index)
    wb = Workbook(min_rows=max(80, n + first + 5), min_cols=12,
                  **({"theme": spec.theme} if spec.theme else {}))
    s = wb.add_sheet("Fit")
    s.title_block(spec.title, spec.subtitle, span=10)

    # ── Data (A/B) ──────────────────────────────────────────────────
    s.table(first - 1, 0, headers=[spec.xhead, spec.yhead],
            rows=[[float("%.6g" % a), float("%.6g" % b)]
                  for a, b in zip(spec.x, spec.y)], banded=True)
    xr = "A%d:A%d" % (first + 1, first + n)
    yr = "B%d:B%d" % (first + 1, first + n)

    # ── Settings (D:E) ──────────────────────────────────────────────
    s.set(2, 3, "Settings")
    s.fmt(2, 3, bold=True, bg=PALETTE["header"],
          font_color=PALETTE["header_text"])
    s.merge(2, 3, 1, 2)
    rows = [("X data", xr), ("Y data", yr), ("Fit from", spec.window[0]),
            ("Fit to", spec.window[1]), ("Background", spec.bg_name)]
    rows += [(lab, v) for lab, v, _ in spec.extra_inputs]
    for i, (lab, v) in enumerate(rows):
        r = 3 + i
        s.set(r, 3, lab)
        s.set(r, 4, v)
        s.fmt(r, 3, bold=True)
        editable = lab != "Background"
        s.fmt(r, 4, align="center",
              bg=PALETTE["warn"] if editable else None)
    s.box(2, 3, 2 + len(rows), 4, color=PALETTE["header"])

    # ── Results (G:J), filled in by the =PY cell ───────────────────
    s.set(2, 6, "Results (written by the fit)")
    s.fmt(2, 6, bold=True, bg=PALETTE["header"],
          font_color=PALETTE["header_text"])
    s.merge(2, 6, 1, 4)
    for i in range(6):
        r = 3 + i
        s.merge(r, 6, 1, 2)
        s.merge(r, 8, 1, 2)
        s.set(r, 6, "")
        s.fmt(r, 6, bold=True)
        s.fmt(r, 8, bg=PALETTE["good"], align="center")
    s.box(2, 6, 8, 9, color=PALETTE["header"])

    # ── Parameter table (D:J), row 12 → Excel row 13 ───────────────
    head = ["Parameter", "Value", "± 1σ", "Min", "Max", "Vary",
            "Expr (link)"]
    hr = 11
    for j, h in enumerate(head):
        s.set(hr, 3 + j, h)
        s.fmt(hr, 3 + j, bold=True, bg=PALETTE["header"],
              font_color=PALETTE["header_text"], align="center")
    for i, (nm, v, mn, mx, vy, ex) in enumerate(spec.params):
        r = hr + 1 + i
        for j, val in enumerate((nm, v, "", mn, mx, vy, ex)):
            s.set(r, 3 + j, val)
        s.fmt(r, 3, bold=True)
        s.fmt(r, 4, bg=PALETTE["warn"], align="center")
        for c in (5, 6, 7, 8):
            s.fmt(r, c, align="center")
        s.fmt(r, 9, italic=True, font_color="#047857")
    last = hr + len(spec.params)
    s.box(hr, 3, last, 9, color=PALETTE["header"])

    # ── Explanation block, visible, under the table ────────────────
    r = last + 2
    for line in spec.explain:
        is_head = line.startswith("## ")
        text = line[3:] if is_head else line
        s.set(r, 3, text)
        s.merge(r, 3, 1, 7)
        if is_head:
            s.fmt(r, 3, bold=True, font_color=PALETTE["accent"])
        else:
            s.fmt(r, 3, font_color="#1f2937")
        r += 1

    # ── The fit program and its one plot ──────────────────────────
    s.formula(2, 10, "=PY\n" + program(spec))

    for c, w in WIDTHS.items():
        s.col_width(c, w)

    # Equations under the plot (plot ≈ 440 × 350 px at the =PY row).
    x0 = 46 + sum(WIDTHS.values()) + 8
    y = 470
    from ksheet_theme import eq_size
    for eq in spec.equations:
        s.equation(eq, at=(x0, y), fontsize=13, bg_color="#ffffff",
                   border_color="#cbd5e1")
        y += eq_size(s._equations[-1])[1] + 14

    out = os.path.join(OUT_DIR, spec.file + ".ksheet")
    wb.save(out)
    return out
