"""The controls of a UserForm (Microsoft Forms 2.0) as VBA objects, no
Qt: Label, TextBox, CommandButton, CheckBox, OptionButton, ToggleButton,
ListBox, ComboBox, Frame, MultiPage, TabStrip, SpinButton, ScrollBar,
Image and RefEdit.

Plain properties are data: each class lists its own with their defaults
in ``DEFAULTS``; what a control does with one is in ``p_`` / ``s_``
methods as everywhere in the object model.  The ``user_…`` methods are
what a :class:`forms.FormView` calls when the user acts, and run the
same events Excel would.

Copyright (C) 2026 Gwilherm Kerherve

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
"""

from __future__ import annotations

from .objects import VbaObject
from .oforms import Item
from .values import (EMPTY, MISSING, NOTHING, NULL, VbaArray, VbaError,
                     default_value, to_bool, to_double, to_long, to_str)

BLACK, WINDOW_TEXT, BUTTON_TEXT = 0, -2147483640, -2147483630
WINDOW, BUTTON_FACE = -2147483643, -2147483633
MAX_LONG = 2 ** 31 - 1


class ReturnValue(VbaObject):
    """MSForms' ReturnInteger / ReturnBoolean: ``KeyAscii = 0``,
    ``Cancel = True`` in a handler reach the control through it."""

    def __init__(self, value, kind="ReturnInteger"):
        self.value = value
        self.kind = kind

    def type_name(self):
        return self.kind

    def p_value(self):
        return self.value

    def s_value(self, v):
        self.value = to_bool(v) if self.kind == "ReturnBoolean" else \
            to_long(v)

    def default_get(self, args=()):
        return self.value

    def default_set(self, args, value):
        self.s_value(value)


class Font(VbaObject):
    """``.Font`` of a control or a form."""

    FIELDS = {"name": "Tahoma", "size": 8.25, "bold": False,
              "italic": False, "underline": False, "strikethrough": False,
              "charset": 1}

    def __init__(self, owner):
        self.owner = owner

    def get_member(self, name, args=(), kwargs=None):
        f = self.owner.font
        if name == "weight":
            return 700 if f.get("bold") else 400
        if name in self.FIELDS:
            return f.get(name, self.FIELDS[name])
        return super().get_member(name, args, kwargs)

    def set_member(self, name, args, value):
        if name == "weight":
            name, value = "bold", to_long(value) >= 600
        if name not in self.FIELDS:
            super().set_member(name, args, value)
            return
        like = self.FIELDS[name]
        self.owner.font[name] = to_str(value) if name == "name" else \
            to_bool(value) if isinstance(like, bool) else \
            to_double(value) if name == "size" else to_long(value)
        self.owner.font_changed()

    def default_get(self, args=()):
        return self.get_member("name")


def _coerce(like, value):
    """*value* as the kind of thing the default *like* is."""
    value_ = default_value(value) if like is not NOTHING else value
    if like is NOTHING:
        return value_
    if isinstance(like, bool):
        return to_bool(value_)
    if isinstance(like, int):
        return to_long(value_)
    if isinstance(like, float):
        return to_double(value_)
    if isinstance(like, str):
        return "" if value_ is NULL else to_str(value_)
    return value_


class Properties(VbaObject):
    """Members kept in ``props``, with ``DEFAULTS`` for the rest."""

    DEFAULTS: dict = {}

    def prop(self, name):
        got = self.props.get(name, self)
        return self.DEFAULTS.get(name, EMPTY) if got is self else got

    def put(self, name, value):
        """Store a property and tell the screen, when it changes."""
        if name in self.props and self.props[name] is value:
            return
        self.props[name] = value
        self.form.notify(self, name)

    def get_member(self, name, args=(), kwargs=None):
        if getattr(self, "p_" + name, None) is None and \
                getattr(self, "m_" + name, None) is None:
            if name in self.DEFAULTS:
                v = self.prop(name)
                if isinstance(v, bytes):
                    from .forms import Picture
                    return Picture(v)
                return v
            if name.startswith("font") and name[4:] in Font.FIELDS:
                return Font(self).get_member(name[4:])
        return VbaObject.get_member(self, name, args, kwargs)

    def set_member(self, name, args, value):
        if getattr(self, "s_" + name, None) is None:
            if name in self.DEFAULTS:
                like = self.DEFAULTS[name]
                value = _coerce(like, value)
                self.put(name, value)
                self.after_set(name)
                return
            if name.startswith("font") and name[4:] in Font.FIELDS:
                Font(self).set_member(name[4:], (), value)
                return
        VbaObject.set_member(self, name, args, value)

    def after_set(self, name):
        pass

    def has_member(self, name):
        return name in self.DEFAULTS or VbaObject.has_member(self, name)

    def p_font(self):
        return Font(self)

    def s_font(self, value):
        if not isinstance(value, Font):
            raise VbaError(13)
        self.font = dict(value.owner.font)
        self.font_changed()

    def font_changed(self):
        self.form.notify(self, "font")


class Container:
    """What a form, a Frame and a Page share: controls inside."""

    def adopt(self, control):
        self.children.append(control)
        control.parent = self
        form = self.form
        form.named[control.name.lower()] = control
        for c in control.walk():
            if c.kind != "Page":
                form.named[c.name.lower()] = c

    def walk(self):
        for c in list(self.children):
            yield c
            yield from c.walk()

    def new_name(self, kind):
        n = 1
        while f"{kind}{n}".lower() in self.form.named:
            n += 1
        return f"{kind}{n}"


