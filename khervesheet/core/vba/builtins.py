"""VBA's built-in functions and constants (VBA.Strings, Math, DateTime,
Conversion, Information, Interaction) and the Excel constants macros use.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import math
import os
import random
import time

from .objects import Collection, Dictionary, VbaObject
from .values import (EMPTY, EPOCH, MISSING, NULL, VbaArray,
                     VbaCvErr, VbaError, coerce,
                     default_value, fmt_number, parse_number,
                     to_bool, to_date, to_double, to_long, to_number, to_str,
                     type_name)


def _opt(x, default):
    return default if x is MISSING else x


# ── constants ────────────────────────────────────────────────────────
CONSTANTS = {
    # strings
    "vbcrlf": "\r\n", "vbnewline": "\n", "vbcr": "\r", "vblf": "\n",
    "vbtab": "\t", "vbnullstring": "", "vbnullchar": "\0", "vbback": "\b",
    "vbformfeed": "\f", "vbverticaltab": "\v",
    # MsgBox
    "vbokonly": 0, "vbokcancel": 1, "vbabortretryignore": 2,
    "vbyesnocancel": 3, "vbyesno": 4, "vbretrycancel": 5,
    "vbcritical": 16, "vbquestion": 32, "vbexclamation": 48,
    "vbinformation": 64, "vbdefaultbutton1": 0, "vbdefaultbutton2": 256,
    "vbdefaultbutton3": 512, "vbapplicationmodal": 0,
    "vbsystemmodal": 4096, "vbmsgboxsetforeground": 65536,
    "vbok": 1, "vbcancel": 2, "vbabort": 3, "vbretry": 4, "vbignore": 5,
    "vbyes": 6, "vbno": 7,
    # compare / types
    "vbbinarycompare": 0, "vbtextcompare": 1, "vbdatabasecompare": 2,
    "vbempty": 0, "vbnull": 1, "vbinteger": 2, "vblong": 3, "vbsingle": 4,
    "vbdouble": 5, "vbcurrency": 6, "vbdate": 7, "vbstring": 8,
    "vbobject": 9, "vberror": 10, "vbboolean": 11, "vbvariant": 12,
    "vbdecimal": 14, "vbbyte": 17, "vbarray": 8192, "vblonglong": 20,
    "vbusesystemdayofweek": 0, "vbsunday": 1, "vbmonday": 2,
    "vbtuesday": 3, "vbwednesday": 4, "vbthursday": 5, "vbfriday": 6,
    "vbsaturday": 7, "vbfirstjan1": 1, "vbusesystem": 0,
    "vbgeneraldate": 0, "vblongdate": 1, "vbshortdate": 2,
    "vblongtime": 3, "vbshorttime": 4, "vbuppercase": 1, "vblowercase": 2,
    "vbpropercase": 3, "vbtrue": -1, "vbfalse": 0, "vbusedefault": -2,
    "vbobjecterror": -2147221504,
    # colours (BGR, as VBA's RGB)
    "vbblack": 0x000000, "vbred": 0x0000FF, "vbgreen": 0x00FF00,
    "vbyellow": 0x00FFFF, "vbblue": 0xFF0000, "vbmagenta": 0xFF00FF,
    "vbcyan": 0xFFFF00, "vbwhite": 0xFFFFFF,
    # Excel: directions, alignment, calculation, sheets …
    "xlup": -4162, "xldown": -4121, "xltoleft": -4159, "xltoright": -4161,
    "xlshiftup": -4162, "xlshifttoleft": -4159, "xlshiftdown": -4121,
    "xlshifttoright": -4161,
    "xlleft": -4131, "xlright": -4152, "xlcenter": -4108,
    "xlgeneral": 1, "xljustify": -4130, "xltop": -4160, "xlbottom": -4107,
    "xldistributed": -4117, "xlcenteracrossselection": 7, "xlfill": 5,
    "xlcalculationmanual": -4135, "xlcalculationautomatic": -4105,
    "xlcalculationsemiautomatic": 2,
    "xlnone": -4142, "xlautomatic": -4105, "xlsolid": 1,
    "xlcontinuous": 1, "xldash": -4115, "xldot": -4118, "xldouble": -4119,
    "xlthin": 2, "xlmedium": -4138, "xlthick": 4, "xlhairline": 1,
    "xledgeleft": 7, "xledgetop": 8, "xledgebottom": 9, "xledgeright": 10,
    "xlinsidevertical": 11, "xlinsidehorizontal": 12,
    "xldiagonaldown": 5, "xldiagonalup": 6,
    "xlvalues": -4163, "xlformulas": -4123, "xlcomments": -4144,
    "xlwhole": 1, "xlpart": 2, "xlbyrows": 1, "xlbycolumns": 2,
    "xlnext": 1, "xlprevious": 2,
    "xlascending": 1, "xldescending": 2, "xlyes": 1, "xlno": 2,
    "xlguess": 0, "xlsortonvalues": 0, "xltoptobottom": 1,
    "xlpasteall": -4104, "xlpastevalues": -4163, "xlpasteformats": -4122,
    "xlpasteformulas": -4123, "xlpastevaluesandnumberformats": 12,
    "xlpastecolumnwidths": 8, "xlpastespecialoperationnone": -4142,
    "xlfilldefault": 0, "xlfillcopy": 1, "xlfillseries": 2,
    "xlformatfromleftorabove": 0, "xlformatfromrightorbelow": 1,
    "xlcelltypeblanks": 4, "xlcelltypeconstants": 2,
    "xlcelltypeformulas": -4123, "xlcelltypelastcell": 11,
    "xlcelltypevisible": 12, "xlworksheet": -4167,
    "xlsheetvisible": -1, "xlsheethidden": 0, "xlsheetveryhidden": 2,
    "xlunderlinestylenone": -4142, "xlunderlinestylesingle": 2,
    "xlunderlinestyledouble": -4119, "xlthemecolorlight1": 2,
    "xlthemecolordark1": 1, "xlthemefontminor": 2, "xlthemefontmajor": 1,
    "xlthemefontnone": 0, "xlcolorindexnone": -4142,
    "xlcolorindexautomatic": -4105, "xlmaximized": -4137,
    "xlminimized": -4140, "xlnormal": -4143, "xlopenxmlworkbook": 51,
    "xlopenxmlworkbookmacroenabled": 52, "xlcsv": 6, "xlworkbooknormal":
    -4143, "xla1": 1, "xlr1c1": -4150, "xlerrdiv0": 2007,
    "xlerrna": 2042, "xlerrname": 2029, "xlerrnull": 2000,
    "xlerrnum": 2036, "xlerrref": 2023, "xlerrvalue": 2015,
    "xlwait": 2, "xldefault": -4143, "xlibeam": 3, "xlnorthwestarrow": 1,
    "xlmanual": -4135, "xlpattern": 1, "xllinestylenone": -4142,
    "xlnocaption": 0, "xldatabase": 1, "xllineorder": 0,
    "xltextvalues": 2, "xlerrors": 16, "xlnumbers": 1, "xllogical": 4,
    "xlanyvalue": 0, "xlbetween": 1, "xlvalidatelist": 3,
    "xlvalidalertstop": 1, "xlcellvalue": 1, "xlgreater": 5, "xlless": 6,
    "xlequal": 3, "xlexpression": 2,
    "xlsrcexternal": 0, "xlsrcrange": 1, "xlsrcxml": 2, "xlsrcquery": 3,
    "xlsrcmodel": 4, "xltotalscalculationnone": 0,
    "xltotalscalculationsum": 1, "xltotalscalculationaverage": 2,
    "xltotalscalculationcount": 3, "xltotalscalculationcountnums": 4,
    "xltotalscalculationmin": 5, "xltotalscalculationmax": 6,
    "xltotalscalculationstddev": 7, "xltotalscalculationvar": 8,
    "xltotalscalculationcustom": 9,
}


# ── Format ───────────────────────────────────────────────────────────
_NAMED_FORMATS = {
    "general number": None, "currency": "$#,##0.00", "fixed": "0.00",
    "standard": "#,##0.00", "percent": "0.00%", "scientific": "0.00E+00",
    "yes/no": "yesno", "true/false": "truefalse", "on/off": "onoff",
}


def vba_format(value, fmt=MISSING):
    value = default_value(value)
    if value is EMPTY or value is NULL:
        return ""
    if fmt is MISSING or to_str(fmt) == "":
        return to_str(value)
    f = to_str(fmt)
    low = f.lower()
    if isinstance(value, _dt.datetime) or low in (
            "short date", "long date", "medium date", "short time",
            "long time", "medium time", "general date") or \
            any(t in low for t in ("yy", "mm", "dd", "hh", "nn", "ss")) \
            and not any(c in low for c in "0#"):
        try:
            d = to_date(value)
        except VbaError:
            return to_str(value)
        return _format_date(d, f)
    if low in _NAMED_FORMATS:
        named = _NAMED_FORMATS[low]
        if named is None:
            return to_str(value)
        if named in ("yesno", "truefalse", "onoff"):
            b = to_bool(value)
            return {"yesno": ("Yes", "No"), "truefalse": ("True", "False"),
                    "onoff": ("On", "Off")}[named][0 if b else 1]
        f = named
    if isinstance(value, str):
        n = parse_number(value)
        if n is None:
            return _format_text(value, f)
        value = n
    if isinstance(value, bool):
        value = -1 if value else 0
    try:
        x = float(value)
    except (TypeError, ValueError):
        return to_str(value)
    return format_number_code(x, f)


def _format_text(s, f):
    if "@" in f:
        out, i = [], 0
        for ch in f:
            if ch == "@":
                out.append(s[i] if i < len(s) else "")
                i += 1
            else:
                out.append(ch)
        return "".join(out) + s[i:] if f.count("@") == 1 and len(s) > 1 \
            else "".join(out)
    if f in (">",):
        return s.upper()
    if f in ("<",):
        return s.lower()
    return s


def format_number_code(x, f):
    """A number under an Excel/VBA number format code (the common
    parts: 0 # , . % E+, literal text, sections for negatives/zero)."""
    sections = _split_sections(f)
    if len(sections) > 1:
        if x < 0:
            f = sections[1]
            x = -x
            neg_explicit = True
        elif x == 0 and len(sections) > 2:
            f = sections[2]
            neg_explicit = False
        else:
            f = sections[0]
            neg_explicit = False
    else:
        neg_explicit = False
    prefix, body, suffix = _split_literal(f)
    if not body:
        return prefix + suffix
    pct = body.count("%")
    body = body.replace("%", "")
    x_scaled = x * (100 ** pct)
    m = None
    import re
    m = re.match(r"^([0#,]*)(?:\.([0#]*))?(?:[eE]([+-])([0#]+))?$", body)
    if not m:
        return fmt_number(x)
    ip, fp, esign, ep = m.group(1) or "", m.group(2), m.group(3), m.group(4)
    decimals = len(fp) if fp is not None else 0
    min_dec = (fp or "").rstrip("#").count("0") if fp else 0
    grouping = "," in ip
    min_int = ip.replace(",", "").count("0")
    if esign:
        if x_scaled == 0:
            exp = 0
        else:
            exp = int(math.floor(math.log10(abs(x_scaled))))
        mant = x_scaled / (10 ** exp)
        s = _fixed(abs(mant), decimals, min_dec, min_int, False)
        if float(s) >= 10:
            exp += 1
            s = _fixed(abs(mant) / 10, decimals, min_dec, min_int, False)
        es = f"{abs(exp):0{len(ep)}d}"
        s = s + "E" + ("-" if exp < 0 else ("+" if esign == "+" else "")) \
            + es
    else:
        s = _fixed(abs(x_scaled), decimals, min_dec, min_int, grouping)
    if pct:
        s += "%" * pct
    neg = x_scaled < 0 and not neg_explicit and float(
        s.replace(",", "").rstrip("%").split("E")[0] or 0) != 0
    return ("-" if neg else "") + prefix + s + suffix


def _fixed(x, decimals, min_dec, min_int, grouping):
    from decimal import ROUND_HALF_UP, Decimal
    q = Decimal(repr(x)).quantize(Decimal(1).scaleb(-decimals),
                                  ROUND_HALF_UP)
    s = f"{q:.{decimals}f}"
    ip, _, fp = s.partition(".")
    if fp:
        fp = fp.rstrip("0")
        fp = fp + "0" * max(0, min_dec - len(fp))
    if ip == "0" and min_int == 0:
        ip = ""
    if len(ip) < min_int:
        ip = "0" * (min_int - len(ip)) + ip
    if grouping and ip:
        ip = f"{int(ip):,}"
    return ip + ("." + fp if fp or decimals and min_dec else
                 ("." if decimals and not fp and min_dec else ""))


def _split_sections(f):
    out, cur, q = [], [], False
    for ch in f:
        if ch == '"':
            q = not q
        if ch == ";" and not q:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _split_literal(f):
    """(text before, number part, text after) of a format section."""
    import re
    parts = re.split(r'("[^"]*"|\\.)', f)
    plain = []
    for p in parts:
        if p.startswith('"') and p.endswith('"') and len(p) >= 2:
            plain.append(("lit", p[1:-1]))
        elif p.startswith("\\") and len(p) == 2:
            plain.append(("lit", p[1]))
        elif p:
            plain.append(("raw", p))
    prefix, body, suffix = [], [], []
    for kind, text in plain:
        if kind == "lit":
            (suffix if body else prefix).append(text)
            continue
        for ch in text:
            if ch in "0#,.%eE+-" and not (ch in "+-" and not body) and \
                    not (ch in "eE" and not body):
                if suffix:
                    suffix.append(ch)
                else:
                    body.append(ch)
            elif ch in "$£€()[] " or not ch.isalnum():
                (suffix if body else prefix).append(ch)
            else:
                (suffix if body else prefix).append(ch)
    return "".join(prefix), "".join(body), "".join(suffix)


_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
         "Saturday", "Sunday"]


