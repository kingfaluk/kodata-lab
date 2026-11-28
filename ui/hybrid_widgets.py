"""CTk controls plus the few ttkbootstrap primitives with no CTk peer."""
import tkinter as _tk
from ttkbootstrap import DateEntry
from ttkbootstrap import Scrollbar

from ui.ctk_compat import Button, Checkbutton, Combobox, Radiobutton


def __getattr__(name):
    # Preserve access to any rare legacy widget until its screen is revisited.
    import ttkbootstrap
    return getattr(ttkbootstrap, name)