class Controls(VbaObject):
    """``Me.Controls``, ``Frame1.Controls``: 0-based, or by name."""

    def __init__(self, box):
        self.box = box

    def _all(self):
        return [c for c in self.box.walk() if c.kind != "Page"]

    def p_count(self):
        return len(self._all())

    def m_item(self, index):
        index = default_value(index)
        found = self._all()
        if isinstance(index, str):
            for c in found:
                if c.name.lower() == index.lower():
                    return c
            raise VbaError(-2147024809, "Could not find the specified "
                                        "object.")
        i = to_long(index)
        if not 0 <= i < len(found):
            raise VbaError(-2147024809, "Invalid argument.")
        return found[i]

    def default_get(self, args=()):
        return self.m_item(args[0]) if args else self

    def default_set(self, args, value):
        self.m_item(args[0]).default_set((), value)

    def iterate(self):
        return self._all()

    def m_add(self, bstrprogid, name=MISSING, visible=True):
        prog = to_str(bstrprogid).lower().split(".")
        kind = KINDS.get(prog[1] if len(prog) > 1 and
                         prog[0] in ("forms", "msforms", "refedit")
                         else "")
        if kind is None or kind is Page:
            raise VbaError(-2147221005, "Invalid class string")
        box = self.box
        title = kind.kind
        name = box.new_name(title) if name is MISSING else to_str(name)
        if name.lower() in box.form.named:
            raise VbaError(-2147221008, f"Could not add {name}: the name "
                                        f"is taken")
        w, h = SIZES.get(title, (72.0, 18.0))
        props = {"width": w, "height": h, "visible": visible is MISSING or
                 to_bool(visible), "tabindex": len(box.children)}
        if "caption" in kind.DEFAULTS:
            props["caption"] = name
        kids = [Item("Page", f"Page{i}", {"caption": f"Page{i}"})
                for i in (1, 2)] if title == "MultiPage" else []
        c = make_control(box.form, box, Item(title, name, props, kids))
        box.adopt(c)
        if box.form.view is not None:
            box.form.view.added(c)
        return c

    def m_remove(self, index):
        c = self.m_item(index)
        form = self.box.form
        c.parent.children.remove(c)
        for x in [c, *c.walk()]:
            form.named.pop(x.name.lower(), None)
            if form.active is x:
                form.active = None
        if form.view is not None:
            form.view.removed(c)

    def m_clear(self):
        for c in list(self.box.children):
            Controls(self.box).m_remove(c.name)


# ── what every control has ───────────────────────────────────────────
class Control(Properties):
    kind = "Control"
    takes_focus = True
    children = ()
    interfaces = ("control", "object")

    DEFAULTS = {
        "left": 0.0, "top": 0.0, "width": 72.0, "height": 18.0,
        "visible": True, "enabled": True, "tag": "", "tabindex": 0,
        "tabstop": True, "controltiptext": "", "helpcontextid": 0,
        "mousepointer": 0, "mouseicon": NOTHING, "layouteffect": 0,
        "backcolor": BUTTON_FACE, "forecolor": BUTTON_TEXT}
    #: the property a control stands for ("TextBox1 = 5")
    DEFAULT_MEMBER = "value"

    def __init__(self, form, parent, item: Item):
        self.form = form
        self.parent = parent
        self.name = item.name
        self.listeners = []         # class variables declared WithEvents
        self.props = {k: v for k, v in item.props.items()
                      if k in self.DEFAULTS and k != "value"}
        self.font = dict(item.props.get("font") or {})
        self.edited = False         # changed by the user, not yet stored
        self.start(item)

    def start(self, item):
        """More from the layout: a value, children, tabs."""

    def loaded(self):
        """The whole form is built."""

    def refresh_rows(self):
        """The cells a RowSource names may have changed."""

    def walk(self):
        return iter(())

    def type_name(self):
        return self.kind

    def fire(self, event, *args):
        self.form.fire(self, event, *args)

    def default_get(self, args=()):
        return self.get_member(self.DEFAULT_MEMBER, args)

    def default_set(self, args, value):
        self.set_member(self.DEFAULT_MEMBER, args, value)

    def p_name(self):
        return self.name

    def s_name(self, v):
        named = self.form.named
        new = to_str(v)
        if named.get(new.lower(), self) is not self:
            raise VbaError(-2147221008, "That name is taken")
        named.pop(self.name.lower(), None)
        self.name = new
        named[new.lower()] = self

    def p_parent(self):
        return self.parent

    def p_object(self):
        return self

    def m_setfocus(self):
        if not (self.prop("visible") and self.prop("enabled")):
            raise VbaError(-2147467259, f"Can't move focus to the control "
                                        f"{self.name}: it is invisible, "
                                        f"not enabled, or of a type that "
                                        f"does not accept the focus.")
        self.form.move_focus(self)

    def m_move(self, left=MISSING, top=MISSING, width=MISSING,
               height=MISSING, layout=MISSING):
        for name, v in (("left", left), ("top", top), ("width", width),
                        ("height", height)):
            if v is not MISSING:
                self.set_member(name, (), v)

    def m_zorder(self, zposition=0):
        kids = self.parent.children
        kids.remove(self)
        front = zposition is MISSING or to_long(zposition) == 0
        kids.insert(len(kids) if front else 0, self)
        self.form.notify(self, "zorder" if front else "zorderback")

    def after_set(self, name):
        if name in ("caption", "autosize", "wordwrap"):
            self.fit()

    def font_changed(self):
        super().font_changed()
        self.fit()

    def fit(self):
        """AutoSize: as big as the caption."""
        if not self.prop("autosize") or self.form.view is None or \
                "caption" not in self.DEFAULTS:
            return
        w, h = self.form.view.measure(self)
        if not self.prop("wordwrap") or self.kind != "Label":
            self.put("width", w)
        self.put("height", h)

    def commit(self) -> bool:
        """The user leaves the control: BeforeUpdate, AfterUpdate, and
        the linked cell.  False when BeforeUpdate cancelled."""
        if not self.edited:
            return True
        cancel = ReturnValue(False, "ReturnBoolean")
        self.fire("BeforeUpdate", cancel)
        if cancel.value:
            return False
        self.edited = False
        self.write_source()
        self.fire("AfterUpdate")
        return True

    def write_source(self):
        pass

    # ── what the user does ───────────────────────────────────────────
    def usable(self):
        return not self.form.unloaded and self.prop("enabled")

    def user_focus(self) -> bool:
        """The keyboard went to this control.  False: it may not."""
        return self.form.move_focus(self)

    def user_click(self, focus=True):
        if self.usable() and self._focused(focus):
            self.fire("Click")

    def _focused(self, focus=True) -> bool:
        if not focus or not self.takes_focus or \
                self.prop("takefocusonclick") is False:
            return True
        return self.form.move_focus(self)

    def user_dblclick(self) -> bool:
        """True when the handler cancelled the double click."""
        cancel = ReturnValue(False, "ReturnBoolean")
        if self.usable():
            self.fire("DblClick", cancel)
        return bool(cancel.value)

    def user_keydown(self, code, shift=0) -> int:
        """KeyDown; the key code to go on with (0: none)."""
        key = ReturnValue(code)
        self.fire("KeyDown", key, shift)
        return key.value

    def user_keyup(self, code, shift=0):
        self.fire("KeyUp", ReturnValue(code), shift)

    def user_keypress(self, char: str) -> str:
        """KeyPress; the character to type ("" when it was refused)."""
        key = ReturnValue(ord(char))
        self.fire("KeyPress", key)
        return chr(key.value) if 0 < key.value < 0x110000 else ""

    def user_mouse(self, event, button, shift, x, y):
        """MouseDown, MouseMove, MouseUp."""
        self.fire(event, button, shift, x, y)


