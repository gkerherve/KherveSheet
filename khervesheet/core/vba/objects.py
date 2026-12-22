"""Objects a macro can hold: the base class every object model builds on,
plus VBA's own Collection, Scripting.Dictionary and the Err object.

A subclass exposes a member ``Foo`` through Python methods named
``p_foo`` (a property: read with ``x.Foo`` or ``x.Foo(args)``),
``s_foo`` (assigning it: ``s_foo(value, *args)``) and ``m_foo`` (a
method).  Argument names match VBA's, lower case, so named arguments
(``Shift:=xlUp``) map onto keyword arguments.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .values import (EMPTY, MISSING, NOTHING, VbaArray, VbaError, to_long,
                     to_str, default_value)


def given(x, default=None):
    """An optional argument: *default* when the caller left it out."""
    return default if x is MISSING else x


class VbaObject:
    """Base of every object a macro can hold."""

    #: properties a recorded macro sets that change nothing here
    #: (ThemeColor, TintAndShade …): accepted silently, not an error.
    IGNORED_SETS: frozenset = frozenset()

    def type_name(self) -> str:
        return type(self).__name__.lstrip("_")

    # ── dispatch ─────────────────────────────────────────────────────
    def get_member(self, name, args=(), kwargs=None):
        kwargs = kwargs or {}
        fn = getattr(self, "p_" + name, None) or \
            getattr(self, "m_" + name, None)
        if fn is None:
            raise VbaError(438, f"Object doesn't support this property "
                                f"or method ({self.type_name()}.{name})")
        args = _strip_missing(args)
        if args and not kwargs and _takes_nothing(fn):
            # m.SubMatches(1): the arguments go to what it returns
            got = fn()
            if isinstance(got, VbaObject):
                return got.default_get(tuple(args))
            if isinstance(got, VbaArray):
                return got.get(list(args))
            raise VbaError(450)
        return fn(*args, **kwargs)

    def set_member(self, name, args, value):
        fn = getattr(self, "s_" + name, None)
        if fn is None:
            if name in self.IGNORED_SETS:
                return
            if args or getattr(self, "p_" + name, None) is None:
                # "Range(…).Font(…) = x" style: set the default member
                # of what the property returns
                if getattr(self, "p_" + name, None) is not None:
                    obj = self.get_member(name, args)
                    if isinstance(obj, VbaObject):
                        obj.default_set((), value)
                        return
                raise VbaError(438, f"Object doesn't support this "
                                    f"property or method "
                                    f"({self.type_name()}.{name})")
            raise VbaError(438, f"{self.type_name()}.{name} is read-only")
        fn(value, *_strip_missing(args))

    def has_member(self, name):
        return any(getattr(self, p + name, None) is not None
                   for p in ("p_", "m_", "s_"))

    def default_get(self, args=()):
        """``obj`` or ``obj(args)`` used as a value."""
        raise VbaError(438, f"{self.type_name()} has no default value")

    def default_set(self, args, value):
        raise VbaError(438, f"{self.type_name()} has no default property")

    def iterate(self):
        raise VbaError(438, f"For Each is not supported over "
                            f"{self.type_name()}")


def _takes_nothing(fn) -> bool:
    code = getattr(getattr(fn, "__func__", fn), "__code__", None)
    return code is not None and code.co_argcount <= 1 and \
        not code.co_flags & 0x04            # no *args


def _strip_missing(args):
    args = list(args)
    while args and args[-1] is MISSING:
        args.pop()
    return args


class Collection(VbaObject):
    """VBA's Collection: 1-based, optional string keys (case-insensitive)."""

    def __init__(self):
        self.items = []
        self.keys = {}          # lower key → item index

    def type_name(self):
        return "Collection"

    def _pos(self, index):
        index = default_value(index)
        if isinstance(index, str):
            k = index.lower()
            if k not in self.keys:
                raise VbaError(5)
            return self.keys[k]
        i = to_long(index)
        if not 1 <= i <= len(self.items):
            raise VbaError(9)
        return i - 1

    def m_add(self, item, key=MISSING, before=MISSING, after=MISSING):
        pos = len(self.items)
        if before is not MISSING:
            pos = self._pos(before)
        elif after is not MISSING:
            pos = self._pos(after) + 1
        if key is not MISSING:
            k = to_str(key).lower()
            if k in self.keys:
                raise VbaError(457, "This key is already associated with "
                                    "an element of this collection")
        self.items.insert(pos, item)
        for kk, ii in list(self.keys.items()):
            if ii >= pos:
                self.keys[kk] = ii + 1
        if key is not MISSING:
            self.keys[to_str(key).lower()] = pos

    def m_remove(self, index):
        pos = self._pos(index)
        del self.items[pos]
        for kk, ii in list(self.keys.items()):
            if ii == pos:
                del self.keys[kk]
            elif ii > pos:
                self.keys[kk] = ii - 1

    def p_count(self):
        return len(self.items)

    def m_item(self, index):
        return self.items[self._pos(index)]

    def default_get(self, args=()):
        if not args:
            raise VbaError(450)
        return self.m_item(args[0])

    def iterate(self):
        return list(self.items)

    def p__newenum(self):
        """``col.[_NewEnum]``: what a class's NewEnum hands to For Each."""
        return _Enumerator(self.iterate())


