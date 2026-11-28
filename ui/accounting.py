"""
ui/accounting.py
=================
Books of Account — the same accounting business logic Pharmacy has
(chart of accounts, double-entry journal, expenses, trial balance, cash
reconciliation), reimplemented here in Lab's own visual style.

Tabs:
  1. Expenses          — record + list expenses (auto-posts a journal entry)
  2. Trial Balance     — debit/credit totals per account over a date range
  3. Chart of Accounts — manage accounts (system accounts can't be deactivated)
  4. Journal           — browse journal entries and drill into their lines
  5. Reconciliation    — daily cash count vs. expected cash from payments

Matching Pharmacy's actual behaviour: only Expenses auto-post a journal
entry. Nothing else writes to the ledger automatically.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox, filedialog
from datetime import date, datetime
import subprocess, platform

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

from data_service import auth
from database import db as accdb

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
}

ACCOUNT_TYPE_NORMAL = {
    "asset": "debit", "expense": "debit",
    "liability": "credit", "equity": "credit", "revenue": "credit",
}

TYPE_LABELS = {
    "asset": "Assets", "liability": "Liabilities", "equity": "Equity",
    "revenue": "Revenue", "expense": "Expenses",
}

TABS = [
    ("💰", "Expenses"),
    ("⚖",  "Trial Balance"),
    ("📒", "Chart of Accounts"),
    ("📑", "Journal"),
    ("🧮", "Reconciliation"),
]


def _fmt(amount):
    try:
        return f"UGX {float(amount):,.0f}"
    except Exception:
        return "UGX 0"


def _month_start():
    return date.today().replace(day=1).isoformat()


def _today():
    return date.today().isoformat()


def _current_uid():
    return (auth.user or {}).get("id")


class AccountingScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db = db
        self._active_tab = 0
        self._selected_entry_id = None

        orgs = (db.get("organizations") if db else None) or []
        self._org = orgs[0] if orgs else {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build()

    # ─────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_tab_bar()
        self._build_content_area()
        self._switch_tab(0)

    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, sticky=EW)
        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)
        tk.Label(inner, text="Books of Account",
                 font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(inner,
                 text="Expenses, double-entry journal, trial balance and cash reconciliation",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)

    def _build_tab_bar(self):
        wrap = tk.Frame(self, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=1, column=0, sticky=EW, padx=24, pady=(16, 0))

        self._tab_btns, self._tab_unders = [], []
        for i, (icon, label) in enumerate(TABS):
            col = tk.Frame(wrap, bg=C["white"])
            col.pack(side=LEFT)
            btn = tk.Label(col, text=f"  {icon}  {label}  ",
                          font=("Segoe UI", 10), bg=C["white"], fg=C["hint"],
                          padx=6, pady=11, cursor="hand2")
            btn.pack()
            btn.bind("<Button-1>", lambda e, idx=i: self._switch_tab(idx))
            under = tk.Frame(col, bg=C["white"], height=3)
            under.pack(fill=X)
            self._tab_btns.append(btn)
            self._tab_unders.append(under)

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
        self._win_id = self._canvas.create_window((0, 0), window=self.content, anchor=NW)
        self.content.bind("<Configure>",
                          lambda e: self._canvas.configure(scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>",
                          lambda e: self._canvas.itemconfig(self._win_id, width=e.width))
        self._canvas.bind_all("<MouseWheel>",
                              lambda e: self._canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

    def _switch_tab(self, idx):
        self._active_tab = idx
        for i, (btn, under) in enumerate(zip(self._tab_btns, self._tab_unders)):
            if i == idx:
                btn.config(bg=C["accent_lt"], fg=C["accent"], font=("Segoe UI", 10, "bold"))
                under.config(bg=C["accent"])
            else:
                btn.config(bg=C["white"], fg=C["hint"], font=("Segoe UI", 10))
                under.config(bg=C["white"])
        for w in self.content.winfo_children():
            w.destroy()
        self._canvas.yview_moveto(0)
        [self._tab_expenses, self._tab_trial_balance, self._tab_chart_of_accounts,
         self._tab_journal, self._tab_reconciliation][idx]()

    # ── shared card helper ──────────────────────────────────────────────────
    def _card(self, parent, pady=(0, 16)):
        card = tk.Frame(parent, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill=X, pady=pady)
        return card

    def _table_header(self, parent, cols):
        hdr = tk.Frame(parent, bg=C["header_bg"])
        hdr.pack(fill=X)
        for text, width, anchor in cols:
            tk.Label(hdr, text=text, font=("Segoe UI", 8, "bold"),
                     bg=C["header_bg"], fg="#94A3B8", padx=10, pady=10,
                     width=width, anchor=anchor).pack(side=LEFT)
        return hdr

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 1 — EXPENSES
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_expenses(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_exp_from = tk.StringVar(value=_month_start())
        self.v_exp_to   = tk.StringVar(value=_today())

        tk.Label(row, text="From", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_exp_from, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tk.Label(row, text="To", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_exp_to, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))

        tb.Button(row, text="🔄 Filter", bootstyle="secondary",
                 command=self._refresh_expenses).pack(side=LEFT, padx=(0, 8))
        tb.Button(row, text="📄 Export PDF", bootstyle="info-outline",
                 command=self._export_expenses_pdf).pack(side=LEFT)

        add_btn = tk.Label(row, text="＋  Record Expense", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: self._open_expense_dialog())

        self._exp_summary = tk.Label(self.content, text="", font=("Segoe UI", 9, "bold"),
                                     bg=C["bg"], fg=C["sub"])
        self._exp_summary.pack(anchor=W, pady=(0, 8))

        self._exp_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_expenses()

    def _refresh_expenses(self):
        for w in self._exp_table_card.winfo_children():
            w.destroy()
        rows = accdb.get_expenses(self.v_exp_from.get().strip(), self.v_exp_to.get().strip())

        self._table_header(self._exp_table_card, [
            ("DATE", 12, W), ("ACCOUNT", 26, W), ("DESCRIPTION", 28, W),
            ("AMOUNT", 14, E), ("METHOD", 10, W), ("BY", 12, W),
        ])
        if not rows:
            tk.Label(self._exp_table_card, text="No expenses recorded in this range.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"],
                     padx=10, pady=20).pack()
        total = 0
        for i, (eid, edate, code, name, desc, amount, method, by) in enumerate(rows):
            total += amount
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._exp_table_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=edate, font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=9, width=12, anchor=W).pack(side=LEFT)
            tk.Label(r, text=f"{code}  {name}", font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=9, width=26, anchor=W).pack(side=LEFT)
            tk.Label(r, text=desc, font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                     padx=10, pady=9, width=28, anchor=W).pack(side=LEFT)
            tk.Label(r, text=_fmt(amount), font=("Segoe UI", 9, "bold"), bg=bg, fg=C["red"],
                     padx=10, pady=9, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=method.title(), font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=9, width=10, anchor=W).pack(side=LEFT)
            tk.Label(r, text=by or "—", font=("Segoe UI", 8), bg=bg, fg=C["hint"],
                     padx=10, pady=9, width=12, anchor=W).pack(side=LEFT)

        self._exp_summary.config(text=f"{len(rows)} expense(s)  ·  Total {_fmt(total)}")

    def _open_expense_dialog(self):
        ExpenseDialog(self, on_saved=self._refresh_expenses)

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 2 — TRIAL BALANCE
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_trial_balance(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_tb_from = tk.StringVar(value=_month_start())
        self.v_tb_to   = tk.StringVar(value=_today())

        tk.Label(row, text="From", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_tb_from, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tk.Label(row, text="To", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_tb_to, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))

        tb.Button(row, text="▶ Run Trial Balance", bootstyle="success",
                 command=self._refresh_trial_balance).pack(side=LEFT, padx=(0, 8))
        tb.Button(row, text="📄 Export PDF", bootstyle="info-outline",
                 command=self._export_trial_balance_pdf).pack(side=LEFT)

        self._tb_card = self._card(self.content, pady=(0, 0))
        self._refresh_trial_balance()

    def _refresh_trial_balance(self):
        for w in self._tb_card.winfo_children():
            w.destroy()
        rows = accdb.trial_balance(self.v_tb_from.get().strip(), self.v_tb_to.get().strip())

        self._table_header(self._tb_card, [
            ("CODE", 8, W), ("ACCOUNT", 30, W), ("DEBIT", 16, E),
            ("CREDIT", 16, E), ("BALANCE", 16, E),
        ])

        grand_debit = grand_credit = 0
        by_type = {}
        for code, name, atype, normal, debit, credit in rows:
            by_type.setdefault(atype, []).append((code, name, normal, debit, credit))
            grand_debit += debit
            grand_credit += credit

        idx = 0
        for atype in ("asset", "liability", "equity", "revenue", "expense"):
            group = by_type.get(atype, [])
            if not group:
                continue
            sec = tk.Frame(self._tb_card, bg=C["section_bg"])
            sec.pack(fill=X)
            tk.Label(sec, text=TYPE_LABELS[atype], font=("Segoe UI", 8, "bold"),
                     bg=C["section_bg"], fg=C["sub"], padx=10, pady=6, anchor=W).pack(fill=X)
            for code, name, normal, debit, credit in group:
                balance = (debit - credit) if normal == "debit" else (credit - debit)
                bg = C["white"] if idx % 2 == 0 else C["row_alt"]
                idx += 1
                zero = debit == 0 and credit == 0
                fg = C["hint"] if zero else C["label"]
                r = tk.Frame(self._tb_card, bg=bg)
                r.pack(fill=X)
                tk.Label(r, text=code, font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=8, anchor=W).pack(side=LEFT)
                tk.Label(r, text=name, font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=30, anchor=W).pack(side=LEFT)
                tk.Label(r, text=_fmt(debit) if debit else "—", font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=16, anchor=E).pack(side=LEFT)
                tk.Label(r, text=_fmt(credit) if credit else "—", font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=16, anchor=E).pack(side=LEFT)
                tk.Label(r, text=_fmt(balance), font=("Segoe UI", 9, "bold"), bg=bg,
                         fg=(C["accent_dk"] if balance >= 0 else C["red"]),
                         padx=10, pady=8, width=16, anchor=E).pack(side=LEFT)

        balanced = round(grand_debit, 2) == round(grand_credit, 2)
        foot = tk.Frame(self._tb_card, bg=C["label"])
        foot.pack(fill=X)
        tk.Label(foot, text="TOTAL", font=("Segoe UI", 9, "bold"),
                 bg=C["label"], fg="#FFFFFF", padx=10, pady=10, width=38, anchor=W).pack(side=LEFT)
        tk.Label(foot, text=_fmt(grand_debit), font=("Segoe UI", 9, "bold"),
                 bg=C["label"], fg="#FFFFFF", padx=10, pady=10, width=16, anchor=E).pack(side=LEFT)
        tk.Label(foot, text=_fmt(grand_credit), font=("Segoe UI", 9, "bold"),
                 bg=C["label"], fg="#FFFFFF", padx=10, pady=10, width=16, anchor=E).pack(side=LEFT)
        tk.Label(foot, text=("✓ Balanced" if balanced else "✕ Not Balanced"),
                 font=("Segoe UI", 9, "bold"),
                 bg=C["label"], fg=(C["accent"] if balanced else C["red"]),
                 padx=10, pady=10, width=16, anchor=E).pack(side=LEFT)

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 3 — CHART OF ACCOUNTS
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_chart_of_accounts(self):
        hdr_row = tk.Frame(self.content, bg=C["bg"])
        hdr_row.pack(fill=X, pady=(0, 12))
        add_btn = tk.Label(hdr_row, text="＋  Add Account", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: self._open_account_dialog())
        tb.Button(hdr_row, text="📄 Export PDF", bootstyle="info-outline",
                 command=self._export_coa_pdf).pack(side=RIGHT, padx=(0, 8))

        self._coa_card = self._card(self.content, pady=(0, 0))
        self._refresh_chart_of_accounts()

    def _refresh_chart_of_accounts(self):
        for w in self._coa_card.winfo_children():
            w.destroy()
        rows = accdb.list_accounts(include_inactive=True)

        self._table_header(self._coa_card, [
            ("CODE", 8, W), ("NAME", 30, W), ("TYPE", 12, W),
            ("NORMAL", 10, W), ("SYSTEM", 8, CENTER), ("ACTIVE", 8, CENTER), ("", 12, CENTER),
        ])
        by_type = {}
        for r in rows:
            by_type.setdefault(r[3], []).append(r)

        idx = 0
        for atype in ("asset", "liability", "equity", "revenue", "expense"):
            group = by_type.get(atype, [])
            if not group:
                continue
            sec = tk.Frame(self._coa_card, bg=C["section_bg"])
            sec.pack(fill=X)
            tk.Label(sec, text=TYPE_LABELS[atype], font=("Segoe UI", 8, "bold"),
                     bg=C["section_bg"], fg=C["sub"], padx=10, pady=6, anchor=W).pack(fill=X)
            for acc_id, code, name, atype_, normal, is_system, is_active in group:
                bg = C["white"] if idx % 2 == 0 else C["row_alt"]
                idx += 1
                fg = C["label"] if is_active else C["hint"]
                r = tk.Frame(self._coa_card, bg=bg)
                r.pack(fill=X)
                tk.Label(r, text=code, font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=8, anchor=W).pack(side=LEFT)
                tk.Label(r, text=name, font=("Segoe UI", 9), bg=bg, fg=fg,
                         padx=10, pady=8, width=30, anchor=W).pack(side=LEFT)
                tk.Label(r, text=atype_.title(), font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                         padx=10, pady=8, width=12, anchor=W).pack(side=LEFT)
                tk.Label(r, text=normal.title(), font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                         padx=10, pady=8, width=10, anchor=W).pack(side=LEFT)
                tk.Label(r, text=("🔒" if is_system else ""), font=("Segoe UI", 9), bg=bg,
                         padx=10, pady=8, width=8, anchor=CENTER).pack(side=LEFT)
                tk.Label(r, text=("✓" if is_active else "✕"), font=("Segoe UI", 9, "bold"), bg=bg,
                         fg=(C["accent"] if is_active else C["red"]),
                         padx=10, pady=8, width=8, anchor=CENTER).pack(side=LEFT)
                if is_system:
                    tk.Label(r, text="—", font=("Segoe UI", 8), bg=bg, fg=C["hint"],
                             padx=10, pady=8, width=12, anchor=CENTER).pack(side=LEFT)
                else:
                    tgl = tk.Label(r, text=("Deactivate" if is_active else "Activate"),
                                  font=("Segoe UI", 8, "bold"), bg=bg,
                                  fg=(C["red"] if is_active else C["accent"]),
                                  padx=10, pady=8, width=12, anchor=CENTER, cursor="hand2")
                    tgl.pack(side=LEFT)
                    tgl.bind("<Button-1>", lambda e, aid=acc_id: self._toggle_account(aid))

    def _toggle_account(self, acc_id):
        accdb.toggle_account_active(acc_id)
        self._refresh_chart_of_accounts()

    def _open_account_dialog(self):
        AccountDialog(self, on_saved=self._refresh_chart_of_accounts)

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 4 — JOURNAL
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_journal(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_jr_from = tk.StringVar(value=_month_start())
        self.v_jr_to   = tk.StringVar(value=_today())

        tk.Label(row, text="From", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_jr_from, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tk.Label(row, text="To", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_jr_to, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tb.Button(row, text="🔄 Filter", bootstyle="secondary",
                 command=self._refresh_journal).pack(side=LEFT, padx=(0, 8))
        tb.Button(row, text="📄 Export PDF", bootstyle="info-outline",
                 command=self._export_journal_pdf).pack(side=LEFT)

        tk.Label(self.content, text="Journal Entries", font=("Segoe UI", 9, "bold"),
                 bg=C["bg"], fg=C["sub"]).pack(anchor=W, pady=(0, 6))
        self._jr_entries_card = self._card(self.content)

        tk.Label(self.content, text="Lines — click an entry above to view", font=("Segoe UI", 9, "bold"),
                 bg=C["bg"], fg=C["sub"]).pack(anchor=W, pady=(0, 6))
        self._jr_lines_card = self._card(self.content, pady=(0, 0))

        self._refresh_journal()

    def _refresh_journal(self):
        for w in self._jr_entries_card.winfo_children():
            w.destroy()
        for w in self._jr_lines_card.winfo_children():
            w.destroy()
        rows = accdb.journal_entries_for_range(self.v_jr_from.get().strip(), self.v_jr_to.get().strip())

        self._table_header(self._jr_entries_card, [
            ("DATE", 12, W), ("REFERENCE", 18, W), ("DESCRIPTION", 36, W), ("SOURCE", 12, W),
        ])
        if not rows:
            tk.Label(self._jr_entries_card, text="No journal entries in this range.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()
        for i, (eid, edate, ref, desc, source) in enumerate(rows):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._jr_entries_card, bg=bg, cursor="hand2")
            r.pack(fill=X)
            cells = [
                tk.Label(r, text=edate, font=("Segoe UI", 9), bg=bg, fg=C["label"],
                         padx=10, pady=8, width=12, anchor=W),
                tk.Label(r, text=ref or "—", font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                         padx=10, pady=8, width=18, anchor=W),
                tk.Label(r, text=desc, font=("Segoe UI", 9), bg=bg, fg=C["label"],
                         padx=10, pady=8, width=36, anchor=W),
                tk.Label(r, text=source.title(), font=("Segoe UI", 8), bg=bg, fg=C["blue"],
                         padx=10, pady=8, width=12, anchor=W),
            ]
            for c in cells:
                c.pack(side=LEFT)
            for w in (r, *cells):
                w.bind("<Button-1>", lambda e, eid=eid: self._show_journal_lines(eid))

    def _show_journal_lines(self, entry_id):
        for w in self._jr_lines_card.winfo_children():
            w.destroy()
        lines = accdb.get_journal_entry_lines(entry_id)
        self._table_header(self._jr_lines_card, [
            ("ACCOUNT", 34, W), ("MEMO", 30, W), ("DEBIT", 16, E), ("CREDIT", 16, E),
        ])
        for i, (lid, code, name, debit, credit, memo) in enumerate(lines):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._jr_lines_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=f"{code}  {name}", font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=8, width=34, anchor=W).pack(side=LEFT)
            tk.Label(r, text=memo or "", font=("Segoe UI", 8), bg=bg, fg=C["hint"],
                     padx=10, pady=8, width=30, anchor=W).pack(side=LEFT)
            tk.Label(r, text=_fmt(debit) if debit else "—", font=("Segoe UI", 9), bg=bg, fg=C["red"],
                     padx=10, pady=8, width=16, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(credit) if credit else "—", font=("Segoe UI", 9), bg=bg, fg=C["accent_dk"],
                     padx=10, pady=8, width=16, anchor=E).pack(side=LEFT)

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 5 — RECONCILIATION
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_reconciliation(self):
        wrap = tk.Frame(self.content, bg=C["bg"])
        wrap.pack(fill=X)
        wrap.columnconfigure(0, weight=1)
        wrap.columnconfigure(1, weight=1)

        form_card = tk.Frame(wrap, bg=C["white"],
                             highlightbackground=C["border"], highlightthickness=1)
        form_card.grid(row=0, column=0, sticky=NSEW, padx=(0, 8))
        hist_card = tk.Frame(wrap, bg=C["white"],
                             highlightbackground=C["border"], highlightthickness=1)
        hist_card.grid(row=0, column=1, sticky=NSEW, padx=(8, 0))

        inner = tk.Frame(form_card, bg=C["white"])
        inner.pack(fill=BOTH, padx=20, pady=20)

        self.v_recon_date     = tk.StringVar(value=_today())
        self.v_recon_expected = tk.StringVar(value="0")
        self.v_recon_actual   = tk.StringVar(value="")
        self.v_recon_variance = tk.StringVar(value="—")
        self.v_recon_notes    = tk.StringVar(value="")

        tk.Label(inner, text="Date", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        date_row = tk.Frame(inner, bg=C["white"])
        date_row.pack(fill=X, pady=(4, 10))
        tk.Entry(date_row, textvariable=self.v_recon_date, font=("Segoe UI", 10)).pack(side=LEFT, fill=X, expand=True)
        tb.Button(date_row, text="Load", bootstyle="secondary",
                 command=self._load_reconciliation).pack(side=LEFT, padx=(8, 0))

        tk.Label(inner, text="Expected Cash (from today's Cash payments)",
                 font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(inner, textvariable=self.v_recon_expected, font=("Segoe UI", 13, "bold"),
                 bg=C["white"], fg=C["blue"]).pack(anchor=W, pady=(4, 10))

        tk.Label(inner, text="Actual Cash Counted", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        actual_entry = tk.Entry(inner, textvariable=self.v_recon_actual, font=("Segoe UI", 10))
        actual_entry.pack(fill=X, pady=(4, 10))
        actual_entry.bind("<KeyRelease>", lambda e: self._recalc_variance())

        tk.Label(inner, text="Variance", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self._variance_lbl = tk.Label(inner, textvariable=self.v_recon_variance,
                                      font=("Segoe UI", 13, "bold"), bg=C["white"], fg=C["sub"])
        self._variance_lbl.pack(anchor=W, pady=(4, 10))

        tk.Label(inner, text="Notes", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Entry(inner, textvariable=self.v_recon_notes, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 16))

        save_btn = tk.Label(inner, text="💾  Save Reconciliation", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._save_reconciliation())

        hist_inner = tk.Frame(hist_card, bg=C["white"])
        hist_inner.pack(fill=BOTH, expand=True)
        hist_hdr_row = tk.Frame(hist_inner, bg=C["white"])
        hist_hdr_row.pack(fill=X, padx=20, pady=(16, 0))
        tk.Label(hist_hdr_row, text="Reconciliation History", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["sub"]).pack(side=LEFT)
        tb.Button(hist_hdr_row, text="📄 Export PDF", bootstyle="info-outline",
                 command=self._export_reconciliation_pdf).pack(side=RIGHT)
        self._table_header(hist_inner, [
            ("DATE", 12, W), ("EXPECTED", 14, E), ("ACTUAL", 14, E), ("VARIANCE", 14, E), ("BY", 10, W),
        ])
        self._recon_hist_body = tk.Frame(hist_inner, bg=C["white"])
        self._recon_hist_body.pack(fill=X)

        self._load_reconciliation()
        self._refresh_reconciliation_history()

    def _recalc_variance(self):
        try:
            expected = float(self.v_recon_expected.get().replace("UGX", "").replace(",", "").strip() or 0)
        except Exception:
            expected = 0
        try:
            actual = float(self.v_recon_actual.get().strip() or 0)
        except Exception:
            self.v_recon_variance.set("—")
            return
        variance = actual - expected
        self.v_recon_variance.set(_fmt(variance))
        self._variance_lbl.config(fg=C["accent_dk"] if variance >= 0 else C["red"])

    def _load_reconciliation(self):
        recon_date = self.v_recon_date.get().strip()
        expected = accdb.get_expected_cash(recon_date)
        self.v_recon_expected.set(_fmt(expected))
        existing = accdb.get_reconciliation(recon_date)
        if existing:
            # columns: id, recon_date, expected_cash, actual_cash, variance, notes, reconciled_by, created_at
            self.v_recon_actual.set(str(existing[3]))
            self.v_recon_notes.set(existing[5] or "")
        else:
            self.v_recon_actual.set("")
            self.v_recon_notes.set("")
        self._recalc_variance()

    def _save_reconciliation(self):
        recon_date = self.v_recon_date.get().strip()
        try:
            expected = float(self.v_recon_expected.get().replace("UGX", "").replace(",", "").strip() or 0)
            actual = float(self.v_recon_actual.get().strip())
        except Exception:
            messagebox.showwarning("Invalid Amount", "Enter the actual cash counted as a number.", parent=self)
            return
        accdb.save_reconciliation(recon_date, expected, actual,
                                  self.v_recon_notes.get().strip(), _current_uid())
        messagebox.showinfo("Saved", f"Reconciliation for {recon_date} saved.", parent=self)
        self._refresh_reconciliation_history()

    def _refresh_reconciliation_history(self):
        for w in self._recon_hist_body.winfo_children():
            w.destroy()
        rows = accdb.list_reconciliations()
        if not rows:
            tk.Label(self._recon_hist_body, text="No reconciliations recorded yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()
        for i, (rdate, expected, actual, variance, by) in enumerate(rows):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._recon_hist_body, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=rdate, font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=8, width=12, anchor=W).pack(side=LEFT)
            tk.Label(r, text=_fmt(expected), font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(actual), font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(variance), font=("Segoe UI", 9, "bold"), bg=bg,
                     fg=(C["accent_dk"] if variance >= 0 else C["red"]),
                     padx=10, pady=8, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=by or "—", font=("Segoe UI", 8), bg=bg, fg=C["hint"],
                     padx=10, pady=8, width=10, anchor=W).pack(side=LEFT)

    # ═════════════════════════════════════════════════════════════════════════
    #  PDF EXPORTS
    # ═════════════════════════════════════════════════════════════════════════
    def _pdf_header(self, elements, styles, title, period_text=None):
        logo_path = self._org.get("logo")
        if logo_path and os.path.exists(str(logo_path)):
            try:
                elements.append(Image(str(logo_path), width=18 * mm, height=18 * mm))
                elements.append(Spacer(1, 6))
            except Exception:
                pass

        title_style = ParagraphStyle("AcctOrg", parent=styles["Heading1"], fontSize=15,
                                     textColor=colors.HexColor(C["label"]), spaceAfter=2)
        sub_style = ParagraphStyle("AcctSub", parent=styles["Normal"], fontSize=8,
                                   textColor=colors.HexColor(C["sub"]), spaceAfter=2)
        section_style = ParagraphStyle("AcctSection", parent=styles["Heading2"], fontSize=13,
                                       textColor=colors.HexColor(C["blue"]), spaceBefore=10, spaceAfter=4)

        org_name = self._org.get("name", "Kodata ltd")
        elements.append(Paragraph(f"<b>{org_name}</b>", title_style))

        contact_bits = [self._org.get("address"),
                       " · ".join(filter(None, [self._org.get("phone"), self._org.get("email")])),
                       f"Reg No: {self._org['lab_reg_no']}" if self._org.get("lab_reg_no") else None]
        contact_line = "  |  ".join(b for b in contact_bits if b)
        if contact_line:
            elements.append(Paragraph(contact_line, sub_style))

        elements.append(Paragraph(title, section_style))
        if period_text:
            elements.append(Paragraph(period_text, sub_style))
        elements.append(Spacer(1, 10))

    def _export_pdf(self, build_fn, default_name):
        if not HAS_REPORTLAB:
            messagebox.showwarning(
                "Missing Library",
                "Install reportlab to enable PDF exports:\n\npip install reportlab",
                parent=self)
            return
        filepath = filedialog.asksaveasfilename(
            defaultextension=".pdf", initialfile=default_name, title="Save PDF",
            filetypes=[("PDF Files", "*.pdf")])
        if not filepath:
            return
        try:
            build_fn(filepath)
            messagebox.showinfo("Export Successful", f"Saved to:\n{filepath}", parent=self)
            if platform.system() == "Windows":
                os.startfile(filepath)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", filepath])
            else:
                subprocess.Popen(["xdg-open", filepath])
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to generate PDF:\n{e}", parent=self)

    @staticmethod
    def _grid_style(header_rows=1, footer_rows=0):
        style = [
            ("BACKGROUND", (0, 0), (-1, header_rows - 1), colors.HexColor(C["label"])),
            ("TEXTCOLOR", (0, 0), (-1, header_rows - 1), colors.white),
            ("FONTNAME", (0, 0), (-1, header_rows - 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, header_rows), (-1, -1 - footer_rows),
             [colors.white, colors.HexColor(C["row_alt"])]),
        ]
        if footer_rows:
            style += [
                ("FONTNAME", (0, -footer_rows), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -footer_rows), (-1, -1), colors.HexColor(C["row_alt"])),
            ]
        return TableStyle(style)

    def _export_expenses_pdf(self):
        start, end = self.v_exp_from.get().strip(), self.v_exp_to.get().strip()
        rows = accdb.get_expenses(start, end)

        def build(filepath):
            styles = getSampleStyleSheet()
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                    rightMargin=15 * mm, leftMargin=15 * mm,
                                    topMargin=15 * mm, bottomMargin=15 * mm)
            elements = []
            self._pdf_header(elements, styles, "Expenses Report", f"Period: {start} to {end}")

            data = [["Date", "Account", "Description", "Amount", "Method", "Recorded By"]]
            total = 0
            for eid, edate, code, name, desc, amount, method, by in rows:
                total += amount
                data.append([edate, f"{code}\n{name}", desc, _fmt(amount), method.title(), by or "—"])
            data.append(["", "", "", _fmt(total), "TOTAL", ""])

            t = Table(data, colWidths=[20 * mm, 38 * mm, 55 * mm, 28 * mm, 20 * mm, 24 * mm])
            t.setStyle(self._grid_style(footer_rows=1))
            t.setStyle(TableStyle([("ALIGN", (3, 1), (3, -1), "RIGHT")]))
            elements.append(t)
            doc.build(elements)

        if not rows:
            messagebox.showwarning("No Data", "No expenses to export for this range.", parent=self)
            return
        self._export_pdf(build, f"Expenses_{start}_to_{end}.pdf")

    def _export_trial_balance_pdf(self):
        start, end = self.v_tb_from.get().strip(), self.v_tb_to.get().strip()
        rows = accdb.trial_balance(start, end)

        def build(filepath):
            styles = getSampleStyleSheet()
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                    rightMargin=15 * mm, leftMargin=15 * mm,
                                    topMargin=15 * mm, bottomMargin=15 * mm)
            elements = []
            self._pdf_header(elements, styles, "Trial Balance", f"Period: {start} to {end}")

            by_type = {}
            grand_debit = grand_credit = 0
            for code, name, atype, normal, debit, credit in rows:
                by_type.setdefault(atype, []).append((code, name, normal, debit, credit))
                grand_debit += debit
                grand_credit += credit

            data = [["Code", "Account", "Debit", "Credit", "Balance"]]
            section_rows = []
            for atype in ("asset", "liability", "equity", "revenue", "expense"):
                group = by_type.get(atype, [])
                if not group:
                    continue
                section_rows.append(len(data))
                data.append([TYPE_LABELS[atype].upper(), "", "", "", ""])
                for code, name, normal, debit, credit in group:
                    balance = (debit - credit) if normal == "debit" else (credit - debit)
                    data.append([code, name, _fmt(debit) if debit else "—",
                                _fmt(credit) if credit else "—", _fmt(balance)])
            balanced = round(grand_debit, 2) == round(grand_credit, 2)
            data.append(["", "TOTAL", _fmt(grand_debit), _fmt(grand_credit),
                        "✓ Balanced" if balanced else "✕ Not Balanced"])

            t = Table(data, colWidths=[22 * mm, 65 * mm, 30 * mm, 30 * mm, 33 * mm])
            style = self._grid_style(footer_rows=1)
            for r in section_rows:
                style.add("BACKGROUND", (0, r), (-1, r), colors.HexColor(C["section_bg"]))
                style.add("FONTNAME", (0, r), (-1, r), "Helvetica-Bold")
                style.add("SPAN", (0, r), (-1, r))
            style.add("ALIGN", (2, 1), (-1, -1), "RIGHT")
            t.setStyle(style)
            elements.append(t)
            doc.build(elements)

        if not rows:
            messagebox.showwarning("No Data", "No accounts to export.", parent=self)
            return
        self._export_pdf(build, f"TrialBalance_{start}_to_{end}.pdf")

    def _export_journal_pdf(self):
        start, end = self.v_jr_from.get().strip(), self.v_jr_to.get().strip()
        entries = accdb.journal_entries_for_range(start, end)

        def build(filepath):
            styles = getSampleStyleSheet()
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                    rightMargin=15 * mm, leftMargin=15 * mm,
                                    topMargin=15 * mm, bottomMargin=15 * mm)
            elements = []
            self._pdf_header(elements, styles, "Journal", f"Period: {start} to {end}")

            data = [["Date / Ref / Description", "Account", "Debit", "Credit"]]
            section_rows = []
            for eid, edate, ref, desc, source in entries:
                section_rows.append(len(data))
                data.append([f"{edate}  ·  {ref or '—'}  ·  {desc}", "", "", ""])
                for lid, code, name, debit, credit, memo in accdb.get_journal_entry_lines(eid):
                    data.append(["", f"{code}  {name}",
                                _fmt(debit) if debit else "—", _fmt(credit) if credit else "—"])

            t = Table(data, colWidths=[80 * mm, 55 * mm, 25 * mm, 20 * mm])
            style = self._grid_style()
            for r in section_rows:
                style.add("BACKGROUND", (0, r), (-1, r), colors.HexColor(C["section_bg"]))
                style.add("FONTNAME", (0, r), (-1, r), "Helvetica-Bold")
                style.add("SPAN", (0, r), (-1, r))
            style.add("ALIGN", (2, 1), (-1, -1), "RIGHT")
            t.setStyle(style)
            elements.append(t)
            doc.build(elements)

        if not entries:
            messagebox.showwarning("No Data", "No journal entries to export for this range.", parent=self)
            return
        self._export_pdf(build, f"Journal_{start}_to_{end}.pdf")

    def _export_reconciliation_pdf(self):
        rows = accdb.list_reconciliations()

        def build(filepath):
            styles = getSampleStyleSheet()
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                    rightMargin=15 * mm, leftMargin=15 * mm,
                                    topMargin=15 * mm, bottomMargin=15 * mm)
            elements = []
            self._pdf_header(elements, styles, "Cash Reconciliation History")

            data = [["Date", "Expected Cash", "Actual Cash", "Variance", "Reconciled By"]]
            for rdate, expected, actual, variance, by in rows:
                data.append([rdate, _fmt(expected), _fmt(actual), _fmt(variance), by or "—"])

            t = Table(data, colWidths=[25 * mm, 38 * mm, 38 * mm, 38 * mm, 33 * mm])
            t.setStyle(self._grid_style())
            t.setStyle(TableStyle([("ALIGN", (1, 1), (3, -1), "RIGHT")]))
            elements.append(t)
            doc.build(elements)

        if not rows:
            messagebox.showwarning("No Data", "No reconciliations to export.", parent=self)
            return
        self._export_pdf(build, "Cash_Reconciliation_History.pdf")

    def _export_coa_pdf(self):
        rows = accdb.list_accounts(include_inactive=True)

        def build(filepath):
            styles = getSampleStyleSheet()
            doc = SimpleDocTemplate(filepath, pagesize=A4,
                                    rightMargin=15 * mm, leftMargin=15 * mm,
                                    topMargin=15 * mm, bottomMargin=15 * mm)
            elements = []
            self._pdf_header(elements, styles, "Chart of Accounts")

            data = [["Code", "Name", "Type", "Normal Balance", "System", "Active"]]
            for acc_id, code, name, atype, normal, is_system, is_active in rows:
                data.append([code, name, atype.title(), normal.title(),
                            "Yes" if is_system else "", "Yes" if is_active else "No"])

            t = Table(data, colWidths=[18 * mm, 60 * mm, 28 * mm, 30 * mm, 20 * mm, 20 * mm])
            t.setStyle(self._grid_style())
            elements.append(t)
            doc.build(elements)

        if not rows:
            messagebox.showwarning("No Data", "No accounts to export.", parent=self)
            return
        self._export_pdf(build, "Chart_of_Accounts.pdf")


# ═════════════════════════════════════════════════════════════════════════════
#  EXPENSE DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class ExpenseDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._on_saved = on_saved
        self.title("Record Expense")
        self.resizable(False, False)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 440, 460
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="💰  Record Expense", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Date *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_date = tk.StringVar(value=_today())
        tk.Entry(pad, textvariable=self.v_date, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Expense Account *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        accounts = [a for a in accdb.list_accounts(include_inactive=False) if a[3] == "expense"]
        self._account_map = {f"{a[1]}  {a[2]}": a[0] for a in accounts}
        self.v_account = tk.StringVar(value=next(iter(self._account_map), ""))
        tb.Combobox(pad, textvariable=self.v_account, values=list(self._account_map.keys()),
                   state="readonly", font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Description *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_desc = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_desc, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Amount (UGX) *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_amount = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_amount, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Payment Method", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_method = tk.StringVar(value="cash")
        method_row = tk.Frame(pad, bg=C["white"])
        method_row.pack(fill=X, pady=(4, 16))
        tb.Radiobutton(method_row, text="Cash", variable=self.v_method, value="cash").pack(side=LEFT, padx=(0, 16))
        tb.Radiobutton(method_row, text="Payable (Accrued)", variable=self.v_method, value="payable").pack(side=LEFT)

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Expense", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        edate = self.v_date.get().strip()
        acc_label = self.v_account.get()
        desc = self.v_desc.get().strip()
        try:
            amount = float(self.v_amount.get().strip())
        except Exception:
            self.v_err.set("⚠  Enter a valid amount.")
            return
        if not (edate and acc_label and desc and amount > 0):
            self.v_err.set("⚠  All fields marked * are required.")
            return
        account_id = self._account_map.get(acc_label)
        accdb.post_expense(edate, account_id, amount, desc,
                           payment_method=self.v_method.get(), paid_by=_current_uid())
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  ADD ACCOUNT DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class AccountDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._on_saved = on_saved
        self.title("Add Account")
        self.resizable(False, False)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 420, 400
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="📒  Add Account", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Code *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_code = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_code, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Name *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_name = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_name, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Type *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_type = tk.StringVar(value="expense")
        type_combo = tb.Combobox(pad, textvariable=self.v_type,
                                 values=["asset", "liability", "equity", "revenue", "expense"],
                                 state="readonly", font=("Segoe UI", 10))
        type_combo.pack(fill=X, pady=(4, 12))
        type_combo.bind("<<ComboboxSelected>>", lambda e: self.v_normal.set(ACCOUNT_TYPE_NORMAL[self.v_type.get()]))

        tk.Label(pad, text="Normal Balance", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_normal = tk.StringVar(value=ACCOUNT_TYPE_NORMAL["expense"])
        normal_row = tk.Frame(pad, bg=C["white"])
        normal_row.pack(fill=X, pady=(4, 16))
        tb.Radiobutton(normal_row, text="Debit", variable=self.v_normal, value="debit").pack(side=LEFT, padx=(0, 16))
        tb.Radiobutton(normal_row, text="Credit", variable=self.v_normal, value="credit").pack(side=LEFT)

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Account", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        code = self.v_code.get().strip()
        name = self.v_name.get().strip()
        if not (code and name):
            self.v_err.set("⚠  Code and name are required.")
            return
        try:
            accdb.add_account(code, name, self.v_type.get(), self.v_normal.get())
        except Exception as e:
            self.v_err.set(f"⚠  {e}")
            return
        self.destroy()
        self._on_saved()