class Label(Control):
    kind = "Label"
    takes_focus = False
    DEFAULT_MEMBER = "caption"
    DEFAULTS = {**Control.DEFAULTS, "caption": "", "accelerator": "",
                "autosize": False, "wordwrap": True, "backstyle": 1,
                "bordercolor": BUTTON_TEXT, "borderstyle": 0,
                "specialeffect": 0, "textalign": 1, "picture": NOTHING,
                "pictureposition": 458753}


class Image(Control):
    kind = "Image"
    takes_focus = False
    DEFAULT_MEMBER = "picture"
    DEFAULTS = {**Control.DEFAULTS, "autosize": False, "backstyle": 1,
                "bordercolor": BUTTON_TEXT, "borderstyle": 1,
                "specialeffect": 0, "picture": NOTHING,
                "picturealignment": 2, "picturesizemode": 0,
                "picturetiling": False}


class CommandButton(Control):
    kind = "CommandButton"
    DEFAULTS = {**Control.DEFAULTS, "caption": "", "accelerator": "",
                "autosize": False, "wordwrap": False, "backstyle": 1,
                "cancel": False, "default": False, "locked": False,
                "picture": NOTHING, "pictureposition": 458753,
                "takefocusonclick": True}

    def p_value(self):
        return False

    def s_value(self, v):
        if to_bool(v):
            self.fire("Click")

    def user_mnemonic(self):
        self.user_click()


# ── controls with a value ────────────────────────────────────────────
class ValueControl(Control):
    """A value, perhaps tied to a cell (ControlSource)."""
    DEFAULTS = {**Control.DEFAULTS, "controlsource": "", "locked": False,
                "backstyle": 1, "bordercolor": BUTTON_TEXT,
                "borderstyle": 0, "specialeffect": 2}
    START = ""

    def start(self, item):
        self.value = item.props.get("value", self.START)

    def loaded(self):
        self.read_source()

    def p_value(self):
        return self.value

    def s_value(self, v):
        self.set_value(v)

    def after_set(self, name):
        super().after_set(name)
        if name == "controlsource":
            self.read_source()

    def _cell(self):
        src = self.prop("controlsource")
        if not src:
            return None
        try:
            return self.form.range_at(src)
        except VbaError:
            raise VbaError(380, f"Could not set the ControlSource "
                                f"property ({src})")

    def read_source(self):
        try:
            cell = self._cell()
        except VbaError:
            return                  # a sheet that is not there any more
        if cell is not None:
            v = cell.get_member("value")
            try:
                self.take(v)
            except VbaError:
                pass

    def take(self, v):
        """The cell's value, without events."""
        self.value = self.clean(v)

    def write_source(self):
        cell = self._cell()
        if cell is not None:
            v = self.p_value()
            cell.set_member("value", (), "" if v is NULL else v)

    def clean(self, v):
        return default_value(v)

    def set_value(self, v, user=False):
        """A new value, from code or from the user: Change runs."""
        v = self.clean(v)
        if type(v) is type(self.value) and v == self.value:
            return False
        self.value = v
        self.form.notify(self, "value")
        if user:
            self.edited = True
        else:
            self.write_source()
        self.fire("Change")
        return True


class TextBox(ValueControl):
    kind = "TextBox"
    DEFAULTS = {**ValueControl.DEFAULTS, "backcolor": WINDOW,
                "forecolor": WINDOW_TEXT, "autosize": False,
                "autotab": False, "autowordselect": True,
                "dragbehavior": 0, "enterfieldbehavior": 0,
                "enterkeybehavior": False, "hideselection": True,
                "imemode": 0, "integralheight": True, "maxlength": 0,
                "multiline": False, "passwordchar": "", "scrollbars": 0,
                "selectionmargin": True, "tabkeybehavior": False,
                "textalign": 1, "wordwrap": True, "selstart": 0,
                "sellength": 0, "dropbuttonstyle": 0,
                "showdropbuttonwhen": 0}

    def clean(self, v):
        v = default_value(v)
        if v is NULL:
            raise VbaError(94)
        text = to_str(v)
        limit = self.prop("maxlength")
        return text[:limit] if limit > 0 else text

    def take(self, v):
        self.value = self.clean(v)

    p_text = ValueControl.p_value
    s_text = ValueControl.s_value

    def _selection(self):
        view = self.form.view
        got = view.selection(self) if view is not None else None
        if got is not None:
            self.props["selstart"], self.props["sellength"] = got
        return self.prop("selstart"), self.prop("sellength")

    def p_selstart(self):
        return self._selection()[0]

    def p_sellength(self):
        return self._selection()[1]

    def _select(self, start, length):
        n = len(self.p_text())
        start = min(max(start, 0), n)
        self.props["selstart"] = start
        self.props["sellength"] = min(max(length, 0), n - start)
        self.form.notify(self, "selstart")

    def s_selstart(self, v):
        self._select(to_long(v), 0)

    def s_sellength(self, v):
        self._select(self._selection()[0], to_long(v))

    def p_seltext(self):
        a, n = self._selection()
        return self.p_text()[a:a + n]

    def s_seltext(self, v):
        a, n = self._selection()
        new = to_str(v)
        text = self.p_text()
        self.s_text(text[:a] + new + text[a + n:])
        self._select(a + len(new), 0)

    def p_textlength(self):
        return len(self.p_text())

    def p_linecount(self):
        return self.p_text().replace("\r\n", "\n").count("\n") + 1

    def user_text(self, text):
        """The user typed: *text* is all the box now holds."""
        if self.usable() and not self.prop("locked"):
            self.set_value(text, user=True)


