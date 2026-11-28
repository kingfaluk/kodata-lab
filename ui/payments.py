"""
ui/payments.py
==============
Payments management.
- Summary cards: Collected, Pending, Partial, Fully Paid totals
- Filter tabs (All / Unpaid / Partial / Paid)
- Table of orders with total cost, paid amount, balance, status
- Record payment (centred DIALOG — replaces slide-in panel)
- Print receipt as PDF
- View previous payments per order
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox
from datetime import datetime
import subprocess, platform
import sqlite3

from data_service import auth
from database.db import DB_NAME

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
    "overlay":    "#0F172A",
}

STATUS_META = {
    "Paid":    (C["accent"], C["accent_lt"], "✓"),
    "Partial": (C["gold"],   C["gold_lt"],   "◐"),
    "Unpaid":  (C["red"],    C["red_lt"],    "✕"),
}

PAYMENT_METHODS = ["Cash", "Mobile Money", "Bank Transfer", "Card", "Other"]

AVATAR_COLORS =[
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


# ═════════════════════════════════════════════════════════════════════════════
#  PAYMENT DIALOG  (replaces the old slide-in panel)
# ═════════════════════════════════════════════════════════════════════════════
class PaymentDialog(tk.Toplevel):
    """
    Modal dialog centred on screen for recording a payment.
    Accepts a callback `on_save(amount, method, reference)` that is called
    when the user confirms.  The dialog handles its own validation UI.
    """

    def __init__(self, parent, order, patient, on_save):
        super().__init__(parent)
        self._order   = order
        self._patient = patient
        self._on_save = on_save

        # Window chrome
        self.title(f"Record Payment — Order #{order.get('id', 0):04d}")
        self.resizable(False, False)
        self.configure(bg=C["white"])
        self.grab_set()          # modal
        self.focus_set()

        # Size & centre
        dlg_w, dlg_h = 520, 640
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x  = (sw - dlg_w) // 2
        y  = (sh - dlg_h) // 2
        self.geometry(f"{dlg_w}x{dlg_h}+{x}+{y}")

        self._build()

    # ── build ────────────────────────────────────────────────────────────────
    def _build(self):
        order   = self._order
        patient = self._patient

        # ── Accent top bar ────────────────────────────────────────────────────
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)

        # ── Header row ────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=C["white"])
        hdr.pack(fill=X, padx=24, pady=(18, 0))

        left_hdr = tk.Frame(hdr, bg=C["white"])
        left_hdr.pack(side=LEFT, fill=X, expand=True)
        tk.Label(left_hdr, text="💳  Record Payment",
                 font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left_hdr,
                 text=f"Order #{order.get('id', 0):04d}  ·  {patient.get('full_name', '—')}",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(2, 0))

        close_btn = tk.Label(hdr, text="✕",
                             font=("Segoe UI", 14),
                             bg=C["white"], fg=C["hint"],
                             cursor="hand2", padx=4)
        close_btn.pack(side=RIGHT, anchor=N)
        close_btn.bind("<Button-1>", lambda e: self.destroy())
        close_btn.bind("<Enter>",    lambda e: close_btn.config(fg=C["label"]))
        close_btn.bind("<Leave>",    lambda e: close_btn.config(fg=C["hint"]))

        tk.Frame(self, bg=C["border"], height=1).pack(fill=X, pady=(14, 0))

        # ── Account summary strip ─────────────────────────────────────────────
        strip = tk.Frame(self, bg=C["blue_lt"])
        strip.pack(fill=X)
        sin = tk.Frame(strip, bg=C["blue_lt"])
        sin.pack(fill=X, padx=24, pady=14)

        totals_frame = tk.Frame(sin, bg=C["white"],
                                highlightbackground=C["border"],
                                highlightthickness=1)
        totals_frame.pack(fill=X)

        rows_data = [
            ("Total Order Cost",    _fmt_ugx(order["_cost"]),    C["label"]),
            ("Amount Already Paid", _fmt_ugx(order["_paid"]),    C["accent"]),
            ("Remaining Balance",   _fmt_ugx(order["_balance"]), C["red"]),
        ]
        for i, (lbl, val, fg) in enumerate(rows_data):
            bg_row = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(totals_frame, bg=bg_row)
            r.pack(fill=X)
            tk.Label(r, text=lbl,
                     font=("Segoe UI", 9),
                     bg=bg_row, fg=C["sub"],
                     padx=16, pady=9).pack(side=LEFT)
            tk.Label(r, text=val,
                     font=("Segoe UI", 11, "bold"),
                     bg=bg_row, fg=fg,
                     padx=16, pady=9).pack(side=RIGHT)

        tk.Frame(self, bg=C["border"], height=1).pack(fill=X)

        # ── Scrollable form body ───────────────────────────────────────────────
        sc_wrap = tk.Frame(self, bg=C["white"])
        sc_wrap.pack(fill=BOTH, expand=True)

        canvas = tk.Canvas(sc_wrap, bg=C["white"], highlightthickness=0)
        vsb    = tb.Scrollbar(sc_wrap, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side=LEFT, fill=BOTH, expand=True)
        vsb.pack(side=RIGHT, fill=Y)

        body = tk.Frame(canvas, bg=C["white"])
        win  = canvas.create_window((0, 0), window=body, anchor=NW)

        body.bind("<Configure>",
                  lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(win, width=e.width))
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        pad = tk.Frame(body, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=18)

        # ── Amount field ────────────────────────────────────────────────────────
        tk.Label(pad, text="Amount Tendered / Received *",
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X)

        self.v_amount = tk.StringVar()
        amt_brd = tk.Frame(pad, bg=C["input_br"], padx=1, pady=1)
        amt_brd.pack(fill=X, pady=(4, 6))
        amt_in = tk.Frame(amt_brd, bg=C["white"])
        amt_in.pack(fill=X)
        tk.Label(amt_in, text="UGX",
                 font=("Segoe UI", 13, "bold"),
                 bg=C["white"], fg=C["sub"], padx=14).pack(side=LEFT)
        amt_e = tk.Entry(amt_in, textvariable=self.v_amount,
                         font=("Segoe UI", 20, "bold"),
                         bg=C["white"], fg=C["label"],
                         relief=FLAT, bd=0, insertwidth=2)
        amt_e.pack(fill=X, ipady=12, padx=(0, 10))
        amt_e.bind("<FocusIn>",  lambda ev: amt_brd.config(bg=C["input_foc"]))
        amt_e.bind("<FocusOut>", lambda ev: amt_brd.config(bg=C["input_br"]))
        amt_e.focus_set()

        # ── Live Change / Remainder Indicator (Business Logic) ────────────────
        self.v_change = tk.StringVar(value="")
        self._change_lbl = tk.Label(pad, textvariable=self.v_change,
                                    font=("Segoe UI", 9, "bold"),
                                    bg=C["white"], fg=C["sub"], anchor=W)
        self._change_lbl.pack(fill=X, pady=(0, 10))

        def _on_amt_change(*args):
            try:
                val_str = self.v_amount.get().strip().replace(",", "")
                if not val_str:
                    self.v_change.set("")
                    return
                val = float(val_str)
                bal = self._order["_balance"]
                if val > bal:
                    change = val - bal
                    self.v_change.set(f"💵 Change to return: {_fmt_ugx(change)}")
                    self._change_lbl.config(fg=C["blue"])
                elif val < bal:
                    rem = bal - val
                    self.v_change.set(f"Remaining balance will be: {_fmt_ugx(rem)}")
                    self._change_lbl.config(fg=C["gold"])
                else:
                    self.v_change.set("✓ Order will be fully paid.")
                    self._change_lbl.config(fg=C["accent_dk"])
            except Exception:
                self.v_change.set("")

        self.v_amount.trace_add("write", _on_amt_change)

        # ── Quick-fill row ──────────────────────────────────────────────────────
        qf = tk.Frame(pad, bg=C["white"])
        qf.pack(fill=X, pady=(0, 16))
        tk.Label(qf, text="Quick-fill:",
                 font=("Segoe UI", 8, "bold"),
                 bg=C["white"], fg=C["hint"]).pack(side=LEFT, padx=(0, 10))

        def _fill_full():
            self.v_amount.set(f"{self._order['_balance']:.0f}")

        def _fill_half():
            self.v_amount.set(f"{self._order['_balance']/2:.0f}")

        for text, cmd, fg, bg_c in[
            ("Full Balance", _fill_full, C["accent"], C["accent_lt"]),
            ("Half Balance", _fill_half, C["gold"],   C["gold_lt"]),
        ]:
            lbl = tk.Label(qf, text=text,
                           font=("Segoe UI", 8, "bold"),
                           bg=bg_c, fg=fg,
                           padx=12, pady=5, cursor="hand2")
            lbl.pack(side=LEFT, padx=(0, 8))
            lbl.bind("<Button-1>", lambda e, fn=cmd: fn())

        # ── Payment method ──────────────────────────────────────────────────────
        tk.Label(pad, text="Payment Method",
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"],
                 anchor=W).pack(fill=X, pady=(4, 6))

        self.v_method = tk.StringVar(value=PAYMENT_METHODS[0])
        self._method_btns = {}
        mrow1 = tk.Frame(pad, bg=C["white"])
        mrow1.pack(anchor=W)
        mrow2 = tk.Frame(pad, bg=C["white"])
        mrow2.pack(anchor=W, pady=(4, 14))

        for i, m in enumerate(PAYMENT_METHODS):
            row_frame = mrow1 if i < 3 else mrow2
            b = tk.Label(row_frame, text=m,
                         font=("Segoe UI", 8, "bold"),
                         bg=C["white"], fg=C["sub"],
                         padx=12, pady=6, cursor="hand2",
                         highlightbackground=C["input_br"],
                         highlightthickness=1)
            b.pack(side=LEFT, padx=(0, 8))
            b.bind("<Button-1>", lambda e, mth=m: self._sel_method(mth))
            self._method_btns[m] = b
        self._sel_method(PAYMENT_METHODS[0])

        # ── Reference ────────────────────────────────────────────────────────────
        tk.Label(pad, text="Reference / Transaction ID (optional)",
                 font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X)
        self.v_ref = tk.StringVar()
        ref_brd = tk.Frame(pad, bg=C["input_br"], padx=1, pady=1)
        ref_brd.pack(fill=X, pady=(4, 10))
        ref_in = tk.Frame(ref_brd, bg=C["white"])
        ref_in.pack(fill=X)
        ref_e = tk.Entry(ref_in, textvariable=self.v_ref,
                         font=("Segoe UI", 11),
                         bg=C["white"], fg=C["label"],
                         relief=FLAT, bd=0, insertwidth=2)
        ref_e.pack(fill=X, ipady=10, padx=12)
        ref_e.bind("<FocusIn>",  lambda ev: ref_brd.config(bg=C["input_foc"]))
        ref_e.bind("<FocusOut>", lambda ev: ref_brd.config(bg=C["input_br"]))

        # ── Error label ───────────────────────────────────────────────────────────
        self.v_perror = tk.StringVar()
        self._err_lbl = tk.Label(pad, textvariable=self.v_perror,
                                 font=("Segoe UI", 8), fg=C["error"],
                                 bg=C["white"], wraplength=450, justify=LEFT)
        self._err_lbl.pack(anchor=W, pady=(2, 0))

        # ── Action buttons ──────────────────────────────────────────────────────
        tk.Frame(pad, bg=C["border"], height=1).pack(fill=X, pady=(12, 0))

        btn_row = tk.Frame(pad, bg=C["white"])
        btn_row.pack(fill=X, pady=(12, 4))

        cancel_btn = tk.Button(btn_row, text="Cancel",
                               font=("Segoe UI", 9, "bold"),
                               bg=C["white"], fg=C["sub"],
                               activebackground=C["row_alt"],
                               relief=FLAT, bd=0, padx=20, pady=10,
                               cursor="hand2",
                               command=self.destroy)
        cancel_btn.pack(side=RIGHT, padx=(8, 0))

        self.save_btn = tk.Button(btn_row, text="💳  PROCESS PAYMENT",
                                  font=("Segoe UI", 11, "bold"),
                                  bg=C["accent"], fg=C["white"],
                                  activebackground=C["accent_dk"],
                                  activeforeground=C["white"],
                                  relief=FLAT, bd=0, padx=24, pady=12,
                                  cursor="hand2",
                                  command=self._submit)
        self.save_btn.pack(side=RIGHT)
        self.save_btn.bind("<Enter>", lambda e: self.save_btn.config(bg=C["accent_dk"]))
        self.save_btn.bind("<Leave>", lambda e: self.save_btn.config(bg=C["accent"]))

        # Allow Enter key to submit
        self.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self.destroy())

    # ── helpers ───────────────────────────────────────────────────────────────
    def _sel_method(self, m):
        self.v_method.set(m)
        for k, b in self._method_btns.items():
            if k == m:
                b.config(bg=C["label"], fg=C["white"],
                         highlightbackground=C["label"])
            else:
                b.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])

    def _submit(self):
        self.v_perror.set("")
        amt_raw = self.v_amount.get().strip().replace(",", "")

        if not amt_raw:
            self.v_perror.set("⚠   Please enter an amount to receive.")
            return
        try:
            amount_tendered = float(amt_raw)
        except ValueError:
            self.v_perror.set("⚠   Amount must be a valid number.")
            return
        if amount_tendered <= 0:
            self.v_perror.set("⚠   Amount must be greater than zero.")
            return

        self.save_btn.config(state=DISABLED, text="Processing…")
        self.update()

        try:
            self._on_save(amount_tendered, self.v_method.get(), self.v_ref.get().strip())
            self.destroy()
        except Exception as e:
            self.v_perror.set(f"⚠  {e}")
            self.save_btn.config(state=NORMAL, text="💳  PROCESS PAYMENT")


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN SCREEN
# ═════════════════════════════════════════════════════════════════════════════
class PaymentsScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db         = db
        self._orders     = []
        self._patients   = []
        self._tests      =[]
        self._components = []
        self._comp_cache = {}
        self._payments   =[]
        self._org        = {}
        self._enriched   = []
        self._filtered   =[]
        self._filter_stat = "All"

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
        tk.Label(left, text="Payments & Billing",
                 font=("Georgia", 18, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left,
                 text="Manage patient balances, process payments, and print receipts",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)

        right = tk.Frame(inner, bg=C["white"])
        right.pack(side=RIGHT)

        sw = tk.Frame(right, bg=C["input_br"], padx=1, pady=1)
        sw.pack(side=LEFT)
        si = tk.Frame(sw, bg=C["white"])
        si.pack()
        tk.Label(si, text="🔍", font=("Segoe UI Emoji", 10),
                 bg=C["white"], fg=C["hint"], padx=8).pack(side=LEFT)
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._apply_filter())
        tk.Entry(si, textvariable=self.v_search,
                 font=("Segoe UI", 10),
                 bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, width=24,
                 insertwidth=2).pack(side=LEFT, ipady=8)

    # ── Stats / filter chips ─────────────────────────────────────────────────
    def _build_stats(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=1, column=0, sticky=EW, padx=24, pady=(14, 0))

        cards = tk.Frame(wrap, bg=C["bg"])
        cards.pack(fill=X)

        self._s_collected = self._stat(cards, "Collected Revenue", _fmt_ugx(0), C["accent"], C["accent_lt"], "💰")
        self._s_pending   = self._stat(cards, "Unpaid Orders",     _fmt_ugx(0), C["red"],    C["red_lt"],    "⏳")
        self._s_partial   = self._stat(cards, "Partial Balances",  _fmt_ugx(0), C["gold"],   C["gold_lt"],   "◐")
        self._s_grand     = self._stat(cards, "Grand Total",       _fmt_ugx(0), C["label"],  C["white"],     "📊")

        chip_row = tk.Frame(wrap, bg=C["bg"])
        chip_row.pack(fill=X, pady=(16, 0))
        tk.Label(chip_row, text="FILTER BY STATUS:",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["bg"], fg=C["hint"]).pack(side=LEFT, padx=(0, 8))

        self._chips = {}
        for name in ["All", "Unpaid", "Partial", "Paid"]:
            c = tk.Label(chip_row, text=name,
                         font=("Segoe UI", 8, "bold"),
                         bg=C["white"], fg=C["sub"],
                         padx=12, pady=5, cursor="hand2",
                         highlightbackground=C["input_br"],
                         highlightthickness=1)
            c.pack(side=LEFT, padx=(0, 8))
            c.bind("<Button-1>", lambda e, n=name: self._set_filter(n))
            self._chips[name] = c
        self._set_filter("All")

    def _stat(self, parent, label, value, fg, bg, icon):
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.pack(side=LEFT, padx=7, fill=X, expand=True)
        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(padx=16, pady=14, fill=X)
        top_row = tk.Frame(inner, bg="transparent", corner_radius=0)
        top_row.pack(fill=X)
        tk.Label(top_row, text=icon, font=("Segoe UI Emoji", 14),
                 bg="transparent", fg="white").pack(side=RIGHT)
        tk.Label(top_row, text=label, font=("Segoe UI", 11, "bold"),
                 bg="transparent", fg="white").pack(side=LEFT, anchor=W)
        lbl = tk.Label(inner, text=value,
                       font=("Segoe UI", 24, "bold"),
                       bg="transparent", fg="white")
        lbl.pack(anchor=W, pady=(6, 0))
        return lbl

    def _set_filter(self, name):
        self._filter_stat = name
        for k, c in self._chips.items():
            if k == name:
                if k == "All":
                    c.config(bg=C["label"], fg=C["white"],
                             highlightbackground=C["label"])
                else:
                    fg, bg, _ = STATUS_META.get(k, (C["sub"], C["row_alt"], ""))
                    c.config(bg=bg, fg=fg, highlightbackground=fg)
            else:
                c.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])
        self._apply_filter()

    # ── Table ────────────────────────────────────────────────────────────────
    def _build_table(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=2, column=0, sticky=NSEW, padx=24, pady=16)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        card = tk.Frame(wrap, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        card.grid(row=0, column=0, sticky=NSEW)
        card.columnconfigure(0, weight=1)
        card.rowconfigure(0, weight=1)

        self.tc = tk.Canvas(card, bg=C["white"], highlightthickness=0)
        vsb = tb.Scrollbar(card, orient=VERTICAL, command=self.tc.yview)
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
    #  DATA LOAD & ENRICH
    # ─────────────────────────────────────────────────────────────────────────────
    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    def _load(self):
        try:
            db = self._get_db()
            self._orders     = db.get("test_orders") or []
            self._patients   = db.get("patients") or[]
            self._tests      = db.get("tests") or[]
            self._components = db.get("test_components") or []
            self._payments   = db.get("payments") or[]

            orgs = db.get("organizations") or []
            self._org = orgs[0] if orgs else {}

            self._comp_cache = {str(c.get("id")): c for c in self._components}
        except Exception as e:
            print(f"[payments] load error: {e}")

        self._enrich_orders()
        self._update_stats()
        self._apply_filter()

    def _enrich_orders(self):
        tests_map = {str(t.get("id")): t for t in self._tests}
        db = self._get_db()
        try:
            items = db.get("result_items") or []
        except Exception:
            items =[]

        order_tests = {}
        for it in items:
            comp = self._comp_cache.get(str(it.get("component_id")))
            if not comp:
                continue
            oid_str = str(it.get("order_id"))
            order_tests.setdefault(oid_str, set()).add(str(comp.get("test_id")))

        pay_totals = {}
        for p in self._payments:
            oid_str = str(p.get("order_id"))
            try:
                amt = float(p.get("amount", 0) or 0)
            except (ValueError, TypeError):
                amt = 0.0
            pay_totals[oid_str] = pay_totals.get(oid_str, 0.0) + amt

        self._enriched =[]
        for o in self._orders:
            oid_str = str(o.get("id"))
            tids = order_tests.get(oid_str, set())
            cost = sum(float(tests_map.get(t, {}).get("price", 0) or 0) for t in tids)
            paid = pay_totals.get(oid_str, 0.0)
            bal  = max(0.0, cost - paid)

            if cost == 0:
                pay_status = "—"
            elif paid <= 0:
                pay_status = "Unpaid"
            elif bal <= 0.01:
                pay_status = "Paid"
            else:
                pay_status = "Partial"

            # Bring fully paid legacy Pending orders into the explicit workflow.
            if pay_status == "Paid" and o.get("status") in (
                    "Pending", "Ordered/Awaiting Payment"):
                db.put("test_orders", o.get("id"), {"status": "Paid/Authorized"})
                o["status"] = "Paid/Authorized"

            e = dict(o)
            e["_cost"]       = cost
            e["_paid"]       = paid
            e["_balance"]    = bal
            e["_pay_status"] = pay_status
            e["_test_count"] = len(tids)
            self._enriched.append(e)

    def _update_stats(self):
        collected = sum(e["_paid"]    for e in self._enriched)
        unpaid    = sum(e["_cost"]    for e in self._enriched if e["_pay_status"] == "Unpaid")
        partial   = sum(e["_balance"] for e in self._enriched if e["_pay_status"] == "Partial")
        grand     = sum(e["_cost"]    for e in self._enriched)
        self._s_collected.config(text=_fmt_ugx(collected))
        self._s_pending.config(text=_fmt_ugx(unpaid))
        self._s_partial.config(text=_fmt_ugx(partial))
        self._s_grand.config(text=_fmt_ugx(grand))

    def _apply_filter(self):
        if not hasattr(self, "ti"):
            return
        rows = list(self._enriched)
        q = self.v_search.get().strip().lower() if hasattr(self, "v_search") else ""

        if self._filter_stat != "All":
            rows = [e for e in rows if e["_pay_status"] == self._filter_stat]

        if q:
            pt_map = {str(p.get("id")): p.get("full_name", "") for p in self._patients}
            rows =[e for e in rows
                    if q in pt_map.get(str(e.get("patient_id")), "").lower()
                    or q in str(e.get("id", "")).lower()]

        rows.sort(key=lambda o: o.get("order_date", ""), reverse=True)
        self._filtered = rows
        self._render_table()

    # ─────────────────────────────────────────────────────────────────────────────
    #  TABLE RENDER
    # ─────────────────────────────────────────────────────────────────────────────
    def _render_table(self):
        if not hasattr(self, "ti"):
            return
        for w in self.ti.winfo_children():
            w.destroy()

        if not self._filtered:
            empty = tk.Frame(self.ti, bg=C["white"])
            empty.pack(fill=BOTH, expand=True, pady=40)
            tk.Label(empty, text="💳", font=("Segoe UI Emoji", 40),
                     bg=C["white"], fg=C["border"]).pack(pady=(20, 10))
            tk.Label(empty, text="No payments or orders found.",
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["hint"]).pack()
            return

        hdr = tk.Frame(self.ti, bg=C["header_bg"])
        hdr.pack(fill=X)
        for title, w in[("Patient Details", 34),
                          ("Order #",        10),
                          ("Total Cost",     12),
                          ("Paid",           12),
                          ("Balance",        12),
                          ("Status",         12),
                          ("Actions",        20)]:
            tk.Label(hdr, text=title.upper(),
                     font=("Segoe UI", 7, "bold"),
                     bg=C["header_bg"], fg=C["header_fg"],
                     padx=12, pady=10, width=w, anchor=W).pack(side=LEFT)

        pt_map = {str(p.get("id")): p for p in self._patients}
        for i, e in enumerate(self._filtered):
            self._render_row(i, e, pt_map)

    def _render_row(self, idx, order, pt_map):
        try:
            oid = int(order.get("id", 0))
        except (ValueError, TypeError):
            oid = 0

        patient = pt_map.get(str(order.get("patient_id")), {})
        name    = patient.get("full_name", "Unknown")
        cost    = order["_cost"]
        paid    = order["_paid"]
        bal     = order["_balance"]
        pstat   = order["_pay_status"]
        bg      = C["white"] if idx % 2 == 0 else C["row_alt"]

        fg_s, bg_s, icon_s = STATUS_META.get(pstat, (C["sub"], C["row_alt"], "—"))
        fg_av, bg_av       = _avatar_color(name)

        row = tk.Frame(self.ti, bg=bg)
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        ct = tk.Frame(row, bg=bg)
        ct.pack(fill=X)

        # Patient column
        pt_col = tk.Frame(ct, bg=bg, width=34*7)
        pt_col.pack(side=LEFT, padx=(12, 0), pady=12)
        pt_col.pack_propagate(False)

        av = tk.Canvas(pt_col, width=36, height=36, bg=bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(0, 10))
        av.create_oval(2, 2, 34, 34, fill=bg_av, outline="")
        initials = "".join(x[0].upper() for x in (name or "?").split()[:2])
        av.create_text(18, 18, text=initials,
                       font=("Segoe UI", 9, "bold"), fill=fg_av)

        nc = tk.Frame(pt_col, bg=bg)
        nc.pack(side=LEFT, fill=X)
        tk.Label(nc, text=name,
                 font=("Segoe UI", 10, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        tk.Label(nc, text=f"Patient ID #{patient.get('id', 0):04d}",
                 font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"], anchor=W).pack(anchor=W)

        # Order #
        tk.Label(ct, text=f"#{oid:04d}",
                 font=("Segoe UI", 9, "bold"),
                 bg=bg, fg=C["sub"],
                 padx=12, pady=16, width=10, anchor=W).pack(side=LEFT)
        # Total
        tk.Label(ct, text=_fmt_ugx(cost),
                 font=("Segoe UI", 10),
                 bg=bg, fg=C["label"],
                 padx=12, pady=16, width=12, anchor=W).pack(side=LEFT)
        # Paid
        tk.Label(ct, text=_fmt_ugx(paid),
                 font=("Segoe UI", 10, "bold"),
                 bg=bg, fg=C["accent"] if paid > 0 else C["hint"],
                 padx=12, pady=16, width=12, anchor=W).pack(side=LEFT)
        # Balance
        tk.Label(ct, text=_fmt_ugx(bal),
                 font=("Segoe UI", 10, "bold"),
                 bg=bg, fg=C["red"] if bal > 0 else C["accent"],
                 padx=12, pady=16, width=12, anchor=W).pack(side=LEFT)
        # Status badge
        sc = tk.Frame(ct, bg=bg, width=12*7)
        sc.pack(side=LEFT, pady=16, padx=12)
        sc.pack_propagate(False)
        tk.Label(sc, text=f"{icon_s} {pstat.upper()}",
                 font=("Segoe UI", 7, "bold"),
                 fg=fg_s, bg=bg_s, padx=10, pady=4).pack(anchor=W)

        # Actions
        act = tk.Frame(ct, bg=bg)
        act.pack(side=RIGHT, padx=16)

        print_btn = tk.Label(act, text="🖨",
                             font=("Segoe UI Emoji", 12),
                             bg=C["gold_lt"], fg=C["gold"],
                             padx=10, pady=6, cursor="hand2")
        print_btn.pack(side=RIGHT, padx=4)
        print_btn.bind("<Button-1>", lambda e, o=order: self._print_receipt(o))

        view_btn = tk.Label(act, text="👁",
                            font=("Segoe UI Emoji", 12),
                            bg=C["blue_lt"], fg=C["blue"],
                            padx=10, pady=6, cursor="hand2")
        view_btn.pack(side=RIGHT, padx=4)
        view_btn.bind("<Button-1>", lambda e, o=order: self._view_history(o))

        if bal > 0:
            pay_btn = tk.Label(act, text="💳 PAY NOW",
                               font=("Segoe UI", 8, "bold"),
                               bg=C["accent"], fg=C["white"],
                               padx=14, pady=6, cursor="hand2")
            pay_btn.pack(side=RIGHT, padx=4)
            pay_btn.bind("<Button-1>", lambda e, o=order: self._open_pay_dialog(o))
            pay_btn.bind("<Enter>", lambda e, w=pay_btn: w.config(bg=C["accent_dk"]))
            pay_btn.bind("<Leave>", lambda e, w=pay_btn: w.config(bg=C["accent"]))

        # Hover effect
        hover_targets =[row, ct, pt_col, nc, av, act, sc]

        def _on(e):
            for t in hover_targets:
                t.config(bg=C["row_hover"])
            for child in ct.winfo_children():
                if isinstance(child, tk.Label) and child.cget("bg") == bg:
                    child.config(bg=C["row_hover"])

        def _off(e):
            for t in hover_targets:
                t.config(bg=bg)
            for child in ct.winfo_children():
                if isinstance(child, tk.Label) and child.cget("bg") == C["row_hover"]:
                    child.config(bg=bg)

        row.bind("<Enter>", _on); row.bind("<Leave>", _off)
        ct.bind("<Enter>",  _on); ct.bind("<Leave>",  _off)

    # ─────────────────────────────────────────────────────────────────────────────
    #  PAYMENT DIALOG — open (Handles core POS Business Logic)
    # ─────────────────────────────────────────────────────────────────────────────
    def _open_pay_dialog(self, order):
        patient = next((p for p in self._patients
                        if str(p.get("id")) == str(order.get("patient_id"))), {})

        def _on_save(tendered_amount, method, reference):
            balance = order["_balance"]

            # --- TRUE BUSINESS LOGIC ---
            # Never record an overpayment into revenue. Capping applied payment at the balance.
            if tendered_amount > balance:
                applied_amount = balance
                change_due     = tendered_amount - balance
            else:
                applied_amount = tendered_amount
                change_due     = 0

            new_balance = max(0, balance - applied_amount)

            # SAFELY MERGE REFERENCE INTO THE METHOD STRING!
            new_payment = {
                "order_id":   order.get("id"),
                "patient_id": order.get("patient_id"),
                "amount":     float(applied_amount),
                "balance":    float(new_balance),
                "method":     method,
                "reference":  (reference or "").strip() or None,
                "received_by": (auth.user or {}).get("id"),
                "status":     "Paid" if new_balance <= 0 else "Partial",
                "paid_at":    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }

            try:
                # Use data_service to post
                self._get_db().post("payments", new_payment)
            except Exception as e:
                # GUARANTEE FALLBACK: Force a direct SQLite insert if data_service fails silently
                print(f"[payments] Warning: data_service wrapper failed, using direct sqlite3. Error: {e}")
                conn = sqlite3.connect(DB_NAME)
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO saas_payments
                        (order_id, patient_id, amount, balance, method, reference,
                         received_by, status, paid_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    new_payment["order_id"],
                    new_payment["patient_id"],
                    new_payment["amount"],
                    new_payment["balance"],
                    new_payment["method"],
                    new_payment["reference"],
                    new_payment["received_by"],
                    new_payment["status"],
                    new_payment["paid_at"]
                ))
                new_payment["id"] = cursor.lastrowid # capture ID
                conn.commit()
                conn.close()

            if new_balance <= 0 and order.get("status") in (
                    "Pending", "Ordered/Awaiting Payment"):
                self._get_db().put("test_orders", order.get("id"), {
                    "status": "Paid/Authorized"
                })

            # FORCE RELOAD to fetch the newly written DB record
            self._load()

            # --- ANTI CACHE PROTECTION ---
            # If the database caching layer doesn't return the new record immediately upon self._load(),
            # we manually inject the new payment into our memory so the UI and history update NOW.
            if not any(str(p.get("order_id")) == str(new_payment["order_id"]) and p.get("paid_at") == new_payment["paid_at"] for p in self._payments):
                self._payments.append(new_payment)
                # Re-run the table enrichments with the injected memory data
                self._enrich_orders()
                self._update_stats()
                self._apply_filter()

            # Find updated order locally so the receipt doesn't show outdated figures
            updated_order = next((o for o in self._enriched if str(o.get("id")) == str(order.get("id"))), order)

            if change_due > 0:
                msg = (f"Payment Recorded Successfully!\n\n"
                       f"Amount Tendered:\t{_fmt_ugx(tendered_amount)}\n"
                       f"Applied to Bill:\t{_fmt_ugx(applied_amount)}\n"
                       f"💵 CHANGE DUE:\t{_fmt_ugx(change_due)}\n\n"
                       f"Would you like to print the receipt now?")
            else:
                msg = (f"Payment of {_fmt_ugx(applied_amount)} recorded successfully.\n\n"
                       f"Would you like to print the receipt now?")

            # POS auto-prompt for receipt printing
            if messagebox.askyesno("Payment Summary", msg, parent=self.winfo_toplevel()):
                self._print_receipt(updated_order)

        PaymentDialog(self.winfo_toplevel(), order, patient, _on_save)

    # ─────────────────────────────────────────────────────────────────────────────
    #  PAYMENT HISTORY VIEW
    # ─────────────────────────────────────────────────────────────────────────────
    def _view_history(self, order):
        oid_str    = str(order.get("id"))
        order_pays =[p for p in self._payments if str(p.get("order_id")) == oid_str]

        dlg = tk.Toplevel(self)
        try:
            oid_disp = int(order.get("id", 0))
        except (ValueError, TypeError):
            oid_disp = 0

        dlg.title(f"Payment History — Order #{oid_disp:04d}")
        dlg.resizable(False, False)
        dlg.configure(bg=C["white"])
        dlg.grab_set()

        dlg_w, dlg_h = 540, 460
        dlg.update_idletasks()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        dlg.geometry(f"{dlg_w}x{dlg_h}+{(sw-dlg_w)//2}+{(sh-dlg_h)//2}")

        hdr = tk.Frame(dlg, bg=C["header_bg"])
        hdr.pack(fill=X)
        tk.Label(hdr, text="💳  Payment History",
                 font=("Georgia", 15, "bold"),
                 bg=C["header_bg"], fg=C["white"],
                 padx=20, pady=16).pack(side=LEFT)

        pt   = next((p for p in self._patients
                     if str(p.get("id")) == str(order.get("patient_id"))), {})
        summ = tk.Frame(dlg, bg=C["blue_lt"])
        summ.pack(fill=X, padx=20, pady=(16, 8))
        sin  = tk.Frame(summ, bg=C["blue_lt"])
        sin.pack(fill=X, padx=16, pady=12)
        tk.Label(sin, text=pt.get("full_name", "—"),
                 font=("Segoe UI", 12, "bold"),
                 bg=C["blue_lt"], fg=C["label"]).pack(anchor='w')
        tk.Label(sin,
                 text=f"Order #{oid_disp:04d}  ·  Total Cost: {_fmt_ugx(order['_cost'])}",
                 font=("Segoe UI", 9),
                 bg=C["blue_lt"], fg=C["sub"]).pack(anchor='w')

        list_frame = tk.Frame(dlg, bg=C["white"],
                              highlightbackground=C["border"], highlightthickness=1)
        list_frame.pack(fill=BOTH, expand=True, padx=20, pady=8)

        if not order_pays:
            tk.Label(list_frame,
                     text="No payments recorded for this order yet.",
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["hint"], pady=50).pack()
        else:
            h_row = tk.Frame(list_frame, bg=C["header_bg"])
            h_row.pack(fill=X)
            for title, ww in[("Date & Time", 16), ("Method", 20),
                               ("Amount", 12),     ("Status", 10)]:
                tk.Label(h_row, text=title.upper(),
                         font=("Segoe UI", 7, "bold"),
                         bg=C["header_bg"], fg=C["header_fg"],
                         padx=10, pady=10, width=ww, anchor=W).pack(side=LEFT)

            order_pays.sort(key=lambda p: p.get("paid_at", ""), reverse=True)
            for i, p in enumerate(order_pays):
                bg = C["white"] if i % 2 == 0 else C["row_alt"]
                r  = tk.Frame(list_frame, bg=bg)
                r.pack(fill=X)
                dt_s = str(p.get("paid_at", ""))[:16].replace("T", " ")
                tk.Label(r, text=dt_s, font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                         padx=10, pady=10, width=16, anchor=W).pack(side=LEFT)

                method_txt = p.get("method", "—")
                # Truncate method to prevent squishing if long reference
                if len(method_txt) > 20: method_txt = method_txt[:18] + ".."
                tk.Label(r, text=method_txt, font=("Segoe UI", 8), bg=bg,
                         fg=C["sub"], padx=10, pady=10, width=20, anchor=W).pack(side=LEFT)

                tk.Label(r, text=_fmt_ugx(p.get("amount", 0)),
                         font=("Segoe UI", 9, "bold"), bg=bg, fg=C["accent"],
                         padx=10, pady=10, width=12, anchor=W).pack(side=LEFT)
                st       = p.get("status", "Paid")
                fg_s, bg_s, _ = STATUS_META.get(st, (C["sub"], C["row_alt"], ""))
                tk.Label(r, text=st.upper(), font=("Segoe UI", 7, "bold"),
                         fg=fg_s, bg=bg_s, padx=10, pady=4).pack(side=LEFT, padx=10, pady=10)

        tk.Button(dlg, text="Close Window",
                  font=("Segoe UI", 9, "bold"),
                  bg=C["white"], fg=C["sub"],
                  activebackground=C["row_alt"],
                  relief=FLAT, bd=0, padx=20, pady=10,
                  cursor="hand2", command=dlg.destroy).pack(pady=12)

    # ─────────────────────────────────────────────────────────────────────────────
    #  PRINT RECEIPT (PDF)
    # ─────────────────────────────────────────────────────────────────────────────
    def _print_receipt(self, order):
        try:
            from reportlab.lib.pagesizes import A5
            from reportlab.pdfgen import canvas as rl_canvas
            from reportlab.lib.units import mm
            from reportlab.lib.utils import ImageReader
        except ImportError:
            messagebox.showwarning(
                "Missing Library",
                "Install reportlab to enable PDF receipts:\n\npip install reportlab")
            return

        try:
            oid_disp = int(order.get("id", 0))
        except (ValueError, TypeError):
            oid_disp = 0

        oid_str   = str(order.get("id"))
        patient   = next((p for p in self._patients
                          if str(p.get("id")) == str(order.get("patient_id"))), {})
        tests_map = {str(t.get("id")): t for t in self._tests}

        db    = self._get_db()
        items = db.get("result_items") or[]
        order_tests = set()
        for it in items:
            if str(it.get("order_id")) != oid_str:
                continue
            comp = self._comp_cache.get(str(it.get("component_id")))
            if comp:
                order_tests.add(str(comp.get("test_id")))

        receipts_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        os.makedirs(receipts_dir, exist_ok=True)
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(receipts_dir, f"receipt_{oid_disp:04d}_{ts}.pdf")

        pdf    = rl_canvas.Canvas(path, pagesize=A5)
        width  = 148 * mm
        height = 210 * mm
        y      = height - 15 * mm

        logo_path = self._org.get("logo")
        if logo_path and os.path.exists(str(logo_path)):
            logo_size = 16 * mm
            try:
                pdf.drawImage(ImageReader(str(logo_path)),
                              width/2 - logo_size/2, y - logo_size,
                              width=logo_size, height=logo_size,
                              preserveAspectRatio=True, mask="auto")
                y -= logo_size + 3 * mm
            except Exception:
                pass

        org_name = self._org.get("name", "Kodata ltd")
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawCentredString(width/2, y, org_name)
        y -= 6 * mm

        if self._org.get("address"):
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString(width/2, y, self._org["address"])
            y -= 4 * mm

        contact = " · ".join(filter(None, [
            self._org.get("phone"), self._org.get("email")]))
        if contact:
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString(width/2, y, contact)
            y -= 4 * mm

        if self._org.get("lab_reg_no"):
            pdf.setFont("Helvetica", 7)
            pdf.drawCentredString(width/2, y,
                                  f"Reg No: {self._org['lab_reg_no']}")
            y -= 5 * mm

        pdf.setStrokeColorRGB(0, 0.78, 0.59)
        pdf.setLineWidth(1.5)
        pdf.line(15*mm, y, width - 15*mm, y)
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawCentredString(width/2, y, "PAYMENT RECEIPT")
        y -= 8 * mm

        left_col  = 15 * mm
        right_col = 80 * mm

        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(left_col, y, "Receipt No:")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(left_col + 22*mm, y, f"#{oid_disp:04d}")
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(right_col, y, "Date:")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(right_col + 14*mm, y,
                       datetime.now().strftime("%d %b %Y  %H:%M"))
        y -= 6 * mm

        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(left_col, y, "Patient:")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(left_col + 22*mm, y, patient.get("full_name", "—"))
        y -= 6 * mm

        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(left_col, y, "Phone:")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(left_col + 22*mm, y, patient.get("phone", "—") or "—")
        y -= 10 * mm

        pdf.setFillColorRGB(0.06, 0.09, 0.16)
        pdf.rect(15*mm, y - 2*mm, width - 30*mm, 7*mm, stroke=0, fill=1)
        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(18*mm, y + 1*mm, "TEST")
        pdf.drawRightString(width - 18*mm, y + 1*mm, "AMOUNT")
        pdf.setFillColorRGB(0, 0, 0)
        y -= 9 * mm

        pdf.setFont("Helvetica", 9)
        total = 0
        for tid in order_tests:
            test  = tests_map.get(tid, {})
            tname = test.get("test_name", "—")
            try:
                price = float(test.get("price", 0) or 0)
            except (ValueError, TypeError):
                price = 0.0
            total += price
            pdf.drawString(18*mm, y, tname[:45])
            pdf.drawRightString(width - 18*mm, y, f"{price:,.0f}")
            y -= 5 * mm

        y -= 4 * mm
        pdf.setLineWidth(0.5)
        pdf.line(15*mm, y, width - 15*mm, y)
        y -= 6 * mm

        paid    = order.get("_paid", 0)
        balance = order.get("_balance", 0)

        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(18*mm, y, "TOTAL")
        pdf.drawRightString(width - 18*mm, y, f"UGX {total:,.0f}")
        y -= 6 * mm

        pdf.setFont("Helvetica", 9)
        pdf.setFillColorRGB(0, 0.78, 0.59)
        pdf.drawString(18*mm, y, "Amount Paid")
        pdf.drawRightString(width - 18*mm, y, f"UGX {paid:,.0f}")
        y -= 5 * mm

        pdf.setFillColorRGB(1, 0.28, 0.34) if balance > 0 else pdf.setFillColorRGB(0, 0.78, 0.59)
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(18*mm, y, "Balance Due")
        pdf.drawRightString(width - 18*mm, y, f"UGX {balance:,.0f}")
        pdf.setFillColorRGB(0, 0, 0)
        y -= 15 * mm

        status = order.get("_pay_status", "—")
        if status == "Paid":
            pdf.setFillColorRGB(0, 0.78, 0.59)
            pdf.setFont("Helvetica-Bold", 20)
            pdf.drawCentredString(width/2, y, "✓  PAID  ✓")
        elif status == "Partial":
            pdf.setFillColorRGB(1, 0.72, 0)
            pdf.setFont("Helvetica-Bold", 16)
            pdf.drawCentredString(width/2, y, "◐ PARTIAL ◐")
        elif status == "Unpaid":
            pdf.setFillColorRGB(1, 0.28, 0.34)
            pdf.setFont("Helvetica-Bold", 16)
            pdf.drawCentredString(width/2, y, "UNPAID")

        pdf.setFillColorRGB(0, 0, 0)
        pdf.setFont("Helvetica", 7)
        pdf.setFillColorRGB(0.5, 0.5, 0.5)
        pdf.drawCentredString(width/2, 12*mm,
                              "Thank you for choosing us · Keep this receipt")
        pdf.drawCentredString(width/2, 8*mm,
                              f"Served by: {(auth.user or {}).get('username', '—')}")
        pdf.save()

        try:
            if platform.system() == "Windows":
                os.startfile(path)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:
            messagebox.showinfo("Receipt Saved",
                                f"Receipt saved to:\n{path}\n\nCould not auto-open: {e}")
            return
        messagebox.showinfo("Receipt Generated", f"Receipt saved to:\n{path}")
