"""VBA's file statements and functions: Open, Close, Print #, Write #,
Input #, Line Input #, Input(), EOF, LOF, Loc, FreeFile, Dir, Kill,
MkDir, RmDir, ChDir, FileCopy, Name … As, FileLen, FileDateTime, CurDir.

Text files are read and written as Windows-1252, as Excel's VBA does.
Paths written for Windows ("C:\\Data\\in.csv", ThisWorkbook.Path & "\\x")
have their backslashes turned into "/" on macOS and Linux; a relative
path is taken from CurDir, which ChDir changes without moving the whole
application's working folder.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
import os
import shutil

from .values import (EMPTY, MISSING, NULL, VbaError, default_value,
                     parse_number, to_long, to_str)

ENCODING = "cp1252"
ZONE = 14                      # Print #n, a, b: a print zone is 14 wide


class _File:
    __slots__ = ("path", "mode", "data", "pos", "fh", "column")

    def __init__(self, path, mode):
        self.path, self.mode = path, mode
        self.data, self.pos, self.fh, self.column = b"", 0, None, 0


class FileTable:
    """The open files of one interpreter, by file number (1–511)."""

    def __init__(self):
        self.files = {}
        home = os.path.expanduser("~")
        docs = os.path.join(home, "Documents")
        self.cwd = docs if os.path.isdir(docs) else home
        self._dir_matches = None

    # ── paths ────────────────────────────────────────────────────────
    def path(self, p) -> str:
        p = to_str(p)
        if not p:
            raise VbaError(52)
        if os.sep == "/":
            p = p.replace("\\", "/")
        p = os.path.expanduser(p)
        return os.path.normpath(os.path.join(self.cwd, p))

    def get(self, num, *modes) -> _File:
        f = self.files.get(to_long(num))
        if f is None:
            raise VbaError(52)
        if modes and f.mode not in modes:
            raise VbaError(54)
        return f

    # ── opening and closing ──────────────────────────────────────────
    def open(self, path, mode, num):
        num = to_long(num)
        if not 1 <= num <= 511:
            raise VbaError(52)
        if num in self.files:
            raise VbaError(55)
        full = self.path(path)
        for f in self.files.values():
            if f.path == full and "input" not in (f.mode, mode):
                raise VbaError(55)
        f = _File(full, mode)
        parent = os.path.dirname(full)
        if not os.path.isdir(parent):
            raise VbaError(76)
        try:
            if mode == "input":
                if not os.path.isfile(full):
                    raise VbaError(53)
                with open(full, "rb") as fh:
                    f.data = fh.read()
            elif mode == "output":
                f.fh = open(full, "wb")
            elif mode == "append":
                f.fh = open(full, "ab")
            else:                                  # binary / random
                f.fh = open(full, "r+b" if os.path.exists(full) else "w+b")
        except PermissionError:
            raise VbaError(70) from None
        except IsADirectoryError:
            raise VbaError(75) from None
        except OSError:
            raise VbaError(75) from None
        self.files[num] = f

    def close(self, nums=None):
        keys = list(self.files) if not nums else [to_long(n) for n in nums]
        for k in keys:
            f = self.files.pop(k, None)
            if f is not None and f.fh is not None:
                try:
                    f.fh.close()
                except OSError:
                    pass

    def free(self, range_=0):
        lo = 256 if to_long(range_) == 1 else 1
        for n in range(lo, lo + 255):
            if n not in self.files:
                return n
        raise VbaError(67)

    # ── writing ──────────────────────────────────────────────────────
    def write_text(self, num, text):
        f = self.get(num, "output", "append", "binary", "random")
        try:
            f.fh.write(text.encode(ENCODING, "replace"))
        except OSError:
            raise VbaError(57) from None
        nl = text.rfind("\n")
        f.column = len(text) - nl - 1 if nl >= 0 else f.column + len(text)

    # ── reading ──────────────────────────────────────────────────────
    def _reader(self, num):
        return self.get(num, "input", "binary", "random")

    def _bytes(self, f):
        if f.fh is not None:                       # binary: read it now
            f.fh.seek(0)
            f.data = f.fh.read()
        return f.data

    def eof(self, num) -> bool:
        f = self.get(num)
        if f.mode in ("output", "append"):
            return True
        return f.pos >= len(self._bytes(f))

    def lof(self, num) -> int:
        f = self.get(num)
        if f.fh is not None:
            f.fh.flush()
            return os.path.getsize(f.path)
        return len(f.data)

    def loc(self, num) -> int:
        f = self.get(num)
        if f.fh is not None:
            return f.fh.tell()
        return (f.pos + 127) // 128 if f.mode == "input" else f.pos

    def read_chars(self, n, num) -> str:
        f = self._reader(num)
        data = self._bytes(f)
        n = to_long(n)
        if n < 0:
            raise VbaError(5)
        if f.pos + n > len(data):
            raise VbaError(62)
        chunk = data[f.pos:f.pos + n]
        f.pos += n
        return chunk.decode(ENCODING, "replace")

    def read_line(self, num) -> str:
        f = self._reader(num)
        data = self._bytes(f)
        if f.pos >= len(data):
            raise VbaError(62)
        end = f.pos
        while end < len(data) and data[end] not in (10, 13):
            end += 1
        line = data[f.pos:end]
        if end < len(data) and data[end] == 13:
            end += 1
        if end < len(data) and data[end] == 10:
            end += 1
        f.pos = end
        return line.decode(ENCODING, "replace")

    def read_field(self, num):
        """One Input # field: a quoted string, #TRUE#/#NULL#/#date#, or
        a bare value up to a comma or the end of the line."""
        f = self._reader(num)
        data = self._bytes(f)
        n = len(data)
        while f.pos < n and data[f.pos] in (32, 9):
            f.pos += 1
        if f.pos >= n:
            raise VbaError(62)
        if data[f.pos] == 34:                                  # "text"
            end = data.find(b'"', f.pos + 1)
            end = n if end < 0 else end
            raw = data[f.pos + 1:end]
            f.pos = end + 1
            value = raw.decode(ENCODING, "replace")
            typed = False
        else:
            end = f.pos
            while end < n and data[end] not in (44, 10, 13):
                end += 1
            value = data[f.pos:end].decode(ENCODING, "replace").strip()
            f.pos = end
            typed = True
        # skip to after the delimiter
        while f.pos < n and data[f.pos] in (32, 9):
            f.pos += 1
        if f.pos < n and data[f.pos] == 44:
            f.pos += 1
        elif f.pos < n and data[f.pos] in (10, 13):
            if data[f.pos] == 13:
                f.pos += 1
            if f.pos < n and data[f.pos] == 10:
                f.pos += 1
        return _typed(value) if typed else value

    # ── Dir ──────────────────────────────────────────────────────────
    def dir(self, pattern=MISSING, attributes=0):
        if pattern is MISSING:
            if self._dir_matches is None:
                raise VbaError(5)
            return self._dir_matches.pop(0) if self._dir_matches else ""
        attrs = to_long(attributes) if attributes is not MISSING else 0
        text = to_str(pattern)
        if text == "":
            text = "*"
        full = self.path(text)
        if os.path.isdir(full) and not text.endswith(("/", "\\")) \
                and not attrs & 16:
            folder, mask = os.path.dirname(full), os.path.basename(full)
        elif text.endswith(("/", "\\")) or os.path.isdir(full):
            folder, mask = full, "*"
        else:
            folder, mask = os.path.dirname(full), os.path.basename(full)
        try:
            names = sorted(os.listdir(folder), key=str.lower)
        except OSError:
            self._dir_matches = []
            return ""
        mask = mask.replace("*.*", "*")
        out = []
        for name in names:
            if not fnmatch.fnmatch(name.lower(), mask.lower()):
                continue
            p = os.path.join(folder, name)
            if os.path.isdir(p):
                if attrs & 16:
                    out.append(name)
            elif not name.startswith(".") or attrs & 2:
                out.append(name)
        if attrs & 16 and mask == "*":
            out = [".", ".."] + out
        self._dir_matches = out
        return out.pop(0) if out else ""


def _typed(text):
    """Input # reads a bare field as a number, a boolean or Null where it
    looks like one, otherwise as text."""
    up = text.upper()
    if up == "#TRUE#":
        return True
    if up == "#FALSE#":
        return False
    if up == "#NULL#":
        return NULL
    if up.startswith("#ERROR "):
        return text
    if len(text) > 2 and text[0] == "#" and text[-1] == "#":
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%H:%M:%S"):
            try:
                return _dt.datetime.strptime(text[1:-1], fmt)
            except ValueError:
                pass
    if text == "":
        return EMPTY
    n = parse_number(text)
    return text if n is None else n


def _print_value(v) -> str:
    """A value as Print # writes it: numbers with a leading space for
    the sign and a trailing space."""
    v = default_value(v)
    if v is NULL:
        return "Null"
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, (int, float)):
        s = to_str(v)
        return (" " + s if v >= 0 else s) + " "
    return to_str(v)


def _write_value(v) -> str:
    """A value as Write # writes it: text quoted, #TRUE#, #NULL#, dates
    as #yyyy-mm-dd hh:mm:ss#."""
    v = default_value(v)
    if v is NULL:
        return "#NULL#"
    if v is EMPTY:
        return ""
    if isinstance(v, bool):
        return "#TRUE#" if v else "#FALSE#"
    if isinstance(v, _dt.datetime):
        if (v.hour, v.minute, v.second) == (0, 0, 0):
            return v.strftime("#%Y-%m-%d#")
        if (v.year, v.month, v.day) == (1899, 12, 30):
            return v.strftime("#%H:%M:%S#")
        return v.strftime("#%Y-%m-%d %H:%M:%S#")
    if isinstance(v, (int, float)):
        return to_str(v)
    return '"' + to_str(v) + '"'