class RefEdit(TextBox):
    """Excel's box for a range: the address of the cells picked."""
    kind = "RefEdit"


class Toggle(ValueControl):
    """CheckBox, OptionButton and ToggleButton: True, False or Null."""
    DEFAULTS = {**ValueControl.DEFAULTS, "caption": "", "accelerator": "",
                "alignment": 1, "autosize": False, "groupname": "",
                "picture": NOTHING, "pictureposition": 458753,
                "textalign": 1, "triplestate": False, "wordwrap": True}
    START = False

    def start(self, item):
        v = item.props.get("value", False)
        self.value = NULL if v is None else bool(v)

    def clean(self, v):
        v = default_value(v)
        if v is NULL:
            return NULL
        if v is EMPTY or v == "":
            return False
        return to_bool(v)

    def set_value(self, v, user=False):
        if super().set_value(v, user):
            self.fire("Click")
            return True
        return False

    def user_click(self, focus=True):
        if not self.usable() or not self._focused(focus) or \
                self.prop("locked"):
            return
        if self.prop("triplestate"):
            new = {True: NULL, False: True}.get(self.value, False) \
                if self.value is not NULL else False
        else:
            new = self.value is not True
        self._user_set(new)

    def _user_set(self, new):
        self.set_value(new, user=True)
        self.commit()


class CheckBox(Toggle):
    kind = "CheckBox"


class ToggleButton(Toggle):
    kind = "ToggleButton"


class OptionButton(Toggle):
    """One of a group: those of the same GroupName, or the buttons
    beside it."""
    kind = "OptionButton"

    def group(self):
        name = self.prop("groupname").lower()
        where = self.form.walk() if name else self.parent.children
        return [c for c in where if isinstance(c, OptionButton)
                and c is not self and
                c.prop("groupname").lower() == name]

    def set_value(self, v, user=False):
        v = self.clean(v)
        if v is True and self.value is not True:
            for c in self.group():
                if c.value is True:
                    ValueControl.set_value(c, False)
        return super().set_value(v, user)

    def user_click(self, focus=True):
        if self.usable() and self._focused(focus) and \
                not self.prop("locked") and self.value is not True:
            self._user_set(True)


class Ranged(ValueControl):
    """SpinButton and ScrollBar: a whole number between Min and Max."""
    DEFAULTS = {**ValueControl.DEFAULTS, "min": 0, "max": 100,
                "smallchange": 1, "delay": 50, "orientation": -1}
    START = 0

    def clean(self, v):
        v = default_value(v)
        n = 0 if v is EMPTY else to_long(v)
        lo, hi = sorted((self.prop("min"), self.prop("max")))
        if not lo <= n <= hi:
            raise VbaError(380, "Could not set the Value property. "
                                "Invalid property value.")
        return n

    def after_set(self, name):
        super().after_set(name)
        if name in ("min", "max"):          # the value stays inside
            lo, hi = sorted((self.prop("min"), self.prop("max")))
            self.set_value(min(max(self.value, lo), hi))

    def vertical(self):
        o = self.prop("orientation")
        return self.prop("height") >= self.prop("width") if o == -1 \
            else o == 0

    def _step(self, amount):
        lo, hi = self.prop("min"), self.prop("max")
        if hi < lo:
            amount, lo, hi = -amount, hi, lo
        return min(max(self.value + amount, lo), hi)


class SpinButton(Ranged):
    kind = "SpinButton"

    def user_spin(self, up: bool):
        if not self.usable() or not self._focused() or self.prop("locked"):
            return
        step = self.prop("smallchange")
        self.set_value(self._step(step if up else -step), user=True)
        self.fire("SpinUp" if up else "SpinDown")
        self.commit()


class ScrollBar(Ranged):
    kind = "ScrollBar"
    DEFAULTS = {**Ranged.DEFAULTS, "max": 32767, "largechange": 1,
                "proportionalthumb": True}

    def user_scroll(self, value, dragging=False):
        """The thumb was moved: Scroll while it is dragged, Change when
        it is let go."""
        if not self.usable() or self.prop("locked"):
            return
        value = min(max(value, min(self.prop("min"), self.prop("max"))),
                    max(self.prop("min"), self.prop("max")))
        if dragging:
            if value != self.value:
                self.value = value
                self.edited = self.dragged = True
                self.fire("Scroll")
            return
        if getattr(self, "dragged", False) and value == self.value:
            self.dragged = False
            self.fire("Change")
        else:
            self.dragged = False
            self.set_value(value, user=True)
        self.commit()


