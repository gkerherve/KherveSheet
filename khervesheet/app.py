"""Application entry point.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

import faulthandler
import os
import sys
import tempfile

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication, QStyleFactory

from . import APP_NAME


_CRASH_LOG_FILE = None


def _enable_crash_logging():
    global _CRASH_LOG_FILE
    try:
        path = os.path.join(tempfile.gettempdir(), "khervesheet_crash.log")
        _CRASH_LOG_FILE = open(path, "a+", encoding="utf-8", buffering=1)
        _CRASH_LOG_FILE.write("\n=== KherveSheet start ===\n")
        _CRASH_LOG_FILE.flush()
        faulthandler.enable(file=_CRASH_LOG_FILE, all_threads=True)
        try:
            sys.stderr.write(f"[KherveSheet] crash log: {path}\n")
        except Exception:
            pass
        _install_recursion_watchdog()
        _install_qt_message_handler()
    except Exception:
        try:
            faulthandler.enable()
        except Exception:
            pass


def _install_qt_message_handler():
    """Capture Qt messages (including qFatal) to the crash log.

    Qt5Core calls ``__fastfail(FAST_FAIL_FATAL_APP_EXIT)`` on qFatal,
    which bypasses Python exception handling.  By installing a message
    handler we can log the actual error message BEFORE the abort.
    """
    from PyQt5.QtCore import (
        qInstallMessageHandler, QtDebugMsg, QtWarningMsg,
        QtCriticalMsg, QtFatalMsg,
    )

    _LEVEL = {
        QtDebugMsg: "DEBUG",
        QtWarningMsg: "WARNING",
        QtCriticalMsg: "CRITICAL",
        QtFatalMsg: "FATAL",
    }

    def _handler(msg_type, context, message):
        if _CRASH_LOG_FILE is not None:
            level = _LEVEL.get(msg_type, "?")
            loc = ""
            if context.file:
                loc = f" ({context.file}:{context.line})"
            _CRASH_LOG_FILE.write(f"[Qt {level}]{loc} {message}\n")
            _CRASH_LOG_FILE.flush()
            # On fatal, also dump the Python traceback.
            if msg_type == QtFatalMsg:
                import traceback
                _CRASH_LOG_FILE.write("Python traceback:\n")
                traceback.print_stack(file=_CRASH_LOG_FILE)
                _CRASH_LOG_FILE.flush()

    qInstallMessageHandler(_handler)


def _install_recursion_watchdog(threshold=550, interval=0.05):
    """Monitor and log runaway recursion on the main thread.

    A recursion that crosses the Python↔C boundary (Qt signals, numpy,
    matplotlib) can overflow the *native* stack at well under Python's
    own recursion limit, aborting the process with
    STATUS_STACK_BUFFER_OVERRUN (0xC0000409) via Windows ``__fastfail`` —
    which bypasses ``faulthandler`` and leaves no traceback.

    This watchdog dumps the offending stack to the crash log when depth
    exceeds *threshold*, providing diagnostic information.  It no longer
    injects asynchronous exceptions via ``PyThreadState_SetAsyncExc``
    because that can corrupt C stack frames when it lands inside native
    code (Qt, numpy, matplotlib), causing the very crash it was meant
    to prevent.  Instead, the depth guard in ``_on_cell_changed``
    (threshold 40) handles the Python-level protection.
    """
    import threading
    import time

    main_id = threading.get_ident()  # called on the main thread at startup

    def _depth(frame):
        n = 0
        while frame is not None:
            n += 1
            frame = frame.f_back
        return n

    armed = [True]

    def _watch():
        while True:
            time.sleep(interval)
            try:
                frame = sys._current_frames().get(main_id)
                if frame is None:
                    continue
                d = _depth(frame)
                if d >= threshold and armed[0]:
                    armed[0] = False  # one episode per excursion
                    if _CRASH_LOG_FILE is not None:
                        _CRASH_LOG_FILE.write(
                            "\n=== Recursion watchdog: main-thread "
                            f"stack depth {d} ===\n")
                        _CRASH_LOG_FILE.flush()
                        # C-level atomic snapshot of all threads — robust
                        # against the live main thread mutating its frames.
                        faulthandler.dump_traceback(
                            file=_CRASH_LOG_FILE, all_threads=True)
                        _CRASH_LOG_FILE.write("=== end watchdog dump ===\n")
                        _CRASH_LOG_FILE.flush()
                    # Do NOT inject async exceptions — they can corrupt
                    # C stack frames and cause 0xC0000409 crashes.
                elif d < threshold // 2:
                    armed[0] = True  # re-arm once depth is healthy again
            except Exception:
                pass

    threading.Thread(target=_watch, name="recursion-watchdog",
                     daemon=True).start()


def _make_app_icon():
    """Build the app icon via the icons module (qtawesome themed)."""
    from .icons import init_app_icon
    return init_app_icon()


# ── Shared QSS fragments ─────────────────────────────────────────
_COMMON_QSS = """
QToolBar { padding: 0px; margin: 0px; spacing: 1px; }
/* Give tool buttons a full QSS box (transparent border/background) in
   EVERY state. Without a base box, Qt draws the button natively when
   idle but switches to the stylesheet renderer on :hover — that path
   change resizes the (HiDPI) icon, so it visibly grows on hover. A
   consistent box keeps the icon one fixed size in all states. */
