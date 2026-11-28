"""
main_app.py
===========
Post-login application shell: dark sidebar navigation + swappable content
area. Dashboard is the default screen shown right after sign-in.
"""

import json
import sys
import tkinter as tk
import customtkinter as ctk
from pathlib import Path
from tkinter.constants import *
from tkinter import messagebox

from data_service import auth
from permissions import can_access
from modules import is_dentistry_enabled
from ui import theme
from version import __version__
from updater import maybe_show_update_dialog
from ui.i18n import (
    LANGUAGE_NAMES, get_language, set_language, translate, localize_tree,
)
from ui import prefs

C = {
    "sidebar_bg": "#0F172A",
    "sidebar_hi": "#1E293B",
    "sidebar_fg": "#94A3B8",
    "sidebar_fg_active": "#FFFFFF",
    "accent":     "#00C896",
    "accent_dk":  "#009970",
    "border":     "#1E293B",
    "bg":         "#F0F4F8",
    "white":      "#FFFFFF",
    "red":        "#FF4757",
    "red_lt":     "#FFF0F0",
}

NAV_ITEMS = [
    ("dashboard", "🏠", "Dashboard"),
    ("patients",  "👤", "Patients"),
    ("orders",    "🧾", "Test Orders"),
    ("dental",    "🦷", "Dentistry"),
    ("results",   "🔬", "Results"),
    ("payments",  "💳", "Payments"),
    ("reports",   "📊", "Reports"),
    ("accounting","📒", "Accounting"),
    ("tests",     "🧪", "Catalogue"),
    ("staff",     "👥", "Staff"),
    ("settings",  "⚙",  "Settings"),
    ("payroll",   "$", "Payroll"),
    ("ai",        "AI", "AI Assistant"),
    ("whatsapp",  "WA", "WhatsApp"),
]


