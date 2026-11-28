"""
ui/reports.py
=============
Business & Financial Reports.
Filters by Date.
Calculates Revenue, Outstanding Balances, and groups orders by status.
Generates professional paginated PDF reports.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox, filedialog
from datetime import datetime, date, timedelta
import subprocess, platform

# Import ReportLab for PDF generation (Paginated)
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
from modules import is_dentistry_enabled

# ── PALETTE ────────────────────────────────────────────────────────────────────
C = {
    "bg":         "#F4F7F9",
    "white":      "#FFFFFF",
    "border":     "#E2E8F0",
    "label":      "#0F172A",
    "sub":        "#0F172A",
    "hint":       "#0F172A",
    "accent":     "#00C896",
    "accent_bg":  "#E6FAF4",
    "blue":       "#0066FF",
    "blue_bg":    "#EBF2FF",
    "gold":       "#FFB800",
    "gold_bg":    "#FFFBEB",
    "red":        "#FF4757",
    "red_bg":     "#FFF0F0",
    "row_alt":    "#F8FAFC",
    "row_hover":  "#F0FDF8",
    "header_bg":  "#F1F5F9",
    "header_fg":  "#64748B",
}

def _fmt_ugx(amount):
    try:
        return f"UGX {float(amount):,.0f}"
    except (ValueError, TypeError):
        return "UGX 0"

class ReportsScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db = db

        # Raw Data
        self._orders     = []
        self._patients   = []
        self._payments   = []
        self._tests      = []
        self._components = []
        self._items      = []
        self._org        = {}
        self._dental_treatments = []
        self._dental_items      = []
        self._dental_procedures = []
        self._staff             = []
        self._inventory         = []
        self._inventory_defaults = []
        self._dentistry_enabled = True

        # Processed Data
        self._report_orders = []
        self._summary       = {}
        self._lab_breakdown    = []
        self._dental_breakdown = []
        self._activity_log     = []
        self._perf_summary     = {}
        self._staff_performance = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        self._build()
        self._load_raw_data()
        self._generate_report()

    # ─────────────────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ─────────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_tabs()
        self._build_filters()
        self._build_content()
        self._build_performance_content()

    def _build_topbar(self):
        hdr = tk.Frame(self, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        hdr.grid(row=0, column=0, sticky=EW)

        inner = tk.Frame(hdr, bg=C["white"])
        inner.pack(fill=X, padx=30, pady=16)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        tk.Label(left, text="📊 Business & Financial Reports", font=("Georgia", 18, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text="Track revenue, outstanding balances, and order statuses over time", font=("Segoe UI", 10), bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(2,0))

        right = tk.Frame(inner, bg=C["white"])
        right.pack(side=RIGHT)

        self.pdf_btn = tk.Button(right, text="📄 Generate PDF Report", font=("Segoe UI", 10, "bold"),
                                 bg=C["blue"], fg=C["white"], activebackground="#0052CC", activeforeground=C["white"],
                                 relief=FLAT, bd=0, padx=20, pady=10, cursor="hand2",
                                 command=self._export_pdf)
        self.pdf_btn.pack()

    def _build_tabs(self):
        bar = tk.Frame(self, bg=C["bg"])
        bar.grid(row=1, column=0, sticky=EW, padx=30, pady=(20, 0))

        self._active_tab = "financial"
        self._tab_btns = {}
        for key, label in [("financial", "💰 Financial Summary"), ("performance", "📈 Performance Report")]:
            b = tk.Label(bar, text=label, font=("Segoe UI", 10, "bold"), padx=18, pady=10, cursor="hand2",
                         highlightbackground=C["border"], highlightthickness=1)
            b.pack(side=LEFT, padx=(0, 6))
            b.bind("<Button-1>", lambda e, k=key: self._show_tab(k))
            self._tab_btns[key] = b
        self._style_tabs()

    def _style_tabs(self):
        for key, b in self._tab_btns.items():
            active = key == self._active_tab
            b.config(bg=C["white"] if active else C["bg"],
                      fg=C["blue"] if active else C["sub"],
                      highlightthickness=1 if active else 0)

    def _show_tab(self, key):
        if key == self._active_tab:
            return
        self._active_tab = key
        self._style_tabs()

        if key == "financial":
            self.perf_container.grid_forget()
            self.fin_container.grid(row=3, column=0, sticky=NSEW, padx=30, pady=20)
            self.pdf_btn.config(text="📄 Generate PDF Report", command=self._export_pdf)
        else:
            self.fin_container.grid_forget()
            self.perf_container.grid(row=3, column=0, sticky=NSEW, padx=30, pady=20)
            self.pdf_btn.config(text="📄 Generate Performance PDF", command=self._export_performance_pdf)

    def _build_filters(self):
        f_frame = tk.Frame(self, bg=C["bg"])
        f_frame.grid(row=2, column=0, sticky=EW, padx=30, pady=(20, 0))

        # Default to 1st of current month to today
        today = date.today()
        first_day = today.replace(day=1)

        wrap = tk.Frame(f_frame, bg=C["white"], highlightbackground=C["border"], highlightthickness=1, padx=16, pady=12)
        wrap.pack(fill=X)

        tk.Label(wrap, text="📅 Filter Period:", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(side=LEFT, padx=(0, 16))

        tk.Label(wrap, text="Start Date:", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 8))
        self.v_start = tb.DateEntry(wrap, bootstyle="primary", dateformat="%Y-%m-%d", startdate=first_day)
        self.v_start.pack(side=LEFT, padx=(0, 24))

        tk.Label(wrap, text="End Date:", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 8))
        self.v_end = tb.DateEntry(wrap, bootstyle="primary", dateformat="%Y-%m-%d", startdate=today)
        self.v_end.pack(side=LEFT, padx=(0, 24))

        tk.Button(wrap, text="↻ Refresh Report", font=("Segoe UI", 9, "bold"),
                  bg=C["row_alt"], fg=C["label"], highlightbackground=C["border"], highlightthickness=1,
                  relief=FLAT, cursor="hand2", padx=16, pady=4, command=self._generate_report).pack(side=LEFT)

    def _build_content(self):
        # ── Scrollable Body ──
        wrap = tk.Frame(self, bg=C["bg"])
        self.fin_container = wrap
        wrap.grid(row=3, column=0, sticky=NSEW, padx=30, pady=20)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0)
        vsb = tb.Scrollbar(wrap, orient=VERTICAL, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.grid(row=0, column=0, sticky=NSEW)
        vsb.grid(row=0, column=1, sticky=NS)

        self.body = tk.Frame(self.canvas, bg=C["bg"])
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor=NW)

        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self._win, width=e.width))
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        # KPI CARDS ROW
        self.kpi_frame = tk.Frame(self.body, bg=C["bg"])
        self.kpi_frame.pack(fill=X, pady=(0, 20))
        self.kpi_frame.columnconfigure((0,1,2,3), weight=1, uniform="kpi")

        self.k_billed  = self._stat_card(self.kpi_frame, 0, "Total Billed (Orders)", "UGX 0", C["blue"], C["blue_bg"])
        self.k_revenue = self._stat_card(self.kpi_frame, 1, "Cash Collected (Period)", "UGX 0", C["accent"], C["accent_bg"])
        self.k_balance = self._stat_card(self.kpi_frame, 2, "Outstanding Balances", "UGX 0", C["red"], C["red_bg"])
        self.k_orders  = self._stat_card(self.kpi_frame, 3, "Total Orders", "0", C["label"], C["white"])

        # GROUPED INSIGHTS ROW
        insight_row = tk.Frame(self.body, bg=C["bg"])
        insight_row.pack(fill=X, pady=(0, 20))
        insight_row.columnconfigure((0,1), weight=1, uniform="grp")

        self.grp_payment = self._insight_box(insight_row, 0, "💳 Payment Status Breakdown")
        self.grp_status  = self._insight_box(insight_row, 1, "🔬 Test Completion Status")

        # DETAILED TABLE
        self._build_table()

    def _stat_card(self, parent, col, label, value, fg, bg):
        wrap = tk.Frame(parent, bg=C["bg"])
        wrap.grid(row=0, column=col, sticky=NSEW, padx=(0 if col==0 else 10, 0 if col==3 else 10))

        card = tk.Frame(wrap, bg=fg, corner_radius=14)
        card.pack(fill=BOTH, expand=True)

        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(fill=BOTH, expand=True, padx=16, pady=14)

        tk.Label(inner, text=label, font=("Segoe UI", 11, "bold"), bg="transparent", fg="white").pack(anchor=W)
        val_lbl = tk.Label(inner, text=value, font=("Segoe UI", 24, "bold"), bg="transparent", fg="white")
        val_lbl.pack(anchor=W, pady=(8, 0))
        val_lbl.outer = wrap   # lets callers hide/show the whole card (e.g. when a module is disabled)
        return val_lbl

    def _insight_box(self, parent, col, title):
        wrap = tk.Frame(parent, bg=C["bg"])
        wrap.grid(row=0, column=col, sticky=NSEW, padx=(0 if col==0 else 10, 0 if col==1 else 10))

        card = tk.Frame(wrap, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill=BOTH, expand=True)

        tk.Label(card, text=title, font=("Segoe UI", 11, "bold"), bg=C["header_bg"], fg=C["label"], anchor=W, padx=20, pady=12).pack(fill=X)
        tk.Frame(card, bg=C["border"], height=1).pack(fill=X)

        content = tk.Frame(card, bg=C["white"])
        content.pack(fill=BOTH, expand=True, padx=20, pady=16)
        return content

    def _build_table(self):
        card = tk.Frame(self.body, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill=X, pady=(0, 20))

        hdr = tk.Frame(card, bg=C["white"])
        hdr.pack(fill=X, padx=20, pady=16)
        tk.Label(hdr, text="🧾 Detailed Order Breakdown", font=("Segoe UI", 12, "bold"), bg=C["white"], fg=C["label"]).pack(side=LEFT)

        tk.Frame(card, bg=C["border"], height=1).pack(fill=X)

        ch = tk.Frame(card, bg=C["header_bg"])
        ch.pack(fill=X)
        for title, w in [("Date", 100), ("Order #", 80), ("Patient", 200), ("Billed", 100), ("Paid", 100), ("Balance", 100), ("Pay Status", 100), ("Lab Status", 100)]:
            tk.Label(ch, text=title.upper(), font=("Segoe UI", 8, "bold"), bg=C["header_bg"], fg=C["header_fg"],
                     padx=12, pady=10, width=w//8, anchor=W).pack(side=LEFT)

        self.tbl_body = tk.Frame(card, bg=C["white"])
        self.tbl_body.pack(fill=X)

    # ─────────────────────────────────────────────────────────────────────────────
    #  PERFORMANCE TAB — Lab & Dentistry, "what was done" over a date range
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_performance_content(self):
        wrap = tk.Frame(self, bg=C["bg"])
        self.perf_container = wrap
        # Not gridded yet — "financial" is the default active tab.
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        canvas = tk.Canvas(wrap, bg=C["bg"], highlightthickness=0)
        vsb = tb.Scrollbar(wrap, orient=VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.grid(row=0, column=0, sticky=NSEW)
        vsb.grid(row=0, column=1, sticky=NS)

        body = tk.Frame(canvas, bg=C["bg"])
        win = canvas.create_window((0, 0), window=body, anchor=NW)
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win, width=e.width))

        # KPI CARDS ROW
        kpi = tk.Frame(body, bg=C["bg"])
        kpi.pack(fill=X, pady=(0, 20))
        kpi.columnconfigure((0, 1, 2, 3), weight=1, uniform="pkpi")

        self.p_lab_rev      = self._stat_card(kpi, 0, "Lab Revenue (Period)", "UGX 0", C["blue"], C["blue_bg"])
        self.p_dental_rev   = self._stat_card(kpi, 1, "Dentistry Revenue (Period)", "UGX 0", C["accent"], C["accent_bg"])
        self.p_combined_rev = self._stat_card(kpi, 2, "Combined Revenue", "UGX 0", C["label"], C["white"])
        self.p_services     = self._stat_card(kpi, 3, "Services Performed", "0", C["gold"], C["gold_bg"])

        # BREAKDOWN ROW — what was done, per department
        brk_row = tk.Frame(body, bg=C["bg"])
        brk_row.pack(fill=X, pady=(0, 20))
        brk_row.columnconfigure((0, 1), weight=1, uniform="brk")

        self.lab_breakdown_box    = self._breakdown_box(brk_row, 0, "🔬 Lab Tests Performed")
        self.dental_breakdown_box = self._breakdown_box(brk_row, 1, "🦷 Dentistry Procedures Performed")

        staff_row = tk.Frame(body, bg=C["bg"])
        staff_row.pack(fill=X, pady=(0, 20))
        staff_row.columnconfigure(0, weight=1)
        self.staff_performance_box = self._breakdown_box(
            staff_row, 0, "Staff / Seller Performance")

        # DETAILED ACTIVITY LOG
        card = tk.Frame(body, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill=X, pady=(0, 20))

        hdr = tk.Frame(card, bg=C["white"])
        hdr.pack(fill=X, padx=20, pady=16)
        tk.Label(hdr, text="📋 Activity Log — What Was Done", font=("Segoe UI", 12, "bold"), bg=C["white"], fg=C["label"]).pack(side=LEFT)

        tk.Frame(card, bg=C["border"], height=1).pack(fill=X)

        ch = tk.Frame(card, bg=C["header_bg"])
        ch.pack(fill=X)
        for title, w in [("Date", 100), ("Dept", 80), ("Patient", 180), ("Service", 220), ("Staff", 140), ("Cost", 100)]:
            tk.Label(ch, text=title.upper(), font=("Segoe UI", 8, "bold"), bg=C["header_bg"], fg=C["header_fg"],
                     padx=12, pady=10, width=w // 8, anchor=W).pack(side=LEFT)

        self.activity_tbl_body = tk.Frame(card, bg=C["white"])
        self.activity_tbl_body.pack(fill=X)

    def _breakdown_box(self, parent, col, title):
        wrap = tk.Frame(parent, bg=C["bg"])
        wrap.grid(row=0, column=col, sticky=NSEW, padx=(0 if col == 0 else 10, 0 if col == 1 else 10))

        card = tk.Frame(wrap, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        card.pack(fill=BOTH, expand=True)

        tk.Label(card, text=title, font=("Segoe UI", 11, "bold"), bg=C["header_bg"], fg=C["label"], anchor=W, padx=20, pady=12).pack(fill=X)
        tk.Frame(card, bg=C["border"], height=1).pack(fill=X)

        content = tk.Frame(card, bg=C["white"])
        content.pack(fill=BOTH, expand=True, padx=20, pady=16)
        content.outer = wrap   # lets callers hide/show the whole box (e.g. when a module is disabled)
        return content

    def _render_breakdown_rows(self, parent, data, empty_text):
        for w in parent.winfo_children():
            w.destroy()

        if not data:
            tk.Label(parent, text=empty_text, font=("Segoe UI", 10), bg=C["white"], fg=C["hint"], pady=20).pack()
            return

        hdr = tk.Frame(parent, bg=C["white"])
        hdr.pack(fill=X, pady=(0, 6))
        tk.Label(hdr, text="SERVICE", font=("Segoe UI", 8, "bold"), bg=C["white"], fg=C["hint"], anchor=W, width=22).pack(side=LEFT)
        tk.Label(hdr, text="COUNT", font=("Segoe UI", 8, "bold"), bg=C["white"], fg=C["hint"], anchor=E, width=8).pack(side=LEFT)
        tk.Label(hdr, text="REVENUE", font=("Segoe UI", 8, "bold"), bg=C["white"], fg=C["hint"], anchor=E, width=14).pack(side=LEFT)
        tk.Label(hdr, text="COST", font=("Segoe UI", 8, "bold"), bg=C["white"], fg=C["hint"], anchor=E, width=12).pack(side=LEFT)
        tk.Label(hdr, text="PROFIT", font=("Segoe UI", 8, "bold"), bg=C["white"], fg=C["hint"], anchor=E, width=12).pack(side=LEFT)

        for row in data:
            r = tk.Frame(parent, bg=C["white"])
            r.pack(fill=X, pady=3)
            tk.Label(r, text=row["name"], font=("Segoe UI", 9), bg=C["white"], fg=C["label"], anchor=W, width=22).pack(side=LEFT)
            tk.Label(r, text=str(row["count"]), font=("Segoe UI", 9), bg=C["white"], fg=C["sub"], anchor=E, width=8).pack(side=LEFT)
            tk.Label(r, text=_fmt_ugx(row["revenue"]), font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["accent"], anchor=E, width=14).pack(side=LEFT)
            cost = row.get("cost", 0)
            profit = row["revenue"] - cost
            tk.Label(r, text=_fmt_ugx(cost), font=("Segoe UI", 9), bg=C["white"], fg=C["sub"], anchor=E, width=12).pack(side=LEFT)
            tk.Label(r, text=_fmt_ugx(profit), font=("Segoe UI", 9, "bold"), bg=C["white"],
                     fg=C["accent"] if profit >= 0 else C["red"], anchor=E, width=12).pack(side=LEFT)

    def _render_activity_table(self):
        for w in self.activity_tbl_body.winfo_children():
            w.destroy()

        if not self._activity_log:
            tk.Label(self.activity_tbl_body, text="No lab tests or dentistry procedures performed in this period.",
                     font=("Segoe UI", 10), bg=C["white"], fg=C["hint"], pady=40).pack()
            return

        for i, a in enumerate(self._activity_log):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            row = tk.Frame(self.activity_tbl_body, bg=bg)
            row.pack(fill=X)
            tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

            dept_c = C["blue"] if a["dept"] == "Lab" else C["accent"]
            cols = [
                (a["date"], 100, C["sub"], False),
                (a["dept"], 80, dept_c, True),
                (a["patient"], 180, C["label"], True),
                (a["service"], 220, C["label"], False),
                (a["staff"], 140, C["sub"], False),
                (_fmt_ugx(a["cost"]), 100, C["label"], True),
            ]
            for txt, w, fg, bold in cols:
                fnt = ("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9)
                tk.Label(row, text=txt, font=fnt, bg=bg, fg=fg, padx=12, pady=10, width=w // 8, anchor=W).pack(side=LEFT)

    # ─────────────────────────────────────────────────────────────────────────────
    #  DATA LOGIC
    # ─────────────────────────────────────────────────────────────────────────────
    def _get_db(self):
        if self._db: return self._db
        from data_service import db
        return db

    def _load_raw_data(self):
        self._dentistry_enabled = is_dentistry_enabled()
        try:
            db = self._get_db()
            self._orders     = db.get("test_orders") or []
            self._patients   = db.get("patients") or []
            self._payments   = db.get("payments") or []
            self._tests      = db.get("tests") or []
            self._components = db.get("test_components") or []
            self._items      = db.get("result_items") or []

            self._dental_treatments = db.get("dental_treatments") or []
            self._dental_items      = db.get("dental_treatment_items") or []
            self._dental_procedures = db.get("dental_procedures") or []
            self._staff             = db.get("staff") or []
            self._inventory         = db.get("inventory_items") or []
            self._inventory_defaults = db.get("test_inventory_defaults") or []

            orgs = db.get("organizations") or []
            self._org = orgs[0] if orgs else {}
        except Exception as e:
            print(f"[reports] Raw data load error: {e}")

    def _generate_report(self):
        # 1. Get Dates
        start_str = self.v_start.entry.get().strip()
        end_str   = self.v_end.entry.get().strip()

        try:
            # Validate format
            datetime.strptime(start_str, "%Y-%m-%d")
            datetime.strptime(end_str, "%Y-%m-%d")
        except ValueError:
            messagebox.showwarning("Invalid Date", "Dates must be in YYYY-MM-DD format.")
            return

        # 2. Filter Orders by Date
        filtered_orders = []
        for o in self._orders:
            dt = str(o.get("order_date", ""))[:10]
            if start_str <= dt <= end_str:
                filtered_orders.append(o)

        # 3. Filter Payments by Date (Strictly for Cash Collected metric)
        total_collected_period = 0.0
        for p in self._payments:
            p_dt = str(p.get("paid_at", ""))[:10]
            if start_str <= p_dt <= end_str:
                try: total_collected_period += float(p.get("amount", 0))
                except: pass

        # 4. Calculate Order Specific Financials
        tests_map = {str(t.get("id")): t for t in self._tests}
        comp_to_test = {str(c.get("id")): str(c.get("test_id")) for c in self._components}

        # Map item -> order -> tests
        order_tests = {}
        for it in self._items:
            cid = str(it.get("component_id"))
            oid = str(it.get("order_id"))
            tid = comp_to_test.get(cid)
            if tid:
                order_tests.setdefault(oid, set()).add(tid)

        # Map Payments -> Orders (Lifetime payments for these specific orders)
        pay_totals = {}
        for p in self._payments:
            oid = str(p.get("order_id"))
            try: amt = float(p.get("amount", 0))
            except: amt = 0.0
            pay_totals[oid] = pay_totals.get(oid, 0.0) + amt

        self._report_orders = []
        total_billed = 0.0
        total_balance = 0.0

        pay_status_counts = {"Paid": 0, "Partial": 0, "Unpaid": 0}
        lab_status_counts = {"Pending": 0, "Collected": 0, "Completed": 0, "Cancelled": 0}

        pt_map = {str(p.get("id")): p.get("full_name", "—") for p in self._patients}

        for o in filtered_orders:
            oid = str(o.get("id"))
            tids = order_tests.get(oid, set())

            # Cost
            cost = sum(float(tests_map.get(t, {}).get("price", 0)) for t in tids)

            # Paid (Lifetime for this order)
            paid = pay_totals.get(oid, 0.0)
            bal = max(0.0, cost - paid)

            # Payment Status
            if cost == 0: pstat = "—"
            elif paid <= 0: pstat = "Unpaid"
            elif bal <= 0.01: pstat = "Paid"
            else: pstat = "Partial"

            # Lab Status
            lstat = str(o.get("status", "Pending")).capitalize()

            # Aggregations
            total_billed += cost
            total_balance += bal

            if pstat in pay_status_counts: pay_status_counts[pstat] += 1
            if lstat in lab_status_counts: lab_status_counts[lstat] += 1

            self._report_orders.append({
                "id": o.get("id"),
                "date": str(o.get("order_date", ""))[:10],
                "patient": pt_map.get(str(o.get("patient_id")), "Unknown"),
                "cost": cost,
                "paid": paid,
                "balance": bal,
                "pay_status": pstat,
                "lab_status": lstat
            })

        self._report_orders.sort(key=lambda x: x["id"], reverse=True)

        # 5. Update UI
        self.k_billed.config(text=_fmt_ugx(total_billed))
        self.k_revenue.config(text=_fmt_ugx(total_collected_period))
        self.k_balance.config(text=_fmt_ugx(total_balance))
        self.k_orders.config(text=str(len(filtered_orders)))

        # Update Insights
        for w in self.grp_payment.winfo_children(): w.destroy()
        for stat, cnt in pay_status_counts.items():
            self._render_insight_row(self.grp_payment, stat, cnt, len(filtered_orders))

        for w in self.grp_status.winfo_children(): w.destroy()
        for stat, cnt in lab_status_counts.items():
            self._render_insight_row(self.grp_status, stat, cnt, len(filtered_orders))

        # Update Table
        self._render_table()

        # Save summary for PDF
        self._summary = {
            "start": start_str,
            "end": end_str,
            "orders": len(filtered_orders),
            "billed": total_billed,
            "collected": total_collected_period,
            "balance": total_balance,
            "pay_counts": pay_status_counts,
            "lab_counts": lab_status_counts
        }

        # Performance tab (Lab + Dentistry) shares the same date range
        self._generate_performance_report(start_str, end_str, tests_map, comp_to_test, pt_map)

    def _generate_performance_report(self, start_str, end_str, tests_map, comp_to_test, pt_map):
        """What was actually done (tests run, procedures completed) in the
        period, broken down by service and by department, for both Lab and
        Dentistry — distinct from the order-level financial view above."""
        staff_map = {str(s.get("id")): s.get("username", "—") for s in self._staff}

        # ── LAB: tests with at least one recorded result in the period ──────
        inventory_cost = {
            str(i.get("id")): float(i.get("unit_cost", 0) or 0)
            for i in self._inventory
        }
        test_cost = {}
        for link in self._inventory_defaults:
            test_id = str(link.get("test_id"))
            test_cost[test_id] = test_cost.get(test_id, 0) + (
                float(link.get("quantity_used", 0) or 0) *
                inventory_cost.get(str(link.get("inventory_item_id")), 0)
            )

        orders_in_range = {
            str(o["id"]): o for o in self._orders
            if start_str <= str(o.get("order_date", ""))[:10] <= end_str
        }

        order_tests = {}
        for it in self._items:
            oid = str(it.get("order_id"))
            if oid not in orders_in_range:
                continue
            tid = comp_to_test.get(str(it.get("component_id")))
            if tid:
                order_tests.setdefault(oid, set()).add(tid)

        lab_breakdown = {}
        lab_revenue = 0.0
        lab_services = 0
        activity = []

        for oid, tids in order_tests.items():
            o = orders_in_range[oid]
            odate = str(o.get("order_date", ""))[:10]
            patient = pt_map.get(str(o.get("patient_id")), "Unknown")
            staff_name = staff_map.get(str(o.get("staff_id")), "—")
            for tid in tids:
                t = tests_map.get(tid, {})
                name = t.get("test_name", "Unknown Test")
                price = float(t.get("price", 0) or 0)

                b = lab_breakdown.setdefault(tid, {"name": name, "count": 0, "revenue": 0.0})
                b["count"] += 1
                b["revenue"] += price
                b["cost"] = b.get("cost", 0) + test_cost.get(tid, 0)
                lab_revenue += price
                lab_services += 1

                activity.append({"date": odate, "dept": "Lab", "patient": patient,
                                  "service": name, "staff": staff_name, "cost": price})

        # ── DENTISTRY: treatment items actually completed in the period ────
        # Skipped entirely when the module is off (Settings → Modules) — no
        # dental revenue, breakdown, or activity rows leak into the report.
        dental_breakdown = {}
        dental_revenue = 0.0
        dental_services = 0

        if self._dentistry_enabled:
            treatments_in_range = {
                str(tr["id"]): tr for tr in self._dental_treatments
                if start_str <= str(tr.get("treatment_date", ""))[:10] <= end_str
            }
            proc_map = {str(p.get("id")): p for p in self._dental_procedures}

            for it in self._dental_items:
                tid = str(it.get("treatment_id"))
                if tid not in treatments_in_range:
                    continue
                if str(it.get("status", "")).strip().lower() != "completed":
                    continue

                tr = treatments_in_range[tid]
                pid = str(it.get("procedure_id"))
                proc = proc_map.get(pid, {})
                name = proc.get("name", "Unknown Procedure")
                price = float(it.get("price", 0) or 0)

                b = dental_breakdown.setdefault(pid, {"name": name, "count": 0, "revenue": 0.0})
                b["count"] += 1
                b["revenue"] += price
                b["cost"] = b.get("cost", 0) + float(proc.get("cost_price", 0) or 0)
                dental_revenue += price
                dental_services += 1

                activity.append({
                    "date": str(tr.get("treatment_date", ""))[:10],
                    "dept": "Dental",
                    "patient": pt_map.get(str(tr.get("patient_id")), "Unknown"),
                    "service": name,
                    "staff": staff_map.get(str(tr.get("staff_id")), "—"),
                    "cost": price,
                })

        activity.sort(key=lambda r: r["date"], reverse=True)

        self._lab_breakdown    = sorted(lab_breakdown.values(), key=lambda x: x["revenue"], reverse=True)
        self._dental_breakdown = sorted(dental_breakdown.values(), key=lambda x: x["revenue"], reverse=True)
        self._activity_log     = activity
        staff_performance = {}
        for row in activity:
            stat = staff_performance.setdefault(row["staff"], {
                "name": row["staff"], "count": 0, "revenue": 0.0, "cost": 0.0})
            stat["count"] += 1
            stat["revenue"] += row["cost"]
        self._staff_performance = sorted(
            staff_performance.values(),
            key=lambda item: (item["revenue"], item["count"]), reverse=True)

        self._perf_summary = {
            "start": start_str, "end": end_str,
            "lab_revenue": lab_revenue, "lab_services": lab_services,
            "dental_revenue": dental_revenue, "dental_services": dental_services,
            "combined_revenue": lab_revenue + dental_revenue,
            "combined_services": lab_services + dental_services,
        }

        # Update UI
        self.p_lab_rev.config(text=_fmt_ugx(lab_revenue))
        self.p_dental_rev.config(text=_fmt_ugx(dental_revenue))
        self.p_combined_rev.config(text=_fmt_ugx(lab_revenue + dental_revenue))
        self.p_services.config(text=str(lab_services + dental_services))

        # Dentistry revenue card + breakdown box only show while the
        # Dentistry module is enabled (Settings → Modules).
        if self._dentistry_enabled:
            self.p_dental_rev.outer.grid()
            self.dental_breakdown_box.outer.grid()
        else:
            self.p_dental_rev.outer.grid_remove()
            self.dental_breakdown_box.outer.grid_remove()

        self._render_breakdown_rows(self.lab_breakdown_box, self._lab_breakdown, "No lab tests performed in this period.")
        self._render_breakdown_rows(self.dental_breakdown_box, self._dental_breakdown, "No dentistry procedures completed in this period.")
        self._render_breakdown_rows(self.staff_performance_box, self._staff_performance,
                                    "No staff activity in this period.")
        self._render_activity_table()

    def _render_insight_row(self, parent, label, count, total):
        row = tk.Frame(parent, bg=C["white"])
        row.pack(fill=X, pady=6)

        pct = (count / total * 100) if total else 0

        tk.Label(row, text=label, font=("Segoe UI", 10), bg=C["white"], fg=C["sub"], width=15, anchor=W).pack(side=LEFT)
        tk.Label(row, text=f"{count}", font=("Segoe UI", 10, "bold"), bg=C["white"], fg=C["label"]).pack(side=LEFT)
        tk.Label(row, text=f"({pct:.1f}%)", font=("Segoe UI", 9), bg=C["white"], fg=C["hint"]).pack(side=LEFT, padx=8)

    def _render_table(self):
        for w in self.tbl_body.winfo_children(): w.destroy()

        if not self._report_orders:
            tk.Label(self.tbl_body, text="No orders found in this period.", font=("Segoe UI", 10), bg=C["white"], fg=C["hint"], pady=40).pack()
            return

        for i, o in enumerate(self._report_orders):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            row = tk.Frame(self.tbl_body, bg=bg)
            row.pack(fill=X)
            tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

            cols = [
                (o["date"], 100, C["sub"], False),
                (f"#{o['id']:04d}", 80, C["sub"], True),
                (o["patient"], 200, C["label"], True),
                (_fmt_ugx(o["cost"]), 100, C["label"], False),
                (_fmt_ugx(o["paid"]), 100, C["accent"] if o["paid"]>0 else C["hint"], True),
                (_fmt_ugx(o["balance"]), 100, C["red"] if o["balance"]>0 else C["sub"], True),
            ]

            for txt, w, fg, bold in cols:
                fnt = ("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9)
                tk.Label(row, text=txt, font=fnt, bg=bg, fg=fg, padx=12, pady=10, width=w//8, anchor=W).pack(side=LEFT)

            # Badges
            pay_c = C["accent"] if o["pay_status"]=="Paid" else (C["red"] if o["pay_status"]=="Unpaid" else C["gold"])
            lab_c = C["accent"] if o["lab_status"]=="Completed" else (C["blue"] if o["lab_status"]=="Collected" else C["gold"])

            tk.Label(row, text=o["pay_status"].upper(), font=("Segoe UI", 7, "bold"), fg=pay_c, bg=bg, width=100//8, anchor=W).pack(side=LEFT, padx=12)
            tk.Label(row, text=o["lab_status"].upper(), font=("Segoe UI", 7, "bold"), fg=lab_c, bg=bg, width=100//8, anchor=W).pack(side=LEFT, padx=12)


    # ─────────────────────────────────────────────────────────────────────────────
    #  PDF EXPORT (PAGINATED REPORT)
    # ─────────────────────────────────────────────────────────────────────────────
    def _export_pdf(self):
        if not HAS_REPORTLAB:
            messagebox.showerror("Missing Library", "Install reportlab to enable PDF exports:\n\npip install reportlab")
            return

        if not self._report_orders:
            messagebox.showwarning("No Data", "No data to export for the selected period.")
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"Business_Report_{self._summary['start']}_to_{self._summary['end']}.pdf"

        filepath = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile=default_name,
            title="Save Report",
            filetypes=[("PDF Files", "*.pdf")]
        )
        if not filepath: return

        self.pdf_btn.config(text="Generating...", state=tk.DISABLED)
        self.update()

        try:
            self._build_pdf(filepath)
            messagebox.showinfo("Export Successful", f"Report saved to:\n{filepath}")

            # Auto open
            if platform.system() == "Windows": os.startfile(filepath)
            elif platform.system() == "Darwin": subprocess.Popen(["open", filepath])
            else: subprocess.Popen(["xdg-open", filepath])

        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to generate PDF:\n{e}")
        finally:
            self.pdf_btn.config(text="📄 Generate PDF Report", state=tk.NORMAL)

    def _build_pdf(self, filepath):
        doc = SimpleDocTemplate(filepath, pagesize=landscape(A4),
                                rightMargin=15*mm, leftMargin=15*mm,
                                topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        styles = getSampleStyleSheet()

        # Custom Styles
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor(C["label"]), spaceAfter=10)
        sub_style = ParagraphStyle('Sub', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor(C["sub"]), spaceAfter=20)
        h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, textColor=colors.HexColor(C["blue"]), spaceBefore=15, spaceAfter=10)

        # Header — logo (if uploaded in Settings → Organization) + full org details
        logo_path = self._org.get("logo")
        if logo_path and os.path.exists(str(logo_path)):
            try:
                elements.append(Image(str(logo_path), width=18*mm, height=18*mm))
                elements.append(Spacer(1, 6))
            except Exception:
                pass

        org_name = self._org.get("name", "Kodata ltd")
        elements.append(Paragraph(f"<b>{org_name}</b> - Business & Financial Report", title_style))

        contact_bits = [self._org.get("address"),
                        " · ".join(filter(None, [self._org.get("phone"), self._org.get("email")])),
                        f"Reg No: {self._org['lab_reg_no']}" if self._org.get("lab_reg_no") else None]
        contact_line = "  |  ".join(b for b in contact_bits if b)
        if contact_line:
            elements.append(Paragraph(contact_line, sub_style))

        elements.append(Paragraph(f"Reporting Period: <b>{self._summary['start']}</b> to <b>{self._summary['end']}</b>", sub_style))

        # KPI Summary Table
        elements.append(Paragraph("Executive Summary", h2_style))

        sum_data = [
            ["Total Orders", "Total Billed", "Cash Collected", "Outstanding Balance"],
            [
                str(self._summary["orders"]),
                _fmt_ugx(self._summary["billed"]),
                _fmt_ugx(self._summary["collected"]),
                _fmt_ugx(self._summary["balance"])
            ]
        ]

        t_sum = Table(sum_data, colWidths=[60*mm, 60*mm, 60*mm, 60*mm])
        t_sum.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(C["header_bg"])),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor(C["header_fg"])),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, 1), 14),
            ('TEXTCOLOR', (0, 1), (0, 1), colors.HexColor(C["label"])),
            ('TEXTCOLOR', (1, 1), (1, 1), colors.HexColor(C["blue"])),
            ('TEXTCOLOR', (2, 1), (2, 1), colors.HexColor(C["accent"])),
            ('TEXTCOLOR', (3, 1), (3, 1), colors.HexColor(C["red"])),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
        ]))
        elements.append(t_sum)
        elements.append(Spacer(1, 20))

        # Detailed Table
        elements.append(Paragraph("Detailed Order Breakdown", h2_style))

        tbl_data = [["Date", "Order #", "Patient", "Billed (UGX)", "Paid (UGX)", "Balance (UGX)", "Pay Status", "Lab Status"]]
        for o in self._report_orders:
            tbl_data.append([
                o["date"],
                f"#{o['id']:04d}",
                o["patient"],
                f"{o['cost']:,.0f}",
                f"{o['paid']:,.0f}",
                f"{o['balance']:,.0f}",
                o["pay_status"],
                o["lab_status"]
            ])

        # Table formatting
        t_det = Table(tbl_data, repeatRows=1, colWidths=[25*mm, 20*mm, 60*mm, 30*mm, 30*mm, 30*mm, 30*mm, 30*mm])
        t_det.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(C["header_bg"])),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor(C["header_fg"])),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
            ('ALIGN', (3, 1), (5, -1), 'RIGHT'), # Right align financials
        ]))

        elements.append(t_det)

        # Build Document
        doc.build(elements)

    # ─────────────────────────────────────────────────────────────────────────────
    #  PDF EXPORT — Performance Report (Lab & Dentistry)
    # ─────────────────────────────────────────────────────────────────────────────
    def _export_performance_pdf(self):
        if not HAS_REPORTLAB:
            messagebox.showerror("Missing Library", "Install reportlab to enable PDF exports:\n\npip install reportlab")
            return

        if not self._activity_log:
            messagebox.showwarning("No Data", "No tests or procedures were performed in the selected period.")
            return

        default_name = f"Performance_Report_{self._perf_summary['start']}_to_{self._perf_summary['end']}.pdf"

        filepath = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile=default_name,
            title="Save Performance Report",
            filetypes=[("PDF Files", "*.pdf")]
        )
        if not filepath: return

        self.pdf_btn.config(text="Generating...", state=tk.DISABLED)
        self.update()

        try:
            self._build_performance_pdf(filepath)
            messagebox.showinfo("Export Successful", f"Report saved to:\n{filepath}")

            if platform.system() == "Windows": os.startfile(filepath)
            elif platform.system() == "Darwin": subprocess.Popen(["open", filepath])
            else: subprocess.Popen(["xdg-open", filepath])

        except Exception as e:
            messagebox.showerror("Export Error", f"Failed to generate PDF:\n{e}")
        finally:
            self.pdf_btn.config(text="📄 Generate Performance PDF", state=tk.NORMAL)

    def _build_performance_pdf(self, filepath):
        doc = SimpleDocTemplate(filepath, pagesize=landscape(A4),
                                rightMargin=15*mm, leftMargin=15*mm,
                                topMargin=15*mm, bottomMargin=15*mm)
        elements = []
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor(C["label"]), spaceAfter=10)
        sub_style = ParagraphStyle('Sub', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor(C["sub"]), spaceAfter=20)
        h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, textColor=colors.HexColor(C["blue"]), spaceBefore=15, spaceAfter=10)

        logo_path = self._org.get("logo")
        if logo_path and os.path.exists(str(logo_path)):
            try:
                elements.append(Image(str(logo_path), width=18*mm, height=18*mm))
                elements.append(Spacer(1, 6))
            except Exception:
                pass

        org_name = self._org.get("name", "Kodata ltd")
        elements.append(Paragraph(f"<b>{org_name}</b> - Performance Report (Lab &amp; Dentistry)", title_style))
        elements.append(Paragraph(
            f"Reporting Period: <b>{self._perf_summary['start']}</b> to <b>{self._perf_summary['end']}</b>",
            sub_style))

        # KPI Summary
        elements.append(Paragraph("Executive Summary", h2_style))

        if self._dentistry_enabled:
            headers = ["Lab Revenue", "Dentistry Revenue", "Combined Revenue", "Services Performed"]
            values  = [
                _fmt_ugx(self._perf_summary["lab_revenue"]),
                _fmt_ugx(self._perf_summary["dental_revenue"]),
                _fmt_ugx(self._perf_summary["combined_revenue"]),
                str(self._perf_summary["combined_services"]),
            ]
            value_colors = [C["blue"], C["accent"], C["label"], C["gold"]]
        else:
            headers = ["Lab Revenue", "Services Performed"]
            values  = [
                _fmt_ugx(self._perf_summary["lab_revenue"]),
                str(self._perf_summary["combined_services"]),
            ]
            value_colors = [C["blue"], C["gold"]]

        col_w = 240 / len(headers)
        t_sum = Table([headers, values], colWidths=[col_w * mm] * len(headers))
        sum_style = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(C["header_bg"])),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor(C["header_fg"])),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, 1), 14),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
            ('TOPPADDING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
        ]
        for i, vc in enumerate(value_colors):
            sum_style.append(('TEXTCOLOR', (i, 1), (i, 1), colors.HexColor(vc)))
        t_sum.setStyle(TableStyle(sum_style))
        elements.append(t_sum)
        elements.append(Spacer(1, 20))

        # Breakdown tables (side note: rendered as two stacked tables, not
        # side-by-side, so each stays readable in landscape A4)
        def _breakdown_table(title, rows):
            elements.append(Paragraph(title, h2_style))
            data = [["Service", "Count", "Revenue (UGX)"]]
            for r in rows:
                data.append([r["name"], str(r["count"]), f"{r['revenue']:,.0f}"])
            if len(data) == 1:
                data.append(["—", "—", "—"])
            t = Table(data, repeatRows=1, colWidths=[120*mm, 30*mm, 40*mm])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(C["header_bg"])),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor(C["header_fg"])),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
                ('ALIGN', (1, 1), (2, -1), 'RIGHT'),
            ]))
            elements.append(t)
            elements.append(Spacer(1, 16))

        _breakdown_table("Lab Tests Performed", self._lab_breakdown)
        if self._dentistry_enabled:
            _breakdown_table("Dentistry Procedures Performed", self._dental_breakdown)

        # Detailed activity log
        elements.append(Paragraph("Detailed Activity Log", h2_style))
        tbl_data = [["Date", "Dept", "Patient", "Service", "Staff", "Cost (UGX)"]]
        for a in self._activity_log:
            tbl_data.append([a["date"], a["dept"], a["patient"], a["service"], a["staff"], f"{a['cost']:,.0f}"])

        t_act = Table(tbl_data, repeatRows=1, colWidths=[22*mm, 18*mm, 45*mm, 55*mm, 35*mm, 30*mm])
        t_act.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(C["header_bg"])),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor(C["header_fg"])),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor(C["border"])),
            ('ALIGN', (5, 1), (5, -1), 'RIGHT'),
        ]))
        elements.append(t_act)

        doc.build(elements)
