"""``Declare`` statements: procedures a macro calls in a Windows DLL.

kSheet runs no DLL code. The handful of calls published macros make
over and over (timers, Sleep, time zones, the user's name) are
answered here in Python; any other entry point fails as it would in
Excel when the DLL lacks it: run-time error 453, "Can't find DLL entry
point … in …".

A Declare's parameters are bound like a VBA procedure's, so a ByRef
argument (a Long, a SYSTEMTIME record, a String buffer) is written back
to the caller after the call.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import os
import socket
import time

from .objects import VbaObject
from .values import (EMPTY, NOTHING, VbaArray, VbaError, VbaRecord, to_long,
                     to_str)

_START = time.monotonic()


def call_declared(interp, proc, frame):
    """Run the Declare *proc* with its parameters bound in *frame*."""
    entry = proc.alias or proc.name
    key = entry.lower()
    fn = _API.get(key)
    if fn is None and key[-1:] in ("a", "w"):
        fn = _API.get(key[:-1])            # GetUserNameA → getusername
    if fn is None:
        raise VbaError(453, f"Can't find DLL entry point {entry} in "
                            f"{proc.lib}")
    names = [p.name.lower() for p in proc.params]
    args = _Args(frame.locals, names)
    return fn(args, interp)


class _Args:
    """The bound parameters, by position: ``a[0]`` reads, ``a[0] = v``
    writes (a ByRef parameter then reaches the caller)."""

    def __init__(self, store, names):
        self.store, self.names = store, names

    def __len__(self):
        return len(self.names)

    def __getitem__(self, i):
        return self.store.get(self.names[i]) if i < len(self.names) \
            else None

    def __setitem__(self, i, v):
        if i < len(self.names):
            self.store[self.names[i]] = v


# ── SYSTEMTIME and TIME_ZONE_INFORMATION records, by field order ──
def _fields(rec):
    if not isinstance(rec, VbaRecord):
        raise VbaError(13)
    return list(rec.fields)


def _read_systemtime(rec) -> _dt.datetime:
    f = _fields(rec)
    v = [to_long(rec.fields[k]) for k in f[:8]] + [0] * 8
    year, month, _dow, day, hour, minute, sec, ms = v[:8]
    return _dt.datetime(year or 1601, month or 1, day or 1, hour, minute,
                        sec, ms * 1000)


def _write_systemtime(rec, d: _dt.datetime):
    f = _fields(rec)
    vals = [d.year, d.month, (d.weekday() + 1) % 7, d.day, d.hour,
            d.minute, d.second, d.microsecond // 1000]
    for k, v in zip(f, vals):
        rec.fields[k] = v


def _local_offset_minutes(d: _dt.datetime = None) -> int:
    d = d or _dt.datetime.now()
    off = d.astimezone().utcoffset() if d.tzinfo is None else d.utcoffset()
    return int(off.total_seconds() // 60) if off else 0


def _set_text(arr, text):
    """A WCHAR[32] name field (an array of Integers)."""
    if isinstance(arr, VbaArray):
        codes = [ord(c) for c in text[:len(arr.data) - 1]]
        arr.data[:] = codes + [0] * (len(arr.data) - len(codes))


# ── the entry points ─────────────────────────────────────────────────
def _gettickcount(a, interp):
    return int((time.monotonic() - _START) * 1000) & 0x7FFFFFFF


def _gettickcount64(a, interp):
    return int((time.monotonic() - _START) * 1000)


def _getsystemmetrics(a, interp):
    """Screen sizes and the number of monitors (0 for the rest)."""
    w, h, n = 1920, 1080, 1
    try:
        from PyQt5.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is not None:
            size = app.primaryScreen().size()
            w, h, n = size.width(), size.height(), len(app.screens())
    except ImportError:
        pass
    return {0: w, 1: h, 16: w, 17: h, 61: w, 62: h, 78: w, 79: h,
            80: n}.get(to_long(a[0]), 0)


def _timegettime(a, interp):
    return _gettickcount(a, interp)


def _sleep(a, interp):
    ms = max(0, to_long(a[0]))
    end = time.monotonic() + ms / 1000.0
    while True:                      # stays stoppable: Esc / the watchdog
        left = end - time.monotonic()
        if left <= 0:
            return None
        time.sleep(min(left, 0.05))
        if interp.abort_check is not None and interp.abort_check():
            from .interp import AbortSignal
            raise AbortSignal()


def _counter_value(a, raw):
    """QueryPerformanceCounter writes a 64-bit count; declared As
    Currency the macro sees it divided by 10,000."""
    return raw / 10000.0 if isinstance(a[0], float) else raw


def _qpc(a, interp):
    a[0] = _counter_value(a, time.perf_counter_ns() // 100)   # 10 MHz
    return 1


def _qpf(a, interp):
    a[0] = _counter_value(a, 10_000_000)
    return 1


def _gettimezoneinformation(a, interp):
    rec = a[0]
    f = _fields(rec)
    now = _dt.datetime.now().astimezone()
    std = time.timezone // 60                       # minutes west of UTC
    dst = (time.altzone // 60) if time.daylight else std
    for i, k in enumerate(f):
        v = rec.fields[k]
        if i == 0:
            rec.fields[k] = std
        elif isinstance(v, VbaArray):
            _set_text(v, time.tzname[0] if i == 1 else time.tzname[-1])
        elif isinstance(v, VbaRecord):
            for kk in v.fields:                      # no rule: all zero
                v.fields[kk] = 0
        elif i == 3:
            rec.fields[k] = 0                        # StandardBias
        elif i == 6:
            rec.fields[k] = dst - std                # DaylightBias
    return 2 if time.daylight and now.dst() else 1


def _systemtimetotzspecificlocaltime(a, interp):
    utc = _read_systemtime(a[1]).replace(tzinfo=_dt.timezone.utc)
    _write_systemtime(a[2], utc.astimezone().replace(tzinfo=None))
    return 1


def _tzspecificlocaltimetosystemtime(a, interp):
    local = _read_systemtime(a[1]).astimezone()
    _write_systemtime(a[2], local.astimezone(_dt.timezone.utc)
                      .replace(tzinfo=None))
    return 1


def _getsystemtime(a, interp):
    _write_systemtime(a[0], _dt.datetime.now(_dt.timezone.utc)
                      .replace(tzinfo=None))


def _getlocaltime(a, interp):
    _write_systemtime(a[0], _dt.datetime.now())


def _fill_buffer(a, text):
    """GetUserName(buffer, size): the name and a NUL into the buffer,
    the length (with the NUL) into size."""
    buf = to_str(a[0])
    out = text + "\0"
    if len(buf) >= len(out):
        a[0] = out + buf[len(out):]
    else:
        a[0] = out
    if len(a) > 1:
        a[1] = len(out)
    return 1


def _getusername(a, interp):
    try:
        name = getpass.getuser()
    except Exception:
        name = os.environ.get("USER", "")
    return _fill_buffer(a, name)


def _getcomputername(a, interp):
    return _fill_buffer(a, socket.gethostname().split(".")[0].upper())


def _zero(a, interp):
    return 0


def _one(a, interp):
    return 1


# ── pointers ─────────────────────────────────────────────────────────
# There is no memory to point into: StrPtr / ObjPtr / VarPtr hand out a
# number that stands for the value, which the calls below (and only
# they) turn back into it.
def pointer_builtins(interp):
    interp.pointers = {}
    by_id = {}

    def pointer(v):
        key = id(v)
        got = by_id.get(key)
        if got is not None and interp.pointers.get(got) is v:
            return got
        if len(interp.pointers) > 100000:
            interp.pointers.clear()
            by_id.clear()
        p = 0x10000000 + 16 * (len(interp.pointers) + 1)
        interp.pointers[p] = v
        by_id[key] = p
        return p

    def objptr(v=None):
        return 0 if v is None or v is NOTHING else pointer(v)

    return {"strptr": pointer, "varptr": pointer, "objptr": objptr}


def _rtccallbyname(a, interp):
    """VBE7's CallByName, declared either as
    ``(obj, StrPtr(name), callType, args(), lcid) As Variant`` or with the
    result first, ``(vRet, obj, StrPtr(name), …) As Long`` (an HRESULT)."""
    out = len(a) >= 6
    k = 1 if out else 0
    obj, name, ct, arr = a[k], a[k + 1], to_long(a[k + 2]), a[k + 3]
    if not isinstance(name, str):
        name = getattr(interp, "pointers", {}).get(to_long(name), "")
    if not isinstance(obj, VbaObject):
        raise VbaError(424)
    args = list(arr) if isinstance(arr, VbaArray) else []
    name = str(name).lower()
    result = EMPTY
    if ct in (4, 8):                         # VbLet / VbSet
        if ct == 8 and type(obj).__name__ == "ClassInstance":
            obj.set_member(name, args[:-1], args[-1], True)
        else:
            obj.set_member(name, args[:-1], args[-1])
    else:
        result = obj.get_member(name, args, {})
    if out:
        a[0] = result
        return 0
    return result


_API = {
    "rtccallbyname": _rtccallbyname,
    "getsystemmetrics": _getsystemmetrics,
    "gettickcount": _gettickcount, "gettickcount64": _gettickcount64,
    "timegettime": _timegettime, "sleep": _sleep,
    "queryperformancecounter": _qpc, "queryperformancefrequency": _qpf,
    "gettimezoneinformation": _gettimezoneinformation,
    "systemtimetotzspecificlocaltime": _systemtimetotzspecificlocaltime,
    "tzspecificlocaltimetosystemtime": _tzspecificlocaltimetosystemtime,
    "getsystemtime": _getsystemtime, "getlocaltime": _getlocaltime,
    "getusername": _getusername, "getcomputername": _getcomputername,
    # harmless no-ops: sounds, keyboard state, window handles
    "messagebeep": _one, "beep": _one, "getasynckeystate": _zero,
    "getkeystate": _zero,
    # a UserForm here is no Windows window: none is found, and the calls
    # that would restyle it say that they did nothing
    "findwindow": _zero, "findwindowex": _zero, "getactivewindow": _zero,
    "getforegroundwindow": _zero, "getwindowlong": _zero,
    "getwindowlongptr": _zero, "setwindowlong": _zero,
    "setwindowlongptr": _zero, "drawmenubar": _zero,
    "setwindowpos": _zero, "showwindow": _zero,
    "setforegroundwindow": _zero, "setlayeredwindowattributes": _zero,
}