QToolButton {
    padding: 1px; margin: 0px;
    background: transparent;
    border: 1px solid transparent; border-radius: 3px;
}
QToolButton:hover { border: 1px solid transparent; }
QToolButton:pressed { border: 1px solid transparent; }
QToolButton:checked { border: 1px solid transparent; }
/* Flatten the drop-down (menu) half of MenuButtonPopup tool buttons so it
   doesn't draw its own raised/bevelled frame on hover. */
QToolButton::menu-button { border: none; background: transparent; width: 14px; }
QToolButton::menu-arrow { width: 8px; height: 8px; }
QSpinBox, QDoubleSpinBox { min-height: 22px; }
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {
    min-width: 18px; min-height: 10px;
}
QToolBar QComboBox, QToolBar QFontComboBox {
    border: 1px solid palette(mid);
    border-radius: 4px;
    padding: 3px 6px;
    min-height: 20px;
}
QToolBar QComboBox:hover, QToolBar QFontComboBox:hover {
    border-color: palette(highlight);
}
/* Do NOT style ::drop-down without also supplying a ::down-arrow image:
   styling the drop-down subcontrol turns off Qt's native rendering and
   the dropdown arrow disappears. We rely on the native arrow instead. */
#layoutToolStrip {
    background: palette(button);
    border-right: 1px solid palette(mid);
}
#layoutFlyout {
    background: palette(base);
    border: 1px solid palette(mid);
    border-radius: 4px;
}
/* Prevent themed QDialog background from bleeding into the colour picker. */
QColorDialog { background: palette(window); }
"""

_LIGHT_PALETTE = {
    "Window": "#f4f5f7", "WindowText": "#202329",
    "Base": "#ffffff", "AlternateBase": "#f7f8fa",
    "ToolTipBase": "#fffbcc", "ToolTipText": "#202329",
    "Text": "#202329", "Button": "#fafafa",
    "ButtonText": "#202329", "Highlight": "#3a78b4",
    "HighlightedText": "#ffffff", "Link": "#1a5fa3",
}


# ── Quick theme generator ────────────────────────────────────────

def _gen_theme(bg, bg2, fg, fg2, accent, border, base, alt_base,
               btn, btn_hover, menu_sel, link, is_dark=False):
    """Generate (QSS, palette) from a compact colour spec.

    Light themes always get a WHITE data grid with a neutral zebra —
    only the chrome (menus, toolbars, tabs, headers) carries the theme
    tint. Dark themes keep their darker *base* so cells stay legible.
    """
    if not is_dark:
        base = "#ffffff"
        alt_base = "#f6f6f8"
    qss = _COMMON_QSS + f"""
