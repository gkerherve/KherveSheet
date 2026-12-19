# KherveSheet — the Developer tab's actions
# Copyright (C) 2024-2026  Gwilherm Kerherve
# SPDX-License-Identifier: GPL-3.0-or-later

"""What Excel's Developer tab does, as window actions the ribbon and
the Tools ▸ Macro menu share: Record Macro, Use Relative References,
Macro Security, Add-ins, Insert (form controls), Design Mode,
Properties, View Code and the XML group.
"""

from __future__ import annotations

from PyQt5.QtWidgets import QAction, QMenu, QMessageBox

from . import form_controls as FC


def _act(win, text, slot, tip="", checkable=False, icon=None):
    a = QAction(text, win)
    a.setProperty("icon_name", icon)
    a.setToolTip(tip or text)
    a.setCheckable(checkable)
    a.triggered.connect(lambda _=False: slot())
    return a


def actions(win, ic=None) -> dict:
    """The window's Developer actions, made once, with the tab's own
    Excel-style icons (``excel_icons_dev``)."""
    acts = getattr(win, "_dev_actions", None)
    if acts is None:
        acts = _make(win)
        from .excel_icons_dev import PAINTERS
        for a in list(acts.values()) + acts["insert_menu"].actions():
            if not isinstance(a, QAction):
                continue
            paint = PAINTERS.get(a.property("icon_name"))
            if paint is not None:
                a.setIcon(paint())
    return acts


def _make(win) -> dict:
    from . import macro_recorder as MR

    def icon(name):
        return name
    acts = win._dev_actions = {}
    acts["record"] = win._record_act = _act(
        win, "Record Macro", lambda: MR.toggle(win),
        "Record what you do as a VBA macro; click again to stop",
        checkable=True, icon=icon("record"))
    acts["relative"] = win._relative_refs_act = _act(
        win, "Use Relative References", lambda: MR.explain_relative(win),
        "Record cells relative to the one selected when recording "
        "starts, so the macro works wherever it is run",
        checkable=True, icon=icon("relative"))
    acts["security"] = _act(
        win, "Macro Security", lambda: _security(win),
        "Choose whether macros in opened workbooks may run",
        icon=icon("security"))
    acts["addins"] = _act(
        win, "Add-ins", lambda: _addins(win),
        "Macro workbooks whose macros and functions are always there",
        icon=icon("addins"))
    acts["design"] = _act(
        win, "Design Mode", lambda: set_design_mode(
            win, acts["design"].isChecked()),
        "Clicks select controls and buttons instead of working them; "
        "double-click one to format it",
        checkable=True, icon=icon("design"))
    acts["properties"] = _act(
        win, "Properties", lambda: properties(win),
        "Format the control or button in the selected cell",
        icon=icon("properties"))
    acts["view_code"] = _act(
        win, "View Code", lambda: view_code(win),
        "Show the macro the selected control runs (a new one if it has "
        "none)", icon=icon("view_code"))
    menu = QMenu(win)
    menu.addSection("Form Controls")
    for text, slot, name in (
            ("Button", win._insert_button, "button"),
            ("Combo Box (Dropdown)", win._insert_dropdown,
             "dropdown"),
            ("Check Box", win._insert_checkbox,
             "checkbox"),
            ("Spin Button", lambda: FC.insert(win, "spin"),
             "spin"),
            ("List Box", lambda: FC.insert(win, "list"),
             "list"),
            ("Option Button", lambda: FC.insert(win, "option"),
             "option"),
            ("Group Box", lambda: FC.insert(win, "group"),
             "group"),
            ("Scroll Bar", lambda: FC.insert(win, "scroll"),
             "scroll")):
        a = menu.addAction(text)
        a.setProperty("icon_name", name)
        a.triggered.connect(lambda _=False, s=slot: s())
    acts["insert_menu"] = menu
    from . import xml_maps as XM
    for key, text, slot, tip, name in (
            ("xml_source", "Source", XM.source_dialog,
             "The workbook's XML maps", "xml_source"),
            ("xml_props", "Map Properties", XM.map_properties,
             "How the selected map refreshes", "xml_props"),
            ("xml_refresh", "Refresh Data", XM.refresh,
             "Read the mapped XML file again", "xml_refresh"),
            ("xml_import", "Import", XM.import_xml,
             "Read an XML file into the sheet as a mapped table",
             "xml_import"),
            ("xml_export", "Export", XM.export_xml,
             "Write the mapped range out as XML", "xml_export")):
        acts[key] = _act(win, text, lambda s=slot: s(win), tip,
                         icon=icon(name))
    return acts