# ── the statements ───────────────────────────────────────────────────
def execute(interp, st, frame):
    """Run one St("file", line, op, payload)."""
    op, a = st.a
    ft = interp.files
    ev = lambda e: interp.eval(e, frame)  # noqa: E731
    if op == "open":
        path, mode, num, _reclen = a
        ft.open(ev(path), mode, ev(num))
    elif op == "close":
        ft.close([ev(n) for n in a])
    elif op == "print":
        num, items = a
        num = ev(num)
        f = ft.get(num, "output", "append")
        out, col, newline = [], f.column, True
        for kind, x in items:
            if kind == "sep":
                newline = False
                if x == ",":
                    pad = ZONE - col % ZONE
                    out.append(" " * pad)
                    col += pad
                continue
            newline = True
            if x[0] == "call" and x[1][0] == "name" and \
                    x[1][1] in ("spc", "tab") and len(x[2]) == 1:
                kind, x = x[1][1], x[2][0][1]
            if kind == "spc":
                s = " " * max(0, to_long(ev(x)))
            elif kind == "tab":
                target = max(1, to_long(ev(x))) - 1
                s = " " * (target - col) if target > col else ""
            else:
                s = _print_value(ev(x))
            out.append(s)
            col += len(s)
        if newline:
            out.append("\r\n")
        ft.write_text(num, "".join(out))
    elif op == "write":
        num, items = a
        vals, trailing = [], True
        for kind, x in items:
            if kind == "sep":
                trailing = False
                continue
            trailing = True
            vals.append(_write_value(ev(x)))
        text = ",".join(vals)
        ft.write_text(ev(num), text + ("\r\n" if trailing or not vals
                                       else ","))
    elif op == "lineinput":
        num, target = a
        interp.assign(target, ft.read_line(ev(num)), frame, False)
    elif op == "input":
        num, targets = a
        num = ev(num)
        for t in targets:
            interp.assign(t, ft.read_field(num), frame, False)
    elif op == "kill":
        _kill(ft, ev(a[0]))
    elif op == "mkdir":
        try:
            os.mkdir(ft.path(ev(a[0])))
        except FileExistsError:
            raise VbaError(75) from None
        except OSError:
            raise VbaError(76) from None
    elif op == "rmdir":
        try:
            os.rmdir(ft.path(ev(a[0])))
        except FileNotFoundError:
            raise VbaError(76) from None
        except OSError:
            raise VbaError(75) from None
    elif op == "chdir":
        p = ft.path(ev(a[0]))
        if not os.path.isdir(p):
            raise VbaError(76)
        ft.cwd = p
    elif op == "chdrive":
        pass                       # one file system: nothing to change
    elif op == "filecopy":
        src, dst = ft.path(ev(a[0])), ft.path(ev(a[1]))
        if not os.path.isfile(src):
            raise VbaError(53)
        try:
            shutil.copyfile(src, dst)
        except OSError:
            raise VbaError(75) from None
    elif op == "name":
        src, dst = ft.path(ev(a[0])), ft.path(ev(a[1]))
        if not os.path.exists(src):
            raise VbaError(53)
        if os.path.exists(dst):
            raise VbaError(58)
        try:
            os.rename(src, dst)
        except OSError:
            raise VbaError(75) from None
    else:
        raise VbaError(1004, f"'{op}' is not supported in kSheet macros")


