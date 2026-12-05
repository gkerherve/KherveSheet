"""MCP (Model Context Protocol) stdio server for KherveSheet.

This module is the *client-facing half* of KherveSheet's MCP support.
It speaks JSON-RPC 2.0 over stdin/stdout — the transport every MCP
host (Claude Desktop, Claude Code, Cursor, Zed, Continue, …) knows how
to launch — and forwards each ``tools/call`` to a running KherveSheet
instance over a loopback socket (see ``mcp_bridge.py``).

The split matters: spreadsheet tools have to touch live Qt widgets, so
they must run inside the application's GUI thread.  The MCP host, by
contrast, wants to spawn a short-lived subprocess it owns.  This file
is that subprocess; it deliberately imports **no Qt and no third-party
package**, so it starts in milliseconds and works from any Python.

Run it directly with::

    python -m khervesheet.mcp_server

or, for a frozen build::

    KherveSheet.exe --mcp-server

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import json
import os
import socket
import sys
from typing import Any, List, Optional


# ── Protocol constants ─────────────────────────────────────────────

#: Spec revisions we know how to speak.  We echo the client's choice
#: when it is one of these, otherwise we answer with our newest.
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL = SUPPORTED_PROTOCOLS[0]

SERVER_NAME = "khervesheet"

#: Endpoint file written by the in-app bridge; names host, port, token.
ENDPOINT_FILENAME = "mcp-bridge.json"

_CONNECT_TIMEOUT = 5.0    # seconds to establish the bridge socket
_CALL_TIMEOUT = 300.0     # a fit or solver run can legitimately be slow


# ── Endpoint discovery ─────────────────────────────────────────────

def state_dir() -> str:
    """Directory holding KherveSheet's per-user runtime state.

    Kept free of Qt so both halves of the MCP stack agree on the path
    without the stdio server having to import PyQt5.
    """
    if sys.platform.startswith("win"):
        base = (os.environ.get("LOCALAPPDATA")
                or os.path.expanduser("~\\AppData\\Local"))
        return os.path.join(base, "KherveSheet")
    if sys.platform == "darwin":
        return os.path.expanduser(
            "~/Library/Application Support/KherveSheet")
    base = (os.environ.get("XDG_CONFIG_HOME")
            or os.path.expanduser("~/.config"))
    return os.path.join(base, "KherveSheet")


def endpoint_path() -> str:
    """Full path of the bridge endpoint description file."""
    return os.path.join(state_dir(), ENDPOINT_FILENAME)


def read_endpoint(path: Optional[str] = None) -> Optional[dict]:
    """Load the endpoint file, or None when the app is not serving."""
    try:
        with open(path or endpoint_path(), "r", encoding="utf-8") as fh:
            info = json.load(fh)
    except Exception:
        return None
    if not isinstance(info, dict) or "port" not in info:
        return None
    return info


_NOT_RUNNING = (
    "KherveSheet is not reachable.\n\n"
    "The MCP server drives a live KherveSheet window, so the "
    "application must be running with its bridge enabled:\n"
    "  1. Start KherveSheet.\n"
    "  2. Enable AI ▸ Connect to Claude (Simple).\n"
    "Then retry — no need to restart this MCP connection."
)


class BridgeError(RuntimeError):
    """Raised when the running application cannot be reached."""


#: Sent to the client on initialize.  The host writes its own system
#: prompt, so anything a model must know before touching someone's
#: open workbook has to travel with the connection.
_INSTRUCTIONS = """\
These tools drive a LIVE kSheet window (formerly KherveSheet: when the \
user says "kSheet", "ksheet", "k-sheet" or "KherveSheet" they mean this \
app and these tools) — a scientific spreadsheet with formulas, Python (=PY) cells, charts, curve fitting and a solver. \
Everything you do lands in the workbook the user has open in front of \
them, immediately.

Working rules:
- Call get_sheet_info first to learn the sheet names, and read_cells \
before overwriting anything. Do not assume a layout.
- Change only what was asked for. Leave existing data, formatting and \
charts alone otherwise.
- Do not build whole workbooks cell by cell. write_cells refuses very \
large blocks: compute the data in a =PY cell instead, which is faster \
and keeps the logic visible in the sheet.
- Prefer the purpose-built tools over reimplementing their maths: \
run_solver for optimisation, fit_trendline for regression, fit_peaks \
for spectra. Call list_fit_models before guessing a model name, and \
search_functions before assuming a formula function does not exist.
- The user's edits and yours share one undo stack, so every change you \
make is revertible with Ctrl+Z — but their unsaved work is real. \
open_workbook and new_workbook refuse to discard it unless you pass \
discard_unsaved_changes, and you should save instead of discarding.
- The user controls what you may do (AI > Connect to Claude). A refusal \
naming an access level is their setting, not a bug — tell them what \
you needed rather than working around it.

