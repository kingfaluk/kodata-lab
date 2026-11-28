"""
ui/staff.py
===========
Staff Management screen.
- Live search table with role badges
- Add/Edit staff via centred DIALOG
- Comprehensive Role picker (Doctors, Nurses, Lab, Admin, Dentist, Pathologist, etc.)
- Password set / reset dialog
- Stats bar (total, and dynamically broken down by all roles)
- Delete with confirmation (Protects the last admin)
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox
from datetime import date
import hashlib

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
    "pink":       "#EC4899",
    "pink_lt":    "#FDF2F8",
    "purple":     "#8B5CF6",
    "purple_lt":  "#F3EEFF",
    "cyan":       "#06B6D4",
    "cyan_lt":    "#ECFEFF",
    "label":      "#0F172A",
    "sub":        "#0F172A",
    "hint":       "#0F172A",
    "row_alt":    "#F8FAFC",
    "row_hover":  "#F0FDF8",
    "header_bg":  "#0F172A",
    "header_fg":  "#94A3B8",
    "input_br":   "#CBD5E0",
    "input_foc":  "#00C896",
    "error":      "#FF4757",
    "section_bg": "#F8FAFC",
    "nav_bg":     "#F1F5F9",
}

# Expanded list of comprehensive hospital and lab roles
ROLES =[
    "admin",
    "doctor",
    "physician",
    "nurse",
    "dentist",
    "radiologist",
    "pathologist",
    "pharmacist",
    "laboratory_manager",
    "lab_technician",
    "lab_technologist",
    "lab_assistant",
    "stock_manager",
    "accountant",
    "receptionist",
    "cashier",
    "dental_receptionist",
    "dental_cashier",
]

ROLE_META = {
    "admin":         ("Admin",         C["red"],    C["red_lt"],    "🛡"),
    "doctor":        ("Doctor",        C["blue"],   C["blue_lt"],   "🩺"),
    "physician":     ("Physician",     C["blue"],   C["blue_lt"],   "⚕️"),
    "nurse":         ("Nurse",         C["pink"],   C["pink_lt"],   "💉"),
    "dentist":       ("Dentist",       C["cyan"],   C["cyan_lt"],   "🦷"),
    "radiologist":   ("Radiologist",   C["cyan"],   C["cyan_lt"],   "☢️"),
    "pathologist":   ("Pathologist",   C["purple"], C["purple_lt"], "🧬"),
    "pharmacist":    ("Pharmacist",    C["purple"], C["purple_lt"], "💊"),
    "laboratory_manager": ("Laboratory Manager", C["gold"], C["gold_lt"], "🧑‍🔬"),
    "lab_tech":      ("Lab Tech",      C["accent"], C["accent_lt"], "🔬"),
    "lab_technician": ("Lab Technician", C["accent"], C["accent_lt"], "🔬"),
    "lab_technologist": ("Lab Techgist", C["accent"], C["accent_lt"], "🧫"),
    "lab_assistant": ("Lab Assistant", C["accent"], C["accent_lt"], "🧪"),
    "stock_manager": ("Stock Manager", C["gold"],   C["gold_lt"],   "📦"),
    "accountant":    ("Accountant",    C["sub"],    C["border"],    "📊"),
    "receptionist":  ("Receptionist",  C["gold"],   C["gold_lt"],   "📋"),
    "cashier":       ("Cashier",       C["blue"],   C["blue_lt"],   "💳"),
    "dental_receptionist": ("Dental Receptionist", C["cyan"], C["cyan_lt"], "🦷"),
    "dental_cashier":      ("Dental Cashier",       C["cyan"], C["cyan_lt"], "🦷"),
}

AVATAR_COLORS =[
    ("#0066FF", "#EBF2FF"), ("#00C896", "#E6FAF4"),
    ("#FF6B6B", "#FFF0F0"), ("#FFB800", "#FFFBEB"),
    ("#8B5CF6", "#F3EEFF"), ("#EC4899", "#FDF2F8"),
    ("#06B6D4", "#ECFEFF"), ("#F97316", "#FFF7ED"),
]

def _avatar_color(name: str):
    idx = sum(ord(c) for c in (name or "?")) % len(AVATAR_COLORS)
    return AVATAR_COLORS[idx]

def _hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def _role_display(role: str):
    return ROLE_META.get(role, (role.title(), C["sub"], C["row_alt"], "👤"))


# ═════════════════════════════════════════════════════════════════════════════
#  STAFF FORM DIALOG  (Add / Edit)
# ═════════════════════════════════════════════════════════════════════════════
class StaffFormDialog(tk.Toplevel):
    """
    Modal dialog for adding or editing a staff member.
    `on_save(payload: dict)` is called with validated data; the dialog
    handles its own error display and closes itself on success.
    """

    def __init__(self, parent, title: str, on_save,
                 existing: dict = None, all_staff: list = None):
        super().__init__(parent)
        self._on_save   = on_save
        self._existing  = existing or {}
        self._all_staff = all_staff or[]
        self._edit_id   = existing.get("id") if existing else None
        self._show_pw   = False
        self._show_cpw  = False

        self.title(title)
        self.resizable(False, False)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        W, H = 540, 720
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")

        self._build()
        self._populate()

    # ── build ────────────────────────────────────────────────────────────────
    def _build(self):
        # Accent stripe
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)

        # Header
        hdr = tk.Frame(self, bg=C["white"])
        hdr.pack(fill=X, padx=24, pady=(18, 0))
        self._title_var = tk.StringVar()
        tk.Label(hdr, textvariable=self._title_var,
                 font=("Georgia", 16, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        close = tk.Label(hdr, text="✕", font=("Segoe UI", 14),
                         bg=C["white"], fg=C["hint"], cursor="hand2", padx=4)
        close.pack(side=RIGHT, anchor=N)
        close.bind("<Button-1>", lambda e: self.destroy())
        close.bind("<Enter>",    lambda e: close.config(fg=C["label"]))
        close.bind("<Leave>",    lambda e: close.config(fg=C["hint"]))

        tk.Frame(self, bg=C["border"], height=1).pack(fill=X, pady=(12, 0))

        # Scrollable body
        sc_wrap = tk.Frame(self, bg=C["white"])
        sc_wrap.pack(fill=BOTH, expand=True)

        canvas = tk.Canvas(sc_wrap, bg=C["white"], highlightthickness=0)
        vsb    = tb.Scrollbar(sc_wrap, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        vsb.pack(side=RIGHT, fill=Y)

        self._body = tk.Frame(canvas, bg=C["white"])
        win = canvas.create_window((0, 0), window=self._body, anchor=NW)
        self._body.bind("<Configure>",
                        lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(win, width=e.width))
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        pad = tk.Frame(self._body, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=28, pady=16)

        # ── String vars ───────────────────────────────────────────────────────
        self.v_username  = tk.StringVar()
        self.v_full_name = tk.StringVar()
        self.v_role      = tk.StringVar(value="lab_tech") # Default role
        self.v_password  = tk.StringVar()
        self.v_confirm   = tk.StringVar()

        # ── Account section ───────────────────────────────────────────────────
        self._section(pad, "👤  Account Details")
        self._field(pad, "Full Name",  self.v_full_name, "e.g. Dr. Sarah Nakato")
        self._field(pad, "Username *", self.v_username,  "e.g. sarah.nakato")

        # ── Role section ────────────────────────────────────────────────────────
        self._section(pad, "🎭  Role & Access")
        self._role_picker(pad)

        # ── Password section ─────────────────────────────────────────────────────
        self._section(pad, "🔐  Password")
        if self._edit_id:
            tk.Label(pad, text="Leave blank to keep current password.",
                     font=("Segoe UI", 8, "italic"),
                     bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(0, 6))

        self._pw_field(pad, "Password *",         self.v_password, "_pw_eye",  "_show_pw")
        self._pw_field(pad, "Confirm Password *",  self.v_confirm,  "_cpw_eye", "_show_cpw")

        # Strength indicator
        self.v_pw_strength = tk.StringVar()
        self._strength_lbl = tk.Label(pad, textvariable=self.v_pw_strength,
                                      font=("Segoe UI", 8),
                                      bg=C["white"], fg=C["hint"], anchor=W)
        self._strength_lbl.pack(fill=X, pady=(0, 4))
        self.v_password.trace_add("write", lambda *a: self._check_strength())

        # Error
        self.v_ferror = tk.StringVar()
        tk.Label(pad, textvariable=self.v_ferror,
                 font=("Segoe UI", 8), fg=C["error"],
                 bg=C["white"], wraplength=400, justify=LEFT).pack(anchor=W, pady=(4, 0))

        # ── Action buttons ────────────────────────────────────────────────────
        tk.Frame(pad, bg=C["border"], height=1).pack(fill=X, pady=(14, 0))

        btn_row = tk.Frame(pad, bg=C["white"])
        btn_row.pack(fill=X, pady=(12, 4))

        tk.Button(btn_row, text="Cancel",
                  font=("Segoe UI", 9, "bold"),
                  bg=C["white"], fg=C["sub"],
                  activebackground=C["row_alt"],
                  relief=FLAT, bd=0, padx=20, pady=10,
                  cursor="hand2", command=self.destroy).pack(side=RIGHT, padx=(8, 0))

        self.save_btn = tk.Button(btn_row, text="Save Staff",
                                  font=("Segoe UI", 11, "bold"),
                                  bg=C["accent"], fg=C["white"],
                                  activebackground=C["accent_dk"],
                                  activeforeground=C["white"],
                                  relief=FLAT, bd=0, padx=24, pady=12,
                                  cursor="hand2", command=self._submit)
        self.save_btn.pack(side=RIGHT)
        self.save_btn.bind("<Enter>", lambda e: self.save_btn.config(bg=C["accent_dk"]))
        self.save_btn.bind("<Leave>", lambda e: self.save_btn.config(bg=C["accent"]))

        self.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self.destroy())

    # ── populate from existing ──────────────────────────────────────────────────
    def _populate(self):
        if self._existing:
            self._title_var.set("Edit Staff Member")
            self.save_btn.config(text="Update Staff")
            self.v_username.set(self._existing.get("username", ""))
            self.v_full_name.set(self._existing.get("full_name", ""))
            self._select_role(self._existing.get("role", "lab_tech"))
        else:
            self._title_var.set("Add Staff Member")
            self.save_btn.config(text="Save Staff")
            self._select_role("lab_tech")

    # ── widget helpers ────────────────────────────────────────────────────────
    def _section(self, parent, text):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=(12, 4))
        tk.Label(wrap, text=text,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["section_bg"], fg=C["sub"],
                 padx=10, pady=6, anchor=W).pack(fill=X)
        tk.Frame(wrap, bg=C["border"], height=1).pack(fill=X)

    def _field(self, parent, label, var, placeholder=""):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=5)
        tk.Label(wrap, text=label, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X, pady=(0, 3))
        brd = tk.Frame(wrap, bg=C["input_br"], padx=1, pady=1)
        brd.pack(fill=X)
        inner = tk.Frame(brd, bg=C["white"])
        inner.pack(fill=X)
        e = tk.Entry(inner, textvariable=var,
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["label"],
                     relief=FLAT, bd=0, insertwidth=2)
        e.pack(fill=X, ipady=9, padx=10)
        e.bind("<FocusIn>",  lambda ev: brd.config(bg=C["input_foc"]))
        e.bind("<FocusOut>", lambda ev: brd.config(bg=C["input_br"]))
        if placeholder and not var.get():
            e.insert(0, placeholder)
            e.config(fg=C["hint"])
            def _fi(ev, en=e, ph=placeholder, v=var):
                if en.get() == ph:
                    en.delete(0, tk.END); en.config(fg=C["label"])
            def _fo(ev, en=e, ph=placeholder, v=var):
                if not en.get():
                    en.insert(0, ph); en.config(fg=C["hint"])
                if en.get() == ph: v.set("")
            e.bind("<FocusIn>",  _fi)
            e.bind("<FocusOut>", _fo)

    def _pw_field(self, parent, label, var, eye_attr, show_attr):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=5)
        tk.Label(wrap, text=label, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X, pady=(0, 3))
        brd = tk.Frame(wrap, bg=C["input_br"], padx=1, pady=1)
        brd.pack(fill=X)
        inner = tk.Frame(brd, bg=C["white"])
        inner.pack(fill=X)
        e = tk.Entry(inner, textvariable=var,
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["label"],
                     relief=FLAT, bd=0, show="•", insertwidth=2)
        e.pack(side=LEFT, fill=X, expand=True, ipady=9, padx=(10, 0))
        e.bind("<FocusIn>",  lambda ev: brd.config(bg=C["input_foc"]))
        e.bind("<FocusOut>", lambda ev: brd.config(bg=C["input_br"]))
        eye = tk.Label(inner, text="👁", font=("Segoe UI Emoji", 11),
                       bg=C["white"], fg=C["hint"], padx=10, cursor="hand2")
        eye.pack(side=RIGHT)
        setattr(self, eye_attr, eye)
        def _toggle(ev, en=e, attr=show_attr, ey=eye):
            new = not getattr(self, attr)
            setattr(self, attr, new)
            en.config(show="" if new else "•")
            ey.config(fg=C["accent"] if new else C["hint"])
        eye.bind("<Button-1>", _toggle)

    def _role_picker(self, parent):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=6)
        tk.Label(wrap, text="Role *", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X, pady=(0, 8))

        grid = tk.Frame(wrap, bg=C["white"])
        grid.pack(fill=X)

        # 3-column grid for roles
        MAX_COLS = 3
        for col in range(MAX_COLS):
            grid.columnconfigure(col, weight=1)

        self._role_btns = {}
        for idx, role in enumerate(ROLES):
            row_idx = idx // MAX_COLS
            col_idx = idx % MAX_COLS

            label, fg, bg, icon = _role_display(role)
            btn = tk.Frame(grid, bg=C["white"],
                           highlightbackground=C["input_br"],
                           highlightthickness=1, cursor="hand2")
            btn.grid(row=row_idx, column=col_idx, padx=4, pady=4, sticky=EW)

            inn = tk.Frame(btn, bg=C["white"])
            inn.pack(padx=6, pady=8)

            tk.Label(inn, text=icon, font=("Segoe UI Emoji", 16), bg=C["white"]).pack()
            tk.Label(inn, text=label, font=("Segoe UI", 8, "bold"),
                     bg=C["white"], fg=C["label"]).pack()

            for w in[btn, inn] + list(inn.winfo_children()):
                w.bind("<Button-1>", lambda e, ro=role: self._select_role(ro))

            self._role_btns[role] = (btn, inn)

    def _select_role(self, role):
        self.v_role.set(role)
        label, fg, bg, icon = _role_display(role)
        for r, (btn, inn) in self._role_btns.items():
            if r == role:
                btn.config(bg=bg, highlightbackground=fg)
                inn.config(bg=bg)
                for ch in inn.winfo_children():
                    try: ch.config(bg=bg, fg=fg)
                    except: pass
            else:
                btn.config(bg=C["white"], highlightbackground=C["input_br"])
                inn.config(bg=C["white"])
                for ch in inn.winfo_children():
                    try: ch.config(bg=C["white"], fg=C["label"])
                    except: pass

    def _check_strength(self):
        pw = self.v_password.get()
        if not pw:
            self.v_pw_strength.set("")
            return
        score = sum([
            len(pw) >= 8,
            any(c.isupper() for c in pw),
            any(c.islower() for c in pw),
            any(c.isdigit() for c in pw),
            any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in pw),
        ])
        levels =[
            (1, "Weak",        C["red"]),
            (2, "Fair",        C["gold"]),
            (3, "Good",        C["gold"]),
            (4, "Strong",      C["accent"]),
            (5, "Very Strong", C["accent"]),
        ]
        text, color = "Weak", C["red"]
        for threshold, lbl, col in levels:
            if score >= threshold:
                text, color = lbl, col
        self.v_pw_strength.set(f"Password strength: {text}")
        self._strength_lbl.config(fg=color)

    # ── submit ────────────────────────────────────────────────────────────────
    def _submit(self):
        self.v_ferror.set("")
        username = self.v_username.get().strip().lower()
        role     = self.v_role.get()
        pw       = self.v_password.get()
        cpw      = self.v_confirm.get()

        if not username:
            self.v_ferror.set("⚠   Username is required.")
            return

        for s in self._all_staff:
            if s.get("username", "").lower() == username:
                if self._edit_id and s.get("id") == self._edit_id:
                    continue
                self.v_ferror.set(f"⚠   Username \"{username}\" is already taken.")
                return

        if not self._edit_id:
            if not pw:
                self.v_ferror.set("⚠   Password is required.")
                return
            if len(pw) < 6:
                self.v_ferror.set("⚠   Password must be at least 6 characters.")
                return
            if pw != cpw:
                self.v_ferror.set("⚠   Passwords do not match.")
                return

        # Protection: Prevent changing role if it's the last admin
        if self._edit_id:
            old_role = self._existing.get("role", "")
            if old_role == "admin" and role != "admin":
                admin_count = sum(1 for s in self._all_staff if s.get("role") == "admin")
                if admin_count <= 1:
                    self.v_ferror.set("⚠   Cannot change role. This is the only admin account.")
                    return

        payload = {"username": username, "role": role}

        if pw:
            if pw != cpw:
                self.v_ferror.set("⚠   Passwords do not match.")
                return
            payload["password"] = _hash_pw(pw)

        if not self._edit_id and "password" not in payload:
            self.v_ferror.set("⚠   Password is required for new staff.")
            return

        self.save_btn.config(state=DISABLED, text="Saving…")
        self.update()

        try:
            self._on_save(payload)
            self.destroy()
        except Exception as e:
            self.v_ferror.set(f"⚠  {e}")
            self.save_btn.config(state=NORMAL,
                                 text="Update Staff" if self._edit_id else "Save Staff")


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN SCREEN
# ═════════════════════════════════════════════════════════════════════════════
class StaffScreen(tk.Frame):

    COLS =[
        ("",             36,  CENTER),
        ("Staff Member", 200, W),
        ("Role",         120, CENTER),
        ("Username",     130, W),
        ("Added",        100, CENTER),
        ("Actions",      120, CENTER),
    ]

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db       = db
        self._all      =[]
        self._filtered =[]

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build()
        self._load()

    # ─────────────────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ─────────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_stats()
        self._build_table()

    # ── Top bar ──────────────────────────────────────────────────────────────
    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, sticky=EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        tk.Label(left, text="Staff Management",
                 font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text="Manage staff accounts, roles and access",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)

        right = tk.Frame(inner, bg=C["white"])
        right.pack(side=RIGHT)

        sw = tk.Frame(right, bg=C["input_br"], padx=1, pady=1)
        sw.pack(side=LEFT, padx=(0, 12))
        si = tk.Frame(sw, bg=C["white"])
        si.pack()
        tk.Label(si, text="🔍", font=("Segoe UI Emoji", 10),
                 bg=C["white"], fg=C["hint"], padx=8).pack(side=LEFT)
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._search())
        tk.Entry(si, textvariable=self.v_search,
                 font=("Segoe UI", 10),
                 bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, width=20,
                 insertwidth=2).pack(side=LEFT, ipady=8, padx=(0, 10))

        add_btn = tk.Button(right, text="＋  Add Staff",
                            font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"],
                            activebackground=C["accent_dk"],
                            activeforeground=C["white"],
                            relief=FLAT, bd=0, padx=18, pady=9,
                            cursor="hand2", command=self._open_add)
        add_btn.pack(side=LEFT)
        add_btn.bind("<Enter>", lambda e: add_btn.config(bg=C["accent_dk"]))
        add_btn.bind("<Leave>", lambda e: add_btn.config(bg=C["accent"]))

    # ── Stats bar (Responsive 6-column Grid) ─────────────────────────────────
    def _build_stats(self):
        bar = tk.Frame(self, bg=C["bg"])
        bar.grid(row=1, column=0, sticky=EW, padx=24, pady=(14, 0))

        self._stat_labels = {}

        # Create a 6-column grid for the stat cards to wrap gracefully
        MAX_STATS_COLS = 6
        for i in range(MAX_STATS_COLS):
            bar.columnconfigure(i, weight=1)

        # 1. Total Staff Card
        self._s_total = self._stat(bar, "Total Staff", "0", C["label"], C["white"], 0, 0)

        # 2. Iterate through all roles and map them to the grid
        col, row = 1, 0
        for r in ROLES:
            if col >= MAX_STATS_COLS:
                col = 0
                row += 1

            lbl_name, fg, bg, _ = _role_display(r)
            self._stat_labels[r] = self._stat(bar, lbl_name, "0", fg, bg, row, col)
            col += 1

    def _stat(self, parent, label, value, fg, bg, r, c):
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.grid(row=r, column=c, padx=(0, 10), pady=(0, 10), sticky=NSEW)

        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(fill=X, padx=16, pady=12)

        lbl = tk.Label(inner, text=value, font=("Segoe UI", 22, "bold"), bg="transparent", fg="white")
        lbl.pack(anchor=W)
        tk.Label(inner, text=label, font=("Segoe UI", 11, "bold"), bg="transparent", fg="white").pack(anchor=W)

        return lbl

    # ── Table ────────────────────────────────────────────────────────────────
    def _build_table(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=2, column=0, sticky=NSEW, padx=24, pady=16)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(1, weight=1)

        hdr = tk.Frame(wrap, bg=C["header_bg"])
        hdr.grid(row=0, column=0, sticky=EW)
        for i, (title, w, anchor) in enumerate(self.COLS):
            tk.Label(hdr, text=title.upper(),
                     font=("Segoe UI", 7, "bold"),
                     bg=C["header_bg"], fg=C["header_fg"],
                     width=w//7, anchor=anchor,
                     padx=10, pady=10).grid(row=0, column=i, sticky=EW)
            hdr.columnconfigure(i, weight=1 if i == 1 else 0)

        cw = tk.Frame(wrap, bg=C["white"],
                      highlightbackground=C["border"], highlightthickness=1)
        cw.grid(row=1, column=0, sticky=NSEW)
        cw.columnconfigure(0, weight=1)
        cw.rowconfigure(0, weight=1)

        self.tc = tk.Canvas(cw, bg=C["white"], highlightthickness=0)
        vsb = tb.Scrollbar(cw, orient=VERTICAL, command=self.tc.yview)
        self.tc.configure(yscrollcommand=vsb.set)
        self.tc.grid(row=0, column=0, sticky=NSEW)
        vsb.grid(row=0, column=1, sticky=NS)

        self.ti = tk.Frame(self.tc, bg=C["white"])
        self._tcw = self.tc.create_window((0, 0), window=self.ti, anchor=NW)
        self.ti.bind("<Configure>", lambda e:
            self.tc.configure(scrollregion=self.tc.bbox("all")))
        self.tc.bind("<Configure>", lambda e:
            self.tc.itemconfig(self._tcw, width=e.width))
        self.tc.bind_all("<MouseWheel>", lambda e:
            self.tc.yview_scroll(int(-1*(e.delta/120)), "units"))

    # ─────────────────────────────────────────────────────────────────────────────
    #  DATA
    # ─────────────────────────────────────────────────────────────────────────────
    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    def _load(self):
        try:
            self._all = self._get_db().get("staff") or[]
        except Exception as e:
            print(f"[staff] load error: {e}")
            self._all =[]
        self._filtered = list(self._all)
        self._update_stats()
        self._render_table()

    def _update_stats(self):
        self._s_total.config(text=str(len(self._all)))

        # Dynamically calculate count for every role in the list
        for role in ROLES:
            count = sum(1 for s in self._all if s.get("role", "") == role)
            if role in self._stat_labels:
                self._stat_labels[role].config(text=str(count))

    def _search(self):
        q = self.v_search.get().strip().lower()
        self._filtered =[
            s for s in self._all
            if not q
            or q in str(s.get("username", "")).lower()
            or q in str(s.get("role", "")).lower()
        ]
        self._render_table()

    # ─────────────────────────────────────────────────────────────────────────────
    #  TABLE RENDER
    # ─────────────────────────────────────────────────────────────────────────────
    def _render_table(self):
        for w in self.ti.winfo_children():
            w.destroy()

        if not self._filtered:
            empty = tk.Frame(self.ti, bg=C["white"])
            empty.pack(fill=BOTH, expand=True, pady=20)
            tk.Label(empty, text="👥", font=("Segoe UI Emoji", 36),
                     bg=C["white"], fg=C["border"]).pack(pady=(50, 8))
            msg = ("No staff match that search."
                   if self.v_search.get()
                   else "No staff yet. Click ＋ Add Staff to get started.")
            tk.Label(empty, text=msg, font=("Segoe UI", 9),
                     bg=C["white"], fg=C["hint"]).pack()
            return

        for i, s in enumerate(self._filtered):
            self._render_row(i, s)

    def _render_row(self, idx, staff):
        sid      = staff.get("id", 0)
        username = staff.get("username", "—")
        role     = staff.get("role", "lab_tech")
        added    = str(staff.get("created_at", ""))[:10] or "—"
        bg       = C["white"] if idx % 2 == 0 else C["row_alt"]

        label, fg, rbg, icon = _role_display(role)
        fg_av, av_bg = _avatar_color(username)

        row = tk.Frame(self.ti, bg=bg)
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        ct = tk.Frame(row, bg=bg)
        ct.pack(fill=X)

        # Avatar canvas
        av = tk.Canvas(ct, width=40, height=40, bg=bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(14, 8), pady=10)
        av.create_oval(2, 2, 38, 38, fill=av_bg, outline="")
        av.create_text(20, 20, text=username[:2].upper(),
                       font=("Segoe UI", 10, "bold"), fill=fg_av)
        av.create_text(32, 32, text=icon, font=("Segoe UI Emoji", 9))

        # Name column
        nc = tk.Frame(ct, bg=bg)
        nc.pack(side=LEFT, fill=X, expand=True, pady=10)
        tk.Label(nc, text=username, font=("Segoe UI", 10, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        tk.Label(nc, text=f"ID #{sid:04d}", font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"], anchor=W).pack(anchor=W)

        # Role badge
        tk.Label(ct, text=label, font=("Segoe UI", 8, "bold"),
                 fg=fg, bg=rbg, padx=10, pady=4,
                 width=120//7).pack(side=LEFT, padx=8)

        # Username
        tk.Label(ct, text=username, font=("Segoe UI", 9),
                 bg=bg, fg=C["sub"], width=130//7, anchor=W).pack(side=LEFT)

        # Date added
        tk.Label(ct, text=added, font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"], width=100//7, anchor=CENTER).pack(side=LEFT)

        # Actions
        act = tk.Frame(ct, bg=bg)
        act.pack(side=LEFT, padx=10)

        def _action_btn(parent, text, fg, bg_c, cmd):
            b = tk.Label(parent, text=text, font=("Segoe UI Emoji", 11),
                         bg=bg_c, fg=fg, padx=7, pady=4, cursor="hand2")
            b.pack(side=LEFT, padx=2)
            b.bind("<Button-1>", lambda e: cmd())
            return b

        _action_btn(act, "✎",  C["blue"], C["blue_lt"], lambda s=staff: self._open_edit(s))
        _action_btn(act, "🔑", C["gold"], C["gold_lt"], lambda s=staff: self._reset_password(s))
        _action_btn(act, "🗑", C["red"],  C["red_lt"],  lambda s=staff: self._confirm_delete(s))

        # Hover
        targets =[row, ct, nc, av, act]
        def _on(e):
            for t in targets: t.config(bg=C["row_hover"])
            for ch in ct.winfo_children():
                try: ch.config(bg=C["row_hover"])
                except: pass
        def _off(e):
            for t in targets: t.config(bg=bg)
            for ch in ct.winfo_children():
                try: ch.config(bg=bg)
                except: pass
        row.bind("<Enter>", _on); row.bind("<Leave>", _off)
        ct.bind("<Enter>",  _on); ct.bind("<Leave>",  _off)

    # ─────────────────────────────────────────────────────────────────────────────
    #  DIALOG LAUNCHERS
    # ─────────────────────────────────────────────────────────────────────────────
    def _open_add(self):
        def _on_save(payload):
            self._get_db().post("staff", payload)
            self._load()

        StaffFormDialog(
            self.winfo_toplevel(),
            title="Add Staff Member",
            on_save=_on_save,
            all_staff=self._all,
        )

    def _open_edit(self, staff):
        def _on_save(payload):
            self._get_db().put("staff", staff.get("id"), payload)
            self._load()

        StaffFormDialog(
            self.winfo_toplevel(),
            title="Edit Staff Member",
            on_save=_on_save,
            existing=staff,
            all_staff=self._all,
        )

    # ─────────────────────────────────────────────────────────────────────────────
    #  RESET PASSWORD DIALOG
    # ─────────────────────────────────────────────────────────────────────────────
    def _reset_password(self, staff):
        dlg = tk.Toplevel(self.winfo_toplevel())
        dlg.title("Reset Password")
        dlg.resizable(False, False)
        dlg.configure(bg=C["white"])
        dlg.grab_set()
        dlg.focus_set()

        W, H = 400, 340
        dlg.update_idletasks()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        dlg.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")

        # Accent stripe
        tk.Frame(dlg, bg=C["gold"], height=5).pack(fill=X)

        inner = tk.Frame(dlg, bg=C["white"])
        inner.pack(fill=BOTH, expand=True, padx=28, pady=20)

        tk.Label(inner, text="🔑  Reset Password",
                 font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(inner, text=f"Staff member: {staff.get('username', '')}",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(4, 14))
        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=(0, 14))

        v_new  = tk.StringVar()
        v_conf = tk.StringVar()
        v_err  = tk.StringVar()

        for lbl_text, var in[("New Password", v_new), ("Confirm Password", v_conf)]:
            tk.Label(inner, text=lbl_text,
                     font=("Segoe UI", 9, "bold"),
                     bg=C["white"], fg=C["label"]).pack(anchor=W)
            brd = tk.Frame(inner, bg=C["input_br"], padx=1, pady=1)
            brd.pack(fill=X, pady=(3, 10))
            fi  = tk.Frame(brd, bg=C["white"])
            fi.pack(fill=X)
            e = tk.Entry(fi, textvariable=var,
                         font=("Segoe UI", 10),
                         bg=C["white"], fg=C["label"],
                         relief=FLAT, bd=0, show="•")
            e.pack(fill=X, ipady=8, padx=10)
            e.bind("<FocusIn>",  lambda ev, b=brd: b.config(bg=C["input_foc"]))
            e.bind("<FocusOut>", lambda ev, b=brd: b.config(bg=C["input_br"]))

        tk.Label(inner, textvariable=v_err,
                 font=("Segoe UI", 8), fg=C["error"],
                 bg=C["white"]).pack(anchor=W, pady=(0, 4))

        def _do_reset():
            pw   = v_new.get()
            conf = v_conf.get()
            if not pw:
                v_err.set("⚠   Enter a new password."); return
            if len(pw) < 6:
                v_err.set("⚠   Minimum 6 characters."); return
            if pw != conf:
                v_err.set("⚠   Passwords do not match."); return
            try:
                self._get_db().put("staff", staff.get("id"),
                                   {"password": _hash_pw(pw)})
                dlg.destroy()
                messagebox.showinfo(
                    "Done",
                    f"Password reset for {staff.get('username', '')}.",
                    parent=self.winfo_toplevel())
            except Exception as e:
                v_err.set(f"⚠  {e}")

        btn_row = tk.Frame(inner, bg=C["white"])
        btn_row.pack(fill=X, pady=(4, 0))

        tk.Button(btn_row, text="Cancel",
                  font=("Segoe UI", 9, "bold"),
                  bg=C["white"], fg=C["sub"],
                  activebackground=C["row_alt"],
                  relief=FLAT, bd=0, padx=16, pady=9,
                  cursor="hand2", command=dlg.destroy).pack(side=RIGHT, padx=(8, 0))

        reset_btn = tk.Button(btn_row, text="Reset Password",
                              font=("Segoe UI", 10, "bold"),
                              bg=C["gold"], fg=C["white"],
                              activebackground="#e0a200",
                              relief=FLAT, bd=0, padx=16, pady=10,
                              cursor="hand2", command=_do_reset)
        reset_btn.pack(side=RIGHT)

        dlg.bind("<Return>", lambda e: _do_reset())
        dlg.bind("<Escape>", lambda e: dlg.destroy())

    # ─────────────────────────────────────────────────────────────────────────────
    #  DELETE (With Protection)
    # ─────────────────────────────────────────────────────────────────────────────
    def _confirm_delete(self, staff):
        if staff.get("role") == "admin":
            admin_count = sum(1 for s in self._all if s.get("role") == "admin")
            if admin_count <= 1:
                messagebox.showerror(
                    "Action Denied",
                    "Cannot delete the only remaining admin account.",
                    parent=self.winfo_toplevel()
                )
                return

        uname = staff.get("username", "this staff member")
        if not messagebox.askyesno(
                "Confirm Delete",
                f"Delete staff member \"{uname}\"?\n\nThis action cannot be undone.",
                icon="warning",
                parent=self.winfo_toplevel()):
            return
        try:
            self._get_db().delete("staff", staff.get("id"))
            self._load()
        except Exception as e:
            messagebox.showerror("Error", str(e), parent=self.winfo_toplevel())