def _kill(ft, pattern):
    full = ft.path(pattern)
    folder, mask = os.path.dirname(full), os.path.basename(full)
    if any(c in mask for c in "*?"):
        try:
            names = [n for n in os.listdir(folder)
                     if fnmatch.fnmatch(n.lower(), mask.lower())
                     and os.path.isfile(os.path.join(folder, n))]
        except OSError:
            raise VbaError(76) from None
        if not names:
            raise VbaError(53)
        for n in names:
            os.remove(os.path.join(folder, n))
        return
    if not os.path.isfile(full):
        raise VbaError(53)
    if any(f.path == full for f in ft.files.values()):
        raise VbaError(55)
    try:
        os.remove(full)
    except OSError:
        raise VbaError(75) from None


# ── the functions ────────────────────────────────────────────────────
def builtins(interp):
    ft = lambda: interp.files  # noqa: E731

    def input_(number, filenumber):
        return ft().read_chars(number, filenumber)

    def filelen(path):
        p = ft().path(path)
        if not os.path.exists(p):
            raise VbaError(53)
        return os.path.getsize(p)

    def filedatetime(path):
        p = ft().path(path)
        if not os.path.exists(p):
            raise VbaError(53)
        return _dt.datetime.fromtimestamp(int(os.path.getmtime(p)))

    def getattr_(path):
        p = ft().path(path)
        if not os.path.exists(p):
            raise VbaError(53)
        a = 16 if os.path.isdir(p) else 0
        if not os.access(p, os.W_OK):
            a |= 1
        if os.path.basename(p).startswith("."):
            a |= 2
        return a

    def curdir(drive=MISSING):
        return ft().cwd

    def freefile(range_=MISSING):
        return ft().free(0 if range_ is MISSING else range_)

    return {
        "freefile": freefile, "eof": lambda n: ft().eof(n),
        "lof": lambda n: ft().lof(n), "loc": lambda n: ft().loc(n),
        "input": input_, "input$": input_, "dir": ft_dir(ft),
        "dir$": ft_dir(ft), "filelen": filelen,
        "filedatetime": filedatetime, "getattr": getattr_,
        "setattr": lambda path, attrs: None,
        "curdir": curdir, "curdir$": curdir,
    }


def ft_dir(ft):
    def dir_(pathname=MISSING, attributes=MISSING):
        return ft().dir(pathname, 0 if attributes is MISSING
                        else attributes)
    return dir_