# ── lists ────────────────────────────────────────────────────────────
class ListControl(ValueControl):
    """ListBox and ComboBox: rows of columns, 0-based."""
    DEFAULTS = {**ValueControl.DEFAULTS, "backcolor": WINDOW,
                "forecolor": WINDOW_TEXT, "boundcolumn": 1,
                "columncount": 1, "columnheads": False, "columnwidths": "",
                "imemode": 0, "liststyle": 0, "listwidth": 0.0,
                "matchentry": 0, "rowsource": "", "textalign": 1,
                "textcolumn": -1, "topindex": 0, "integralheight": True}

    def start(self, item):
        self.rows = []              # what List gives back
        self.shown = None           # a RowSource's cells as displayed
        self.titles = []
        self.index = -1
        self.first = item.props.get("value", "")

    def loaded(self):
        self.refresh_rows()
        if self.first not in ("", None):
            i = self._find(self.first)
            if i >= 0:
                self.index = i
        self.read_source()

    # rows ----------------------------------------------------------------
    def refresh_rows(self):
        src = self.prop("rowsource")
        if not src:
            return
        try:
            rng = self.form.range_at(src)
        except VbaError:
            rows, shown, titles = [], [], []
        else:
            rows, shown, titles = _cells(rng, self.prop("columnheads"))
        if rows != self.rows or shown != self.shown or \
                titles != self.titles:
            self.rows, self.shown, self.titles = rows, shown, titles
            if self.index >= len(rows):
                self.index = -1
            self.rows_changed()

    def rows_changed(self):
        self.form.notify(self, "list")

    def display(self, row, col) -> str:
        """What the list shows at *row*, *col*."""
        grid = self.shown if self.shown is not None else self.rows
        cells = grid[row]
        if col >= len(cells):
            return ""
        v = cells[col]
        return "" if v is NULL or v is None else to_str(v)

    def columns(self) -> int:
        n = self.prop("columncount")
        if n < 0:
            n = max(map(len, self.rows), default=1)
        return max(n, 1)

    def after_set(self, name):
        super().after_set(name)
        if name in ("rowsource", "columnheads"):
            if not self.prop("rowsource"):
                self.rows, self.shown, self.titles = [], None, []
                self.index = -1
                self.rows_changed()
            else:
                self.refresh_rows()

    def _own(self):
        if self.prop("rowsource"):
            raise VbaError(70)      # as Excel: the cells are the list

    def _row(self, row):
        r = to_long(row)
        if not 0 <= r < len(self.rows):
            raise VbaError(381, "Could not get the List property. Invalid "
                                "property array index.")
        return self.rows[r]

    def m_additem(self, pvargitem=EMPTY, pvargindex=MISSING):
        self._own()
        at = len(self.rows) if pvargindex is MISSING else \
            to_long(pvargindex)
        if not 0 <= at <= len(self.rows):
            raise VbaError(5)
        v = default_value(pvargitem)
        self.rows.insert(at, [NULL if v is NULL else "" if v is MISSING
                              else to_str(v)])
        if 0 <= at <= self.index:
            self.index += 1
        self.moved(at, 1)
        self.rows_changed()

    def m_removeitem(self, pvargindex):
        self._own()
        at = to_long(pvargindex)
        if not 0 <= at < len(self.rows):
            raise VbaError(5)
        del self.rows[at]
        was = self.index
        self.moved(at, -1)
        if at < was:
            self.index -= 1
        elif at == was:
            self.index = min(at, len(self.rows) - 1) \
                if self.kind == "ListBox" else -1
        self.rows_changed()

    def moved(self, at, n):
        """A row came or went at *at*."""

    def m_clear(self):
        self._own()
        self.rows, self.index = [], -1
        self.emptied()
        self.rows_changed()

    def emptied(self):
        pass

    def p_listcount(self):
        return len(self.rows)

    def p_list(self, pvargindex=MISSING, pvargcolumn=0):
        if pvargindex is MISSING:
            if not self.rows:
                return NULL
            wide = max(map(len, self.rows))
            return VbaArray.from_grid(
                [r + [NULL] * (wide - len(r)) for r in self.rows], 0)
        cells, c = self._row(pvargindex), to_long(pvargcolumn)
        return cells[c] if 0 <= c < len(cells) else NULL

    def s_list(self, value, pvargindex=MISSING, pvargcolumn=0):
        self._own()
        value = default_value(value)
        if pvargindex is not MISSING:
            cells, c = self._row(pvargindex), to_long(pvargcolumn)
            if c < 0:
                raise VbaError(381)
            cells.extend([NULL] * (c + 1 - len(cells)))
            cells[c] = value
            self.rows_changed()
            return
        if not isinstance(value, VbaArray):
            value = VbaArray.from_list([value])
        self._fill([list(r) for r in value.rows()] if value.ndim == 2
                   else [[v] for v in value])

    def _fill(self, rows):
        self.rows, self.index = rows, -1
        self.emptied()
        self.rows_changed()

    def p_column(self, pvargcolumn=MISSING, pvargindex=MISSING):
        if pvargcolumn is MISSING:
            if not self.rows:
                return NULL
            wide = max(map(len, self.rows))
            return VbaArray.from_grid(
                [[r[c] if c < len(r) else NULL for r in self.rows]
                 for c in range(wide)], 0)
        if pvargindex is MISSING:
            if self.index < 0:
                return NULL
            pvargindex = self.index
        return self.p_list(pvargindex, pvargcolumn)

    def s_column(self, value, pvargcolumn=MISSING, pvargindex=MISSING):
        if pvargcolumn is MISSING:
            value = default_value(value)
            if not isinstance(value, VbaArray):
                raise VbaError(13)
            grid = [list(r) for r in value.rows()]
            self._own()
            self._fill([list(r) for r in zip(*grid)])
            return
        self.s_list(value, self.index if pvargindex is MISSING
                    else pvargindex, pvargcolumn)

    # the choice ------------------------------------------------------------
    def _bound(self, row):
        n = self.prop("boundcolumn")
        if n == 0:
            return row
        cells = self.rows[row]
        return cells[n - 1] if n <= len(cells) else NULL

    def _text_column(self) -> int:
        n = self.prop("textcolumn")
        if n > 0:
            return n - 1
        for i, w in enumerate(self.prop("columnwidths").split(";")):
            if _width(w) != 0:      # the first column that shows
                return i
        return 0

    def _find(self, value) -> int:
        """The row whose bound column is *value*, or -1."""
        want = to_str(value)
        for i in range(len(self.rows)):
            v = self._bound(i)
            if v is not NULL and to_str(v) == want:
                return i
        return -1

    def p_listindex(self):
        return self.index

    def s_listindex(self, v):
        self.choose(to_long(v))

    def choose(self, i, user=False):
        if not -1 <= i < len(self.rows):
            raise VbaError(380, "Could not set the ListIndex property. "
                                "Invalid property value.")
        if i == self.index:
            return
        self.index = i
        self.chosen(user)

    def chosen(self, user):
        self.form.notify(self, "value")
        if user:
            self.edited = True
        else:
            self.write_source()
        self.fire("Change")
        self.fire("Click")

    def user_pick(self, index):
        """The user chose row *index*."""
        if self.usable() and not self.prop("locked"):
            self.choose(index, user=True)


