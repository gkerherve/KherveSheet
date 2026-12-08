"""audit_examples — open shipped examples in the real app (offscreen),
let their =PY cells run, and check what a reader sees: no chart, =PY
plot, picture or equation may cover a filled cell or another overlay;
each example needs a visible explanation panel and an equation.

    python tools/audit_examples.py OUT_DIR file.ksheet [...]

Each file runs in its own process (a slow =PY cell cannot stall the
rest); one JSON line per file, PNGs of every sheet in OUT_DIR.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""
import json
import os
import subprocess
import sys

if len(sys.argv) >= 3 and sys.argv[1] != "--one":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    bad = 0
    for p in sys.argv[2:]:
        try:
            r = subprocess.run([sys.executable, __file__, "--one", p, out],
                               capture_output=True, text=True, timeout=120)
            line = (r.stdout.strip().splitlines() or [""])[-1]
            res = json.loads(line) if line.startswith("{") else \
                {"file": p, "problems": ["did not open: "
                                         + (r.stderr.strip().splitlines()
                                            or ["?"])[-1]]}
        except subprocess.TimeoutExpired:
            res = {"file": p, "problems": ["timed out"]}
        bad += bool(res["problems"])
        print(json.dumps(res), flush=True)
    sys.exit(1 if bad else 0)

sys.argv = [sys.argv[0]] + sys.argv[2:]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import QRect
app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from khervesheet.mainwindow import MainWindow
path, outdir = sys.argv[1], sys.argv[2]
w = MainWindow(); w.resize(1800, 1100); w.show()
w._load_ksheet(path)
for _ in range(30):
    app.processEvents()
res = {"file": path, "problems": [], "explain": False, "equations": 0}
wb = w._workbook
pngs = []
for i in range(wb.tabs.count()):
    s = wb.tabs.widget(i)
    t = getattr(s, "table", None)
    if t is None:
        continue
    wb.tabs.setCurrentIndex(i)
    for _ in range(5):
        app.processEvents()
    t.scrollToTop(); t.horizontalScrollBar().setValue(0)
    app.processEvents()
    name = wb.tabs.tabText(i)
    merged = {(m[0], m[1]): (m[2], m[3]) for m in getattr(s, "_merged_ranges", [])}
    cells = []
    R, C = min(t.rowCount(), 400), min(t.columnCount(), 80)
    for r in range(R):
        for c in range(C):
            it = t.item(r, c)
            txt = it.text() if it else ""
            if not txt.strip():
                continue
            if txt.strip() == "About this example":
                res["explain"] = True
            rs, cs = merged.get((r, c), (1, 1))
            x = t.columnViewportPosition(c); y = t.rowViewportPosition(r)
            wdt = sum(t.columnWidth(c + k) for k in range(cs))
            hgt = sum(t.rowHeight(r + k) for k in range(rs))
            cells.append((QRect(x + 1, y + 1, wdt - 2, hgt - 2), f"{chr(65 + c) if c < 26 else c}{r + 1}"))
    ovs = []
    for ch in getattr(s, "_charts", []):
        ovs.append((ch.geometry(), "chart"))
    for im in getattr(s, "_images", []):
        if im.isVisible():
            ovs.append((im.geometry(), "=PY plot/picture"))
    for eq in getattr(s, "_equations", []):
        ovs.append((eq.geometry(), "equation"))
        res["equations"] += 1
    for sh in getattr(s, "_shapes", []):
        ovs.append((sh.geometry(), "shape"))
    for g, kind in ovs:
        for cr, ref in cells:
            if g.intersects(cr):
                res["problems"].append(f"{name}: {kind} {g.x()},{g.y()} {g.width()}x{g.height()} covers {ref}")
                break
    for a in range(len(ovs)):
        for b in range(a + 1, len(ovs)):
            if ovs[a][0].intersects(ovs[b][0]):
                res["problems"].append(f"{name}: {ovs[a][1]} overlaps {ovs[b][1]}")
    png = os.path.join(outdir, os.path.basename(path).replace(".ksheet", "") + (f" [{name}]" if wb.tabs.count() > 1 else "") + ".png")
    s.grab().save(png)
if not res["explain"]:
    res["problems"].append("no visible explanation panel")
if not res["equations"]:
    res["problems"].append("no equation")
print(json.dumps(res), flush=True)
os._exit(0)
