"""UserForms: ``UserForm1.Show``, ``Me.Controls``, ``Unload Me`` and the
events of a form, without Qt.

A form is a class module with controls: :class:`UserForm` is its object,
made from the layout ``oforms`` reads.  ``forms_controls`` has the
controls.  :class:`Forms`, one per interpreter, knows which forms are
loaded.

What puts a form on screen is a :class:`FormView`, which the host
supplies (``Host.form_view``).  It is told of each change
(``changed(control, property)``) and reports what the user does through
the ``user_…`` methods: ``control.user_click()``, ``form.user_close()``.
The :class:`FormView` here shows nothing: a modal form runs the host's
``on_form`` callable, if any, then closes as if its X were clicked.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .forms_controls import (Container, Controls, Properties, ReturnValue,
                             make_control)
from .objects import ClassInstance, VbaObject, given
from .oforms import Item
from .values import (MISSING, NOTHING, VbaError, default_value, to_bool,
                     to_double, to_long, to_str)

#: what the window's frame adds to the inside of a form (points)
FRAME_W, FRAME_H = 12.0, 29.25


class FormView:
    """A form on no screen at all; what a real one must provide."""

    def __init__(self, form):
        self.form = form

    def open(self):
        """Put the form on screen (its controls are ready)."""

    def wait(self):
        """A modal form: return once it is hidden or unloaded."""
        form = self.form
        script = getattr(form.host, "on_form", None)
        if script is not None:
            script(form)
        if form.visible:
            form.user_close()
        if form.visible:                # QueryClose refused: nobody is
            form.m_hide()               # here to answer it

    def hide(self):
        pass

    def close(self):
        """The form was unloaded."""

    def changed(self, item, name):
        """Property *name* of a control, or of the form, has changed."""

    def added(self, control):
        """A control made by ``Controls.Add`` (or a page)."""

    def removed(self, control):
        pass

    def focus(self, control):
        """Give *control* the keyboard."""

    def repaint(self):
        pass

    def measure(self, control):
        """(width, height) in points that fit the caption, for AutoSize."""
        font = control.font
        lines = to_str(control.prop("caption")).splitlines() or [""]
        size = font.get("size", 8.25)
        return (max(map(len, lines)) * size * 0.55 + 4,
                len(lines) * size * 1.25 + 2)

    def selection(self, control):
        """(start, length) of the text selected, None when not known."""
        return None


class UserForm(Properties, Container, ClassInstance):
    """A loaded form.  Its public procedures come first, then its
    controls, then the members every UserForm has."""

    kind = "UserForm"
    interfaces = ("userform", "object")
    is_form = True

    DEFAULTS = {
        "caption": "", "left": 0.0, "top": 0.0, "clientwidth": 240.0,
        "clientheight": 180.0, "enabled": True, "tag": "",
        "backcolor": -2147483633, "forecolor": -2147483630,
        "bordercolor": -2147483630, "borderstyle": 0, "specialeffect": 0,
        "startupposition": 1, "showmodal": True, "mousepointer": 0,
        "mouseicon": NOTHING, "picture": NOTHING, "picturealignment": 2,
        "picturesizemode": 0, "picturetiling": False, "scrollbars": 0,
        "keepscrollbarsvisible": 3, "scrollheight": 0.0,
        "scrollwidth": 0.0, "scrollleft": 0.0, "scrolltop": 0.0,
        "zoom": 100, "cycle": 0, "helpcontextid": 0, "drawbuffer": 32000,
        "righttoleft": False, "whatsthisbutton": False,
        "whatsthishelp": False}

    def __init__(self, interp, module, layout: Item):
        self.children = []
        self.props = {}
        self.named = {}                 # lower-case name → control
        self.visible = False
        self.modal_now = False          # how it was last shown
        self.unloaded = False
        self.closing = False
        self.active = None              # the control with the keyboard
        self.view = None
        self.form = self
        self.parent = NOTHING
        ClassInstance.__init__(self, interp, module)
        self.name = module.name
        self._build(layout)

    def _build(self, layout):
        self.layout = layout
        self.children, self.named = [], {}
        self.props = {k: v for k, v in layout.props.items()
                      if k in self.DEFAULTS}
        self.font = dict(layout.props.get("font") or {})
        self.props.setdefault("caption", self.name)
        for item in layout.children:
            self.adopt(make_control(self, self, item))
        for c in self.walk():           # RowSource, ControlSource
            c.loaded()

    # ── where it lives ───────────────────────────────────────────────
    @property
    def app(self):
        return self.interp.app

    @property
    def host(self):
        return getattr(self.app, "host", None)

    def range_at(self, address):
        """The cells a RowSource / ControlSource names."""
        if self.app is None:
            raise VbaError(1004)
        text = address.strip().lstrip("=")
        return self.app.make_range(self.host.active_sheet(), text)

    def notify(self, item, name):
        if self.view is not None:
            self.view.changed(item, name)

    def own_member(self, name) -> bool:
        """True for a name the form's own code may use unqualified: a
        control, or a member of the form."""
        return name in self.named or name in self.DEFAULTS or \
            VbaObject.has_member(self, name)

    # ── members ──────────────────────────────────────────────────────
    def get_member(self, name, args=(), kwargs=None):
        if ClassInstance.has_member(self, name):
            return ClassInstance.get_member(self, name, args, kwargs)
        c = self.named.get(name)
        if c is not None:
            return c.default_get(tuple(args)) if args else c
        try:
            return Properties.get_member(self, name, args, kwargs)
        except VbaError as exc:
            if exc.number == 438 and self._implemented(name):
                return ClassInstance.get_member(self, name, args, kwargs)
            raise

    def set_member(self, name, args, value, is_set=False):
        if ClassInstance.has_member(self, name):
            ClassInstance.set_member(self, name, args, value, is_set)
            return
        c = self.named.get(name)
        if c is not None:
            c.default_set(tuple(args), value)
            return
        Properties.set_member(self, name, args, value)

    def has_member(self, name):
        return ClassInstance.has_member(self, name) or self.own_member(name)

    def default_get(self, args=()):
        if not args:
            raise VbaError(438, f"{self.name} has no default value")
        return Controls(self).default_get(args)

    def default_set(self, args, value, is_set=False):
        raise VbaError(438, f"{self.name} has no default value")

    def iterate(self):
        return Controls(self).iterate()

    # size: the outside, and the inside the designer stored
    def p_width(self):
        return self.prop("clientwidth") + FRAME_W

    def s_width(self, v):
        self._resize("clientwidth", to_double(v) - FRAME_W)

    def p_height(self):
        return self.prop("clientheight") + FRAME_H

    def s_height(self, v):
        self._resize("clientheight", to_double(v) - FRAME_H)

    def p_insidewidth(self):
        return self.prop("clientwidth")

    def p_insideheight(self):
        return self.prop("clientheight")

    def _resize(self, name, value):
        value = max(value, 0.0)
        if value != self.prop(name):
            self.put(name, value)
            self.fire(self, "Resize")

    def p_name(self):
        return self.name

    def p_visible(self):
        return self.visible

    def p_controls(self, index=MISSING):
        coll = Controls(self)
        return coll if index is MISSING else coll.default_get([index])

    def p_activecontrol(self):
        return self.active if self.active is not None else NOTHING

    # ── methods ──────────────────────────────────────────────────────
    def m_show(self, modal=MISSING):
        modal = self.prop("showmodal") if modal is MISSING else \
            to_long(modal) != 0
        if self.visible:
            if modal:
                raise VbaError(400, "Form already displayed; can't show "
                                    "modally")
            return
        if self.unloaded:               # shown again: loaded afresh
            self.interp.forms.load(self)
        if self.view is None:
            make = getattr(self.host, "form_view", None)
            self.view = make(self) if make else FormView(self)
        self.visible = True
        for c in self.walk():
            c.refresh_rows()
        view = self.view
        self.modal_now = modal
        view.open()
        self.fire(self, "Activate")
        if self.visible and self.active is None:
            first = self.tab_order()
            if first:
                self.move_focus(first[0])
        if self.visible and modal:
            view.wait()

    def m_hide(self):
        if self.visible:
            self.visible = False
            if self.view is not None:
                self.view.hide()

    def m_repaint(self):
        if self.view is not None:
            self.view.repaint()

    def m_move(self, left=MISSING, top=MISSING, width=MISSING,
               height=MISSING, layout=MISSING):
        for name, v in (("left", left), ("top", top), ("width", width),
                        ("height", height)):
            if v is not MISSING:
                self.set_member(name, (), v)

    def m_printform(self):
        pass

    def m_setdefaulttaborder(self):
        kids = sorted(self.children, key=lambda c: (
            c.prop("top"), c.prop("left")))
        for i, c in enumerate(kids):
            c.put("tabindex", i)

    def unload(self, mode=1) -> bool:
        """``Unload`` (mode 1), or the window's X (0).  False when
        QueryClose refused."""
        if self.unloaded or self.closing:
            return True
        self.closing = True
        try:
            cancel = [0]
            setters = lambda proc: [                          # noqa: E731
                (p.name.lower(), lambda v: cancel.__setitem__(0, v))
                for p in proc.params[:1] if p.byref]
            self.fire(self, "QueryClose", 0, mode, setters=setters)
            if to_bool(cancel[0]):
                return False
            self.drop()
            self.fire(self, "Terminate")
        finally:
            self.closing = False
        return True

    def drop(self):
        """Off the screen and out of the loaded forms, no events."""
        self.visible = False
        self.unloaded = True
        view, self.view = self.view, None
        self.interp.forms.forget(self)
        if view is not None:
            view.close()

    # ── events ───────────────────────────────────────────────────────
    def handlers(self, source, event):
        """``[(proc, me)]``: this form's ``Name_Event``, then those of
        variables declared WithEvents that hold *source*."""
        head = "userform" if source is self else source.name.lower()
        event = event.lower()
        out = []
        proc = self.module.procs.get(f"{head}_{event}")
        if proc is not None:
            out.append((proc, self))
        live = [e for e in source.listeners if e[3].get(e[2]) is source]
        source.listeners[:] = live
        for owner, mod, var, _store in live:
            proc = mod.procs.get(f"{var}_{event}")
            if proc is not None:
                out.append((proc, owner))
        return out

    def fire(self, source, event, *args, setters=None):
        """Run the handlers of *event* on *source*."""
        if self.unloaded and event != "Terminate":
            return
        for proc, me in self.handlers(source, event):
            given_ = list(args)[:len(proc.params)]
            self.interp.call_proc(proc, given_, {}, me=me,
                                  setters=setters(proc) if setters else None)

    # ── the keyboard ─────────────────────────────────────────────────
    def tab_order(self):
        """The controls Tab visits, in order (a Frame's after it)."""
        out = []

        def visit(box):
            kids = [c for c in box.children]
            for c in sorted(kids, key=lambda c: c.prop("tabindex")):
                if not (c.prop("visible") and c.prop("enabled")):
                    continue
                if c.children:
                    visit(c.front() if c.kind == "MultiPage" else c)
                elif c.takes_focus and c.prop("tabstop"):
                    out.append(c)
        visit(self)
        return out

    def move_focus(self, control) -> bool:
        """Exit the control being edited, enter *control*.  False when
        the Exit or BeforeUpdate handler cancelled the move."""
        old = self.active
        if control is old:
            return True
        if old is not None:
            if not old.commit():
                return False
            cancel = ReturnValue(False, "ReturnBoolean")
            self.fire(old, "Exit", cancel)
            if to_bool(cancel.value):
                return False
            if self.unloaded or self.active is not old:
                return False            # the handler went elsewhere
        self.active = control
        if control is not None:
            if self.view is not None:
                self.view.focus(control)
            self.fire(control, "Enter")
        return True

    # ── what the user does ───────────────────────────────────────────
    def user_close(self) -> bool:
        """The X of the window."""
        return self.unload(0)

    def user_click(self):
        self.fire(self, "Click")

    def user_dblclick(self):
        self.fire(self, "DblClick", ReturnValue(False, "ReturnBoolean"))

    def user_enter(self) -> bool:
        """Return in a control: the Default button is clicked."""
        return self._button("default")

    def user_escape(self) -> bool:
        """Esc: the Cancel button is clicked."""
        return self._button("cancel")

    def _button(self, role):
        for c in self.walk():
            if c.kind == "CommandButton" and c.prop(role) and \
                    c.prop("visible") and c.prop("enabled"):
                c.user_click(focus=False)
                return True
        return False


class Forms:
    """The forms of one interpreter, and VBA's ``UserForms``."""

    def __init__(self, interp):
        self.interp = interp
        self.sources = {}           # form module → its VbaModule
        self.loaded = []

    def make(self, mod) -> UserForm:
        """``New UserForm1``, or the first mention of ``UserForm1``."""
        src = self.sources.get(mod.name.lower())
        layout = src.layout() if src is not None else None
        form = UserForm(self.interp, mod,
                        layout or Item("UserForm", mod.name))
        self._start(form)
        return form

    def default(self, mod) -> UserForm:
        """The form its own name stands for, loaded when first used."""
        return self.interp.predeclared.get(mod.name.lower()) or \
            self._default(mod)

    def _default(self, mod):
        src = self.sources.get(mod.name.lower())
        layout = src.layout() if src is not None else None
        form = UserForm(self.interp, mod,
                        layout or Item("UserForm", mod.name))
        self.interp.predeclared[mod.name.lower()] = form
        self._start(form)
        return form

    def _start(self, form):
        self.loaded.append(form)
        try:
            form.fire(form, "Initialize")
        except BaseException:
            form.drop()
            raise

    def load(self, form):
        """An unloaded form shown again starts from its layout."""
        form.unloaded = False
        form.active = None
        form.vars.clear()
        form.types.clear()
        self.interp.init_module_vars(form.module, form.vars, form.types,
                                     form)
        form._build(form.layout)
        self._start(form)

    def forget(self, form):
        if form in self.loaded:
            self.loaded.remove(form)
        key = form.module.name.lower()
        if self.interp.predeclared.get(key) is form:
            del self.interp.predeclared[key]

    def end(self):
        """``End``, or an error: every form goes, no event runs."""
        for form in list(self.loaded):
            form.drop()

    def statement(self, name, args, frame) -> bool:
        """``Load f`` and ``Unload f``.  Unloading a form that was never
        loaded must not load it first."""
        if len(args) != 1 or args[0][0] is not None:
            return False
        expr = args[0][1]
        if name == "unload" and expr and expr[0] == "name":
            mod = self.interp.modules.get(expr[1])
            if mod is not None and mod.kind == "form" and \
                    self.interp._storage(expr[1], frame)[0] is None and \
                    expr[1] not in self.interp.predeclared:
                return True
        form = self.interp.eval(expr, frame)
        if not isinstance(form, UserForm):
            raise VbaError(361, "Can't load or unload this object")
        if name == "unload":
            form.unload(1)
        elif form.unloaded:
            self.load(form)
        return True


class UserForms(VbaObject):
    """``UserForms``: the loaded forms, and ``UserForms.Add("Name")``."""

    def __init__(self, forms):
        self.forms = forms

    def p_count(self):
        return len(self.forms.loaded)

    def m_item(self, index):
        i = to_long(index)
        if not 0 <= i < len(self.forms.loaded):
            raise VbaError(9)
        return self.forms.loaded[i]

    def m_add(self, name):
        mod = self.forms.interp.modules.get(to_str(name).lower())
        if mod is None or mod.kind != "form":
            raise VbaError(424)
        return self.forms.make(mod)

    def default_get(self, args=()):
        return self.m_item(*args) if args else self

    def iterate(self):
        return list(self.forms.loaded)


class Picture(VbaObject):
    """A picture: what LoadPicture gives, or the designer stored."""

    def __init__(self, data: bytes):
        self.data = data

    def type_name(self):
        return "Picture"

    def p_type(self):
        return 1

    def p_handle(self):
        return 0

    def default_get(self, args=()):
        return 0


def builtins(interp) -> dict:
    """The names forms add to VBA."""
    def loadpicture(filename=MISSING, *_size):
        path = to_str(given(filename, ""))
        if not path:
            return NOTHING
        try:
            with open(interp.files.path(path), "rb") as fh:
                return Picture(fh.read())
        except FileNotFoundError:
            raise VbaError(53)
        except OSError:
            raise VbaError(75)

    def userforms(index=MISSING):
        coll = UserForms(interp.forms)
        return coll if index is MISSING else coll.m_item(index)
    return {"loadpicture": loadpicture, "userforms": userforms}


__all__ = ["UserForm", "UserForms", "Forms", "FormView", "Picture",
           "builtins", "default_value"]
