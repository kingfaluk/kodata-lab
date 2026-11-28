"""
ui/dashboard.py
===============
Landing screen shown right after login.
KPI cards (patients, orders today, pending results, revenue, low stock),
quick-action shortcuts into the other screens, and a recent-orders feed.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ttkbootstrap.constants import *
from datetime import datetime, date

from data_service import auth
from permissions import can_access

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
    "purple":     "#8B5CF6",
    "purple_lt":  "#F3EEFF",
    "label":      "#0F172A",
    "sub":        "#0F172A",
    "hint":       "#0F172A",
    "row_alt":    "#F8FAFC",
    "row_hover":  "#F0FDF8",
    "header_bg":  "#0F172A",
    "section_bg": "#F8FAFC",
}

STATUS_META = {
    "Pending":   (C["gold"],   C["gold_lt"],   "⏳"),
    "Collected": (C["blue"],   C["blue_lt"],   "🧪"),
    "Completed": (C["accent"], C["accent_lt"], "✓"),
    "Cancelled": (C["red"],    C["red_lt"],    "✕"),
}

AVATAR_COLORS = [
    ("#0066FF", "#EBF2FF"), ("#00C896", "#E6FAF4"),
    ("#FF6B6B", "#FFF0F0"), ("#FFB800", "#FFFBEB"),
    ("#8B5CF6", "#F3EEFF"), ("#EC4899", "#FDF2F8"),
]


def _avatar_color(name):
    idx = sum(ord(c) for c in (name or "?")) % len(AVATAR_COLORS)
    return AVATAR_COLORS[idx]


def _fmt_ugx(amount):
    try:
        return f"UGX {float(amount):,.0f}"
    except Exception:
        return "UGX 0"


def _greeting():
    h = datetime.now().hour
    if h < 12:
        return "Good morning"
    if h < 17:
        return "Good afternoon"
    return "Good evening"


class DashboardScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db = db

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        self._build()
        self._load()

    # ─────────────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ─────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_header()
        self._build_quick_actions()
        self._build_kpis()
        self._build_lower_row()

    def _build_header(self):
        top = tk.Frame(self, bg=C["white"], corner_radius=14)
        top.grid(row=0, column=0, sticky=EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=28, pady=18)

        user = auth.user or {}
        name = (user.get("username") or "there").title()

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        tk.Label(left, text=f"{_greeting()}, {name} 👋",
                 font=("Segoe UI", 22, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text=datetime.now().strftime("%A, %d %B %Y"),
                 font=("Segoe UI", 11, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(3, 0))

    def _build_quick_actions(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=1, column=0, sticky=EW, padx=28, pady=(16, 0))

        role = (auth.user or {}).get("role", "")
        actions = [
            ("👤＋", "New Patient",  "patients", C["blue"],   C["blue_lt"]),
            ("🧾＋", "New Order",    "orders",   C["accent"], C["accent_lt"]),
            ("🔬",   "Enter Results","results",  C["purple"], C["purple_lt"]),
            ("💳",   "Payments",     "payments", C["gold"],   C["gold_lt"]),
        ]
        actions = [a for a in actions if can_access(role, a[2])]
        if not actions:
            tk.Label(wrap, text="No quick actions available for your role.",
                     font=("Segoe UI", 11, "bold"), bg=C["bg"], fg=C["label"]).pack(anchor=W)
            return
        for icon, label, nav_key, fg, bg in actions:
            card = tk.Frame(wrap, bg=bg, cursor="hand2", corner_radius=14)
            card.pack(side=LEFT, padx=7, fill=X, expand=True)
            inner = tk.Frame(card, bg="transparent", corner_radius=0)
            inner.pack(fill=X, padx=18, pady=14)
            tk.Label(inner, text=icon, font=("Segoe UI Emoji", 16),
                     bg="transparent", fg=fg).pack(side=LEFT)
            tk.Label(inner, text=label, font=("Segoe UI", 12, "bold"),
                     bg="transparent", fg=C["label"]).pack(side=LEFT, padx=(10, 0))
            for w in (card, inner, *inner.winfo_children()):
                w.bind("<Button-1>", lambda e, k=nav_key: self._navigate(k))

    def _build_kpis(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=2, column=0, sticky=EW, padx=28, pady=(16, 0))

        self._k_patients = self._kpi_card(wrap, "Total Patients", "0", C["blue"],   C["blue_lt"],   "👤")
        self._k_today     = self._kpi_card(wrap, "Orders Today",   "0", C["accent"], C["accent_lt"], "🧾")
        self._k_pending    = self._kpi_card(wrap, "Pending Results","0", C["gold"],   C["gold_lt"],   "⏳")
        self._k_revenue   = self._kpi_card(wrap, "Revenue Today",  "UGX 0", C["purple"], C["purple_lt"], "💰")
        self._k_lowstock  = self._kpi_card(wrap, "Low Stock Items","0", C["red"],    C["red_lt"],    "📦")

    def _kpi_card(self, parent, label, value, fg, bg, icon):
        # Solid semantic cards match the Pharmacy dashboard design.
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.pack(side=LEFT, padx=7, fill=X, expand=True)
        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(fill=X, padx=18, pady=16)
        top = tk.Frame(inner, bg="transparent", corner_radius=0)
        top.pack(fill=X)
        tk.Label(top, text=icon, font=("Segoe UI Emoji", 14),
                 bg="transparent", fg="white").pack(side=LEFT)
        tk.Label(top, text=label, font=("Segoe UI", 11, "bold"),
                 bg="transparent", fg="white").pack(side=LEFT, padx=8)
        lbl = tk.Label(inner, text=value, font=("Segoe UI", 24, "bold"),
                       bg="transparent", fg="white")
        lbl.pack(anchor=W, pady=(4, 0))
        return lbl

    def _build_lower_row(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=3, column=0, sticky=NSEW, padx=28, pady=(18, 18))
        wrap.columnconfigure(0, weight=2)
        wrap.columnconfigure(1, weight=1)
        wrap.rowconfigure(0, weight=1)

        # ── Recent orders ────────────────────────────────────────────────
        recent_card = tk.Frame(wrap, bg=C["white"], corner_radius=14)
        recent_card.grid(row=0, column=0, sticky=NSEW, padx=(0, 14))
        recent_card.columnconfigure(0, weight=1)
        recent_card.rowconfigure(1, weight=1)

        rh = tk.Frame(recent_card, bg=C["white"])
        rh.grid(row=0, column=0, sticky=EW, padx=20, pady=14)
        tk.Label(rh, text="🧾 Recent Orders", font=("Segoe UI", 12, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        view_all = tk.Label(rh, text="View All →", font=("Segoe UI", 9, "bold"),
                            bg=C["white"], fg=C["accent"], cursor="hand2")
        view_all.pack(side=RIGHT)
        view_all.bind("<Button-1>", lambda e: self._navigate("orders"))

        tk.Frame(recent_card, bg=C["border"], height=1).grid(row=0, column=0, sticky="ews", padx=0)

        self._recent_list = tk.Frame(recent_card, bg=C["white"])
        self._recent_list.grid(row=1, column=0, sticky=NSEW, padx=0, pady=(0, 10))

        # ── Low stock alerts ─────────────────────────────────────────────
        stock_card = tk.Frame(wrap, bg=C["white"], corner_radius=14)
        stock_card.grid(row=0, column=1, sticky=NSEW)
        stock_card.columnconfigure(0, weight=1)
        stock_card.rowconfigure(1, weight=1)

        sh = tk.Frame(stock_card, bg=C["white"])
        sh.grid(row=0, column=0, sticky=EW, padx=20, pady=14)
        tk.Label(sh, text="📦 Low Stock Alerts", font=("Segoe UI", 12, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        view_inv = tk.Label(sh, text="Manage →", font=("Segoe UI", 9, "bold"),
                            bg=C["white"], fg=C["accent"], cursor="hand2")
        view_inv.pack(side=RIGHT)
        view_inv.bind("<Button-1>", lambda e: self._navigate("tests"))

        tk.Frame(stock_card, bg=C["border"], height=1).grid(row=0, column=0, sticky="ews", padx=0)

        self._stock_list = tk.Frame(stock_card, bg=C["white"])
        self._stock_list.grid(row=1, column=0, sticky=NSEW, padx=0, pady=(0, 10))

    # ─────────────────────────────────────────────────────────────────────────
    #  NAVIGATION (delegates to MainApp's sidebar switch)
    # ─────────────────────────────────────────────────────────────────────────
    def _navigate(self, key):
        top = self.winfo_toplevel()
        if hasattr(top, "_switch"):
            top._switch(key)

    # ─────────────────────────────────────────────────────────────────────────
    #  DATA
    # ─────────────────────────────────────────────────────────────────────────
    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    def _load(self):
        db = self._get_db()
        try:
            patients   = db.get("patients") or []
            orders     = db.get("test_orders") or []
            payments   = db.get("payments") or []
            tests      = db.get("tests") or []
            components = db.get("test_components") or []
            items      = db.get("result_items") or []
            inventory  = db.get("inventory_items") or []
        except Exception as e:
            print(f"[dashboard] load error: {e}")
            patients = orders = payments = tests = components = items = inventory = []

        today = str(date.today())

        # KPI: total patients
        self._k_patients.config(text=str(len(patients)))

        # KPI: orders today
        orders_today = [o for o in orders if str(o.get("order_date", "")).startswith(today)]
        self._k_today.config(text=str(len(orders_today)))

        # KPI: pending results (orders not yet Completed)
        pending = sum(1 for o in orders if o.get("status") in ("Pending", "Collected"))
        self._k_pending.config(text=str(pending))

        # KPI: revenue today
        revenue_today = sum(
            float(p.get("amount", 0) or 0)
            for p in payments
            if str(p.get("paid_at", "")).startswith(today)
        )
        self._k_revenue.config(text=_fmt_ugx(revenue_today))

        # KPI: low stock items
        low_stock = [
            i for i in inventory
            if float(i.get("quantity_in_stock", 0) or 0) <= float(i.get("reorder_level", 0) or 0)
        ]
        self._k_lowstock.config(text=str(len(low_stock)))

        self._render_recent_orders(orders, patients)
        self._render_low_stock(low_stock)

    def _render_recent_orders(self, orders, patients):
        for w in self._recent_list.winfo_children():
            w.destroy()

        pt_map = {p.get("id"): p for p in patients}
        rows = sorted(orders, key=lambda o: o.get("order_date", ""), reverse=True)[:6]

        if not rows:
            tk.Label(self._recent_list, text="No orders yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"],
                     pady=24).pack()
            return

        for i, o in enumerate(rows):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            patient = pt_map.get(o.get("patient_id"), {})
            name = patient.get("full_name", "Unknown")
            status = o.get("status", "Pending")
            fg_s, bg_s, icon_s = STATUS_META.get(status, (C["sub"], C["row_alt"], "•"))
            fg_av, bg_av = _avatar_color(name)

            row = tk.Frame(self._recent_list, bg=bg)
            row.pack(fill=X, padx=20)
            ct = tk.Frame(row, bg=bg)
            ct.pack(fill=X, pady=8)

            av = tk.Canvas(ct, width=32, height=32, bg=bg, highlightthickness=0)
            av.pack(side=LEFT, padx=(0, 10))
            av.create_oval(2, 2, 30, 30, fill=bg_av, outline="")
            initials = "".join(x[0].upper() for x in (name or "?").split()[:2])
            av.create_text(16, 16, text=initials, font=("Segoe UI", 8, "bold"), fill=fg_av)

            nc = tk.Frame(ct, bg=bg)
            nc.pack(side=LEFT, fill=X, expand=True)
            tk.Label(nc, text=name, font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
            tk.Label(nc, text=f"Order #{o.get('id', 0):04d}", font=("Segoe UI", 7),
                     bg=bg, fg=C["hint"], anchor=W).pack(anchor=W)

            tk.Label(ct, text=f"{icon_s} {status}", font=("Segoe UI", 7, "bold"),
                     fg=fg_s, bg=bg_s, padx=8, pady=3).pack(side=RIGHT)

    def _render_low_stock(self, low_stock):
        for w in self._stock_list.winfo_children():
            w.destroy()

        if not low_stock:
            tk.Label(self._stock_list, text="✓ All stock levels are healthy.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["accent_dk"],
                     pady=24).pack()
            return

        for i, item in enumerate(low_stock[:8]):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            row = tk.Frame(self._stock_list, bg=bg)
            row.pack(fill=X, padx=20)
            ct = tk.Frame(row, bg=bg)
            ct.pack(fill=X, pady=7)

            nc = tk.Frame(ct, bg=bg)
            nc.pack(side=LEFT, fill=X, expand=True)
            tk.Label(nc, text=item.get("name", "Unknown"), font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
            tk.Label(nc, text=item.get("unit", ""), font=("Segoe UI", 7),
                     bg=bg, fg=C["hint"], anchor=W).pack(anchor=W)

            stock = float(item.get("quantity_in_stock", 0) or 0)
            tk.Label(ct, text=f"{stock:g} left", font=("Segoe UI", 8, "bold"),
                     fg=C["red"], bg=C["red_lt"], padx=8, pady=3).pack(side=RIGHT)
