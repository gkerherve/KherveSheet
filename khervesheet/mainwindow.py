"""Main window shell — menus, toolbars, status bar.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import csv
import os
import sys

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QColor, QIcon, QKeySequence, QFont
from PyQt5.QtWidgets import QStyle
from PyQt5.QtWidgets import (
    QMainWindow, QStatusBar, QLabel, QAction, QMenu, QMenuBar,
    QToolBar, QToolButton, QFileDialog, QMessageBox, QProgressBar,
    QSlider, QHBoxLayout, QWidget, QUndoStack, QComboBox,
    QInputDialog, QApplication, QFontComboBox, QPushButton,
    QWidgetAction, QGridLayout, QDialog, QShortcut,
)

from . import DISPLAY_NAME, __version__
from .workbook import WorkbookWidget
from .sheet import SheetWidget, col_index_to_letter
from .excel_style import excel_font_size
from . import icons
from .formulas import build_formulas_menu
from .python_engine import is_python_source


# References to extra windows opened via "New Window" so they are not
# garbage-collected while still on screen.
_OPEN_WINDOWS = []


def _import_h5py(parent):
    """Return the h5py module, or None after reporting why it is unusable.

    A failed extension load ("DLL load failed", a mangled hdf5.dll) also
    raises ImportError, so reporting every failure as "not installed" sends
    users off to pip when the real fault is the bundle. In a frozen build pip
    is never the answer, so the two cases get different advice and the
    original exception text is always shown.
    """
    try:
        import h5py
        return h5py
    except Exception as exc:
        if getattr(sys, "frozen", False):
            advice = ("This build of KherveSheet is missing a working copy of "
                      "h5py. Please report the message above.")
        else:
            advice = "Install with: pip install h5py"
        QMessageBox.warning(
            parent, "HDF5 Unavailable",
            f".ksheet files need h5py, which failed to load.\n\n"
            f"{type(exc).__name__}: {exc}\n\n{advice}")
        return None



# Chart keys _save_to_ksheet_now writes as attributes of their own; any
# other to_dict() key goes, as JSON, into the chart group's 'rest'.
_CHART_ATTR_KEYS = frozenset((
    'series', 'pos_x', 'pos_y', 'width', 'height', 'title', 'xlabel',
    'ylabel', 'xscale', 'yscale', 'grid', 'axis_props', 'general_props',
    'top_label', 'right_label', 'x_col', 'y_cols', 'cat_labels', 'time_x',
    'legend_visible', 'legend_font', 'legend_size', 'legend_props',
    'bar_config', 'pie_config', 'heatmap_config', 'surface3d_config',
    'trendlines', 'annotations'))


def _json_plain(o):
    """json.dumps default: NumPy values and sets as plain Python."""
    if hasattr(o, 'tolist'):
        return o.tolist()
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    return str(o)

class MainWindow(QMainWindow):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_file = None
        self._settings = __import__(
            'PyQt5.QtCore', fromlist=['QSettings']).QSettings(
            "KherveSheet", "KherveSheet")
        self._recent_files: list = (
            self._settings.value("recent_files", []) or [])
        self._undo_stack = QUndoStack(self)
        self._undo_stack.setUndoLimit(60)
        # Print / page-setup state — single source of truth, shared by the
        # unified Print dialog (orientation, paper, margins, scaling, etc.).
        self._page_setup_state: dict = {}
        self._init_ui()
        # Open files dropped onto the window (grid included).
        self.setAcceptDrops(True)
        # Hidden by default: the ChatBox needs the user's own API key,
        # so it stays folded away until they ask for it (AI > ChatBox,
        # Ctrl+Shift+A).
        #
        # The old default was "visible", and setChecked() below writes
        # the value back through _toggle_ai_chat -- so every existing
        # install holds ai/chat_visible=true whether or not anyone chose
        # it, and honouring that would make the new default a no-op.
        # Clear it once; from then on the user's own choice persists.
        if not self._settings.value(
                "ai/chat_default_migrated", False, type=bool):
            self._settings.remove("ai/chat_visible")
            self._settings.setValue("ai/chat_default_migrated", True)
        ai_visible = self._settings.value(
            "ai/chat_visible", False, type=bool)
        self._ai_chat_act.setChecked(ai_visible)

    # ── UI setup ─────────────────────────────────────────────────────
    def _init_ui(self):
        self.resize(1366, 800)
        # Centre the window on screen.
        screen = QApplication.primaryScreen()
        if screen:
            sg = screen.availableGeometry()
            self.move((sg.width() - 1280) // 2,
                      (sg.height() - 800) // 2)

        # Central widget: workbook with sheet tabs
        self._workbook = WorkbookWidget()
        self.setCentralWidget(self._workbook)

        # Wire undo stack to all sheets
        self._wire_undo_to_sheets()
        self._workbook.tabs.currentChanged.connect(
            lambda: self._wire_undo_to_sheets())

        # Build UI
        self._build_menu_bar()
        self._build_toolbars()
        from .ribbon_tabs import build_ribbon
        self._ribbon = build_ribbon(self)
        from . import excel_shortcuts
        excel_shortcuts.install(self)
        self._build_status_bar()
        self._update_title()
        from . import theme
        theme.restyle(self)
        # Apply the default live spell-check state now menus + sheets exist.
        if hasattr(self, "_spell_live_act"):
            self._toggle_live_spell(self._spell_live_act.isChecked())

    def _install_live_sharing(self, file_menu):
        """File ▸ Live Sharing, if pycrdt and Qt WebSockets are present."""
        try:
            from .collab.dialogs import LiveSharing
        except ImportError:
            return
        self._live = LiveSharing(self)
        self._live.install_menu(file_menu)

    def _wire_undo_to_sheets(self):
        # The layout tab hosts its own overlay shapes; give it the shared
        # undo stack so inserts/edits there are undoable too.
        ct = getattr(self._workbook, '_combined_tab', None)
        if ct is not None:
            ct._undo_stack = self._undo_stack
        # Charts come and go through the undo stack: follow them.
        if not getattr(self, '_layout_sync_wired', False):
            self._layout_sync_wired = True
            self._undo_stack.indexChanged.connect(
                lambda _i: self._workbook.sync_layout_tab())
        from . import vba_events
        vba_events.wire(self)
        for s in self._workbook.all_sheets():
            s._undo_stack = self._undo_stack
            self._apply_live_spell_to(s)
            # Connect cell selection to format toolbar sync (guard
            # against duplicate connections with a flag).
            if not getattr(s, '_fmt_connected', False):
                s.table.currentCellChanged.connect(
                    lambda *_: self._update_format_toolbar())
                s.table.currentCellChanged.connect(
                    lambda *_: self._sync_checkbox_button())
                s.table.itemSelectionChanged.connect(
                    self._update_selection_summary)
                s._fmt_connected = True

    # ── Title bar ────────────────────────────────────────────────────
    def _update_title(self):
        name = self._current_file or "Untitled"
        if self._current_file:
            name = os.path.basename(self._current_file)
        from ._version import display_version
        ver = display_version()
        self.setWindowTitle(f"{DISPLAY_NAME} {ver} \u2014 {name}")
        tb = getattr(self, "_title_bar", None)
        if tb is not None:
            doc = (os.path.splitext(name)[0] if self._current_file
                   else "Book1")
            tb.set_title(f"{doc}  \u2014  {DISPLAY_NAME} {ver}")

    # ── Menu bar ─────────────────────────────────────────────────────
    def _build_menu_bar(self):
        mb = self.menuBar()

        # ── File ─────────────────────────────────────────────────────
        file_menu = mb.addMenu("&File")
        file_menu.addAction("&New", self._new_workbook, "Ctrl+N")
        file_menu.addAction("New &Window", self._new_window,
                            "Ctrl+Shift+N")
        file_menu.addSeparator()
        file_menu.addAction("&Open…", self._open_file, "Ctrl+O")
        self._recent_menu = file_menu.addMenu("Recent Files")
        self._rebuild_recent_menu()
        file_menu.addAction("Open File Location",
                            self._open_file_location)
        file_menu.addSeparator()
        file_menu.addAction("&Save", self._save_file, "Ctrl+S")
        file_menu.addAction("Save &As…", self._save_file_as, "Ctrl+Shift+S")
        file_menu.addSeparator()
        imp = file_menu.addMenu("Import")
        imp.addAction("Text/CSV…", self._import_text)
        imp.addAction("Excel…", self._import_excel)
        exp = file_menu.addMenu("Export")
        exp.addAction("CSV…", self._export_csv)
        exp.addAction("Excel…", self._export_excel)
        file_menu.addSeparator()
        file_menu.addAction("&Print…", self._open_print_dialog, "Ctrl+P")
        file_menu.addSeparator()
        vc_menu = file_menu.addMenu("Version Control")
        vc_menu.setIcon(icons.themed_icon("mdi.source-branch"))
        vc_menu.addAction("Version History…", self._open_history)
        vc_menu.addSeparator()
        vc_menu.addAction("Push", self._vc_push)
        vc_menu.addAction("Pull", self._vc_pull)
        vc_menu.addSeparator()
        vc_menu.addAction("Configure Remote…", self._vc_configure_remote)
        self._install_live_sharing(file_menu)
        file_menu.addSeparator()
        file_menu.addAction("E&xit", self.close, "Ctrl+Q")

        # ── Edit ─────────────────────────────────────────────────────
        edit_menu = mb.addMenu("&Edit")
        self._undo_act = edit_menu.addAction(
            "&Undo", self._undo_stack.undo, "Ctrl+Z")
        self._redo_act = edit_menu.addAction(
            "&Redo", self._undo_stack.redo, "Ctrl+Y")
        edit_menu.addSeparator()
        edit_menu.addAction("Cu&t", self._cut, "Ctrl+X")
        edit_menu.addAction("&Copy", self._copy, "Ctrl+C")
        edit_menu.addAction("&Paste", self._paste, "Ctrl+V")
        edit_menu.addAction("Paste &Values Only",
                            self._paste_values, "Ctrl+Shift+V")
        edit_menu.addAction("Cl&ear", self._clear, "Del")
        edit_menu.addSeparator()
        edit_menu.addAction("Preferences\u2026", self._open_preferences)

        self._undo_stack.canUndoChanged.connect(self._undo_act.setEnabled)
        self._undo_stack.canRedoChanged.connect(self._redo_act.setEnabled)
        self._undo_act.setEnabled(False)
        self._redo_act.setEnabled(False)

        # ── View ─────────────────────────────────────────────────────
        view_menu = mb.addMenu("&View")

        # View modes.
        self._view_normal_act = view_menu.addAction(
            "Normal", lambda: self._set_view_mode("normal"))
        self._view_normal_act.setCheckable(True)
        self._view_normal_act.setChecked(True)
        self._view_pagelayout_act = view_menu.addAction(
            "Page Layout", lambda: self._set_view_mode("page_layout"))
        self._view_pagelayout_act.setCheckable(True)
        self._view_pagebreak_act = view_menu.addAction(
            "Page Break Preview",
            lambda: self._set_view_mode("page_break"))
        self._view_pagebreak_act.setCheckable(True)
        view_menu.addSeparator()

        # Gridlines / Headings toggles.
        self._gridlines_act = view_menu.addAction(
            "Gridlines", self._toggle_gridlines)
        self._gridlines_act.setCheckable(True)
        self._gridlines_act.setChecked(True)
        self._headings_act = view_menu.addAction(
            "Headings", self._toggle_headings)
        self._headings_act.setCheckable(True)
        self._headings_act.setChecked(True)
        view_menu.addSeparator()

        view_menu.addAction("Zoom In", self._zoom_in, "Ctrl+=")
        view_menu.addAction("Zoom Out", self._zoom_out, "Ctrl+-")
        view_menu.addAction("Reset Zoom", self._zoom_reset, "Ctrl+0")
        view_menu.addSeparator()
        theme_menu = view_menu.addMenu("Theme")
        from .app import THEMES
        for name in THEMES:
            act = theme_menu.addAction(name)
            act.triggered.connect(
                lambda _, n=name: self._apply_theme(n))


        # ── Insert ───────────────────────────────────────────────────
        insert_menu = mb.addMenu("&Insert")

        # Row / Column / Sheet.
        insert_menu.addAction("Row Above",
                              self._insert_row_above)
        insert_menu.addAction("Row Below",
                              self._insert_row_below)
        insert_menu.addAction("Column",
                              self._insert_column)
        insert_menu.addAction("Sheet",
                              lambda: self._workbook.add_sheet())
        insert_menu.addSeparator()

        # Chart submenu.
        chart_menu = insert_menu.addMenu("Chart")
        from .sheet import SheetWidget
        for pt in SheetWidget.PLOT_TYPES:
            act = chart_menu.addAction(pt)
            act.triggered.connect(
                lambda _, t=pt: self._insert_chart(t))
        chart_menu.addSeparator()
        chart_menu.addAction("From Template\u2026",
                             self._insert_chart_from_template)

        # Image.
        insert_menu.addAction("Image\u2026", self._insert_image)

        # Shapes submenu (full gallery, grouped by category).
        shapes_menu = self._make_shape_gallery()
        shapes_menu.setTitle("Shapes")
        shapes_menu.setIcon(icons.shapes_button_icon(24))
        insert_menu.addMenu(shapes_menu)

        # Equation submenu (presets + new equation editor).
        equation_menu = self._make_equation_gallery()
        equation_menu.setTitle("Equation")
        equation_menu.setIcon(icons.equation_icon(24))
        insert_menu.addMenu(equation_menu)

        # Sparklines.
        spark_sub = insert_menu.addMenu(icons.sparkline_icon(24),
                                        "Sparkline")
        spark_sub.addAction("Sparklines from Selection\u2026",
                            self._insert_sparklines_bulk)
        spark_sub.addAction("Single Sparkline\u2026",
                            self._insert_sparkline)
        spark_sub.addSeparator()
        spark_sub.addAction("Remove Sparklines", self._remove_sparkline)
        insert_menu.addSeparator()

        # Function submenu (mirrors Formulas menu).
        func_sub = insert_menu.addMenu("Function")
        from .formulas import FUNCTION_CATEGORIES, CATEGORY_ORDER
        for cat in CATEGORY_ORDER:
            funcs = FUNCTION_CATEGORIES.get(cat, [])
            cat_sub = func_sub.addMenu(cat)
            for fn in funcs:
                cat_sub.addAction(
                    fn, lambda f=fn: self._insert_function(f))

        # Python cell.
        insert_menu.addAction("Python Cell", self._insert_python_cell)
        insert_menu.addSeparator()

        # Link.
        insert_menu.addAction(
            icons.link_icon(20), "Link\tCtrl+K", self._insert_link)
        QShortcut(QKeySequence("Ctrl+K"), self, self._insert_link)

        # Comment / Note.
        insert_menu.addAction(
            icons.comment_icon(20), "Comment\tCtrl+Alt+M",
            self._insert_comment)
        insert_menu.addAction(
            icons.note_icon(20), "Note\tShift+F2", self._insert_note)
        QShortcut(QKeySequence("Shift+F2"), self, self._insert_note)
        insert_menu.addSeparator()

        # Checkbox, Dropdown, Emoji.
        insert_menu.addAction(
            icons.checkbox_icon(20), "Checkbox", self._insert_checkbox)
        insert_menu.addAction(
            icons.checkbox_icon(20), "Button\u2026", self._insert_button)
        insert_menu.addAction(
            icons.dropdown_icon(20), "Dropdown\u2026", self._insert_dropdown)

        # Emoji submenu.
        emoji_menu = insert_menu.addMenu(icons.emoji_icon(20), "Emoji")
        from . import insert_ops
        emoji_wa = QWidgetAction(emoji_menu)
        emoji_wa.setDefaultWidget(
            insert_ops.build_emoji_grid(
                emoji_menu,
                lambda e: self._insert_emoji(e, emoji_menu)))
        emoji_menu.addAction(emoji_wa)
        insert_menu.addSeparator()

        # Pivot / Transpose.
        insert_menu.addAction("Pivot / Transpose",
                              self._transpose_selection)

        # ── Format ───────────────────────────────────────────────────
        format_menu = mb.addMenu("F&ormat")
        fc_act = format_menu.addAction(
            "Format Cells\u2026\tCtrl+1", self._open_format_cells_dialog)
        QShortcut(QKeySequence("Ctrl+1"), self,
                  self._open_format_cells_dialog)
        format_menu.addSeparator()
        fmt_menu = format_menu.addMenu("Number Format")
        from .sheet import NUMBER_FORMATS
        for fmt in NUMBER_FORMATS:
            act = fmt_menu.addAction(fmt)
            act.triggered.connect(
                lambda _, f=fmt: self._set_number_format(f))
        format_menu.addSeparator()
        format_menu.addAction("Fill Color\u2026", self._pick_fill_color)
        format_menu.addAction("Font Color\u2026", self._pick_font_color)
        border_sub = self._build_border_menu(format_menu)
        border_sub.setTitle("Borders")
        format_menu.addMenu(border_sub)
        format_menu.addSeparator()
        format_menu.addAction("Column Width\u2026", self._format_col_width)
        format_menu.addAction("Row Height\u2026", self._format_row_height)
        format_menu.addSeparator()
        merge_act = format_menu.addAction("Merge Cells", self._merge_cells)
        merge_act.setIcon(icons.merge_cells_icon(20))
        unmerge_act = format_menu.addAction(
            "Unmerge Cells", self._unmerge_cells)
        unmerge_act.setIcon(icons.unmerge_cells_icon(20))
        self._wrap_act = format_menu.addAction(
            "Wrap Text", self._toggle_wrap_text)
        self._wrap_act.setIcon(icons.themed_icon("mdi.wrap"))
        self._wrap_act.setCheckable(True)
        format_menu.addSeparator()
        self._table_design_menu = format_menu.addMenu("Table Design")
        self._table_design_menu.setIcon(
            icons.themed_icon("mdi.table-large"))
        self._table_design_menu.aboutToShow.connect(
            self._build_table_design_menu)
        format_menu.addSeparator()
        bf_act = format_menu.addAction("Bring Forward", self._bring_forward)
        bf_act.setIcon(icons.themed_icon("mdi.arrange-bring-forward"))
        sb_act = format_menu.addAction("Send Backward", self._send_backward)
        sb_act.setIcon(icons.themed_icon("mdi.arrange-send-backward"))

        # ── Formulas ─────────────────────────────────────────────────
        fmenu = build_formulas_menu(mb, self._insert_function)
        fmenu.addSeparator()
        fx_act = fmenu.addAction(
            "Insert Function\u2026",
            self._open_insert_function_dialog, "Shift+F3")

        # ── Data ─────────────────────────────────────────────────────
        data_menu = mb.addMenu("&Data")
        data_menu.addAction("Sort A \u2192 Z", self._sort_asc)
        data_menu.addAction("Sort Z \u2192 A", self._sort_desc)
        data_menu.addSeparator()
        desig_menu = data_menu.addMenu("Set Column As")
        for d in ("X", "Y"):
            act = desig_menu.addAction(d)
            act.triggered.connect(
                lambda _, d=d: self._set_designation(d))

        # ── Science ──────────────────────────────────────────────────
        science_menu = mb.addMenu("&Science")
        from .science import TOOLS as _SCIENCE_TOOLS
        from .science_extra import EXTRA_TOOLS as _EXTRA
        _all_tools = _SCIENCE_TOOLS + _EXTRA
        for i, (label, cls) in enumerate(_all_tools):
            if i == len(_SCIENCE_TOOLS):     # separator before wave-2 tools
                science_menu.addSeparator()
            science_menu.addAction(
                label, lambda _=False, c=cls: self._open_science_tool(c))

        # ── Tools ────────────────────────────────────────────────────
        tools_menu = mb.addMenu("&Tools")
        tools_menu.addAction("Spelling\u2026\tF7", self._spell_check)
        QShortcut(QKeySequence("F7"), self, self._spell_check)
        from . import spellcheck
        self._spell_live_act = tools_menu.addAction(
            "Check Spelling as You Type")
        self._spell_live_act.setCheckable(True)
        self._spell_live_act.setChecked(spellcheck.available())
        self._spell_live_act.setEnabled(spellcheck.available())
        self._spell_live_act.toggled.connect(self._toggle_live_spell)
        tools_menu.addSeparator()
        tools_menu.addAction("Statistics on Selection",
                             self._show_statistics)
        tools_menu.addSeparator()
        tools_menu.addAction("Curve Fitting\u2026", self._open_fitting)
        tools_menu.addAction("Solver\u2026", self._open_solver)
        tools_menu.addSeparator()
        # Excel's macros: View Macros (Alt+F8), the VBA editor (Alt+F11).
        macro_menu = tools_menu.addMenu("Macro")
        macro_menu.addAction("Macros\u2026\tAlt+F8", self._open_macros)
        from . import developer
        dev = developer.actions(self)
        macro_menu.addAction(dev["record"])
        macro_menu.addAction(dev["relative"])
        macro_menu.addAction(dev["security"])
        macro_menu.addAction(dev["addins"])
        macro_menu.addSeparator()
        macro_menu.addAction("Visual Basic Editor\tAlt+F11",
                             self._open_vba_editor)
        macro_menu.addAction("Python Editor\tAlt+Shift+F11",
                             self._open_python_editor)
        QShortcut(QKeySequence("Alt+F8"), self, self._open_macros)
        QShortcut(QKeySequence("Alt+F11"), self, self._open_vba_editor)
        QShortcut(QKeySequence("Alt+Shift+F11"), self,
                  self._open_python_editor)

        # ── AI ───────────────────────────────────────────────────────
        ai_menu = mb.addMenu("&AI")
        mcp_act = ai_menu.addAction("Connect to Claude (Simple)\u2026",
                                    self._open_mcp_dialog)
        mcp_act.setIcon(icons.themed_icon("mdi.lan-connect"))
        mcp_act.setToolTip("Let Claude Desktop, Claude Code or another "
                           "assistant work in this workbook \u2014 no API "
                           "key, it uses the login you already have")
        self._ai_chat_act = ai_menu.addAction("ChatBox (requires API key)")
        self._ai_chat_act.setCheckable(True)
        self._ai_chat_act.setChecked(False)
        self._ai_chat_act.setIcon(icons.themed_icon("mdi.robot"))
        self._ai_chat_act.setShortcut("Ctrl+Shift+A")
        self._ai_chat_act.setToolTip(
            "A chat box docked in the window; it needs your own API key "
            "(Ctrl+Shift+A)")
        self._ai_chat_act.toggled.connect(self._toggle_ai_chat)

        # ── Examples (its own top-level menu, before Help) ───────────
        examples_menu = mb.addMenu("&Examples")
        # Rich, ready-to-open worked .ksheet files (examples/ folder).
        self._build_example_files_menu(examples_menu)
        # Python (=PY) science examples (examples/python/ folder).
        self._build_python_examples_menu(examples_menu)
        # VBA macro examples (examples/macros/ folder).
        self._build_macro_examples_menu(examples_menu)
        # Undergraduate exercises, grouped by UK year of study.
        self._build_exercises_menu(examples_menu)
        # Templates: rich .ksheet templates (examples/templates/<cat>/)
        # first, then the quick programmatic builders by category.
        templates_menu = examples_menu.addMenu("Templates")
        rich_cats = self._build_rich_templates_menu(templates_menu)
        from .examples import EXAMPLES
        cats: dict = {}
        for name, cat, builder in EXAMPLES:
            cats.setdefault(cat, []).append((name, builder))
        for cat in cats:
            # Skip a programmatic category once a rich folder supersedes it;
            # only show categories that have no rich template folder.
            if cat in rich_cats:
                continue
            cm = templates_menu.addMenu(cat)
            for name, builder in cats[cat]:
                cm.addAction(name,
                             lambda b=builder: self._load_example(b))
        # User-saved templates (writable per-user folder).
        self._build_user_templates_menu(templates_menu)

        # ── Help ─────────────────────────────────────────────────────
        help_menu = mb.addMenu("&Help")
        help_menu.addAction("&User Guide", self._open_user_guide)
        help_menu.addAction("Python in KherveSheet", self._show_python_help)
        help_menu.addSeparator()
        help_menu.addAction("Check for &Updates…", self._check_for_updates)
        help_menu.addSeparator()
        from .feedback import send_feedback, show_coffee
        help_menu.addAction("Send &Feedback…",
                            lambda: send_feedback(__version__))
        help_menu.addAction("Buy me a &Coffee…", lambda: show_coffee(self))
        help_menu.addSeparator()
        help_menu.addAction("&About", self._show_about)
        help_menu.addAction("GitHub Repository", self._open_github)

    # ── Toolbars ─────────────────────────────────────────────────────
    def _build_toolbars(self):
        self._ico = _ICO = 32
        icon_size = QSize(_ICO, _ICO)

        # Standard toolbar
        std = self.addToolBar("Standard")
        std.setIconSize(icon_size)
        std.setToolButtonStyle(Qt.ToolButtonIconOnly)
        std.setMovable(False)

        std.addAction(
            icons.new_file_icon(_ICO), "New", self._new_workbook)
        std.addAction(
            icons.open_file_icon(_ICO), "Open", self._open_file)
        std.addAction(
            icons.save_file_icon(_ICO), "Save", self._save_file)

        # ── Print button (opens the unified Print dialog) ──────────
        std.addAction(
            icons.print_icon(_ICO), "Print",
            self._open_print_dialog).setToolTip("Print (Ctrl+P)")

        std.addSeparator()

        self._undo_act = std.addAction(
            icons.undo_icon(_ICO), "Undo", self._undo_stack.undo)
        self._undo_act.setToolTip("Undo (Ctrl+Z)")
        self._redo_act = std.addAction(
            icons.redo_icon(_ICO), "Redo", self._undo_stack.redo)
        self._redo_act.setToolTip("Redo (Ctrl+Y)")
        std.addSeparator()

        # ── Solver button ───────────────────────────────────────────
        self._solver_btn = QToolButton()
        self._solver_btn.setIcon(icons.solver_icon(_ICO))
        self._solver_btn.setToolTip("Solver")
        self._solver_btn.clicked.connect(self._open_solver)
        std.addWidget(self._solver_btn)

        self._fitting_btn = QToolButton()
        self._fitting_btn.setIcon(icons.fitting_icon(_ICO))
        self._fitting_btn.setToolTip("Curve Fitting")
        self._fitting_btn.clicked.connect(self._open_fitting)
        std.addWidget(self._fitting_btn)

        # ── Science button with dropdown ───────────────────────────
        self._science_btn = QToolButton()
        self._science_btn.setIcon(icons.science_icon(_ICO))
        self._science_btn.setToolTip("Science Tools")
        self._science_btn.setPopupMode(QToolButton.InstantPopup)
        sci_menu = QMenu(self._science_btn)
        from .science import TOOLS as _ST2
        from .science_extra import EXTRA_TOOLS as _EX2
        _tb_tools = _ST2 + _EX2
        for j, (_label, _cls) in enumerate(_tb_tools):
            if j == len(_ST2):
                sci_menu.addSeparator()
            sci_menu.addAction(
                _label,
                lambda _=False, c=_cls: self._open_science_tool(c))
        self._science_btn.setMenu(sci_menu)
        std.addWidget(self._science_btn)

        # ── AI Chat sidebar toggle (checkable, syncs with View menu) ─
        std.addSeparator()
        std.addAction(self._ai_chat_act)

        # Font toolbar
        fmt = self.addToolBar("Font")
        fmt.setIconSize(icon_size)
        fmt.setToolButtonStyle(Qt.ToolButtonIconOnly)
        fmt.setMovable(False)

        self._font_combo = QFontComboBox()
        from .excel_style import excel_font
        self._font_combo.setCurrentFont(excel_font())
        self._font_combo.setMaximumWidth(160)
        self._font_combo.currentFontChanged.connect(self._apply_font_family)
        fmt.addWidget(self._font_combo)

        self._font_size = QComboBox()
        self._font_size.setEditable(True)
        self._font_size.setMaximumWidth(50)
        for s in ("8", "9", "10", "11", "12", "14", "16", "18",
                  "20", "24", "28", "36", "48", "72"):
            self._font_size.addItem(s)
        from .excel_style import excel_font_size
        self._font_size.setCurrentText(str(excel_font_size()))
        self._font_size.currentTextChanged.connect(self._apply_font_size)
        fmt.addWidget(self._font_size)

        fmt.addSeparator()

        self._bold_act = fmt.addAction(
            icons.bold_icon(_ICO), "Bold", self._toggle_bold)
        self._bold_act.setToolTip("Bold (Ctrl+B)")
        self._bold_act.setCheckable(True)
        self._bold_act.setShortcut("Ctrl+B")

        self._italic_act = fmt.addAction(
            icons.italic_icon(_ICO), "Italic", self._toggle_italic)
        self._italic_act.setToolTip("Italic (Ctrl+I)")
        self._italic_act.setCheckable(True)
        self._italic_act.setShortcut("Ctrl+I")

        self._underline_act = fmt.addAction(
            icons.underline_icon(_ICO), "Underline",
            self._toggle_underline)
        self._underline_act.setToolTip("Underline (Ctrl+U)")
        self._underline_act.setCheckable(True)
        self._underline_act.setShortcut("Ctrl+U")

        fmt.addSeparator()

        self._align_left_act = fmt.addAction(
            icons.align_left_icon(_ICO), "Align Left",
            lambda: self._apply_alignment(Qt.AlignLeft | Qt.AlignVCenter))
        self._align_left_act.setToolTip("Align Left")
        self._align_left_act.setCheckable(True)

        self._align_center_act = fmt.addAction(
            icons.align_center_icon(_ICO), "Align Center",
            lambda: self._apply_alignment(Qt.AlignHCenter | Qt.AlignVCenter))
        self._align_center_act.setToolTip("Align Center")
        self._align_center_act.setCheckable(True)

        self._align_right_act = fmt.addAction(
            icons.align_right_icon(_ICO), "Align Right",
            lambda: self._apply_alignment(Qt.AlignRight | Qt.AlignVCenter))
        self._align_right_act.setToolTip("Align Right")
        self._align_right_act.setCheckable(True)

        # Keep these buttons from stealing keyboard focus, so clicking
        # them while editing a shape's text formats the current selection
        # instead of closing the in-place editor.
        for _a in (self._bold_act, self._italic_act, self._underline_act,
                   self._align_left_act, self._align_center_act,
                   self._align_right_act):
            _w = fmt.widgetForAction(_a)
            if _w is not None:
                _w.setFocusPolicy(Qt.NoFocus)

        fmt.addSeparator()

        # ── Fill colour button with dropdown ──────────────────────
        self._last_fill_color = "#ffff00"
        self._fill_btn = QToolButton()
        self._fill_btn.setIcon(
            icons.fill_color_icon(_ICO, self._last_fill_color))
        self._fill_btn.setToolTip("Fill Color")
        self._fill_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self._fill_btn.clicked.connect(self._apply_last_fill_color)
        self._fill_menu = QMenu(self._fill_btn)
        self._fill_menu_built = False
        self._fill_menu.aboutToShow.connect(self._ensure_fill_palette)
        self._fill_btn.setMenu(self._fill_menu)
        fmt.addWidget(self._fill_btn)

        # ── Font colour button with dropdown ──────────────────────
        self._last_font_color = "#ff0000"
        self._font_color_btn = QToolButton()
        self._font_color_btn.setIcon(
            icons.font_color_icon(_ICO, self._last_font_color))
        self._font_color_btn.setToolTip("Font Color")
        self._font_color_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self._font_color_btn.clicked.connect(
            self._apply_last_font_color)
        self._fc_menu = QMenu(self._font_color_btn)
        self._fc_menu_built = False
        self._fc_menu.aboutToShow.connect(self._ensure_font_palette)
        self._font_color_btn.setMenu(self._fc_menu)
        fmt.addWidget(self._font_color_btn)

        # ── Border button with dropdown ───────────────────────────
        self._border_btn = QToolButton()
        self._border_btn.setIcon(icons.border_icon(_ICO))
        self._border_btn.setToolTip("Borders")
        self._border_btn.setPopupMode(QToolButton.InstantPopup)
        brd_menu = self._build_border_menu(self._border_btn)
        self._border_btn.setMenu(brd_menu)
        fmt.addWidget(self._border_btn)

        # Plot toolbar — single dropdown button with all plot types
        from .sheet import SheetWidget
        plot_bar = self.addToolBar("Plot")
        plot_bar.setIconSize(icon_size)
        plot_bar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        plot_bar.setMovable(False)
        _plot_icon_fns = {
            "Line":        icons.plot_icon_line,
            "Scatter":     icons.plot_icon_scatter,
            "Line+Symbol": icons.plot_icon_line_symbol,
            "Bar":         icons.plot_icon_bar,
            "Step":        icons.plot_icon_step,
            "Stem":        icons.plot_icon_stem,
            "Histogram":   icons.plot_icon_histogram,
            "Box":         icons.plot_icon_box,
            "Heatmap":     icons.plot_icon_heatmap,
            "3D Surface":  icons.plot_icon_3d_surface,
            "Pie":         icons.plot_icon_pie,
            "Doughnut":    icons.plot_icon_doughnut,
            "3D Pie":      icons.plot_icon_3d_pie,
        }
        self._plot_btn = QToolButton()
        self._plot_btn.setToolTip("Insert Chart")
        self._plot_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self._last_plot_type = "Line"
        self._plot_btn.setIcon(icons.plot_icon_line(_ICO))
        self._plot_btn.clicked.connect(
            lambda: self._insert_chart(self._last_plot_type))
        plot_menu = QMenu(self._plot_btn)
        from .core.chart_kinds import NAMES as _more_kinds
        for pt in SheetWidget.PLOT_TYPES:
            if pt in _more_kinds:
                continue
            fn = _plot_icon_fns.get(pt)
            ic = fn(_ICO) if fn else icons.themed_icon("mdi.chart-line")
            act = plot_menu.addAction(ic, pt,
                                      lambda t=pt: self._plot_from_menu(t))
        plot_menu.addSeparator()
        from .chart_menus import add_kind_menus, kind_icon
        add_kind_menus(plot_menu, self._plot_from_menu)
        for k in _more_kinds:
            _plot_icon_fns.setdefault(k, lambda _s=0, k=k: kind_icon(k))
        self._plot_btn.setMenu(plot_menu)
        self._plot_icon_fns = _plot_icon_fns
        plot_bar.addWidget(self._plot_btn)

        # ── Table Design button ──────────────────────────────────
        self._table_design_btn = QToolButton()
        self._table_design_btn.setIcon(icons.table_design_icon(_ICO))
        self._table_design_btn.setToolTip("Table Design")
        self._table_design_btn.setPopupMode(QToolButton.InstantPopup)
        self._table_design_btn.setMenu(self._table_design_menu)
        plot_bar.addWidget(self._table_design_btn)

        # ── Image button ────────────────────────────────────────
        img_btn = QToolButton()
        img_btn.setIcon(icons.image_icon(_ICO))
        img_btn.setToolTip("Insert Image")
        img_btn.clicked.connect(self._insert_image)
        plot_bar.addWidget(img_btn)

        # ── Shapes button ───────────────────────────────────────
        self._shapes_btn = QToolButton()
        self._shapes_btn.setIcon(icons.shapes_button_icon(_ICO))
        self._shapes_btn.setToolTip("Insert Shape")
        self._shapes_btn.setPopupMode(QToolButton.InstantPopup)
        self._shapes_btn.setMenu(self._make_shape_gallery())
        plot_bar.addWidget(self._shapes_btn)

        # ── Sparkline button ─────────────────────────────────────
        self._sparkline_btn = QToolButton()
        self._sparkline_btn.setIcon(icons.sparkline_icon(_ICO))
        self._sparkline_btn.setToolTip("Insert Sparklines")
        self._sparkline_btn.setPopupMode(QToolButton.MenuButtonPopup)
        self._sparkline_btn.clicked.connect(self._insert_sparklines_bulk)
        spark_menu = QMenu(self._sparkline_btn)
        spark_menu.addAction("Sparklines from Selection\u2026",
                             self._insert_sparklines_bulk)
        spark_menu.addAction("Single Sparkline\u2026",
                             self._insert_sparkline)
        spark_menu.addSeparator()
        spark_menu.addAction("Remove Sparklines", self._remove_sparkline)
        self._sparkline_btn.setMenu(spark_menu)
        plot_bar.addWidget(self._sparkline_btn)

        # ── Equation button ──────────────────────────────────────
        self._equation_btn = QToolButton()
        self._equation_btn.setIcon(icons.equation_icon(_ICO))
        self._equation_btn.setToolTip("Insert Equation")
        self._equation_btn.setPopupMode(QToolButton.InstantPopup)
        self._equation_btn.setMenu(self._make_equation_gallery())
        plot_bar.addWidget(self._equation_btn)

        # ── Symbol insertion button ──────────────────────────────
        self._symbol_btn = QToolButton()
        self._symbol_btn.setIcon(icons.omega_icon(_ICO))
        self._symbol_btn.setToolTip("Insert Symbol")
        self._symbol_btn.setPopupMode(QToolButton.InstantPopup)
        sym_menu = QMenu(self._symbol_btn)
        sym_action = QWidgetAction(sym_menu)
        sym_action.setDefaultWidget(self._build_symbol_grid(sym_menu))
        sym_menu.addAction(sym_action)
        self._symbol_btn.setMenu(sym_menu)
        plot_bar.addWidget(self._symbol_btn)


        # ── Insert button with dropdown ────────────────────────────
        self._insert_btn = QToolButton()
        self._insert_btn.setIcon(icons.symbol_icon(_ICO))
        self._insert_btn.setToolTip("Insert")
        self._insert_btn.setPopupMode(QToolButton.InstantPopup)
        ins_menu = QMenu(self._insert_btn)
        ins_menu.addAction(
            icons.checkbox_icon(20), "Checkbox", self._insert_checkbox)
        ins_menu.addAction(
            icons.checkbox_icon(20), "Button\u2026", self._insert_button)
        ins_menu.addAction(
            icons.dropdown_icon(20), "Dropdown\u2026", self._insert_dropdown)
        # Emoji submenu
        emoji_sub2 = ins_menu.addMenu(icons.emoji_icon(20), "Emoji")
        from .insert_ops import build_emoji_grid
        def _tb_emoji_cb(ch):
            s = self._active_sheet()
            if not s:
                return
            r, c = s.table.currentRow(), s.table.currentColumn()
            if r < 0 or c < 0:
                return
            it = s.table.item(r, c)
            if it is None:
                from PyQt5.QtWidgets import QTableWidgetItem
                it = QTableWidgetItem(ch)
                s.table.setItem(r, c, it)
            else:
                it.setText(it.text() + ch)
            s._shadow[(r, c)] = it.text()
        _tb_ewa = QWidgetAction(emoji_sub2)
        _tb_ewa.setDefaultWidget(build_emoji_grid(emoji_sub2, _tb_emoji_cb))
        emoji_sub2.addAction(_tb_ewa)
        ins_menu.addSeparator()
        ins_menu.addAction(
            icons.comment_icon(20), "Comment\tCtrl+Alt+M",
            self._insert_comment)
        ins_menu.addAction(
            icons.note_icon(20), "Note\tShift+F2", self._insert_note)
        self._insert_btn.setMenu(ins_menu)
        # Lives on the Standard toolbar, just after Undo/Redo and f(x).
        plot_bar.addWidget(self._insert_btn)

        # ── Merge/Unmerge button (in formatting toolbar) ─────────
        self._merge_btn = QToolButton()
        self._merge_btn.setIcon(icons.merge_cells_icon(_ICO))
        self._merge_btn.setToolTip("Merge / Unmerge Cells")
        self._merge_btn.clicked.connect(self._toggle_merge)
        fmt.addWidget(self._merge_btn)

        # Uniform button look: flat (auto-raise) at the toolbar icon size.
        # Widget-based QToolButtons otherwise keep a bevel and a default
        # icon size, so they don't match the action buttons and their icon
        # visibly resizes when hovered.  Normalise them all.
        for _tb in (std, fmt, plot_bar):
            for _btn in _tb.findChildren(QToolButton):
                _btn.setAutoRaise(True)
                _btn.setIconSize(icon_size)

    # ── Status bar ───────────────────────────────────────────────────
    def _status_msg(self, text: str, timeout: int = 0):
        """Show a message in the status label. *timeout* in ms;
        0 = permanent.  Never use statusBar().showMessage() as it
        hides the stretch label and shifts permanent widgets left."""
        self._status_label.setText(text)
        # One timer, owned by the label: it dies with the window, and a
        # newer message restarts it instead of being reset by an old one.
        timer = getattr(self, "_status_reset", None)
        if timer is None:
            from PyQt5.QtCore import QTimer
            timer = self._status_reset = QTimer(self._status_label)
            timer.setSingleShot(True)
            timer.timeout.connect(
                lambda: self._status_label.setText("Ready"))
        timer.stop()
        if timeout > 0:
            timer.start(timeout)

    def _update_selection_summary(self):
        """Update status bar with Average, Count, Sum of selection."""
        s = self._active_sheet()
        if not s:
            self._sum_label.setText("")
            return
        sel = s.table.selectedRanges()
        if not sel:
            self._sum_label.setText("")
            return
        values = []
        for rng in sel:
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    it = s.table.item(r, c)
                    if it and it.text():
                        try:
                            values.append(float(it.text()))
                        except ValueError:
                            pass
        if not values:
            self._sum_label.setText("")
            return
        import numpy as np
        avg = np.mean(values)
        total = np.sum(values)
        count = len(values)
        # Format compactly.
        def _fmt(v):
            if abs(v) < 1e-10:
                return "0"
            if abs(v) >= 1e6 or (abs(v) < 0.01 and v != 0):
                return f"{v:.4g}"
            return f"{v:,.4f}".rstrip("0").rstrip(".")
        self._sum_label.setText(
            f"Average: {_fmt(avg)}   Count: {count}   Sum: {_fmt(total)}")

    def _build_status_bar(self):
        sb = QStatusBar()
        self.setStatusBar(sb)

        self._status_label = QLabel("Ready")
        self._status_label.setMinimumWidth(70)
        sb.addWidget(self._status_label)
        # Recently opened workbooks, one click away (left side).
        from .recent_bar import RecentBar
        self._recent_bar = RecentBar(self)
        sb.addWidget(self._recent_bar, stretch=1)
        if getattr(self, "_live", None) is not None:
            sb.addPermanentWidget(self._live)

        self._progress = QProgressBar()
        self._progress.setFixedWidth(200)
        self._progress.setMaximumHeight(16)
        self._progress.hide()
        sb.addPermanentWidget(self._progress)

        # Spacer pushes summary + zoom to far right
        spacer = QWidget()
        spacer.setSizePolicy(spacer.sizePolicy())
        from PyQt5.QtWidgets import QSizePolicy
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sb.addPermanentWidget(spacer)

        # Selection summary: Average | Count | Sum (right-aligned)
        self._sum_label = QLabel("")
        self._sum_label.setMinimumWidth(300)
        self._sum_label.setStyleSheet("padding: 0 8px;")
        self._sum_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sb.addPermanentWidget(self._sum_label)

        # View buttons, zoom slider and zoom % (far right), as in Excel.
        from . import page_views
        page_views.build_status_right(self, sb)
        self._watch_tabs(self._workbook)

    def _watch_tabs(self, wb):
        """Keep the page view, the chart tabs and the Layout tab of the
        ribbon in step with the sheet tab that is open."""
        from . import chart_ribbon, layout_ribbon, page_views
        tabs = wb.tabs
        # Layout first, so leaving it for a sheet with a chart selected
        # still lands on Chart Design.
        tabs.currentChanged.connect(lambda _i: layout_ribbon.update(self))
        tabs.currentChanged.connect(lambda _i: chart_ribbon.update(self))
        tabs.currentChanged.connect(lambda _i: page_views.sync(self))

    # ── Active sheet helper ──────────────────────────────────────────
    def _active_sheet(self) -> SheetWidget:
        return self._workbook.current_sheet()

    def _active_shape_host(self):
        """The widget shapes should be inserted on / read from: the layout
        tab when it is current, otherwise the active sheet."""
        from .plot_layout import is_layout_tab
        w = self._workbook.tabs.currentWidget()
        if is_layout_tab(w):
            return w
        return self._active_sheet()

    # ── File operations ──────────────────────────────────────────────
    def _maybe_save_changes(self) -> bool:
        """If there are unsaved changes, ask the user to save/discard.

        Returns True if the caller may proceed (saved or discarded),
        False if the user cancelled.
        """
        from . import macros
        macros._commit_editor(self)       # code typed in the VBA editor
        if self._undo_stack.isClean():
            return True
        reply = QMessageBox.question(
            self, "Save Changes?",
            "You have unsaved changes.\n"
            "Do you want to save them first?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save)
        if reply == QMessageBox.Save:
            return self._save_file()
        if reply == QMessageBox.Discard:
            return True
        return False

    def _replace_workbook(self, wb):
        """Make *wb* the document, retiring the old one's =PY loops.

        The old workbook is only deleted once control is back in the
        event loop; until then a running simulation would keep ticking
        (and redrawing figures) behind the new document.
        """
        old = getattr(self, "_workbook", None)
        if old is not None:
            for sheet in old.all_sheets():
                sheet._stop_py_loops()
        self.setCentralWidget(wb)
        self._workbook = wb
        self._watch_tabs(wb)
        from . import chart_ribbon, layout_ribbon
        layout_ribbon.update(self)
        chart_ribbon.update(self)

    def _new_workbook(self):
        if not self._maybe_save_changes():
            return
        self._current_file = None
        if getattr(self, "_recent_bar", None) is not None:
            self._recent_bar.refresh()
        from . import macros
        macros.set_project(self, None)
        # Reset workbook
        wb = WorkbookWidget()
        self._replace_workbook(wb)
        self._wire_undo_to_sheets()
        self._workbook.tabs.currentChanged.connect(
            lambda: self._wire_undo_to_sheets())
        self._undo_stack.clear()
        self._update_title()
        self._status_msg("New workbook created", 3000)

    def _new_window(self):
        """Open a brand-new independent MainWindow (a fresh front end).

        The new window shares this process but has its own workbook,
        undo stack and document, like a second instance of the app.
        A module-level registry keeps a reference so the window is not
        garbage-collected when this method returns.
        """
        win = MainWindow()
        win.resize(self.size())
        pos = self.pos()
        win.move(pos.x() + 36, pos.y() + 36)
        _OPEN_WINDOWS.append(win)
        # Drop the reference once the window is closed.
        win.destroyed.connect(
            lambda _=None, w=win: _OPEN_WINDOWS.remove(w)
            if w in _OPEN_WINDOWS else None)
        win.show()
        win.raise_()
        win.activateWindow()
        return win

    def _load_example(self, builder):
        """Create a new workbook from an example builder function."""
        from PyQt5.QtWidgets import QTableWidgetItem
        sheets = builder()
        self._new_workbook()
        wb = self._workbook
        # Remove default sheets.
        while wb.tabs.count() > 0:
            wb.tabs.removeTab(0)
        for sheet_name, headers, rows in sheets:
            s = wb.add_sheet(sheet_name)
            n_cols = max(len(headers), max(
                (len(r) for r in rows), default=0)) if rows else len(headers)
            if n_cols > s.table.columnCount():
                s.table.setColumnCount(n_cols)
            s.table.blockSignals(True)
            # Write header row.
            for c, h in enumerate(headers):
                it = QTableWidgetItem(h)
                font = it.font()
                font.setBold(True)
                it.setFont(font)
                s.table.setItem(0, c, it)
                s._shadow[(0, c)] = h
            # Write data rows.
            for ri, row in enumerate(rows):
                r = ri + 1
                for c, val in enumerate(row):
                    it = QTableWidgetItem(val)
                    s.table.setItem(r, c, it)
                    s._shadow[(r, c)] = val
            s.table.blockSignals(False)
            # Evaluate formulas.
            for ri, row in enumerate(rows):
                r = ri + 1
                for c, val in enumerate(row):
                    if val.startswith("="):
                        s._on_cell_changed(r, c)
        wb._combined_tab = None
        wb.ensure_layout_tabs()
        wb.tabs.setCurrentIndex(0)
        self._status_msg("Example loaded", 3000)

    def _examples_dir(self):
        """Return the bundled examples/ folder, or None if absent.

        Resolves correctly both from source and from a frozen build."""
        from . import resources
        return resources.examples_dir()

    def _build_example_files_menu(self, parent_menu):
        """Add a 'Worked Examples' submenu listing the rich .ksheet files."""
        import os
        d = self._examples_dir()
        if not d:
            return
        files = sorted(f for f in os.listdir(d)
                       if f.lower().endswith(".ksheet"))
        if not files:
            return
        sub = parent_menu.addMenu("Worked Examples")
        for fn in files:
            label = os.path.splitext(fn)[0]
            path = os.path.join(d, fn)
            sub.addAction(
                label,
                lambda _=False, p=path: self._open_example_file(p))

    def _build_macro_examples_menu(self, parent_menu):
        """'VBA Macro Examples': workbooks with macros to run and read."""
        import os
        base = self._examples_dir()
        mdir = os.path.join(base, "macros") if base else ""
        if not os.path.isdir(mdir):
            return
        sub = parent_menu.addMenu("VBA Macro Examples")
        for fn in sorted(os.listdir(mdir)):
            if fn.lower().endswith(".ksheet"):
                sub.addAction(
                    os.path.splitext(fn)[0],
                    lambda _=False, p=os.path.join(mdir, fn):
                    self._open_example_file(p))

    def _build_python_examples_menu(self, parent_menu):
        """Add a 'Python Examples' submenu listing =PY science .ksheet files.

        Files live under examples/python/.  They may be flat or grouped in
        category sub-folders (examples/python/<category>/*.ksheet).
        """
        import os
        base = self._examples_dir()
        if not base:
            return
        pdir = os.path.join(base, "python")
        if not os.path.isdir(pdir):
            return
        flat = sorted(f for f in os.listdir(pdir)
                      if f.lower().endswith(".ksheet"))
        subcats = []
        for cat in sorted(os.listdir(pdir)):
            cdir = os.path.join(pdir, cat)
            if not os.path.isdir(cdir):
                continue
            cfiles = sorted(f for f in os.listdir(cdir)
                            if f.lower().endswith(".ksheet"))
            if cfiles:
                subcats.append((cat, cdir, cfiles))
        if not flat and not subcats:
            return
        sub = parent_menu.addMenu("Python Examples")
        for fn in flat:
            label = os.path.splitext(fn)[0]
            path = os.path.join(pdir, fn)
            sub.addAction(
                label,
                lambda _=False, p=path: self._open_example_file(p))
        for cat, cdir, cfiles in subcats:
            cm = sub.addMenu(cat)
            for fn in cfiles:
                label = os.path.splitext(fn)[0]
                path = os.path.join(cdir, fn)
                cm.addAction(
                    label,
                    lambda _=False, p=path: self._open_example_file(p))

    def _build_exercises_menu(self, parent_menu):
        """Add an 'Exercises' submenu grouped by UK undergraduate year.

        Discovers files under examples/exercises/Year N/*.ksheet.
        """
        import os
        base = self._examples_dir()
        if not base:
            return
        ex_dir = os.path.join(base, "exercises")
        if not os.path.isdir(ex_dir):
            return
        # Collect (year_label, [(name, path), ...]) preserving Year order.
        years = []
        for yr in ("Year 1", "Year 2", "Year 3", "Year 4"):
            yd = os.path.join(ex_dir, yr)
            if not os.path.isdir(yd):
                continue
            files = sorted(f for f in os.listdir(yd)
                           if f.lower().endswith(".ksheet"))
            if files:
                years.append((yr, yd, files))
        if not years:
            return
        ex_menu = parent_menu.addMenu("Exercises")
        for yr, yd, files in years:
            ym = ex_menu.addMenu(yr)
            for fn in files:
                label = os.path.splitext(fn)[0]
                path = os.path.join(yd, fn)
                ym.addAction(
                    label,
                    lambda _=False, p=path: self._open_example_file(p))

    def _build_rich_templates_menu(self, parent_menu):
        """Add rich .ksheet template submenus from examples/templates/<cat>/.

        Returns the set of category names that have rich templates, so the
        caller can de-duplicate against the programmatic builders.
        """
        import os
        base = self._examples_dir()
        rich_cats = set()
        if not base:
            return rich_cats
        tdir = os.path.join(base, "templates")
        if not os.path.isdir(tdir):
            return rich_cats
        for cat in sorted(os.listdir(tdir)):
            cdir = os.path.join(tdir, cat)
            if not os.path.isdir(cdir):
                continue
            files = sorted(f for f in os.listdir(cdir)
                           if f.lower().endswith(".ksheet"))
            if not files:
                continue
            rich_cats.add(cat)
            cm = parent_menu.addMenu(cat)
            for fn in files:
                label = os.path.splitext(fn)[0]
                path = os.path.join(cdir, fn)
                cm.addAction(
                    label,
                    lambda _=False, p=path: self._open_example_file(p))
        return rich_cats

    def _build_user_templates_menu(self, parent_menu):
        """Add a 'My Templates' submenu from the per-user templates folder.

        These are templates the user (or the AI) saved; the folder is
        writable and lives outside the read-only app bundle.
        """
        import os
        from . import resources
        tdir = resources.user_templates_dir()
        # Collect category sub-folders and any flat files.
        flat = sorted(f for f in os.listdir(tdir)
                      if f.lower().endswith(".ksheet"))
        cats = []
        for cat in sorted(os.listdir(tdir)):
            cdir = os.path.join(tdir, cat)
            if not os.path.isdir(cdir):
                continue
            cfiles = sorted(f for f in os.listdir(cdir)
                            if f.lower().endswith(".ksheet"))
            if cfiles:
                cats.append((cat, cdir, cfiles))
        if not flat and not cats:
            return
        parent_menu.addSeparator()
        sub = parent_menu.addMenu("My Templates")
        for fn in flat:
            path = os.path.join(tdir, fn)
            sub.addAction(os.path.splitext(fn)[0],
                          lambda _=False, p=path: self._open_example_file(p))
        for cat, cdir, cfiles in cats:
            cm = sub.addMenu(cat)
            for fn in cfiles:
                path = os.path.join(cdir, fn)
                cm.addAction(os.path.splitext(fn)[0],
                             lambda _=False, p=path:
                             self._open_example_file(p))

    def _open_example_file(self, path: str):
        """Open a shipped .ksheet example (guards unsaved changes)."""
        if not self._maybe_save_changes():
            return
        self._open_path(path)

    # Extensions accepted by the open dialog and drag-and-drop.
    _OPENABLE_EXTS = (".ksheet", ".csv", ".xlsx", ".xlsm")

    def _open_path(self, path: str, add_recent: bool = True) -> bool:
        """Load a file by its extension (.ksheet / .csv / .xlsx / .xlsm).
        Returns True if the extension was recognised and loaded."""
        low = path.lower()
        if low.endswith(self._OPENABLE_EXTS):
            from . import macros
            macros.set_project(self, None)   # the file brings its own
        if low.endswith(".ksheet"):
            self._load_ksheet(path)
            from . import macros
            if macros.project(self):
                macros.sync_udfs(self)
        elif low.endswith(".csv"):
            self._load_csv(path)
        elif low.endswith((".xlsx", ".xlsm")):
            self._load_excel(path)
        else:
            return False
        self._current_file = path
        from . import macro_recorder, macro_security, python_macros
        macro_security.after_open(self, path)
        python_macros.after_open(self, path)
        macro_recorder.install_shortcuts(self)
        if add_recent:
            self._add_recent(path)
        self._update_title()
        return True

    def _open_file(self):
        if not self._maybe_save_changes():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", "",
            "KherveSheet (*.ksheet);;"
            "CSV Files (*.csv);;Excel Files (*.xlsx *.xlsm);;"
            "All Files (*)")
        if not path:
            return
        self._open_path(path)

    def _save_file(self) -> bool:
        from . import vba_events
        if vba_events.run(self, "BeforeSave", cancel=True,
                          args=lambda app, _n: [False]):
            return False
        return self._save_file_now()

    def _save_file_now(self) -> bool:
        if self._current_file:
            low = self._current_file.lower()
            if low.endswith(".ksheet"):
                self._save_to_ksheet(self._current_file)
            elif low.endswith(".csv"):
                self._save_to_csv(self._current_file)
            else:
                # Imported Excel (or anything else): overwriting the
                # original would corrupt it — redirect to Save As with
                # a .ksheet name suggested alongside the source file.
                return self._save_file_as()
            self._undo_stack.setClean()
            return True
        return self._save_file_as()

    def _save_file_as(self) -> bool:
        suggested = ""
        if self._current_file:
            suggested = os.path.splitext(self._current_file)[0] + ".ksheet"
        path, chosen_filter = QFileDialog.getSaveFileName(
            self, "Save As", suggested,
            "KherveSheet (*.ksheet);;"
            "CSV Files (*.csv);;All Files (*)")
        if not path:
            return False
        if not path.lower().endswith((".ksheet", ".csv")):
            path += ".csv" if "CSV" in chosen_filter else ".ksheet"
        if path.lower().endswith(".csv"):
            self._save_to_csv(path)
        else:
            self._save_to_ksheet(path)
        self._current_file = path
        self._add_recent(path)
        self._update_title()
        self._undo_stack.setClean()
        return True

    def closeEvent(self, event):
        """Prompt to save unsaved changes before closing."""
        from . import vba_events
        if vba_events.run(self, "BeforeClose", cancel=True):
            event.ignore()
            return
        if not self._maybe_save_changes():
            event.ignore()
            return
        from .vba_forms import close_all
        close_all(self)
        if hasattr(self, '_ai_dock'):
            self._ai_dock._backend.shutdown()
        if getattr(self, "_mcp_bridge", None) is not None:
            self._mcp_bridge.stop()
        event.accept()

    # ── Drag-and-drop file opening ───────────────────────────────────
    def _dropped_openable_paths(self, mime):
        """Local file paths in a drop whose extension we can open."""
        if not mime.hasUrls():
            return []
        paths = []
        for url in mime.urls():
            p = url.toLocalFile()
            if p and p.lower().endswith(self._OPENABLE_EXTS):
                paths.append(p)
        return paths

    def dragEnterEvent(self, event):
        if self._dropped_openable_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._dropped_openable_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = self._dropped_openable_paths(event.mimeData())
        if not paths:
            event.ignore()
            return
        event.acceptProposedAction()
        # Open the first dropped file in this window (after the usual
        # unsaved-changes prompt); open any extras in new windows so
        # nothing is silently discarded.
        if not self._maybe_save_changes():
            return
        self._open_path(paths[0])
        for extra in paths[1:]:
            try:
                win = MainWindow()
                win.show()
                win._open_path(extra)
            except Exception:
                pass

    def _import_text(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Text / CSV", "",
            "Text Files (*.csv *.tsv *.txt *.dat *.ascii *.asc);;"
            "All Files (*)")
        if not path:
            return
        from .text_import_dialog import TextImportDialog
        rows, has_header, as_text, ok = TextImportDialog.get_import_data(
            path, self)
        if not ok or not rows:
            return
        self._load_parsed_rows(rows, has_header, as_text)
        self._add_recent(path)
        self._status_msg(
            f"Imported {len(rows)} rows from {os.path.basename(path)}", 5000)

    def _load_parsed_rows(self, rows, has_header, as_text):
        """Load pre-parsed rows into the active sheet."""
        sheet = self._active_sheet()
        if not sheet:
            return
        sheet.clear_all_data()
        from PyQt5.QtWidgets import QTableWidgetItem

        data_start = 1 if has_header else 0
        data = rows[data_start:]
        if not data and not has_header:
            return
        n_cols = max(26, max(len(r) for r in rows))
        n_rows = len(data)

        sheet.table.blockSignals(True)
        sheet.table.setColumnCount(n_cols)
        sheet.table.setRowCount(n_rows)
        sheet._refresh_headers()

        self._show_progress(True)
        for i, row in enumerate(data):
            self._progress.setValue(int(100 * i / max(1, n_rows)))
            QApplication.processEvents()
            for j, val in enumerate(row):
                if not as_text:
                    # Try to preserve numeric types for the cell
                    try:
                        float(val)
                    except (ValueError, TypeError):
                        pass
                sheet.table.setItem(i, j, QTableWidgetItem(val))
                sheet._shadow[(i, j)] = val
        sheet.table.blockSignals(False)
        self._show_progress(False)

    def _import_excel(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Excel", "", "Excel Files (*.xlsx *.xls)")
        if path:
            self._load_excel(path)
            self._add_recent(path)

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", "", "CSV Files (*.csv)")
        if path:
            self._save_to_csv(path)

    def _export_excel(self):
        from . import macros
        has_macros = bool(macros.project(self))
        filters = ("Excel Macro-Enabled Workbook (*.xlsm);;"
                   "Excel Workbook (*.xlsx)" if has_macros else
                   "Excel Workbook (*.xlsx);;"
                   "Excel Macro-Enabled Workbook (*.xlsm)")
        path, chosen = QFileDialog.getSaveFileName(
            self, "Export Excel", "", filters)
        if not path:
            return
        if not path.lower().endswith((".xlsx", ".xlsm")):
            path += ".xlsm" if "xlsm" in chosen else ".xlsx"
        if has_macros and path.lower().endswith(".xlsx"):
            # Excel's own warning: a plain workbook cannot hold macros.
            ans = QMessageBox.question(
                self, "Export Excel",
                "This workbook has macros, which an .xlsx file cannot "
                "keep.\n\nSave it as a macro-enabled workbook (.xlsm) "
                "instead?", QMessageBox.Yes | QMessageBox.No |
                QMessageBox.Cancel, QMessageBox.Yes)
            if ans == QMessageBox.Cancel:
                return
            if ans == QMessageBox.Yes:
                path = path[:-5] + ".xlsm"
        self._save_to_excel(path)

    # ── CSV I/O ──────────────────────────────────────────────────────
    def _load_csv(self, path: str):
        sheet = self._active_sheet()
        if not sheet:
            return
        sheet.clear_all_data()
        self._show_progress(True)
        try:
            with open(path, newline='', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)
            if not rows:
                return

            n_cols = max(len(r) for r in rows)
            n_rows = len(rows)

            sheet.table.blockSignals(True)
            sheet.table.setColumnCount(n_cols)
            sheet.table.setRowCount(n_rows)
            sheet._refresh_headers()

            from PyQt5.QtWidgets import QTableWidgetItem
            for i, row in enumerate(rows):
                self._progress.setValue(int(100 * i / n_rows))
                QApplication.processEvents()
                for j, val in enumerate(row):
                    sheet.table.setItem(i, j, QTableWidgetItem(val))
                    sheet._shadow[(i, j)] = val
            sheet.table.blockSignals(False)

            self._status_msg(
                f"Loaded {n_rows} rows × {n_cols} columns from {path}",
                5000)
        except Exception as e:
            QMessageBox.warning(self, "Import Error", str(e))
        finally:
            self._show_progress(False)

    def _save_to_csv(self, path: str):
        sheet = self._active_sheet()
        if not sheet:
            return
        self._show_progress(True, "Saving…")
        try:
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                for r in range(sheet.row_count()):
                    self._progress.setValue(
                        int(100 * r / max(1, sheet.row_count())))
                    row = []
                    for c in range(sheet.column_count()):
                        it = sheet.table.item(r, c)
                        row.append(it.text() if it else "")
                    writer.writerow(row)
            self._status_msg(f"Saved to {path}", 5000)
        except Exception as e:
            QMessageBox.warning(self, "Save Error", str(e))
        finally:
            self._show_progress(False)

    # ── Excel I/O ────────────────────────────────────────────────────
    def _load_excel(self, path: str):
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            QMessageBox.warning(
                self, "Missing Library",
                "openpyxl is required for Excel import.\n"
                "Install with: pip install openpyxl")
            return
        self._show_progress(True)
        try:
            from .excel_import import load_xlsx
            n = load_xlsx(self, path)
            self._status_msg(f"Loaded {n} sheet(s) from {path}", 5000)
            # VBA macros come along (read, never run on opening).
            from . import macros
            from .core.vba.extract import codenames_from_package
            macros.load_from_excel(self, path, codenames_from_package(path))
        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.warning(self, "Import Error", str(e))
        finally:
            self._show_progress(False)

    def _save_to_excel(self, path: str):
        from .overlay_scroll import at_origin
        with at_origin(self._workbook):
            return self._save_to_excel_now(path)

    def _save_to_excel_now(self, path: str):
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            QMessageBox.warning(
                self, "Missing Library",
                "openpyxl is required for Excel export.\n"
                "Install with: pip install openpyxl")
            return
        self._show_progress(True, "Saving…")
        try:
            from .excel_export import export_workbook
            export_workbook(
                self._workbook, path,
                progress_cb=self._progress.setValue,
                process_events=QApplication.processEvents)
            if path.lower().endswith(".xlsm"):
                from . import macros
                macros.write_to_xlsm(self, path)
                from . import macro_security
                macro_security.saved(self, path)
            self._status_msg(f"Exported to {path}", 5000)
        except Exception as e:
            QMessageBox.warning(self, "Export Error", str(e))
        finally:
            self._show_progress(False)

    # ── KherveSheet native HDF5 I/O ────────────────────────────────
    def _save_to_ksheet(self, path: str):
        from .overlay_scroll import at_origin
        with at_origin(self._workbook):
            return self._save_to_ksheet_now(path)

    def _save_to_ksheet_now(self, path: str):
        h5py = _import_h5py(self)
        if h5py is None:
            return
        import json
        import numpy as np
        self._show_progress(True, "Saving…")
        try:
            wb = self._workbook
            with h5py.File(path, 'w') as f:
                from .sheet import SheetWidget
                sheet_tabs = [si for si in range(wb.tabs.count())
                              if isinstance(wb.tabs.widget(si), SheetWidget)]
                f.attrs['format'] = 'ksheet'
                f.attrs['version'] = 1
                f.attrs['sheet_count'] = len(sheet_tabs)

                # The workbook's VBA macros (code only; run on request).
                from . import macros
                proj = macros.project(self)
                if proj.modules:
                    f.attrs['vba_project'] = json.dumps(proj.to_dict())
                if wb.defined_names:
                    from .core.names import to_list
                    f.attrs['defined_names'] = json.dumps(
                        to_list(wb.defined_names))
                # … and its Python modules (shared code, Python macros).
                from . import python_macros
                py_mods = python_macros.to_save(self)
                if py_mods:
                    f.attrs['py_modules'] = json.dumps(py_mods)
                # Orientation, paper, margins and fit print with the file.
                if getattr(self, '_page_setup_state', None):
                    try:
                        f.attrs['page_setup'] = json.dumps(
                            self._page_setup_state)
                    except Exception:
                        pass
                ct = getattr(wb, '_combined_tab', None)
                if ct is not None:
                    try:
                        f.attrs['layout_settings'] = json.dumps(
                            ct.get_settings())
                    except Exception:
                        pass

                for out_i, si in enumerate(sheet_tabs):
                    sheet = wb.tabs.widget(si)
                    name = wb.tabs.tabText(si)
                    sg = f.create_group(f"sheet_{out_i}")
                    sg.attrs['name'] = name
                    sg.attrs['rows'] = sheet.row_count()
                    sg.attrs['cols'] = sheet.column_count()

                    # Grid data as a flat string array.
                    n_rows = sheet.row_count()
                    n_cols = sheet.column_count()
                    data = []
                    formulas = sheet._cell_formulas
                    for r in range(n_rows):
                        self._progress.setValue(
                            int(100 * (si * n_rows + r)
                                / max(1, wb.tabs.count() * n_rows)))
                        QApplication.processEvents()
                        for c in range(n_cols):
                            # Save formula text if cell has one,
                            # otherwise save display value.
                            fm = formulas.get((r, c))
                            if fm:
                                data.append(fm)
                            else:
                                it = sheet.table.item(r, c)
                                data.append(it.text() if it else "")
                    dt = h5py.string_dtype()
                    sg.create_dataset("cells", data=data, dtype=dt)

                    # Cell formats (fill + borders).
                    from .cellformat import formats_to_json
                    fmt_json = formats_to_json(sheet._cell_formats)
                    if fmt_json:
                        sg.attrs['cell_formats'] = fmt_json

                    # Merged cells.
                    if sheet._merged_ranges:
                        sg.attrs['merged_ranges'] = json.dumps(
                            sheet._merged_ranges)

                    # Column designations.
                    if sheet._col_designations:
                        sg.attrs['col_designations'] = json.dumps(
                            {str(k): v
                             for k, v in sheet._col_designations.items()})

                    # Print area and row heights that differ from the
                    # default (a row made taller or shorter by hand).
                    pa = getattr(sheet, '_print_area', None)
                    if pa:
                        sg.attrs['print_area'] = json.dumps(list(pa))
                    t = sheet.table
                    dflt = t.verticalHeader().defaultSectionSize()
                    rh = {str(r): t.rowHeight(r)
                          for r in range(t.rowCount())
                          if not t.isRowHidden(r)
                          and t.rowHeight(r) != dflt}
                    if rh:
                        sg.attrs['row_heights'] = json.dumps(rh)

                    # Column number formats.
                    if sheet._col_formats:
                        sg.attrs['col_formats'] = json.dumps(
                            {str(k): v
                             for k, v in sheet._col_formats.items()})

                    # Insert-ops metadata (notes, links, dropdowns).
                    from .insert_ops import save_insert_data
                    iops_json = save_insert_data(sheet)
                    if iops_json:
                        sg.attrs['insert_ops'] = iops_json

                    # Python loop (auto-refresh) intervals.
                    loops = getattr(sheet, "_py_loops", None)
                    if loops:
                        sg.attrs['py_loops'] = json.dumps(
                            {f"{r},{c}": int(s) for (r, c), s in loops.items()})

                    # Column widths.
                    widths = [sheet.table.columnWidth(c)
                              for c in range(n_cols)]
                    sg.create_dataset("col_widths", data=widths)

                    # Charts.
                    charts = getattr(sheet, '_charts', [])
                    sg.attrs['chart_count'] = len(charts)
                    for ci, chart in enumerate(charts):
                        cg = sg.create_group(f"chart_{ci}")
                        d = chart.to_dict()
                        cg.attrs['pos_x'] = d['pos_x']
                        cg.attrs['pos_y'] = d['pos_y']
                        cg.attrs['width'] = d['width']
                        cg.attrs['height'] = d['height']
                        cg.attrs['title'] = d.get('title', '')
                        cg.attrs['xlabel'] = d.get('xlabel', 'X')
                        cg.attrs['ylabel'] = d.get('ylabel', 'Y')
                        cg.attrs['xscale'] = d.get('xscale', 'linear')
                        cg.attrs['yscale'] = d.get('yscale', 'linear')
                        cg.attrs['grid'] = d.get('grid', False)
                        cg.attrs['series_count'] = len(d['series'])
                        # Axis properties (full dialog state).
                        if d.get('axis_props'):
                            ap = d['axis_props']
                            for _dir, st in ap.items():
                                if isinstance(st, dict):
                                    for k, v in list(st.items()):
                                        if hasattr(v, 'item'):
                                            st[k] = v.item()
                            cg.attrs['axis_props'] = json.dumps(ap)
                        # General (figure-level) properties.
                        if d.get('general_props'):
                            cg.attrs['general_props'] = json.dumps(
                                d['general_props'])
                        # Secondary labels.
                        cg.attrs['top_label'] = d.get(
                            'top_label', '')
                        cg.attrs['right_label'] = d.get(
                            'right_label', '')
                        # Source column mapping.
                        if d.get('x_col') is not None:
                            cg.attrs['x_col'] = d['x_col']
                        if d.get('y_cols'):
                            cg.attrs['y_cols'] = json.dumps(
                                d['y_cols'])
                        if d.get('cat_labels'):
                            cg.attrs['cat_labels'] = json.dumps(
                                d['cat_labels'])
                        if d.get('time_x'):
                            cg.attrs['time_x'] = True
                        # Legend properties.
                        cg.attrs['legend_visible'] = d.get(
                            'legend_visible', True)
                        if d.get('legend_font'):
                            cg.attrs['legend_font'] = d['legend_font']
                        cg.attrs['legend_size'] = d.get(
                            'legend_size', 8)
                        if d.get('legend_props'):
                            cg.attrs['legend_props'] = json.dumps(
                                d['legend_props'])
                        # Bar chart config.
                        if d.get('bar_config'):
                            cg.attrs['bar_config'] = json.dumps(
                                d['bar_config'])
                        # Pie chart config.
                        if d.get('pie_config'):
                            cg.attrs['pie_config'] = json.dumps(
                                d['pie_config'])
                        # Heatmap config.
                        if d.get('heatmap_config'):
                            cg.attrs['heatmap_config'] = json.dumps(
                                d['heatmap_config'])
                        # 3D Surface config.
                        if d.get('surface3d_config'):
                            cg.attrs['surface3d_config'] = json.dumps(
                                d['surface3d_config'])
                        # Trendlines.
                        if d.get('trendlines'):
                            cg.attrs['trendlines'] = json.dumps(
                                d['trendlines'])
                        # Annotations.
                        if d.get('annotations'):
                            cg.attrs['annotations'] = json.dumps(
                                d['annotations'])
                        # Everything else the chart has (style preset,
                        # z axis, colour bars…), so a key added to
                        # to_dict() later is kept without a change here.
                        rest = {k: v for k, v in d.items()
                                if k not in _CHART_ATTR_KEYS}
                        if rest:
                            cg.attrs['rest'] = json.dumps(
                                rest, default=_json_plain)
                        for ki, s in enumerate(d['series']):
                            srg = cg.create_group(f"series_{ki}")
                            srg.create_dataset("x", data=s['x'])
                            srg.create_dataset("y", data=s['y'])
                            srg.attrs['label'] = s['label']
                            srg.attrs['plot_type'] = s['plot_type']
                            # All extra visual / fill properties.
                            _skip = {'x', 'y', 'label', 'plot_type'}
                            props = {}
                            for k, v in s.items():
                                if k in _skip:
                                    continue
                                # Convert numpy scalars to Python.
                                if hasattr(v, 'item'):
                                    v = v.item()
                                if isinstance(v, (str, int, float,
                                                  bool, type(None),
                                                  dict, list, tuple)) \
                                        or hasattr(v, 'tolist'):
                                    props[k] = v
                            if props:
                                srg.attrs['props'] = json.dumps(
                                    props, default=_json_plain)

                    # Images.
                    images = getattr(sheet, '_images', [])
                    sg.attrs['image_count'] = len(images)
                    for ii, img in enumerate(images):
                        ig = sg.create_group(f"image_{ii}")
                        d = img.to_dict()
                        ig.attrs['pos_x'] = d['pos_x']
                        ig.attrs['pos_y'] = d['pos_y']
                        ig.attrs['width'] = d['width']
                        ig.attrs['height'] = d['height']
                        # Crop and colour filter metadata.
                        if 'crop' in d:
                            ig.attrs['crop'] = json.dumps(d['crop'])
                        if d.get('hue_shift', 0) != 0:
                            ig.attrs['hue_shift'] = d['hue_shift']
                        if d.get('saturation', 0) != 0:
                            ig.attrs['saturation'] = d['saturation']
                        if d.get('brightness', 0) != 0:
                            ig.attrs['brightness'] = d['brightness']
                        if not d.get('keep_aspect_ratio', True):
                            ig.attrs['keep_aspect_ratio'] = False
                        if d.get('group_id') is not None:
                            ig.attrs['group_id'] = int(d['group_id'])
                        # A =PY cell's plot: its cell, so a re-run after
                        # opening replaces it instead of adding another.
                        for (pr, pc), pimg in getattr(
                                sheet, '_py_figures', {}).items():
                            if pimg is img:
                                ig.attrs['py_cell'] = json.dumps([pr, pc])
                        # Store PNG data as raw bytes (uint8 array
                        # to avoid VLEN string null-byte issues).
                        import base64
                        raw = base64.b64decode(d['data'])
                        ig.create_dataset(
                            "png_data",
                            data=np.frombuffer(raw, dtype=np.uint8))

                    # Shapes.
                    shapes = getattr(sheet, '_shapes', [])
                    sg.attrs['shape_count'] = len(shapes)
                    for si2, shp in enumerate(shapes):
                        shg = sg.create_group(f"shape_{si2}")
                        shg.attrs['data'] = json.dumps(shp.to_dict())

                    # Equations.
                    equations = getattr(sheet, '_equations', [])
                    sg.attrs['equation_count'] = len(equations)
                    for ei2, eqn in enumerate(equations):
                        eqg = sg.create_group(f"equation_{ei2}")
                        eqg.attrs['data'] = json.dumps(eqn.to_dict())

                    # Solver configuration.
                    solver_cfg = getattr(sheet, '_solver_config', {})
                    if solver_cfg:
                        sg.attrs['solver_config'] = json.dumps(solver_cfg)

                    # Curve Fitting configuration (peaks, ranges, etc.).
                    fit_cfg = getattr(sheet, '_fit_config', {})
                    if fit_cfg:
                        sg.attrs['fit_config'] = json.dumps(fit_cfg)

            self._status_msg(f"Saved to {path}", 5000)
            from . import macro_security
            macro_security.saved(self, path)
            # Auto-commit for version history.
            self._auto_commit(path)
        except Exception as e:
            QMessageBox.warning(self, "Save Error", str(e))
        finally:
            self._show_progress(False)

    def _auto_commit(self, path: str):
        """Commit the saved file to its own isolated version repo."""
        from . import git_backend
        if not git_backend.is_available():
            return
        import shutil
        from pathlib import Path
        p = Path(path)
        repo_dir = p.parent / ".ksheet_versions" / p.stem
        repo_dir.mkdir(parents=True, exist_ok=True)
        # Copy the saved file into the version repo.
        shutil.copy2(str(p), str(repo_dir / p.name))
        git_backend.commit_all(repo_dir, file_stem=p.stem)

    def _confirm_python_trust(self, path: str) -> bool:
        """Ask once per session whether to run a file's Python (=PY) cells.

        Opening a workbook authored elsewhere must not silently execute the
        code it carries.  The user's choice is remembered per file path for
        the rest of the session.
        """
        trusted = getattr(self, "_trusted_py_paths", None)
        if trusted is None:
            trusted = self._trusted_py_paths = set()
        if path in trusted:
            return True
        # Shipped example files travel with the app — trust them implicitly.
        ex_dir = self._examples_dir()
        if ex_dir and os.path.abspath(path).startswith(os.path.abspath(ex_dir)):
            return True
        # A tool call (MCP / AI chat) must never block on a modal the
        # user may not be watching: leave the cells unrun and say so.
        if getattr(self, "_headless_open", False):
            self._python_left_unrun = True
            return False
        from PyQt5.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self, "Python in workbook",
            "This workbook contains Python (=PY) cells.\n\n"
            "Python cells run real code on your computer.  Only run them "
            "if you trust the source of this file.\n\nRun the Python cells?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            trusted.add(path)
            return True
        return False

    def _load_ksheet(self, path: str):
        h5py = _import_h5py(self)
        if h5py is None:
            return
        import json
        import numpy as np
        self._show_progress(True)
        try:
            with h5py.File(path, 'r') as f:
                if f.attrs.get('format') != 'ksheet':
                    QMessageBox.warning(
                        self, "Format Error",
                        "Not a valid .ksheet file.")
                    return

                sheet_count = int(f.attrs['sheet_count'])
                vba_raw = f.attrs.get('vba_project')
                if vba_raw is not None:
                    from . import macros
                    try:
                        macros.set_project(self, macros.MacroProject.from_dict(
                            json.loads(vba_raw.decode('utf-8')
                                       if isinstance(vba_raw, bytes)
                                       else vba_raw)))
                    except (ValueError, TypeError):
                        pass
                from .core.names import from_list
                nm = f.attrs.get('defined_names')
                names = from_list(json.loads(
                    nm.decode('utf-8') if isinstance(nm, bytes) else nm)
                    if nm is not None else ())
                py_raw = f.attrs.get('py_modules')
                if py_raw is not None:
                    from . import python_macros
                    try:
                        python_macros.load(self, json.loads(
                            py_raw.decode('utf-8')
                            if isinstance(py_raw, bytes) else py_raw))
                    except (ValueError, TypeError):
                        pass
                ps_raw = f.attrs.get('page_setup')
                page_setup = {}
                if ps_raw is not None:
                    try:
                        page_setup = json.loads(
                            ps_raw.decode('utf-8')
                            if isinstance(ps_raw, bytes) else ps_raw)
                    except Exception:
                        page_setup = {}
                layout_settings = None
                ls_raw = f.attrs.get('layout_settings')
                if ls_raw is not None:
                    if isinstance(ls_raw, bytes):
                        ls_raw = ls_raw.decode('utf-8')
                    try:
                        layout_settings = json.loads(ls_raw)
                    except Exception:
                        layout_settings = None

                # Create fresh workbook.
                wb = WorkbookWidget()
                wb.defined_names.update(names)
                # Remove default sheets.
                while wb.tabs.count():
                    w = wb.tabs.widget(0)
                    wb.tabs.removeTab(0)
                    w.deleteLater()

                from PyQt5.QtWidgets import QTableWidgetItem

                for si in range(sheet_count):
                    sheet_key = f"sheet_{si}"
                    if sheet_key not in f:
                        continue
                    sg = f[sheet_key]
                    name = sg.attrs['name']
                    n_rows = int(sg.attrs['rows'])
                    n_cols = int(sg.attrs['cols'])

                    sheet = wb.add_sheet(name)
                    sheet.table.blockSignals(True)
                    sheet.table.setRowCount(n_rows)
                    sheet.table.setColumnCount(n_cols)
                    sheet._refresh_headers()

                    # Restore cells — first pass: load values and
                    # record formulas for a second evaluation pass.
                    cells = sg["cells"][:]
                    pending_formulas = []
                    pending_python = []
                    idx = 0
                    for r in range(n_rows):
                        self._progress.setValue(
                            int(100 * (si * n_rows + r)
                                / max(1, sheet_count * n_rows)))
                        QApplication.processEvents()
                        for c in range(n_cols):
                            val = cells[idx]
                            if isinstance(val, bytes):
                                val = val.decode('utf-8')
                            if val:
                                if is_python_source(val):
                                    # =PY cell: store source, defer to the
                                    # trust-gated row-major pass below.
                                    sheet._cell_formulas[(r, c)] = val
                                    sheet.table.setItem(
                                        r, c, QTableWidgetItem(""))
                                    pending_python.append((r, c, val))
                                elif val.startswith("="):
                                    # Store formula; set placeholder.
                                    sheet._cell_formulas[(r, c)] = val
                                    sheet.table.setItem(
                                        r, c, QTableWidgetItem(""))
                                    pending_formulas.append((r, c, val))
                                else:
                                    sheet.table.setItem(
                                        r, c, QTableWidgetItem(val))
                                    sheet._shadow[(r, c)] = val
                            idx += 1
                    # Second pass: evaluate formulas now that all
                    # plain values are in place, and register deps.
                    # Run twice so formulas referencing other formula
                    # cells (e.g. max(E) where E has formulas) pick
                    # up results from the first pass.
                    for _pass in range(2):
                        for r, c, formula in pending_formulas:
                            if _pass == 0:
                                sheet._register_deps(r, c, formula)
                            result = sheet._evaluate_formula(
                                formula, r, c)
                            it = sheet.table.item(r, c)
                            if it:
                                it.setText(str(result))
                            sheet._shadow[(r, c)] = str(result)
                            sheet._remember_value(r, c, str(result),
                                                  sheet._last_raw)

                    # Python (=PY) cells: run in row-major order (so earlier
                    # defs precede later uses), but only if the user trusts
                    # this file — opening a workbook must not silently run
                    # code it carries.
                    trusted = (self._confirm_python_trust(path)
                               if pending_python else False)
                    if trusted:
                        # the file's Python modules run before its cells
                        from . import python_macros
                        python_macros.load_on_open(self, sheet)
                    if pending_python and trusted:
                        for r, c, src in pending_python:
                            sheet._register_py_deps(r, c, src)
                            display = sheet._evaluate_python(src, r, c)
                            it = sheet.table.item(r, c)
                            if it:
                                it.setText(display)
                            sheet._shadow[(r, c)] = display
                        # Re-evaluate formulas once more so any that call a
                        # Python UDF (=MYFUNC(...)) pick up its definition.
                        for r, c, formula in pending_formulas:
                            result = sheet._evaluate_formula(formula, r, c)
                            it = sheet.table.item(r, c)
                            if it:
                                it.setText(str(result))
                            sheet._shadow[(r, c)] = str(result)
                            sheet._remember_value(r, c, str(result),
                                                  sheet._last_raw)
                    elif pending_python:
                        # Not trusted: show the source, do not execute.
                        for r, c, src in pending_python:
                            it = sheet.table.item(r, c)
                            if it:
                                it.setText("⟨Python — not run⟩")
                            sheet._shadow[(r, c)] = "⟨Python — not run⟩"

                    # Restore Python auto-refresh loop intervals; only
                    # start ticking them on a trusted workbook.
                    loops_json = sg.attrs.get('py_loops')
                    if isinstance(loops_json, bytes):
                        loops_json = loops_json.decode('utf-8')
                    if loops_json:
                        try:
                            for k, sv in json.loads(loops_json).items():
                                rr, cc = (int(x) for x in k.split(','))
                                sheet._py_loops[(rr, cc)] = int(sv)
                        except Exception:
                            pass
                        if trusted:
                            sheet._start_py_loops()
                    # NB: keep table signals blocked through the
                    # designation / insert-ops / cell-format restore
                    # below.  Those steps mutate items (setBackground,
                    # setFont, link styling), and an unblocked
                    # itemChanged would fire _on_cell_changed, which
                    # deletes the formula of any cell whose displayed
                    # text is a computed value — silently wiping every
                    # formatted formula cell.  Unblock only afterwards.

                    # Column designations.
                    desig_json = sg.attrs.get('col_designations', '')
                    if desig_json:
                        d = json.loads(desig_json)
                        sheet._col_designations = {
                            int(k): v for k, v in d.items()}
                        sheet._refresh_headers()

                    # Column number formats.
                    cf_json = sg.attrs.get('col_formats', '')
                    if isinstance(cf_json, bytes):
                        cf_json = cf_json.decode('utf-8')
                    if cf_json:
                        sheet._col_formats.update(
                            {int(k): v
                             for k, v in json.loads(cf_json).items()})

                    # Insert-ops metadata (notes, links, dropdowns).
                    iops_json = sg.attrs.get('insert_ops', '')
                    if isinstance(iops_json, bytes):
                        iops_json = iops_json.decode('utf-8')
                    if iops_json:
                        from .insert_ops import load_insert_data
                        load_insert_data(sheet, iops_json)

                    # Cell formats (fill, borders, font).
                    fmt_json = sg.attrs.get('cell_formats', '')
                    if isinstance(fmt_json, bytes):
                        fmt_json = fmt_json.decode('utf-8')
                    if fmt_json:
                        from .cellformat import formats_from_json
                        sheet._cell_formats.update(
                            formats_from_json(fmt_json))
                        from PyQt5.QtWidgets import QTableWidgetItem
                        from PyQt5.QtGui import QFont, QBrush
                        for (fr, fc), cf in sheet._cell_formats.items():
                            it = sheet.table.item(fr, fc)
                            if it is None:
                                it = QTableWidgetItem("")
                                sheet.table.setItem(fr, fc, it)
                            if cf.bg_color:
                                it.setBackground(QColor(cf.bg_color))
                            if cf.font_color:
                                it.setForeground(QColor(cf.font_color))
                            if cf.alignment is not None:
                                it.setTextAlignment(cf.alignment)
                            # Font properties.
                            need_font = (cf.bold is not None
                                         or cf.italic is not None
                                         or cf.underline is not None
                                         or cf.font_family is not None
                                         or cf.font_size is not None)
                            if need_font:
                                ft = it.font()
                                if cf.bold is not None:
                                    ft.setBold(cf.bold)
                                if cf.italic is not None:
                                    ft.setItalic(cf.italic)
                                if cf.underline is not None:
                                    ft.setUnderline(cf.underline)
                                if cf.font_family is not None:
                                    ft.setFamily(cf.font_family)
                                if cf.font_size is not None:
                                    ft.setPointSizeF(cf.font_size)
                                it.setFont(ft)
                            if cf.wrap_text:
                                flags = it.flags()
                                flags |= Qt.TextWordWrap
                                it.setFlags(flags)
                                sheet.table.resizeRowToContents(fr)

                    # Item mutations (formulas eval + format restore) are
                    # done; safe to re-enable change signals now.
                    sheet.table.blockSignals(False)

                    # Formula results again, now through the cell's
                    # number format as a live edit shows them (the first
                    # passes ran before the formats were back).
                    for r, c, _f in pending_formulas:
                        sheet._reeval_formula_cell(r, c)

                    pa = sg.attrs.get('print_area', '')
                    if isinstance(pa, bytes):
                        pa = pa.decode('utf-8')
                    if pa:
                        sheet._print_area = tuple(json.loads(pa))
                    rh = sg.attrs.get('row_heights', '')
                    if isinstance(rh, bytes):
                        rh = rh.decode('utf-8')
                    for r, h in (json.loads(rh) if rh else {}).items():
                        sheet.table.setRowHeight(int(r), int(h))

                    # Column widths.
                    if "col_widths" in sg:
                        widths = sg["col_widths"][:]
                        for c, w in enumerate(widths):
                            sheet.table.setColumnWidth(c, int(w))

                    # Merged cells.
                    mr_json = sg.attrs.get('merged_ranges', '')
                    if mr_json:
                        spans = json.loads(mr_json)
                        sheet._merged_ranges = [
                            tuple(s) for s in spans]
                        for (mr, mc, rs, cs) in sheet._merged_ranges:
                            sheet.table.setSpan(mr, mc, rs, cs)

                    # Collect chart data (defer creation until after
                    # the workbook is installed as central widget so
                    # the viewport is part of a visible window —
                    # matplotlib crashes if the parent is off-screen).
                    chart_count = int(sg.attrs.get('chart_count', 0))
                    deferred_charts = []
                    for ci in range(chart_count):
                        cg = sg[f"chart_{ci}"]
                        series_count = int(
                            cg.attrs['series_count'])
                        series = []
                        for ki in range(series_count):
                            srg = cg[f"series_{ki}"]
                            sd = {
                                "x": list(srg["x"][:]),
                                "y": list(srg["y"][:]),
                                "label": srg.attrs['label'],
                                "plot_type": srg.attrs[
                                    'plot_type'],
                            }
                            # Restore visual / fill properties.
                            props_json = srg.attrs.get(
                                'props', '')
                            if props_json:
                                sd.update(json.loads(props_json))
                            series.append(sd)
                        cd = {
                            "series": series,
                            "pos_x": int(cg.attrs['pos_x']),
                            "pos_y": int(cg.attrs['pos_y']),
                            "width": int(cg.attrs['width']),
                            "height": int(cg.attrs['height']),
                            "title": cg.attrs.get('title', ''),
                            "xlabel": cg.attrs.get(
                                'xlabel', 'X'),
                            "ylabel": cg.attrs.get(
                                'ylabel', 'Y'),
                            "xscale": cg.attrs.get(
                                'xscale', 'linear'),
                            "yscale": cg.attrs.get(
                                'yscale', 'linear'),
                            "grid": bool(cg.attrs.get(
                                'grid', False)),
                            "top_label": cg.attrs.get(
                                'top_label', ''),
                            "right_label": cg.attrs.get(
                                'right_label', ''),
                        }
                        # Legend properties.
                        cd["legend_visible"] = bool(
                            cg.attrs.get('legend_visible', True))
                        lf = cg.attrs.get('legend_font', '')
                        if lf:
                            cd["legend_font"] = (lf.decode('utf-8')
                                                 if isinstance(lf, bytes)
                                                 else lf)
                        cd["legend_size"] = int(
                            cg.attrs.get('legend_size', 8))
                        lp_json = cg.attrs.get('legend_props', '')
                        if isinstance(lp_json, bytes):
                            lp_json = lp_json.decode('utf-8')
                        if lp_json:
                            cd["legend_props"] = json.loads(lp_json)
                        # Axis properties (full dialog state).
                        ap_json = cg.attrs.get('axis_props', '')
                        if ap_json:
                            cd["axis_props"] = json.loads(ap_json)
                        # General (figure-level) properties.
                        gp_json = cg.attrs.get('general_props', '')
                        if isinstance(gp_json, bytes):
                            gp_json = gp_json.decode('utf-8')
                        if gp_json:
                            cd["general_props"] = json.loads(gp_json)
                        # Source column mapping.
                        if 'x_col' in cg.attrs:
                            cd["x_col"] = int(cg.attrs['x_col'])
                        yc_json = cg.attrs.get('y_cols', '')
                        if yc_json:
                            cd["y_cols"] = json.loads(yc_json)
                        cl_json = cg.attrs.get('cat_labels', '')
                        if isinstance(cl_json, bytes):
                            cl_json = cl_json.decode('utf-8')
                        if cl_json:
                            cd["cat_labels"] = json.loads(cl_json)
                        if cg.attrs.get('time_x', False):
                            cd["time_x"] = True
                        # Bar chart config.
                        bc_json = cg.attrs.get('bar_config', '')
                        if isinstance(bc_json, bytes):
                            bc_json = bc_json.decode('utf-8')
                        if bc_json:
                            cd["bar_config"] = json.loads(bc_json)
                        # Pie chart config.
                        pc_json = cg.attrs.get('pie_config', '')
                        if isinstance(pc_json, bytes):
                            pc_json = pc_json.decode('utf-8')
                        if pc_json:
                            cd["pie_config"] = json.loads(pc_json)
                        # Heatmap config.
                        hmc_json = cg.attrs.get('heatmap_config', '')
                        if isinstance(hmc_json, bytes):
                            hmc_json = hmc_json.decode('utf-8')
                        if hmc_json:
                            cd["heatmap_config"] = json.loads(hmc_json)
                        # 3D Surface config.
                        s3c_json = cg.attrs.get('surface3d_config', '')
                        if isinstance(s3c_json, bytes):
                            s3c_json = s3c_json.decode('utf-8')
                        if s3c_json:
                            cd["surface3d_config"] = json.loads(s3c_json)
                        # Trendlines.
                        tl_json = cg.attrs.get('trendlines', '')
                        if isinstance(tl_json, bytes):
                            tl_json = tl_json.decode('utf-8')
                        if tl_json:
                            cd["trendlines"] = json.loads(tl_json)
                        # Annotations.
                        an_json = cg.attrs.get('annotations', '')
                        if isinstance(an_json, bytes):
                            an_json = an_json.decode('utf-8')
                        if an_json:
                            cd["annotations"] = json.loads(an_json)
                        rest = cg.attrs.get('rest', '')
                        if isinstance(rest, bytes):
                            rest = rest.decode('utf-8')
                        if rest:
                            for k, v in json.loads(rest).items():
                                cd.setdefault(k, v)
                        deferred_charts.append(cd)
                    if deferred_charts:
                        sheet._deferred_charts = deferred_charts

                    # Collect image data.
                    import base64 as _b64
                    img_count = int(sg.attrs.get('image_count', 0))
                    deferred_images = []
                    for ii in range(img_count):
                        ig_key = f"image_{ii}"
                        if ig_key not in sg:
                            continue
                        ig = sg[ig_key]
                        # Read PNG data — handle both old scalar
                        # datasets and new uint8 array datasets.
                        ds = ig["png_data"]
                        if ds.shape == ():
                            # Scalar dataset (old format).
                            raw_png = bytes(ds[()])
                        else:
                            raw_png = bytes(ds[:])
                        imd = {
                            "pos_x": int(ig.attrs['pos_x']),
                            "pos_y": int(ig.attrs['pos_y']),
                            "width": int(ig.attrs['width']),
                            "height": int(ig.attrs['height']),
                            "data": _b64.b64encode(
                                raw_png).decode("ascii"),
                        }
                        crop_json = ig.attrs.get('crop', '')
                        if crop_json:
                            imd["crop"] = json.loads(crop_json)
                        if 'hue_shift' in ig.attrs:
                            imd["hue_shift"] = int(ig.attrs['hue_shift'])
                        if 'saturation' in ig.attrs:
                            imd["saturation"] = int(
                                ig.attrs['saturation'])
                        if 'brightness' in ig.attrs:
                            imd["brightness"] = int(
                                ig.attrs['brightness'])
                        if 'keep_aspect_ratio' in ig.attrs:
                            imd["keep_aspect_ratio"] = bool(
                                ig.attrs['keep_aspect_ratio'])
                        if 'group_id' in ig.attrs:
                            imd["group_id"] = int(ig.attrs['group_id'])
                        if 'py_cell' in ig.attrs:
                            imd["py_cell"] = json.loads(ig.attrs['py_cell'])
                        deferred_images.append(imd)
                    if deferred_images:
                        sheet._deferred_images = deferred_images

                    # Collect shape data.
                    shp_count = int(sg.attrs.get('shape_count', 0))
                    deferred_shapes = []
                    for si2 in range(shp_count):
                        shg_key = f"shape_{si2}"
                        if shg_key not in sg:
                            continue
                        sdat = sg[shg_key].attrs.get('data', '')
                        if isinstance(sdat, bytes):
                            sdat = sdat.decode('utf-8')
                        if sdat:
                            deferred_shapes.append(json.loads(sdat))
                    if deferred_shapes:
                        sheet._deferred_shapes = deferred_shapes

                    # Collect equation data.
                    eq_count = int(sg.attrs.get('equation_count', 0))
                    deferred_equations = []
                    for ei2 in range(eq_count):
                        eqg_key = f"equation_{ei2}"
                        if eqg_key not in sg:
                            continue
                        edat = sg[eqg_key].attrs.get('data', '')
                        if isinstance(edat, bytes):
                            edat = edat.decode('utf-8')
                        if edat:
                            deferred_equations.append(json.loads(edat))
                    if deferred_equations:
                        sheet._deferred_equations = deferred_equations

                    # Solver configuration.
                    scfg = sg.attrs.get('solver_config', '')
                    if isinstance(scfg, bytes):
                        scfg = scfg.decode('utf-8')
                    if scfg:
                        sheet._solver_config = json.loads(scfg)

                    # Curve Fitting configuration.
                    fcfg = sg.attrs.get('fit_config', '')
                    if isinstance(fcfg, bytes):
                        fcfg = fcfg.decode('utf-8')
                    if fcfg:
                        cfg = json.loads(fcfg)
                        sheet._fit_config = cfg
                        # Restore custom functions so they're available
                        # the moment the dialog reopens.
                        if cfg.get("custom"):
                            sheet._fit_custom = dict(cfg["custom"])

                wb.tabs.setCurrentIndex(0)
                wb.show_tab_states()
                self._replace_workbook(wb)
                self._wire_undo_to_sheets()
                self._workbook.tabs.currentChanged.connect(
                    lambda: self._wire_undo_to_sheets())
                self._undo_stack.clear()

            # Now create charts — workbook is visible and viewports
            # are valid parents for matplotlib canvases.
            from .graph import EmbeddedChart
            for si in range(wb.tabs.count()):
                sheet = wb.tabs.widget(si)
                chart_dicts = getattr(sheet, '_deferred_charts', [])
                if not chart_dicts:
                    continue
                if not hasattr(sheet, '_charts'):
                    sheet._charts = []
                viewport = sheet.table.viewport()
                for cd in chart_dicts:
                    # One bad chart must not cost the rest of the file.
                    try:
                        chart = EmbeddedChart.from_dict(
                            cd, sheet, viewport)
                    except Exception:
                        import traceback
                        traceback.print_exc()
                        continue
                    sheet._charts.append(chart)
                del sheet._deferred_charts

            # Create images.
            from .embedded_image import EmbeddedImage
            for si in range(wb.tabs.count()):
                sheet = wb.tabs.widget(si)
                img_dicts = getattr(sheet, '_deferred_images', [])
                if not img_dicts:
                    continue
                if not hasattr(sheet, '_images'):
                    sheet._images = []
                viewport = sheet.table.viewport()
                from .py_figure_restore import restore_images
                restore_images(sheet, img_dicts, viewport)
                del sheet._deferred_images

            # =PY cells ran while the grid still had default column widths
            # and row heights: put their plots beside their cells now.
            from .py_figure_restore import replace_py_plots
            for si in range(wb.tabs.count()):
                replace_py_plots(wb.tabs.widget(si))

            # Create shapes.
            from .shapes import EmbeddedShape
            for si in range(wb.tabs.count()):
                sheet = wb.tabs.widget(si)
                shp_dicts = getattr(sheet, '_deferred_shapes', [])
                if not shp_dicts:
                    continue
                if not hasattr(sheet, '_shapes'):
                    sheet._shapes = []
                viewport = sheet.table.viewport()
                for sd in shp_dicts:
                    shp = EmbeddedShape.from_dict(sd, viewport)
                    sheet._shapes.append(shp)
                del sheet._deferred_shapes

            # Create equations.
            from .equation import EmbeddedEquation
            for si in range(wb.tabs.count()):
                sheet = wb.tabs.widget(si)
                eq_dicts = getattr(sheet, '_deferred_equations', [])
                if not eq_dicts:
                    continue
                if not hasattr(sheet, '_equations'):
                    sheet._equations = []
                viewport = sheet.table.viewport()
                for ed in eq_dicts:
                    eqn = EmbeddedEquation.from_dict(ed, viewport)
                    sheet._equations.append(eqn)
                del sheet._deferred_equations

            wb._combined_tab = None
            wb.ensure_layout_tabs()
            if layout_settings:
                wb._combined_tab.apply_settings(layout_settings)
            self._page_setup_state = dict(page_setup or {})
            wb.sync_layout_tab()

            # Now that every sheet exists, resolve cross-sheet formulas
            # (a Sheet2!… formula may have loaded before its source sheet).
            wb.refresh_cross_sheet()

            self._status_msg(
                f"Loaded {path}", 5000)
        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.warning(self, "Load Error", str(e))
        finally:
            self._show_progress(False)

    # ── Open file location ─────────────────────────────────────────────
    def _open_file_location(self):
        """Open the folder containing the current file in the OS explorer."""
        path = getattr(self, '_current_file', None)
        if not path or not os.path.exists(path):
            QMessageBox.information(
                self, "Open File Location",
                "No file is currently open or the file does not exist.")
            return
        import subprocess, sys
        folder = os.path.dirname(os.path.abspath(path))
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,",
                              os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", folder])

    # ── Recent files ─────────────────────────────────────────────────
    def _add_recent(self, path: str):
        if path in self._recent_files:
            self._recent_files.remove(path)
        self._recent_files.insert(0, path)
        self._recent_files = self._recent_files[:12]
        self._settings.setValue("recent_files", self._recent_files)
        self._rebuild_recent_menu()

    def _rebuild_recent_menu(self):
        self._recent_menu.clear()
        for p in self._recent_files:
            act = self._recent_menu.addAction(os.path.basename(p))
            act.setToolTip(p)
            act.triggered.connect(
                lambda _, path=p: self._open_recent(path))
        if not self._recent_files:
            self._recent_menu.addAction("(none)").setEnabled(False)
        bar = getattr(self, "_recent_bar", None)
        if bar is not None:
            bar.refresh()

    def _open_recent(self, path: str):
        if not os.path.exists(path):
            QMessageBox.warning(self, "File Not Found",
                                f"{path} no longer exists.")
            self._recent_files = [
                p for p in self._recent_files if p != path]
            self._settings.setValue("recent_files", self._recent_files)
            self._rebuild_recent_menu()
            return
        self._add_recent(path)
        self._open_path(path, add_recent=False)

    # ── Edit operations (proxy to active sheet) ──────────────────────
    def _clipboard_to_focused_text(self, op: str) -> bool:
        """If a text-editing widget (chat box, formula bar, dialog field)
        has focus, run its clipboard *op* ('cut'/'copy'/'paste') and
        return True so the sheet-level clipboard handler is skipped.

        The Edit-menu shortcuts (Ctrl+C/V/X) otherwise fire window-wide
        and steal copy/paste from text inputs such as the AI chat."""
        from PyQt5.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
            getattr(w, op)()
            return True
        return False

    def _cut(self):
        if self._clipboard_to_focused_text("cut"):
            return
        s = self._active_sheet()
        if not s:
            return
        from . import shapes as _sh
        from . import equation as _eq
        eqn = self._selected_equation()
        if eqn is not None:
            _eq._equation_clipboard = eqn.to_dict()
            eqn._delete()
            self._status_msg("Equation cut", 2000)
            return
        shp = self._selected_shape()
        if shp is not None:
            _sh._shape_clipboard = shp.to_dict()
            from . import graph as _g
            _g._chart_clipboard = None
            shp._delete()
            self._status_msg("Shape cut", 2000)
            return
        sel = getattr(s, '_selected_chart', None)
        if sel:
            from . import graph as _g
            _g._chart_clipboard = sel.to_dict()
            sel._close_chart()
            s._selected_chart = None
        else:
            from . import graph as _g
            _sh._shape_clipboard = None
            _eq._equation_clipboard = None
            _g._chart_clipboard = None
            s._cut_selection()

    def _copy(self):
        if self._clipboard_to_focused_text("copy"):
            return
        s = self._active_sheet()
        if not s:
            return
        from . import shapes as _sh
        from . import equation as _eq
        eqn = self._selected_equation()
        if eqn is not None:
            _eq._equation_clipboard = eqn.to_dict()
            self._status_msg("Equation copied", 2000)
            return
        shp = self._selected_shape()
        if shp is not None:
            _sh._shape_clipboard = shp.to_dict()
            from . import graph as _g
            _g._chart_clipboard = None
            self._status_msg("Shape copied", 2000)
            return
        sel = getattr(s, '_selected_chart', None)
        if sel:
            from . import graph as _g
            _g._chart_clipboard = sel.to_dict()
            _sh._shape_clipboard = None
            self._status_msg("Chart copied", 2000)
        else:
            # Copying cells replaces whatever object was copied before.
            from . import graph as _g
            _sh._shape_clipboard = None
            _eq._equation_clipboard = None
            _g._chart_clipboard = None
            s._copy_selection()

    def _paste(self):
        if self._clipboard_to_focused_text("paste"):
            return
        s = self._active_sheet()
        if not s:
            return
        # Check for chart clipboard first.
        from . import graph as _g
        cb = getattr(_g, '_chart_clipboard', None)
        if cb:
            from .graph import EmbeddedChart
            if not hasattr(s, '_charts'):
                s._charts = []
            viewport = s.table.viewport()
            try:
                chart = EmbeddedChart.from_dict(cb, s, viewport)
                # Offset slightly so pasted chart doesn't sit exactly on top.
                chart.move(chart.x() + 20, chart.y() + 20)
                chart.show()
                chart.raise_()
                s._charts.append(chart)
            except Exception:
                pass
            _g._chart_clipboard = None
            self._status_msg("Chart pasted", 2000)
            return
        # Check for a copied shape.
        from . import shapes as _sh
        sc = getattr(_sh, '_shape_clipboard', None)
        if sc:
            from .shapes import EmbeddedShape, InsertShapeCmd
            if not hasattr(s, '_shapes'):
                s._shapes = []
            viewport = s.table.viewport()
            shape = EmbeddedShape.from_dict(sc, viewport)
            from .shapes import new_uid
            shape._uid = new_uid()
            shape._glue = [None, None]
            shape.move(int(sc.get("pos_x", 60)) + 20,
                       int(sc.get("pos_y", 60)) + 20)
            shape.show()
            shape.raise_()
            s._shapes.append(shape)
            if self._undo_stack is not None:
                self._undo_stack.push(
                    InsertShapeCmd(s, shape, "Paste Shape"))
            self._status_msg("Shape pasted", 2000)
            return
        # Check for a copied equation.
        from . import equation as _eq
        ec = getattr(_eq, '_equation_clipboard', None)
        if ec:
            from .equation import EmbeddedEquation, InsertEquationCmd
            if not hasattr(s, '_equations'):
                s._equations = []
            viewport = s.table.viewport()
            eqn = EmbeddedEquation.from_dict(ec, viewport)
            eqn.move(int(ec.get("pos_x", 60)) + 20,
                     int(ec.get("pos_y", 60)) + 20)
            eqn.show()
            eqn.raise_()
            s._equations.append(eqn)
            if self._undo_stack is not None:
                self._undo_stack.push(
                    InsertEquationCmd(s, eqn, "Paste Equation"))
            self._status_msg("Equation pasted", 2000)
            return
        # Check for image in system clipboard.
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime and mime.hasImage():
            from PyQt5.QtGui import QPixmap
            pm = QPixmap(clipboard.pixmap())
            if not pm.isNull():
                self._place_image(pm, "Paste Image")
                return
        # Fall back to text paste.
        s._paste_clipboard()

    def _paste_values(self):
        s = self._active_sheet()
        if s:
            s._paste_values_only()

    def _clear(self):
        s = self._active_sheet()
        if not s:
            return
        eqn = self._selected_equation()
        if eqn is not None:
            eqn._delete()
            return
        shp = self._selected_shape()
        if shp is not None:
            shp._delete()
            return
        sel = getattr(s, '_selected_chart', None)
        if sel:
            # If the chart has a selected annotation, delete that instead.
            if getattr(sel, '_selected_ann_idx', -1) >= 0:
                sel._delete_selected_annotation()
                return
            sel._close_chart()
            s._selected_chart = None
        else:
            s._clear_selection()

    # ── Font / alignment formatting ─────────────────────────────────
    def _selected_items(self):
        """Return all QTableWidgetItems in the current selection."""
        s = self._active_sheet()
        if not s:
            return []
        from PyQt5.QtWidgets import QTableWidgetItem
        items = []
        for rng in s.table.selectedRanges():
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    it = s.table.item(r, c)
                    if it is None:
                        it = QTableWidgetItem("")
                        s.table.setItem(r, c, it)
                    items.append(it)
        return items

    def _cell_fmt(self, sheet, row, col):
        """Get or create a CellFormat for a cell."""
        from .cellformat import CellFormat
        return sheet._cell_formats.setdefault((row, col), CellFormat())

    def _selected_cell_keys(self):
        """Return list of (row, col) for all selected cells."""
        s = self._active_sheet()
        if not s:
            return []
        keys = []
        for rng in s.table.selectedRanges():
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    keys.append((r, c))
        if not keys:
            r = s.table.currentRow()
            c = s.table.currentColumn()
            if r >= 0 and c >= 0:
                keys.append((r, c))
        return keys

    def _push_format_undo(self, sheet, keys, label="Format"):
        """Snapshot formats for *keys*, return old_fmts dict.

        Call this BEFORE making changes.  After changes, call
        ``_finish_format_undo`` with the returned old_fmts.
        """
        from .sheet import _snapshot_format
        old = {}
        for k in keys:
            old[k] = _snapshot_format(sheet._cell_formats.get(k))
        return old

    def _finish_format_undo(self, sheet, old_fmts, label="Format"):
        """Push undo command by comparing *old_fmts* to current state."""
        from .sheet import _snapshot_format, FormatCellsCmd
        new_fmts = {}
        for k in old_fmts:
            new_fmts[k] = _snapshot_format(sheet._cell_formats.get(k))
        if self._undo_stack is not None:
            self._undo_stack.push(
                FormatCellsCmd(sheet, old_fmts, new_fmts, label))

    def _apply_font_family(self, font):
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            f = it.font()
            f.setFamily(font.family())
            it.setFont(f)
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).font_family = font.family()
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Font Family")

    def _apply_font_size(self, size_text):
        try:
            size = float(size_text)
        except ValueError:
            return
        if size < 1:
            return
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            f = it.font()
            f.setPointSizeF(size)
            it.setFont(f)
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).font_size = size
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Font Size")

    def _toggle_bold(self):
        checked = self._bold_act.isChecked()
        ov = self._selected_overlay()
        if ov is not None and hasattr(ov, "set_text_format"):
            ov.set_text_format(bold=checked, label="Bold")
            return
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            f = it.font()
            f.setBold(checked)
            it.setFont(f)
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).bold = checked
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Bold")

    def _toggle_italic(self):
        checked = self._italic_act.isChecked()
        ov = self._selected_overlay()
        if ov is not None and hasattr(ov, "set_text_format"):
            ov.set_text_format(italic=checked, label="Italic")
            return
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            f = it.font()
            f.setItalic(checked)
            it.setFont(f)
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).italic = checked
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Italic")

    def _toggle_underline(self):
        checked = self._underline_act.isChecked()
        ov = self._selected_overlay()
        if ov is not None and hasattr(ov, "set_text_format"):
            ov.set_text_format(underline=checked, label="Underline")
            return
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            f = it.font()
            f.setUnderline(checked)
            it.setFont(f)
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).underline = checked
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Underline")

    def _apply_alignment(self, alignment):
        # Update toggle state — only one alignment active at a time.
        self._align_left_act.setChecked(
            alignment & Qt.AlignLeft and not alignment & Qt.AlignHCenter)
        self._align_center_act.setChecked(bool(alignment & Qt.AlignHCenter))
        self._align_right_act.setChecked(bool(alignment & Qt.AlignRight))
        ov = self._selected_overlay()
        if ov is not None and hasattr(ov, "set_text_format"):
            ov.set_text_format(align=int(alignment), label="Alignment")
            return
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        if s:
            s.table.blockSignals(True)
        for it in self._selected_items():
            it.setTextAlignment(int(alignment))
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).alignment = int(alignment)
        if s:
            s.table.blockSignals(False)
        if s and old:
            self._finish_format_undo(s, old, "Alignment")

    # ── Colour palette ────────────────────────────────────────────────
    _PALETTE = [
        # Row 1 — theme colours.
        "#000000", "#ffffff", "#e7e6e6", "#44546a",
        "#4472c4", "#ed7d31", "#a5a5a5", "#ffc000",
        "#5b9bd5", "#70ad47",
        # Row 2-6 — tints.
        "#808080", "#f2f2f2", "#d0cece", "#d6dce4",
        "#d9e2f3", "#fbe5d6", "#ededed", "#fff2cc",
        "#deebf7", "#e2efda",
        "#595959", "#d9d9d9", "#aeaaaa", "#adb9ca",
        "#b4c7e7", "#f8cbad", "#dbdbdb", "#ffe599",
        "#bdd7ee", "#c5e0b4",
        "#404040", "#bfbfbf", "#757171", "#8497b0",
        "#8faadc", "#f4b183", "#c9c9c9", "#ffd966",
        "#9dc3e6", "#a9d18e",
        "#262626", "#a6a6a6", "#3b3838", "#333f50",
        "#2f5597", "#c55a11", "#7b7b7b", "#bf9000",
        "#2e75b6", "#538135",
        "#0d0d0d", "#7f7f7f", "#171616", "#222b35",
        "#1f3864", "#843c0c", "#525252", "#7f6000",
        "#1f4e79", "#385723",
        # Row 7 — standard colours.
        "#c00000", "#ff0000", "#ffc000", "#ffff00",
        "#92d050", "#00b050", "#00b0f0", "#0070c0",
        "#002060", "#7030a0",
    ]

    def _build_color_palette(self, parent_menu, callback):
        """Return a QWidgetAction containing a grid of colour swatches."""
        container = QWidget()
        grid = QGridLayout(container)
        grid.setSpacing(2)
        grid.setContentsMargins(4, 4, 4, 4)
        cols = 10
        for i, color in enumerate(self._PALETTE):
            btn = QPushButton()
            btn.setFixedSize(18, 18)
            btn.setStyleSheet(
                f"background:{color}; border:1px solid #888;"
                f"border-radius:0px;")
            btn.setToolTip(color)
            btn.clicked.connect(
                lambda _, c=color: callback(c))
            grid.addWidget(btn, i // cols, i % cols)
        wa = QWidgetAction(parent_menu)
        wa.setDefaultWidget(container)
        return wa

    def _ensure_fill_palette(self):
        if self._fill_menu_built:
            return
        self._fill_menu_built = True
        self._fill_menu.addAction(
            self._build_color_palette(self._fill_menu,
                                      self._on_fill_palette))
        self._fill_menu.addSeparator()
        self._fill_menu.addAction("No Fill", self._clear_fill_color)
        self._fill_menu.addAction("Choose Color\u2026",
                                  self._pick_fill_color)

    def _ensure_font_palette(self):
        if self._fc_menu_built:
            return
        self._fc_menu_built = True
        self._fc_menu.addAction(
            self._build_color_palette(self._fc_menu,
                                      self._on_font_palette))
        self._fc_menu.addSeparator()
        self._fc_menu.addAction("Choose Color\u2026",
                                self._pick_font_color)

    def _on_fill_palette(self, color):
        self._last_fill_color = color
        self._fill_btn.setIcon(icons.fill_color_icon(self._ico, color))
        self._apply_fill_color(color)
        self._fill_btn.menu().close()

    def _on_font_palette(self, color):
        self._last_font_color = color
        self._font_color_btn.setIcon(icons.font_color_icon(self._ico, color))
        self._apply_font_color(color)
        self._font_color_btn.menu().close()

    # ── Fill colour ─────────────────────────────────────────────────
    def _apply_last_fill_color(self):
        self._apply_fill_color(self._last_fill_color)

    def _pick_fill_color(self):
        from PyQt5.QtWidgets import QColorDialog
        dlg = QColorDialog(QColor(self._last_fill_color), self)
        dlg.setStyleSheet("")
        if dlg.exec_() == QColorDialog.Accepted:
            c = dlg.currentColor().name()
            self._last_fill_color = c
            self._fill_btn.setIcon(
                icons.fill_color_icon(self._ico, c))
            self._apply_fill_color(c)

    def _apply_fill_color(self, color_hex):
        s = self._active_sheet()
        if not s:
            return
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys)
        for rng in s.table.selectedRanges():
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(),
                               rng.rightColumn() + 1):
                    s.set_cell_bg(r, c, color_hex)
        self._finish_format_undo(s, old, "Fill Color")

    def _clear_fill_color(self):
        s = self._active_sheet()
        if not s:
            return
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys)
        for rng in s.table.selectedRanges():
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(),
                               rng.rightColumn() + 1):
                    s.set_cell_bg(r, c, None)
        self._finish_format_undo(s, old, "Clear Fill")

    # ── Font colour ──────────────────────────────────────────────────
    def _apply_last_font_color(self):
        self._apply_font_color(self._last_font_color)

    def _pick_font_color(self):
        from PyQt5.QtWidgets import QColorDialog
        dlg = QColorDialog(QColor(self._last_font_color), self)
        dlg.setStyleSheet("")
        if dlg.exec_() == QColorDialog.Accepted:
            c = dlg.currentColor().name()
            self._last_font_color = c
            self._font_color_btn.setIcon(
                icons.font_color_icon(self._ico, c))
            self._apply_font_color(c)

    def _apply_font_color(self, color_hex):
        s = self._active_sheet()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        for it in self._selected_items():
            it.setForeground(QColor(color_hex))
            if s:
                r, c = it.row(), it.column()
                self._cell_fmt(s, r, c).font_color = color_hex
        if s and old:
            self._finish_format_undo(s, old, "Font Color")

    # ── Borders ──────────────────────────────────────────────────────
    _BORDER_PRESETS = [
        ("Bottom Border",              "bottom"),
        ("Top Border",                 "top"),
        ("Left Border",                "left"),
        ("Right Border",               "right"),
        ("No Border",                  "none"),
        None,  # separator
        ("All Borders",                "all"),
        ("Outside Borders",            "outside"),
        ("Thick Outside Borders",      "thick_outside"),
        None,
        ("Bottom Double Border",       "bottom_double"),
        ("Thick Bottom Border",        "thick_bottom"),
        ("Top and Bottom Border",      "top_bottom"),
        ("Top and Thick Bottom Border", "top_thick_bottom"),
        ("Top and Double Bottom Border", "top_double_bottom"),
    ]

    def _build_border_menu(self, parent):
        """Build and return a QMenu with all border presets and icons."""
        menu = QMenu(parent)
        for item in self._BORDER_PRESETS:
            if item is None:
                menu.addSeparator()
            else:
                label, preset = item
                act = menu.addAction(
                    icons.border_preset_icon(preset, 20), label)
                act.triggered.connect(
                    lambda _, p=preset: self._apply_border_preset(p))
        return menu

    def _apply_border_preset(self, preset):
        """Apply a border preset to the current selection."""
        from .cellformat import BorderSpec
        s = self._active_sheet()
        if not s:
            return

        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys)

        thin = BorderSpec()              # solid black 1px
        thick = BorderSpec(width=2.0)     # solid black 2px
        double = BorderSpec(style=Qt.DashLine)  # approx double

        for rng in s.table.selectedRanges():
            top_r = rng.topRow()
            bot_r = rng.bottomRow()
            left_c = rng.leftColumn()
            right_c = rng.rightColumn()

            for r in range(top_r, bot_r + 1):
                for c in range(left_c, right_c + 1):
                    sides = {}

                    if preset == "all":
                        sides = {"top": thin, "bottom": thin,
                                 "left": thin, "right": thin}

                    elif preset == "outside":
                        if r == top_r:  sides["top"] = thin
                        if r == bot_r:  sides["bottom"] = thin
                        if c == left_c: sides["left"] = thin
                        if c == right_c: sides["right"] = thin

                    elif preset == "thick_outside":
                        if r == top_r:  sides["top"] = thick
                        if r == bot_r:  sides["bottom"] = thick
                        if c == left_c: sides["left"] = thick
                        if c == right_c: sides["right"] = thick

                    elif preset == "none":
                        sides = {"top": None, "bottom": None,
                                 "left": None, "right": None}

                    elif preset == "bottom_double":
                        if r == bot_r:
                            sides["bottom"] = double

                    elif preset == "thick_bottom":
                        if r == bot_r:
                            sides["bottom"] = thick

                    elif preset == "top_bottom":
                        if r == top_r:  sides["top"] = thin
                        if r == bot_r:  sides["bottom"] = thin

                    elif preset == "top_thick_bottom":
                        if r == top_r:  sides["top"] = thin
                        if r == bot_r:  sides["bottom"] = thick

                    elif preset == "top_double_bottom":
                        if r == top_r:  sides["top"] = thin
                        if r == bot_r:  sides["bottom"] = double

                    elif preset in ("top", "bottom", "left", "right"):
                        sides[preset] = thin

                    if sides:
                        s.set_cell_borders(r, c, sides)

        self._finish_format_undo(s, old, f"Border: {preset}")

    def _update_format_toolbar(self):
        """Sync toolbar widgets with the current cell's formatting."""
        s = self._active_sheet()
        if not s:
            return
        r = s.table.currentRow()
        c = s.table.currentColumn()
        if r < 0 or c < 0:
            return
        it = s.table.item(r, c)
        # A cell without its own font shows the grid's (Excel's default),
        # not Qt's application font.
        own = it.data(Qt.FontRole) if it is not None else None
        f = QFont(own) if own is not None else QFont(s.table.font())
        if it is None:
            from PyQt5.QtWidgets import QTableWidgetItem
            it = QTableWidgetItem("")      # read below, never installed
            it.setFont(f)

        # Block signals to avoid re-triggering formatting.
        self._font_combo.blockSignals(True)
        self._font_combo.setCurrentFont(f)
        self._font_combo.blockSignals(False)

        self._font_size.blockSignals(True)
        self._font_size.setCurrentText(str(int(f.pointSize()))
                                       if f.pointSize() > 0 else
                                       str(excel_font_size()))
        self._font_size.blockSignals(False)

        self._bold_act.setChecked(f.bold())
        self._italic_act.setChecked(f.italic())
        self._underline_act.setChecked(f.underline())

        align = it.textAlignment()
        self._align_left_act.setChecked(
            bool(align & Qt.AlignLeft) and not bool(align & Qt.AlignHCenter))
        self._align_center_act.setChecked(bool(align & Qt.AlignHCenter))
        self._align_right_act.setChecked(bool(align & Qt.AlignRight))

    # ── Theme ────────────────────────────────────────────────────────
    def _apply_theme(self, name):
        from .app import apply_theme
        apply_theme(QApplication.instance(), name)
        # Persist the choice so it's restored on next launch.
        from PyQt5.QtCore import QSettings
        QSettings("KherveSheet", "KherveSheet").setValue("theme", name)
        self._refresh_toolbar_icons()
        self._workbook.apply_accent()
        if getattr(self, "_ribbon", None) is not None:
            from .ribbon_tabs import retheme
            retheme(self._ribbon)
        # The theme is the whole application's: every window follows.
        from . import theme
        for w in QApplication.topLevelWidgets():
            if isinstance(w, MainWindow):
                theme.restyle(w)

    def _refresh_toolbar_icons(self):
        """Rebuild format toolbar icons so they match the current theme."""
        if getattr(self, "_ribbon", None) is not None:
            return          # the ribbon keeps its Excel-style icons
        s = self._ico
        self._bold_act.setIcon(icons.bold_icon(s))
        self._italic_act.setIcon(icons.italic_icon(s))
        self._underline_act.setIcon(icons.underline_icon(s))
        self._align_left_act.setIcon(icons.align_left_icon(s))
        self._align_center_act.setIcon(icons.align_center_icon(s))
        self._align_right_act.setIcon(icons.align_right_icon(s))
        self._sparkline_btn.setIcon(icons.sparkline_icon(s))

    # ── Version control ─────────────────────────────────────────────
    def _vc_repo_dir(self):
        """Return the per-document version repo directory.

        Each .ksheet file gets its own isolated git repo at
        ``<file_dir>/.ksheet_versions/<stem>/`` so document history
        is never mixed with the application's source repo.
        """
        if self._current_file:
            from pathlib import Path
            p = Path(self._current_file)
            return p.parent / ".ksheet_versions" / p.stem
        return None

    def _open_history(self):
        from . import git_backend
        repo_dir = self._vc_repo_dir()
        if not repo_dir:
            QMessageBox.information(
                self, "No File",
                "Save the file first to enable version history.")
            return
        if not git_backend.is_available():
            QMessageBox.warning(
                self, "Missing Library",
                "pygit2 is required for version history.\n"
                "Install with: pip install pygit2")
            return
        from pathlib import Path
        from .history_dialog import HistoryDialog
        stem = Path(self._current_file).stem
        dlg = HistoryDialog(repo_dir, parent=self, file_stem=stem)
        dlg.exec_()

    def _vc_push(self):
        from . import git_backend
        repo_dir = self._vc_repo_dir()
        if not repo_dir:
            QMessageBox.information(self, "No File", "Save first.")
            return
        if not git_backend.is_available():
            QMessageBox.warning(self, "Missing Library",
                                "pygit2 is required.")
            return
        ok, msg = git_backend.push(repo_dir)
        if ok:
            self._status_msg(msg, 5000)
        else:
            QMessageBox.warning(self, "Push failed", msg)

    def _vc_pull(self):
        from . import git_backend
        repo_dir = self._vc_repo_dir()
        if not repo_dir:
            QMessageBox.information(self, "No File", "Save first.")
            return
        if not git_backend.is_available():
            QMessageBox.warning(self, "Missing Library",
                                "pygit2 is required.")
            return
        ok, msg = git_backend.pull(repo_dir)
        if ok:
            self._status_msg(msg, 5000)
            # Reload the file after pull.
            if self._current_file:
                self._load_ksheet(self._current_file)
        else:
            QMessageBox.warning(self, "Pull failed", msg)

    def _vc_configure_remote(self):
        from . import git_backend
        repo_dir = self._vc_repo_dir()
        if not repo_dir:
            QMessageBox.information(self, "No File", "Save first.")
            return
        if not git_backend.is_available():
            QMessageBox.warning(self, "Missing Library",
                                "pygit2 is required.")
            return
        remotes = git_backend.get_remotes(repo_dir)
        current_url = ""
        for name, url in remotes:
            if name == "origin":
                current_url = url
                break
        from PyQt5.QtWidgets import QInputDialog
        url, ok = QInputDialog.getText(
            self, "Configure Remote",
            "Remote URL (origin):", text=current_url)
        if ok and url.strip():
            git_backend.set_remote(repo_dir, "origin", url.strip())
            self._status_msg("Remote 'origin' configured.", 3000)

    def _reload_current(self):
        """Reload the current .ksheet file from disk (after restore).

        After a version restore, the file lives in the version repo dir;
        copy it back to the original location before reloading.
        """
        if not self._current_file or not self._current_file.endswith(
                ".ksheet"):
            return
        import shutil
        from pathlib import Path
        p = Path(self._current_file)
        repo_copy = p.parent / ".ksheet_versions" / p.stem / p.name
        if repo_copy.exists():
            shutil.copy2(str(repo_copy), str(p))
        self._load_ksheet(self._current_file)

    # ── Zoom ─────────────────────────────────────────────────────────
    def _zoom_in(self):
        v = min(400, self._zoom_slider.value() + 10)
        self._zoom_slider.setValue(v)

    def _zoom_out(self):
        v = max(10, self._zoom_slider.value() - 10)
        self._zoom_slider.setValue(v)

    def _zoom_reset(self):
        self._zoom_slider.setValue(100)

    def _apply_zoom(self, value):
        self._zoom_label.setText(f"{value}%")
        sheet = self._active_sheet()
        if not sheet:
            return
        factor = value / 100.0
        old_factor = getattr(sheet, '_zoom_factor', 1.0)

        # Scale row/column sizes proportionally.  Clamp to >=1px so
        # extreme zoom-out (down to 1%) never collapses rows/cols to
        # zero height and leaves the grid invisible.
        base_row = 20
        base_col = 80
        row_sz = max(1, int(round(base_row * factor)))
        col_sz = max(1, int(round(base_col * factor)))
        vh = sheet.table.verticalHeader()
        hh = sheet.table.horizontalHeader()
        # The minimum section size would otherwise clamp the default and
        # stop the grid shrinking below 16/40px; lower it when zoomed out
        # so 1% really zooms out, but keep the normal floor at 100%+.
        vh.setMinimumSectionSize(min(16, row_sz))
        hh.setMinimumSectionSize(min(40, col_sz))
        vh.setDefaultSectionSize(row_sz)
        hh.setDefaultSectionSize(col_sz)
        font = sheet.table.font()
        from .excel_style import excel_font_size
        font.setPointSizeF(max(1.0, excel_font_size() * factor))
        sheet.table.setFont(font)

        # Scale charts and images proportionally.
        if old_factor != factor:
            ratio = factor / old_factor
            for chart in getattr(sheet, '_charts', []):
                pos = chart.pos()
                chart.move(int(pos.x() * ratio),
                           int(pos.y() * ratio))
                chart.resize(int(chart.width() * ratio),
                             int(chart.height() * ratio))
            for img in getattr(sheet, '_images', []):
                pos = img.pos()
                img.move(int(pos.x() * ratio),
                         int(pos.y() * ratio))
                img.resize(int(img.width() * ratio),
                           int(img.height() * ratio))
            for shp in getattr(sheet, '_shapes', []):
                pos = shp.pos()
                shp.move(int(pos.x() * ratio),
                         int(pos.y() * ratio))
                shp.resize(int(shp.width() * ratio),
                           int(shp.height() * ratio))

        sheet._zoom_factor = factor

        # Zooming out shrinks columns; top up so the grid stays filled.
        if hasattr(sheet, "_ensure_columns_fill_viewport"):
            sheet._ensure_columns_fill_viewport()

    # ── Bring forward / send backward ────────────────────────────────
    def _selected_shape(self):
        """Return the currently selected EmbeddedShape, if any."""
        s = self._active_shape_host()
        if not s:
            return None
        for shp in getattr(s, '_shapes', []):
            if getattr(shp, '_selected', False):
                return shp
        return None

    def _selected_overlay(self):
        """Return the currently selected chart or image widget, if any."""
        s = self._active_sheet()
        if not s:
            return None
        for chart in getattr(s, '_charts', []):
            if getattr(chart, '_selected', False):
                return chart
        for img in getattr(s, '_images', []):
            if getattr(img, '_selected', False):
                return img
        for shp in getattr(s, '_shapes', []):
            if getattr(shp, '_selected', False):
                return shp
        for eq in getattr(s, '_equations', []):
            if getattr(eq, '_selected', False):
                return eq
        return None

    def _selected_equation(self):
        """Return the currently selected EmbeddedEquation, if any."""
        s = self._active_sheet()
        if not s:
            return None
        for eq in getattr(s, '_equations', []):
            if getattr(eq, '_selected', False):
                return eq
        return None

    def _bring_forward(self):
        w = self._selected_overlay()
        if w:
            w.raise_()

    def _send_backward(self):
        w = self._selected_overlay()
        if w:
            w.lower()

    # ── Insert operations ────────────────────────────────────────────
    def _insert_row_above(self):
        s = self._active_sheet()
        if s:
            s._insert_row_above()

    def _insert_row_below(self):
        s = self._active_sheet()
        if s:
            s._insert_row_below()

    def _insert_column(self):
        s = self._active_sheet()
        if s:
            col = s.table.currentColumn()
            if col < 0:
                col = s.column_count()
            s._insert_column(col)

    def _insert_chart(self, plot_type: str):
        self.plot_from_sheet(self._active_sheet(), plot_type)

    def _plot_from_menu(self, plot_type: str):
        """Insert chart and remember last-used type for the button."""
        self._last_plot_type = plot_type
        fn = self._plot_icon_fns.get(plot_type)
        if fn:
            self._plot_btn.setIcon(fn(self._ico))
        self._insert_chart(plot_type)

    def _build_symbol_grid(self, parent_menu):
        """Build a grid widget with symbol buttons for insertion."""
        greek = list("αβγδεζηθικλμνξπρστυφχψω"
                     "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΠΡΣΤΥΦΧΨΩ")
        math_syms = list("±×÷√∞≠≤≥≈∑∏∫∂∇°′″")
        arrows = list("←→↑↓↔⇐⇒⇑⇓⇔")
        all_syms = greek + math_syms + arrows

        container = QWidget()
        grid = QGridLayout(container)
        grid.setSpacing(1)
        grid.setContentsMargins(4, 4, 4, 4)
        cols = 10
        for i, sym in enumerate(all_syms):
            btn = QPushButton(sym)
            btn.setFixedSize(28, 28)
            btn.setStyleSheet("font-size: 14px;")
            btn.clicked.connect(
                lambda checked, s=sym, m=parent_menu:
                    self._insert_symbol(s, m))
            grid.addWidget(btn, i // cols, i % cols)
        return container

    def _insert_symbol(self, symbol: str, menu):
        """Insert a symbol character into the current cell."""
        menu.close()
        sheet = self._active_sheet()
        if not sheet:
            return
        row = sheet.table.currentRow()
        col = sheet.table.currentColumn()
        if row < 0 or col < 0:
            return
        from PyQt5.QtWidgets import QTableWidgetItem
        it = sheet.table.item(row, col)
        old = it.text() if it else ""
        new_val = old + symbol
        if it is None:
            it = QTableWidgetItem(new_val)
            sheet.table.setItem(row, col, it)
        else:
            it.setText(new_val)
        sheet._shadow[(row, col)] = new_val
        if sheet._undo_stack is not None:
            from .sheet import CellEditCmd
            sheet._undo_stack.push(
                CellEditCmd(sheet, row, col, old, new_val))

    def _insert_emoji(self, emoji, menu):
        """Insert an emoji character into the current cell."""
        menu.close()
        self._insert_symbol(emoji, menu)

    def _insert_checkbox(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            # Excel's toggle: on a checkbox cell the button takes it off.
            if insert_ops.has_checkbox(s, s.table.currentRow(),
                                       s.table.currentColumn()):
                insert_ops.remove_checkbox(s)
            else:
                insert_ops.insert_checkbox(s)
            self._sync_checkbox_button()

    def _sync_checkbox_button(self):
        """Light the ribbon's Checkbox button on a checkbox cell."""
        a = getattr(self, "_checkbox_act", None)
        s = self._active_sheet()
        if a is None or s is None:
            return
        from . import insert_ops
        try:
            a.setChecked(insert_ops.has_checkbox(
                s, s.table.currentRow(), s.table.currentColumn()))
        except RuntimeError:
            pass

    def _insert_dropdown(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            insert_ops.insert_dropdown(s, self)

    def _insert_button(self):
        """Turn the current cell into a clickable button."""
        s = self._active_sheet()
        if not s:
            return
        row, col = s.table.currentRow(), s.table.currentColumn()
        if row < 0 or col < 0:
            return
        from .cell_buttons import ButtonDialog, insert_button
        existing = s._cell_buttons.get((row, col))
        dlg = ButtonDialog(self, existing)
        if dlg.exec_() != dlg.Accepted:
            return
        try:
            insert_button(s, row, col, dlg.spec())
        except ValueError as exc:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Button", str(exc))

    def _insert_link(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            insert_ops.insert_link(s, self)

    def _insert_comment(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            insert_ops.insert_comment(s, self)

    def _insert_note(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            insert_ops.insert_note(s, self)

    def _transpose_selection(self):
        s = self._active_sheet()
        if s:
            from . import insert_ops
            insert_ops.transpose_selection(s, self._undo_stack)

    def _spell_check(self):
        s = self._active_sheet()
        if not s:
            return
        from .insert_ops import SpellCheckDialog
        dlg = SpellCheckDialog(s, self)
        dlg.exec_()

    def _toggle_live_spell(self, enabled):
        """Enable/disable live red-underline spell-checking on all sheets."""
        for s in self._workbook.all_sheets():
            d = getattr(s, "_fmt_delegate", None)
            if d is not None:
                d._spell_enabled = enabled
                s.table.viewport().update()

    def _apply_live_spell_to(self, sheet):
        """Push the current live-spell setting onto one sheet."""
        d = getattr(sheet, "_fmt_delegate", None)
        if d is not None and hasattr(self, "_spell_live_act"):
            d._spell_enabled = self._spell_live_act.isChecked()

    def _toggle_merge(self):
        """Toggle merge/unmerge on the active sheet selection."""
        sheet = self._active_sheet()
        if not sheet:
            return
        sel = sheet.table.selectedRanges()
        if not sel:
            return
        rng = sel[0]
        # Check if already merged at this position
        r, c = rng.topRow(), rng.leftColumn()
        is_merged = False
        for (mr, mc, rs, cs) in sheet._merged_ranges:
            if mr == r and mc == c:
                is_merged = True
                break
        if is_merged:
            sheet.unmerge_selection()
        else:
            sheet.merge_selection()

    # ── Chart from template ────────────────────────────────────────────

    def _insert_chart_from_template(self):
        """Create a chart from a saved plot template + current selection."""
        from .plot_templates import LoadTemplateDialog
        from .graph import EmbeddedChart
        sheet = self._active_sheet()
        if not sheet:
            return
        dlg = LoadTemplateDialog(self)
        if dlg.exec_() != dlg.Accepted or dlg.selected_template is None:
            return
        tpl = dlg.selected_template

        # Use current selection for row range if available.
        sel = sheet.table.selectedRanges()
        selection = sel[0] if sel else None

        viewport = sheet.table.viewport()
        chart = EmbeddedChart.from_template(
            tpl, sheet, viewport, selection=selection)
        if chart is None:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "No data",
                "Could not create chart — no valid data found "
                "for the template's column mapping.")
            return

        offset = len(sheet._charts) * 30
        chart.move(40 + offset, 40 + offset)
        sheet._charts.append(chart)
        sheet.data_changed.connect(chart._on_data_changed)
        from .undo_commands import InsertChartCmd
        self._undo_stack.push(InsertChartCmd(sheet, chart))
        chart.show()
        chart.raise_()

    # ── Plot from sheet ──────────────────────────────────────────────
    def plot_from_sheet(self, sheet: SheetWidget, plot_type: str):
        """Create an embedded chart from selected columns."""
        if not sheet:
            return
        sel = sheet.table.selectedRanges()
        if not sel:
            QMessageBox.information(
                self, "No Selection",
                "Select columns to plot first.")
            return
        s = sel[0]
        cols = list(range(s.leftColumn(), s.rightColumn() + 1))
        if len(cols) < 1:
            return

        import numpy as np
        from .graph import EmbeddedChart
        if not hasattr(sheet, '_charts'):
            sheet._charts = []

        # ── Heatmap / 3D Surface: read selection as 2D matrix ────
        from .core.chart_kinds import MATRIX_TYPES
        if plot_type in MATRIX_TYPES:
            rows = list(range(s.topRow(), s.bottomRow() + 1))
            matrix = np.full((len(rows), len(cols)), np.nan)
            for ri, r in enumerate(rows):
                for ci, c in enumerate(cols):
                    it = sheet.table.item(r, c)
                    if it:
                        try:
                            matrix[ri, ci] = float(it.text())
                        except (ValueError, TypeError):
                            pass
            # Remove all-nan rows/cols
            mask_r = ~np.all(np.isnan(matrix), axis=1)
            mask_c = ~np.all(np.isnan(matrix), axis=0)
            matrix = matrix[np.ix_(mask_r, mask_c)]
            if matrix.size == 0:
                QMessageBox.information(
                    self, "No Data",
                    "Selected range contains no numeric data.")
                return
            # Replace remaining NaN with 0 for plotting
            matrix = np.nan_to_num(matrix, nan=0.0)
            # x is dummy (unused for these types); y is the matrix
            x_dummy = np.arange(matrix.shape[1], dtype=float)
            viewport = sheet.table.viewport()
            chart = EmbeddedChart(
                x_dummy, matrix, "Data", plot_type, sheet, viewport)
            offset = len(sheet._charts) * 30
            chart.move(40 + offset, 40 + offset)
            sheet._charts.append(chart)
            sheet.data_changed.connect(chart._on_data_changed)
            from .undo_commands import InsertChartCmd
            self._undo_stack.push(InsertChartCmd(sheet, chart))
            self._status_msg(f"Created {plot_type} chart", 3000)
            return

        # ── Pie / Doughnut / 3D Pie ─────────────────────────────
        from .pie_options import PIE_TYPES
        if plot_type in PIE_TYPES:
            row_start, row_end = s.topRow(), s.bottomRow()
            # Find a numeric column (values) and an optional text
            # column (labels).  If two columns are selected, the
            # first text-heavy column is labels and the other is
            # values.  Single column → values only.
            val_col = None
            lbl_col = None
            for c in cols:
                num = sheet.numeric_column(c)
                sl = num[row_start:row_end + 1]
                nan_frac = np.isnan(sl).sum() / max(len(sl), 1)
                if nan_frac > 0.5:
                    if lbl_col is None:
                        lbl_col = c
                else:
                    if val_col is None:
                        val_col = c
            if val_col is None:
                QMessageBox.information(
                    self, "No Data",
                    "Select at least one numeric column for Pie chart.")
                return
            values = sheet.numeric_column(val_col)[row_start:row_end + 1]
            values = values[~np.isnan(values)]
            if len(values) == 0:
                QMessageBox.information(
                    self, "No Data",
                    "Selected column contains no numeric data.")
                return
            labels = None
            if lbl_col is not None:
                strs = sheet.string_column(lbl_col)
                labels = strs[row_start:row_start + len(values)]
            else:
                labels = [f"Slice {i+1}" for i in range(len(values))]
            x_dummy = np.arange(len(values), dtype=float)
            viewport = sheet.table.viewport()
            chart = EmbeddedChart(
                x_dummy, values, "Data", plot_type, sheet, viewport)
            chart._pie_config["labels"] = labels
            chart._redraw_pie()
            offset = len(sheet._charts) * 30
            chart.move(40 + offset, 40 + offset)
            sheet._charts.append(chart)
            from .undo_commands import InsertChartCmd
            self._undo_stack.push(InsertChartCmd(sheet, chart))
            self._status_msg(f"Created {plot_type} chart", 3000)
            return

        # ── Standard 1D plot types ───────────────────────────────
        # Separate selected columns into Y columns (to plot) and
        # determine each Y column's X source: the nearest X-designated
        # column to its left (scanning all sheet columns, not just the
        # selection).
        y_cols = []
        for c in cols:
            if sheet.get_designation(c) != "X":
                y_cols.append(c)

        # If no Y columns found (all selected are X), treat all but
        # the first as Y.
        if not y_cols and len(cols) >= 2:
            y_cols = cols[1:]

        # Auto-detect: if the first selected column is mostly text
        # (non-numeric) and there are other numeric columns, treat it
        # as the categorical X (label) column — like Excel does.
        # We don't modify the sheet designation — just use it locally.
        _auto_x_col = None
        if len(cols) >= 2 and cols[0] in y_cols:
            first_num = sheet.numeric_column(cols[0])
            first_slice = first_num[s.topRow():s.bottomRow() + 1]
            nan_frac = np.isnan(first_slice).sum() / max(len(first_slice), 1)
            if nan_frac > 0.5:
                _auto_x_col = cols[0]
                y_cols = [c for c in y_cols if c != cols[0]]

        # Single column with no X to its left: plot against row index.
        def _find_x_for(y_col):
            """Return the nearest X-designated column to the left of
            *y_col*, or None if there is none."""
            # Check auto-detected text column first.
            if _auto_x_col is not None and _auto_x_col < y_col:
                return _auto_x_col
            for c in range(y_col - 1, -1, -1):
                if sheet.get_designation(c) == "X":
                    return c
            # Fallback: use auto-detected column even if to the right.
            if _auto_x_col is not None:
                return _auto_x_col
            return None

        # Build one chart with all Y columns as series
        first_chart = None
        row_start = s.topRow()
        row_end = s.bottomRow()
        cat_labels = None  # categorical X tick labels
        is_time = False     # True when X values are time-of-day
        for yc in y_cols:
            x_col = _find_x_for(yc)
            if x_col is not None:
                x_data = sheet.numeric_column(x_col)[row_start:row_end + 1]
            else:
                x_data = np.arange(row_end - row_start + 1, dtype=float)

            y_data = sheet.numeric_column(yc)[row_start:row_end + 1]
            label = col_index_to_letter(yc)

            # Detect categorical (text) or time X column.
            n = min(len(x_data), len(y_data))
            x_data, y_data = x_data[:n], y_data[:n]
            nan_count = int(np.isnan(x_data).sum())
            if x_col is not None and nan_count > n / 2 and n > 0:
                x_str = sheet.string_column(x_col)
                labels_slice = x_str[row_start:row_start + n]
                # Try time parsing first.
                from .graph import parse_time_column
                t_hours, _ = parse_time_column(labels_slice)
                if t_hours is not None:
                    mask = ~(np.isnan(t_hours) | np.isnan(y_data))
                    x = t_hours[mask]
                    y = y_data[mask]
                    is_time = True
                else:
                    # Categorical X — use text labels, integer positions.
                    mask = ~np.isnan(y_data)
                    x = np.arange(n, dtype=float)[mask]
                    y = y_data[mask]
                    cat_labels = [labels_slice[i]
                                  for i, m in enumerate(mask) if m]
            else:
                mask = ~(np.isnan(x_data) | np.isnan(y_data))
                x = x_data[mask]
                y = y_data[mask]
            if len(x) == 0:
                continue

            if first_chart is None:
                # Place chart on the table viewport so it overlays
                # the grid cells, just like Excel.
                viewport = sheet.table.viewport()
                chart = EmbeddedChart(
                    x, y, label, plot_type, sheet, viewport,
                    x_col=x_col, y_col=yc,
                    row_start=s.topRow(), row_end=s.bottomRow())
                # Position at a visible spot, offset by existing charts.
                offset = len(sheet._charts) * 30
                chart.move(40 + offset, 40 + offset)
                sheet._charts.append(chart)
                # Connect data change signal for live updates.
                sheet.data_changed.connect(chart._on_data_changed)
                from .undo_commands import InsertChartCmd
                self._undo_stack.push(InsertChartCmd(sheet, chart))
                first_chart = chart
            else:
                first_chart.add_series(x, y, label, plot_type,
                                       x_col=x_col, y_col=yc,
                                       row_start=s.topRow(),
                                       row_end=s.bottomRow())
        # Apply time or categorical tick labels after chart is built.
        if first_chart is not None:
            if is_time:
                first_chart._apply_time_x()
                first_chart._canvas.draw_idle()
            elif cat_labels is not None:
                first_chart._apply_categorical_x(cat_labels)
                first_chart._canvas.draw_idle()
            # Bar charts need a coordinated redraw for grouped offsets.
            if plot_type == "Bar":
                first_chart._redraw_bars()

        self._status_msg(
            f"Created {plot_type} chart", 3000)

    # ── Insert image ─────────────────────────────────────────────────

    def _insert_sparkline(self):
        sheet = self._active_sheet()
        if not sheet:
            return
        from .insert_ops import insert_sparkline
        insert_sparkline(sheet)

    def _insert_sparklines_bulk(self):
        sheet = self._active_sheet()
        if not sheet:
            return
        from .insert_ops import insert_sparklines_bulk
        insert_sparklines_bulk(sheet)

    def _remove_sparkline(self):
        sheet = self._active_sheet()
        if not sheet:
            return
        from .insert_ops import remove_sparklines
        remove_sparklines(sheet)

    def _insert_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Insert Image", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.gif *.svg);;All Files (*)")
        if not path:
            return
        from PyQt5.QtGui import QPixmap
        pm = QPixmap(path)
        if pm.isNull():
            QMessageBox.warning(self, "Image Error",
                                f"Could not load image:\n{path}")
            return
        self._place_image(pm, "Insert Image")

    def _place_image(self, pm, label="Insert Image"):
        """Create an EmbeddedImage on the active sheet (undoable)."""
        sheet = self._active_sheet()
        if not sheet:
            return
        from .embedded_image import EmbeddedImage, InsertImageCmd
        viewport = sheet.table.viewport()
        img = EmbeddedImage(pm, viewport)
        offset = len(getattr(sheet, '_images', [])) * 30
        img.move(40 + offset, 40 + offset)
        if not hasattr(sheet, '_images'):
            sheet._images = []
        sheet._images.append(img)
        if self._undo_stack is not None:
            self._undo_stack.push(InsertImageCmd(sheet, img, label))
        self._status_msg(label, 3000)

    def _make_shape_gallery(self):
        """A drop-down gallery of every shape, grouped by category in a
        multi-column icon grid (Excel-style)."""
        from .shape_gallery import ShapeGalleryMenu
        return ShapeGalleryMenu(self._draw_shape, self)

    def _draw_shape(self, shape_type="rectangle"):
        """Excel's way: pick a shape, then drag it out on the grid (a
        click gives the default size)."""
        from .plot_layout import is_layout_tab
        host = self._active_shape_host()
        if host is None:
            return
        if is_layout_tab(host) or not hasattr(host, "table"):
            self._insert_shape(shape_type)
            return
        from . import drawing
        drawing.start(host, shape_type)

    def _insert_shape(self, shape_type="rectangle"):
        """Create an EmbeddedShape on the active sheet (undoable)."""
        from .plot_layout import is_layout_tab
        host = self._active_shape_host()
        if host is None:
            return
        if is_layout_tab(host):
            host.insert_shape(shape_type)
            self._status_msg("Insert Shape", 3000)
            return
        sheet = host
        from .shapes import EmbeddedShape, InsertShapeCmd
        viewport = sheet.table.viewport()
        shape = EmbeddedShape(shape_type, viewport)
        if not hasattr(sheet, '_shapes'):
            sheet._shapes = []
        offset = len(sheet._shapes) * 24
        shape.move(60 + offset, 60 + offset)
        sheet._shapes.append(shape)
        if self._undo_stack is not None:
            self._undo_stack.push(
                InsertShapeCmd(sheet, shape, "Insert Shape"))
        self._status_msg("Insert Shape", 3000)

    def _make_equation_gallery(self):
        """A drop-down gallery of preset equations plus a 'new' entry."""
        from .equation import EquationGalleryMenu
        return EquationGalleryMenu(self._insert_equation, self)

    def _insert_equation(self, latex=None):
        """Create an EmbeddedEquation on the active sheet (undoable).

        ``latex`` None opens the editor for a fresh equation; a string
        inserts that preset directly.
        """
        sheet = self._active_sheet()
        if not sheet:
            return
        from .equation import EmbeddedEquation, InsertEquationCmd
        if latex is None:
            # The Word-style editor shared with kSlide and kTeX.
            from .mathedit.equation_editor import EquationEditorDialog
            dlg = EquationEditorDialog(self, show_layout=False)
            if dlg.exec_() != QDialog.Accepted or not dlg.latex().strip():
                return
            eq = EmbeddedEquation(dlg.latex(), 20, "#000000",
                                  sheet.table.viewport())
        else:
            eq = EmbeddedEquation(latex, 20, "#000000",
                                  sheet.table.viewport())
        if not hasattr(sheet, '_equations'):
            sheet._equations = []
        offset = len(sheet._equations) * 24
        eq.move(60 + offset, 60 + offset)
        sheet._equations.append(eq)
        if self._undo_stack is not None:
            self._undo_stack.push(
                InsertEquationCmd(sheet, eq, "Insert Equation"))
        self._status_msg("Insert Equation", 3000)

    # ── Format operations ────────────────────────────────────────────
    def _set_number_format(self, fmt: str):
        s = self._active_sheet()
        if not s:
            return
        sel = s.table.selectedRanges()
        if not sel:
            return
        from .sheet import SetNumberFormatCmd
        changes = []
        for rng in sel:
            for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                old_fmt = s._col_formats.get(c)
                s._col_formats[c] = fmt
                changes.append((c, old_fmt, fmt))
                s._reformat_column(c)
        if changes and self._undo_stack is not None:
            self._undo_stack.push(
                SetNumberFormatCmd(s, changes, "Number Format"))

    def _format_col_width(self):
        s = self._active_sheet()
        if not s:
            return
        col = s.table.currentColumn()
        if col >= 0:
            s._set_column_width(col)

    def _format_row_height(self):
        s = self._active_sheet()
        if not s:
            return
        cur = s.table.verticalHeader().defaultSectionSize()
        h, ok = QInputDialog.getInt(
            self, "Row Height", "Height (pixels):", cur, 10, 100)
        if ok:
            s.table.verticalHeader().setDefaultSectionSize(h)

    # ── Table Design (inline menu gallery) ──────────────────────────
    def _build_table_design_menu(self):
        """Populate the Table Design submenu with style thumbnails."""
        from .table_styles import BUILTIN_STYLES, _render_thumbnail
        from PyQt5.QtWidgets import (
            QWidgetAction, QWidget, QVBoxLayout, QGridLayout,
            QHBoxLayout, QCheckBox, QLabel, QPushButton, QGroupBox,
        )
        from PyQt5.QtGui import QIcon
        menu = self._table_design_menu
        menu.clear()

        # Options row (header / banding checkboxes).
        opts_widget = QWidget()
        opts_layout = QHBoxLayout(opts_widget)
        opts_layout.setContentsMargins(8, 4, 8, 4)
        self._td_header_check = QCheckBox("Header Row")
        self._td_header_check.setChecked(True)
        self._td_banded_check = QCheckBox("Banded Rows")
        self._td_banded_check.setChecked(True)
        opts_layout.addWidget(self._td_header_check)
        opts_layout.addWidget(self._td_banded_check)
        opts_layout.addStretch()
        opts_action = QWidgetAction(menu)
        opts_action.setDefaultWidget(opts_widget)
        menu.addAction(opts_action)
        menu.addSeparator()

        # Gallery per category.
        for category in ("Plain", "Grid", "List"):
            cat_styles = [s for s in BUILTIN_STYLES
                          if s.category == category]
            # Category label.
            lbl_widget = QWidget()
            lbl_layout = QHBoxLayout(lbl_widget)
            lbl_layout.setContentsMargins(8, 4, 8, 2)
            lbl = QLabel(f"<b>{category} Tables</b>")
            lbl_layout.addWidget(lbl)
            lbl_action = QWidgetAction(menu)
            lbl_action.setDefaultWidget(lbl_widget)
            menu.addAction(lbl_action)

            # Grid of thumbnails.
            grid_widget = QWidget()
            grid_layout = QGridLayout(grid_widget)
            grid_layout.setContentsMargins(8, 2, 8, 6)
            grid_layout.setSpacing(4)
            cols_per_row = 7
            for i, style in enumerate(cat_styles):
                btn = QPushButton()
                pm = _render_thumbnail(style)
                btn.setIcon(QIcon(pm))
                btn.setIconSize(pm.size())
                btn.setFixedSize(pm.width() + 6, pm.height() + 6)
                btn.setToolTip(style.name)
                btn.setFlat(True)
                btn.setStyleSheet(
                    "QPushButton:hover { border: 2px solid #3078c6; }")
                btn.clicked.connect(
                    lambda _, s=style: self._apply_table_style(s))
                grid_layout.addWidget(btn, i // cols_per_row,
                                      i % cols_per_row)
            grid_action = QWidgetAction(menu)
            grid_action.setDefaultWidget(grid_widget)
            menu.addAction(grid_action)

    def _apply_table_style(self, style):
        """Apply a table style to the current selection."""
        from .cellformat import BorderSpec
        self._table_design_menu.close()
        s = self._active_sheet()
        if not s:
            return
        sel = s.table.selectedRanges()
        if not sel:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "No Selection",
                "Select the cell range to format first.")
            return
        rng = sel[0]
        r0, r1 = rng.topRow(), rng.bottomRow()
        c0, c1 = rng.leftColumn(), rng.rightColumn()
        use_header = self._td_header_check.isChecked()
        use_banding = self._td_banded_check.isChecked()

        keys = []
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                keys.append((r, c))
        old = self._push_format_undo(s, keys)

        from PyQt5.QtWidgets import QTableWidgetItem
        s.table.blockSignals(True)
        try:
            for r in range(r0, r1 + 1):
                is_header = (r == r0 and use_header)
                data_row = r - r0 - (1 if use_header else 0)
                for c in range(c0, c1 + 1):
                    cf = self._cell_fmt(s, r, c)
                    it = s.table.item(r, c)
                    if it is None:
                        it = QTableWidgetItem("")
                        s.table.setItem(r, c, it)

                    # Background.
                    if is_header:
                        bg = style.header_bg
                    elif use_banding and data_row % 2 == 1:
                        bg = style.odd_bg
                    else:
                        bg = style.even_bg
                    cf.bg_color = bg
                    it.setBackground(QColor(bg))

                    # Text colour & font.
                    fg = style.header_fg if is_header else style.text_fg
                    cf.font_color = fg
                    it.setForeground(QColor(fg))
                    if is_header and style.header_bold:
                        cf.bold = True
                        ft = it.font()
                        ft.setBold(True)
                        it.setFont(ft)

                    # Borders.
                    bc = style.border_color
                    if bc:
                        if style.border_outer:
                            if r == r0:
                                cf.border_top = BorderSpec(color=bc)
                            if r == r1:
                                cf.border_bottom = BorderSpec(color=bc)
                            if c == c0:
                                cf.border_left = BorderSpec(color=bc)
                            if c == c1:
                                cf.border_right = BorderSpec(color=bc)
                        if style.border_inner:
                            if c < c1:
                                cf.border_right = BorderSpec(color=bc)
                            if r < r1:
                                cf.border_bottom = BorderSpec(color=bc)
                        if is_header and style.border_header_bottom:
                            cf.border_bottom = BorderSpec(
                                color=bc, width=2.0)
                        elif (not is_header and r == r0
                              and style.border_header_bottom):
                            cf.border_top = BorderSpec(
                                color=bc, width=2.0)
        finally:
            s.table.blockSignals(False)

        self._finish_format_undo(s, old, "Table Style")
        s.table.viewport().update()

    # ── Merge / Wrap ──────────────────────────────────────────────────
    def _merge_cells(self):
        s = self._active_sheet()
        if s:
            s.merge_selection()

    def _unmerge_cells(self):
        s = self._active_sheet()
        if s:
            s.unmerge_selection()

    def _toggle_wrap_text(self):
        s = self._active_sheet()
        if not s:
            return
        checked = self._wrap_act.isChecked()
        keys = self._selected_cell_keys()
        old = self._push_format_undo(s, keys) if s else None
        for r, c in keys:
            cf = self._cell_fmt(s, r, c)
            cf.wrap_text = checked
            it = s.table.item(r, c)
            if it is None:
                from PyQt5.QtWidgets import QTableWidgetItem
                it = QTableWidgetItem("")
                s.table.setItem(r, c, it)
            flags = it.flags()
            if checked:
                flags |= Qt.TextWordWrap
            else:
                flags &= ~Qt.TextWordWrap
            it.setFlags(flags)
            s.table.resizeRowToContents(r)
        self._finish_format_undo(s, old, "Wrap Text")

    # ── Format Cells dialog ────────────────────────────────────────
    def _open_format_cells_dialog(self):
        """Open the Format Cells dialog for the current selection."""
        from .format_dialog import FormatCellsDialog
        from .cellformat import CellFormat

        s = self._active_sheet()
        if not s:
            return

        ranges = s.table.selectedRanges()
        if not ranges:
            r = s.table.currentRow()
            c = s.table.currentColumn()
            if r < 0 or c < 0:
                return
            from PyQt5.QtWidgets import QTableWidgetSelectionRange
            ranges = [QTableWidgetSelectionRange(r, c, r, c)]

        first_r = ranges[0].topRow()
        first_c = ranges[0].leftColumn()
        cf = s._cell_formats.get((first_r, first_c), CellFormat())

        # Sample value for number format preview.
        sample = s._shadow.get((first_r, first_c), "")
        if not sample:
            it = s.table.item(first_r, first_c)
            sample = it.text() if it else ""

        # Current number format (cell overrides column).
        num_fmt = cf.number_format or s._col_formats.get(first_c, "General")

        dlg = FormatCellsDialog(cf, sample, self._PALETTE, num_fmt, self)
        if dlg.exec_() != QDialog.Accepted:
            return

        result = dlg.get_result()
        self._apply_format_cells_result(s, ranges, result)

    def _apply_format_cells_result(self, sheet, ranges, result):
        """Apply formatting result dict to all cells in *ranges*."""
        # Collect keys and snapshot old formats for undo.
        keys = []
        for rng in ranges:
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    keys.append((r, c))
        old_fmts = self._push_format_undo(sheet, keys)

        # Apply new formatting.
        for rng in ranges:
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    cf = self._cell_fmt(sheet, r, c)
                    it = sheet.table.item(r, c)
                    if it is None:
                        from PyQt5.QtWidgets import QTableWidgetItem
                        it = QTableWidgetItem("")
                        sheet.table.setItem(r, c, it)

                    # Number format.
                    if result.get("number_format") is not None:
                        nf = result["number_format"]
                        cf.number_format = nf if nf != "General" else None
                        # Refresh displayed text from raw value.
                        raw = sheet._shadow.get((r, c), it.text())
                        sheet.table.blockSignals(True)
                        it.setText(sheet._apply_cell_number_format(
                            raw, r, c))
                        sheet.table.blockSignals(False)

                    # Font properties.
                    f = it.font()
                    if result.get("bold") is not None:
                        cf.bold = result["bold"]
                        f.setBold(result["bold"])
                    if result.get("italic") is not None:
                        cf.italic = result["italic"]
                        f.setItalic(result["italic"])
                    if result.get("underline") is not None:
                        cf.underline = result["underline"]
                        f.setUnderline(result["underline"])
                    if result.get("font_family") is not None:
                        cf.font_family = result["font_family"]
                        f.setFamily(result["font_family"])
                    if result.get("font_size") is not None:
                        cf.font_size = result["font_size"]
                        f.setPointSizeF(result["font_size"])
                    it.setFont(f)

                    # Font color.
                    if result.get("font_color") is not None:
                        cf.font_color = result["font_color"]
                        it.setForeground(QColor(result["font_color"]))

                    # Alignment.
                    if result.get("alignment") is not None:
                        cf.alignment = result["alignment"]
                        it.setTextAlignment(result["alignment"])

                    # Wrap text.
                    if result.get("wrap_text") is not None:
                        cf.wrap_text = result["wrap_text"]
                        flags = it.flags()
                        if result["wrap_text"]:
                            flags |= Qt.TextWordWrap
                        else:
                            flags &= ~Qt.TextWordWrap
                        it.setFlags(flags)
                        sheet.table.resizeRowToContents(r)

                    # Fill.
                    if "bg_color" in result:
                        sheet.set_cell_bg(r, c, result["bg_color"])

                    # Borders.
                    for side in ("top", "bottom", "left", "right"):
                        key = f"border_{side}"
                        if key in result:
                            setattr(cf, key, result[key])

                    # Clean up empty formats.
                    if cf.is_empty():
                        sheet._cell_formats.pop((r, c), None)

        self._finish_format_undo(sheet, old_fmts, "Format Cells")
        sheet.table.viewport().update()

    # ── Formulas ─────────────────────────────────────────────────────
    def _insert_function(self, func_name: str):
        """Insert ``=FUNC()`` into the active sheet's formula bar."""
        s = self._active_sheet()
        if not s:
            return
        bar = s._formula_bar
        bar.setText(f"={func_name}()")
        bar.setFocus()
        # Place cursor between the parentheses.
        bar.setCursorPosition(len(bar.text()) - 1)

    def _autosum(self, func_name: str = "SUM"):
        """Excel's AutoSum: propose the range, or total a selection."""
        s = self._active_sheet()
        if s is not None:
            from .autosum import autosum
            autosum(s, func_name)

    def _insert_python_cell(self):
        """Switch the active sheet's formula bar into Python (=PY) mode."""
        s = self._active_sheet()
        if not s:
            return
        bar = s._formula_bar
        bar.set_python_mode(True)
        bar.setText("=PY\n")
        bar.setFocus()
        bar.setCursorPosition(len(bar.text()))

    def _open_insert_function_dialog(self):
        """Open the Insert Function dialog (Shift+F3)."""
        s = self._active_sheet()
        if s:
            s._open_insert_function()

    def _install_vba_udfs(self, sheet):
        """A sheet's formula namespace was built: add the VBA Functions."""
        if getattr(self, "_macro_project", None):
            from . import macros
            macros.install_on(self, sheet)

    def _open_macros(self):
        """View ▸ Macros (Alt+F8): run, edit, create or delete one."""
        from . import macros
        macros.open_macros_dialog(self)

    def _open_python_editor(self):
        """Developer ▸ Python: the workbook's Python modules and =PY
        cells in one editor."""
        from . import python_macros
        python_macros.open_editor(self)

    def _open_vba_editor(self):
        """The Visual Basic editor (Alt+F11)."""
        from . import macros
        macros.open_editor(self)

    def _open_solver(self):
        """Open the Solver Parameters dialog (non-modal)."""
        s = self._active_sheet()
        if s is None:
            return
        from .solver import SolverDialog
        dlg = SolverDialog(s, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()

    # ── MCP (Model Context Protocol) ─────────────────────────────────

    def mcp_bridge(self):
        """The MCP bridge for this window, created on first use."""
        if getattr(self, "_mcp_bridge", None) is None:
            from PyQt5.QtCore import QSettings
            from .mcp_bridge import ACCESS_LEVELS, DEFAULT_ACCESS, McpBridge
            self._mcp_bridge = McpBridge(self)
            level = QSettings("KherveSheet", "KherveSheet").value(
                "mcp/access", DEFAULT_ACCESS)
            self._mcp_bridge.set_access(
                level if level in ACCESS_LEVELS else DEFAULT_ACCESS)
            self._mcp_bridge.tool_invoked.connect(
                lambda name, _s: self._status_msg(f"MCP: {name}", 3000))
        return self._mcp_bridge

    def start_mcp_if_enabled(self):
        """Re-open the bridge when the user left it on last session."""
        from PyQt5.QtCore import QSettings
        settings = QSettings("KherveSheet", "KherveSheet")
        if settings.value("mcp/enabled", False, type=bool):
            self.mcp_bridge().start()

    def _open_mcp_dialog(self):
        """Open the MCP server control panel (non-modal)."""
        from .mcp_dialog import McpServerDialog
        dlg = McpServerDialog(self.mcp_bridge(), self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()

    def _open_fitting(self):
        """Open the Curve Fitting dialog (lmfit-based, non-modal)."""
        s = self._active_sheet()
        if s is None:
            return
        from .fitting import FittingDialog
        dlg = FittingDialog(s, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()

    def _toggle_ai_chat(self, checked):
        """Show or hide the AI Chat sidebar dock.

        The dock works with any configured provider (Anthropic, Mistral,
        Ollama); missing-library or missing-key errors surface in the
        chat when a message is sent, not here.
        """
        if checked:
            if not hasattr(self, '_ai_dock'):
                from .ai_chat import AiChatDock
                self._ai_dock = AiChatDock(self)
                self.addDockWidget(Qt.RightDockWidgetArea, self._ai_dock)
            self._ai_dock.show()
            self._ai_dock.raise_()
        elif hasattr(self, '_ai_dock'):
            self._ai_dock.hide()
        self._settings.setValue("ai/chat_visible", checked)

    def _on_ai_dock_closed(self):
        """Sync the toggle when the dock is closed via its own X button.

        Called from ``AiChatDock.closeEvent``; updates the checkable
        action without re-entering ``_toggle_ai_chat`` (which would hide
        an already-closing dock).
        """
        if self._ai_chat_act.isChecked():
            self._ai_chat_act.blockSignals(True)
            self._ai_chat_act.setChecked(False)
            self._ai_chat_act.blockSignals(False)
            self._settings.setValue("ai/chat_visible", False)

    def _open_science_tool(self, dialog_cls):
        """Open a Science data-analysis tool dialog (non-modal)."""
        s = self._active_sheet()
        if s is None:
            return
        dlg = dialog_cls(s, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()

    # ── View modes ───────────────────────────────────────────────────
    def _set_view_mode(self, mode: str):
        """Normal, Page Layout or Page Break Preview (see page_views)."""
        from . import page_views
        page_views.set_view(self, mode)

    def _toggle_gridlines(self):
        """Show or hide grid lines on the active sheet."""
        show = self._gridlines_act.isChecked()
        for s in self._workbook.all_sheets():
            s.table.setShowGrid(show)

    def _toggle_headings(self):
        """Show or hide row/column headers on the active sheet."""
        show = self._headings_act.isChecked()
        for s in self._workbook.all_sheets():
            s.table.horizontalHeader().setVisible(show)
            s.table.verticalHeader().setVisible(show)

    # ── Printing ─────────────────────────────────────────────────────
    def _open_print_dialog(self):
        """Open the single, unified print dialog.

        Covers preview, orientation, paper size, margins, scaling, print
        area / selection, gridline & heading toggles, printing and PDF
        export — everything print-related in one place.
        """
        s = self._active_sheet()
        if not s:
            return
        from khervesheet.printing import open_print_dialog
        wb = self._workbook
        name = wb.tabs.tabText(wb.tabs.currentIndex()) if wb else "Sheet1"
        self._page_setup_state = open_print_dialog(
            self, s,
            state=getattr(self, '_page_setup_state', {}),
            sheet_name=name,
            undo_stack=s._undo_stack,
        )

    # ── Data operations ──────────────────────────────────────────────
    def _set_designation(self, desig: str):
        s = self._active_sheet()
        if not s:
            return
        sel = s.table.selectedRanges()
        if not sel:
            return
        for rng in sel:
            for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                s.set_designation(c, desig)
        self._status_msg(
            f"Set column(s) as {desig}", 2000)

    def _sort_asc(self):
        s = self._active_sheet()
        if s:
            col = s.table.currentColumn()
            if col >= 0:
                s._sort_column(col, Qt.AscendingOrder)

    def _sort_desc(self):
        s = self._active_sheet()
        if s:
            col = s.table.currentColumn()
            if col >= 0:
                s._sort_column(col, Qt.DescendingOrder)

    # ── Statistics ───────────────────────────────────────────────────
    def _show_statistics(self):
        s = self._active_sheet()
        if not s:
            return
        import numpy as np
        sel = s.table.selectedRanges()
        if not sel:
            QMessageBox.information(self, "Statistics",
                                    "Select cells first.")
            return
        vals = []
        for rng in sel:
            for r in range(rng.topRow(), rng.bottomRow() + 1):
                for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                    it = s.table.item(r, c)
                    if it:
                        try:
                            vals.append(float(it.text()))
                        except ValueError:
                            pass
        if not vals:
            QMessageBox.information(self, "Statistics",
                                    "No numeric data selected.")
            return
        arr = np.array(vals)
        msg = (f"Count: {len(arr)}\n"
               f"Sum: {np.nansum(arr):.6g}\n"
               f"Mean: {np.nanmean(arr):.6g}\n"
               f"Std Dev: {np.nanstd(arr):.6g}\n"
               f"Min: {np.nanmin(arr):.6g}\n"
               f"Max: {np.nanmax(arr):.6g}\n"
               f"Median: {np.nanmedian(arr):.6g}")
        QMessageBox.information(self, "Statistics", msg)

    # ── Progress bar ─────────────────────────────────────────────────
    def _show_progress(self, show: bool, message: str = "Loading…"):
        if show:
            self._progress.setValue(0)
            self._progress.show()
            self._status_label.setText(message)
            # Force an immediate paint so the bar is visible during the
            # slow file-parse phase that runs before the per-row loop.
            self._progress.repaint()
            self._status_label.repaint()
            QApplication.processEvents()
        else:
            self._progress.hide()
            self._status_label.setText("Ready")

    # ── Help ─────────────────────────────────────────────────────────
    def _open_preferences(self):
        from .preferences import PreferencesDialog
        dlg = PreferencesDialog(self)
        dlg.exec_()

    def _show_about(self):
        import sys
        from ._version import display_version
        import matplotlib
        import numpy
        try:
            import scipy
            scipy_ver = scipy.__version__
        except ImportError:
            scipy_ver = "N/A"
        try:
            import lmfit
            lmfit_ver = lmfit.__version__
        except ImportError:
            lmfit_ver = "N/A"
        try:
            import openpyxl
            openpyxl_ver = openpyxl.__version__
        except ImportError:
            openpyxl_ver = "N/A"
        try:
            import h5py
            h5py_ver = h5py.__version__
        except ImportError:
            h5py_ver = "N/A"
        try:
            import pygit2
            pygit2_ver = pygit2.__version__
        except ImportError:
            pygit2_ver = "N/A"
        try:
            import qtawesome
            qtawesome_ver = qtawesome.__version__
        except (ImportError, AttributeError):
            qtawesome_ver = "N/A"

        from PyQt5.QtCore import QT_VERSION_STR, PYQT_VERSION_STR

        QMessageBox.about(
            self, f"About {DISPLAY_NAME}",
            f"<h2>{DISPLAY_NAME}</h2><p>formerly KherveSheet</p>"
            f"<p><b>Version {display_version()}</b> "
            f"({__version__})</p>"
            f"<hr>"
            f"<p>{DISPLAY_NAME} is a spreadsheet application with the familiar "
            f"look and feel of Microsoft Excel, built specifically for "
            f"scientists and researchers. It combines data analysis, "
            f"curve fitting, solver, and Origin-class plotting with "
            f"layout tabs for multi-plot publication-ready figures, "
            f"extensive templates and worked examples.</p>"
            f"<p><b>Author:</b> Gwilherm Kerherve &mdash; "
            f"Imperial College London<br>"
            f"<a href='https://github.com/gkerherve'>github.com/gkerherve</a></p>"
            f"<hr>"
            f"<p><b>Built with:</b> "
            f"Python {sys.version.split()[0]}, "
            f"Qt {QT_VERSION_STR}, "
            f"PyQt5 {PYQT_VERSION_STR}, "
            f"matplotlib {matplotlib.__version__}, "
            f"NumPy {numpy.__version__}, "
            f"SciPy {scipy_ver}, "
            f"lmfit {lmfit_ver}, "
            f"openpyxl {openpyxl_ver}, "
            f"h5py {h5py_ver}, "
            f"pygit2 {pygit2_ver}, "
            f"QtAwesome {qtawesome_ver}</p>"
            f"<hr>"
            f"<p>Copyright &copy; 2026 Gwilherm Kerherve<br>"
            f"Licensed under the "
            f"<a href='https://www.gnu.org/licenses/gpl-3.0.html'>"
            f"GNU General Public License v3.0</a></p>")

    def _show_python_help(self):
        # Prefer the rich, 100-example HTML page (opens in the browser);
        # fall back to the in-app quick-reference dialog.
        import os
        from . import resources
        page = resources.package_file("python_help.html")
        if os.path.exists(page):
            from PyQt5.QtGui import QDesktopServices
            from PyQt5.QtCore import QUrl
            QDesktopServices.openUrl(QUrl.fromLocalFile(page))
            return
        from .python_engine import show_python_help
        show_python_help(self)

    def _open_user_guide(self, anchor: str = ""):
        from .title_search import open_guide
        open_guide(self, anchor)

    def _open_github(self):
        from PyQt5.QtGui import QDesktopServices
        from PyQt5.QtCore import QUrl
        QDesktopServices.openUrl(
            QUrl("https://github.com/gkerherve/KherveSheet"))

    # ── Updates ──────────────────────────────────────────────────────
    def _update_manager(self):
        """Lazily built so a source checkout never pays for the import."""
        mgr = getattr(self, "_updater", None)
        if mgr is None:
            from .updater import UpdateManager
            mgr = self._updater = UpdateManager(self)
        return mgr

    def _check_for_updates(self):
        self._update_manager().check_now()

    def start_update_check(self):
        """Silent startup check — a no-op unless it's warranted."""
        try:
            self._update_manager().start_background_check()
        except Exception:
            # An updater that can't start must never block the app.
            pass