Python cells (=PY) — read this before writing one:
- A =PY cell holds a NORMAL MULTI-LINE PYTHON SCRIPT, not a single \
expression. Write it with set_python_cell and pass the code alone; the \
tool adds the "=PY" marker. Statements, imports, def, for, try all \
work. There is no "=PY(expression)" call syntax — a cell whose text \
reads "=PY(...)" is just a script that happens to be one parenthesised \
expression, which is why multi-statement attempts in that shape fail.
- The value of the LAST line, if it is an expression, becomes the \
cell's result: a number or string displays; a list spills down the \
column and a 2-D list or array spills into a block; a matplotlib \
Figure embeds the plot in the cell; any other object stays live in the \
cell for another =PY cell to read back.
- ks("B6") reads one cell, ks("B6:C21") reads a range as a NumPy \
array, and ks_set("J1", value_or_array) writes back — a list goes down \
a column, a 2-D array fills a block. ks_set cannot cross sheets.
- Every =PY cell in the workbook shares ONE namespace, so a function \
defined in one cell is callable from the next, and from ordinary \
formulas by name.
- np, plt, pd, scipy, math and the whole standard library are already \
imported or importable. Network access is allowed and HTTPS \
verification is set up, so urllib.request.urlopen works for a quick \
API call. The code runs on the GUI thread: no sleep loops, no long \
downloads, 30 s and it is aborted.
- After writing a =PY cell, read it back. A failure shows as #PYERR \
and read_cells returns the traceback.
- set_python_cell needs MCP access set to "Full". At the default \
"Edit" it is withheld, and write_cells and set_formula refuse =PY text \
rather than running it behind the user's back — ask them to raise the \
level instead of looking for another route.