class _Enumerator(VbaObject):
    """An IEnumVARIANT: For Each walks it."""

    def __init__(self, items):
        self.items = items

    def type_name(self):
        return "Unknown"

    def iterate(self):
        return list(self.items)


def _key_value(key):
    return key if isinstance(key, VbaObject) else default_value(key)


class Dictionary(VbaObject):
    """Scripting.Dictionary."""

    def __init__(self):
        self.data = {}          # normalised key → (key, value)
        self.compare = 0

    def type_name(self):
        return "Dictionary"

    def _k(self, key):
        if isinstance(key, VbaObject):
            return ("o", id(key))       # an object is its own key
        key = default_value(key)
        if isinstance(key, bool):
            key = -1 if key else 0      # True is -1: it collides with -1
        elif isinstance(key, float) and key.is_integer():
            key = int(key)
        if isinstance(key, str) and self.compare == 1:
            return ("s", key.lower())
        if isinstance(key, str):
            return ("s", key)
        return ("v", key)

    def m_add(self, key, item):
        k = self._k(key)
        if k in self.data:
            raise VbaError(457, "This key is already associated with an "
                                "element of this collection")
        self.data[k] = (_key_value(key), item)

    def m_exists(self, key):
        return self._k(key) in self.data

    def m_remove(self, key):
        k = self._k(key)
        if k not in self.data:
            raise VbaError(32811, "Element not found")
        del self.data[k]

    def m_removeall(self):
        self.data.clear()

    def p_count(self):
        return len(self.data)

    def m_keys(self):
        return VbaArray.from_list([k for k, _v in self.data.values()])

    def m_items(self):
        return VbaArray.from_list([v for _k, v in self.data.values()])

    def p_item(self, key):
        k = self._k(key)
        if k not in self.data:
            self.data[k] = (_key_value(key), EMPTY)
        return self.data[k][1]

    def s_item(self, value, key):
        self.data[self._k(key)] = (_key_value(key), value)

    def p_comparemode(self):
        return self.compare

    def s_comparemode(self, value):
        if self.data:
            raise VbaError(5)        # only an empty Dictionary may change
        self.compare = to_long(value)

    def s_key(self, value, key):
        k = self._k(key)
        if k in self.data:
            item = self.data.pop(k)[1]
            self.data[self._k(value)] = (value, item)

    def default_get(self, args=()):
        if not args:
            raise VbaError(450)
        return self.p_item(args[0])

    def default_set(self, args, value):
        if not args:
            raise VbaError(450)
        self.s_item(value, args[0])

    def iterate(self):
        return [k for k, _v in self.data.values()]


class ErrObject(VbaObject):
    """The Err object: the last run-time error."""

    def __init__(self):
        self.clear()

    def type_name(self):
        return "ErrObject"

    def clear(self):
        self.number = 0
        self.description = ""
        self.source = ""

    def load(self, exc):
        self.number = exc.number
        self.description = exc.description
        self.source = exc.source

    def p_number(self):
        return self.number

    def s_number(self, v):
        self.number = to_long(v)

    def p_description(self):
        return self.description

    def s_description(self, v):
        self.description = to_str(v)

    def p_source(self):
        return self.source

    def s_source(self, v):
        self.source = to_str(v)

    def m_clear(self):
        self.clear()

    def m_raise(self, number, source=MISSING, description=MISSING,
                helpfile=MISSING, helpcontext=MISSING):
        n = to_long(number)
        desc = None if description is MISSING else to_str(description)
        src = "VBAProject" if source is MISSING else to_str(source)
        raise VbaError(n, desc, src)

    def p_helpfile(self):
        return ""

    def p_helpcontext(self):
        return 0

    def p_lastdllerror(self):
        return 0

    def default_get(self, args=()):
        return self.number


class DebugObject(VbaObject):
    def __init__(self, interp):
        self.interp = interp

    def m_print(self, *args):
        self.interp.debug_print(" ".join(to_str(a) for a in args))

    def m_assert(self, cond):
        return None


