"""Scripting.FileSystemObject, and the parts of WScript.Shell and the
file dialogs a macro can use here.

Paths go through the interpreter's FileTable, so relative ones start
where Open and Dir do and "C:\\"-style backslashes work on macOS and
Linux.  WScript.Shell does not start programs.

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
import tempfile

from .objects import VbaObject
from .range_more import ItemList
from .values import EMPTY, MISSING, VbaError, to_bool, to_long, to_str


def _guard(fn, *args):
    """Run a file operation, its failure as VBA's error number."""
    try:
        return fn(*args)
    except FileNotFoundError:
        raise VbaError(53)
    except FileExistsError:
        raise VbaError(58)
    except (PermissionError, IsADirectoryError, NotADirectoryError):
        raise VbaError(70)
    except OSError as exc:
        raise VbaError(75, str(exc))


def _when(ts):
    return _dt.datetime.fromtimestamp(int(ts))


class FileSystemObject(VbaObject):
    def __init__(self, app):
        self.app = app

    def _p(self, p):
        return self.app.path(p)

    # paths, as text
    def m_buildpath(self, path, name):
        p = to_str(path)
        sep = "" if p.endswith(("/", "\\")) or not p else os.sep
        return p + sep + to_str(name)

    @staticmethod
    def _split(p):
        p = to_str(p).rstrip("/\\")
        i = max(p.rfind("/"), p.rfind("\\"))
        return p[:i] if i > 0 else p[:i + 1], p[i + 1:]

    def m_getfilename(self, path):
        return self._split(path)[1]

    def m_getbasename(self, path):
        return os.path.splitext(self._split(path)[1])[0]

    def m_getextensionname(self, path):
        return os.path.splitext(self._split(path)[1])[1].lstrip(".")

    def m_getparentfoldername(self, path):
        return self._split(path)[0]

    def m_getabsolutepathname(self, path):
        return self._p(path) if to_str(path) else self.app.files.cwd

    def m_getdrivename(self, path):
        return os.path.splitdrive(to_str(path))[0]

    def m_gettempname(self):
        return "rad" + os.urandom(3).hex().upper() + ".tmp"

    def m_getspecialfolder(self, which):
        return Folder(self, tempfile.gettempdir())

    # tests
    def m_fileexists(self, path):
        return bool(to_str(path)) and os.path.isfile(self._p(path))

    def m_folderexists(self, path):
        return bool(to_str(path)) and os.path.isdir(self._p(path))

    def m_driveexists(self, path):
        return os.path.exists(to_str(path))

    # objects
    def m_getfile(self, path):
        p = self._p(path)
        if not os.path.isfile(p):
            raise VbaError(53)
        return File(self, p)

    def m_getfolder(self, path):
        p = self._p(path)
        if not os.path.isdir(p):
            raise VbaError(76)
        return Folder(self, p)

    def m_createfolder(self, path):
        p = self._p(path)
        if not os.path.isdir(os.path.dirname(p)):
            raise VbaError(76)
        _guard(os.mkdir, p)
        return Folder(self, p)

    # whole files; wildcards in the last part, as FSO allows
    def _match(self, spec, test):
        p = self._p(spec)
        folder, mask = os.path.split(p)
        if not any(ch in mask for ch in "*?"):
            if not test(p):
                raise VbaError(53 if test is os.path.isfile else 76)
            return [p]
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            raise VbaError(76)
        hits = [os.path.join(folder, n) for n in names
                if fnmatch.fnmatch(n.lower(), mask.lower())
                and test(os.path.join(folder, n))]
        if not hits:
            raise VbaError(53)
        return hits

    def _target(self, src, dest):
        raw = to_str(dest)
        d = self._p(dest)
        return os.path.join(d, os.path.basename(src)) if \
            raw.endswith(("/", "\\")) or os.path.isdir(d) else d

    def m_deletefile(self, filespec, force=False):
        for p in self._match(filespec, os.path.isfile):
            _guard(os.remove, p)

    def m_deletefolder(self, folderspec, force=False):
        for p in self._match(folderspec, os.path.isdir):
            if os.path.dirname(p) == p or p == os.path.expanduser("~"):
                raise VbaError(70)      # never a drive or the home folder
            _guard(shutil.rmtree, p)

    def m_copyfile(self, source, destination, overwrite=True):
        for p in self._match(source, os.path.isfile):
            t = self._target(p, destination)
            if os.path.exists(t) and overwrite is not MISSING and \
                    not to_bool(overwrite):
                raise VbaError(58)
            _guard(shutil.copy2, p, t)

    def m_movefile(self, source, destination):
        for p in self._match(source, os.path.isfile):
            t = self._target(p, destination)
            if os.path.exists(t):
                raise VbaError(58)
            _guard(shutil.move, p, t)

    def m_copyfolder(self, source, destination, overwrite=True):
        for p in self._match(source, os.path.isdir):
            t = self._target(p, destination) if to_str(
                destination).endswith(("/", "\\")) else self._p(destination)
            over = overwrite is MISSING or to_bool(overwrite)
            _guard(lambda: shutil.copytree(p, t, dirs_exist_ok=over))

    def m_movefolder(self, source, destination):
        for p in self._match(source, os.path.isdir):
            t = self._target(p, destination)
            if os.path.exists(t):
                raise VbaError(58)
            _guard(shutil.move, p, t)

    # text
    def m_createtextfile(self, filename, overwrite=True, unicode=False):
        p = self._p(filename)
        if os.path.exists(p) and overwrite is not MISSING and \
                not to_bool(overwrite):
            raise VbaError(58)
        return TextStream(p, 2, unicode is not MISSING and to_bool(unicode))

    def m_opentextfile(self, filename, iomode=1, create=False, format=0):
        p = self._p(filename)
        mode = 1 if iomode is MISSING else to_long(iomode)
        if not os.path.exists(p) and (create is MISSING
                                      or not to_bool(create)):
            raise VbaError(53)
        return TextStream(p, mode, format is not MISSING
                          and to_long(format) == -1)

    def p_drives(self):
        return Folders(self, [])


