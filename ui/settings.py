"""
ui/settings.py  —  Kodata ltd System Settings
==========================================
Tabs:
  1. Organization  — lab name, logo, contact, reg no
  2. License       — current license info, expiry, machine count
  3. Preferences   — currency, date format, result flags
  4. Security      — change own password, session timeout
  5. Report        — technician name/title + stamp image (offline). Signatures
                     are always handwritten, never uploaded.
  6. About         — version, credits, system info
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox, filedialog
from datetime import datetime, date
import hashlib, platform, sqlite3

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

from data_service import auth
from database.db import DB_NAME
from modules import is_dentistry_enabled, set_dentistry_enabled
from version import __version__
from backup_service import create_backup, load_settings as load_backup_settings, save_settings as save_backup_settings

# ── PALETTE ────────────────────────────────────────────────────────────────────
C = {
    "bg":         "#F0F4F8",
    "white":      "#FFFFFF",
    "border":     "#E2E8F0",
    "accent":     "#00C896",
    "accent_dk":  "#009970",
    "accent_lt":  "#E6FAF4",
    "blue":       "#0066FF",
    "blue_lt":    "#EBF2FF",
    "red":        "#FF4757",
    "red_lt":     "#FFF0F0",
    "gold":       "#FFB800",
    "gold_lt":    "#FFFBEB",
    "purple":     "#7C3AED",
    "purple_lt":  "#EDE9FE",
    "label":      "#0F172A",
    "sub":        "#475569",
    "hint":       "#94A3B8",
    "row_alt":    "#F8FAFC",
    "header_bg":  "#0F172A",
    "input_br":   "#CBD5E0",
    "input_foc":  "#00C896",
    "error":      "#FF4757",
    "success":    "#00C896",
    "section_bg": "#F8FAFC",
    "tab_active": "#00C896",
    "tab_bg":     "#E2E8F0",
}

CURRENCIES   = ["UGX", "KES", "TZS", "USD", "GBP", "EUR"]
DATE_FORMATS = ["%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y"]

TABS = [
    ("🏥", "Organization"),
    ("🔑", "License"),
    ("⚙",  "Preferences"),
    ("🔒", "Security"),
    ("📝", "Report"),
    ("ℹ",  "About"),
    ("🧩", "Modules"),
    ("DB", "Backup"),
]


class SettingsScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db         = db
        self._org        = {}
        self._dental_org = {}
        self._org_app_type = "lab"   # "lab" | "dental" — which org identity the Organization tab is editing
        self._license    = {}
        self._logo_path  = None
        self._logo_img   = None
        self._active_tab = 0

        # report stamp image path (persisted across tab switches) — there's
        # no signature path: signatures are always handwritten, never uploaded.
        self._rep_stamp_path = ""
        self._rep_stamp_img  = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build()
        self._load_data()

    # ─────────────────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ─────────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_content_area()
        self._build_tab_bar()

    # ── TOP BAR ──────────────────────────────────────────────────────────────
    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"],
                       highlightthickness=1)
        top.grid(row=0, column=0, sticky=EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT, fill=X, expand=True)

        tk.Label(left, text="System Settings",
                 font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left,
                 text="Configure your lab system, license and preferences",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)
        tk.Button(
            inner, text="Backup Schedule", command=lambda: self._switch_tab(7),
            font=("Segoe UI", 10, "bold"), bg=C["blue"], fg=C["white"],
            activebackground=C["accent_dk"], activeforeground=C["white"],
            relief=FLAT, bd=0, padx=16, pady=8, cursor="hand2",
        ).pack(side=RIGHT)

    # ── TAB BAR ──────────────────────────────────────────────────────────────
    def _build_tab_bar(self):
        wrap = tk.Frame(self, bg=C["white"],
                        highlightbackground=C["border"],
                        highlightthickness=1)
        wrap.grid(row=1, column=0, sticky=EW, padx=24, pady=(16, 0))

        self._tab_btns   = []
        self._tab_unders = []

        for i, (icon, label) in enumerate(TABS):
            col = tk.Frame(wrap, bg=C["white"])
            col.pack(side=LEFT)

            btn = tk.Label(
                col,
                text=f"  {icon}  {label}  ",
                font=("Segoe UI", 10),
                bg=C["white"], fg=C["hint"],
                padx=6, pady=11,
                cursor="hand2"
            )
            btn.pack()
            btn.bind("<Button-1>", lambda e, idx=i: self._switch_tab(idx))

            under = tk.Frame(col, bg=C["white"], height=3)
            under.pack(fill=X)

            self._tab_btns.append(btn)
            self._tab_unders.append(under)

        self._switch_tab(0)

    # ── CONTENT AREA ────────────────────────────────────────────────────────
    def _build_content_area(self):
        outer = tk.Frame(self, bg=C["bg"])
        outer.grid(row=2, column=0, sticky=NSEW, padx=24, pady=16)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)

        self._canvas = tk.Canvas(outer, bg=C["bg"], highlightthickness=0)
        vsb = tb.Scrollbar(outer, orient=VERTICAL, command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=vsb.set)
        self._canvas.grid(row=0, column=0, sticky=NSEW)
        vsb.grid(row=0, column=1, sticky=NS)

        self.content = tk.Frame(self._canvas, bg=C["bg"])
        self._win_id = self._canvas.create_window(
            (0, 0), window=self.content, anchor=NW)

        self.content.bind("<Configure>", self._on_content_config)
        self._canvas.bind("<Configure>", self._on_canvas_config)
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_content_config(self, _e):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_config(self, e):
        self._canvas.itemconfig(self._win_id, width=e.width)

    def _on_mousewheel(self, e):
        self._canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB SWITCHING
    # ─────────────────────────────────────────────────────────────────────────────
    def _switch_tab(self, idx):
        self._active_tab = idx

        for i, (btn, under) in enumerate(zip(self._tab_btns, self._tab_unders)):
            if i == idx:
                btn.config(bg=C["accent_lt"], fg=C["accent"],
                           font=("Segoe UI", 10, "bold"))
                under.config(bg=C["accent"])
            else:
                btn.config(bg=C["white"], fg=C["hint"],
                           font=("Segoe UI", 10))
                under.config(bg=C["white"])

        for w in self.content.winfo_children():
            w.destroy()

        # reset scroll
        self._canvas.yview_moveto(0)

        [
            self._tab_organization,
            self._tab_license,
            self._tab_preferences,
            self._tab_security,
            self._tab_report,
            self._tab_about,
            self._tab_modules,
            self._tab_backup,
        ][idx]()

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 1 — ORGANIZATION
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_organization(self):
        f = self.content

        self._section(f, "🏥  Organization Identity",
                      "This information appears on printed reports and receipts. "
                      "Lab and Dentistry can use different names/contacts, or share the Lab one by leaving Dental blank.")

        # ── app-type toggle: which org identity this form is editing ────────
        toggle_card = tk.Frame(f, bg=C["white"],
                               highlightbackground=C["border"], highlightthickness=1)
        toggle_card.pack(fill=X, pady=(0, 16))
        toggle_row = tk.Frame(toggle_card, bg=C["white"])
        toggle_row.pack(padx=20, pady=14, anchor=W)
        self._org_type_btns = {}
        for key, label in [("lab", "🧪  Lab"), ("dental", "🦷  Dentistry")]:
            btn = tk.Label(toggle_row, text=label, font=("Segoe UI", 9, "bold"),
                          padx=16, pady=8, cursor="hand2",
                          highlightthickness=1)
            btn.pack(side=LEFT, padx=(0, 8))
            btn.bind("<Button-1>", lambda e, k=key: self._switch_org_app_type(k))
            self._org_type_btns[key] = btn
        self._refresh_org_type_toggle()

        card = self._card(f)
        self._org_card = card

        # Logo row
        logo_row = tk.Frame(card, bg=C["white"])
        logo_row.pack(fill=X, padx=20, pady=(16, 8))

        self._logo_canvas = tk.Canvas(
            logo_row, width=90, height=90,
            bg=C["row_alt"],
            highlightthickness=1, highlightbackground=C["border"])
        self._logo_canvas.pack(side=LEFT)
        self._draw_logo_preview()

        logo_info = tk.Frame(logo_row, bg=C["white"])
        logo_info.pack(side=LEFT, padx=16, anchor=W)
        logo_title = "Lab Logo" if self._org_app_type == "lab" else "Dental Logo"
        self._logo_title_lbl = tk.Label(logo_info, text=logo_title,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"])
        self._logo_title_lbl.pack(anchor=W)
        tk.Label(logo_info,
                 text="Shown on this app's printed reports/receipts",
                 font=("Segoe UI", 8),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(2, 8))

        btn_row = tk.Frame(logo_info, bg=C["white"])
        btn_row.pack(anchor=W)
        self._icon_btn(btn_row, "📁  Upload Logo", C["blue"], C["blue_lt"],
                       self._pick_logo).pack(side=LEFT)
        self._icon_btn(btn_row, "✕  Remove", C["hint"], C["row_alt"],
                       self._clear_logo).pack(side=LEFT, padx=(8, 0))

        tk.Frame(card, bg=C["border"], height=1).pack(fill=X, padx=20)

        self.v_org_name  = tk.StringVar()
        self.v_org_email = tk.StringVar()
        self.v_org_phone = tk.StringVar()
        self.v_org_web   = tk.StringVar()
        self.v_org_addr  = tk.StringVar()
        self.v_org_reg   = tk.StringVar()

        grid = tk.Frame(card, bg=C["white"])
        grid.pack(fill=X, padx=20, pady=12)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        name_label = "Organization Name *" if self._org_app_type == "lab" else "Organization Name (blank = use Lab's)"
        self._grid_field(grid, 0, 0, name_label, self.v_org_name)
        self._grid_field(grid, 0, 1, "Reg / MoH Number",     self.v_org_reg)
        self._grid_field(grid, 1, 0, "Email Address",        self.v_org_email)
        self._grid_field(grid, 1, 1, "Phone Number",         self.v_org_phone)
        self._grid_field(grid, 2, 0, "Website",              self.v_org_web)
        self._grid_field(grid, 2, 1, "Physical Address",     self.v_org_addr)

        self._populate_org_fields()

        self.v_org_err = tk.StringVar()
        tk.Label(card, textvariable=self.v_org_err,
                 font=("Segoe UI", 8), fg=C["error"],
                 bg=C["white"]).pack(anchor=W, padx=20)

        self._save_btn(card, self._save_org)

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 2 — LICENSE
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_license(self):
        f = self.content

        self._section(f, "🔑  License Information",
                      "Your current subscription details and usage.")

        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        lic = self._license
        if not lic:
            tk.Label(inner, text="No license found.",
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["hint"]).pack(pady=20)
            return

        status   = lic.get("status", "inactive").upper()
        lic_type = lic.get("license_type", "—").title()
        expiry   = str(lic.get("expiry_date", "—"))
        key      = lic.get("license_key", "—")
        machines = lic.get("installed_machines", 0)
        max_m    = lic.get("max_machines", 1)
        currency = lic.get("currency", "UGX")
        total    = lic.get("total_amount", 0)
        paid     = lic.get("paid_amount", 0)
        balance  = lic.get("balance", 0)

        days_left = "—"
        exp_color = C["accent"]
        try:
            exp_dt    = datetime.strptime(expiry, "%Y-%m-%d").date()
            days_rem  = (exp_dt - date.today()).days
            days_left = f"{days_rem} days"
            if days_rem < 0:
                days_left = "Expired"
                exp_color = C["red"]
            elif days_rem <= 7:
                exp_color = C["gold"]
        except Exception:
            pass

        st_col = C["accent"] if status == "ACTIVE" else C["red"]
        st_bg  = C["accent_lt"] if status == "ACTIVE" else C["red_lt"]

        top = tk.Frame(inner, bg=C["white"])
        top.pack(fill=X, pady=(0, 16))
        tk.Label(top, text=f"  {status}  ",
                 font=("Segoe UI", 10, "bold"),
                 fg=st_col, bg=st_bg,
                 padx=10, pady=6).pack(side=LEFT)
        tk.Label(top, text=f"  {lic_type} License",
                 font=("Segoe UI", 12, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT, padx=10)

        details = [
            ("License Key",    key[:30] + "…" if len(key) > 30 else key),
            ("Expires",        expiry),
            ("Time Remaining", days_left),
            ("Machines",       f"{machines} / {max_m} used"),
            ("Total Amount",   f"{currency} {total:,.0f}"),
            ("Amount Paid",    f"{currency} {paid:,.0f}"),
            ("Outstanding",    f"{currency} {balance:,.0f}"),
        ]

        for label, value in details:
            row = tk.Frame(inner, bg=C["row_alt"],
                           highlightbackground=C["border"],
                           highlightthickness=1)
            row.pack(fill=X, pady=2)
            tk.Label(row, text=label,
                     font=("Segoe UI", 9, "bold"),
                     bg=C["row_alt"], fg=C["hint"],
                     width=18, anchor=W, padx=14, pady=8).pack(side=LEFT)
            val_col = exp_color if label == "Time Remaining" else C["label"]
            tk.Label(row, text=value,
                     font=("Segoe UI", 9),
                     bg=C["row_alt"], fg=val_col,
                     anchor=W, padx=8).pack(side=LEFT)

        # Machine usage bar
        self._section(f, "💻  Machine Usage", "")
        mcard = self._card(f)
        mp = tk.Frame(mcard, bg=C["white"])
        mp.pack(fill=X, padx=20, pady=16)

        tk.Label(mp, text=f"{machines} of {max_m} machines activated",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["sub"]).pack(anchor=W, pady=(0, 8))

        bar_bg = tk.Frame(mp, bg=C["border"], height=10)
        bar_bg.pack(fill=X)
        ratio   = machines / max_m if max_m > 0 else 0
        bar_col = (C["red"] if ratio >= 1
                   else C["gold"] if ratio > 0.7
                   else C["accent"])
        bar_fill = tk.Frame(bar_bg, bg=bar_col, height=10)
        bar_fill.place(relx=0, rely=0, relwidth=min(ratio, 1.0), relheight=1.0)

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 3 — PREFERENCES
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_preferences(self):
        f = self.content

        self._section(f, "⚙  System Preferences",
                      "Customize how results and data are displayed.")

        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        # Currency
        self._pref_label(inner, "Default Currency")
        self.v_currency = tk.StringVar(value="UGX")
        cur_row = tk.Frame(inner, bg=C["white"])
        cur_row.pack(fill=X, pady=(4, 14))
        self._cur_btns = {}
        for cur in CURRENCIES:
            b = tk.Label(cur_row, text=cur,
                         font=("Segoe UI", 9),
                         bg=C["white"], fg=C["sub"],
                         padx=12, pady=6, cursor="hand2",
                         highlightbackground=C["input_br"],
                         highlightthickness=1)
            b.pack(side=LEFT, padx=(0, 6))
            b.bind("<Button-1>", lambda e, c=cur: self._sel_currency(c))
            self._cur_btns[cur] = b
        self._sel_currency("UGX")

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=8)

        # Date format
        self._pref_label(inner, "Date Format")
        self.v_date_fmt = tk.StringVar(value=DATE_FORMATS[0])
        fmt_row = tk.Frame(inner, bg=C["white"])
        fmt_row.pack(fill=X, pady=(4, 14))
        self._fmt_btns = {}
        for fmt in DATE_FORMATS:
            sample = date.today().strftime(fmt)
            b = tk.Label(fmt_row, text=sample,
                         font=("Segoe UI", 9),
                         bg=C["white"], fg=C["sub"],
                         padx=10, pady=6, cursor="hand2",
                         highlightbackground=C["input_br"],
                         highlightthickness=1)
            b.pack(side=LEFT, padx=(0, 6))
            b.bind("<Button-1>", lambda e, fv=fmt: self._sel_fmt(fv))
            self._fmt_btns[fmt] = b
        self._sel_fmt(DATE_FORMATS[0])

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=8)

        # Auto-flag
        self._pref_label(inner, "Auto-flag Results")
        tk.Label(inner,
                 text="Automatically mark results as High / Low / Normal "
                      "based on reference ranges.",
                 font=("Segoe UI", 8),
                 bg=C["white"], fg=C["hint"],
                 wraplength=500, anchor=W).pack(anchor=W, pady=(2, 8))
        self.v_auto_flag = tk.BooleanVar(value=True)
        tb.Checkbutton(inner, text="Enable auto-flagging",
                       variable=self.v_auto_flag,
                       bootstyle="success-round-toggle").pack(anchor=W)

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=12)

        # Print logo
        self._pref_label(inner, "Show Lab Logo on Reports")
        self.v_print_logo = tk.BooleanVar(value=True)
        tb.Checkbutton(inner, text="Include logo in printed reports",
                       variable=self.v_print_logo,
                       bootstyle="success-round-toggle").pack(anchor=W, pady=(4, 0))

        self._save_btn(card, self._save_prefs, label="Save Preferences")

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 4 — SECURITY
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_security(self):
        f = self.content

        user = auth.user or {}
        self._section(f, "🔒  Change Password",
                      f"Update the password for: {user.get('username', '')}")

        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        self.v_old_pw  = tk.StringVar()
        self.v_new_pw  = tk.StringVar()
        self.v_conf_pw = tk.StringVar()
        self.v_sec_err = tk.StringVar()
        self.v_sec_ok  = tk.StringVar()

        for label, var in [
            ("Current Password",     self.v_old_pw),
            ("New Password",         self.v_new_pw),
            ("Confirm New Password", self.v_conf_pw),
        ]:
            tk.Label(inner, text=label,
                     font=("Segoe UI", 9, "bold"),
                     bg=C["white"], fg=C["label"],
                     anchor=W).pack(fill=X, pady=(8, 3))
            brd = tk.Frame(inner, bg=C["input_br"], padx=1, pady=1)
            brd.pack(fill=X)
            fi  = tk.Frame(brd, bg=C["white"])
            fi.pack(fill=X)
            e = tk.Entry(fi, textvariable=var,
                         font=("Segoe UI", 10),
                         bg=C["white"], fg=C["label"],
                         relief=FLAT, bd=0, show="•", insertwidth=2)
            e.pack(fill=X, ipady=10, padx=12)
            e.bind("<FocusIn>",  lambda ev, b=brd: b.config(bg=C["input_foc"]))
            e.bind("<FocusOut>", lambda ev, b=brd: b.config(bg=C["input_br"]))

        self.v_str = tk.StringVar()
        self.str_lbl = tk.Label(inner, textvariable=self.v_str,
                                font=("Segoe UI", 8),
                                bg=C["white"], fg=C["hint"])
        self.str_lbl.pack(anchor=W, pady=(4, 0))
        self.v_new_pw.trace_add("write", lambda *a: self._pw_strength())

        tk.Label(inner, textvariable=self.v_sec_err,
                 font=("Segoe UI", 8), fg=C["error"],
                 bg=C["white"]).pack(anchor=W, pady=(6, 0))
        tk.Label(inner, textvariable=self.v_sec_ok,
                 font=("Segoe UI", 8), fg=C["success"],
                 bg=C["white"]).pack(anchor=W)

        self._save_btn(card, self._change_password, label="Update Password")

        # Session info
        self._section(f, "👤  Current Session", "")
        scard = self._card(f)
        si    = tk.Frame(scard, bg=C["white"])
        si.pack(fill=X, padx=20, pady=16)

        rows = [
            ("Logged in as", user.get("username", "—")),
            ("Role",         user.get("role", "—").replace("_", " ").title()),
            ("Session mode", getattr(auth, "mode", "local")),
            ("Login time",   datetime.now().strftime("%d %b %Y  %H:%M")),
        ]
        for k, v in rows:
            row = tk.Frame(si, bg=C["row_alt"],
                           highlightbackground=C["border"],
                           highlightthickness=1)
            row.pack(fill=X, pady=2)
            tk.Label(row, text=k,
                     font=("Segoe UI", 9, "bold"),
                     bg=C["row_alt"], fg=C["hint"],
                     width=18, anchor=W, padx=14, pady=8).pack(side=LEFT)
            tk.Label(row, text=v,
                     font=("Segoe UI", 9),
                     bg=C["row_alt"], fg=C["label"],
                     anchor=W, padx=8).pack(side=LEFT)

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 5 — REPORT  (offline-only — signature & stamp)
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_report(self):
        f = self.content

        self._section(
            f,
            "📝  Report Stamp & Signature",
            "Technician details, signature and stamp printed on all lab reports."
        )

        # ── offline badge ──────────────────────────────────────────────────
        badge_row = tk.Frame(f, bg=C["bg"])
        badge_row.pack(anchor=W, pady=(0, 10))
        tk.Label(badge_row,
                 text="  💻  OFFLINE MODE ONLY  ",
                 font=("Segoe UI", 8, "bold"),
                 fg=C["blue"], bg=C["blue_lt"],
                 padx=10, pady=5).pack(side=LEFT)
        tk.Label(badge_row,
                 text="  Stored locally · Not synced to cloud",
                 font=("Segoe UI", 8),
                 fg=C["hint"], bg=C["bg"]).pack(side=LEFT, padx=8)

        # ── load existing row ──────────────────────────────────────────────
        row_data = self._load_report_row()

        # restore stamp path from saved DB (only first time this tab is opened)
        if not self._rep_stamp_path and row_data["stamp"]:
            self._rep_stamp_path = row_data["stamp"]

        # ── text fields ──────────────────────────────────────────────────
        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        self.v_rep_name  = tk.StringVar(value=row_data["name"])
        self.v_rep_title = tk.StringVar(value=row_data["title"])
        self.v_rep_err   = tk.StringVar()
        self.v_rep_ok    = tk.StringVar()

        fields_grid = tk.Frame(inner, bg=C["white"])
        fields_grid.pack(fill=X, pady=(0, 12))
        fields_grid.columnconfigure(0, weight=1)
        fields_grid.columnconfigure(1, weight=1)

        self._grid_field(fields_grid, 0, 0,
                         "Technician / Lab In-Charge Name *",
                         self.v_rep_name)
        self._grid_field(fields_grid, 0, 1,
                         "Title / Designation",
                         self.v_rep_title)

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=(4, 12))

        # ── image section header ──────────────────────────────────────────
        # Signatures are always handwritten on the printed page — the report
        # only prints a blank line + the technician's name/title above for
        # that purpose. Only the official stamp/seal is ever an uploaded
        # image (labs commonly have a scanned round stamp they reuse).
        tk.Label(inner,
                 text="Report Image",
                 font=("Segoe UI", 10, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 4))
        tk.Label(inner,
                 text="Upload a PNG or JPG. Transparent PNG recommended.\n"
                      "Signatures are not uploaded — every report leaves a blank "
                      "line for a handwritten signature instead.",
                 font=("Segoe UI", 8),
                 bg=C["white"], fg=C["hint"], justify=LEFT).pack(anchor=W, pady=(0, 12))

        # ── single-column image area (stamp only) ───────────────────────────
        img_grid = tk.Frame(inner, bg=C["white"])
        img_grid.pack(fill=X)
        img_grid.columnconfigure(0, weight=1)

        self._rep_stamp_canvas = None

        self._image_upload_card(
            img_grid, row=0, col=0,
            title="🏛  Official Stamp / Seal",
            hint="Lab seal printed alongside the signature line",
            path_attr="_rep_stamp_path",
            img_attr="_rep_stamp_img",
            canvas_attr="_rep_stamp_canvas",
        )

        # ── feedback ──────────────────────────────────────────────────────
        tk.Label(inner, textvariable=self.v_rep_err,
                 font=("Segoe UI", 8), fg=C["error"],
                 bg=C["white"]).pack(anchor=W, pady=(10, 0))
        tk.Label(inner, textvariable=self.v_rep_ok,
                 font=("Segoe UI", 8), fg=C["success"],
                 bg=C["white"]).pack(anchor=W)

        self._save_btn(card, lambda rd=row_data: self._save_report(rd),
                       label="💾  Save Report Settings")

        # ── preview card ──────────────────────────────────────────────────
        self._section(f, "👁  Report Footer Preview", "")
        pcard = self._card(f)
        self._build_report_preview(pcard)

    def _image_upload_card(self, parent, row, col,
                           title, hint, path_attr, img_attr, canvas_attr):
        """Renders a labelled image upload tile inside a grid cell."""
        tile = tk.Frame(parent, bg=C["section_bg"],
                        highlightbackground=C["border"],
                        highlightthickness=1)
        tile.grid(row=row, column=col, padx=(0, 8) if col == 0 else 0,
                  pady=0, sticky=NSEW)

        tk.Label(tile, text=title,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["section_bg"], fg=C["label"]).pack(anchor=W, padx=14, pady=(14, 2))
        tk.Label(tile, text=hint,
                 font=("Segoe UI", 7),
                 bg=C["section_bg"], fg=C["hint"]).pack(anchor=W, padx=14, pady=(0, 10))

        # preview
        canvas = tk.Canvas(tile, width=160, height=100,
                           bg=C["white"],
                           highlightbackground=C["border"],
                           highlightthickness=1)
        canvas.pack(padx=14)
        setattr(self, canvas_attr, canvas)

        def _refresh():
            path = getattr(self, path_attr, "")
            c    = getattr(self, canvas_attr)
            c.delete("all")
            if path and HAS_PIL and os.path.exists(str(path)):
                try:
                    img   = Image.open(path).resize((156, 96), Image.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    setattr(self, img_attr, photo)
                    c.create_image(80, 50, image=photo)
                    return
                except Exception:
                    pass
            c.create_text(80, 38, text="📷",
                          font=("Segoe UI Emoji", 24), fill=C["hint"])
            c.create_text(80, 72, text="No image uploaded",
                          font=("Segoe UI", 7), fill=C["hint"])

        _refresh()

        btn_row = tk.Frame(tile, bg=C["section_bg"])
        btn_row.pack(fill=X, padx=14, pady=10)

        def _pick():
            fp = filedialog.askopenfilename(
                title=f"Select {title}",
                filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp")])
            if fp:
                setattr(self, path_attr, fp)
                _refresh()
                self._build_report_preview(
                    self._get_preview_card())

        def _clear():
            setattr(self, path_attr, "")
            _refresh()
            self._build_report_preview(self._get_preview_card())

        self._icon_btn(btn_row, "📁 Upload",
                       C["blue"], C["blue_lt"], _pick).pack(side=LEFT)
        self._icon_btn(btn_row, "✕ Clear",
                       C["hint"], C["row_alt"], _clear).pack(side=LEFT, padx=(8, 0))

    def _get_preview_card(self):
        """Return preview card widget if it exists."""
        for w in self.content.winfo_children():
            if isinstance(w, tk.Frame):
                for child in w.winfo_children():
                    if getattr(child, "_is_preview_card", False):
                        return child
        return None

    def _build_report_preview(self, card=None):
        """Build or rebuild the report-footer preview."""
        if card is None:
            # try to find the last card in content
            cards = [w for w in self.content.winfo_children()
                     if isinstance(w, tk.Frame)]
            if not cards:
                return
            card = cards[-1]

        for w in card.winfo_children():
            w.destroy()
        card._is_preview_card = True

        preview = tk.Frame(card, bg="#FAFAFA",
                           highlightbackground=C["border"],
                           highlightthickness=1)
        preview.pack(fill=X, padx=20, pady=16)

        tk.Label(preview,
                 text="— Report Footer Preview —",
                 font=("Segoe UI", 7),
                 bg="#FAFAFA", fg=C["hint"]).pack(pady=(8, 4))

        tk.Frame(preview, bg=C["border"], height=1).pack(fill=X, padx=12)

        footer = tk.Frame(preview, bg="#FAFAFA")
        footer.pack(fill=X, padx=12, pady=12)

        # signature side
        sig_frame = tk.Frame(footer, bg="#FAFAFA")
        sig_frame.pack(side=LEFT, expand=True, fill=X)

        tk.Label(sig_frame, text="(handwritten signature)",
                 font=("Segoe UI", 8, "italic"),
                 bg="#FAFAFA", fg=C["hint"]).pack(anchor=W)

        name  = getattr(self, "v_rep_name",  None)
        title = getattr(self, "v_rep_title", None)
        name_val  = name.get()  if name  else "Technician Name"
        title_val = title.get() if title else "Laboratory In-Charge"

        tk.Frame(sig_frame, bg=C["label"], height=1,
                 width=130).pack(anchor=W, pady=(4, 2))
        tk.Label(sig_frame, text=name_val or "Technician Name",
                 font=("Segoe UI", 8, "bold"),
                 bg="#FAFAFA", fg=C["label"]).pack(anchor=W)
        tk.Label(sig_frame, text=title_val or "Laboratory In-Charge",
                 font=("Segoe UI", 7),
                 bg="#FAFAFA", fg=C["sub"]).pack(anchor=W)

        # stamp side
        stamp_path = getattr(self, "_rep_stamp_path", "")
        if stamp_path and HAS_PIL and os.path.exists(str(stamp_path)):
            try:
                img   = Image.open(stamp_path).resize((70, 70), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                self._preview_stamp_img = photo
                tk.Label(footer, image=photo,
                         bg="#FAFAFA").pack(side=RIGHT, padx=8)
            except Exception:
                tk.Label(footer, text="[ STAMP ]",
                         font=("Segoe UI", 8, "italic"),
                         bg="#FAFAFA", fg=C["hint"]).pack(side=RIGHT)
        else:
            tk.Label(footer, text="[ STAMP ]",
                     font=("Segoe UI", 8, "italic"),
                     bg="#FAFAFA", fg=C["hint"]).pack(side=RIGHT, padx=8)

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 6 — ABOUT
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_about(self):
        f = self.content

        hero = tk.Frame(f, bg=C["header_bg"],
                        highlightbackground=C["border"],
                        highlightthickness=1)
        hero.pack(fill=X, pady=(0, 16))

        tk.Label(hero, text="🧪",
                 font=("Segoe UI Emoji", 40),
                 bg=C["header_bg"], fg=C["accent"]).pack(pady=(28, 4))
        tk.Label(hero, text="Kodata ltd",
                 font=("Georgia", 22, "bold"),
                 bg=C["header_bg"], fg="#EFF6FF").pack()
        tk.Label(hero, text="Laboratory Management Platform",
                 font=("Segoe UI", 9),
                 bg=C["header_bg"], fg="#6B8CAE").pack(pady=(2, 4))

        ver_row = tk.Frame(hero, bg=C["header_bg"])
        ver_row.pack(pady=(8, 24))
        for tag in [f"v{__version__}", "Python", "ttkbootstrap", "SQLite"]:
            tk.Label(ver_row, text=tag,
                     font=("Segoe UI", 8),
                     bg="#162D4E", fg=C["accent"],
                     padx=10, pady=4).pack(side=LEFT, padx=4)

        self._section(f, "💻  System Information", "")
        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        import sys as _sys
        db_path  = DB_NAME
        db_size  = "—"
        if os.path.exists(db_path):
            size_bytes = os.path.getsize(db_path)
            db_size = (f"{size_bytes/1024:.1f} KB"
                       if size_bytes < 1024 * 1024
                       else f"{size_bytes/1024/1024:.2f} MB")

        sys_rows = [
            ("OS",             platform.system() + " " + platform.release()),
            ("Python Version", _sys.version.split()[0]),
            ("Database File",  db_path),
            ("Database Size",  db_size),
            ("API Endpoint",   "vis.quickdockacess.com/api/labsas"),
        ]

        for k, v in sys_rows:
            row = tk.Frame(inner, bg=C["row_alt"],
                           highlightbackground=C["border"],
                           highlightthickness=1)
            row.pack(fill=X, pady=2)
            tk.Label(row, text=k,
                     font=("Segoe UI", 9, "bold"),
                     bg=C["row_alt"], fg=C["hint"],
                     width=18, anchor=W, padx=14, pady=8).pack(side=LEFT)
            tk.Label(row, text=v,
                     font=("Segoe UI", 9),
                     bg=C["row_alt"], fg=C["label"],
                     anchor=W, padx=8, wraplength=400).pack(side=LEFT)

        self._section(f, "📜  Credits", "")
        ccard = self._card(f)
        ci    = tk.Frame(ccard, bg=C["white"])
        ci.pack(fill=X, padx=20, pady=16)
        tk.Label(ci,
                 text="Built with Python · tkinter · ttkbootstrap · SQLite\n"
                      "Designed for Ugandan medical laboratories.\n\n"
                      "vis.quickdockacess.com",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["sub"],
                 justify=LEFT).pack(anchor=W)

    # ─────────────────────────────────────────────────────────────────────────────
    #  TAB 7 — MODULES
    # ─────────────────────────────────────────────────────────────────────────────
    def _tab_modules(self):
        f = self.content

        self._section(f, "🧩  Modules",
                      "Turn departments on or off. Disabled modules disappear "
                      "from the sidebar for everyone, and drop out of reports.")

        card = self._card(f)
        inner = tk.Frame(card, bg=C["white"])
        inner.pack(fill=X, padx=20, pady=16)

        self._module_row(
            inner, "🧪", "Laboratory",
            "Test orders, results and lab payments. Always on — this is the core product.",
            enabled=True, locked=True)

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=12)

        self.v_dentistry_enabled = tk.BooleanVar(value=is_dentistry_enabled())
        self._module_row(
            inner, "🦷", "Dentistry",
            "Dental treatments, charting, prescriptions and dental billing.",
            enabled=None, locked=False, var=self.v_dentistry_enabled)

        self._save_btn(card, self._save_modules, label="Save Modules")

    def _module_row(self, parent, icon, name, desc, enabled, locked, var=None):
        row = tk.Frame(parent, bg=C["white"])
        row.pack(fill=X, pady=4)

        left = tk.Frame(row, bg=C["white"])
        left.pack(side=LEFT, fill=X, expand=True)
        tk.Label(left, text=f"{icon}  {name}", font=("Segoe UI", 10, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text=desc, font=("Segoe UI", 8), bg=C["white"], fg=C["hint"],
                 wraplength=480, justify=LEFT, anchor=W).pack(anchor=W, pady=(2, 0))

        if locked:
            tk.Label(row, text="ALWAYS ON", font=("Segoe UI", 8, "bold"),
                     bg=C["accent_lt"], fg=C["accent"], padx=10, pady=6).pack(side=RIGHT)
        else:
            tb.Checkbutton(row, variable=var, bootstyle="success-round-toggle").pack(side=RIGHT, padx=4)

    def _save_modules(self):
        was_enabled = is_dentistry_enabled()
        now_enabled = self.v_dentistry_enabled.get()

        try:
            set_dentistry_enabled(now_enabled)
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return

        # Reflect the change in the sidebar immediately — no restart needed.
        try:
            self.winfo_toplevel().refresh_sidebar()
        except Exception:
            pass

        if was_enabled and not now_enabled:
            messagebox.showinfo("Saved", "Dentistry module disabled. It has been removed from the sidebar.")
        elif not was_enabled and now_enabled:
            messagebox.showinfo("Saved", "Dentistry module enabled. It now appears in the sidebar.")
        else:
            messagebox.showinfo("Saved", "Module settings saved.")

    # ─────────────────────────────────────────────────────────────────────────────
    #  WIDGET HELPERS
    # ─────────────────────────────────────────────────────────────────────────────
    def _section(self, parent, title, subtitle=""):
        wrap = tk.Frame(parent, bg=C["bg"])
        wrap.pack(fill=X, pady=(0, 6))
        row = tk.Frame(wrap, bg=C["bg"])
        row.pack(fill=X)
        tk.Label(row, text=title,
                 font=("Georgia", 13, "bold"),
                 bg=C["bg"], fg=C["label"]).pack(side=LEFT)
        if subtitle:
            tk.Label(wrap, text=subtitle,
                     font=("Segoe UI", 8),
                     bg=C["bg"], fg=C["hint"],
                     anchor=W).pack(anchor=W, pady=(2, 0))
        tk.Frame(wrap, bg=C["accent"], height=2).pack(fill=X, pady=(6, 0))

    def _card(self, parent):
        card = tk.Frame(parent, bg=C["white"],
                        highlightbackground=C["border"],
                        highlightthickness=1)
        card.pack(fill=X, pady=(0, 20))
        return card

    def _pref_label(self, parent, text):
        tk.Label(parent, text=text,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"],
                 anchor=W).pack(anchor=W, pady=(8, 0))

    def _grid_field(self, grid, row, col, label, var):
        wrap = tk.Frame(grid, bg=C["white"])
        wrap.grid(row=row, column=col, padx=(0, 12), pady=6, sticky=EW)
        tk.Label(wrap, text=label,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"],
                 anchor=W).pack(fill=X, pady=(0, 3))
        brd = tk.Frame(wrap, bg=C["input_br"], padx=1, pady=1)
        brd.pack(fill=X)
        fi  = tk.Frame(brd, bg=C["white"])
        fi.pack(fill=X)
        e = tk.Entry(fi, textvariable=var,
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["label"],
                     relief=FLAT, bd=0, insertwidth=2)
        e.pack(fill=X, ipady=9, padx=10)
        e.bind("<FocusIn>",  lambda ev, b=brd: b.config(bg=C["input_foc"]))
        e.bind("<FocusOut>", lambda ev, b=brd: b.config(bg=C["input_br"]))

    def _icon_btn(self, parent, text, fg, bg, cmd):
        btn = tk.Button(parent, text=text,
                        font=("Segoe UI", 8),
                        bg=bg, fg=fg,
                        activebackground=bg, activeforeground=fg,
                        relief=FLAT, bd=0, padx=10, pady=5,
                        highlightbackground=fg,
                        highlightthickness=1,
                        cursor="hand2",
                        command=cmd)
        btn.bind("<Enter>", lambda e: btn.config(bg=C["border"]))
        btn.bind("<Leave>", lambda e: btn.config(bg=bg))
        return btn

    def _save_btn(self, parent, cmd, label="Save Changes"):
        btn = tk.Button(
            parent, text=label,
            font=("Segoe UI", 10, "bold"),
            bg=C["accent"], fg=C["white"],
            activebackground=C["accent_dk"],
            activeforeground=C["white"],
            relief=FLAT, bd=0, pady=12,
            cursor="hand2", command=cmd
        )
        btn.pack(fill=X, padx=20, pady=(8, 16))
        btn.bind("<Enter>", lambda e: btn.config(bg=C["accent_dk"]))
        btn.bind("<Leave>", lambda e: btn.config(bg=C["accent"]))

    def _sel_currency(self, cur):
        self.v_currency.set(cur)
        for k, b in self._cur_btns.items():
            if k == cur:
                b.config(bg=C["accent_lt"], fg=C["accent"],
                         highlightbackground=C["accent"])
            else:
                b.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])

    def _sel_fmt(self, fmt):
        self.v_date_fmt.set(fmt)
        for k, b in self._fmt_btns.items():
            if k == fmt:
                b.config(bg=C["accent_lt"], fg=C["accent"],
                         highlightbackground=C["accent"])
            else:
                b.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])

    def _pw_strength(self):
        pw = self.v_new_pw.get()
        if not pw:
            self.v_str.set("")
            return
        score = sum([
            len(pw) >= 8,
            any(c.isupper() for c in pw),
            any(c.islower() for c in pw),
            any(c.isdigit() for c in pw),
            any(c in "!@#$%^&*()_+-=" for c in pw),
        ])
        texts  = ["", "Weak", "Fair", "Good", "Strong", "Very Strong"]
        colors = ["", C["red"], C["gold"], C["gold"], C["accent"], C["accent"]]
        self.v_str.set(f"Strength: {texts[score]}")
        self.str_lbl.config(fg=colors[score])

    # ─────────────────────────────────────────────────────────────────────────────
    #  ORGANIZATION APP-TYPE TOGGLE (Lab vs Dentistry identity)
    # ─────────────────────────────────────────────────────────────────────────────
    def _current_org_dict(self):
        return self._org if self._org_app_type == "lab" else self._dental_org

    def _refresh_org_type_toggle(self):
        for key, btn in self._org_type_btns.items():
            active = key == self._org_app_type
            btn.config(bg=C["accent_lt"] if active else C["white"],
                      fg=C["accent"] if active else C["sub"],
                      highlightbackground=C["accent"] if active else C["input_br"])

    def _switch_org_app_type(self, app_type):
        if app_type == self._org_app_type:
            return
        self._org_app_type = app_type
        self._logo_path = None  # don't leak an unsaved pick from one identity into the other
        self._switch_tab(0)     # Organization is tab index 0 — rebuilds with the new app_type

    # ─────────────────────────────────────────────────────────────────────────────
    #  LOGO PICK / PREVIEW
    # ─────────────────────────────────────────────────────────────────────────────
    def _draw_logo_preview(self):
        c    = self._logo_canvas
        c.delete("all")
        logo = self._current_org_dict().get("logo") or self._logo_path
        if logo and HAS_PIL and os.path.exists(str(logo)):
            try:
                img = Image.open(logo).resize((86, 86), Image.LANCZOS)
                self._logo_img = ImageTk.PhotoImage(img)
                c.create_image(45, 45, image=self._logo_img)
                return
            except Exception:
                pass
        c.create_text(45, 42, text=("🏥" if self._org_app_type == "lab" else "🦷"),
                      font=("Segoe UI Emoji", 28), fill=C["hint"])
        c.create_text(45, 76, text="No logo",
                      font=("Segoe UI", 7), fill=C["hint"])

    def _pick_logo(self):
        f = filedialog.askopenfilename(
            filetypes=[("Image Files", "*.png *.jpg *.jpeg")])
        if f:
            self._logo_path = f
            self._draw_logo_preview()

    def _clear_logo(self):
        self._logo_path = None
        self._draw_logo_preview()

    # ─────────────────────────────────────────────────────────────────────────────
    #  DATA LOAD
    # ─────────────────────────────────────────────────────────────────────────────
    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    def _load_data(self):
        try:
            orgs = self._get_db().get("organizations") or []
            self._org = orgs[0] if orgs else {}

            dorgs = self._get_db().get("dental_organization") or []
            self._dental_org = dorgs[0] if dorgs else {}

            lics = self._get_db().get("licenses") or []
            self._license = lics[0] if lics else {}
        except Exception as e:
            print(f"[settings] load error: {e}")

    def _populate_org_fields(self):
        o = self._current_org_dict()
        reg_key = "lab_reg_no" if self._org_app_type == "lab" else "reg_no"
        self.v_org_name.set(o.get("name",       "") or "")
        self.v_org_email.set(o.get("email",      "") or "")
        self.v_org_phone.set(o.get("phone",      "") or "")
        self.v_org_web.set(o.get("website",      "") or "")
        self.v_org_addr.set(o.get("address",     "") or "")
        self.v_org_reg.set(o.get(reg_key,         "") or "")

    def _load_report_row(self):
        """Load report settings from local SQLite DB (offline only)."""
        try:
            conn = sqlite3.connect(DB_NAME)
            cur  = conn.cursor()
            cur.execute("""
                SELECT id, technician_name, technician_title,
                       signature_image, stamp_image
                FROM saas_report_settings LIMIT 1
            """)
            row = cur.fetchone()
            conn.close()
            if row:
                return {
                    "id":    row[0],
                    "name":  row[1] or "",
                    "title": row[2] or "",
                    "sig":   row[3] or "",
                    "stamp": row[4] or "",
                }
        except Exception:
            pass
        return {"id": None, "name": "", "title": "", "sig": "", "stamp": ""}

    # ─────────────────────────────────────────────────────────────────────────────
    #  SAVE ACTIONS
    # ─────────────────────────────────────────────────────────────────────────────
    def _save_org(self):
        name = self.v_org_name.get().strip()
        if self._org_app_type == "lab" and not name:
            self.v_org_err.set("⚠   Organization name is required.")
            return

        reg_key = "lab_reg_no" if self._org_app_type == "lab" else "reg_no"
        target  = self._current_org_dict()
        payload = {
            "name":    name or None,
            "email":   self.v_org_email.get().strip() or None,
            "phone":   self.v_org_phone.get().strip() or None,
            "website": self.v_org_web.get().strip()   or None,
            "address": self.v_org_addr.get().strip()  or None,
            reg_key:   self.v_org_reg.get().strip()    or None,
            "logo":    self._logo_path or target.get("logo"),
        }

        try:
            db = self._get_db()
            table = "organizations" if self._org_app_type == "lab" else "dental_organization"
            if target.get("id"):
                db.put(table, target["id"], payload)
                target.update(payload)
            else:
                result = db.post(table, payload)
                target.update(payload)
                target["id"] = result["id"]
            self.v_org_err.set("")
            messagebox.showinfo("Saved", "Organization details updated successfully.")
        except Exception as e:
            self.v_org_err.set(f"⚠  {e}")

    def _save_prefs(self):
        prefs = {
            "currency":    self.v_currency.get(),
            "date_format": self.v_date_fmt.get(),
            "auto_flag":   "1" if self.v_auto_flag.get() else "0",
            "print_logo":  "1" if self.v_print_logo.get() else "0",
        }
        try:
            from database import connect
            conn   = connect()
            cursor = conn.cursor()
            for k, v in prefs.items():
                cursor.execute("""
                    INSERT INTO system_meta (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """, (k, v))
            conn.commit()
            conn.close()
            messagebox.showinfo("Saved", "Preferences saved successfully.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _save_report(self, row_data):
        """Save report settings to local SQLite (offline only)."""
        self.v_rep_err.set("")
        self.v_rep_ok.set("")

        name  = self.v_rep_name.get().strip()
        title = self.v_rep_title.get().strip()
        # No signature path — signatures are always handwritten, never
        # uploaded. The signature_image column stays in the schema (no
        # migration needed) but is always written empty going forward.
        sig   = ""
        stamp = self._rep_stamp_path or ""

        if not name:
            self.v_rep_err.set("⚠   Technician name is required.")
            return

        try:
            conn = sqlite3.connect(DB_NAME)
            cur  = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS saas_report_settings (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    technician_name  TEXT,
                    technician_title TEXT DEFAULT 'Laboratory In-Charge',
                    signature_image  TEXT,
                    stamp_image      TEXT,
                    updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            existing_id = row_data.get("id")
            if existing_id:
                cur.execute("""
                    UPDATE saas_report_settings
                    SET technician_name  = ?,
                        technician_title = ?,
                        signature_image  = ?,
                        stamp_image      = ?,
                        updated_at       = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (name, title, sig, stamp, existing_id))
            else:
                cur.execute("""
                    INSERT INTO saas_report_settings
                        (technician_name, technician_title,
                         signature_image, stamp_image)
                    VALUES (?, ?, ?, ?)
                """, (name, title, sig, stamp))
                row_data["id"] = cur.lastrowid

            conn.commit()
            conn.close()

            # refresh preview
            self._build_report_preview(self._get_preview_card())
            self.v_rep_ok.set("✓  Report settings saved successfully.")

        except Exception as e:
            self.v_rep_err.set(f"⚠  {e}")

    def _tab_backup(self):
        f = self.content
        settings = load_backup_settings()
        self._section(f, "Database Backup",
                      "Schedule internal or external backups. Overdue backups run at next startup.")
        card = self._card(f)
        body = tk.Frame(card, bg=C["white"])
        body.pack(fill=X, padx=20, pady=18)
        enabled = tk.BooleanVar(value=bool(settings.get("enabled", True)))
        frequency = tk.StringVar(value=settings.get("frequency", "daily"))
        destination = tk.StringVar(value=settings.get("destination", ""))

        tk.Checkbutton(body, text="Enable scheduled backups", variable=enabled,
                       bg=C["white"], fg=C["label"], activebackground=C["white"],
                       font=("Segoe UI", 10, "bold")).pack(anchor=W, pady=(0, 12))
        tk.Label(body, text="Schedule", bg=C["white"], fg=C["sub"],
                 font=("Segoe UI", 9, "bold")).pack(anchor=W)
        tb.Combobox(body, textvariable=frequency, values=["daily", "weekly", "monthly"],
                    state="readonly", width=22).pack(anchor=W, pady=(4, 14))
        tk.Label(body, text="Destination folder (blank = internal backups folder)",
                 bg=C["white"], fg=C["sub"], font=("Segoe UI", 9, "bold")).pack(anchor=W)
        row = tk.Frame(body, bg=C["white"])
        row.pack(fill=X, pady=(4, 14))
        tk.Entry(row, textvariable=destination, font=("Segoe UI", 9),
                 relief=SOLID, bd=1).pack(side=LEFT, fill=X, expand=True, ipady=7)

        def choose():
            folder = filedialog.askdirectory(parent=self)
            if folder:
                destination.set(folder)
        tk.Button(row, text="Choose Folder", command=choose, bg=C["blue"], fg=C["white"],
                  relief=FLAT, padx=14, pady=7).pack(side=LEFT, padx=(8, 0))
        status = tk.Label(body, text=f"Last backup: {settings.get('last_backup') or 'Never'}",
                          bg=C["white"], fg=C["hint"], font=("Segoe UI", 9))
        status.pack(anchor=W, pady=(0, 14))

        def current_values():
            return {"enabled": bool(enabled.get()), "frequency": frequency.get(),
                    "destination": destination.get().strip(),
                    "last_backup": load_backup_settings().get("last_backup", "")}

        def save():
            save_backup_settings(current_values())
            messagebox.showinfo("Backup", "Backup schedule saved.", parent=self)

        def run_now():
            try:
                save_backup_settings(current_values())
                path = create_backup(destination.get().strip() or None)
                status.config(text=f"Last backup: {load_backup_settings().get('last_backup')}")
                messagebox.showinfo("Backup Complete", f"Saved to:\n{path}", parent=self)
            except Exception as exc:
                messagebox.showerror("Backup Failed", str(exc), parent=self)

        buttons = tk.Frame(body, bg=C["white"])
        buttons.pack(anchor=W)
        tk.Button(buttons, text="Save Schedule", command=save, bg=C["accent"], fg=C["white"],
                  relief=FLAT, padx=18, pady=8).pack(side=LEFT)
        tk.Button(buttons, text="Backup Now", command=run_now, bg=C["blue"], fg=C["white"],
                  relief=FLAT, padx=18, pady=8).pack(side=LEFT, padx=8)

    def _change_password(self):
        self.v_sec_err.set("")
        self.v_sec_ok.set("")

        old_pw  = self.v_old_pw.get()
        new_pw  = self.v_new_pw.get()
        conf_pw = self.v_conf_pw.get()

        if not old_pw:
            self.v_sec_err.set("⚠   Enter your current password.")
            return
        if not new_pw:
            self.v_sec_err.set("⚠   Enter a new password.")
            return
        if len(new_pw) < 6:
            self.v_sec_err.set("⚠   New password must be at least 6 characters.")
            return
        if new_pw != conf_pw:
            self.v_sec_err.set("⚠   New passwords do not match.")
            return

        try:
            user_id = auth.user.get("id") if auth.user else None
            if not user_id:
                self.v_sec_err.set("⚠   Could not identify current user.")
                return

            from database import connect
            conn   = connect()
            cursor = conn.cursor()
            cursor.execute("SELECT password FROM saas_staff WHERE id=?", (user_id,))
            row = cursor.fetchone()
            conn.close()

            if not row:
                self.v_sec_err.set("⚠   User not found.")
                return

            stored   = row[0]
            old_hash = hashlib.sha256(old_pw.encode()).hexdigest()
            if stored != old_pw and stored != old_hash:
                self.v_sec_err.set("⚠   Current password is incorrect.")
                return

            self._get_db().put(
                "staff", user_id,
                {"password": hashlib.sha256(new_pw.encode()).hexdigest()}
            )

            self.v_old_pw.set("")
            self.v_new_pw.set("")
            self.v_conf_pw.set("")
            self.v_sec_ok.set("✓  Password changed successfully.")

        except Exception as e:
            self.v_sec_err.set(f"⚠  {e}")
