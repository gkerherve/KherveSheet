"""Build every example in ``examples/python/Curve Fitting/``.

Seven fits, each with a different peak model, all laid out by
``fit_example_kit``: data on the left, settings / results / parameter
table and a visible explanation in the middle, one =PY plot on the
right with the governing equations under it.

- XPS Peak Fitting (Sr 3d)   — measured SrTiO3 data, pseudo-Voigt doublet
- XPS C 1s (Doniach-Sunjic)  — asymmetric graphitic peak + GL(30) peaks
- XPS Ti 2p Doublet          — Ti4+/Ti3+ doublets, broader 2p1/2
- XPS Au 4f (Voigt)          — true Voigt line shape, 4:3 doublet
- Raman D and G Bands        — Lorentzians on a linear background
- XRD Peak (Scherrer)        — Gaussian on a linear background
- Fluorescence Decay         — two exponentials + constant offset

Run:  python examples/build_py_curve_fitting.py

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import os
import sys

import numpy as np
from scipy.special import voigt_profile

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from fit_example_kit import FitSpec, build  # noqa: E402

# Measured Sr 3d of SrTiO3 (Al Kα), 142.08 → 126.08 eV in 0.1 eV steps.
SR3D_COUNTS = [int(v) for v in """
26050,26438,26697,25943,26566,26090,26785,26358,26256,26519,25949,26945,
26444,26730,27046,26274,25722,26200,27176,26142,26420,27294,26191,26445,
26394,26023,27070,26162,26300,26179,25952,25823,25796,25707,25866,26151,
25610,25614,25482,25821,25338,25660,25130,25321,24984,25008,24993,25039,
24709,24697,24664,24656,24583,24277,24806,25239,24656,24484,25108,24956,
25106,25926,25834,26328,26761,27056,27949,28718,30718,32780,36550,41320,
47369,55544,63392,73674,83519,91302,93863,94868,89489,81656,72861,65228,
57825,52705,49512,49320,52710,56504,66220,76751,90715,101895,115799,122420,
123907,121510,112006,97704,82859,70850,58847,48223,41212,37102,33793,30693,
29300,27704,26611,25782,25659,25333,25108,25139,24245,24024,24198,23613,
23704,23684,23701,23667,23151,23720,23699,23573,23070,23262,23680,23738,
22921,23216,23106,23220,24094,22380,23673,22678,22926,23234,23210,22959,
23205,22759,23219,23386,23185,22687,22924,22643,22648,23051,22934,23252,
22360,23048,22819,22415,23032""".replace("\n", "").split(",")]


# ── synthetic line shapes (the same maths as in the =PY cells) ───────

def gl(x, h, E, F, m):
    u = (x - E) / F
    return h * ((1 - m) * np.exp(-4 * np.log(2) * u**2) + m / (1 + 4 * u**2))


def ds(x, h, E, g, a, w):
    d = np.min(np.abs(np.diff(x)))          # the data's own step
    xx = x.min() + d * np.arange(-int(4 / d), int((x.max() - x.min() + 4) / d) + 1)
    t = np.arctan((E - xx) / g)
    f = np.cos(np.pi * a / 2 + (1 - a) * t) / (g*g + (xx - E)**2) ** ((1 - a) / 2)
    u = d * np.arange(-int(3 / d), int(3 / d) + 1)   # fixed +/-3 eV kernel
    k = np.exp(-4 * np.log(2) * (u / w) ** 2)
    f = np.convolve(f, k / k.sum(), "same")
    return h * np.interp(x, xx, f) * g ** (1 - a) / np.cos(np.pi * a / 2)


def with_shirley(x, signal, base, step):
    """Add a Shirley-shaped step (x ascending = binding energy)."""
    cum = np.cumsum(signal)
    return base + step * cum / cum[-1] + signal


def poisson(rng, y):
    return rng.poisson(np.maximum(y, 0)).astype(float)


# ── 1. Sr 3d (measured) ──────────────────────────────────────────────

def sr3d():
    x = np.round(142.08 - 0.1 * np.arange(len(SR3D_COUNTS)), 2)
    return FitSpec(
        file="XPS Peak Fitting (Sr 3d)",
        title="XPS Peak Fitting — Sr 3d of SrTiO₃",
        subtitle="Spin-orbit doublet · pseudo-Voigt GL(m) peaks · "
                 "Shirley background · measured data",
        x=x, y=np.array(SR3D_COUNTS, float),
        xhead="BE (eV)", yhead="Counts", window=(128.0, 138.5),
        params=[
            ("d52_h", 100000, 0, "", 1, ""),
            ("d52_E", 132.5, 131, 134.5, 1, ""),
            ("fwhm", 1.0, 0.3, 3, 1, ""),
            ("m", 0.3, 0, 1, 1, ""),
            ("split", 1.74, 1.5, 2.0, 0, ""),
            ("ratio", 0.667, 0.4, 1, 0, ""),
            ("d32_h", 66700, "", "", 0, "d52_h*ratio"),
            ("d32_E", 134.24, "", "", 0, "d52_E+split"),
        ],
        shapes=["gl"],
        parts='''return {
    "Sr 3d5/2": gl(x, p["d52_h"], p["d52_E"], p["fwhm"], p["m"]),
    "Sr 3d3/2": gl(x, p["d32_h"], p["d32_E"], p["fwhm"], p["m"]),
}''',
        background="shirley", bg_name="Shirley",
        derived='''results += [("Sr 3d5/2 BE", pm("d52_E", 3, " eV")),
            ("FWHM (both)", pm("fwhm", 2, " eV")),
            ("Area 3d3/2 : 3d5/2", "%.3f" % (area["Sr 3d3/2"] / area["Sr 3d5/2"])),
            ("Lorentzian fraction m", pm("m", 2))]''',
        explain=[
            "## How this fit works",
            "Sr 3d is a spin-orbit doublet: Sr 3d5/2 and Sr 3d3/2, two peaks "
            "of the same chemical state.",
            "Each is a pseudo-Voigt GL(m): a Gaussian and a Lorentzian of the "
            "same FWHM, mixed by m.",
            "Physics fixes the doublet: 3d3/2 sits 1.74 eV above 3d5/2 and "
            "holds 2/3 of its area (3:2).",
            "So only 4 numbers are fitted: 3d5/2 height and BE, one shared "
            "FWHM and the mix m.",
            "The Shirley background follows the peaks: it steps up by their "
            "area; its end levels bg_lo / bg_hi are fitted too.",
            "## To change it",
            "Fit window: edit E6 / E7, then Ctrl+Enter on the =PY cell (K3).",
            "Fit the splitting too: set Vary = 1 for 'split' (row 17). Same "
            "for 'ratio'.",
            "Unlink a peak: clear its Expr cell and set Vary = 1.",
            "A second chemical state: add rows (e.g. s52_h, s52_E) and add "
            "it to parts() in the =PY cell.",
        ],
        equations=[
            r"GL(E)=h\,[(1-m)\,e^{-4\ln 2\,(E-E_0)^2/F^2}"
            r"+\frac{m}{1+4(E-E_0)^2/F^2}]",
            r"B(E)=B_{lo}+(B_{hi}-B_{lo})\,\frac{\int_{E_{lo}}^{E}P(E')\,dE'}"
            r"{\int_{E_{lo}}^{E_{hi}}P(E')\,dE'},\quad P=\sum\,peaks",
        ],
        plot_title="Sr 3d — GL doublet on Shirley",
        xlabel="Binding energy (eV)", ylabel="Counts",
        reversed_x=True, legend="upper left", theme="crimson")


# ── 2. C 1s with a Doniach–Šunjić graphite peak ──────────────────────

def c1s():
    rng = np.random.default_rng(11)
    x = np.round(np.arange(280.5, 293.51, 0.05), 3)
    sig = (ds(x, 9000, 284.45, 0.2, 0.14, 0.5)
           + gl(x, 2600, 285.15, 1.25, 0.3)
           + gl(x, 1300, 286.6, 1.25, 0.3)
           + gl(x, 650, 288.9, 1.25, 0.3))
    y = poisson(rng, with_shirley(x, sig, 1200, 900))
    return FitSpec(
        file="XPS C 1s (Doniach-Sunjic)",
        title="XPS C 1s — asymmetric graphite peak",
        subtitle="Doniach-Šunjić sp² line + GL(30) peaks for C–C, C–O and "
                 "O–C=O · Shirley background",
        x=x, y=y, xhead="BE (eV)", yhead="Counts", window=(281.0, 292.5),
        params=[
            ("sp2_h", 9000, 0, "", 1, ""),
            ("sp2_E", 284.4, 283.8, 284.8, 1, ""),
            ("sp2_g", 0.3, 0.1, 1, 1, ""),
            ("alpha", 0.1, 0, 0.35, 1, ""),
            ("sp2_w", 0.5, 0.1, 1.5, 1, ""),
            ("cc_h", 2500, 0, "", 1, ""),
            ("cc_E", 285.2, 284.9, 285.6, 1, ""),
            ("co_h", 1000, 0, "", 1, ""),
            ("co_E", 286.5, 286.0, 287.2, 1, ""),
            ("oco_h", 500, 0, "", 1, ""),
            ("oco_E", 288.8, 288.3, 289.3, 1, ""),
            ("fwhm", 1.25, 0.6, 2.2, 1, ""),
            ("m", 0.3, 0, 1, 0, ""),
        ],
        shapes=["ds", "gl"],
        parts='''return {
    "C=C sp² (DS)": ds(x, p["sp2_h"], p["sp2_E"], p["sp2_g"], p["alpha"],
                       p["sp2_w"]),
    "C–C / C–H": gl(x, p["cc_h"], p["cc_E"], p["fwhm"], p["m"]),
    "C–O": gl(x, p["co_h"], p["co_E"], p["fwhm"], p["m"]),
    "O–C=O": gl(x, p["oco_h"], p["oco_E"], p["fwhm"], p["m"]),
}''',
        background="shirley", bg_name="Shirley",
        derived='''tot = sum(area.values())
results += [("sp² BE", pm("sp2_E", 3, " eV")),
            ("Asymmetry α", pm("alpha", 3)),
            ("Gaussian FWHM", pm("sp2_w", 2, " eV"))]
results += [("%s area" % k, "%.1f %%" % (100 * a / tot))
            for k, a in area.items()][:1]''',
        explain=[
            "## How this fit works",
            "Graphitic carbon is a metal-like conductor: its C 1s line has a "
            "tail to higher binding energy.",
            "That tail comes from electron-hole pairs at the Fermi level and "
            "is modelled by the Doniach-Šunjić shape.",
            "α sets the asymmetry (α = 0 gives a plain Lorentzian); γ "
            "(sp2_g) is the lifetime half width.",
            "The DS line is then convolved with a Gaussian of FWHM sp2_w "
            "(the instrument resolution).",
            "Oxidised carbons are insulating-like: symmetric GL(30) peaks "
            "(30 % Lorentzian), sharing one FWHM.",
            "Their positions are kept in chemically sensible windows by the "
            "Min / Max columns.",
            "## To change it",
            "Free the GL mix: set Vary = 1 for 'm'. Give a peak its own FWHM: "
            "add a row and use it in parts().",
            "Remove a component: set its height to 0 and Vary = 0.",
            "Areas in Results exclude the background; the DS tail makes the "
            "sp² area depend on the window (E6:E7).",
        ],
        equations=[
            r"DS(E)=\frac{h\,\cos[\pi\alpha/2+(1-\alpha)\arctan((E_0-E)/\gamma)]}"
            r"{(\gamma^2+(E-E_0)^2)^{(1-\alpha)/2}}\ \otimes\ G(w)",
            r"GL(E)=h\,[(1-m)\,e^{-4\ln 2\,(E-E_0)^2/F^2}"
            r"+\frac{m}{1+4(E-E_0)^2/F^2}]",
        ],
        plot_title="C 1s — DS + GL(30)",
        xlabel="Binding energy (eV)", ylabel="Counts",
        reversed_x=True, legend="upper left", theme="slate")


# ── 3. Ti 2p doublets ────────────────────────────────────────────────

def ti2p():
    rng = np.random.default_rng(22)
    x = np.round(np.arange(452.0, 470.01, 0.05), 3)

    def doublet(h, E, F):
        return gl(x, h, E, F, 0.3) + gl(x, h * 0.5 / 1.45, E + 5.72,
                                        F * 1.45, 0.3)
    sig = doublet(14000, 458.75, 1.05) + doublet(1800, 457.2, 1.05)
    y = poisson(rng, with_shirley(x, sig, 2500, 2400))
    return FitSpec(
        file="XPS Ti 2p Doublet",
        title="XPS Ti 2p — Ti⁴⁺ and Ti³⁺ doublets",
        subtitle="Two spin-orbit doublets · GL(30) · 2p1/2 broadened "
                 "(Coster-Kronig) · Shirley background",
        x=x, y=y, xhead="BE (eV)", yhead="Counts", window=(453.0, 468.5),
        params=[
            ("t4_h", 12000, 0, "", 1, ""),
            ("t4_E", 458.7, 458.0, 459.5, 1, ""),
            ("t3_h", 1000, 0, "", 1, ""),
            ("shift", -1.5, -2.2, -0.9, 1, ""),
            ("fwhm", 1.0, 0.5, 2.0, 1, ""),
            ("broad", 1.45, 1.0, 2.0, 1, ""),
            ("split", 5.72, 5.4, 6.0, 0, ""),
            ("ratio", 0.5, 0.3, 0.7, 0, ""),
            ("m", 0.3, 0, 1, 0, ""),
            ("t3_E", 457.2, "", "", 0, "t4_E+shift"),
        ],
        shapes=["gl"],
        parts='''def doublet(h, E):
    # area ratio 1:2 -> height ratio corrected for the wider 2p1/2
    return (gl(x, h, E, p["fwhm"], p["m"]),
            gl(x, h * p["ratio"] / p["broad"], E + p["split"],
               p["fwhm"] * p["broad"], p["m"]))
a, b = doublet(p["t4_h"], p["t4_E"])
c, d = doublet(p["t3_h"], p["t3_E"])
return {"Ti⁴⁺ 2p3/2": a, "Ti⁴⁺ 2p1/2": b, "Ti³⁺ 2p3/2": c, "Ti³⁺ 2p1/2": d}''',
        background="shirley", bg_name="Shirley",
        derived='''t4 = area["Ti⁴⁺ 2p3/2"] + area["Ti⁴⁺ 2p1/2"]
t3 = area["Ti³⁺ 2p3/2"] + area["Ti³⁺ 2p1/2"]
results += [("Ti⁴⁺ 2p3/2 BE", pm("t4_E", 3, " eV")),
            ("Ti³⁺ shift", pm("shift", 2, " eV")),
            ("Ti³⁺ fraction", "%.1f %%" % (100 * t3 / (t3 + t4))),
            ("2p1/2 broadening", pm("broad", 2, " ×"))]''',
        explain=[
            "## How this fit works",
            "Ti 2p splits into 2p3/2 and 2p1/2, 5.72 eV apart, with areas in "
            "the ratio 2:1.",
            "The 2p1/2 peak is broader (Coster-Kronig decay shortens its "
            "lifetime): its FWHM = fwhm × broad.",
            "Its height is therefore h × ratio / broad, so the AREA ratio "
            "stays 1:2 whatever the widths.",
            "A reduced Ti³⁺ doublet sits 'shift' below Ti⁴⁺; it shares every "
            "constraint, only its height is free.",
            "All four peaks are GL(30) pseudo-Voigts on a Shirley "
            "background.",
            "## To change it",
            "Pure TiO₂: set t3_h = 0 and Vary = 0. Metal Ti⁰ (~454 eV): add "
            "a third doublet in parts().",
            "Fit the splitting: Vary = 1 for 'split'. Fix the broadening: "
            "Vary = 0 for 'broad'.",
            "The shake-up satellites ~13 eV above each peak are outside the "
            "window on purpose.",
        ],
        equations=[
            r"\frac{A(2p_{1/2})}{A(2p_{3/2})}=\frac{2\cdot\frac{1}{2}+1}"
            r"{2\cdot\frac{3}{2}+1}=\frac{1}{2}",
            r"GL(E)=h\,[(1-m)\,e^{-4\ln 2\,(E-E_0)^2/F^2}"
            r"+\frac{m}{1+4(E-E_0)^2/F^2}]",
        ],
        plot_title="Ti 2p — Ti⁴⁺ / Ti³⁺ doublets",
        xlabel="Binding energy (eV)", ylabel="Counts",
        reversed_x=True, legend="upper left", theme="indigo")


# ── 4. Au 4f with a Voigt line shape ─────────────────────────────────

def au4f():
    rng = np.random.default_rng(33)
    x = np.round(np.arange(80.0, 92.01, 0.04), 3)
    sig = (5200 * voigt_profile(x - 84.0, 0.30, 0.17)
           + 3900 * voigt_profile(x - 87.67, 0.30, 0.17))
    y = poisson(rng, with_shirley(x, sig, 900, 700))
    return FitSpec(
        file="XPS Au 4f (Voigt)",
        title="XPS Au 4f — Voigt line shape",
        subtitle="Gaussian (instrument) ⊗ Lorentzian (core-hole lifetime) · "
                 "4:3 doublet · Shirley background",
        x=x, y=y, xhead="BE (eV)", yhead="Counts", window=(81.0, 91.0),
        params=[
            ("A72", 4000, 0, "", 1, ""),
            ("E72", 84.1, 83.5, 84.6, 1, ""),
            ("sigma", 0.35, 0.05, 1.0, 1, ""),
            ("gamma", 0.15, 0.01, 0.6, 1, ""),
            ("split", 3.67, 3.5, 3.8, 0, ""),
            ("ratio", 0.75, 0.6, 0.9, 0, ""),
            ("A52", 3000, "", "", 0, "A72*ratio"),
            ("E52", 87.77, "", "", 0, "E72+split"),
        ],
        shapes=["voigt"],
        parts='''return {
    "Au 4f7/2": voigt(x, p["A72"], p["E72"], p["sigma"], p["gamma"]),
    "Au 4f5/2": voigt(x, p["A52"], p["E52"], p["sigma"], p["gamma"]),
}''',
        background="shirley", bg_name="Shirley",
        derived='''fG = 2 * np.sqrt(2 * np.log(2)) * P["sigma"].value
fL = 2 * P["gamma"].value
fV = 0.5346 * fL + np.sqrt(0.2166 * fL**2 + fG**2)
results += [("Au 4f7/2 BE", pm("E72", 3, " eV")),
            ("Gaussian FWHM", "%.3f eV" % fG),
            ("Lorentzian FWHM", "%.3f eV" % fL),
            ("Voigt FWHM", "%.3f eV" % fV)]''',
        explain=[
            "## How this fit works",
            "A Voigt is the exact convolution of a Gaussian and a "
            "Lorentzian — not a mix of the two like GL(m).",
            "σ is the Gaussian part (analyser resolution, X-ray width, "
            "phonons); γ is the Lorentzian half width (core-hole lifetime).",
            "Au 4f7/2 at 84.0 eV is the standard used to calibrate the "
            "binding-energy scale.",
            "4f5/2 is 3.67 eV higher with 3/4 of the area (4:3). Here the "
            "amplitude IS the area, so 'ratio' applies directly.",
            "## To change it",
            "Fix the lifetime width to the literature value: gamma = 0.165 "
            "(Lorentzian FWHM 0.33 eV), Vary = 0.",
            "Compare with GL(m): open 'XPS Peak Fitting (Sr 3d)' — Voigt "
            "and pseudo-Voigt differ most in the wings.",
            "Bulk gold has a slight metallic asymmetry; see the C 1s example "
            "for the Doniach-Šunjić shape.",
        ],
        equations=[
            r"V(E)=A\int G(E';\sigma)\,L(E-E';\gamma)\,dE'",
            r"F_V\approx 0.5346F_L+\sqrt{0.2166F_L^2+F_G^2}",
        ],
        plot_title="Au 4f — Voigt doublet",
        xlabel="Binding energy (eV)", ylabel="Counts",
        reversed_x=True, legend="upper left", theme="ocean")


# ── 5. Raman D and G bands (Lorentzians) ─────────────────────────────

def raman():
    rng = np.random.default_rng(44)
    x = np.round(np.arange(1000.0, 1900.01, 2.0), 1)

    def lor(h, x0, G):
        return h / (1 + 4 * ((x - x0) / G) ** 2)
    sig = lor(820, 1350, 55) + lor(1000, 1583, 34) + lor(240, 1620, 28)
    y = poisson(rng, 300 + 0.12 * (x - 1000) + sig)
    return FitSpec(
        file="Raman D and G Bands",
        title="Raman — D and G bands of disordered carbon",
        subtitle="Three Lorentzians (D, G, D′) on a linear background · "
                 "I(D)/I(G) and crystallite size",
        x=x, y=y, xhead="Shift (cm⁻¹)", yhead="Counts",
        window=(1050.0, 1850.0),
        params=[
            ("D_h", 700, 0, "", 1, ""),
            ("D_x", 1350, 1290, 1400, 1, ""),
            ("D_G", 60, 10, 200, 1, ""),
            ("G_h", 900, 0, "", 1, ""),
            ("G_x", 1585, 1560, 1610, 1, ""),
            ("G_G", 30, 10, 150, 1, ""),
            ("Dp_h", 200, 0, "", 1, ""),
            ("Dp_x", 1620, 1605, 1635, 1, ""),
            ("Dp_G", 25, 10, 80, 1, ""),
            ("bg_c", 300, "", "", 1, ""),
            ("bg_m", 0.1, "", "", 1, ""),
        ],
        shapes=["lor"],
        parts='''return {
    "D": lor(x, p["D_h"], p["D_x"], p["D_G"]),
    "G": lor(x, p["G_h"], p["G_x"], p["G_G"]),
    "D′": lor(x, p["Dp_h"], p["Dp_x"], p["Dp_G"]),
}''',
        background='p["bg_c"] + p["bg_m"] * (x - 1000)',
        bg_name="linear",
        extra_inputs=[("Laser λ (nm)", 532, "lam")],
        derived='''r_DG = P["D_h"].value / P["G_h"].value
La = 2.4e-10 * lam**4 / r_DG          # Cançado et al., nm
results += [("I(D)/I(G) heights", "%.3f" % r_DG),
            ("A(D)/A(G) areas", "%.3f" % (area["D"] / area["G"])),
            ("G position", pm("G_x", 1, " cm⁻¹")),
            ("Crystallite size La", "%.1f nm" % La)]''',
        explain=[
            "## How this fit works",
            "Raman bands are lifetime-broadened phonons, so each one is a "
            "Lorentzian: height, position, FWHM Γ.",
            "G (~1585 cm⁻¹) is the sp² C=C stretch; D (~1350) and D′ (~1620) "
            "need defects to appear.",
            "The background (fluorescence) is a straight line whose offset "
            "and slope are fitted with the bands.",
            "The noise is Poisson, so each point is weighted by 1/√counts.",
            "The D/G intensity ratio gives the in-plane crystallite size La "
            "(Tuinstra-Koenig, Cançado form).",
            "## To change it",
            "Another laser: change λ in E9. Add a D″ band (~1500) as a fourth "
            "Lorentzian in parts().",
            "A curved background: add bg_q to the table and to the "
            "background expression in the =PY cell.",
        ],
        equations=[
            r"L(\omega)=\frac{h}{1+4(\omega-\omega_0)^2/\Gamma^2}",
            r"L_a\,(nm)=2.4\times10^{-10}\,\lambda^4\,"
            r"\left(\frac{I_D}{I_G}\right)^{-1}",
        ],
        plot_title="Raman D / G — Lorentzians",
        xlabel="Raman shift (cm⁻¹)", ylabel="Counts",
        legend="upper left", theme="emerald")


# ── 6. XRD peak, Gaussian + linear background, Scherrer ─────────────

def xrd():
    rng = np.random.default_rng(55)
    x = np.round(np.arange(22.0, 29.001, 0.02), 3)
    F = 0.62
    sig = 2400 * np.exp(-4 * np.log(2) * ((x - 25.31) / F) ** 2)
    y = poisson(rng, 420 - 9 * (x - 22) + sig)
    return FitSpec(
        file="XRD Peak (Scherrer)",
        title="XRD — anatase (101) peak and Scherrer size",
        subtitle="Gaussian on a linear background · Bragg d-spacing · "
                 "Scherrer crystallite size",
        x=x, y=y, xhead="2θ (°)", yhead="Counts", window=(22.5, 28.5),
        params=[
            ("h", 2000, 0, "", 1, ""),
            ("tth", 25.3, 24.5, 26.0, 1, ""),
            ("F", 0.5, 0.05, 2.0, 1, ""),
            ("bg_c", 400, "", "", 1, ""),
            ("bg_m", -5, "", "", 1, ""),
        ],
        shapes=["gau"],
        parts='''return {"anatase (101)": gau(x, p["h"], p["tth"], p["F"])}''',
        background='p["bg_c"] + p["bg_m"] * (x - 22)',
        bg_name="linear",
        extra_inputs=[("λ (Å), Cu Kα1", 1.5406, "lam"),
                      ("Instrument FWHM (°)", 0.08, "f_inst"),
                      ("Scherrer K", 0.9, "K")],
        derived='''th = np.radians(P["tth"].value / 2)
d = lam / (2 * np.sin(th))
beta = np.radians(np.sqrt(max(P["F"].value**2 - f_inst**2, 1e-12)))
D = K * lam / (beta * np.cos(th)) / 10           # nm
results += [("2θ position", pm("tth", 3, "°")),
            ("FWHM", pm("F", 3, "°")),
            ("d-spacing", "%.4f Å" % d),
            ("Crystallite size D", "%.1f nm" % D)]''',
        explain=[
            "## How this fit works",
            "Small crystallites broaden diffraction peaks; with no strain "
            "the peak is close to a Gaussian.",
            "The model is one Gaussian (height h, centre 2θ₀, FWHM F) on a "
            "fitted straight background.",
            "Bragg's law turns 2θ₀ into the lattice spacing d (anatase "
            "TiO₂ (101): d ≈ 3.52 Å).",
            "Scherrer: D = Kλ / (β cos θ), with β the sample FWHM in radians "
            "after removing the instrument width.",
            "## To change it",
            "Another anode or instrument: edit λ, the instrument FWHM and K "
            "in E9:E11.",
            "Strain or size distributions give Lorentzian tails: swap gau() "
            "for a GL mix and fit m (see Sr 3d).",
            "Cu Kα2 adds a shoulder at higher 2θ; add a second Gaussian "
            "linked with half the height.",
        ],
        equations=[
            r"G(2\theta)=h\,e^{-4\ln 2\,(2\theta-2\theta_0)^2/F^2}",
            r"D=\frac{K\lambda}{\beta\cos\theta},\quad "
            r"\beta=\sqrt{F^2-F_{inst}^2},\quad \lambda=2d\sin\theta",
        ],
        plot_title="XRD — Gaussian + linear background",
        xlabel="2θ (degrees)", ylabel="Counts",
        legend="upper right", theme="teal")


# ── 7. Bi-exponential fluorescence decay ─────────────────────────────

def decay():
    rng = np.random.default_rng(66)
    x = np.round(np.arange(0.0, 60.01, 0.2), 2)
    y = poisson(rng, 6000 * np.exp(-x / 1.8) + 1800 * np.exp(-x / 9.5)
                + 25)
    return FitSpec(
        file="Fluorescence Decay (Bi-exponential)",
        title="Fluorescence decay — two lifetimes",
        subtitle="Sum of two exponentials + constant offset · "
                 "Poisson-weighted · log scale",
        x=x, y=y, xhead="t (ns)", yhead="Counts", window=(0.4, 60.0),
        params=[
            ("A1", 5000, 0, "", 1, ""),
            ("tau1", 1.0, 0.05, 20, 1, ""),
            ("A2", 1000, 0, "", 1, ""),
            ("tau2", 8.0, 0.5, 100, 1, ""),
            ("c", 20, 0, "", 1, ""),
        ],
        shapes=[],
        parts='''return {
    "fast: A1 e^(-t/τ1)": p["A1"] * np.exp(-x / p["tau1"]),
    "slow: A2 e^(-t/τ2)": p["A2"] * np.exp(-x / p["tau2"]),
}''',
        background='p["c"]', bg_name="offset c",
        derived='''a1, t1 = P["A1"].value, P["tau1"].value
a2, t2 = P["A2"].value, P["tau2"].value
results += [("τ1 (fast)", pm("tau1", 3, " ns")),
            ("τ2 (slow)", pm("tau2", 2, " ns")),
            ("⟨τ⟩ amplitude-weighted", "%.2f ns" % ((a1*t1 + a2*t2) / (a1 + a2))),
            ("⟨τ⟩ intensity-weighted",
             "%.2f ns" % ((a1*t1**2 + a2*t2**2) / (a1*t1 + a2*t2)))]''',
        explain=[
            "## How this fit works",
            "A sample with two emitting species decays as the sum of two "
            "exponentials, each with its own lifetime τ.",
            "The constant c is the dark-count floor. On a log axis each "
            "exponential is a straight line.",
            "Photon counts are Poisson, so the fit weights each point by "
            "1/√counts (the 'σ' of a counting experiment).",
            "Fitting starts after 0.4 ns (E6) to skip the instrument "
            "response at t = 0.",
            "Two average lifetimes are reported: amplitude-weighted and "
            "intensity-weighted.",
            "## To change it",
            "A single exponential: set A2 = 0 and Vary = 0 for A2 and tau2 — "
            "compare the reduced χ².",
            "A third species: add A3 / tau3 rows and a third term in parts().",
        ],
        equations=[
            r"I(t)=A_1e^{-t/\tau_1}+A_2e^{-t/\tau_2}+c",
            r"\langle\tau\rangle_{int}=\frac{A_1\tau_1^2+A_2\tau_2^2}"
            r"{A_1\tau_1+A_2\tau_2}",
        ],
        plot_title="Fluorescence decay — bi-exponential",
        xlabel="Time (ns)", ylabel="Counts (log)",
        logy=True, legend="upper right", theme="plum")


ALL = [sr3d, c1s, ti2p, au4f, raman, xrd, decay]


if __name__ == "__main__":
    for make in ALL:
        print("Wrote", build(make()))