def _format_date(d, f):
    low = f.lower()
    if low == "short date":
        return f"{d.month}/{d.day}/{d.year}"
    if low == "long date":
        return f"{_DAYS[d.weekday()]}, {_MONTHS[d.month - 1]} {d.day}, " \
               f"{d.year}"
    if low == "medium date":
        return f"{d.day:02d}-{_MONTHS[d.month - 1][:3]}-{d.year % 100:02d}"
    if low in ("long time", "medium time"):
        return d.strftime("%I:%M:%S %p").lstrip("0")
    if low == "short time":
        return f"{d.hour:02d}:{d.minute:02d}"
    if low == "general date":
        return to_str(d)
    out, i = [], 0
    ampm = "am/pm" in low or "a/p" in low
    last_was_hour = False
    while i < len(f):
        rest = low[i:]
        if rest.startswith('"'):
            j = f.find('"', i + 1)
            out.append(f[i + 1:j])
            i = j + 1
            continue
        for tok, fn in (
                ("yyyy", lambda: f"{d.year:04d}"),
                ("yy", lambda: f"{d.year % 100:02d}"),
                ("mmmm", lambda: _MONTHS[d.month - 1]),
                ("mmm", lambda: _MONTHS[d.month - 1][:3]),
                ("mm", None), ("m", None),
                ("dddd", lambda: _DAYS[d.weekday()]),
                ("ddd", lambda: _DAYS[d.weekday()][:3]),
                ("dd", lambda: f"{d.day:02d}"),
                ("d", lambda: f"{d.day}"),
                ("hh", lambda: f"{(d.hour % 12 or 12) if ampm else d.hour:02d}"),
                ("h", lambda: f"{(d.hour % 12 or 12) if ampm else d.hour}"),
                ("nn", lambda: f"{d.minute:02d}"),
                ("n", lambda: f"{d.minute}"),
                ("ss", lambda: f"{d.second:02d}"),
                ("s", lambda: f"{d.second}"),
                ("am/pm", lambda: "AM" if d.hour < 12 else "PM"),
                ("a/p", lambda: "A" if d.hour < 12 else "P")):
            if rest.startswith(tok):
                if tok in ("mm", "m"):
                    # minutes right after an hour, else the month
                    if last_was_hour:
                        out.append(f"{d.minute:02d}" if tok == "mm"
                                   else f"{d.minute}")
                    else:
                        out.append(f"{d.month:02d}" if tok == "mm"
                                   else f"{d.month}")
                else:
                    out.append(fn())
                last_was_hour = tok in ("hh", "h")
                i += len(tok)
                break
        else:
            if f[i] not in " :/-.,":
                last_was_hour = False
            out.append(f[i])
            i += 1
    return "".join(out)