QMainWindow, QDialog {{ background: {bg}; }}
QMenuBar {{
    background: {bg2}; color: {fg};
    border-bottom: 1px solid {border}; padding: 2px;
}}
QMenuBar::item:selected {{ background: {menu_sel}; }}
QMenu {{ background: {bg2}; color: {fg}; border: 1px solid {border}; }}
QMenu::item:selected {{ background: {menu_sel}; }}
QToolBar {{ background: {bg2}; border-bottom: 1px solid {border}; }}
QStatusBar {{ background: {alt_base}; color: {fg2};
    border-top: 1px solid {border}; }}
QTabWidget::pane {{
    border-top: 2px solid {accent};
    background: {bg};
}}
QTabBar::tab {{
    background: {alt_base}; color: {fg2};
    padding: 7px 20px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
    margin-right: 2px;
    border: 1px solid transparent;
    border-bottom: none;
}}
QTabBar::tab:selected {{
    background: {bg}; color: {fg};
    border: 1px solid {accent};
    border-bottom: 2px solid {bg};
    font-weight: bold;
}}
QTabBar::tab:hover:!selected {{ background: {btn_hover}; color: {fg}; }}
QPushButton {{
    background: {btn}; color: {fg};
    border: 1px solid {border}; padding: 3px 10px; border-radius: 3px;
}}
QPushButton:hover  {{ background: {btn_hover}; border-color: {accent}; }}
QPushButton:pressed {{ background: {menu_sel}; }}
QToolButton {{ color: {fg}; }}
QToolButton:hover {{ background: {btn_hover}; border-radius: 3px; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {base}; color: {fg};
    border: 1px solid {border}; border-radius: 2px; padding: 2px 4px;
}}
QComboBox QAbstractItemView {{ background: {base}; color: {fg}; }}
QTreeWidget, QListWidget, QTableWidget {{
    background: {base}; color: {fg};
    alternate-background-color: {alt_base};
    border: 1px solid {border}; gridline-color: {border};
}}
QHeaderView::section {{
    background: {bg2}; color: {fg2};
    border: 1px solid {border}; padding: 2px 4px;
}}
QLabel {{ color: {fg}; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {bg2}; }}
QScrollBar::handle {{ background: {border}; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {accent}; }}
"""
    pal = {
        "Window": bg, "WindowText": fg,
        "Base": base, "AlternateBase": alt_base,
        "ToolTipBase": btn, "ToolTipText": fg,
        "Text": fg, "Button": btn,
        "ButtonText": fg, "Highlight": accent,
        "HighlightedText": "#ffffff", "Link": link,
        # The ribbon draws its separators, captions and tab hover with
        # these; left alone Qt derives them from a light palette.
        "Midlight": "#3d3d3d" if is_dark else "#e1e1e1",
        "Mid": "#555555" if is_dark else "#c8c8c8",
        "Dark": "#a8a8a8" if is_dark else "#605e5c",
        "PlaceholderText": "#8a8a8a" if is_dark else "#8a8886",
        "Disabled": "#6e6e6e" if is_dark else "#a19f9d",
    }
    if is_dark:
        # The cells go dark with the chrome; a workbook's own fills stay
        # and the delegate keeps text readable on them (theme.readable).
        from .theme import DARK as _D
        qss += f"""
