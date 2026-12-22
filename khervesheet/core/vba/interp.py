"""The VBA interpreter: walks the syntax tree of the project's modules.

``Interpreter(modules, app=…)`` loads the modules (parsing them, running
their module-level declarations); ``run("Macro1")`` runs a Sub,
``call_function("MyUdf", args)`` a Function (a formula's user-defined
function).  The Excel object model (Application, Range…) is supplied by
*app* — see ``excel.py`` — so the language itself knows nothing of
spreadsheets.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Dict, List, Optional

from . import events, flow, forms
from .lexer import VbaSyntaxError
from .objects import (ClassInstance, Collection, DebugObject, Dictionary,
                      ErrObject, LibraryRef, ModuleRef,
                      VbaObject)
from .parser import Module, Proc, St, parse_module
from .values import (EMPTY, MISSING, NOTHING, NULL, VbaArray, VbaCvErr,
                     VbaError, VbaInt, VbaRecord, coerce, date_to_serial,
                     default_for, default_value, serial_to_date, to_bool,
                     to_double, to_long, to_number, to_str)
from .values import is_library_enum as _is_library_enum


# ── control flow signals (not trappable errors) ──────────────────────
class _Signal(BaseException):
    pass


class ExitSignal(_Signal):
    def __init__(self, what):
        self.what = what


class ReturnSignal(_Signal):
    """Return: back to the statement after the GoSub."""


class GotoSignal(_Signal):
    def __init__(self, label):
        self.label = label


class ResumeSignal(_Signal):
    def __init__(self, target):
        self.target = target


class EndSignal(_Signal):
    """``End``: stop the whole macro."""


class AbortSignal(_Signal):
    """The user broke into a running macro (Esc / Ctrl+Break)."""


_NOT_FOUND = object()


class Frame:
    __slots__ = ("proc", "module", "locals", "types", "mvars", "mtypes",
                 "me", "with_stack", "on_error", "err_label", "in_handler",
                 "resume_at", "statics", "consts", "doc", "gosub_depth")

    def __init__(self, proc, module, mvars, mtypes, me=None, doc=None):
        self.proc = proc
        self.module = module
        self.locals = {}
        self.types = {}
        self.mvars = mvars
        self.mtypes = mtypes
        self.me = me
        self.doc = doc
        self.with_stack = []
        self.on_error = None        # None | "next" | "goto"
        self.err_label = None
        self.in_handler = False
        self.resume_at = 0
        self.statics = ()
        self.consts = set()
        self.gosub_depth = 0


class Interpreter:
    """Runs one VBA project."""

    #: statements between two calls of ``abort_check``
    CHECK_EVERY = 2000
    MAX_DEPTH = 400

    def __init__(self, modules=(), app=None, host_print=None,
                 abort_check=None):
        self.app = app
        self.host_print = host_print
        self.abort_check = abort_check
        #: (name, args) → (found, value): Run("Name") reaching Python
        self.python_run = None
        self.modules: Dict[str, Module] = {}
        self.module_vars: Dict[str, dict] = {}
        self.module_types: Dict[str, dict] = {}
        self.public_vars: Dict[str, str] = {}
        self.consts: Dict[str, object] = {}
        self.statics: Dict[tuple, object] = {}
        self.err = ErrObject()
        self.debug = DebugObject(self)
        self.output: List[str] = []
        self.steps = 0
        self.depth = 0
        self.current_line = 0
        self.current_proc = ""
        from .builtins import make_builtins, CONSTANTS
        from .fileio import FileTable, builtins as file_builtins
        self.builtins = make_builtins(self)
        self.builtins.update(file_builtins(self))
        from .winapi import pointer_builtins
        self.builtins.update(pointer_builtins(self))
        self.files = FileTable()
        self.forms = forms.Forms(self)
        self.builtins.update(forms.builtins(self))
        from .excel_constants import CONSTANTS as EXCEL
        self.constants = {**EXCEL, **CONSTANTS}
        if app is not None and hasattr(app, "bind"):
            app.bind(self)
        self.predeclared = {}        # class module → its default instance
        self._labels = {}            # id(block) → (block, {label: index})
        self._print_pending = ""     # Debug.Print … ; not yet ended
        for m in modules:
            if m.kind == "form":
                self.forms.sources[m.name.lower()] = m
            self.add_module(m.name, m.code, m.kind,
                            getattr(m, "attributes", ()))
        self.init_all()

    # ── loading ──────────────────────────────────────────────────────
    def add_module(self, name, code, kind="standard", attributes=()):
        mod = parse_module(code, name, kind)
        mod.predeclared = kind == "class" and any(
            re.match(r"\s*Attribute\s+VB_PredeclaredId\s*=\s*True", a,
                     re.I) for a in attributes or ())
        self.modules[name.lower()] = mod
        return mod

    def default_instance(self, mod):
        """The instance a predeclared class's name stands for
        (``stdLambda.Create(…)``), made on first use."""
        key = mod.name.lower()
        inst = self.predeclared.get(key)
        if inst is None:
            inst = self.predeclared[key] = ClassInstance(self, mod)
            init = mod.procs.get("class_initialize")
            if init is not None:
                self.call_proc(init, [], {}, me=inst)
        return inst

    def init_all(self):
        self.enums = {}         # enum name → {member: value}
        self.own_consts = {}    # module → its own enum members
        for key, mod in self.modules.items():
            for ename, members in mod.enums.items():
                prev = -1
                for mname, (how, val) in members.items():
                    if how == "next":
                        v = prev + 1 if val is None else (
                            prev + 1 if prev >= val else val)
                    else:
                        v = to_long(self.eval(val, self._module_frame(mod)))
                    self.consts[mname] = v
                    self.enums.setdefault(ename, {})[mname] = v
                    self.own_consts.setdefault(key, {})[mname] = v
                    prev = v
        for key, mod in self.modules.items():
            if mod.is_class:
                continue
            g, t = {}, {}
            self.module_vars[key] = g
            self.module_types[key] = t
            self.init_module_vars(mod, g, t)
            for name in mod.public_names:
                self.public_vars.setdefault(name, key)

    def _module_frame(self, mod, mvars=None, mtypes=None, me=None):
        if mvars is None:
            mvars = self.module_vars.setdefault(mod.name.lower(), {})
            mtypes = self.module_types.setdefault(mod.name.lower(), {})
        return Frame(None, mod, mvars, mtypes, me=me,
                     doc=self._doc_object(mod))

    def init_module_vars(self, mod, g, t, me=None):
        frame = self._module_frame(mod, g, t, me)
        for st in mod.decls:
            if st.kind == "const":
                for name, expr in st.a[0]:
                    g[name.lower()] = self.eval(expr, frame)
                    frame.consts.add(name.lower())
                    if name.lower() in mod.public_names:
                        self.consts.setdefault(name.lower(),
                                               g[name.lower()])
            else:
                self._exec_dim(st, frame, target=g, types=t)

    def _doc_object(self, mod):
        if mod.kind != "document" or self.app is None:
            return None
        get = getattr(self.app, "document_object", None)
        return get(mod.name) if get else None

    # ── public API ───────────────────────────────────────────────────
    def macros(self):
        """Runnable macros as Excel's Macros dialog lists them: public
        Subs without arguments; document-module ones qualified."""
        out = []
        for mod in self.modules.values():
            if mod.is_class:
                continue
            for proc in mod.procs.values():
                if proc.kind != "sub" or proc.private:
                    continue
                if any(not p.optional and not p.paramarray
                       for p in proc.params):
                    continue
                out.append(proc.name if mod.kind == "standard"
                           else f"{mod.name}.{proc.name}")
        return out

    def functions(self):
        """Public Functions of standard modules (usable in formulas)."""
        return [p.name for m in self.modules.values()
                if m.kind == "standard"
                for p in m.procs.values()
                if p.kind == "function" and not p.private]

    def find_macro(self, name: str) -> Optional[Proc]:
        name = name.strip()
        if "!" in name:
            name = name.split("!", 1)[1]
        if "." in name:
            mname, pname = name.rsplit(".", 1)
            mod = self.modules.get(mname.lower())
            return mod.procs.get(pname.lower()) if mod else None
        for mod in self.modules.values():
            if mod.is_class:
                continue
            p = mod.procs.get(name.lower())
            if p is not None and mod.kind == "standard":
                return p
        for mod in self.modules.values():
            if not mod.is_class and name.lower() in mod.procs:
                return mod.procs[name.lower()]
        return None

    def run(self, name: str, *args):
        """Run a macro; returns its value (a Function's)."""
        proc = self.find_macro(name)
        if proc is None and self.python_run is not None:
            found, value = self.python_run(name, args)
            if found:
                return value
        if proc is None:
            raise VbaError(1004, f"Cannot run the macro '{name}'. The "
                                 f"macro may not be available in this "
                                 f"workbook.")
        self.steps = 0
        try:
            mod = self.modules[proc.module.lower()]
            me = self.forms.default(mod) if mod.kind == "form" else None
            return self.call_proc(proc, list(args), {}, me=me)
        except EndSignal:
            self.forms.end()
            return None
        finally:
            self.files.close()       # files a macro left open
            if self._print_pending:
                self.debug_print(self._print_pending.rstrip(" "))
                self._print_pending = ""

    def call_function(self, name: str, args):
        proc = self.find_macro(name)
        if proc is None or proc.kind != "function":
            raise VbaError(35)
        try:
            return self.call_proc(proc, list(args), {})
        except EndSignal:
            return EMPTY

    def debug_print(self, text):
        self.output.append(text)
        if self.host_print is not None:
            self.host_print(text)

    # ── procedures ───────────────────────────────────────────────────
    def call_proc(self, proc: Proc, args, kwargs, me=None, setters=None):
        mod = self.modules[proc.module.lower()]
        if me is not None:
            mvars, mtypes = me.vars, me.types
        else:
            mvars = self.module_vars.setdefault(mod.name.lower(), {})
            mtypes = self.module_types.setdefault(mod.name.lower(), {})
        frame = Frame(proc, mod, mvars, mtypes, me=me,
                      doc=self._doc_object(mod))
        self._bind_params(proc, frame, args, kwargs)
        bound = {k: frame.locals.get(k) for k, _ in setters or ()}
        rname = proc.name.lower()
        if proc.kind in ("function", "get"):
            frame.locals[rname] = self._new_value(proc.rtype, None, False)
            frame.types[rname] = proc.rtype
        self.depth += 1
        if self.depth > self.MAX_DEPTH:
            self.depth -= 1
            raise VbaError(28)
        saved = (self.current_proc, self.current_line)
        self.current_proc = proc.name
        try:
            if proc.lib:
                from .winapi import call_declared
                value = call_declared(self, proc, frame)
                if proc.kind == "function":
                    frame.locals[rname] = self.coerce_var(value, proc.rtype)
            else:
                self._run_body(proc.body, frame)
        except ExitSignal as sig:
            if sig.what not in ("sub", "function", "property"):
                raise VbaError(1004, f"Exit {sig.what.title()} not within "
                                     f"For/Do")
        finally:
            self.depth -= 1
            self.current_proc, self.current_line = saved
            for key in frame.statics:
                self.statics[(proc.module, rname, key)] = frame.locals.get(
                    key)
        if setters:
            for pname, setter in setters:
                v = frame.locals.get(pname)
                # a Type passed ByRef was changed in place: the caller
                # already has it (writing back a copy would orphan any
                # With block holding the original)
                if isinstance(v, VbaRecord) and v is bound.get(pname):
                    continue
                setter(v)
        if proc.kind in ("function", "get"):
            return frame.locals.get(rname)
        return None

    def _bind_params(self, proc, frame, args, kwargs):
        params = proc.params
        pos = list(args)
        for i, p in enumerate(params):
            key = p.name.lower()
            if p.paramarray:
                rest = [a for a in pos[i:] if a is not MISSING]
                frame.locals[key] = VbaArray.from_list(rest, 0)
                pos = pos[:i]
                break
            if i < len(pos) and pos[i] is not MISSING:
                v = pos[i]
            elif key in kwargs:
                v = kwargs.pop(key)
            elif p.optional:
                if p.default is not None:
                    v = self.eval(p.default, frame)
                elif p.type == "variant":
                    v = MISSING
                else:
                    v = default_for(self._base(p.type))
            elif i < len(pos) and p.type == "variant" and not p.is_array:
                v = MISSING     # a Missing Optional passed on: allowed
            else:
                raise VbaError(449)
            if p.type not in ("variant", "object") and not p.is_array \
                    and self._is_value_type(p.type):
                v = coerce(v, self._base(p.type))
            elif p.type == "variant" and not p.byref and \
                    isinstance(v, VbaArray):
                v = v.copy()
            frame.locals[key] = v
            frame.types[key] = p.type if not p.is_array else "variant"
        if kwargs:
            raise VbaError(448, "Named argument not found: " +
                           ", ".join(kwargs))
        if len(pos) > len(params) and not (params and
                                            params[-1].paramarray):
            raise VbaError(450)

    def _is_value_type(self, t):
        return t in ("integer", "long", "longlong", "longptr", "byte",
                     "single", "double", "currency", "decimal", "string",
                     "boolean", "date") or t in self.enums or \
            _is_library_enum(t)

    def _fill_for(self, typ):
        """What a fresh element of an array of *typ* holds."""
        if self._is_value_type(typ) or typ == "variant":
            return default_for(self._base(typ))
        return NOTHING

    def _base(self, t):
        """An Enum's name stands for Long."""
        return "long" if t in self.enums or _is_library_enum(t) else t

    def _run_body(self, body, frame):
        """A procedure body: here GoTo, On Error GoTo and Resume land."""
        labels = {st.a[0]: i for i, st in enumerate(body)
                  if st.kind == "label"}
        i = 0
        while i < len(body):
            st = body[i]
            try:
                self.exec_stmt(st, frame)
                i += 1
            except GotoSignal as g:
                if g.label not in labels:
                    raise VbaError(1004, f"Label not defined: {g.label}")
                i = labels[g.label]
            except ResumeSignal as r:
                if not frame.in_handler:
                    raise VbaError(20)
                frame.in_handler = False
                self.err.clear()
                if r.target is None:
                    i = frame.resume_at
                elif r.target == "next":
                    i = frame.resume_at + 1
                else:
                    if r.target not in labels:
                        raise VbaError(1004, f"Label not defined: "
                                             f"{r.target}")
                    i = labels[r.target]
            except VbaError as e:
                if frame.on_error == "goto" and not frame.in_handler:
                    self._fill_err(e, st)
                    frame.in_handler = True
                    frame.resume_at = i
                    if frame.err_label not in labels:
                        raise VbaError(1004, f"Label not defined: "
                                             f"{frame.err_label}")
                    i = labels[frame.err_label]
                    continue
                if frame.on_error == "next" and not frame.in_handler:
                    self._fill_err(e, st)
                    i += 1
                    continue
                if not e.line:
                    e.line = st.line
                    e.proc = frame.proc.name if frame.proc else ""
                raise

    def _fill_err(self, e, st):
        self.err.load(e)

    def _block_labels(self, body):
        got = self._labels.get(id(body))
        if got is None or got[0] is not body:
            got = (body, {st.a[0]: i for i, st in enumerate(body)
                          if st.kind == "label"})
            self._labels[id(body)] = got
        return got[1]

    def exec_block(self, body, frame):
        labels = self._block_labels(body)
        if labels:
            return self._exec_labelled(body, labels, frame)
        for st in body:
            try:
                self.exec_stmt(st, frame)
            except VbaError as e:
                if frame.on_error == "next" and not frame.in_handler:
                    self._fill_err(e, st)
                    continue
                if not e.line:
                    e.line = st.line
                    e.proc = frame.proc.name if frame.proc else ""
                raise

    def _exec_labelled(self, body, labels, frame):
        flow.exec_labelled(self, body, labels, frame)

    def st_ongoto(self, st, frame):
        flow.on_goto(self, st, frame)

    # ── statements ───────────────────────────────────────────────────
    def exec_stmt(self, st: St, frame: Frame):
        self.steps += 1
        self.current_line = st.line
        if self.abort_check is not None and \
                self.steps % self.CHECK_EVERY == 0 and self.abort_check():
            raise AbortSignal()
        try:
            getattr(self, "st_" + st.kind)(st, frame)
        except (VbaError, _Signal):
            raise
        except RecursionError:
            raise VbaError(28)
        except ZeroDivisionError:
            raise VbaError(11)
        except OverflowError:
            raise VbaError(6)
        except (IndexError, KeyError):
            raise VbaError(9)
        except (TypeError, ValueError, AttributeError) as exc:
            raise VbaError(13, f"Type mismatch ({exc})")

    def st_label(self, st, frame):
        pass

    def st_file(self, st, frame):
        from .fileio import execute
        execute(self, st, frame)

    def st_unsupported(self, st, frame):
        raise VbaError(1004, f"'{st.a[0]}' is not supported in kSheet "
                             f"macros")

    def st_assign(self, st, frame):
        target, expr, is_set = st.a
        value = self.eval(expr, frame)
        if is_set:
            if value is not NOTHING and not isinstance(value, VbaObject):
                raise VbaError(424)
        self.assign(target, value, frame, is_set)

    def st_call(self, st, frame):
        target, args = st.a
        self.eval_call(target, args, frame, statement=True)

    def st_print(self, st, frame):
        out = [self._print_pending] if self._print_pending else []
        self._print_pending = ""
        items = st.a[0]
        for kind, x in items:
            if kind == "sep":
                if x == ",":
                    out.append("\t")
                continue
            v = self.eval(x, frame)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                s = to_str(v)
                out.append((" " + s if v >= 0 else s) + " ")
            else:
                out.append(to_str(v) if v is not NULL else "Null")
        if items and items[-1][0] == "sep":
            # Debug.Print a; — the next Print carries on this line
            self._print_pending = "".join(out)
            return
        self.debug_print("".join(out).rstrip(" ") if out else "")

    def st_dim(self, st, frame):
        self._exec_dim(st, frame)

    def _exec_dim(self, st, frame, target=None, types=None):
        items, scope = st.a
        target = frame.locals if target is None else target
        types = frame.types if types is None else types
        for name, dims, typ, new in items:
            key = name.lower()
            if scope == "static" and frame.proc is not None:
                skey = (frame.proc.module, frame.proc.name.lower(), key)
                types[key] = typ
                frame.statics = tuple(frame.statics) + (key,)
                if skey in self.statics:
                    target[key] = self.statics[skey]
                    continue
            types[key] = typ if dims is None else "variant"
            target[key] = self._new_value(typ, dims, new, frame)

    def _new_value(self, typ, dims, new, frame=None, mod=None):
        mod = mod if mod is not None else (frame.module if frame else None)
        if dims is not None:
            if not dims:
                a = VbaArray([], elem_type=typ)
                a.data = []
                a.auto_new = new
                return a
            if frame is None and mod is not None:   # an array in a Type
                frame = self._type_frame(mod)
            base = frame.module.option_base if frame else 0
            bounds = [(to_long(self.eval(lo, frame)) if lo is not None
                       else base, to_long(self.eval(hi, frame)))
                      for lo, hi in dims]
            rec = self._find_type(typ, mod)
            if rec is not None:
                return VbaArray(bounds,
                                lambda: self._new_record(typ, rec, mod), typ)
            if new:
                a = VbaArray(bounds, lambda: self._new_element(typ), typ)
                a.auto_new = True
                return a
            return VbaArray(bounds, default_for(self._base(typ)) if
                            self._is_value_type(typ) or typ == "variant"
                            else NOTHING, typ)
        rec = self._find_type(typ, mod)
        if rec is not None:
            return self._new_record(typ, rec, mod)
        if new:
            return self.new_object(typ)
        if self._is_value_type(typ) or typ == "variant":
            return default_for(self._base(typ))
        return NOTHING

    def _new_element(self, typ):
        """An element of ``Dim b(1 To 9) As New Button``."""
        try:
            return self.new_object(typ)
        except VbaError:
            return NOTHING

    def _type_frame(self, mod):
        """Where a Type's array bounds are read: the module's constants
        (a class keeps them in each object, so they are set here)."""
        frame = self._module_frame(mod)
        if mod.is_class and not frame.mvars:
            for st in mod.decls:
                if st.kind == "const":
                    for name, expr in st.a[0]:
                        frame.mvars[name.lower()] = self.eval(expr, frame)
        return frame

    def _find_type(self, typ, mod=None):
        """A Type's fields; the module's own (Private) Type comes first,
        as each class may declare its own TThis."""
        if mod is not None and typ in mod.types:
            return mod.types[typ]
        for m in self.modules.values():
            if typ in m.types:
                return m.types[typ]
        return None

    def _new_record(self, typ, fields, mod=None):
        vals = {}
        for fname, fdims, ftyp, fnew in fields:
            vals[fname] = self._new_value(ftyp, fdims, fnew, None, mod)
        return VbaRecord(typ, vals, fields)

    def new_object(self, typ):
        typ = typ.lower()
        if typ == "collection":
            return Collection()
        if typ in ("dictionary", "scripting.dictionary"):
            return Dictionary()
        if typ in ("regexp", "vbscript_regexp_55.regexp") and \
                typ not in self.modules:
            from .regexp import RegExp
            return RegExp()
        mod = self.modules.get(typ)
        if mod is not None and mod.kind == "form":
            return self.forms.make(mod)
        if mod is not None and mod.kind == "class":
            inst = ClassInstance(self, mod)
            init = mod.procs.get("class_initialize")
            if init is not None:
                self.call_proc(init, [], {}, me=inst)
            return inst
        if self.app is not None and hasattr(self.app, "new_object"):
            obj = self.app.new_object(typ)
            if obj is not None:
                return obj
        raise VbaError(429, f"ActiveX component can't create object "
                            f"({typ})")

    def st_const(self, st, frame):
        for name, expr in st.a[0]:
            frame.locals[name.lower()] = self.eval(expr, frame)
            frame.consts.add(name.lower())

    def st_redim(self, st, frame):
        preserve, items = st.a
        for target, dims in items:
            bounds = [(to_long(self.eval(lo, frame)) if lo is not None
                       else frame.module.option_base,
                       to_long(self.eval(hi, frame))) for lo, hi in dims]
            if target[0] == "name":
                cur = self.eval_name(target[1], frame, missing_ok=True)
            else:
                cur = self.eval(target, frame)
            if isinstance(cur, VbaArray):
                typ = cur.elem_type
                rec = self._find_type(typ, frame.module)
                if rec:
                    fill = (lambda: self._new_record(typ, rec,
                                                     frame.module))
                elif cur.auto_new:
                    fill = (lambda: self._new_element(typ))
                else:
                    fill = self._fill_for(typ)
                if not cur.bounds:
                    preserve_ = False
                else:
                    preserve_ = preserve
                cur.redim(bounds, preserve_, fill)
            else:
                self.assign(target, VbaArray(bounds), frame, False)

    def st_erase(self, st, frame):
        for target in st.a[0]:
            name = target[1] if target[0] == "name" else None
            cur = self.eval_name(name, frame) if name else \
                self.eval(target, frame)
            if isinstance(cur, VbaArray):
                typ = cur.elem_type
                if cur.fixed or len(cur.bounds) and name and \
                        frame.types.get(name):
                    cur.data = [self._fill_for(typ)] * len(cur.data)
                else:
                    cur.bounds, cur.data = [], []

    def st_if(self, st, frame):
        arms, other = st.a
        for cond, body in arms:
            if to_bool(self.eval(cond, frame)):
                self.exec_block(body, frame)
                return
        self.exec_block(other, frame)

    def st_for(self, st, frame):
        var, start, end, step, body = st.a
        v = to_number(self.eval(start, frame))
        stop = to_number(self.eval(end, frame))
        inc = to_number(self.eval(step, frame)) if step is not None else 1
        self.assign(var, v, frame, False)
        while True:
            cur = to_number(self.eval(var, frame))
            if (inc >= 0 and cur > stop) or (inc < 0 and cur < stop):
                return
            try:
                self.exec_block(body, frame)
            except ExitSignal as sig:
                if sig.what == "for":
                    return
                raise
            self.assign(var, to_number(self.eval(var, frame)) + inc, frame,
                        False)

    def st_foreach(self, st, frame):
        var, coll, body = st.a
        c = self.eval(coll, frame)
        if isinstance(c, VbaArray):
            items = list(c)
        elif isinstance(c, VbaObject):
            items = c.iterate()
        elif c is EMPTY or c is None:
            raise VbaError(424 if c is None else 92)
        else:
            raise VbaError(13)
        for item in items:
            # the loop variable takes each element as it is: an object it
            # held before is replaced, not given a default value
            self.assign(var, item, frame, True)
            try:
                self.exec_block(body, frame)
            except ExitSignal as sig:
                if sig.what == "for":
                    return
                raise

    def st_do(self, st, frame):
        pre, post, body = st.a
        while True:
            if pre is not None:
                c = to_bool(self.eval(pre[1], frame))
                if (pre[0] == "while") != c:
                    return
            try:
                self.exec_block(body, frame)
            except ExitSignal as sig:
                if sig.what in ("do", "while"):
                    return
                raise
            if post is not None:
                c = to_bool(self.eval(post[1], frame))
                if (post[0] == "while") != c:
                    return

    def st_select(self, st, frame):
        subject, arms, other = st.a
        v = self.eval(subject, frame)
        for conds, body in arms:
            for cond in conds:
                if cond[0] == "eq":
                    hit = self.compare("=", v, self.eval(cond[1], frame),
                                       frame)
                elif cond[0] == "is":
                    hit = self.compare(cond[1], v, self.eval(cond[2],
                                                             frame), frame)
                else:
                    hit = (self.compare(">=", v, self.eval(cond[1], frame),
                                        frame) and
                           self.compare("<=", v, self.eval(cond[2], frame),
                                        frame))
                if hit:
                    self.exec_block(body, frame)
                    return
        self.exec_block(other, frame)

    def st_with(self, st, frame):
        obj = self.eval(st.a[0], frame)
        frame.with_stack.append(obj)
        try:
            self.exec_block(st.a[1], frame)
        finally:
            frame.with_stack.pop()

    def st_exit(self, st, frame):
        raise ExitSignal(st.a[0])

    def st_end(self, st, frame):
        raise EndSignal()

    def st_goto(self, st, frame):
        raise GotoSignal(st.a[0])

    # ── class events (events.py) ──────────────────────────────────────
    listen = staticmethod(events.listen)

    def st_raiseevent(self, st, frame):
        events.raise_event(self, st, frame)

    def st_gosub(self, st, frame):
        flow.gosub(self, st, frame)

    def st_return(self, st, frame):
        if not frame.gosub_depth:
            raise VbaError(3)
        raise ReturnSignal()

    def st_onerror(self, st, frame):
        mode, label = st.a
        if mode == "off":
            frame.on_error = None
            self.err.clear()
        else:
            frame.on_error = mode
            frame.err_label = label
            self.err.clear()
            frame.in_handler = False if mode == "next" else frame.in_handler

    def st_resume(self, st, frame):
        raise ResumeSignal(st.a[0])

    def st_midassign(self, st, frame):
        args, expr = st.a
        target = args[0][1]
        s = to_str(self.eval(target, frame))
        start = to_long(self.eval(args[1][1], frame))
        text = to_str(self.eval(expr, frame))
        n = len(text) if len(args) < 3 else min(
            len(text), to_long(self.eval(args[2][1], frame)))
        n = min(n, len(s) - start + 1)
        s = s[:start - 1] + text[:n] + s[start - 1 + n:]
        self.assign(target, s, frame, False)

    # ── assignment ───────────────────────────────────────────────────
    def coerce_var(self, value, typ):
        if typ == "variant":
            if isinstance(value, VbaRecord):
                return value.copy()
            return value
        if self._is_value_type(typ):
            return coerce(value, self._base(typ))
        rec = self._find_type(typ)
        if rec is not None and isinstance(value, VbaRecord):
            return value.copy()
        return value

    def assign(self, target, value, frame, is_set):
        kind = target[0]
        if kind == "name":
            name = target[1]
            store, types = self._storage(name, frame)
            if store is None:
                if self._in_form(name, frame):      # Caption = "…"
                    frame.me.set_member(name, (), value)
                    return
                prop = self._find_setter(name, frame, is_set)
                if prop is not None:      # "Total = 5" calls Property Let
                    me = frame.me if prop.module.lower() == \
                        frame.module.name.lower() else None
                    self.call_proc(prop, [value], {}, me=me)
                    return
                if name in ("activecell", "selection") and not is_set \
                        and self.app is not None:       # ActiveCell = 5
                    self.app.get_member(name).default_set((), value)
                    return
                if frame.module.explicit:
                    raise VbaError(1004, f"Variable not defined: {name}")
                store, types = frame.locals, frame.types
            if name in frame.consts:
                raise VbaError(1004, "Assignment to constant not permitted")
            typ = types.get(name, "variant")
            cur = store.get(name, EMPTY)
            if not is_set and isinstance(cur, VbaObject) and \
                    typ != "variant" and \
                    not isinstance(value, VbaObject) and value is not NOTHING:
                # "Dim r As Range: r = 5" sets r's default member; a
                # Variant that held an object simply takes the new value
                cur.default_set((), value)
                return
            if not is_set and isinstance(value, VbaObject) and \
                    typ != "object" and self._is_value_type(typ):
                value = default_value(value)
            elif not is_set and isinstance(value, VbaObject) and \
                    typ == "variant":
                value = default_value(value)
            if isinstance(value, VbaArray) and isinstance(cur, VbaArray) \
                    and not is_set:
                value = value.copy()
            store[name] = self.coerce_var(value, typ)
            if name in frame.module.withevents and \
                    hasattr(value, "listeners"):
                self.listen(value, frame.me, frame.module, name, store)
            return
        if kind == "member":
            obj = self._member_owner(target[1], frame)
            self._set_member(obj, target[2], [], value, frame, is_set)
            return
        if kind == "call":
            head, args = target[1], target[2]
            if head[0] == "name":
                store, _types = self._storage(head[1], frame)
                if store is not None:
                    cur = store[head[1]]
                    if isinstance(cur, VbaArray):
                        idx = [self.eval(a[1], frame) for a in args]
                        cur.set(idx, self._elem_value(cur, value, is_set))
                        return
                    if isinstance(cur, VbaObject):
                        pos, kw = self.eval_args(args, frame)
                        self._default_set(cur, pos, value, is_set)
                        return
            if head[0] == "member":
                obj = self._member_owner(head[1], frame)
                pos, kw = self.eval_args(args, frame)
                if isinstance(obj, VbaRecord):
                    arr = obj.fields[head[2]]
                    if isinstance(arr, VbaObject):   # This.Cache(key) = v
                        self._default_set(arr, pos, value, is_set)
                        return
                    arr.set(pos, self._elem_value(arr, value, is_set))
                    return
                if isinstance(obj, VbaObject):
                    member = head[2]
                    # a parameterised property: s_item(value, key)
                    if getattr(obj, "s_" + member, None) is not None or \
                            isinstance(obj, (ClassInstance, ModuleRef)):
                        if isinstance(obj, ClassInstance):
                            obj.set_member(member, pos, value, is_set)
                        else:
                            obj.set_member(member, pos, value)
                        return
                    got = obj.get_member(member, pos, kw)
                    if isinstance(got, VbaArray):
                        raise VbaError(1004, "Cannot assign to an array "
                                             "returned by a property")
                    if isinstance(got, VbaObject):
                        got.default_set((), value)
                        return
                    raise VbaError(424)
            obj = self.eval(target, frame, want_object=True)
            if isinstance(obj, VbaObject):
                obj.default_set((), value)
                return
            raise VbaError(424)
        if kind == "withobj":
            raise VbaError(424)
        raise VbaError(1004, "Invalid assignment target")

    @staticmethod
    def _default_set(obj, pos, value, is_set):
        """obj(args) = value through the default member; Set reaches a
        class's Property Set."""
        if is_set and isinstance(obj, ClassInstance):
            obj.default_set(pos, value, True)
        else:
            obj.default_set(pos, value)

    def _elem_value(self, arr, value, is_set):
        if not is_set and isinstance(value, VbaObject):
            value = default_value(value)
        t = arr.elem_type
        if t and t != "variant":
            return self.coerce_var(value, t)
        return value

    def _set_member(self, obj, name, args, value, frame, is_set):
        if isinstance(obj, VbaRecord):
            if name not in obj.fields:
                raise VbaError(438)
            cur = obj.fields[name]
            typ = None
            spec = obj.spec or self._find_type(obj.type_name, frame.module)
            for f in spec or ():
                if f[0] == name:
                    typ = f[2]
            obj.fields[name] = self.coerce_var(
                default_value(value) if not is_set else value,
                typ or "variant") if not isinstance(cur, VbaArray) else value
            return
        if isinstance(obj, ClassInstance):
            obj.set_member(name, args, value, is_set)
            return
        if not isinstance(obj, VbaObject):
            if obj is None:
                raise VbaError(91)
            raise VbaError(424)
        obj.set_member(name, args, value)

    def _find_setter(self, name, frame, is_set):
        """The Property Let / Set an unqualified assignment calls: one of
        this module's (private ones too) or a standard module's."""
        def pick(props):
            p = props.get("set") if is_set else props.get("let")
            return p or props.get("let") or props.get("set")
        props = frame.module.props.get(name)
        if props:
            return pick(props)
        for m in self.modules.values():
            if m.kind == "standard" and name in m.props:
                p = pick(m.props[name])
                if p is not None and not p.private:
                    return p
        return None

    def _storage(self, name, frame):
        """(dict, types) holding variable *name*, or (None, None)."""
        if name in frame.locals:
            return frame.locals, frame.types
        if frame.proc is not None and name == frame.proc.name.lower():
            return frame.locals, frame.types
        if name in frame.mvars:
            return frame.mvars, frame.mtypes
        if self._in_form(name, frame):
            return None, None
        mod = self.public_vars.get(name)
        if mod is not None:
            return self.module_vars[mod], self.module_types[mod]
        return None, None

    @staticmethod
    def _in_form(name, frame):
        """In a form's code: does *name* mean a control, or a member of
        the form?  (They come before the project's public names.)"""
        me = frame.me
        return me is not None and me.is_form and \
            name not in frame.module.procs and \
            name not in frame.module.props and me.own_member(name)

    def _member_owner(self, expr, frame):
        if expr is None:
            if not frame.with_stack:
                raise VbaError(1004, "Invalid or unqualified reference")
            return frame.with_stack[-1]
        if expr[0] == "name":
            # "Specs.Specs": before the dot a module's name wins over a
            # procedure of the same name (variables still come first)
            mod = self.modules.get(expr[1])
            if mod is not None and mod.kind == "standard" and \
                    self.eval_name(expr[1], frame, True) is _NOT_FOUND:
                return ModuleRef(self, mod)
        return self.eval(expr, frame, want_object=True)

    # ── expressions ──────────────────────────────────────────────────
    def eval(self, e, frame, want_object=False):
        kind = e[0]
        if kind == "lit":
            return e[1]
        if kind == "name":
            return self.eval_name(e[1], frame)
        if kind == "bin":
            return self.binary(e[1], e[2], e[3], frame)
        if kind == "call":
            return self.eval_call(e[1], e[2], frame)
        if kind == "member":
            owner = e[1]
            if owner is not None and owner[0] == "name" and \
                    owner[1] in self.enums and \
                    e[2] in self.enums[owner[1]] and \
                    self._storage(owner[1], frame)[0] is None:
                return self.enums[owner[1]][e[2]]     # ExpectResult.Pass
            obj = self._member_owner(owner, frame)
            return self.get_member(obj, e[2], [], {}, frame, owner)
        if kind == "paren":
            return self.eval(e[1], frame)
        if kind == "un":
            v = self.eval(e[2], frame)
            if e[1] == "-":
                v = default_value(v)
                if v is NULL:
                    return NULL
                if isinstance(v, _dt.datetime):
                    return serial_to_date(-date_to_serial(v))
                n = to_number(v)
                if isinstance(n, VbaInt) and n != -32768:
                    return VbaInt(-n)
                return -n
            v = default_value(v)
            if isinstance(v, bool):
                return not v
            if v is NULL:
                return NULL
            return ~to_long(v)
        if kind == "const":
            w = e[1]
            if w == "nothing":
                return NOTHING
            if w == "empty":
                return EMPTY
            if w == "null":
                return NULL
            if frame.me is not None:
                return frame.me
            if frame.doc is not None:
                return frame.doc
            raise VbaError(1004, "Invalid use of Me keyword")
        if kind == "bracket":
            if self.app is None:
                raise VbaError(1004)
            return self.app.get_member("evaluate", [e[1]], {})
        if kind == "new":
            return self.new_object(e[1])
        if kind == "typeof":
            v = self.eval(e[1], frame)
            if not isinstance(v, VbaObject):
                return False
            names = {v.type_name().lower()}
            names.update(getattr(v, "interfaces", ()))
            if isinstance(v, ClassInstance):
                names.update(v.module.implements)
            if e[2] == "object":
                return True
            return e[2] in names
        if kind == "withobj":
            return self._member_owner(None, frame)
        raise VbaError(1004, f"cannot evaluate {kind}")

    def eval_args(self, args, frame, byref_names=None):
        pos, kw = [], {}
        for name, expr in args:
            v = MISSING if expr is None else self.eval(expr, frame)
            if name is None:
                pos.append(v)
            else:
                kw[name] = v
        return pos, kw

    def eval_name(self, name, frame, missing_ok=False):
        if name in frame.locals:
            return frame.locals[name]
        if name in frame.mvars:
            return frame.mvars[name]
        if self._in_form(name, frame):
            return frame.me.get_member(name)
        mod = self.public_vars.get(name)
        if mod is not None:
            return self.module_vars[mod][name]
        own = self.own_consts.get(frame.module.name.lower())
        if own and name in own:      # this module's enum wins a clash
            return own[name]
        if name in self.consts:
            return self.consts[name]
        if missing_ok:
            return _NOT_FOUND
        return self._call_named(name, [], {}, frame, statement=False,
                                as_value=True)

    def _call_named(self, name, pos, kw, frame, statement, as_value=False,
                    raw_args=None):
        if self._in_form(name, frame) and not (
                pos and name in self.builtins):     # Left("abc", 1)
            return frame.me.get_member(name, pos, kw)
        proc = self._find_proc(name, frame)
        if proc is not None:
            me = frame.me if proc.module.lower() == \
                frame.module.name.lower() else None
            setters = self._byref_setters(proc, raw_args, frame) \
                if raw_args else None
            return self.call_proc(proc, pos, kw, me=me, setters=setters)
        b = self.builtins.get(name)
        if b is not None:
            return b(*pos, **kw)
        if name in self.constants:
            if pos:
                raise VbaError(13)
            return self.constants[name]
        if name == "err":
            return self.err if not pos else self.err.default_get(pos)
        if name == "debug":
            return self.debug
        mod = self.modules.get(name)
        if mod is None and name in LibraryRef.NAMES and not pos:
            return LibraryRef(self, name)
        if mod is not None:
            if mod.kind == "form":
                form = self.forms.default(mod)
                return form.default_get(pos) if pos else form
            if mod.kind == "class":
                if mod.predeclared:
                    return self.default_instance(mod)
                raise VbaError(424)
            if mod.kind == "document":
                obj = self._doc_object(mod)
                if obj is not None:
                    return obj
            return ModuleRef(self, mod)
        if frame.doc is not None and frame.doc.has_member(name):
            return frame.doc.get_member(name, pos, kw)
        if self.app is not None and self.app.has_member(name):
            return self.app.get_member(name, pos, kw)
        if self.app is not None and hasattr(self.app, "document_object"):
            obj = self.app.document_object(name)     # Sheet1.Range(…)
            if obj is not None:
                return obj.default_get(pos) if pos else obj
        if as_value and not frame.module.explicit and not pos:
            return EMPTY
        if pos and (name in frame.locals or name in frame.mvars):
            raise VbaError(13)              # x(1) where x is no array
        if as_value and not pos:
            raise VbaError(1004, f"Variable not defined: {name}")
        raise VbaError(35, f"Sub or Function not defined: {name}")

    def _find_proc(self, name, frame):
        mod = frame.module
        p = mod.procs.get(name)
        if p is not None:
            return p
        if mod.is_class and name in mod.props and frame.me is not None:
            return mod.props[name].get("get")
        for m in self.modules.values():
            if m.kind == "standard":
                p = m.procs.get(name)
                if p is not None and not p.private:
                    return p
        return None

    def _byref_setters(self, proc, raw_args, frame):
        setters = []
        for i, (aname, expr) in enumerate(raw_args):
            if aname is not None or expr is None or i >= len(proc.params):
                continue
            p = proc.params[i]
            if not p.byref or p.paramarray:
                continue
            if expr[0] == "name":
                store, _t = self._storage(expr[1], frame)
                if store is None:
                    continue
                setters.append((p.name.lower(),
                                lambda v, e=expr: self.assign(e, v, frame,
                                                              isinstance(
                                                                  v,
                                                                  VbaObject))))
            elif expr[0] == "call" and expr[1][0] == "name":
                store, _t = self._storage(expr[1][1], frame)
                if store is not None and isinstance(store.get(expr[1][1]),
                                                    VbaArray):
                    # the element takes back what the callee left in the
                    # parameter, an object as the object itself
                    setters.append((p.name.lower(),
                                    lambda v, e=expr: self.assign(
                                        e, v, frame,
                                        isinstance(v, VbaObject))))
            elif expr[0] == "member":
                # a field of a user-defined Type is passed by reference
                # (an object's property is not: VBA passes a copy)
                rec = self._record_owner(expr[1], frame)
                if rec is not None and expr[2] in rec.fields:
                    def put(v, r=rec, f=expr[2]):
                        r.fields[f] = v
                    setters.append((p.name.lower(), put))
            elif expr[0] == "call" and expr[1][0] == "member":
                rec = self._record_owner(expr[1][1], frame)
                arr = rec.fields.get(expr[1][2]) if rec is not None \
                    else None
                if isinstance(arr, VbaArray):        # This.items(i)
                    idx = [self.eval(a[1], frame) for a in expr[2]]

                    def put(v, a=arr, i=idx):
                        a.set(i, v)
                    setters.append((p.name.lower(), put))
        return setters

    def _record_owner(self, owner, frame):
        """The VbaRecord *owner* names (``This``, ``.x`` in a With on a
        record, ``arr(i)``), or None — evaluated without side effects
        beyond reading."""
        try:
            obj = self._member_owner(owner, frame)
        except VbaError:
            return None
        return obj if isinstance(obj, VbaRecord) else None

    def eval_call(self, target, args, frame, statement=False):
        kind = target[0]
        if kind == "name":
            name = target[1]
            store, _t = self._storage(name, frame)
            if store is not None and name != (
                    frame.proc.name.lower() if frame.proc else None):
                cur = store[name]
                if isinstance(cur, VbaArray):
                    if not args:
                        return cur
                    return cur.get([self.eval(a[1], frame) for a in args])
                if isinstance(cur, VbaObject):
                    pos, kw = self.eval_args(args, frame)
                    if not pos and not kw:
                        return cur
                    return cur.default_get(pos)
                if isinstance(cur, VbaRecord) and not args:
                    return cur
                if not args and statement:
                    raise VbaError(1004, "Expected Sub, Function or "
                                         "Property")
                if not args:
                    return cur
            if store is not None and frame.proc is not None and \
                    name == frame.proc.name.lower() and not args and \
                    not statement:
                return store[name]
            if name in ("load", "unload") and statement and \
                    self._find_proc(name, frame) is None and \
                    self.forms.statement(name, args, frame):
                return None
            pos, kw = self.eval_args(args, frame)
            return self._call_named(name, pos, kw, frame, statement,
                                    raw_args=args)
        if kind == "member":
            obj = self._member_owner(target[1], frame)
            pos, kw = self.eval_args(args, frame)
            return self.get_member(obj, target[2], pos, kw, frame,
                                   target[1], raw_args=args)
        v = self.eval(target, frame)
        pos, kw = self.eval_args(args, frame)
        return self.index_value(v, pos)

    def index_value(self, v, pos):
        if not pos:
            return v
        if isinstance(v, VbaArray):
            return v.get(pos)
        if isinstance(v, VbaObject):
            return v.default_get(pos)
        raise VbaError(13)

    def get_member(self, obj, name, pos, kw, frame, owner_expr=None,
                   raw_args=None):
        if isinstance(obj, VbaRecord):
            if name not in obj.fields:
                raise VbaError(438)
            v = obj.fields[name]
            return self.index_value(v, pos)
        if isinstance(obj, ModuleRef):
            proc = obj.module.procs.get(name)
            if proc is not None:
                setters = self._byref_setters(proc, raw_args, frame) \
                    if raw_args else None
                return self.call_proc(proc, pos, kw, setters=setters)
            return obj.get_member(name, pos, kw)
        if isinstance(obj, ClassInstance) and raw_args:
            proc = obj.module.procs.get(name)
            if proc is not None and not proc.private:
                return self.call_proc(proc, pos, kw, me=obj,
                                      setters=self._byref_setters(
                                          proc, raw_args, frame))
        if isinstance(obj, VbaObject):
            return obj.get_member(name, pos, kw)
        if obj is None:
            raise VbaError(91)
        if isinstance(obj, VbaArray):
            raise VbaError(424)
        raise VbaError(424)

    # ── operators ────────────────────────────────────────────────────
    def binary(self, op, ea, eb, frame):
        if op in ("andalso", "orelse"):
            a = to_bool(self.eval(ea, frame))
            if op == "andalso" and not a:
                return False
            if op == "orelse" and a:
                return True
            return to_bool(self.eval(eb, frame))
        a = self.eval(ea, frame)
        b = self.eval(eb, frame)
        if op in ("is", "isnot"):
            same = a is b or (a is None and b is None)
            if isinstance(a, VbaObject) and isinstance(b, VbaObject) and \
                    hasattr(a, "same_as"):
                same = a.same_as(b)
            return same if op == "is" else not same
        a = default_value(a)
        b = default_value(b)
        if op == "&":
            return ("" if a is NULL else to_str(a)) + \
                ("" if b is NULL else to_str(b))
        if a is NULL or b is NULL:
            if op in ("and", "or"):
                pass
            else:
                return NULL
        if op in ("=", "<>", "<", ">", "<=", ">="):
            return self.compare(op, a, b, frame)
        if op == "like":
            return _like(to_str(a), to_str(b), frame.module.text_compare)
        if op == "+":
            if isinstance(a, str) and isinstance(b, str):
                return a + b
            if isinstance(a, _dt.datetime) or isinstance(b, _dt.datetime):
                return serial_to_date(to_double(a) + to_double(b))
            if a is EMPTY and isinstance(b, str):
                return b
            if b is EMPTY and isinstance(a, str):
                return a
            return _num(to_number(a) + to_number(b))
        if op == "-":
            if isinstance(a, _dt.datetime) and not isinstance(
                    b, _dt.datetime):
                return serial_to_date(to_double(a) - to_double(b))
            return _num(to_number(a) - to_number(b))
        if op == "*":
            return _num(to_number(a) * to_number(b))
        if op == "/":
            d = to_double(b)
            if d == 0:
                raise VbaError(11)
            return to_double(a) / d
        if op == "\\":
            x, y = to_long(a), to_long(b)
            if y == 0:
                raise VbaError(11)
            q = abs(x) // abs(y)
            return q if (x >= 0) == (y >= 0) else -q
        if op == "mod":
            x, y = to_long(a), to_long(b)
            if y == 0:
                raise VbaError(11)
            r = abs(x) % abs(y)
            return r if x >= 0 else -r
        if op == "^":
            x, y = to_double(a), to_double(b)
            if x < 0 and not float(y).is_integer():
                raise VbaError(5)
            try:
                r = x ** y
            except ZeroDivisionError:
                raise VbaError(5)
            return r
        if op in ("and", "or", "xor", "eqv", "imp"):
            if isinstance(a, bool) and isinstance(b, bool):
                return {"and": a and b, "or": a or b, "xor": a != b,
                        "eqv": a == b, "imp": (not a) or b}[op]
            x = to_long(a) if a is not NULL else 0
            y = to_long(b) if b is not NULL else 0
            return {"and": x & y, "or": x | y, "xor": x ^ y,
                    "eqv": ~(x ^ y), "imp": (~x) | y}[op]
        raise VbaError(1004, f"operator {op}")

    def compare(self, op, a, b, frame=None):
        a = default_value(a)
        b = default_value(b)
        if a is NULL or b is NULL:
            return NULL
        if isinstance(a, VbaCvErr) or isinstance(b, VbaCvErr):
            a = str(a)
            b = str(b)
        text = frame.module.text_compare if frame is not None else False
        x, y = _cmp_keys(a, b, text)
        if op == "=":
            return x == y
        if op == "<>":
            return x != y
        if op == "<":
            return x < y
        if op == ">":
            return x > y
        if op == "<=":
            return x <= y
        return x >= y


def _num(x):
    if isinstance(x, float) and x.is_integer() and abs(x) < 2 ** 53:
        return x
    return x


def _cmp_keys(a, b, text):
    """Comparable keys for two Variants, VBA's way."""
    def numeric(v):
        if isinstance(v, bool):
            return -1 if v else 0
        if isinstance(v, (int, float)):
            return v
        if isinstance(v, _dt.datetime):
            return date_to_serial(v)
        if v is EMPTY or v is MISSING:
            return 0
        return None
    na, nb = numeric(a), numeric(b)
    if na is not None and nb is not None:
        return na, nb
    if isinstance(a, str) and isinstance(b, str):
        return (a.lower(), b.lower()) if text else (a, b)
    if a is EMPTY and isinstance(b, str):
        return ("", b)
    if b is EMPTY and isinstance(a, str):
        return (a, "")
    # one number, one string: compare numerically when the text is a
    # number, else a number sorts before any text
    if na is not None and isinstance(b, str):
        from .values import parse_number
        n = parse_number(b)
        if n is not None:
            return na, n
        return (0, na), (1, b)
    if nb is not None and isinstance(a, str):
        from .values import parse_number
        n = parse_number(a)
        if n is not None:
            return n, nb
        return (1, a), (0, nb)
    if a is None or b is None or isinstance(a, VbaObject) or \
            isinstance(b, VbaObject):
        raise VbaError(13)
    raise VbaError(13)


_LIKE_CACHE = {}


def _like(s, pattern, text):
    key = (pattern, text)
    rx = _LIKE_CACHE.get(key)
    if rx is None:
        out, i = [], 0
        while i < len(pattern):
            ch = pattern[i]
            if ch == "?":
                out.append(".")
            elif ch == "*":
                out.append(".*")
            elif ch == "#":
                out.append(r"\d")
            elif ch == "[":
                j = pattern.find("]", i)
                if j < 0:
                    raise VbaError(93, "Invalid pattern string")
                body = pattern[i + 1:j]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body.replace("\\", "\\\\") + "]")
                i = j
            else:
                out.append(re.escape(ch))
            i += 1
        rx = re.compile("".join(out) + r"\Z",
                        re.S | (re.I if text else 0))
        _LIKE_CACHE[key] = rx
    return rx.match(s) is not None


def check_syntax(code: str, name: str = "Module1", kind="standard"):
    """None, or the compile error in *code*."""
    try:
        parse_module(code, name, kind)
    except VbaSyntaxError as e:
        return e
    return None
