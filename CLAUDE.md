# KherveSheet — notes for Claude

KherveSheet is an Excel-inspired spreadsheet workbench built on PyQt5 +
matplotlib. The goal is to mirror the look and workflow of Microsoft
Excel without literally copying their code, icons, or branded assets,
while reusing KhervePlot's plotting engine for embedded charts.

## Build / run

- Python 3.12 / 3.13 with PyQt5 + matplotlib + numpy.
- Run via `python KherveSheet.py` or `python -m khervesheet`.
- Optional libs: openpyxl (Excel import/export), h5py (native .ksheet format).
- Crash log: `%TEMP%/khervesheet_crash.log`.
- **Version string** is derived at runtime in `_version.py` from
  `git rev-list --count HEAD` and `git rev-parse --short HEAD`,
  cached with `lru_cache`. Falls back to `_FALLBACK = "0.1.0"`
  outside a git checkout. Title bar reads `KherveSheet v0.1.N+sha`.

## File size policy

Every module in `khervesheet/` should stay near **1500 lines**. If a
change would push a file meaningfully past that, split the new code
into a new module and import.

## Project layout

- `KherveSheet.py` — entry script.
- `khervesheet/` — package; `python -m khervesheet` is the alternative entry.
  - `__init__.py`   — constants, version import.
  - `__main__.py`   — module entry point.
  - `_version.py`   — git-based version string.
  - `app.py`        — `main()`, app icon, crash log, QSS styling.
  - `sheet.py`      — `SheetWidget` (single grid tab with formula bar).
  - `core/` — the calculation engine with **no Qt** (runs in Pyodide for KherveCELL):
    - `functions.py` — the ~290-function library, `build_namespace(host)`.
    - `compiler.py` — `compile_formula(formula, ns, ns_lower)`: formula text → code.
    - `values.py` — `CellValues` mixin (_C/_RANGE/_COL/_XC readers) over `_cell_text(r, c)`;
      `SheetWidget` and `engine.Sheet` both inherit it.
    - `refs.py` — A1 helpers, `parse_cell_refs`, `shift_formula`, cross-sheet refs.
    - `numbers.py` — `format_number`, `format_value`. `catalog.py` — function catalogue.
    - `engine.py` — Qt-free `Workbook`/`Sheet` mirroring the desktop's typing, recalc,
      cross-sheet refresh and file loading; new sheets are 5,000 × 50.
      `Workbook.range_values("Sheet2!B2:B9")` reads a range. =PY cells run only after
      `Workbook.enable_python(trusted=…)` (hashes from `core.python.source_hash`).
    - `charts.py` — chart drawing without Qt: `plot_one`, `plot_pie`, time parsing (moved
      from graph.py / pie_options.py, which re-export them) and `render_chart(spec, read)`
      → SVG + trendline fits, from the chart spec KherveCELL shares (see its docstring).
    - `tables.py` — Excel tables (ListObjects): `Table` (per sheet in `_tables`,
      a list always mutated in place), styles, AutoExpansion, calculated columns,
      and structured references (`Sales[Qty]`, `[@Qty]`, `Sales[#All]`) expanded
      to A1 ranges at evaluation and dependency time (`CellValues._expand_tables`;
      workbooks give `all_tables()`), `file_form` for .xlsx.
    - `fitting.py` — trendline models, `fit_series`, `TrendlineInfo` (moved from
      trendline.py, which re-exports them).
    - `solver.py` — the Solver (`solve(host, Problem)`, Powell / SLSQP / evolutionary,
      multistart, clipping); `solver.SolverDialog` and KherveCELL both run it.
    - `python.py` — =PY runtime without Qt (ks()/ks_set(), spills, figures as SVG, a
      per-line time limit that needs no thread).
    - Parity is enforced: `tests/test_formula_golden.py` (245 formulas, golden JSON in
      `tests/data/`) and `tests/test_core_engine.py` (engine vs desktop, typed side by side).
      Change formula behaviour on purpose only, then regenerate with
      `KHERVESHEET_WRITE_GOLDEN=1`.
  - `workbook.py`   — `WorkbookWidget` (QTabWidget managing sheets).
  - `graph.py`      — `EmbeddedChart` (matplotlib chart overlaid on grid viewport).
  - `axis_dialog.py` — `AxisPropertiesDialog` (per-axis config: scale, title, ticks, grids).
  - `cellformat.py`  — `CellFormat`, `BorderSpec`, `CellFormatDelegate` (fill + borders).
  - `format_dialog.py` — `FormatCellsDialog` (Excel-style multi-tab cell formatting dialog).
  - `mainwindow.py` — `MainWindow` shell: menus, toolbars, status bar, I/O (CSV/Excel/HDF5).
  - `formula_engine.py` — cell formula parser & evaluator.
  - `undo_commands.py` — QUndoCommand classes.
  - `insert_ops.py`  — Insert menu ops: checkbox, dropdown, link, comment/note, emoji, transpose, spell-check.
  - `cell_buttons.py` — clickable cell buttons: a cell that writes a
    value into a target and/or re-runs a `=PY` cell. Modes `toggle`,
    `set`, `pulse`; painted by `CellFormatDelegate`, saved with the
    other insert-ops metadata, created from Insert ▸ Button or the
    `insert_control` tool.
  - `solver.py`     — `SolverDialog` (Excel-style optimisation: min/max/target via scipy);
    `solve_headless()` runs the same dialog with no window for scripted/MCP callers.
  - `trendline.py`  — `TrendlineDialog` (curve fitting: 23+ models via scipy, goodness-of-fit report);
    `fit_series()` is the Qt-free fit behind both the dialog and the tool layer.
  - `fit_models.py` — `FitFunction` registry wrapping every built-in lmfit model plus a custom-function builder (compiles an expression in `x` into an lmfit model); linear/poly/Shirley/Tougaard backgrounds.
  - `fitting.py`    — `FittingDialog` (KherveFitting-style lmfit peak fitting: add any lmfit/custom function, per-peak parameter editor with value/min/max/vary, pick background, live plot + fit report, write components back to sheet).
  - `icons.py`      — qtawesome icon factory (themed MDI + custom QPainter plot glyphs).
  - `updater.py`    — silent auto-updater: polls the `Kherve-Downloads`
    releases API (tag prefix `khervesheet-v`), downloads and checksums the
    Inno installer (Windows) or the per-arch DMG (macOS) in the background,
    prompts to restart, hands over to a detached batch / sh helper.
    Frozen builds only.
  - `splash.py`     — painted startup splash (green, app mark, fitted peak)
    with the step/progress bar `main()` drives.
  - `git_backend.py` — per-document Git repo: auto-commit, push, pull, history, branches (pygit2).
  - `history_dialog.py` — `HistoryDialog` commit browser with DAG graph, diff view, restore.
  - `collab/` — live co-editing (File ▸ Live Sharing), pycrdt/Yjs over WebSocket:
    - `model.py` — Qt-free doc layout (flat maps `sheets`/`cells`/`formats`/`widths`,
      keys `"<sheet id>|r,c"`), workbook snapshots and diffs. Cells hold *sources*.
    - `session.py` — `LiveSession`: `QWebSocket` on the GUI thread, Yjs sync protocol,
      local edits found by diffing on undo-stack moves + a 1.5 s poll, remote edits
      applied via `_on_cell_changed` with `sheet._collab_applying` set (no undo push);
      remote `=PY` only runs after `_confirm_python_trust("live:<room>")`.
    - `server.py` — relay (`python -m khervesheet.collab.server`), SQLite-persisted
      rooms; `BackgroundServer` hosts it in-app on a thread.
    - `dialogs.py` — Share/Join/Invite dialogs and the status-bar indicator.
    - **KherveDOC sharing** (the default): a shared workbook is a KherveDOC
      document of kind "sheet"; KherveDOC keeps it, controls access and relays edits.
      - `kherve_doc.py` — REST client (session cookie `docs_sessionid`, CSRF
        `csrftoken` + `X-CSRFToken`, Origin = the KherveDOC address; dev API on :8071).
      - `signin.py` — sign-in in a private QWebEngine window; session kept in QSettings.
      - `hocuspocus.py` — KherveDOC's collaboration protocol: varString(document)
        + y-websocket message; an empty auth token first. `LiveSession(kherve_doc=…)`
        uses it, loads the saved content first and PATCHes content back (the server
        keeps nothing); `ws://localhost` is dialled as 127.0.0.1 (Qt + Colima IPv6).
      - `kherve_doc_ui.py` — collaborators' cursors on the grid (box + name, header
        tint), the Shared dialog (invite by e-mail) and Open from KherveDOC.
      - Presence is published as `kherveCell: {sheetId,row,col,name,color}`, the
        field KherveCELL (web) uses, so desktop and browser see each other.
    - `charts.py` — charts in the shared `charts` map: `spec_from_chart` /
      `chart_from_spec` convert between `EmbeddedChart` and KherveCELL's chart spec;
      the session publishes desktop charts on each flush and redraws remote ones
      (charts from grid columns only; spec fields the desktop cannot express are kept).
    - Not yet synced: merges, row heights, charts/images/shapes, notes, checkboxes;
      row/column insert and sort resend cells by position.
  - `mcp_server.py`  — stdio MCP server an external host (Claude Desktop,
    Claude Code, Cursor, Zed) launches. Pure stdlib, no Qt: it forwards
    JSON-RPC `tools/call` over a loopback socket. Also reachable as
    `KherveSheet.exe --mcp-server`.
  - `mcp_bridge.py`  — `McpBridge`, the in-app half: a token-authenticated
    127.0.0.1 listener that runs `AiToolExecutor` tools on the GUI thread,
    one undo macro per mutating call.
  - `mcp_dialog.py`  — `McpServerDialog`, opened from
    **AI ▸ Connect to Claude (Simple)…** (enable the bridge, choose the
    access level — **full** by default — connect an application). Says
    nothing about MCP: it tells the user which application to connect,
    to restart it, and to then mention KherveSheet in the chat, which is
    the step with no visible cue. See `docs/MCP.md`.
  - `mcp_hosts.py`   — Qt-free config-file writer: detects Claude
    Desktop / Claude Code / Cursor / Windsurf / VS Code / Cline /
    LM Studio / Zed and merges KherveSheet's entry in, with a
    backup and an atomic replace. `Host.for_file()` handles any
    other client the user points at. `shape` is the top-level key
    (`mcpServers`, or `servers` for VS Code).
  - `mcp_http.py`    — `McpHttpServer`: MCP over Streamable HTTP on
    127.0.0.1 for clients that take a URL instead of a command.
    Same bridge, same token, same access level; validates `Origin`
    against DNS rebinding.
  - `ai_charts.py`   — chart tools for both tables: `insert_chart`,
    `modify_chart`, `style_chart`, with their schemas next to the code
    that runs them (series styling, fills, legend, fonts, presets).
  - `ai_charts_extra.py` — the rest of the chart system as tools:
    `add_chart_series`, `remove_chart_series`, `add_trendline`,
    `configure_axis`, `annotate_chart`, `export_chart`.
  - `ai_tools_extra.py` — document I/O (open/save/new) and analysis
    (`run_solver`, `fit_trendline`, `fit_peaks`) tools, registered into
    `AiToolExecutor` at construction.
  - `ai_tools_schema.py` — `EXTRA_TOOLS`, the input schemas for those.
    An MCP host writes its own system prompt, so anything an agent must
    know belongs in these descriptions.
  - `peakfit.py`     — Qt-free lmfit peak-fitting core shared by
    `FittingDialog` and the tool layer.
  - `core/vba/` — Excel VBA macros with **no Qt**: `extract` (modules out of
    an .xlsm/.xls, MS-OVBA compression), `cfb` (compound-file reader/writer),
    `lexer`/`parser`/`interp` (the language: Variants, ByRef, On Error,
    classes, Collection/Dictionary), `builtins` (~120 VBA functions),
    `excel`/`excel_range` (Application, Workbook, Worksheet, Range … over an
    abstract `Host`, 0-based), `engine_host` (Host over `core.engine`),
    `project_writer` + `package` (write vbaProject.bin and an .xlsm),
    `cond` (#If/#Const, compiled as 64-bit Windows Excel), `flow` (GoSub,
    On n GoTo, labels in loops), `fileio` (Open/Print #/Line Input/Dir/Kill…),
    `winapi` (Declare: GetTickCount, Sleep, time zones, rtcCallByName… in
    Python; StrPtr/ObjPtr are tokens, not memory; others error 453),
    `regexp` (VBScript.RegExp), `events` (Event/RaiseEvent/WithEvents),
    `excel_tables` (ListObjects/ListObject/ListColumns/ListRows over
    `Host.tables`; the desktop's table menu runs the same functions),
    `record` (the macro recorder's writer: sheet state before/after →
    VBA statements, absolute or relative to the start cell).
    `pyxl` (Excel's objects and VBA's functions for Python: `install(g)`
    puts them in a namespace's builtins, `running(g, interp)` binds
    Range/Cells/ActiveSheet to a host for a macro run; `VbaClass` with
    `Property`/`IndexedProperty` for class modules, `XlDate` (dates that
    subtract as days), `Null`, one shared `Err`, `Declared` for Declare
    over `winapi`; `Application.Run` finds Python functions), `to_python`
    (VBA → Python, comments kept, class modules → classes — those,
    Enums, Declares and the ByRef analysis in `to_python_classes` —, ByRef args
    returned — a Function's after its result —, a Declare's text kept
    in a `# VBA:` comment, `# Set` on ambiguous Sets, TODO lines for
    GoTo/files) and `from_python` (Python → VBA for code VBA can
    express; `convert_project` for several modules, whose classes come
    back as class modules in `Result.classes`), with `py_classes`
    (classes → class modules, Enums, which functions give objects) and
    `py_collections` (dicts → Scripting.Dictionary, `.append`,
    comprehensions). `tests/test_python_dev.py` runs every converted
    macro on the engine against the original; `tests/test_vba_python_libs.py`
    runs VBA-JSON / VBA-Dictionary's specs in Python and after VBA →
    Python → VBA.
    `install_udfs` puts public VBA Functions into a formula namespace.
    Excel's other objects: `excel_books` (Workbooks.Open/Add/SaveAs — a
    `BookHost` per other workbook, saved by changing only its changed cells),
    `excel_more` (Worksheet/Application extras: comments, hyperlinks,
    AutoFilter, shapes, dialogs, OnTime), `range_more`, `excel_charts`,
    `excel_cond` (FormatConditions), `excel_names`, `excel_events`
    (Worksheet_Change & co: `fire(app, sheet, event, …)`), `excel_constants`
    (xl…/mso… values), `filesystem` (FileSystemObject), `host_store` (what a
    Host keeps for these objects). Pivot tables and other programs'
    objects (Outlook, Word) are not supported.
    UserForms: `oforms` (reads a form's designer storage, MS-OFORMS, into
    `Item`s; damage goes to `props["_problems"]`, never raised),
    `oforms_write` (`build(Item)` → its streams, for forms made here; a
    form read from a file keeps its own in `VbaModule.designer`), `forms`
    (`UserForm`, `Forms` = `interp.forms`: Show/Hide/Load/Unload, events,
    focus) and `forms_controls` (Label … RefEdit). A control tells the
    screen through a `FormView` (`Host.form_view`), which calls the
    `user_…` methods back; the one in `forms` shows nothing and runs
    `EngineHost.on_form(form)` as the user.
    `tests/test_vba_examples.py` runs VBA-JSON and VBA-Dictionary with their
    own Excel-TDD specs (MIT code in `tests/data/vba/examples/`).
  - `tables_ui.py`  — tables on the grid: Insert ▸ Table (Ctrl+T), Format as
    Table gallery, the right-click Table menu, painting the style under the
    cells' own formats, `TablesCmd` undo; saved in the insert-ops metadata
    and as native .xlsx tables.
  - `core/names.py` + `names_ui.py` — defined names (`wb.defined_names`),
    used by formulas and macros, saved in both file formats; Name Manager.
  - `vba_host.py`   — `DesktopHost`: the Host over the live grid; a macro's
    writes become one `_BulkWriteUndo` macro on the undo stack, opened at
    the first change (`touch()`), so a macro that only reads leaves none.
    `vba_host_more.py` (`HostMore`) — hidden rows/sheets, merges, notes,
    charts, filters, names, OnTime; `show_books` gives workbooks a macro
    left open a window of their own.
  - `vba_forms.py` + `vba_form_widgets.py` — `QtFormView`: UserForms as
    dialogs. A modal form has its own event loop inside the macro (same
    undo step); each event of a modeless form is a run of its own.
    Handler errors go through `fail` / `raise_failure`, never into Qt.
    Points × 4/3 = pixels; always Excel's light colours.
    `macros.show_form` = F5 on a form. There is no form designer.
  - `vba_events.py` — `EventHub`: runs event macros by watching the undo
    stack (Change), the selection and the tabs; undo/redo fires none.
  - `xlsx_buttons.py` — an .xlsm's form buttons → cell buttons with their
    macro; drawn shapes keep theirs in `EmbeddedShape._macro`.
  - `macros.py`     — `MacroProject` (the window's modules, kept in
    `.ksheet` attr `vba_project` and written into .xlsm on export), the
    Macros dialog (Alt+F8), the Visual Basic editor (Alt+F11, Immediate
    window), run/compile error dialogs. Code edits are `MacroCodeCmd`s.
    `MacroProject.all_modules()` adds the loaded add-ins' modules.
  - `macro_security.py` — Trust Center levels (notify by default: opened
    macros wait under a yellow bar for Enable Content, then Auto_Open /
    Workbook_Open run; trusted = path + code hash). Disabled macros
    don't run and their UDFs are #NAME?. Settings go to a dict when
    `KHERVESHEET_ADDIN_DIR` is set (tests).
  - `macro_recorder.py` — Developer ▸ Record Macro: watches the undo
    stack, diffs the sheets after each step (cells, formats, borders,
    widths, heights, merges; row/column inserts and sheets by command),
    stores the Sub as one `MacroCodeCmd`; `' Keyboard Shortcut:` comments
    become QShortcuts (`install_shortcuts`).
  - `addins.py`     — Add-ins (.xlam/.xlsm/.xls/.bas) loaded in every
    workbook, and the Personal Macro Workbook (`PERSONAL.bas`).
  - `form_controls.py` — in-cell spin button, scroll bar, option button
    (grouped by cell link), list box, group box; `sheet._cell_controls`,
    `ControlCmd` undo, Format Control dialog, saved in insert-ops data.
  - `python_macros.py` — the workbook's Python modules (`.ksheet` attr
    `py_modules`, `PyModulesCmd` undo; a file's modules wait for trust,
    then run before its =PY cells): shared code for =PY cells, and
    Python macros (no-argument functions, listed in Alt+F8, one undo
    step per run through `DesktopHost`). `from_vba` / `to_vba` convert.
  - `python_editor.py` — Developer ▸ Python (Alt+Shift+F11): modules and
    every =PY cell by sheet, a console, From VBA / To VBA.
  - `excel_icons_dev.py` — the Developer tab's painted icons.
  - `developer.py`  — the Developer tab's window actions (shared with
    Tools ▸ Macro), Design Mode, Properties, View Code.
  - `xml_maps.py` + `core/xml_maps.py` — XML Import (as a table with an
    XML map), Refresh, Export, Source, Map Properties; maps per sheet
    in insert-ops data. Values starting "=" get a leading space.