def _width(text):
    """A column's width in points; None when it is left to the list."""
    text = text.strip().lower()
    if not text:
        return None
    scale = 1.0
    for unit, k in (("pt", 1.0), ("in", 72.0), ("cm", 72 / 2.54),
                    ('"', 72.0)):
        if text.endswith(unit):
            text, scale = text[:-len(unit)].strip(), k
            break
    try:
        return float(text.replace(",", ".")) * scale
    except ValueError:
        return None


def _cells(rng, heads):
    """(values, texts, headings) of the range a RowSource names."""
    r1, c1, r2, c2 = rng.clipped()
    host, sheet = rng.app.host, rng.sheet
    nr, _nc = host.used_extent(sheet)
    if (r2 - r1) > 5000:                    # A:A: as far as it is used
        r2 = max(min(r2, nr - 1), r1)
    from .excel_range import cell_to_vba
    rows, shown = [], []
    for r in range(r1, r2 + 1):
        row = []
        for c in range(c1, c2 + 1):
            v = host.value(sheet, r, c)
            row.append("" if v is None else cell_to_vba(v))
        rows.append(row)
        shown.append([host.text(sheet, r, c) or ""
                      for c in range(c1, c2 + 1)])
    titles = [host.text(sheet, r1 - 1, c) or "" for c in range(c1, c2 + 1)] \
        if heads and r1 > 0 else []
    return rows, shown, titles


class ListBox(ListControl):
    kind = "ListBox"
    DEFAULTS = {**ListControl.DEFAULTS, "height": 72.0, "multiselect": 0,
                "scrollbars": 3}

    def start(self, item):
        super().start(item)
        self.picked = set()         # MultiSelect: the rows chosen

    def multi(self):
        return self.prop("multiselect") != 0

    def after_set(self, name):
        super().after_set(name)
        if name == "multiselect":
            self.picked = set()
            self.index = -1
            self.form.notify(self, "list")

    def emptied(self):
        self.picked = set()

    def moved(self, at, n):
        keep = {r for r in self.picked if n > 0 or r != at}
        self.picked = {r + n if r >= at else r for r in keep}

    def refresh_rows(self):
        super().refresh_rows()
        self.picked = {r for r in self.picked if r < len(self.rows)}

    def p_value(self):
        if self.multi() or self.index < 0:
            return NULL
        return self._bound(self.index)

    def take(self, v):
        self.index = self._find(default_value(v))

    def s_value(self, v):
        v = default_value(v)
        if self.multi():
            raise VbaError(380, "Could not set the Value property. "
                                "Invalid property value.")
        if v is NULL or to_str(v) == "":
            self.choose(-1)
            return
        i = self._find(v)
        if i < 0:
            raise VbaError(380, "Could not set the Value property. "
                                "Invalid property value.")
        self.choose(i)

    def p_text(self):
        if self.multi() or self.index < 0:
            return ""
        return self.display(self.index, self._text_column())

    def s_text(self, v):
        want = to_str(v).lower()
        c = self._text_column()
        for i in range(len(self.rows)):
            if self.display(i, c).lower() == want:
                self.choose(i)
                return
        raise VbaError(380, "Could not set the Text property. Invalid "
                            "property value.")

    def p_selected(self, pvargindex):
        i = to_long(pvargindex)
        self._row(i)
        return i in self.picked if self.multi() else i == self.index

    def s_selected(self, value, pvargindex):
        i, on = to_long(pvargindex), to_bool(value)
        self._row(i)
        if self.multi():
            self._pick(i, on)
        elif on:
            self.choose(i)
        elif i == self.index:
            self.choose(-1)

    def _pick(self, i, on):
        if on != (i in self.picked):
            (self.picked.add if on else self.picked.discard)(i)
            self.form.notify(self, "value")
            self.fire("Change")

    def choose(self, i, user=False):
        if self.multi():            # only where the focus is
            if not -1 <= i < len(self.rows):
                raise VbaError(380)
            self.index = i
            return
        super().choose(i, user)

    def user_select(self, rows):
        """A MultiSelect list: *rows* are now the chosen ones."""
        rows = set(rows)
        if not self.usable() or self.prop("locked") or rows == self.picked:
            return
        gone = rows ^ self.picked
        self.index = max(gone)
        self.picked = rows
        self.edited = True
        self.fire("Change")