class ClassInstance(VbaObject):
    """An object made with ``New`` from a class module."""

    is_form = False             # a UserForm: see forms.py

    def __init__(self, interp, module):
        self.interp = interp
        self.module = module
        self.vars = {}
        self.types = {}
        self.listeners = []     # (owner, module, variable, its store)
        interp.init_module_vars(module, self.vars, self.types)
        self.terminated = False

    def type_name(self):
        return self.module.name

    def get_member(self, name, args=(), kwargs=None):
        mod = self.module
        prop = mod.props.get(name, {}).get("get")
        if prop is not None and not prop.private:
            return self.interp.call_proc(prop, list(args), kwargs or {},
                                         me=self)
        proc = mod.procs.get(name)
        if proc is not None and not proc.private:
            return self.interp.call_proc(proc, list(args), kwargs or {},
                                         me=self)
        if name in mod.public_names and name in self.vars:
            v = self.vars[name]
            if args:
                return self.interp.index_value(v, list(args))
            return v
        full = self._implemented(name)
        if full:
            proc = mod.props.get(full, {}).get("get") or mod.procs.get(full)
            if proc is not None:
                return self.interp.call_proc(proc, list(args), kwargs or {},
                                             me=self)
        raise VbaError(438, f"Object doesn't support this property or "
                            f"method ({mod.name}.{name})")

    def _implemented(self, name):
        """An interface's member, in the class as Interface_Member."""
        for iface in self.module.implements:
            full = f"{iface}_{name}"
            if full in self.module.procs or full in self.module.props:
                return full
        return None

    def set_member(self, name, args, value, is_set=False):
        mod = self.module
        full = None if name in mod.props or name in self.vars else \
            self._implemented(name)
        if full:
            name = full
        props = mod.props.get(name, {})
        prop = props.get("set") if is_set else props.get("let")
        prop = prop or props.get("let") or props.get("set")
        if prop is not None:
            self.interp.call_proc(prop, list(args) + [value], {}, me=self)
            return
        if name in mod.public_names and name in self.vars:
            if args:
                arr = self.vars[name]
                if isinstance(arr, VbaArray):
                    arr.set(list(args), value)
                    return
            self.vars[name] = self.interp.coerce_var(
                value, self.types.get(name, "variant"))
            if name in mod.withevents and hasattr(value, "listeners"):
                self.interp.listen(value, self, mod, name, self.vars)
            return
        raise VbaError(438, f"Object doesn't support this property or "
                            f"method ({mod.name}.{name})")

    def default_get(self, args=()):
        name = self.module.member_ids.get(0)
        if name is None:
            raise VbaError(438, f"{self.module.name} has no default value")
        return self.get_member(name, args)

    def default_set(self, args, value, is_set=False):
        name = self.module.member_ids.get(0)
        if name is None:
            raise VbaError(438, f"{self.module.name} has no default value")
        self.set_member(name, args, value, is_set)

    def iterate(self):
        name = self.module.member_ids.get(-4)
        if name is None:
            raise VbaError(438)
        enum = self.get_member(name)
        if isinstance(enum, VbaArray):
            return list(enum)
        if isinstance(enum, VbaObject):
            return enum.iterate()
        raise VbaError(438)

    def has_member(self, name):
        return (name in self.module.procs or name in self.module.props
                or name in self.module.public_names)


class ModuleRef(VbaObject):
    """``Module1.Foo``: a standard module named as an object."""

    def __init__(self, interp, module):
        self.interp = interp
        self.module = module

    def type_name(self):
        return self.module.name

    def get_member(self, name, args=(), kwargs=None):
        proc = self.module.procs.get(name)
        if proc is not None:
            return self.interp.call_proc(proc, list(args), kwargs or {})
        g = self.interp.module_vars[self.module.name.lower()]
        if name in g:
            v = g[name]
            return self.interp.index_value(v, list(args)) if args else v
        raise VbaError(438)

    def set_member(self, name, args, value):
        g = self.interp.module_vars[self.module.name.lower()]
        if args:
            g[name].set(list(args), value)
        else:
            g[name] = value


class LibraryRef(VbaObject):
    """VBA's own libraries as qualifiers: VBA.Mid$, Strings.Left,
    Math.Sqr, Interaction.MsgBox, VBA.vbCrLf …"""

    NAMES = ("vba", "strings", "math", "conversion", "datetime",
             "interaction", "information", "filesystem", "fileio",
             "financial", "constants", "keycodes", "vbastrings")

    def __init__(self, interp, name):
        self.interp, self.name = interp, name

    def type_name(self):
        return self.name

    def has_member(self, name):
        return name in self.interp.builtins or name in self.interp.constants

    def get_member(self, name, args=(), kwargs=None):
        b = self.interp.builtins.get(name)
        if b is not None:
            return b(*args, **(kwargs or {}))
        if name in self.interp.constants and not args:
            return self.interp.constants[name]
        if name == "err":
            return self.interp.err
        if name in self.NAMES and not args:     # VBA.Information.Err
            return LibraryRef(self.interp, name)
        raise VbaError(438, f"Object doesn't support this property or "
                            f"method (VBA.{name})")


__all__ = ["VbaObject", "LibraryRef", "Collection", "Dictionary", "ErrObject",
           "DebugObject", "ClassInstance", "ModuleRef", "given", "NOTHING"]