class TextStream(VbaObject):
    def __init__(self, path, mode, unicode=False):
        enc = "utf-16" if unicode else "utf-8"
        self.path, self.mode, self.pos, self.text = path, mode, 0, ""
        if mode == 1:
            raw = _guard(lambda: open(path, "rb").read())
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                enc = "utf-16"
            try:
                self.text = raw.decode("utf-8-sig" if enc == "utf-8"
                                       else enc)
            except UnicodeDecodeError:
                self.text = raw.decode("cp1252", "replace")
            self.fh = None
        else:
            self.fh = _guard(lambda: open(
                path, "a" if mode == 8 else "w", encoding=enc, newline=""))

    def _reading(self):
        if self.mode != 1:
            raise VbaError(54)

    def _out(self, text):
        if self.fh is None or self.fh.closed:
            raise VbaError(54)
        self.fh.write(text)

    def m_write(self, text):
        self._out(to_str(text))

    def m_writeline(self, text=""):
        self._out(("" if text is MISSING else to_str(text)) + "\r\n")

    def m_writeblanklines(self, lines):
        self._out("\r\n" * to_long(lines))

    def m_readall(self):
        self._reading()
        if self.pos >= len(self.text):
            raise VbaError(62)
        out, self.pos = self.text[self.pos:], len(self.text)
        return out

    def m_read(self, characters):
        self._reading()
        if self.pos >= len(self.text):
            raise VbaError(62)
        a, self.pos = self.pos, self.pos + to_long(characters)
        return self.text[a:self.pos]

    def m_readline(self):
        self._reading()
        if self.pos >= len(self.text):
            raise VbaError(62)
        i = self.text.find("\n", self.pos)
        end = len(self.text) if i < 0 else i
        line = self.text[self.pos:end].rstrip("\r")
        self.pos = end + (i >= 0)
        return line

    def m_skipline(self):
        self.m_readline()

    def m_skip(self, characters):
        self.m_read(characters)

    def p_atendofstream(self):
        return self.mode != 1 or self.pos >= len(self.text)

    def p_atendofline(self):
        return self.p_atendofstream() or \
            self.text[self.pos:self.pos + 1] in "\r\n"

    def p_line(self):
        return self.text.count("\n", 0, self.pos) + 1

    def p_column(self):
        return self.pos - self.text.rfind("\n", 0, self.pos)

    def m_close(self):
        if self.fh is not None:
            self.fh.close()