class ComboBox(ListControl):
    """The list of a ListBox under a box one can type in (Style 0) or
    only choose in (Style 2)."""
    kind = "ComboBox"
    DEFAULTS = {**ListControl.DEFAULTS, "autosize": False,
                "autotab": False, "autowordselect": True,
                "dragbehavior": 0, "dropbuttonstyle": 1,
                "enterfieldbehavior": 0, "hideselection": True,
                "listrows": 8, "matchentry": 1, "matchrequired": False,
                "maxlength": 0, "selectionmargin": True, "style": 0,
                "showdropbuttonwhen": 2, "selstart": 0, "sellength": 0}

    def start(self, item):
        super().start(item)
        self.typed = to_str(self.first) if self.first is not None else ""

    def loaded(self):
        super().loaded()
        self._sync()

    def _sync(self):
        if self.index >= 0:
            self.typed = self.display(self.index, self._text_column())

    def emptied(self):
        if self.typed:
            self.typed = ""
            self.form.notify(self, "value")

    def m_clear(self):
        had = self.typed
        super().m_clear()
        if had:
            self.fire("Change")

    def moved(self, at, n):
        if n < 0 and at == self.index:
            self.typed = ""

    def p_value(self):
        if self.index >= 0:
            return self._bound(self.index)
        return self.typed

    def take(self, v):
        self._put(v)

    def _put(self, v):
        v = default_value(v)
        text = "" if v is NULL else to_str(v)
        self.index = self._find(v) if v is not NULL else -1
        if self.index < 0:
            self.index = self._match(text)
        self.typed = text
        self._sync()

    def _match(self, text) -> int:
        """The row that shows *text*, or -1."""
        c = self._text_column()
        low = text.lower()
        for i in range(len(self.rows)) if low else ():
            if self.display(i, c).lower() == low:
                return i
        return -1

    def _assign(self, i, text, user=False):
        """Row *i* is chosen, or *text* typed that is in no row."""
        if i == self.index and text == self.typed:
            return
        picked = i != self.index and i >= 0
        self.index, self.typed = i, text
        self._sync()
        self.form.notify(self, "value")
        if user:
            self.edited = True
        else:
            self.write_source()
        self.fire("Change")
        if picked:
            self.fire("Click")

    def s_value(self, v):
        v = default_value(v)
        text = "" if v is NULL else to_str(v)
        i = self._find(v) if text else -1
        if i < 0:
            i = self._match(text)
        if i < 0 and text and self.prop("style") == 2:
            raise VbaError(380, "Could not set the Value property. "
                                "Invalid property value.")
        self._assign(i, text)

    def p_text(self):
        return self.typed

    def s_text(self, v):
        text = to_str(v)
        i = self._match(text)
        if i < 0 and text and self.prop("style") == 2:
            raise VbaError(380, "Could not set the Text property. Invalid "
                                "property value.")
        self._assign(i, text)

    def choose(self, i, user=False):
        if not -1 <= i < len(self.rows):
            raise VbaError(380, "Could not set the ListIndex property. "
                                "Invalid property value.")
        if i != self.index:
            self._assign(i, "", user)

    def p_matchfound(self):
        return self.index >= 0

    def m_dropdown(self):
        self.fire("DropButtonClick")
        self.form.notify(self, "dropdown")

    def commit(self):
        if self.edited and self.prop("matchrequired") and self.typed and \
                self.index < 0:
            return False            # Excel: "Invalid property value"
        return super().commit()

    def user_text(self, text):
        if self.usable() and not self.prop("locked") and \
                self.prop("style") == 0:
            self._assign(self._match(text), text, user=True)

    _selection = TextBox._selection
    _select = TextBox._select
    p_selstart, s_selstart = TextBox.p_selstart, TextBox.s_selstart
    p_sellength, s_sellength = TextBox.p_sellength, TextBox.s_sellength
    p_seltext, s_seltext = TextBox.p_seltext, TextBox.s_seltext
    p_textlength = TextBox.p_textlength


# ── containers ───────────────────────────────────────────────────────
class Box(Container, Control):
    takes_focus = False
    DEFAULTS = {**Control.DEFAULTS, "caption": "", "scrollbars": 0,
                "keepscrollbarsvisible": 3, "scrollheight": 0.0,
                "scrollwidth": 0.0, "scrollleft": 0.0, "scrolltop": 0.0,
                "zoom": 100, "cycle": 0, "picture": NOTHING,
                "picturealignment": 2, "picturesizemode": 0,
                "picturetiling": False}
    DEFAULT_MEMBER = "controls"

    def start(self, item):
        self.children = []
        for child in item.children:
            c = make_control(self.form, self, child)
            self.children.append(c)

    walk = Container.walk

    def p_controls(self, index=MISSING):
        coll = Controls(self)
        return coll if index is MISSING else coll.default_get([index])

    def p_activecontrol(self):
        a = self.form.active
        return a if a in list(self.walk()) else NOTHING

    def p_insidewidth(self):
        return max(self.prop("width") - 3, 0.0)

    def p_insideheight(self):
        return max(self.prop("height") - 9, 0.0)

    def m_repaint(self):
        self.form.m_repaint()

    def get_member(self, name, args=(), kwargs=None):
        if not self.has_member(name):       # Frame1.TextBox1
            for c in self.children:
                if c.name.lower() == name:
                    return c.default_get(tuple(args)) if args else c
        return super().get_member(name, args, kwargs)


class Frame(Box):
    kind = "Frame"
    DEFAULTS = {**Box.DEFAULTS, "bordercolor": BUTTON_TEXT,
                "borderstyle": 0, "specialeffect": 3}


class Page(Box):
    kind = "Page"
    DEFAULTS = {**Box.DEFAULTS, "accelerator": "", "transitioneffect": 0,
                "transitionperiod": 0}

    def p_index(self):
        return self.parent.children.index(self)

    def s_index(self, v):
        kids = self.parent.children
        kids.remove(self)
        kids.insert(to_long(v), self)
        self.form.notify(self.parent, "pages")


class Pages(VbaObject):
    """``MultiPage1.Pages`` and ``TabStrip1.Tabs``: 0-based."""

    def __init__(self, owner, items, word):
        self.owner, self.items, self.word = owner, items, word

    def type_name(self):
        return self.word + "s"

    def p_count(self):
        return len(self.items)

    def _at(self, index):
        index = default_value(index)
        if isinstance(index, str):
            for i, p in enumerate(self.items):
                if p.name.lower() == index.lower():
                    return i
            raise VbaError(-2147024809, "Could not find the specified "
                                        "object.")
        i = to_long(index)
        if not 0 <= i < len(self.items):
            raise VbaError(-2147024809, "Invalid argument.")
        return i

    def m_item(self, index):
        return self.items[self._at(index)]

    def default_get(self, args=()):
        return self.m_item(args[0]) if args else self

    def iterate(self):
        return list(self.items)

    def m_add(self, bstrname=MISSING, bstrcaption=MISSING,
              lindex=MISSING):
        n = len(self.items) + 1
        taken = {p.name.lower() for p in self.items}
        while f"{self.word}{n}".lower() in taken:
            n += 1
        name = f"{self.word}{n}" if bstrname is MISSING else \
            to_str(bstrname)
        caption = name if bstrcaption is MISSING else to_str(bstrcaption)
        new = self.owner.new_page(name, caption)
        at = len(self.items) if lindex is MISSING else to_long(lindex)
        self.items.insert(at, new)
        if self.owner.value < 0:
            self.owner.value = 0
        self.owner.form.notify(self.owner, "pages")
        return new

    def m_remove(self, index):
        i = self._at(index)
        gone = self.items.pop(i)
        for c in getattr(gone, "walk", lambda: ())():
            self.owner.form.named.pop(c.name.lower(), None)
        o = self.owner
        if o.value > i or o.value >= len(self.items):
            o.value = len(self.items) - 1 if o.value >= len(self.items) \
                else o.value - 1
        o.form.notify(o, "pages")

    def m_clear(self):
        while self.items:
            self.m_remove(0)