class MainApp(ctk.CTkToplevel):

    def __init__(self, master=None, db=None):
        super().__init__(master)
        self._db = db
        self._screens = {}
        self._active_key = None

        product = "Dentistry" if is_dentistry_enabled() else "Laboratory"
        self.title(f"KODATA {product} v{__version__}")
        self.minsize(850, 620)
        self.geometry("1400x900")
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.configure(fg_color=theme.page_bg())

        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_content_area()

        # Land on the first nav item this role can actually access — usually
        # "dashboard", but e.g. receptionist has no dashboard access at all,
        # so they land on "patients" (the next item in NAV_ITEMS) instead.
        role = (auth.user or {}).get("role", "")
        default_key = next(
            (k for k, _, _ in NAV_ITEMS if self._nav_visible(role, k)), "dashboard")
        self._switch(default_key)
        self._center()
        self.lift()
        self.focus_force()
        self.after(1000, lambda: maybe_show_update_dialog(self))
        self.bind("<Configure>", self._apply_responsive_shell)

    # ─────────────────────────────────────────────────────────────────────────
    #  SIDEBAR
    # ─────────────────────────────────────────────────────────────────────────
    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=theme.SIDEBAR_BG,
                            width=theme.SIDEBAR_WIDTH, corner_radius=0)
        self._sidebar = side
        side.grid(row=0, column=0, sticky=NS)
        side.grid_propagate(False)

        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill=X, pady=(22, 18), padx=20)
        ctk.CTkLabel(brand, text="🧪", font=("Segoe UI Emoji", 22),
                     text_color=theme.COLOR_SUCCESS).pack(side=LEFT)
        title_col = ctk.CTkFrame(brand, fg_color="transparent")
        self._brand_title_col = title_col
        title_col.pack(side=LEFT, padx=(8, 0))
        ctk.CTkLabel(title_col, text="Kodata ltd", font=theme.font_bold(13),
                     text_color=theme.SIDEBAR_FG).pack(anchor=W)
        product_name = "Dentistry Management" if is_dentistry_enabled() else "Lab Management"
        ctk.CTkLabel(title_col, text=product_name, font=theme.font_normal(9),
                     text_color=theme.SIDEBAR_MUTED).pack(anchor=W)
        ctk.CTkLabel(title_col, text=f"Version {__version__}", font=theme.font_normal(8),
                     text_color=theme.SIDEBAR_MUTED).pack(anchor=W)

        ctk.CTkFrame(side, fg_color="#1c2740", height=1,
                     corner_radius=0).pack(fill=X, padx=20, pady=(0, 10))

        self._nav_btns = {}
        self._nav_wrap = ctk.CTkScrollableFrame(
            side, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=theme.SIDEBAR_HOVER,
            scrollbar_button_hover_color=theme.SIDEBAR_SEL_BG)
        self._nav_wrap.pack(fill=BOTH, expand=True)
        self._build_nav_items()

        # ── Footer: user + logout ───────────────────────────────────────────
        foot = ctk.CTkFrame(side, fg_color="transparent")
        self._sidebar_footer = foot
        foot.pack(side=BOTTOM, fill=X, pady=16, padx=16)
        ctk.CTkFrame(side, fg_color="#1c2740", height=1,
                     corner_radius=0).pack(side=BOTTOM, fill=X, padx=20, pady=(0, 10))

        user = auth.user or {}
        ctk.CTkLabel(foot, text=f"👤 {user.get('username', 'User')}",
                     font=theme.font_bold(10), text_color=theme.SIDEBAR_FG).pack(anchor=W)
        ctk.CTkLabel(foot, text=(user.get("role", "") or "").replace("_", " ").title(),
                     font=theme.font_normal(9), text_color=theme.SIDEBAR_MUTED).pack(anchor=W, pady=(0, 8))

        ctk.CTkButton(foot, text="⏻  Log Out", command=self._logout,
                      fg_color="transparent", hover_color=theme.SIDEBAR_HOVER,
                      text_color=theme.COLOR_DANGER, border_width=1,
                      border_color=theme.COLOR_DANGER, height=34,
                      corner_radius=theme.RADIUS_SMALL,
                      font=theme.font_bold(10)).pack(fill=X)

        self._theme_button = ctk.CTkButton(
            foot,
            text="Light Mode" if prefs.get_theme() == "dark" else "Dark Mode",
            command=self._toggle_theme, fg_color=theme.SIDEBAR_HOVER,
            hover_color=theme.SIDEBAR_SEL_BG, text_color=theme.SIDEBAR_FG,
            height=30, anchor="w",
        )
        self._theme_button.pack(fill=X, pady=(6, 0))

        self._language_var = tk.StringVar(
            value=LANGUAGE_NAMES.get(get_language(), "English"))
        ctk.CTkOptionMenu(
            foot, values=list(LANGUAGE_NAMES.values()),
            variable=self._language_var, command=self._change_language,
            height=30, fg_color=theme.SIDEBAR_SEL_BG,
            button_color=theme.SIDEBAR_SEL_BG,
            button_hover_color=theme.COLOR_SUCCESS,
        ).pack(fill=X, pady=(6, 0))

    def _toggle_theme(self):
        dark = prefs.get_theme() != "dark"
        prefs.set_theme("dark" if dark else "light")
        ctk.set_appearance_mode("dark" if dark else "light")
        self._theme_button.configure(text="Light Mode" if dark else "Dark Mode")
        for frame in self._screens.values():
            frame.destroy()
        self._screens = {}
        active = self._active_key
        self._active_key = None
        if active:
            self._switch(active)

    def _change_language(self, display_name):
        code = next(
            (key for key, name in LANGUAGE_NAMES.items() if name == display_name),
            "en",
        )
        set_language(code)
        for frame in self._screens.values():
            frame.destroy()
        self._screens = {}
        active = self._active_key
        self._active_key = None
        self.refresh_sidebar()
        if active:
            self._switch(active)

    def _apply_responsive_shell(self, event=None):
        if event is not None and event.widget is not self:
            return
        compact = self.winfo_width() < 1050
        if getattr(self, "_sidebar_compact", None) == compact:
            return
        self._sidebar_compact = compact
        self._sidebar.configure(width=76 if compact else theme.SIDEBAR_WIDTH)
        if compact:
            self._brand_title_col.pack_forget()
            self._sidebar_footer.pack_forget()
        else:
            self._brand_title_col.pack(side=LEFT, padx=(8, 0))
            self._sidebar_footer.pack(side=BOTTOM, fill=X, pady=16, padx=16)
        for key, icon, label in NAV_ITEMS:
            button = self._nav_btns.get(key)
            if button:
                button.configure(
                    text=icon if compact else f"{icon}   {translate(label)}",
                    anchor="center" if compact else "w")

    def _nav_visible(self, role, key):
        """Combines role permissions with admin-controlled module toggles
        (see modules.py / ui/settings.py Modules tab) — Dentistry's nav
        entry only shows when both allow it."""
        root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
        try:
            product = json.loads((root / "config.json").read_text(encoding="utf-8")).get("product", "lab")
        except (OSError, ValueError):
            product = "lab"
        if product == "dentistry" and key in {"dashboard", "orders", "results", "payments", "tests"}:
            return False
        if key == "dental" and not is_dentistry_enabled():
            return False
        return can_access(role, key)

    def _build_nav_items(self):
        role = (auth.user or {}).get("role", "")
        for key, icon, label in NAV_ITEMS:
            if not self._nav_visible(role, key):
                continue
            btn = ctk.CTkButton(
                self._nav_wrap, text=f"{icon}   {translate(label)}",
                command=lambda k=key: self._switch(k), anchor="w",
                fg_color="transparent", hover_color=theme.SIDEBAR_HOVER,
                text_color=theme.SIDEBAR_MUTED, height=40,
                corner_radius=theme.RADIUS_SMALL,
                font=theme.font_normal(11),
            )
            btn.pack(fill=X, padx=12, pady=2)
            self._nav_btns[key] = btn

    def refresh_sidebar(self):
        """Rebuilds the sidebar nav so a module toggle flipped in Settings
        (see ui/settings.py _tab_modules) takes effect immediately, with no
        app restart needed."""
        for w in self._nav_wrap.winfo_children():
            w.destroy()
        self._nav_btns = {}
        self._build_nav_items()

        role = (auth.user or {}).get("role", "")
        if self._active_key and not self._nav_visible(role, self._active_key):
            # The screen the user was on just got switched off (e.g.
            # Dentistry disabled while standing on it) — bounce to whatever
            # they can still see.
            self._active_key = None
            default_key = next(
                (k for k, _, _ in NAV_ITEMS if self._nav_visible(role, k)), "dashboard")
            self._switch(default_key)
        else:
            self._set_nav_active(self._active_key)

    def _set_nav_active(self, active_key):
        for key, btn in self._nav_btns.items():
            active = key == active_key
            btn.configure(
                fg_color=theme.SIDEBAR_SEL_BG if active else "transparent",
                text_color=theme.SIDEBAR_FG if active else theme.SIDEBAR_MUTED,
                font=theme.font_bold(11) if active else theme.font_normal(11),
            )

    # ─────────────────────────────────────────────────────────────────────────
    #  CONTENT AREA
    # ─────────────────────────────────────────────────────────────────────────
    def _build_content_area(self):
        self.content = ctk.CTkFrame(self, fg_color=theme.page_bg(), corner_radius=0)
        self.content.grid(row=0, column=1, sticky=NSEW)
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)

    def _switch(self, key):
        role = (auth.user or {}).get("role", "")
        if not self._nav_visible(role, key):
            messagebox.showwarning(
                "Access Restricted",
                "Your role doesn't have permission to view this section.",
                parent=self)
            return
        if key == self._active_key:
            return
        self._set_nav_active(key)
        self._active_key = key

        for frame in self._screens.values():
            frame.grid_forget()

        if key not in self._screens:
            screen_cls = self._screen_class(key)
            try:
                frame = screen_cls(self.content, db=self._db)
            except Exception as e:
                messagebox.showerror("Screen Error",
                                     f"Could not load this section:\n{e}",
                                     parent=self)
                return
            self._screens[key] = frame
        else:
            # Screens are constructed once and reused for the rest of the
            # session — without this, a record added on another tab (e.g. a
            # new patient, or a new inventory item) wouldn't show up here
            # until the app was restarted, since each screen's data was only
            # ever loaded once at construction time. Every screen has its
            # own reload method, but the name isn't consistent (_load,
            # _load_all_data, _load_data, _load_raw_data), so try each known
            # convention. accounting/dental have none of these — they
            # refresh by re-running their currently active sub-tab instead,
            # which already rebuilds that tab's content fresh from the DB.
            frame = self._screens[key]
            for method_name in ("_load", "_load_all_data", "_load_data", "_load_raw_data"):
                reload_fn = getattr(frame, method_name, None)
                if callable(reload_fn):
                    try:
                        reload_fn()
                    except Exception:
                        pass
                    break
            else:
                if hasattr(frame, "_switch_tab") and hasattr(frame, "_active_tab"):
                    try:
                        frame._switch_tab(frame._active_tab)
                    except Exception:
                        pass

        localize_tree(self._screens[key])
        self._screens[key].grid(row=0, column=0, sticky=NSEW)

    def _screen_class(self, key):
        if key == "dashboard":
            from ui.dashboard import DashboardScreen
            return DashboardScreen
        if key == "patients":
            from ui.patients import PatientsScreen
            return PatientsScreen
        if key == "orders":
            from ui.orders import OrdersScreen
            return OrdersScreen
        if key == "dental":
            from ui.dental import DentalScreen
            return DentalScreen
        if key == "results":
            from ui.results import ResultsScreen
            return ResultsScreen
        if key == "payments":
            from ui.payments import PaymentsScreen
            return PaymentsScreen
        if key == "reports":
            from ui.reports import ReportsScreen
            return ReportsScreen
        if key == "accounting":
            from ui.accounting import AccountingScreen
            return AccountingScreen
        if key == "tests":
            from ui.tests import TestsScreen
            return TestsScreen
        if key == "staff":
            from ui.staff import StaffScreen
            return StaffScreen
        if key == "payroll":
            from ui.payroll import PayrollScreen
            return PayrollScreen
        if key == "settings":
            from ui.settings import SettingsScreen
            return SettingsScreen
        if key == "ai":
            from ui.coming_soon import AIAssistantScreen
            return AIAssistantScreen
        if key == "whatsapp":
            from ui.coming_soon import WhatsAppScreen
            return WhatsAppScreen
        raise ValueError(f"Unknown screen: {key}")

    # ─────────────────────────────────────────────────────────────────────────
    #  LIFECYCLE
    # ─────────────────────────────────────────────────────────────────────────
    def _logout(self):
        if not messagebox.askyesno("Log Out", "Are you sure you want to log out?", parent=self):
            return
        auth.logout()
        master = self.master
        self.destroy()
        from login_screen import LoginScreen
        LoginScreen(master)

    def _on_close(self):
        if messagebox.askyesno("Exit", "Exit Kodata ltd?", parent=self):
            try:
                self.master.destroy()
            except Exception:
                pass

    def _center(self):
        self.update_idletasks()
        w, h = 1400, 900
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
