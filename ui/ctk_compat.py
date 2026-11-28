"""CustomTkinter-backed compatibility widgets for the staged UI migration.

Legacy Lab screens used Tk's ``bg``/``fg`` vocabulary extensively. These
adapters render their common containers and controls as real CTk widgets while
accepting the old option names. Native Tk remains available through module
fallback for Canvas, Text, Listbox, Menu, and variables, for which CTk has no
equivalent.
"""
from __future__ import annotations

import tkinter as _tk
import customtkinter as _ctk


_LIGHT_PAGE_COLORS = {
    "#f0f4f8", "#f4f6fb", "#f8fafc", "#f1f5f9", "#fafafa",
}
_LIGHT_CARD_COLORS = {
    "#ffffff", "white", "#fff",
}
_MUTED_TEXT_COLORS = {
    "#475569", "#64748b", "#94a3b8", "#6b7280", "#9ca3af",
}
_PRIMARY_TEXT_COLORS = {
    "#000000", "black", "#0f172a", "#111827", "#1e293b", "#334155",
}


def _theme_color(value, *, text_color=False):
    """Convert legacy fixed light colors into CTk light/dark color pairs."""
    if not isinstance(value, str):
        return value
    normalized = value.lower()
    if text_color and normalized in (_MUTED_TEXT_COLORS | _PRIMARY_TEXT_COLORS):
        # Strong black in light mode and readable white in dark mode.
        return ("#0f172a", "#eef2ff")
    if normalized in _LIGHT_CARD_COLORS:
        return ("#ffffff", "#0e1828")
    if normalized in _LIGHT_PAGE_COLORS:
        return ("#f4f6fb", "#080f1e")
    return value


def _readable_font(value):
    """Raise small legacy fonts to a readable, bold application minimum."""
    if not isinstance(value, (tuple, list)) or len(value) < 2:
        return value
    family = value[0]
    try:
        size = max(12, int(value[1]))
    except (TypeError, ValueError):
        return value
    if "emoji" in str(family).lower():
        return (family, size, *value[2:])
    styles = [str(part) for part in value[2:]]
    if not any("bold" in part.lower() for part in styles):
        styles.append("bold")
    return (family, size, *styles)


def __getattr__(name):
    return getattr(_tk, name)


def _mapped(options, *, text=False):
    kw = dict(options)
    if "bg" in kw:
        kw["fg_color"] = kw.pop("bg")
    if text and "fg" in kw:
        kw["text_color"] = kw.pop("fg")
    if "fg_color" in kw:
        kw["fg_color"] = _theme_color(kw["fg_color"])
    if "text_color" in kw:
        kw["text_color"] = _theme_color(kw["text_color"], text_color=True)
    if text and "text" in kw:
        try:
            from ui.i18n import translate
            kw["text"] = translate(kw["text"])
        except Exception:
            pass
    if "font" in kw:
        kw["font"] = _readable_font(kw["font"])
    for key in (
        "relief", "bd", "borderwidth", "highlightthickness",
        "highlightbackground", "highlightcolor", "activebackground",
        "activeforeground", "insertbackground", "selectbackground",
        "selectforeground", "padx", "pady",
        "bootstyle",
    ):
        kw.pop(key, None)
    return kw


class _ConfigMixin:
    _text_widget = False

    def configure(self, cnf=None, **kw):
        if cnf:
            kw.update(cnf)
        return super().configure(**_mapped(kw, text=self._text_widget))

    config = configure


class Frame(_ConfigMixin, _ctk.CTkFrame):
    def __init__(self, master=None, **kw):
        kw.setdefault("corner_radius", 0)
        super().__init__(master, **_mapped(kw))


class Label(_ConfigMixin, _ctk.CTkLabel):
    _text_widget = True

    def __init__(self, master=None, **kw):
        kw.setdefault("corner_radius", 0)
        super().__init__(master, **_mapped(kw, text=True))


class Button(_ConfigMixin, _ctk.CTkButton):
    _text_widget = True

    def __init__(self, master=None, **kw):
        kw.setdefault("corner_radius", 9)
        super().__init__(master, **_mapped(kw, text=True))


class Entry(_ConfigMixin, _ctk.CTkEntry):
    _text_widget = True

    def __init__(self, master=None, **kw):
        kw.setdefault("corner_radius", 9)
        super().__init__(master, **_mapped(kw, text=True))


class Toplevel(_ConfigMixin, _ctk.CTkToplevel):
    def __init__(self, master=None, **kw):
        super().__init__(master, **_mapped(kw))


class Checkbutton(_ConfigMixin, _ctk.CTkCheckBox):
    _text_widget = True

    def __init__(self, master=None, **kw):
        super().__init__(master, **_mapped(kw, text=True))


class Radiobutton(_ConfigMixin, _ctk.CTkRadioButton):
    _text_widget = True

    def __init__(self, master=None, **kw):
        super().__init__(master, **_mapped(kw, text=True))


class Combobox(_ConfigMixin, _ctk.CTkComboBox):
    _text_widget = True

    def __init__(self, master=None, **kw):
        kw.setdefault("corner_radius", 9)
        super().__init__(master, **_mapped(kw, text=True))


def _native_color(value, *, text_color=False):
    """Resolve a theme pair to the active color required by native Tk."""
    themed = _theme_color(value, text_color=text_color)
    if isinstance(themed, (tuple, list)):
        return themed[1] if _ctk.get_appearance_mode() == "Dark" else themed[0]
    return themed


def _native_mapped(options, *, text=False):
    kw = dict(options)
    for key in ("bg", "background"):
        if key in kw:
            kw[key] = _native_color(kw[key])
    if text:
        for key in ("fg", "foreground"):
            if key in kw:
                kw[key] = _native_color(kw[key], text_color=True)
    if "font" in kw:
        kw["font"] = _readable_font(kw["font"])
    return kw


class _NativeThemeMixin:
    _text_widget = False

    def configure(self, cnf=None, **kw):
        if cnf:
            kw.update(cnf)
        return super().configure(**_native_mapped(kw, text=self._text_widget))

    config = configure


class Canvas(_NativeThemeMixin, _tk.Canvas):
    def __init__(self, master=None, **kw):
        super().__init__(master, **_native_mapped(kw))

    def create_text(self, *args, **kw):
        if "fill" in kw:
            kw["fill"] = _native_color(kw["fill"], text_color=True)
        if "font" in kw:
            kw["font"] = _readable_font(kw["font"])
        return super().create_text(*args, **kw)


class Text(_NativeThemeMixin, _tk.Text):
    _text_widget = True

    def __init__(self, master=None, **kw):
        kw.setdefault("insertbackground", "#eef2ff"
                      if _ctk.get_appearance_mode() == "Dark" else "#0f172a")
        super().__init__(master, **_native_mapped(kw, text=True))


class Listbox(_NativeThemeMixin, _tk.Listbox):
    _text_widget = True

    def __init__(self, master=None, **kw):
        super().__init__(master, **_native_mapped(kw, text=True))


CTkFont = _ctk.CTkFont

# Explicitly expose the most-used native controls and values. Everything else
# is supplied lazily by __getattr__ above.
Scrollbar = _tk.Scrollbar
Menu = _tk.Menu
StringVar = _tk.StringVar
BooleanVar = _tk.BooleanVar
IntVar = _tk.IntVar