QTableWidget#SheetGrid {{
    background: {_D['cell']}; color: {_D['cell_text']};
    alternate-background-color: {_D['cell']};
    gridline-color: {_D['cell_grid']};
    border: none;
}}
QToolTip {{ background: #2f2f2f; color: #f0f0f0; border: 1px solid #555555; }}
"""
    return qss, pal


# ── Theme registry ───────────────────────────────────────────────
# Excel's two looks: light (white chrome, Excel's green #217346 as the
# one accent) and dark (theme.py has the chrome and cell colours).
EXCEL_GREEN = "#217346"
DEFAULT_THEME = "Excel"
THEMES = {
    "Excel": _gen_theme(
        "#ffffff", "#f3f3f3", "#252423", "#605e5c", EXCEL_GREEN,
        "#d1d1d1", "#ffffff", "#f6f6f6", "#ffffff",
        "#e1efe6", "#cfe7d7", EXCEL_GREEN),
    # Dark chrome and dark cells, a lighter green so the accent still
    # reads on the dark ribbon.
    "Excel Dark": _gen_theme(
        "#262626", "#1f1f1f", "#f0f0f0", "#c8c8c8", "#3a9b68",
        "#454545", "#2f2f2f", "#333333", "#3a3a3a",
        "#454545", "#2e5940", "#7cc49b", is_dark=True),
}


def _apply_palette(app, palette_dict=None):
    pd = palette_dict or _LIGHT_PALETTE
    pal = QPalette()
    _role_map = {
        "Window": QPalette.Window, "WindowText": QPalette.WindowText,
        "Base": QPalette.Base, "AlternateBase": QPalette.AlternateBase,
        "ToolTipBase": QPalette.ToolTipBase, "ToolTipText": QPalette.ToolTipText,
        "Text": QPalette.Text, "Button": QPalette.Button,
        "ButtonText": QPalette.ButtonText, "Highlight": QPalette.Highlight,
        "HighlightedText": QPalette.HighlightedText, "Link": QPalette.Link,
        "Midlight": QPalette.Midlight, "Mid": QPalette.Mid,
        "Dark": QPalette.Dark, "PlaceholderText": QPalette.PlaceholderText,
    }
    for key, role in _role_map.items():
        if key in pd:
            pal.setColor(role, QColor(pd[key]))
    if "Disabled" in pd:
        for role in (QPalette.Text, QPalette.ButtonText,
                     QPalette.WindowText):
            pal.setColor(QPalette.Disabled, role, QColor(pd["Disabled"]))
    app.setPalette(pal)


def apply_theme(app, name: str):
    """Switch the application theme at runtime."""
    qss, pal_dict = THEMES.get(name) or THEMES[DEFAULT_THEME]
    _apply_palette(app, pal_dict)
    app.setStyleSheet(qss)


def _safe_open(window, path):
    """Open *path* in *window*, logging rather than raising on failure."""
    try:
        window._open_path(path)
    except Exception:
        import traceback
        traceback.print_exc()


class _FileOpenFilter(QObject):
    """Route macOS "open document" Apple Events to the main window.

    Double-clicking a .ksheet in Finder does not put the path in argv the
    way Explorer does — LaunchServices sends the running app a
    QFileOpenEvent instead.  On a cold start that event can arrive while
    QApplication is still initialising, before MainWindow exists, so the
    filter has to be installed first and the paths replayed once there is
    a window to open them in.  It also handles the warm case: opening a
    second document while the app runs, which otherwise does nothing.
    """

    def __init__(self):
        super().__init__()
        self._window = None
        self._pending = []

    def eventFilter(self, obj, event):
        if event.type() == QEvent.FileOpen:
            path = event.file()
            if path:
                if self._window is None:
                    self._pending.append(path)
                else:
                    _safe_open(self._window, path)
                return True
        return False

    def attach(self, window):
        """Bind the window and flush anything queued before it existed."""
        self._window = window
        pending, self._pending = self._pending, []
        for path in pending:
            _safe_open(window, path)


def main():
    # An MCP host launches us as a plain stdio subprocess: no GUI, no
    # QApplication, nothing on stdout but the protocol.  Check before
    # anything else so a frozen build can serve as its own MCP server.
    if "--mcp-server" in sys.argv[1:]:
        from .mcp_server import main as mcp_main
        args = [a for a in sys.argv[1:] if a != "--mcp-server"]
        sys.exit(mcp_main(args))

    _enable_crash_logging()

    os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    try:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    except Exception:
        pass

    # Tell Windows this is its own app, not "python.exe", so the taskbar
    # shows our icon instead of the Python logo.
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "khervesheet.khervesheet.app")
        except Exception:
            pass

    # Signing in to KherveDOC shows its web page; Qt's web view must be
    # loaded before the application object exists. It is optional.
    try:
        QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
        import PyQt5.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass
    app = QApplication(sys.argv)
    # Install before anything slow happens — a document double-clicked to
    # launch the app fires its event during startup and is lost otherwise.
    # A filter on the application object sees every event in the thread,
    # so only pay for it where FileOpen events actually occur.
    open_filter = None
    if sys.platform == "darwin":
        open_filter = _FileOpenFilter()
        app.installEventFilter(open_filter)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("KherveSheet")
    app.setOrganizationDomain("khervesheet.local")

    try:
        QApplication.setStyle(QStyleFactory.create("Fusion"))
    except Exception:
        pass
    from PyQt5.QtCore import QSettings
    settings = QSettings("KherveSheet", "KherveSheet")
    saved_theme = settings.value("theme", DEFAULT_THEME)
    if saved_theme not in THEMES:
        saved_theme = DEFAULT_THEME
    apply_theme(app, saved_theme)

    icon = _make_app_icon()
    app.setWindowIcon(icon)

    from .splash import Splash
    splash = Splash()
    splash.show()
    splash.step("Loading the formula engine")

    from .mainwindow import MainWindow
    splash.step("Building the window")
    w = MainWindow()
    splash.step("Opening the workbook")
    w.show()
    splash.step("Ready")
    splash.finish(w)

    # Open a document passed on the command line (e.g. double-clicking a
    # .ksheet in the file explorer hands the path to the app as argv[1]).
    path = _file_arg_to_open(app.arguments()[1:])
    if path:
        _safe_open(w, path)

    # macOS delivers the same intent as an Apple Event instead; replay
    # whatever arrived while the window was still being built.
    if open_filter is not None:
        open_filter.attach(w)

    # Re-open the MCP bridge if the user left it enabled, so an MCP
    # host reconnects without a trip through the Tools menu.
    w.start_mcp_if_enabled()

    # Silent update check — self-throttled, and only ever does anything
    # for an installed Windows build.
    w.start_update_check()

    code = app.exec_()
    _leave(code)


def _leave(code: int) -> None:
    """Exit without PyQt's own clean-up at interpreter shutdown.

    That clean-up (an atexit hook in QtCore) walks every sip wrapper
    left and, on macOS, regularly lands on one already freed: a
    segfault after the window has closed, which the system then
    reports as "Python quit unexpectedly" on the next launch. All the
    work is done by now (closeEvent saved or discarded, the MCP bridge
    and AI backend stopped, an update helper already detached), so
    write out what is buffered and leave at once."""
    try:
        from PyQt5.QtCore import QSettings
        # Instances of one file share a cache: syncing one writes all.
        for org in ("KherveSheet", "Kherve"):
            QSettings(org, "KherveSheet").sync()
    except Exception:
        pass
    try:
        import logging
        logging.shutdown()
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr, _CRASH_LOG_FILE):
        try:
            if stream is not None:
                stream.flush()
        except Exception:
            pass
    os._exit(code)


def _file_arg_to_open(args):
    """Return the first command-line argument that is an openable file.

    Skips Qt/option flags (anything starting with ``-``) and only
    accepts paths with a recognised extension that exist on disk.
    """
    from .mainwindow import MainWindow
    for arg in args:
        if not arg or arg.startswith("-"):
            continue
        if arg.lower().endswith(MainWindow._OPENABLE_EXTS) and \
                os.path.isfile(arg):
            return os.path.abspath(arg)
    return None