# ── Design Mode ───────────────────────────────────────────────────────
def set_design_mode(win, on: bool):
    win._design_mode = bool(on)
    a = getattr(win, "_dev_actions", {}).get("design")
    if a is not None and a.isChecked() != bool(on):
        a.setChecked(bool(on))
    win._status_msg("Design Mode: click a control to select it, "
                    "double-click to format it" if on else
                    "Design Mode off: controls work again", 5000)
    s = win._active_sheet()
    if s is not None:
        s.table.viewport().update()


# ── Properties and View Code ──────────────────────────────────────────
def _current(win):
    s = win._active_sheet()
    if s is None:
        return None, -1, -1
    return s, s.table.currentRow(), s.table.currentColumn()


def properties(win) -> bool:
    s, row, col = _current(win)
    if s is None or row < 0:
        return False
    if FC.properties(win, s, row, col):
        return True
    if (row, col) in s._cell_buttons:
        win._insert_button()
        return True
    QMessageBox.information(
        win, "Properties",
        "Select a cell holding a control (Developer ▸ Insert) or a "
        "button to format it.")
    return False


def _control_at(win):
    s, row, col = _current(win)
    if s is None or row < 0:
        return None, None, None
    if (row, col) in s._cell_controls:
        return s, (row, col), s._cell_controls[(row, col)]
    if (row, col) in s._cell_buttons:
        return s, (row, col), s._cell_buttons[(row, col)]
    return s, None, None


def view_code(win):
    """Open the macro the selected control runs; give it a new one
    (``Spinner_C3_Change`` / ``Button_C3_Click``) when it has none."""
    from . import macros
    from .core.refs import col_index_to_letter
    s, key, spec = _control_at(win)
    if key is None:
        macros.open_editor(win)
        return
    name = (spec.get("macro") or "").strip()
    proj = macros.project(win)
    if name:
        mod, line = macros.find_proc(proj, name)
        if mod is not None:
            macros.open_editor(win, mod.name, line + 1)
            return
    kind = spec.get("kind", "button")
    stem = {"spin": "Spinner", "scroll": "ScrollBar", "option": "Option",
            "list": "ListBox", "group": "GroupBox"}.get(kind, "Button")
    event = "Click" if kind in ("button", "option") else "Change"
    cell = f"{col_index_to_letter(key[1])}{key[0] + 1}"
    name = name or f"{stem}_{cell}_{event}"
    stack = win._undo_stack
    stack.beginMacro(f"Assign macro {name}")
    try:
        mod, line = _add_sub(win, name)
        new = dict(spec, macro=name)
        if kind in FC.KINDS:
            FC.put(s, key[0], key[1], new, label=f"Assign macro {name}")
        else:
            stack.push(FC.ControlCmd(s, key, dict(spec), new,
                                     f"Assign macro {name}",
                                     attr="_cell_buttons"))
    finally:
        stack.endMacro()
    macros.open_editor(win, mod.name, line + 2)


def _add_sub(win, name):
    from . import macros
    from .core.vba import VbaModule
    macros._commit_editor(win)          # keep what is typed in the editor
    proj = macros.project(win)
    before = macros._snapshot(proj)
    ed = getattr(win, "_vba_editor", None)
    mod = next((m for m in proj.modules if m.kind == "standard"), None)
    if mod is None:
        mod = VbaModule(proj.unique_name("Module"), "", "standard")
        proj.modules.append(mod)
    code = mod.code.rstrip("\n")
    line = len(code.split("\n")) + 1 if code else 0
    mod.code = (code + "\n\n" if code else "") + \
        f"Sub {name}()\n    \nEnd Sub\n"
    macros._push_change(win, before, f"Create macro {name}")
    if ed is not None:
        ed.reload()
    return mod, line


# ── Macro Security and Add-ins ────────────────────────────────────────
def _security(win):
    from .macro_security import SecurityDialog
    SecurityDialog(win).exec_()


def _addins(win):
    from .addins import AddinsDialog
    AddinsDialog(win).exec_()
