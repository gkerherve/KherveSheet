"""Every shipped example explains itself and hides nothing: a visible
explanation panel, at least one equation, and no chart, equation or =PY
plot covering a filled cell or another overlay.

This reads the saved files (fast, no window).  ``tools/audit_examples.py``
makes the same checks in the running app, after the =PY cells have run.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import glob
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_EX = os.path.join(_ROOT, "examples")
# Curve Fitting examples are owned and checked elsewhere.
_FILES = sorted(p for p in glob.glob(os.path.join(_EX, "**", "*.ksheet"),
                                     recursive=True)
                if os.sep + "Curve Fitting" + os.sep not in p)


@pytest.mark.parametrize("path", _FILES,
                         ids=[os.path.relpath(p, _EX) for p in _FILES])
def test_example_layout(path):
    h5py = pytest.importorskip("h5py")
    sys.path.insert(0, _EX)
    from ksheet_theme import _FileSheet, audit
    problems, equations = [], 0
    with h5py.File(path, "r") as f:
        for i in range(int(f.attrs["sheet_count"])):
            sh = _FileSheet(f[f"sheet_{i}"])
            heads = [v for v in sh._cells.values()
                     if v == "About this example"]
            if heads:
                sh._explain = (heads[0], "")
            equations += len(sh._equations)
            found = audit(sh)
            if i > 0:       # the panel is required on the first sheet
                found = [p for p in found if "explanation" not in p]
            problems += [f"sheet {i}: {p}" for p in found]
    if not equations and os.sep + "macros" + os.sep not in path:
        problems.append("no equation")
    assert not problems, "\n".join(problems)