class Paged(Control):
    """MultiPage and TabStrip: the value is the page in front."""
    takes_focus = False
    DEFAULTS = {**Control.DEFAULTS, "multirow": False, "style": 0,
                "taborientation": 0, "tabfixedheight": 0.0,
                "tabfixedwidth": 0.0}

    def pages(self):
        raise NotImplementedError

    def default_get(self, args=()):         # MultiPage1(0): a page
        if not args:
            return self.value
        return Pages(self, self.pages(), "Page").m_item(args[0])

    def front(self):
        kids = self.pages()
        return kids[self.value] if 0 <= self.value < len(kids) else self

    def p_value(self):
        return self.value

    def s_value(self, v):
        self.turn(to_long(v))

    def p_selecteditem(self):
        got = self.front()
        return NOTHING if got is self else got

    def turn(self, i):
        if not 0 <= i < len(self.pages()):
            raise VbaError(380, "Could not set the Value property. "
                                "Invalid property value.")
        if i != self.value:
            self.value = i
            self.form.notify(self, "value")
            self.fire("Change")

    def user_page(self, i):
        """The user clicked tab *i*."""
        if self.usable():
            self.turn(i)
            self.fire("Click", i)


class MultiPage(Container, Paged):
    kind = "MultiPage"
    walk = Container.walk

    def start(self, item):
        self.children = [make_control(self.form, self, c)
                         for c in item.children]
        for c in self.children:
            c.parent = self
        n = item.props.get("value", 0)
        self.value = n if 0 <= n < len(self.children) else \
            (0 if self.children else -1)

    def pages(self):
        return self.children

    def new_page(self, name, caption):
        return make_control(self.form, self,
                            Item("Page", name, {"caption": caption}))

    def p_pages(self, index=MISSING):
        coll = Pages(self, self.children, "Page")
        return coll if index is MISSING else coll.m_item(index)

    def get_member(self, name, args=(), kwargs=None):
        if not self.has_member(name):       # MultiPage1.Page2
            for p in self.children:
                if p.name.lower() == name:
                    return p
        return super().get_member(name, args, kwargs)


class Tab(Properties):
    kind = "Tab"
    DEFAULTS = {"caption": "", "controltiptext": "", "tag": "",
                "accelerator": "", "visible": True, "enabled": True}

    def __init__(self, strip, props):
        self.strip, self.form = strip, strip.form
        self.name = props.get("name", "Tab1")
        self.font = {}
        self.props = {k: v for k, v in props.items() if k in self.DEFAULTS}

    def type_name(self):
        return "Tab"

    def put(self, name, value):
        self.props[name] = value
        self.form.notify(self.strip, "pages")

    def prop(self, name):
        return self.props.get(name, self.DEFAULTS.get(name, EMPTY))

    def p_name(self):
        return self.name

    def p_index(self):
        return self.strip.tabs.index(self)


class TabStrip(Paged):
    kind = "TabStrip"

    def start(self, item):
        self.tabs = [Tab(self, t) for t in item.props.get("tabs") or
                     [{"name": "Tab1", "caption": "Tab1"},
                      {"name": "Tab2", "caption": "Tab2"}]]
        n = item.props.get("value", 0)
        self.value = n if 0 <= n < len(self.tabs) else 0

    def pages(self):
        return self.tabs

    def new_page(self, name, caption):
        return Tab(self, {"name": name, "caption": caption})

    def p_tabs(self, index=MISSING):
        coll = Pages(self, self.tabs, "Tab")
        return coll if index is MISSING else coll.m_item(index)


class Unknown(Control):
    """A control from another library (a calendar, a media player): its
    place is kept, what code sets on it is remembered."""
    kind = "Unknown"
    takes_focus = False

    def type_name(self):
        return "Object"

    def start(self, item):
        self.extra = {}

    def get_member(self, name, args=(), kwargs=None):
        if self.has_member(name):
            return super().get_member(name, args, kwargs)
        return self.extra.get(name, EMPTY)

    def set_member(self, name, args, value):
        if self.has_member(name):
            super().set_member(name, args, value)
        else:
            self.extra[name] = value


KINDS = {c.kind.lower(): c for c in (
    Label, TextBox, CommandButton, CheckBox, OptionButton, ToggleButton,
    ListBox, ComboBox, Frame, Page, MultiPage, TabStrip, SpinButton,
    ScrollBar, Image, RefEdit)}

#: the size Controls.Add gives (points)
SIZES = {"CommandButton": (72.0, 24.0), "CheckBox": (108.0, 18.0),
         "OptionButton": (108.0, 18.0), "ToggleButton": (72.0, 24.0),
         "ListBox": (72.0, 72.0), "Frame": (144.0, 72.0),
         "MultiPage": (150.0, 100.0), "TabStrip": (150.0, 100.0),
         "SpinButton": (12.75, 25.5), "ScrollBar": (12.75, 63.75),
         "Image": (72.0, 72.0)}


def make_control(form, parent, item: Item) -> Control:
    return KINDS.get(item.kind.lower(), Unknown)(form, parent, item)


__all__ = ["Control", "Controls", "Container", "Properties", "ReturnValue",
           "Font", "make_control", "KINDS"]