# ── the function table ───────────────────────────────────────────────
def make_builtins(interp):
    app = lambda: interp.app  # noqa: E731

    def msgbox(prompt=EMPTY, buttons=0, title=MISSING, helpfile=MISSING,
               context=MISSING):
        text = to_str(prompt)
        b = to_long(_opt(buttons, 0))
        t = "Microsoft Excel" if title is MISSING else to_str(title)
        h = getattr(app(), "host", None)
        if h is not None:
            return to_long(h.msgbox(text, b, t))
        interp.debug_print(f"[MsgBox] {text}")
        return 1 if b & 7 in (0, 1) else 6

    def inputbox(prompt=EMPTY, title=MISSING, default=MISSING, xpos=MISSING,
                 ypos=MISSING, helpfile=MISSING, context=MISSING):
        h = getattr(app(), "host", None)
        t = "Microsoft Excel" if title is MISSING else to_str(title)
        d = "" if default is MISSING else to_str(default)
        if h is not None:
            r = h.inputbox(to_str(prompt), t, d)
            return "" if r is None or r is False else to_str(r)
        return d

    def left(s, n):
        if s is NULL:
            return NULL
        n = to_long(n)
        if n < 0:
            raise VbaError(5)
        return to_str(s)[:n]

    def right(s, n):
        if s is NULL:
            return NULL
        n = to_long(n)
        if n < 0:
            raise VbaError(5)
        s = to_str(s)
        return s[len(s) - n:] if n else ""

    def mid(s, start, length=MISSING):
        if s is NULL:
            return NULL
        s = to_str(s)
        st = to_long(start)
        if st < 1:
            raise VbaError(5)
        if length is MISSING:
            return s[st - 1:]
        n = to_long(length)
        if n < 0:
            raise VbaError(5)
        return s[st - 1:st - 1 + n]

    def instr(*a):
        a = list(a)
        while a and a[-1] is MISSING:
            a.pop()
        start = 1
        if len(a) >= 3:
            start = to_long(a.pop(0))
        if len(a) < 2:
            raise VbaError(449)
        s1, s2 = to_str(a[0]), to_str(a[1])
        cmp = to_long(a[2]) if len(a) > 2 else (
            1 if _text_mode(interp) else 0)
        if start < 1:
            raise VbaError(5)
        if cmp == 1:
            s1, s2 = s1.lower(), s2.lower()
        if s2 == "":
            return start if start <= len(s1) + 1 else 0
        return s1.find(s2, start - 1) + 1

    def instrrev(s1, s2, start=-1, compare=0):
        s1, s2 = to_str(s1), to_str(s2)
        start = to_long(_opt(start, -1))
        if to_long(_opt(compare, 0)) == 1:
            s1, s2 = s1.lower(), s2.lower()
        end = len(s1) if start == -1 else start
        if s2 == "":
            return end
        return s1.rfind(s2, 0, end) + 1

    def replace(expression, find, replace_, start=1, count=-1, compare=0):
        s = to_str(expression)
        f = to_str(find)
        r = to_str(replace_)
        st = to_long(_opt(start, 1))
        n = to_long(_opt(count, -1))
        s = s[st - 1:]
        if f == "":
            return s
        if to_long(_opt(compare, 0)) == 1:
            import re
            return re.sub(re.escape(f), lambda m: r, s,
                          count=0 if n < 0 else n, flags=re.I)
        return s.replace(f, r, -1 if n < 0 else n)

    def split(expression, delimiter=" ", limit=-1, compare=0):
        s = to_str(expression)
        d = to_str(_opt(delimiter, " "))
        lim = to_long(_opt(limit, -1))
        if s == "":
            a = VbaArray([(0, -1)])
            return a
        if d == "":
            parts = [s]
        else:
            parts = s.split(d, lim - 1 if lim > 0 else -1)
        return VbaArray.from_list(parts, 0)

    def join(sourcearray, delimiter=" "):
        if not isinstance(sourcearray, VbaArray):
            raise VbaError(13)
        return to_str(_opt(delimiter, " ")).join(
            to_str(x) for x in sourcearray.data)

    def strcomp(a, b, compare=0):
        x, y = to_str(a), to_str(b)
        if to_long(_opt(compare, 0)) == 1:
            x, y = x.lower(), y.lower()
        return 0 if x == y else (-1 if x < y else 1)

    def strconv(s, conversion, lcid=MISSING):
        s, c = to_str(s), to_long(conversion)
        if c & 3 == 3:                  # vbProperCase; "O'neil" as in VBA
            import re
            return re.sub(r"[^\s\0]+",
                          lambda m: m.group(0)[:1].upper() +
                          m.group(0)[1:].lower(), s)
        if c & 1:
            return s.upper()
        return s.lower() if c & 2 else s

    def string_(number, character):
        ch = character
        if isinstance(default_value(ch), (int, float)):
            ch = chr(to_long(ch))
        return to_str(ch)[:1] * to_long(number)

    def val(s):
        import re
        t = to_str(s).replace(" ", "").replace("\t", "")
        if t[:2].lower() == "&h":
            m = re.match(r"[0-9a-fA-F]+", t[2:])
            return int(m.group(0), 16) if m else 0
        m = re.match(r"[+-]?(\d+\.?\d*|\.\d+)([eEdD][+-]?\d+)?", t)
        if not m:
            return 0
        x = float(m.group(0).replace("d", "e").replace("D", "e"))
        return x

    def cstr(v):
        v = default_value(v)
        if v is NULL:
            raise VbaError(94)
        return to_str(v)

    def cdbl(v):
        return to_double(_numeric_text(v))

    def cint(v):
        return coerce(_numeric_text(v), "integer")

    def clng(v):
        return coerce(_numeric_text(v), "long")

    def cbool(v):
        return to_bool(v)

    def cdate(v):
        return to_date(v)

    def ccur(v):
        return coerce(v, "currency")

    def cbyte(v):
        return coerce(v, "byte")

    def cvar(v):
        return default_value(v)

    def cverr(v):
        return VbaCvErr(to_long(v))

    def isnumeric(v):
        v = _soft_default(v)
        if v is _NO_DEFAULT:
            return False
        if isinstance(v, bool) or isinstance(v, (int, float)):
            return True
        if v is EMPTY:
            return True
        if isinstance(v, str):
            return parse_number(v) is not None
        return False

    def isdate(v):
        v = _soft_default(v)
        if isinstance(v, _dt.datetime):
            return True
        if isinstance(v, str):
            try:
                to_date(v)
                return parse_number(v) is None
            except VbaError:
                return False
        return False

    def isempty(v):
        return _soft_default(v) is EMPTY

    def isarray(v):
        return isinstance(v, VbaArray)

    def isobject(v):
        return isinstance(v, VbaObject) or v is None

    def isnull(v):
        return _soft_default(v) is NULL

    def ismissing(v):
        return v is MISSING

    def iserror(v):
        return isinstance(_soft_default(v), VbaCvErr)

    def ubound(arr, dimension=1):
        if isinstance(arr, VbaObject):
            arr = default_value(arr)
        if not isinstance(arr, VbaArray):
            raise VbaError(13)
        return arr.ubound(to_long(_opt(dimension, 1)))

    def lbound(arr, dimension=1):
        if isinstance(arr, VbaObject):
            arr = default_value(arr)
        if not isinstance(arr, VbaArray):
            raise VbaError(13)
        return arr.lbound(to_long(_opt(dimension, 1)))

    def array(*items):
        return VbaArray.from_list([x for x in items], 0)

    def round_(number, numdigitsafterdecimal=0):
        x = to_double(number)
        n = to_long(_opt(numdigitsafterdecimal, 0))
        from decimal import ROUND_HALF_EVEN, Decimal
        r = float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-n),
                                            ROUND_HALF_EVEN))
        return r

    def int_(v):
        n = to_number(v)
        return math.floor(n) if isinstance(n, float) else n

    def fix(v):
        n = to_number(v)
        return math.trunc(n) if isinstance(n, float) else n

    def sgn(v):
        n = to_number(v)
        return (n > 0) - (n < 0)

    def log(v):
        x = to_double(v)
        if x <= 0:
            raise VbaError(5)
        return math.log(x)

    def sqr(v):
        x = to_double(v)
        if x < 0:
            raise VbaError(5)
        return math.sqrt(x)

    def rnd(number=MISSING):
        return random.random()

    def randomize(seed=MISSING):
        random.seed(None if seed is MISSING else to_double(seed))

    def now():
        d = _dt.datetime.now()
        return d.replace(microsecond=0)

    def date():
        d = _dt.date.today()
        return _dt.datetime(d.year, d.month, d.day)

    def time_():
        d = _dt.datetime.now()
        return _dt.datetime(1899, 12, 30, d.hour, d.minute, d.second)

    def timer():
        d = _dt.datetime.now()
        return d.hour * 3600 + d.minute * 60 + d.second + \
            d.microsecond / 1e6

    def dateserial(year, month, day):
        y, m, dd = to_long(year), to_long(month), to_long(day)
        if 0 <= y < 30:
            y += 2000
        elif 30 <= y < 100:
            y += 1900
        y += (m - 1) // 12
        m = (m - 1) % 12 + 1
        return _dt.datetime(y, m, 1) + _dt.timedelta(days=dd - 1)

    def timeserial(hour, minute, second):
        secs = to_long(hour) * 3600 + to_long(minute) * 60 + \
            to_long(second)
        return EPOCH + _dt.timedelta(seconds=secs)

    def datevalue(v):
        d = to_date(v)
        return _dt.datetime(d.year, d.month, d.day)

    def timevalue(v):
        d = to_date(v)
        return _dt.datetime(1899, 12, 30, d.hour, d.minute, d.second)

    def _interval(interval):
        i = to_str(interval).lower()
        if i not in ("yyyy", "q", "m", "y", "d", "w", "ww", "h", "n", "s"):
            raise VbaError(5)
        return i

    def dateadd(interval, number, date_):
        i = _interval(interval)
        n = to_long(number) if i not in ("d", "y", "w", "h", "n", "s") \
            else to_double(number)
        d = to_date(date_)
        if i in ("yyyy", "q", "m"):
            months = int(n) * {"yyyy": 12, "q": 3, "m": 1}[i]
            y = d.year + (d.month - 1 + months) // 12
            m = (d.month - 1 + months) % 12 + 1
            import calendar
            day = min(d.day, calendar.monthrange(y, m)[1])
            return d.replace(year=y, month=m, day=day)
        secs = {"d": 86400, "y": 86400, "w": 86400, "ww": 604800,
                "h": 3600, "n": 60, "s": 1}[i]
        return d + _dt.timedelta(seconds=n * secs)

    def datediff(interval, date1, date2, firstdayofweek=MISSING,
                 firstweekofyear=MISSING):
        i = _interval(interval)
        a, b = to_date(date1), to_date(date2)
        if i == "yyyy":
            return b.year - a.year
        if i == "q":
            return (b.year - a.year) * 4 + (b.month - 1) // 3 - \
                (a.month - 1) // 3
        if i == "m":
            return (b.year - a.year) * 12 + b.month - a.month
        if i in ("d", "y", "w"):
            days = (b.date() - a.date()).days
            return days // 7 if i == "w" else days
        if i == "ww":
            return ((b.date() - a.date()).days) // 7
        secs = (b - a).total_seconds()
        if i == "h":
            return int((b.replace(minute=0, second=0) -
                        a.replace(minute=0, second=0)).total_seconds()
                       // 3600)
        if i == "n":
            return int((b.replace(second=0) - a.replace(second=0))
                       .total_seconds() // 60)
        return int(secs)

    def datepart(interval, date_, firstdayofweek=MISSING,
                 firstweekofyear=MISSING):
        i = _interval(interval)
        d = to_date(date_)
        return {"yyyy": d.year, "q": (d.month - 1) // 3 + 1, "m": d.month,
                "y": d.timetuple().tm_yday, "d": d.day,
                "w": (d.weekday() + 1) % 7 + 1,
                "ww": int(d.strftime("%U")) + 1, "h": d.hour,
                "n": d.minute, "s": d.second}[i]

    def weekday(date_, firstdayofweek=1):
        d = to_date(date_)
        first = to_long(_opt(firstdayofweek, 1)) or 1
        sunday_based = (d.weekday() + 1) % 7 + 1      # Sunday = 1
        return (sunday_based - first) % 7 + 1

    def monthname(month, abbreviate=False):
        name = _MONTHS[to_long(month) - 1]
        return name[:3] if to_bool(_opt(abbreviate, False)) else name

    def weekdayname(wd, abbreviate=False, firstdayofweek=1):
        first = to_long(_opt(firstdayofweek, 1)) or 1
        idx = (to_long(wd) - 1 + first - 1) % 7     # 0 = Sunday
        name = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday",
                "Friday", "Saturday"][idx]
        return name[:3] if to_bool(_opt(abbreviate, False)) else name

    def iif(expression, truepart, falsepart):
        return truepart if to_bool(expression) else falsepart

    def choose(index, *choices):
        i = to_long(index)
        if 1 <= i <= len(choices):
            return choices[i - 1]
        return NULL

    def switch(*pairs):
        for i in range(0, len(pairs) - 1, 2):
            if to_bool(pairs[i]):
                return pairs[i + 1]
        return NULL

    def environ(expression):
        e = default_value(expression)
        if isinstance(e, (int, float)):
            items = list(os.environ.items())
            i = int(e)
            return f"{items[i - 1][0]}={items[i - 1][1]}" \
                if 1 <= i <= len(items) else ""
        key = to_str(e)
        if key.upper() == "USERNAME":
            return os.environ.get("USERNAME") or os.environ.get("USER", "")
        return os.environ.get(key, "")

    def createobject(cls, servername=MISSING):
        name = to_str(cls).lower()
        if name == "scripting.dictionary":
            return Dictionary()
        if name in ("vba.collection", "collection"):
            return Collection()
        if name in ("vbscript.regexp", "vbscript.regexp.5.5"):
            from .regexp import RegExp
            return RegExp()
        a = app()
        if a is not None and hasattr(a, "new_object"):
            obj = a.new_object(name)
            if obj is not None:
                return obj
        raise VbaError(429, f"ActiveX component can't create object "
                            f"({cls})")

    def typename(v):
        return type_name(v)

    def vartype(v):
        v2 = v
        if isinstance(v2, VbaObject):
            return 9
        return {"Empty": 0, "Null": 1, "Integer": 2, "Long": 3,
                "Double": 5,
                "Date": 7, "String": 8, "Boolean": 11, "Nothing": 9,
                "Error": 10}.get(type_name(v2),
                                 8204 if isinstance(v2, VbaArray) else 12)

    def hex_(v):
        n = to_long(v)
        if n < 0:
            n &= 0xFFFFFFFF if n < -32768 else 0xFFFF
        return f"{n:X}"

    def oct_(v):
        n = to_long(v)
        if n < 0:
            n &= 0xFFFFFFFF
        return f"{n:o}"

    def nz(v, valueifnull=""):
        return valueifnull if default_value(v) in (NULL, EMPTY) else v

    def doevents():
        a = app()
        if a is not None and hasattr(a, "doevents"):
            a.doevents()
        return 0

    def rgb(red, green, blue):
        r, g, b = (max(0, min(255, to_long(x))) for x in (red, green, blue))
        return r + (g << 8) + (b << 16)

    def qbcolor(color):
        table = [0x000000, 0x800000, 0x008000, 0x808000, 0x000080,
                 0x800080, 0x008080, 0xC0C0C0, 0x808080, 0xFF0000,
                 0x00FF00, 0xFFFF00, 0x0000FF, 0xFF00FF, 0x00FFFF,
                 0xFFFFFF]
        c = table[to_long(color) % 16]
        return ((c & 0xFF) << 16) | (c & 0xFF00) | (c >> 16)

    def filter_(sourcearray, match, include=True, compare=0):
        m = to_str(match)
        inc = to_bool(_opt(include, True))
        text = to_long(_opt(compare, 0)) == 1
        out = []
        for x in sourcearray.data:
            s = to_str(x)
            hit = (m.lower() in s.lower()) if text else (m in s)
            if hit == inc:
                out.append(s)
        return VbaArray.from_list(out, 0)

    def formatnumber(expression, numdigitsafterdecimal=2,
                     includeleadingdigit=-1, useparensfornegativenumbers=0,
                     groupdigits=-1):
        n = to_long(_opt(numdigitsafterdecimal, 2))
        grp = to_long(_opt(groupdigits, -1)) != 0
        code = ("#,##0" if grp else "0") + ("." + "0" * n if n > 0 else "")
        return format_number_code(to_double(expression), code)

    def formatpercent(expression, numdigitsafterdecimal=2, *rest):
        n = to_long(_opt(numdigitsafterdecimal, 2))
        return format_number_code(to_double(expression),
                                  "0" + ("." + "0" * n if n else "") + "%")

    def formatcurrency(expression, numdigitsafterdecimal=2, *rest):
        n = to_long(_opt(numdigitsafterdecimal, 2))
        return format_number_code(to_double(expression), "$#,##0" + (
            "." + "0" * n if n else ""))

    def formatdatetime(date_, namedformat=0):
        d = to_date(date_)
        k = to_long(_opt(namedformat, 0))
        return {0: to_str(d), 1: _format_date(d, "long date"),
                2: _format_date(d, "short date"),
                3: _format_date(d, "long time"),
                4: _format_date(d, "short time")}.get(k, to_str(d))

    def application_run(*a):
        return interp.app.get_member("run", list(a), {})

    def str_(v):
        n = to_number(v)
        s = fmt_number(n)
        return s if n < 0 else " " + s

    def space(n):
        return " " * to_long(n)

    def lcase(s):
        return NULL if s is NULL else to_str(s).lower()

    def ucase(s):
        return NULL if s is NULL else to_str(s).upper()

    def trim(s):
        return NULL if s is NULL else to_str(s).strip(" ")

    def ltrim(s):
        return NULL if s is NULL else to_str(s).lstrip(" ")

    def rtrim(s):
        return NULL if s is NULL else to_str(s).rstrip(" ")

    def len_(v):
        if v is NULL:
            return NULL
        return len(to_str(v))

    def chr_(code):
        return chr(to_long(code))

    def asc(s):
        s = to_str(s)
        if not s:
            raise VbaError(5)
        return ord(s[0])

    def strreverse(s):
        return to_str(s)[::-1]

    def abs_(v):
        n = to_number(v)
        return abs(n)

    def year(v):
        return to_date(v).year

    def month(v):
        return to_date(v).month

    def day(v):
        return to_date(v).day

    def hour(v):
        return to_date(v).hour

    def minute(v):
        return to_date(v).minute

    def second(v):
        return to_date(v).second

    def callbyname(obj, procname, calltype, *args):
        ct = to_long(calltype)
        name = to_str(procname).lower()
        if ct == 4 or ct == 8:      # VbLet / VbSet
            obj.set_member(name, list(args[:-1]), args[-1])
            return EMPTY
        return obj.get_member(name, list(args), {})

    def sleep(ms=0):
        time.sleep(min(to_double(ms) / 1000.0, 5))

    table = {
        "msgbox": msgbox, "inputbox": inputbox,
        "len": len_, "left": left, "right": right, "mid": mid,
        "left$": left, "right$": right, "mid$": mid,
        "instr": instr, "instrrev": instrrev, "replace": replace,
        "split": split, "join": join, "strcomp": strcomp,
        "strconv": strconv, "strreverse": strreverse,
        "lcase": lcase, "ucase": ucase, "trim": trim, "ltrim": ltrim,
        "rtrim": rtrim, "space": space, "string": string_, "chr": chr_,
        "chrw": chr_, "chr$": chr_, "asc": asc, "ascw": asc,
        "format": vba_format, "format$": vba_format,
        "formatnumber": formatnumber, "formatpercent": formatpercent,
        "formatcurrency": formatcurrency, "formatdatetime": formatdatetime,
        "val": val, "str": str_, "cstr": cstr, "cdbl": cdbl, "csng": cdbl,
        "cint": cint, "clng": clng, "clnglng": clng, "clngptr": clng,
        "cbool": cbool, "cdate": cdate, "cvdate": cdate, "ccur": ccur,
        "cdec": cdbl, "cbyte": cbyte, "cvar": cvar, "cverr": cverr,
        "isnumeric": isnumeric, "isdate": isdate, "isempty": isempty,
        "isarray": isarray, "isobject": isobject, "isnull": isnull,
        "ismissing": ismissing, "iserror": iserror,
        "ubound": ubound, "lbound": lbound, "array": array,
        "abs": abs_, "int": int_, "fix": fix, "sgn": sgn, "sqr": sqr,
        "exp": lambda v: math.exp(to_double(v)), "log": log,
        "sin": lambda v: math.sin(to_double(v)),
        "cos": lambda v: math.cos(to_double(v)),
        "tan": lambda v: math.tan(to_double(v)),
        "atn": lambda v: math.atan(to_double(v)),
        "round": round_, "rnd": rnd, "randomize": randomize,
        "now": now, "date": date, "date$": lambda: to_str(date()),
        "time": time_, "time$": lambda: time_().strftime("%H:%M:%S"),
        "timer": timer, "dateserial": dateserial, "timeserial": timeserial,
        "datevalue": datevalue, "timevalue": timevalue, "dateadd": dateadd,
        "datediff": datediff, "datepart": datepart, "weekday": weekday,
        "year": year, "month": month, "day": day, "hour": hour,
        "minute": minute, "second": second, "monthname": monthname,
        "weekdayname": weekdayname,
        "iif": iif, "choose": choose, "switch": switch, "environ": environ,
        "environ$": environ, "createobject": createobject,
        "getobject": createobject, "typename": typename,
        "vartype": vartype, "hex": hex_, "hex$": hex_, "oct": oct_,
        "nz": nz, "doevents": doevents, "rgb": rgb, "qbcolor": qbcolor,
        "filter": filter_, "callbyname": callbyname, "sleep": sleep,
        "beep": lambda: None, "shell": shell,
    }
    return table


def shell(*a, **kw):
    raise VbaError(70, "Starting other programs from a macro is not "
                       "allowed in kSheet")


_NO_DEFAULT = object()


def _soft_default(v):
    """An object's default value for the Is… functions; an object with
    none (a Collection, a class) is simply not empty, null or numeric."""
    if isinstance(v, VbaObject):
        try:
            return default_value(v)
        except VbaError:
            return _NO_DEFAULT
    return v


def _numeric_text(v):
    v = default_value(v)
    if isinstance(v, str):
        n = parse_number(v)
        if n is None:
            if v.strip().lower() in ("true", "false"):
                return v.strip().lower() == "true"
            raise VbaError(13)
        return n
    return v


def _text_mode(interp):
    return False