class _Entry(VbaObject):
    IGNORED_SETS = frozenset({"attributes"})

    def __init__(self, fso, path):
        self.fso, self.path = fso, path

    def p_name(self):
        return os.path.basename(self.path)

    def s_name(self, v):
        new = os.path.join(os.path.dirname(self.path), to_str(v))
        if os.path.exists(new):
            raise VbaError(58)
        _guard(os.rename, self.path, new)
        self.path = new

    def p_path(self):
        return self.path

    p_shortpath = p_path

    def p_shortname(self):
        return self.p_name()

    def p_parentfolder(self):
        return Folder(self.fso, os.path.dirname(self.path))

    def p_datelastmodified(self):
        return _when(_guard(os.stat, self.path).st_mtime)

    def p_datecreated(self):
        st = _guard(os.stat, self.path)
        return _when(getattr(st, "st_birthtime", st.st_ctime))

    def p_datelastaccessed(self):
        return _when(_guard(os.stat, self.path).st_atime)

    def p_drive(self):
        return os.path.splitdrive(self.path)[0]

    def p_attributes(self):
        return 16 if os.path.isdir(self.path) else 32

    def default_get(self, args=()):
        return self.path


class File(_Entry):
    def p_size(self):
        return _guard(os.path.getsize, self.path)

    def p_type(self):
        return (os.path.splitext(self.path)[1].lstrip(".").upper()
                + " File").strip()

    def m_delete(self, force=False):
        _guard(os.remove, self.path)

    def m_copy(self, destination, overwrite=True):
        self.fso.m_copyfile(self.path, destination, overwrite)

    def m_move(self, destination):
        t = self.fso._target(self.path, destination)
        self.fso.m_movefile(self.path, destination)
        self.path = t

    def m_openastextstream(self, iomode=1, format=0):
        return TextStream(self.path, 1 if iomode is MISSING
                          else to_long(iomode))


class Folder(_Entry):
    def _names(self, test):
        try:
            names = sorted(os.listdir(self.path), key=str.lower)
        except OSError:
            raise VbaError(70)
        return [os.path.join(self.path, n) for n in names
                if not n.startswith(".") and
                test(os.path.join(self.path, n))]

    def p_files(self):
        return Folders(self.fso, [File(self.fso, p) for p in
                                  self._names(os.path.isfile)])

    def p_subfolders(self):
        return Folders(self.fso, [Folder(self.fso, p) for p in
                                  self._names(os.path.isdir)])

    def p_size(self):
        return sum(os.path.getsize(os.path.join(d, f))
                   for d, _s, fs in os.walk(self.path) for f in fs
                   if os.path.isfile(os.path.join(d, f)))

    def p_type(self):
        return "File folder"

    def p_isrootfolder(self):
        return os.path.dirname(self.path) == self.path

    def m_delete(self, force=False):
        self.fso.m_deletefolder(self.path)

    def m_copy(self, destination, overwrite=True):
        self.fso.m_copyfolder(self.path, destination, overwrite)

    def m_move(self, destination):
        self.fso.m_movefolder(self.path, destination)

    def m_createtextfile(self, filename, overwrite=True, unicode=False):
        return self.fso.m_createtextfile(
            os.path.join(self.path, to_str(filename)), overwrite, unicode)


class Folders(ItemList):
    """Folder.Files / Folder.SubFolders, indexed by name."""

    def __init__(self, fso, items):
        self.fso, self._items = fso, items

    def items(self):
        return self._items

    def m_add(self, name):
        raise VbaError(438)