- `examples/macros/` — VBA example workbooks built by
  `examples/build_macros.py`; `tests/test_vba_window.py` clicks every button.
- `requirements.txt`, `LICENSE` (GPL-3.0).
- Packaging — one PyInstaller spec, two platform tails:
  - `KherveSheet.spec` — shared Analysis; branches on `sys.platform` for
    the icon (.ico/.icns), UPX (off on macOS — it breaks Mach-O) and a
    `BUNDLE()` step that produces `KherveSheet.app`.
  - `tools/generate_icon.py` — renders the app mark into a multi-res
    `.ico` or `.icns`; the format follows the output extension.
  - `KherveSheet_setup.iss` — Windows Inno Setup installer.
  - `tools/make_dmg.sh` + `.github/workflows/macos-build.yml` — macOS
    DMG, built on GitHub runners (arm64 + x86_64). Ad-hoc signed only,
    not notarized; see `README.macos.md`.

## UI conventions

- **Excel-style grid**: columns A, B, C, ... Z, AA, AB...; rows 1-based.
- **No meta rows** (unlike KhervePlot). Column headers are letters only.
- **Formula bar at top**: `[Cell ref] [=] [formula input]`.
- **Fill handle**: cross at bottom-right of selection for drag-fill.
- **Bottom sheet tabs**: Sheet1, Sheet2, Sheet3 — renameable by double-click.
- **Embedded charts**: movable/resizable matplotlib plots overlaid on grid.
- **Single chart layer** (unlike KhervePlot's multi-layer system).
- **Number formats**: General, Number (0.0 through 0.0000), Scientific,
  Percentage, Currency, Date, Time, Text.
- **Window style**: Fusion as default.

## Tool layer (AI chat + MCP)

The tools in `ai_tools.py` / `ai_tools_extra.py` are reachable two
ways: the built-in chat (which supplies a system prompt) and any MCP
client (which does not — the host writes its own). **Any constraint
that matters must therefore be enforced in the executor or stated in
the tool's schema description, never only in the chat prompt.**

Two tables, one executor:

- `ai_backend.TOOLS` — what the chat is offered (the grid, charts,
  formatting, the function catalogue).
- `ai_backend.MCP_TOOLS` — `TOOLS + EXTRA_TOOLS`, what an MCP client is
  offered. The extras (document I/O, Solver, fitting) are withheld from
  the chat on purpose: in the window those are menu items the user
  drives, while an MCP client has no menus.

`AiToolExecutor` dispatches every name in either table, so a new tool
only has to be added to the right schema list.

## Undo / redo policy

**Every user-visible change must be undoable.** Cell edits, formatting
changes (fill, font, borders, alignment, number format), paste, clear,
and drag-fill all push `QUndoCommand` instances onto the shared undo
stack.  When adding a new action that modifies cell content or
formatting, always create or reuse an undo command for it.

## Persistence policy

**All cell and chart properties must be saved and restored.** Every
field on `CellFormat` (font, fill, borders, alignment, number format,
wrap text) and every chart axis property must round-trip through the
`.ksheet` (HDF5) format.  When adding a new property, update both
`to_dict()`/`from_dict()` in the data class and the save/load code in
`mainwindow.py`.

## Commit / push policy

**Every change must land as a commit on the `dev` branch and be pushed
immediately.** No batching. No exceptions. No `Co-Authored-By:` trailer.

Commit subjects under 70 chars; body explains *why*, not what.

**Commit message prefix** — every subject line must start with one of:

- `fix:` — bug fix
- `feat:` — new feature or option
- `refactor:` — code restructuring, no behavior change
- `style:` — formatting, UI tweaks
- `docs:` — documentation only
- `perf:` — performance improvement

## Licensing

GPL-3.0. New source files must carry the short GPL notice at the top.

## How formulas see cells (Excel rules)

- A reference gives the cell's value: numbers at **full precision** (hosts
  record the exact number behind the rounded text with `_remember_value`; a
  cell rewritten another way falls back to its text), text as text, empty as
  `BLANK` (0 in arithmetic, "" as text). Ranges are `core.values.Range`: the
  values row by row plus `.grid` (rows × columns) for lookups.
- The compiler leaves "text in quotes" alone, supports `=`/`<>` comparisons,
  `&`, `""` inside text, and makes IF/IFS/IFERROR/IFNA arguments lazy.
- Errors are Excel's: #DIV/0!, #VALUE!, #NAME?, #NUM!, #REF!, #N/A.

## Known differences from Excel (still)

- A TRUE/FALSE cell reads as 1/0 (Excel keeps a boolean; shows TRUE).
- Numbers show 2 decimals by default (rounded once from the exact value, halves
  away from zero: 0.125 → 0.13); very large ones as 1.00E+20.
- IRR/NPV-style functions take separate numbers as well as ranges.