Plots — two different things, pick the right one:
- insert_chart makes an EMBEDDED CHART: a live object bound to grid \
columns that redraws when the user edits the data, and that they can \
then move, resize and edit through the app's own dialogs. Use it for \
anything that is a chart over columns. Title and label it in the same \
call, then style_chart for colours, markers, legend and a preset look. \
list_charts and get_chart_details tell you what is already there; \
charts float over the grid, so pass a position clear of the data.
- A =PY cell returning a matplotlib Figure draws ANYTHING ELSE: \
subplots, images, maps, annotated or computed graphics. It is a \
picture, not a live chart — it re-runs when the cell re-runs.
"""


# ── Bridge client ──────────────────────────────────────────────────

class BridgeClient:
    """Line-delimited JSON client for the in-app bridge.

    Connects lazily and reconnects on demand so that the MCP host may
    start this process before (or after) KherveSheet itself, and so a
    restart of the application does not require a restart of the host.
    """

    def __init__(self, endpoint_file: Optional[str] = None):
        self._endpoint_file = endpoint_file
        self._sock: Optional[socket.socket] = None
        self._buf = b""
        self._token = ""
        self._next_id = 0

    # ── Connection handling ─────────────────────────────────────

    def close(self):
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
        self._sock = None
        self._buf = b""

    def _connect(self):
        info = read_endpoint(self._endpoint_file)
        if info is None:
            raise BridgeError(_NOT_RUNNING)
        self._token = str(info.get("token", ""))
        host = str(info.get("host", "127.0.0.1"))
        port = int(info["port"])
        try:
            sock = socket.create_connection(
                (host, port), timeout=_CONNECT_TIMEOUT)
        except OSError as exc:
            # A stale endpoint file (app killed without cleanup) looks
            # exactly like "not running" from here — say so plainly
            # rather than leaking a connection-refused traceback.
            raise BridgeError(f"{_NOT_RUNNING}\n\n(socket error: {exc})")
        sock.settimeout(_CALL_TIMEOUT)
        self._sock = sock
        self._buf = b""

    def _readline(self) -> bytes:
        assert self._sock is not None
        while b"\n" not in self._buf:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise BridgeError(
                    "KherveSheet closed the connection mid-request. "
                    "The application may have quit.")
            self._buf += chunk
        line, _, self._buf = self._buf.partition(b"\n")
        return line

    def request(self, method: str, params: Optional[dict] = None) -> Any:
        """Send one request, returning its ``result`` payload."""
        for attempt in (0, 1):
            if self._sock is None:
                self._connect()
            self._next_id += 1
            payload = {
                "id": self._next_id,
                "token": self._token,
                "method": method,
                "params": params or {},
            }
            try:
                assert self._sock is not None
                self._sock.sendall(
                    (json.dumps(payload) + "\n").encode("utf-8"))
                line = self._readline()
            except BridgeError:
                self.close()
                if attempt == 0:
                    continue          # app restarted: reconnect once
                raise
            except OSError as exc:
                self.close()
                if attempt == 0:
                    continue
                raise BridgeError(f"Bridge I/O error: {exc}")
            try:
                reply = json.loads(line.decode("utf-8"))
            except Exception:
                self.close()
                raise BridgeError("Malformed reply from KherveSheet.")
            if reply.get("error"):
                raise BridgeError(str(reply["error"]))
            return reply.get("result")
        raise BridgeError(_NOT_RUNNING)


# ── MCP server ─────────────────────────────────────────────────────

def _log(msg: str):
    """Diagnostics go to stderr — stdout carries the protocol."""
    sys.stderr.write(f"[khervesheet-mcp] {msg}\n")
    sys.stderr.flush()


class McpServer:
    """Minimal, dependency-free MCP server over stdio."""

    def __init__(self, bridge: BridgeClient):
        self._bridge = bridge
        self._tools_cache: Optional[List[dict]] = None

    # ── Dispatch ────────────────────────────────────────────────

    def handle(self, msg: dict) -> Optional[dict]:
        """Handle one JSON-RPC message; None means 'no reply'."""
        method = msg.get("method")
        msg_id = msg.get("id")
        if method is None:                    # a response — ignore
            return None
        try:
            if method == "initialize":
                result = self._initialize(msg.get("params") or {})
            elif method in ("notifications/initialized",
                            "notifications/cancelled",
                            "initialized"):
                return None                   # notifications: no reply
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self._list_tools()}
            elif method == "tools/call":
                result = self._call_tool(msg.get("params") or {})
            elif method in ("resources/list", "resources/templates/list"):
                # Declared empty rather than unsupported so hosts that
                # probe every capability do not surface an error.
                key = ("resourceTemplates"
                       if method.endswith("templates/list")
                       else "resources")
                result = {key: []}
            elif method == "prompts/list":
                result = {"prompts": []}
            else:
                if msg_id is None:
                    return None
                return _error(msg_id, -32601, f"Unknown method: {method}")
        except BridgeError as exc:
            if msg_id is None:
                return None
            return _error(msg_id, -32000, str(exc))
        except Exception as exc:              # never take the loop down
            if msg_id is None:
                return None
            return _error(msg_id, -32603, f"Internal error: {exc}")
        if msg_id is None:
            return None
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    # ── Methods ─────────────────────────────────────────────────

    def _initialize(self, params: dict) -> dict:
        asked = params.get("protocolVersion")
        version = (asked if asked in SUPPORTED_PROTOCOLS
                   else LATEST_PROTOCOL)
        # Best-effort: the app may not be up yet, and initialize must
        # never fail for that reason.
        app_version = "unknown"
        try:
            status = self._bridge.request("get_status")
            app_version = str((status or {}).get("version", "unknown"))
        except Exception:
            pass
        return {
            "protocolVersion": version,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {},
                "prompts": {},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "title": "kSheet (KherveSheet)",
                "version": app_version,
            },
            "instructions": _INSTRUCTIONS,
        }

    def _list_tools(self) -> List[dict]:
        if self._tools_cache is None:
            tools = self._bridge.request("list_tools") or []
            self._tools_cache = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "inputSchema": t.get(
                        "input_schema", {"type": "object",
                                         "properties": {}}),
                }
                for t in tools
            ]
        return self._tools_cache

    def _call_tool(self, params: dict) -> dict:
        name = params.get("name")
        if not name:
            raise BridgeError("tools/call requires a tool name.")
        args = params.get("arguments") or {}
        result = self._bridge.request(
            "call_tool", {"name": name, "input": args})
        is_error = isinstance(result, dict) and "error" in result
        return {
            "content": [{"type": "text",
                         "text": json.dumps(result, indent=2,
                                            default=str)}],
            "isError": bool(is_error),
        }


def _error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


# ── Entry point ────────────────────────────────────────────────────

def serve(endpoint_file: Optional[str] = None) -> int:
    """Run the stdio loop until stdin closes."""
    bridge = BridgeClient(endpoint_file)
    server = McpServer(bridge)
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    _log(f"listening on stdio; endpoint="
         f"{endpoint_file or endpoint_path()}")
    while True:
        line = stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except Exception as exc:
            _log(f"bad JSON on stdin: {exc}")
            continue
        # A host may batch messages into a JSON array.
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (server.handle(m) for m in batch)
                   if r is not None]
        for reply in replies:
            stdout.write((json.dumps(reply) + "\n").encode("utf-8"))
        if replies:
            stdout.flush()
    bridge.close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    endpoint_file = None
    if "--endpoint" in args:
        i = args.index("--endpoint")
        if i + 1 < len(args):
            endpoint_file = args[i + 1]
    return serve(endpoint_file)


if __name__ == "__main__":
    sys.exit(main())