# ── WScript.Shell, WScript.Network ───────────────────────────────────
class Shell(VbaObject):
    def __init__(self, app):
        self.app = app

    def m_expandenvironmentstrings(self, text):
        import re
        return re.sub(r"%([^%]+)%", lambda m: os.environ.get(
            m.group(1), m.group(0)), to_str(text))

    def m_popup(self, text, secondstowait=0, title="", type=0):
        return self.app.host.msgbox(
            to_str(text), 0 if type is MISSING else to_long(type),
            "Windows Script Host" if title in (MISSING, "")
            else to_str(title))

    def p_currentdirectory(self):
        return self.app.files.cwd

    def p_environment(self, kind="Process", name=MISSING):
        e = _Environment()
        return e if name is MISSING else e.default_get([name])

    def m_specialfolders(self, name=MISSING):
        if name is MISSING:
            from .objects import Collection
            out = Collection()
            for n in ("Desktop", "MyDocuments", "Downloads"):
                out.m_add(self.m_specialfolders(n))
            return out
        home = os.path.expanduser("~")
        sub = {"desktop": "Desktop", "mydocuments": "Documents",
               "downloads": "Downloads"}.get(to_str(name).lower(), "")
        return os.path.join(home, sub) if sub else home

    def _no(self, *a, **kw):
        raise VbaError(70, "Starting other programs from a macro is not "
                           "allowed in kSheet")

    m_run = m_exec = m_regread = m_regwrite = m_regdelete = m_sendkeys = \
        m_appactivate = m_createshortcut = _no


class _Environment(VbaObject):
    """WshShell.Environment("Process")("PATH")"""

    def default_get(self, args=()):
        return os.environ.get(to_str(args[0]), "") if args else EMPTY

    def default_set(self, args, value):
        raise VbaError(70)

    def iterate(self):
        return [f"{k}={v}" for k, v in os.environ.items()]


class Network(VbaObject):
    def __init__(self, app):
        self.app = app

    def p_username(self):
        return self.app.host.username()

    def p_computername(self):
        import platform
        return platform.node()

    def p_userdomain(self):
        return ""


# ── file dialogs ─────────────────────────────────────────────────────
def parse_filter(text):
    """"Text Files (*.txt), *.txt,All, *.*" → [(label, patterns)]."""
    parts = [p.strip() for p in to_str(text).split(",")]
    return [(a, b) for a, b in zip(parts[::2], parts[1::2])]


class FileDialog(VbaObject):
    IGNORED_SETS = frozenset({"buttonname", "filterindex", "initialview"})

    def __init__(self, app, kind):
        self.app = app
        self.kind = {1: "open", 2: "save", 3: "open",
                     4: "folder"}.get(kind, "open")
        self.multi = kind in (1, 3)
        self.title = ""
        self.initial = ""
        self.filters = _Filters()
        self.picked = []

    def p_allowmultiselect(self):
        return self.multi

    def s_allowmultiselect(self, v):
        self.multi = to_bool(v)

    def p_title(self):
        return self.title

    def s_title(self, v):
        self.title = to_str(v)

    def p_initialfilename(self):
        return self.initial

    def s_initialfilename(self, v):
        self.initial = to_str(v)

    def p_filters(self):
        return self.filters

    def m_show(self):
        got = self.app.host.pick_files(
            self.kind, self.title, list(self.filters.items_),
            self.initial, self.multi and self.kind == "open")
        self.picked = list(got or [])
        return -1 if self.picked else 0

    def p_selecteditems(self, index=MISSING):
        from .objects import Collection
        c = Collection()
        for p in self.picked:
            c.m_add(p)
        return c if index is MISSING else c.m_item(index)

    def m_execute(self):
        for p in self.picked:
            self.app.p_workbooks().m_open(p)


class _Filters(VbaObject):
    def __init__(self):
        self.items_ = []

    def m_clear(self):
        self.items_ = []

    def m_add(self, description, extensions, position=MISSING):
        self.items_.append((to_str(description), to_str(extensions)))

    def p_count(self):
        return len(self.items_)

    def iterate(self):
        from .excel_more import Loose
        return [Loose("FileDialogFilter", description=d, extensions=e)
                for d, e in self.items_]

    def m_item(self, i):
        i = to_long(i)
        if not 1 <= i <= len(self.items_):
            raise VbaError(9)
        return self.iterate()[i - 1]

    def default_get(self, args=()):
        return self.m_item(args[0]) if args else EMPTY


def create(app, name):
    """CreateObject("Scripting.FileSystemObject") and friends."""
    if name in ("scripting.filesystemobject", "filesystemobject"):
        return FileSystemObject(app)
    if name in ("wscript.shell", "wshshell", "iwshruntimelibrary.wshshell",
                "wshruntimelibrary.wshshell"):
        return Shell(app)
    if name in ("wscript.network", "wshnetwork",
                "iwshruntimelibrary.wshnetwork"):
        return Network(app)
    return None
