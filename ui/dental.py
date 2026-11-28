"""
ui/dental.py
============
Dentistry module — a new section inside the Lab app (not a separate
product), reusing Lab's existing patients, staff, login and licensing.

Tabs (visibility is role-gated — see permissions.DENTAL_TAB_PERMISSIONS):
  1. Charting       — FDI tooth-by-tooth diagram per patient, click a tooth
                      to set its condition. Dentist only (clinical).
  2. Treatments     — dental visits; add procedures (from a standard
                      catalog) against specific teeth picked visually from
                      that patient's chart, mark them completed.
  3. Appointments   — schedule future visits per dentist, confirm/complete/
                      cancel/no-show.
  4. Prescriptions  — write a prescription (drug/dosage/frequency/duration)
                      tied to a patient/treatment, printable as a PDF.
                      Dentist only (clinical).
  5. Recalls        — track when a patient is due back (e.g. 6-month
                      checkup) and who's overdue.
  6. Billing        — cost / paid / balance per treatment, record payments,
                      print a PDF receipt.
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
    from reportlab.lib.pagesizes import A5, A4
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

from data_service import auth
from permissions import can_access_dental_tab
from database.db import (
    FDI_QUADRANTS, TOOTH_CONDITIONS, get_dental_chart, set_tooth_condition,
    dispense_drug, restock_drug, get_low_stock_drugs, add_dental_drug,
)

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
    "cyan":       "#06B6D4",
    "cyan_lt":    "#E0F7FA",
    "label":      "#0F172A",
    "sub":        "#475569",
    "hint":       "#94A3B8",
    "row_alt":    "#F8FAFC",
    "header_bg":  "#0F172A",
    "section_bg": "#F8FAFC",
    "error":      "#FF4757",
}

CONDITION_COLORS = {
    "Healthy":             (C["accent_dk"], C["accent_lt"]),
    "Decayed":             (C["red"],       C["red_lt"]),
    "Filled":              (C["blue"],      C["blue_lt"]),
    "Missing":             (C["hint"],      "#F1F5F9"),
    "Crowned":             (C["gold"],      C["gold_lt"]),
    "Root Canal Treated":  (C["purple"],    C["purple_lt"]),
    "Impacted":            (C["red"],       C["red_lt"]),
    "Fractured":           (C["red"],       C["red_lt"]),
    "Sealant":             (C["cyan"],      C["cyan_lt"]),
    "Bridge / Pontic":     (C["gold"],      C["gold_lt"]),
    "Implant":             (C["purple"],    C["purple_lt"]),
    "Extraction Planned":  (C["red"],       C["red_lt"]),
}

TREATMENT_STATUSES = ["Planned", "In Progress", "Completed", "Cancelled"]
STATUS_META = {
    "Planned":     (C["gold"],   C["gold_lt"]),
    "In Progress": (C["blue"],   C["blue_lt"]),
    "Completed":   (C["accent"], C["accent_lt"]),
    "Cancelled":   (C["red"],    C["red_lt"]),
}

APPOINTMENT_STATUSES = ["Scheduled", "Confirmed", "Completed", "Cancelled", "No-Show"]
APPT_STATUS_META = {
    "Scheduled": (C["blue"],   C["blue_lt"]),
    "Confirmed": (C["accent"], C["accent_lt"]),
    "Completed": (C["hint"],   "#F1F5F9"),
    "Cancelled": (C["red"],    C["red_lt"]),
    "No-Show":   (C["gold"],   C["gold_lt"]),
}

RECALL_STATUSES = ["Pending", "Contacted", "Completed", "Cancelled"]
RECALL_STATUS_META = {
    "Pending":   (C["gold"],   C["gold_lt"]),
    "Contacted": (C["blue"],   C["blue_lt"]),
    "Completed": (C["accent"], C["accent_lt"]),
    "Cancelled": (C["red"],    C["red_lt"]),
}

# (icon, label, tab_key) — tab_key maps to permissions.DENTAL_TAB_PERMISSIONS
# and to DentalScreen._TAB_BUILDERS below. Order here is the display order.
ALL_TABS = [
    ("🦷", "Charting",      "charting"),
    ("📋", "Treatments",    "treatments"),
    ("📅", "Appointments",  "appointments"),
    ("💊", "Prescriptions", "prescriptions"),
    ("📦", "Drug Inventory", "drug_inventory"),
    ("🔔", "Recalls",       "recalls"),
    ("💳", "Billing",       "billing"),
]


def _fmt(amount):
    try:
        return f"UGX {float(amount):,.0f}"
    except Exception:
        return "UGX 0"


def _today():
    return date.today().isoformat()


def _current_uid():
    return (auth.user or {}).get("id")


def _text_area(parent, height=3, value=""):
    """Multi-line text area for free-text notes/descriptions/complaints —
    read back with .get('1.0', 'end-1c').strip(), not a StringVar."""
    txt = tk.Text(parent, height=height, font=("Segoe UI", 10), wrap="word",
                 relief=FLAT, highlightbackground=C["border"], highlightthickness=1,
                 bd=0, padx=8, pady=6)
    if value:
        txt.insert("1.0", value)
    return txt


class DentalScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db = db
        self._active_tab = 0
        self._chart_patient = None
        self._selected_chart_teeth = set()
        self._billing_treatment = None

        role = (auth.user or {}).get("role", "")
        self._visible_tabs = [t for t in ALL_TABS if can_access_dental_tab(role, t[2])]
        self._tab_builders = {
            "charting":       self._tab_charting,
            "treatments":     self._tab_treatments,
            "appointments":   self._tab_appointments,
            "prescriptions":  self._tab_prescriptions,
            "drug_inventory": self._tab_drug_inventory,
            "recalls":        self._tab_recalls,
            "billing":        self._tab_billing,
        }

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        self._build()

    # ─────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_tab_bar()
        self._build_content_area()
        if self._visible_tabs:
            self._switch_tab(0)
        else:
            tk.Label(self.content, text="Your role doesn't have access to any Dentistry section.",
                     font=("Segoe UI", 10), bg=C["bg"], fg=C["hint"]).pack(pady=60)

    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, sticky=EW)
        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)
        tk.Label(inner, text="🦷 Dentistry", font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(inner, text="Tooth charting, treatments and billing",
                 font=("Segoe UI", 9), bg=C["white"], fg=C["hint"]).pack(anchor=W)

    def _build_tab_bar(self):
        wrap = tk.Frame(self, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=1, column=0, sticky=EW, padx=24, pady=(16, 0))
        self._tab_btns, self._tab_unders = [], []
        for i, (icon, label, key) in enumerate(self._visible_tabs):
            col = tk.Frame(wrap, bg=C["white"])
            col.pack(side=LEFT)
            btn = tk.Label(col, text=f"  {icon}  {label}  ", font=("Segoe UI", 10),
                          bg=C["white"], fg=C["hint"], padx=6, pady=11, cursor="hand2")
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
        tab_key = self._visible_tabs[idx][2]
        self._tab_builders[tab_key]()

    # ── shared helpers ──────────────────────────────────────────────────────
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

    def _patients(self):
        return self._db.get("patients") or []

    def _patient_by_id(self, pid):
        for p in self._patients():
            if p["id"] == pid:
                return p
        return None

    def _dentists(self):
        return [s for s in (self._db.get("staff") or []) if s.get("role") == "dentist"]

    def _get_org(self):
        """Looked up fresh on every call, not cached at screen-construction
        time — this screen instance is reused for the rest of the session
        (main_app.py caches it), so a stale self._org would keep showing
        whatever was set the first time Dentistry was opened, even after
        Settings -> Organization -> Dentistry is changed later."""
        dorgs = self._db.get("dental_organization") or []
        dental_org = dorgs[0] if dorgs else {}
        if dental_org.get("name"):
            return dental_org
        orgs = self._db.get("organizations") or []
        return orgs[0] if orgs else {}

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 1 — CHARTING
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_charting(self):
        wrap = tk.Frame(self.content, bg=C["bg"])
        wrap.pack(fill=BOTH, expand=True)
        wrap.columnconfigure(0, weight=0)
        wrap.columnconfigure(1, weight=1)

        # ── left: patient search/list ──────────────────────────────────────
        left = tk.Frame(wrap, bg=C["white"], width=280,
                        highlightbackground=C["border"], highlightthickness=1)
        left.grid(row=0, column=0, sticky=NS, padx=(0, 12))
        left.grid_propagate(False)

        search_wrap = tk.Frame(left, bg=C["white"])
        search_wrap.pack(fill=X, padx=14, pady=14)
        self.v_chart_search = tk.StringVar()
        self.v_chart_search.trace_add("write", lambda *a: self._render_patient_list())
        tk.Entry(search_wrap, textvariable=self.v_chart_search,
                font=("Segoe UI", 10)).pack(fill=X)
        tk.Label(search_wrap, text="🔍 Search patient by name or phone",
                font=("Segoe UI", 7), bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(2, 0))

        self._patient_list_card = tk.Frame(left, bg=C["white"])
        self._patient_list_card.pack(fill=BOTH, expand=True)
        self._render_patient_list()

        # ── right: chart + history ──────────────────────────────────────────
        self._chart_right = tk.Frame(wrap, bg=C["bg"])
        self._chart_right.grid(row=0, column=1, sticky=NSEW)
        self._render_chart_right()

    def _render_patient_list(self):
        for w in self._patient_list_card.winfo_children():
            w.destroy()
        q = self.v_chart_search.get().strip().lower()
        patients = self._patients()
        if q:
            patients = [p for p in patients
                       if q in (p.get("full_name") or "").lower()
                       or q in (p.get("phone") or "")]
        patients = sorted(patients, key=lambda p: p.get("full_name") or "")
        if not patients:
            tk.Label(self._patient_list_card, text="No patients found.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"],
                     padx=14, pady=20).pack()
        for i, p in enumerate(patients[:200]):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            selected = self._chart_patient and self._chart_patient["id"] == p["id"]
            if selected:
                bg = C["accent_lt"]
            row = tk.Frame(self._patient_list_card, bg=bg, cursor="hand2")
            row.pack(fill=X)
            inner = tk.Frame(row, bg=bg)
            inner.pack(fill=X, padx=14, pady=9)
            tk.Label(inner, text=p.get("full_name", "—"), font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=C["label"], anchor=W).pack(fill=X)
            tk.Label(inner, text=p.get("phone", "—"), font=("Segoe UI", 8),
                     bg=bg, fg=C["hint"], anchor=W).pack(fill=X)
            for w in (row, inner, *inner.winfo_children()):
                w.bind("<Button-1>", lambda e, p=p: self._select_chart_patient(p))

    def _select_chart_patient(self, patient):
        self._chart_patient = patient
        self._selected_chart_teeth = set()
        self._render_patient_list()
        self._render_chart_right()

    def _render_chart_right(self):
        for w in self._chart_right.winfo_children():
            w.destroy()
        if not self._chart_patient:
            tk.Label(self._chart_right, text="Select a patient on the left to view their tooth chart.",
                     font=("Segoe UI", 10), bg=C["bg"], fg=C["hint"]).pack(pady=60)
            return

        p = self._chart_patient
        hdr = self._card(self._chart_right, pady=(0, 12))
        hdr_inner = tk.Frame(hdr, bg=C["white"])
        hdr_inner.pack(fill=X, padx=20, pady=14)
        name_row = tk.Frame(hdr_inner, bg=C["white"])
        name_row.pack(fill=X)
        tk.Label(name_row, text=p.get("full_name", "—"), font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        print_btn = tk.Label(name_row, text="🖨 Print Chart", font=("Segoe UI", 9, "bold"),
                             bg=C["blue_lt"], fg=C["blue"], padx=12, pady=6, cursor="hand2")
        print_btn.pack(side=RIGHT)
        print_btn.bind("<Button-1>", lambda e: self._print_chart())
        tk.Label(hdr_inner,
                 text=f"{p.get('age', '—')} yrs  ·  {p.get('gender', '—')}  ·  {p.get('phone', '—')}",
                 font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(anchor=W)

        chart_card = self._card(self._chart_right, pady=(0, 12))
        chart_inner = tk.Frame(chart_card, bg=C["white"])
        chart_inner.pack(fill=X, padx=20, pady=20)

        self._chart_data = get_dental_chart(p["id"])

        tk.Label(chart_inner, text="Click teeth to select one or more, then set a condition for all of them at once.",
                font=("Segoe UI", 8), bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(0, 8))

        # standard layout: upper row (Upper Right | Upper Left), lower row (Lower Right | Lower Left)
        rows = [("Upper Right", "Upper Left"), ("Lower Right", "Lower Left")]
        for r1, r2 in rows:
            row_frame = tk.Frame(chart_inner, bg=C["white"])
            row_frame.pack(fill=X, pady=6)
            self._render_quadrant(row_frame, r1, side=LEFT)
            self._render_quadrant(row_frame, r2, side=LEFT)

        action_row = tk.Frame(chart_inner, bg=C["white"])
        action_row.pack(fill=X, pady=(10, 0))
        self.v_chart_selection_lbl = tk.StringVar()
        tk.Label(action_row, textvariable=self.v_chart_selection_lbl, font=("Segoe UI", 9, "bold"),
                bg=C["white"], fg=C["accent_dk"]).pack(side=LEFT)
        set_btn = tk.Label(action_row, text="✏ Set Condition for Selected", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=12, pady=7, cursor="hand2")
        set_btn.pack(side=RIGHT)
        set_btn.bind("<Button-1>", lambda e: self._open_batch_tooth_dialog())
        clear_btn = tk.Label(action_row, text="✕ Clear", font=("Segoe UI", 9, "bold"),
                             bg=C["white"], fg=C["hint"], padx=12, pady=7, cursor="hand2")
        clear_btn.pack(side=RIGHT, padx=(0, 8))
        clear_btn.bind("<Button-1>", lambda e: self._clear_chart_selection())
        self._update_chart_selection_label()

        legend = tk.Frame(chart_card, bg=C["section_bg"])
        legend.pack(fill=X)
        leg_inner = tk.Frame(legend, bg=C["section_bg"])
        leg_inner.pack(fill=X, padx=20, pady=8)
        for cond in ["Healthy", "Decayed", "Filled", "Missing", "Crowned"]:
            fg, bg_c = CONDITION_COLORS[cond]
            dot = tk.Label(leg_inner, text="●", font=("Segoe UI", 10), bg=C["section_bg"], fg=fg)
            dot.pack(side=LEFT, padx=(0, 3))
            tk.Label(leg_inner, text=cond, font=("Segoe UI", 8), bg=C["section_bg"],
                     fg=C["sub"]).pack(side=LEFT, padx=(0, 14))

        # ── Chart details — textual list of every tooth with a recorded condition ──
        details_card = self._card(self._chart_right, pady=(0, 12))
        tk.Label(details_card, text="Chart Details", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["sub"], padx=14, pady=10, anchor=W).pack(fill=X)
        noted_teeth = sorted(
            [(t, cond, notes) for t, (cond, notes) in self._chart_data.items() if cond != "Healthy"],
            key=lambda x: x[0])
        if not noted_teeth:
            tk.Label(details_card, text="All teeth recorded as Healthy — no issues noted.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=14, pady=14).pack(anchor=W)
        for i, (tooth, cond, notes) in enumerate(noted_teeth):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            fg_c, bg_c = CONDITION_COLORS.get(cond, (C["sub"], C["row_alt"]))
            r = tk.Frame(details_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=f"#{tooth}", font=("Segoe UI", 9, "bold"), bg=bg, fg=C["label"],
                     padx=14, pady=8, width=6, anchor=W).pack(side=LEFT)
            tk.Label(r, text=cond, font=("Segoe UI", 8, "bold"), bg=bg_c, fg=fg_c,
                     padx=8, pady=3, width=18, anchor=CENTER).pack(side=LEFT, padx=(0, 10), pady=6)
            tk.Label(r, text=notes or "—", font=("Segoe UI", 9), bg=bg, fg=C["sub"],
                     padx=4, pady=8, anchor=W).pack(side=LEFT, fill=X, expand=True)

        hist_card = self._card(self._chart_right, pady=(0, 0))
        tk.Label(hist_card, text="Recent Treatments", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["sub"], padx=14, pady=10, anchor=W).pack(fill=X)
        treatments = [t for t in (self._db.get("dental_treatments") or [])
                     if t.get("patient_id") == p["id"]]
        treatments = sorted(treatments, key=lambda t: t.get("treatment_date") or "", reverse=True)[:5]
        if not treatments:
            tk.Label(hist_card, text="No treatments recorded yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"],
                     padx=14, pady=14).pack()
        for i, t in enumerate(treatments):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            fg_s, bg_s = STATUS_META.get(t.get("status", "Planned"), (C["sub"], C["row_alt"]))
            r = tk.Frame(hist_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=str(t.get("treatment_date", ""))[:10], font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=14, pady=8, width=14, anchor=W).pack(side=LEFT)
            tk.Label(r, text=t.get("chief_complaint") or "—", font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=14, pady=8, width=30, anchor=W).pack(side=LEFT)
            tk.Label(r, text=t.get("status", "Planned"), font=("Segoe UI", 8, "bold"),
                     bg=bg_s, fg=fg_s, padx=10, pady=4).pack(side=LEFT, padx=10, pady=6)

    def _render_quadrant(self, parent, quadrant_name, side):
        teeth = FDI_QUADRANTS[quadrant_name]
        q = tk.Frame(parent, bg=C["white"])
        q.pack(side=side, padx=10)
        tk.Label(q, text=quadrant_name, font=("Segoe UI", 7, "bold"),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)
        teeth_row = tk.Frame(q, bg=C["white"])
        teeth_row.pack()
        for tooth in teeth:
            condition = self._chart_data.get(tooth, ("Healthy", None))[0]
            fg, bg_c = CONDITION_COLORS.get(condition, (C["sub"], C["row_alt"]))
            selected = tooth in self._selected_chart_teeth
            btn = tk.Label(teeth_row, text=tooth, font=("Segoe UI", 9, "bold"),
                          bg=bg_c, fg=fg, width=3, height=1, padx=4, pady=6,
                          highlightbackground=(C["accent"] if selected else C["border"]),
                          highlightthickness=(3 if selected else 1),
                          cursor="hand2")
            btn.pack(side=LEFT, padx=2)
            btn.bind("<Button-1>", lambda e, t=tooth: self._toggle_chart_tooth(t))

    def _toggle_chart_tooth(self, tooth):
        if tooth in self._selected_chart_teeth:
            self._selected_chart_teeth.remove(tooth)
        else:
            self._selected_chart_teeth.add(tooth)
        self._render_chart_right()

    def _clear_chart_selection(self):
        self._selected_chart_teeth = set()
        self._render_chart_right()

    def _update_chart_selection_label(self):
        n = len(self._selected_chart_teeth)
        if n == 0:
            self.v_chart_selection_lbl.set("No teeth selected")
        else:
            teeth_str = ", ".join(sorted(self._selected_chart_teeth))
            self.v_chart_selection_lbl.set(f"Selected ({n}): {teeth_str}")

    def _open_batch_tooth_dialog(self):
        if not self._chart_patient or not self._selected_chart_teeth:
            messagebox.showwarning("No Teeth Selected",
                                   "Click one or more teeth on the chart first.", parent=self)
            return
        teeth = sorted(self._selected_chart_teeth)
        # Pre-fill from the first selected tooth's current condition/notes —
        # a sensible starting point whether it's one tooth or several.
        current = self._chart_data.get(teeth[0], ("Healthy", None))
        BatchToothConditionDialog(self, self._chart_patient["id"], teeth, current,
                                  on_saved=self._after_batch_save)

    def _after_batch_save(self):
        self._selected_chart_teeth = set()
        self._render_chart_right()

    def _print_chart(self):
        if not HAS_REPORTLAB:
            messagebox.showwarning("Missing Library",
                                   "Install reportlab to enable PDF exports:\n\npip install reportlab",
                                   parent=self)
            return
        p = self._chart_patient
        chart_data = get_dental_chart(p["id"])

        receipts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        os.makedirs(receipts_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(c for c in p.get("full_name", "patient") if c.isalnum() or c in " _-").strip()
        path = os.path.join(receipts_dir, f"dental_chart_{safe_name}_{ts}.pdf")

        pdf = rl_canvas.Canvas(path, pagesize=A4)
        width, height = A4
        y = height - 20 * mm

        org = self._get_org()
        org_name = org.get("name", "Kodata ltd")
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawCentredString(width / 2, y, org_name)
        y -= 8 * mm
        pdf.setFont("Helvetica-Bold", 13)
        pdf.drawCentredString(width / 2, y, "DENTAL CHART")
        y -= 10 * mm

        pdf.setStrokeColorRGB(0, 0.78, 0.59)
        pdf.line(20 * mm, y, width - 20 * mm, y)
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(20 * mm, y, f"Patient: {p.get('full_name', '—')}")
        y -= 6 * mm
        pdf.setFont("Helvetica", 9)
        pdf.drawString(20 * mm, y, f"Age: {p.get('age', '—')}   Gender: {p.get('gender', '—')}   "
                                   f"Phone: {p.get('phone', '—')}")
        y -= 6 * mm
        pdf.drawString(20 * mm, y, f"Date Printed: {date.today().isoformat()}")
        y -= 12 * mm

        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(20 * mm, y, "Tooth Chart (FDI Notation)")
        y -= 8 * mm

        rows = [("Upper Right", "Upper Left"), ("Lower Right", "Lower Left")]
        col_w = 9 * mm
        for r1, r2 in rows:
            x = 20 * mm
            for quadrant in (r1, r2):
                pdf.setFont("Helvetica", 6)
                pdf.drawString(x, y, quadrant)
                for tooth in FDI_QUADRANTS[quadrant]:
                    condition = chart_data.get(tooth, ("Healthy", None))[0]
                    pdf.setFont("Helvetica-Bold", 8)
                    pdf.rect(x, y - 8 * mm, col_w - 1 * mm, 6 * mm, stroke=1, fill=0)
                    pdf.drawCentredString(x + (col_w - 1 * mm) / 2, y - 6 * mm, tooth)
                    pdf.setFont("Helvetica", 5)
                    short = condition[:8]
                    pdf.drawCentredString(x + (col_w - 1 * mm) / 2, y - 11.5 * mm, short)
                    x += col_w
                x += 6 * mm
            y -= 16 * mm

        y -= 8 * mm
        pdf.setStrokeColorRGB(0.8, 0.8, 0.8)
        pdf.line(20 * mm, y, width - 20 * mm, y)
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(20 * mm, y, "Chart Details")
        y -= 7 * mm
        noted_teeth = sorted(
            [(t, cond, notes) for t, (cond, notes) in chart_data.items() if cond != "Healthy"],
            key=lambda x: x[0])
        if not noted_teeth:
            pdf.setFont("Helvetica-Oblique", 9)
            pdf.drawString(20 * mm, y, "All teeth recorded as Healthy.")
            y -= 6 * mm
        else:
            pdf.setFont("Helvetica-Bold", 8)
            pdf.drawString(20 * mm, y, "TOOTH")
            pdf.drawString(35 * mm, y, "CONDITION")
            pdf.drawString(70 * mm, y, "NOTES")
            y -= 5 * mm
            pdf.line(20 * mm, y, width - 20 * mm, y)
            y -= 5 * mm
            pdf.setFont("Helvetica", 8)
            for tooth, cond, notes in noted_teeth:
                if y < 20 * mm:
                    pdf.showPage()
                    y = height - 20 * mm
                pdf.drawString(20 * mm, y, f"#{tooth}")
                pdf.drawString(35 * mm, y, cond)
                pdf.drawString(70 * mm, y, (notes or "—")[:60])
                y -= 6 * mm

        pdf.save()
        messagebox.showinfo("Chart Saved", f"Dental chart saved to:\n{path}", parent=self)
        if platform.system() == "Windows":
            os.startfile(path)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 2 — TREATMENTS
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_treatments(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_tr_search = tk.StringVar()
        tk.Label(row, text="Search", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        entry = tk.Entry(row, textvariable=self.v_tr_search, font=("Segoe UI", 9), width=22)
        entry.pack(side=LEFT, padx=(0, 14))
        entry.bind("<KeyRelease>", lambda e: self._refresh_treatments())

        add_btn = tk.Label(row, text="＋  New Treatment", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: self._open_new_treatment_dialog())

        self._tr_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_treatments()

    def _treatment_items(self, treatment_id):
        return [i for i in (self._db.get("dental_treatment_items") or [])
               if i.get("treatment_id") == treatment_id]

    def _refresh_treatments(self):
        for w in self._tr_table_card.winfo_children():
            w.destroy()
        treatments = self._db.get("dental_treatments") or []
        q = self.v_tr_search.get().strip().lower()
        if q:
            treatments = [t for t in treatments
                         if q in (self._patient_by_id(t.get("patient_id")) or {}).get("full_name", "").lower()]
        treatments = sorted(treatments, key=lambda t: t.get("treatment_date") or "", reverse=True)

        self._table_header(self._tr_table_card, [
            ("DATE", 12, W), ("PATIENT", 24, W), ("DENTIST", 18, W),
            ("PROCEDURES", 12, CENTER), ("COST", 16, E), ("STATUS", 14, CENTER), ("", 10, CENTER),
        ])
        if not treatments:
            tk.Label(self._tr_table_card, text="No treatments recorded yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        staff_by_id = {s["id"]: s for s in (self._db.get("staff") or [])}
        for i, t in enumerate(treatments):
            patient = self._patient_by_id(t.get("patient_id")) or {}
            dentist = staff_by_id.get(t.get("staff_id"), {})
            items = self._treatment_items(t["id"])
            cost = sum(it.get("price", 0) for it in items)
            status = t.get("status", "Planned")
            fg_s, bg_s = STATUS_META.get(status, (C["sub"], C["row_alt"]))

            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._tr_table_card, bg=bg, cursor="hand2")
            r.pack(fill=X)
            cells = [
                tk.Label(r, text=str(t.get("treatment_date", ""))[:10], font=("Segoe UI", 9),
                        bg=bg, fg=C["label"], padx=10, pady=9, width=12, anchor=W),
                tk.Label(r, text=patient.get("full_name", "—"), font=("Segoe UI", 9),
                        bg=bg, fg=C["label"], padx=10, pady=9, width=24, anchor=W),
                tk.Label(r, text=dentist.get("username", "—"), font=("Segoe UI", 9),
                        bg=bg, fg=C["sub"], padx=10, pady=9, width=18, anchor=W),
                tk.Label(r, text=str(len(items)), font=("Segoe UI", 9),
                        bg=bg, fg=C["sub"], padx=10, pady=9, width=12, anchor=CENTER),
                tk.Label(r, text=_fmt(cost), font=("Segoe UI", 9, "bold"),
                        bg=bg, fg=C["label"], padx=10, pady=9, width=16, anchor=E),
            ]
            for c in cells:
                c.pack(side=LEFT)
            status_lbl = tk.Label(r, text=status, font=("Segoe UI", 8, "bold"),
                                  bg=bg_s, fg=fg_s, padx=8, pady=4)
            status_lbl.pack(side=LEFT, padx=14, pady=6)
            open_lbl = tk.Label(r, text="Open ›", font=("Segoe UI", 8, "bold"),
                                bg=bg, fg=C["blue"], padx=10, pady=9, width=10, anchor=CENTER, cursor="hand2")
            open_lbl.pack(side=LEFT)
            for w in (r, *cells, open_lbl):
                w.bind("<Button-1>", lambda e, t=t: self._open_treatment_detail(t))

    def _open_new_treatment_dialog(self):
        NewTreatmentDialog(self, on_saved=self._refresh_treatments)

    def _open_treatment_detail(self, treatment):
        TreatmentDetailDialog(self, treatment, on_saved=self._refresh_treatments)

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 3 — BILLING
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_billing(self):
        self._bill_summary = tk.Label(self.content, text="", font=("Segoe UI", 9, "bold"),
                                      bg=C["bg"], fg=C["sub"])
        self._bill_summary.pack(anchor=W, pady=(0, 8))
        self._bill_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_billing()

    def _enriched_treatments(self):
        treatments = self._db.get("dental_treatments") or []
        payments = self._db.get("dental_payments") or []
        out = []
        for t in treatments:
            items = self._treatment_items(t["id"])
            cost = sum(it.get("price", 0) for it in items)
            paid = sum(p.get("amount", 0) for p in payments if p.get("treatment_id") == t["id"])
            balance = max(0, cost - paid)
            status = "Paid" if balance <= 0 and cost > 0 else ("Partial" if paid > 0 else "Unpaid")
            row = dict(t)
            row["_cost"] = cost
            row["_paid"] = paid
            row["_balance"] = balance
            row["_pay_status"] = status
            out.append(row)
        return out

    def _refresh_billing(self):
        for w in self._bill_table_card.winfo_children():
            w.destroy()
        rows = self._enriched_treatments()
        rows = sorted(rows, key=lambda t: t.get("treatment_date") or "", reverse=True)

        self._table_header(self._bill_table_card, [
            ("DATE", 12, W), ("PATIENT", 24, W), ("COST", 14, E),
            ("PAID", 14, E), ("BALANCE", 14, E), ("STATUS", 12, CENTER), ("", 16, CENTER),
        ])
        if not rows:
            tk.Label(self._bill_table_card, text="No treatments to bill yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        pay_meta = {"Paid": (C["accent"], C["accent_lt"]), "Partial": (C["gold"], C["gold_lt"]),
                   "Unpaid": (C["red"], C["red_lt"])}
        total_cost = total_paid = total_balance = 0
        for i, t in enumerate(rows):
            patient = self._patient_by_id(t.get("patient_id")) or {}
            total_cost += t["_cost"]; total_paid += t["_paid"]; total_balance += t["_balance"]
            fg_s, bg_s = pay_meta.get(t["_pay_status"], (C["sub"], C["row_alt"]))
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._bill_table_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=str(t.get("treatment_date", ""))[:10], font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=12, anchor=W).pack(side=LEFT)
            tk.Label(r, text=patient.get("full_name", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=24, anchor=W).pack(side=LEFT)
            tk.Label(r, text=_fmt(t["_cost"]), font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=9, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(t["_paid"]), font=("Segoe UI", 9), bg=bg, fg=C["accent_dk"],
                     padx=10, pady=9, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(t["_balance"]), font=("Segoe UI", 9, "bold"), bg=bg,
                     fg=(C["red"] if t["_balance"] > 0 else C["accent_dk"]),
                     padx=10, pady=9, width=14, anchor=E).pack(side=LEFT)
            tk.Label(r, text=t["_pay_status"], font=("Segoe UI", 8, "bold"),
                     bg=bg_s, fg=fg_s, padx=8, pady=4).pack(side=LEFT, padx=10, pady=6)

            actions = tk.Frame(r, bg=bg)
            actions.pack(side=LEFT, padx=6)
            if t["_balance"] > 0:
                pay_lbl = tk.Label(actions, text="💳 Pay", font=("Segoe UI", 8, "bold"),
                                  bg=bg, fg=C["blue"], cursor="hand2", padx=6)
                pay_lbl.pack(side=LEFT)
                pay_lbl.bind("<Button-1>", lambda e, t=t: self._open_payment_dialog(t))
            receipt_lbl = tk.Label(actions, text="🖨 Receipt", font=("Segoe UI", 8, "bold"),
                                   bg=bg, fg=C["sub"], cursor="hand2", padx=6)
            receipt_lbl.pack(side=LEFT)
            receipt_lbl.bind("<Button-1>", lambda e, t=t: self._print_receipt(t))

        self._bill_summary.config(
            text=f"{len(rows)} treatment(s)  ·  Cost {_fmt(total_cost)}  ·  "
                 f"Paid {_fmt(total_paid)}  ·  Outstanding {_fmt(total_balance)}")

    def _open_payment_dialog(self, treatment):
        DentalPaymentDialog(self, treatment, on_saved=self._refresh_billing)

    def _print_receipt(self, treatment):
        if not HAS_REPORTLAB:
            messagebox.showwarning("Missing Library",
                                   "Install reportlab to enable PDF receipts:\n\npip install reportlab",
                                   parent=self)
            return
        patient = self._patient_by_id(treatment.get("patient_id")) or {}
        items = self._treatment_items(treatment["id"])
        proc_by_id = {p["id"]: p for p in (self._db.get("dental_procedures") or [])}

        receipts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        os.makedirs(receipts_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(receipts_dir, f"dental_receipt_{treatment['id']:04d}_{ts}.pdf")

        org = self._get_org()

        pdf = rl_canvas.Canvas(path, pagesize=A5)
        width, height = 148 * mm, 210 * mm
        y = height - 15 * mm

        logo_path = org.get("logo")
        if logo_path and os.path.exists(str(logo_path)):
            logo_size = 16 * mm
            try:
                pdf.drawImage(ImageReader(str(logo_path)), width / 2 - logo_size / 2, y - logo_size,
                             width=logo_size, height=logo_size, preserveAspectRatio=True, mask="auto")
                y -= logo_size + 3 * mm
            except Exception:
                pass

        org_name = org.get("name", "Kodata ltd")
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawCentredString(width / 2, y, org_name)
        y -= 6 * mm
        if org.get("address"):
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString(width / 2, y, org["address"])
            y -= 4 * mm
        contact = " · ".join(filter(None, [org.get("phone"), org.get("email")]))
        if contact:
            pdf.setFont("Helvetica", 8)
            pdf.drawCentredString(width / 2, y, contact)
            y -= 6 * mm

        pdf.setStrokeColorRGB(0, 0.78, 0.59)
        pdf.line(10 * mm, y, width - 10 * mm, y)
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(10 * mm, y, "DENTAL TREATMENT RECEIPT")
        y -= 7 * mm
        pdf.setFont("Helvetica", 9)
        pdf.drawString(10 * mm, y, f"Patient: {patient.get('full_name', '—')}")
        y -= 5 * mm
        pdf.drawString(10 * mm, y, f"Date: {str(treatment.get('treatment_date', ''))[:10]}")
        y -= 5 * mm
        pdf.drawString(10 * mm, y, f"Treatment #: {treatment['id']:04d}")
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(10 * mm, y, "PROCEDURE")
        pdf.drawString(85 * mm, y, "TOOTH")
        pdf.drawRightString(width - 10 * mm, y, "AMOUNT")
        y -= 4 * mm
        pdf.line(10 * mm, y, width - 10 * mm, y)
        y -= 5 * mm

        pdf.setFont("Helvetica", 8)
        total = 0
        for it in items:
            proc = proc_by_id.get(it.get("procedure_id"), {})
            total += it.get("price", 0)
            name = proc.get("name", "Procedure")
            if len(name) > 32:
                name = name[:30] + "…"
            pdf.drawString(10 * mm, y, name)
            pdf.drawString(85 * mm, y, it.get("tooth_numbers") or "—")
            pdf.drawRightString(width - 10 * mm, y, _fmt(it.get("price", 0)))
            y -= 5 * mm

        y -= 2 * mm
        pdf.line(10 * mm, y, width - 10 * mm, y)
        y -= 6 * mm

        payments = [p for p in (self._db.get("dental_payments") or [])
                   if p.get("treatment_id") == treatment["id"]]
        paid = sum(p.get("amount", 0) for p in payments)
        balance = max(0, total - paid)

        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(10 * mm, y, "Total")
        pdf.drawRightString(width - 10 * mm, y, _fmt(total))
        y -= 5 * mm
        pdf.setFont("Helvetica", 9)
        pdf.drawString(10 * mm, y, "Paid")
        pdf.drawRightString(width - 10 * mm, y, _fmt(paid))
        y -= 5 * mm
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(10 * mm, y, "Balance")
        pdf.drawRightString(width - 10 * mm, y, _fmt(balance))
        y -= 10 * mm

        pdf.setFont("Helvetica-Oblique", 7)
        pdf.drawCentredString(width / 2, y, "Thank you for your visit.")

        pdf.save()
        messagebox.showinfo("Receipt Saved", f"Receipt saved to:\n{path}", parent=self)
        if platform.system() == "Windows":
            os.startfile(path)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 3 — APPOINTMENTS
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_appointments(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_appt_from = tk.StringVar(value=_today())
        from datetime import timedelta
        self.v_appt_to = tk.StringVar(value=(date.today() + timedelta(days=14)).isoformat())

        tk.Label(row, text="From", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_appt_from, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tk.Label(row, text="To", font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(side=LEFT, padx=(0, 6))
        tk.Entry(row, textvariable=self.v_appt_to, width=12, font=("Segoe UI", 9)).pack(side=LEFT, padx=(0, 14))
        tb.Button(row, text="🔄 Filter", bootstyle="secondary",
                 command=self._refresh_appointments).pack(side=LEFT)

        add_btn = tk.Label(row, text="＋  New Appointment", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: NewAppointmentDialog(self, on_saved=self._refresh_appointments))

        self._appt_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_appointments()

    def _refresh_appointments(self):
        for w in self._appt_table_card.winfo_children():
            w.destroy()
        appts = self._db.get("dental_appointments") or []
        start, end = self.v_appt_from.get().strip(), self.v_appt_to.get().strip()
        appts = [a for a in appts if start <= str(a.get("appointment_at", ""))[:10] <= end]
        appts = sorted(appts, key=lambda a: a.get("appointment_at") or "")

        self._table_header(self._appt_table_card, [
            ("DATE / TIME", 16, W), ("PATIENT", 22, W), ("DENTIST", 16, W),
            ("DURATION", 10, CENTER), ("REASON", 20, W), ("STATUS", 12, CENTER),
        ])
        if not appts:
            tk.Label(self._appt_table_card, text="No appointments in this range.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        staff_by_id = {s["id"]: s for s in (self._db.get("staff") or [])}
        for i, a in enumerate(appts):
            patient = self._patient_by_id(a.get("patient_id")) or {}
            dentist = staff_by_id.get(a.get("staff_id"), {})
            status = a.get("status", "Scheduled")
            fg_s, bg_s = APPT_STATUS_META.get(status, (C["sub"], C["row_alt"]))
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._appt_table_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=str(a.get("appointment_at", ""))[:16], font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=16, anchor=W).pack(side=LEFT)
            tk.Label(r, text=patient.get("full_name", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=22, anchor=W).pack(side=LEFT)
            tk.Label(r, text=dentist.get("username", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=16, anchor=W).pack(side=LEFT)
            tk.Label(r, text=f"{a.get('duration_mins', 30)} min", font=("Segoe UI", 8),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=10, anchor=CENTER).pack(side=LEFT)
            tk.Label(r, text=a.get("reason") or "—", font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=20, anchor=W).pack(side=LEFT)

            status_var = tk.StringVar(value=status)
            combo = tb.Combobox(r, textvariable=status_var, values=APPOINTMENT_STATUSES,
                               state="readonly", font=("Segoe UI", 8), width=11)
            combo.pack(side=LEFT, padx=10, pady=6)
            combo.bind("<<ComboboxSelected>>",
                      lambda e, aid=a["id"], v=status_var: self._update_appointment_status(aid, v.get()))

    def _update_appointment_status(self, appt_id, status):
        self._db.put("dental_appointments", appt_id, {"status": status})
        self._refresh_appointments()

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 4 — PRESCRIPTIONS
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_prescriptions(self):
        filt = self._card(self.content)
        row = tk.Frame(filt, bg=C["white"])
        row.pack(fill=X, padx=20, pady=16)

        self.v_rx_search = tk.StringVar()
        entry = tk.Entry(row, textvariable=self.v_rx_search, font=("Segoe UI", 9), width=24)
        entry.pack(side=LEFT, padx=(0, 14))
        entry.bind("<KeyRelease>", lambda e: self._refresh_prescriptions())
        tk.Label(row, text="🔍 Search by patient", font=("Segoe UI", 8),
                bg=C["white"], fg=C["hint"]).pack(side=LEFT)

        add_btn = tk.Label(row, text="＋  New Prescription", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: NewPrescriptionDialog(self, on_saved=self._refresh_prescriptions))

        self._rx_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_prescriptions()

    def _refresh_prescriptions(self):
        for w in self._rx_table_card.winfo_children():
            w.destroy()
        rx_list = self._db.get("dental_prescriptions") or []
        q = self.v_rx_search.get().strip().lower()
        if q:
            rx_list = [r for r in rx_list
                      if q in (self._patient_by_id(r.get("patient_id")) or {}).get("full_name", "").lower()]
        rx_list = sorted(rx_list, key=lambda r: r.get("prescribed_at") or "", reverse=True)

        self._table_header(self._rx_table_card, [
            ("DATE", 14, W), ("PATIENT", 24, W), ("DENTIST", 16, W),
            ("DRUGS", 10, CENTER), ("", 14, CENTER),
        ])
        if not rx_list:
            tk.Label(self._rx_table_card, text="No prescriptions written yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        staff_by_id = {s["id"]: s for s in (self._db.get("staff") or [])}
        all_items = self._db.get("dental_prescription_items") or []
        for i, rx in enumerate(rx_list):
            patient = self._patient_by_id(rx.get("patient_id")) or {}
            dentist = staff_by_id.get(rx.get("staff_id"), {})
            item_count = len([it for it in all_items if it.get("prescription_id") == rx["id"]])
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._rx_table_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=str(rx.get("prescribed_at", ""))[:10], font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=14, anchor=W).pack(side=LEFT)
            tk.Label(r, text=patient.get("full_name", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=24, anchor=W).pack(side=LEFT)
            tk.Label(r, text=dentist.get("username", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=16, anchor=W).pack(side=LEFT)
            tk.Label(r, text=str(item_count), font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=10, anchor=CENTER).pack(side=LEFT)
            print_lbl = tk.Label(r, text="🖨 Print", font=("Segoe UI", 8, "bold"),
                                 bg=bg, fg=C["blue"], cursor="hand2", padx=10, pady=9, width=14, anchor=CENTER)
            print_lbl.pack(side=LEFT)
            print_lbl.bind("<Button-1>", lambda e, rx=rx: self._print_prescription(rx))

    def _print_prescription(self, prescription):
        if not HAS_REPORTLAB:
            messagebox.showwarning("Missing Library",
                                   "Install reportlab to enable PDF prescriptions:\n\npip install reportlab",
                                   parent=self)
            return
        patient = self._patient_by_id(prescription.get("patient_id")) or {}
        staff_by_id = {s["id"]: s for s in (self._db.get("staff") or [])}
        dentist = staff_by_id.get(prescription.get("staff_id"), {})
        items = [it for it in (self._db.get("dental_prescription_items") or [])
                if it.get("prescription_id") == prescription["id"]]

        receipts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        os.makedirs(receipts_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(receipts_dir, f"prescription_{prescription['id']:04d}_{ts}.pdf")

        org = self._get_org()

        pdf = rl_canvas.Canvas(path, pagesize=A5)
        width, height = 148 * mm, 210 * mm
        y = height - 15 * mm

        org_name = org.get("name", "Kodata ltd")
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawCentredString(width / 2, y, org_name)
        y -= 6 * mm
        pdf.setFont("Helvetica", 8)
        contact = " · ".join(filter(None, [org.get("phone"), org.get("email")]))
        if contact:
            pdf.drawCentredString(width / 2, y, contact)
            y -= 6 * mm

        pdf.setStrokeColorRGB(0, 0.78, 0.59)
        pdf.line(10 * mm, y, width - 10 * mm, y)
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(10 * mm, y, "DENTAL PRESCRIPTION (Rx)")
        y -= 7 * mm
        pdf.setFont("Helvetica", 9)
        pdf.drawString(10 * mm, y, f"Patient: {patient.get('full_name', '—')}")
        y -= 5 * mm
        pdf.drawString(10 * mm, y, f"Date: {str(prescription.get('prescribed_at', ''))[:10]}")
        y -= 5 * mm
        pdf.drawString(10 * mm, y, f"Prescribed by: {dentist.get('username', '—')}")
        y -= 8 * mm

        pdf.setFont("Helvetica-Bold", 8)
        pdf.drawString(10 * mm, y, "Rx")
        y -= 6 * mm
        pdf.setFont("Helvetica", 9)
        for idx, it in enumerate(items, 1):
            pdf.setFont("Helvetica-Bold", 9)
            pdf.drawString(12 * mm, y, f"{idx}. {it.get('drug_name', '—')}")
            y -= 5 * mm
            pdf.setFont("Helvetica", 8)
            details = "  ".join(filter(None, [it.get("dosage"), it.get("frequency"), it.get("duration")]))
            if details:
                pdf.drawString(16 * mm, y, details)
                y -= 5 * mm
            if it.get("instructions"):
                pdf.drawString(16 * mm, y, it["instructions"])
                y -= 5 * mm
            y -= 2 * mm

        if prescription.get("notes"):
            y -= 3 * mm
            pdf.setFont("Helvetica-Oblique", 8)
            pdf.drawString(10 * mm, y, f"Notes: {prescription['notes']}")

        pdf.save()
        messagebox.showinfo("Prescription Saved", f"Saved to:\n{path}", parent=self)
        if platform.system() == "Windows":
            os.startfile(path)
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB — DRUG INVENTORY
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_drug_inventory(self):
        row = tk.Frame(self.content, bg=C["bg"])
        row.pack(fill=X, pady=(0, 12))
        add_btn = tk.Label(row, text="＋  Add Drug", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: AddDrugDialog(self, on_saved=self._refresh_drug_inventory))

        self._drug_low_stock_banner = tk.Label(self.content, text="", font=("Segoe UI", 9, "bold"),
                                               bg=C["bg"], fg=C["red"])
        self._drug_low_stock_banner.pack(anchor=W, pady=(0, 8))

        self._drug_inv_card = self._card(self.content, pady=(0, 0))
        self._refresh_drug_inventory()

    def _refresh_drug_inventory(self):
        for w in self._drug_inv_card.winfo_children():
            w.destroy()
        drugs = sorted(self._db.get("dental_drugs") or [], key=lambda d: d["name"])

        self._table_header(self._drug_inv_card, [
            ("DRUG", 26, W), ("CATEGORY", 18, W), ("STOCK", 12, E),
            ("UNIT", 10, W), ("REORDER AT", 12, E), ("UNIT COST", 14, E), ("", 12, CENTER),
        ])
        if not drugs:
            tk.Label(self._drug_inv_card, text="No drugs in the catalog yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        low_stock_names = []
        for i, d in enumerate(drugs):
            low = d.get("quantity_in_stock", 0) <= d.get("reorder_level", 0)
            if low:
                low_stock_names.append(d["name"])
            bg = C["red_lt"] if low else (C["white"] if i % 2 == 0 else C["row_alt"])
            r = tk.Frame(self._drug_inv_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=d["name"], font=("Segoe UI", 9, "bold" if low else "normal"),
                     bg=bg, fg=(C["red"] if low else C["label"]),
                     padx=10, pady=8, width=26, anchor=W).pack(side=LEFT)
            tk.Label(r, text=d.get("category") or "—", font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=18, anchor=W).pack(side=LEFT)
            tk.Label(r, text=f"{d.get('quantity_in_stock', 0):g}", font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=(C["red"] if low else C["label"]),
                     padx=10, pady=8, width=12, anchor=E).pack(side=LEFT)
            tk.Label(r, text=d.get("unit") or "—", font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=10, anchor=W).pack(side=LEFT)
            tk.Label(r, text=f"{d.get('reorder_level', 0):g}", font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=12, anchor=E).pack(side=LEFT)
            tk.Label(r, text=_fmt(d.get("unit_cost", 0)), font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=14, anchor=E).pack(side=LEFT)
            restock_lbl = tk.Label(r, text="↻ Restock", font=("Segoe UI", 8, "bold"),
                                   bg=bg, fg=C["blue"], cursor="hand2", padx=10, pady=8, width=12, anchor=CENTER)
            restock_lbl.pack(side=LEFT)
            restock_lbl.bind("<Button-1>", lambda e, d=d: RestockDrugDialog(self, d, on_saved=self._refresh_drug_inventory))

        if low_stock_names:
            self._drug_low_stock_banner.config(
                text=f"⚠ {len(low_stock_names)} drug(s) at or below reorder level: {', '.join(low_stock_names[:5])}"
                     + (f" and {len(low_stock_names) - 5} more" if len(low_stock_names) > 5 else ""))
        else:
            self._drug_low_stock_banner.config(text="")

    # ═════════════════════════════════════════════════════════════════════════
    #  TAB 5 — RECALLS
    # ═════════════════════════════════════════════════════════════════════════
    def _tab_recalls(self):
        row = tk.Frame(self.content, bg=C["bg"])
        row.pack(fill=X, pady=(0, 12))
        add_btn = tk.Label(row, text="＋  New Recall", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=14, pady=8, cursor="hand2")
        add_btn.pack(side=RIGHT)
        add_btn.bind("<Button-1>", lambda e: NewRecallDialog(self, on_saved=self._refresh_recalls))

        self._recall_summary = tk.Label(self.content, text="", font=("Segoe UI", 9, "bold"),
                                        bg=C["bg"], fg=C["red"])
        self._recall_summary.pack(anchor=W, pady=(0, 8))

        self._recall_table_card = self._card(self.content, pady=(0, 0))
        self._refresh_recalls()

    def _refresh_recalls(self):
        for w in self._recall_table_card.winfo_children():
            w.destroy()
        recalls = self._db.get("dental_recalls") or []
        recalls = sorted(recalls, key=lambda r: r.get("due_date") or "")

        self._table_header(self._recall_table_card, [
            ("DUE DATE", 12, W), ("PATIENT", 24, W), ("REASON", 26, W), ("STATUS", 14, CENTER),
        ])
        if not recalls:
            tk.Label(self._recall_table_card, text="No recalls scheduled yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=20).pack()

        today_str = _today()
        overdue_count = 0
        for i, rc in enumerate(recalls):
            patient = self._patient_by_id(rc.get("patient_id")) or {}
            status = rc.get("status", "Pending")
            overdue = status == "Pending" and rc.get("due_date", "") < today_str
            if overdue:
                overdue_count += 1
            fg_s, bg_s = RECALL_STATUS_META.get(status, (C["sub"], C["row_alt"]))
            bg = C["red_lt"] if overdue else (C["white"] if i % 2 == 0 else C["row_alt"])
            r = tk.Frame(self._recall_table_card, bg=bg)
            r.pack(fill=X)
            due_text = rc.get("due_date", "") + (" (overdue)" if overdue else "")
            tk.Label(r, text=due_text, font=("Segoe UI", 9, "bold" if overdue else "normal"),
                     bg=bg, fg=(C["red"] if overdue else C["label"]),
                     padx=10, pady=9, width=18, anchor=W).pack(side=LEFT)
            tk.Label(r, text=patient.get("full_name", "—"), font=("Segoe UI", 9),
                     bg=bg, fg=C["label"], padx=10, pady=9, width=24, anchor=W).pack(side=LEFT)
            tk.Label(r, text=rc.get("reason") or "—", font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], padx=10, pady=9, width=26, anchor=W).pack(side=LEFT)

            status_var = tk.StringVar(value=status)
            combo = tb.Combobox(r, textvariable=status_var, values=RECALL_STATUSES,
                               state="readonly", font=("Segoe UI", 8), width=11)
            combo.pack(side=LEFT, padx=10, pady=6)
            combo.bind("<<ComboboxSelected>>",
                      lambda e, rid=rc["id"], v=status_var: self._update_recall_status(rid, v.get()))

        self._recall_summary.config(
            text=f"⚠ {overdue_count} overdue recall(s)" if overdue_count else "No overdue recalls")

    def _update_recall_status(self, recall_id, status):
        self._db.put("dental_recalls", recall_id, {"status": status})
        self._refresh_recalls()


# ═════════════════════════════════════════════════════════════════════════════
#  TOOTH CONDITION DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class BatchToothConditionDialog(tk.Toplevel):
    """Applies one condition + one set of notes to every tooth in `teeth`
    (a list of FDI codes) — a single tooth is just a list of length 1, so
    this covers both the single- and multi-tooth case with one dialog."""

    def __init__(self, parent, patient_id, teeth, current, on_saved):
        super().__init__(parent)
        self._patient_id = patient_id
        self._teeth = teeth
        self._on_saved = on_saved

        title = f"Tooth {teeth[0]}" if len(teeth) == 1 else f"{len(teeth)} Teeth Selected"
        self.title(title)
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 380, 420
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 320), min(dlg_h, 360))

        self._build(current)

    def _build(self, current):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        teeth_str = ", ".join(f"#{t}" for t in self._teeth)
        header = (f"🦷  Tooth {self._teeth[0]}" if len(self._teeth) == 1
                 else f"🦷  {len(self._teeth)} Teeth: {teeth_str}")
        tk.Label(pad, text=header, font=("Georgia", 13 if len(self._teeth) > 1 else 14, "bold"),
                 bg=C["white"], fg=C["label"], wraplength=320, justify=LEFT).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Condition", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_condition = tk.StringVar(value=current[0])
        tb.Combobox(pad, textvariable=self.v_condition, values=TOOTH_CONDITIONS,
                   state="readonly", font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Notes", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.txt_notes = _text_area(pad, height=6, value=(current[1] or "") if len(self._teeth) == 1 else "")
        self.txt_notes.pack(fill=BOTH, expand=True, pady=(4, 16))

        save_text = "Save" if len(self._teeth) == 1 else f"Apply to {len(self._teeth)} Teeth"
        save_btn = tk.Label(pad, text=save_text, font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        notes = self.txt_notes.get("1.0", "end-1c").strip()
        condition = self.v_condition.get()
        for tooth in self._teeth:
            set_tooth_condition(self._patient_id, tooth, condition, notes or None)
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  NEW TREATMENT DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class NewTreatmentDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._on_saved = on_saved
        self._selected_patient = None

        self.title("New Dental Treatment")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 460, 580
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="📋  New Dental Treatment", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Patient *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_patient_search = tk.StringVar()
        entry = tk.Entry(pad, textvariable=self.v_patient_search, font=("Segoe UI", 10))
        entry.pack(fill=X, pady=(4, 4))
        entry.bind("<KeyRelease>", lambda e: self._render_patient_matches())

        self._matches_frame = tk.Frame(pad, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self._matches_frame.pack(fill=X, pady=(0, 4))

        self.v_selected_patient_lbl = tk.StringVar(value="No patient selected")
        tk.Label(pad, textvariable=self.v_selected_patient_lbl, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["accent_dk"]).pack(anchor=W, pady=(0, 12))

        tk.Label(pad, text="Dentist", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        dentists = self._parent_screen._dentists()
        self._dentist_map = {d["username"]: d["id"] for d in dentists}
        current_user = (auth.user or {}).get("username", "")
        default_dentist = current_user if current_user in self._dentist_map else (
            next(iter(self._dentist_map), ""))
        self.v_dentist = tk.StringVar(value=default_dentist)
        tb.Combobox(pad, textvariable=self.v_dentist, values=list(self._dentist_map.keys()),
                   state="readonly", font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Chief Complaint", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.txt_complaint = _text_area(pad, height=4)
        self.txt_complaint.pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Create Treatment", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _render_patient_matches(self):
        for w in self._matches_frame.winfo_children():
            w.destroy()
        q = self.v_patient_search.get().strip().lower()
        if not q:
            return
        matches = [p for p in self._parent_screen._patients()
                  if q in (p.get("full_name") or "").lower() or q in (p.get("phone") or "")][:8]
        for p in matches:
            row = tk.Label(self._matches_frame, text=f"{p.get('full_name')}  ·  {p.get('phone', '')}",
                          font=("Segoe UI", 9), bg=C["white"], fg=C["label"],
                          anchor=W, padx=10, pady=6, cursor="hand2")
            row.pack(fill=X)
            row.bind("<Button-1>", lambda e, p=p: self._select_patient(p))

    def _select_patient(self, patient):
        self._selected_patient = patient
        self.v_selected_patient_lbl.set(f"✓ Selected: {patient.get('full_name')}")
        for w in self._matches_frame.winfo_children():
            w.destroy()
        self.v_patient_search.set("")

    def _do_save(self):
        if not self._selected_patient:
            self.v_err.set("⚠  Select a patient first.")
            return
        staff_id = self._dentist_map.get(self.v_dentist.get())
        db = self._parent_screen._db
        db.post("dental_treatments", {
            "patient_id": self._selected_patient["id"],
            "staff_id": staff_id,
            "status": "Planned",
            "chief_complaint": self.txt_complaint.get("1.0", "end-1c").strip() or None,
            "treatment_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  TREATMENT DETAIL DIALOG — add procedures, mark status
# ═════════════════════════════════════════════════════════════════════════════
class TreatmentDetailDialog(tk.Toplevel):

    def __init__(self, parent, treatment, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._treatment = treatment
        self._on_saved = on_saved
        self._selected_teeth = set()

        patient = parent._patient_by_id(treatment.get("patient_id")) or {}
        self._patient = patient
        self._chart_data = get_dental_chart(patient.get("id"))
        self.title(f"Treatment — {patient.get('full_name', '—')}")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 620, 820
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build(patient)

    def _build(self, patient):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=18)

        hdr = tk.Frame(pad, bg=C["white"])
        hdr.pack(fill=X, pady=(0, 4))
        tk.Label(hdr, text=patient.get("full_name", "—"), font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        close_btn = tk.Label(hdr, text="✕", font=("Segoe UI", 13), bg=C["white"], fg=C["hint"], cursor="hand2")
        close_btn.pack(side=RIGHT)
        close_btn.bind("<Button-1>", lambda e: self._close())
        tk.Label(pad, text=str(self._treatment.get("treatment_date", ""))[:16],
                 font=("Segoe UI", 9), bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(0, 12))

        status_row = tk.Frame(pad, bg=C["white"])
        status_row.pack(fill=X, pady=(0, 14))
        tk.Label(status_row, text="Status", font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT, padx=(0, 8))
        self.v_status = tk.StringVar(value=self._treatment.get("status", "Planned"))
        status_combo = tb.Combobox(status_row, textvariable=self.v_status, values=TREATMENT_STATUSES,
                                   state="readonly", font=("Segoe UI", 9), width=14)
        status_combo.pack(side=LEFT)
        status_combo.bind("<<ComboboxSelected>>", lambda e: self._save_status())

        tk.Frame(pad, bg=C["border"], height=1).pack(fill=X, pady=(0, 12))

        tk.Label(pad, text="Procedures Performed", font=("Segoe UI", 10, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        self._items_card = tk.Frame(pad, bg=C["white"],
                                    highlightbackground=C["border"], highlightthickness=1)
        self._items_card.pack(fill=BOTH, expand=True, pady=(6, 14))
        self._refresh_items()

        add_row = tk.Frame(pad, bg=C["section_bg"])
        add_row.pack(fill=X, pady=(0, 8))
        inner = tk.Frame(add_row, bg=C["section_bg"])
        inner.pack(fill=X, padx=12, pady=12)

        tk.Label(inner, text="Select Tooth/Teeth (click to toggle, leave blank for whole-mouth procedures)",
                font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).pack(anchor=W)
        self._teeth_picker_frame = tk.Frame(inner, bg=C["section_bg"])
        self._teeth_picker_frame.pack(fill=X, pady=(6, 4))
        self._render_teeth_picker()
        self.v_teeth_lbl = tk.StringVar(value="No teeth selected")
        tk.Label(inner, textvariable=self.v_teeth_lbl, font=("Segoe UI", 8, "bold"),
                bg=C["section_bg"], fg=C["accent_dk"]).pack(anchor=W, pady=(0, 10))

        tk.Frame(inner, bg=C["border"], height=1).pack(fill=X, pady=(0, 10))

        procs = self._parent_screen._db.get("dental_procedures") or []
        self._proc_map = {f"{p['name']}  ({_fmt(p.get('price', 0))})": p for p in procs}

        proc_row = tk.Frame(inner, bg=C["section_bg"])
        proc_row.pack(fill=X)

        tk.Label(proc_row, text="Procedure", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=0, column=0, sticky=W)
        self.v_proc = tk.StringVar(value=next(iter(self._proc_map), ""))
        proc_combo = tb.Combobox(proc_row, textvariable=self.v_proc, values=list(self._proc_map.keys()),
                                 state="readonly", font=("Segoe UI", 9), width=34)
        proc_combo.grid(row=1, column=0, sticky=W, pady=(2, 8))
        proc_combo.bind("<<ComboboxSelected>>", lambda e: self._autofill_price())

        tk.Label(proc_row, text="Price (UGX)", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=0, column=1, sticky=W, padx=(12, 0))
        self.v_price = tk.StringVar()
        tk.Entry(proc_row, textvariable=self.v_price, font=("Segoe UI", 9), width=16).grid(
            row=1, column=1, sticky=W, padx=(12, 0), pady=(2, 8))
        self._autofill_price()

        add_btn = tk.Label(proc_row, text="＋ Add Procedure", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=16, pady=8, cursor="hand2")
        add_btn.grid(row=1, column=2, sticky=W, padx=(12, 0), pady=(2, 8))
        add_btn.bind("<Button-1>", lambda e: self._add_item())

    def _render_teeth_picker(self):
        for w in self._teeth_picker_frame.winfo_children():
            w.destroy()
        rows = [("Upper Right", "Upper Left"), ("Lower Right", "Lower Left")]
        for r1, r2 in rows:
            row_frame = tk.Frame(self._teeth_picker_frame, bg=C["section_bg"])
            row_frame.pack(fill=X, pady=2)
            self._render_picker_quadrant(row_frame, r1)
            self._render_picker_quadrant(row_frame, r2)

    def _render_picker_quadrant(self, parent, quadrant_name):
        q = tk.Frame(parent, bg=C["section_bg"])
        q.pack(side=LEFT, padx=8)
        for tooth in FDI_QUADRANTS[quadrant_name]:
            condition = self._chart_data.get(tooth, ("Healthy", None))[0]
            fg, bg_c = CONDITION_COLORS.get(condition, (C["sub"], C["row_alt"]))
            selected = tooth in self._selected_teeth
            btn = tk.Label(q, text=tooth, font=("Segoe UI", 8, "bold"),
                          bg=bg_c, fg=fg, width=3, padx=2, pady=4,
                          highlightbackground=(C["accent"] if selected else C["border"]),
                          highlightthickness=(2 if selected else 1), cursor="hand2")
            btn.pack(side=LEFT, padx=1)
            btn.bind("<Button-1>", lambda e, t=tooth: self._toggle_tooth(t))

    def _toggle_tooth(self, tooth):
        if tooth in self._selected_teeth:
            self._selected_teeth.remove(tooth)
        else:
            self._selected_teeth.add(tooth)
        self._render_teeth_picker()
        self.v_teeth_lbl.set(
            f"Selected: {', '.join(sorted(self._selected_teeth))}"
            if self._selected_teeth else "No teeth selected")

    def _autofill_price(self):
        proc = self._proc_map.get(self.v_proc.get())
        if proc:
            self.v_price.set(str(proc.get("price", 0)))

    def _refresh_items(self):
        for w in self._items_card.winfo_children():
            w.destroy()
        items = self._parent_screen._treatment_items(self._treatment["id"])
        proc_by_id = {p["id"]: p for p in (self._parent_screen._db.get("dental_procedures") or [])}
        if not items:
            tk.Label(self._items_card, text="No procedures added yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=14).pack()
        for i, it in enumerate(items):
            proc = proc_by_id.get(it.get("procedure_id"), {})
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._items_card, bg=bg)
            r.pack(fill=X)
            tk.Label(r, text=proc.get("name", "—"), font=("Segoe UI", 9), bg=bg, fg=C["label"],
                     padx=10, pady=8, width=28, anchor=W).pack(side=LEFT)
            tk.Label(r, text=it.get("tooth_numbers") or "—", font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=12, anchor=W).pack(side=LEFT)
            tk.Label(r, text=_fmt(it.get("price", 0)), font=("Segoe UI", 9, "bold"), bg=bg, fg=C["accent_dk"],
                     padx=10, pady=8, width=14, anchor=E).pack(side=LEFT)
            rm = tk.Label(r, text="✕", font=("Segoe UI", 9), bg=bg, fg=C["red"], cursor="hand2", padx=8)
            rm.pack(side=LEFT)
            rm.bind("<Button-1>", lambda e, iid=it["id"]: self._remove_item(iid))

    def _add_item(self):
        proc = self._proc_map.get(self.v_proc.get())
        if not proc:
            return
        try:
            price = float(self.v_price.get().strip())
        except Exception:
            messagebox.showwarning("Invalid Price", "Enter a valid price.", parent=self)
            return
        self._parent_screen._db.post("dental_treatment_items", {
            "treatment_id": self._treatment["id"],
            "procedure_id": proc["id"],
            "tooth_numbers": ", ".join(sorted(self._selected_teeth)),
            "price": price,
            "status": "Planned",
        })
        self._selected_teeth.clear()
        self.v_teeth_lbl.set("No teeth selected")
        self._render_teeth_picker()
        self._refresh_items()

    def _remove_item(self, item_id):
        self._parent_screen._db.delete("dental_treatment_items", item_id)
        self._refresh_items()

    def _save_status(self):
        self._parent_screen._db.put("dental_treatments", self._treatment["id"],
                                    {"status": self.v_status.get()})

    def _close(self):
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  DENTAL PAYMENT DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class DentalPaymentDialog(tk.Toplevel):

    def __init__(self, parent, treatment, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._treatment = treatment
        self._on_saved = on_saved

        patient = parent._patient_by_id(treatment.get("patient_id")) or {}
        self.title(f"Record Payment — {patient.get('full_name', '—')}")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 420, 380
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="💳  Record Payment", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 12))
        tk.Label(pad, text=f"Balance due: {_fmt(self._treatment['_balance'])}",
                 font=("Segoe UI", 10, "bold"), bg=C["white"], fg=C["red"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Amount (UGX) *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_amount = tk.StringVar(value=str(self._treatment["_balance"]))
        tk.Entry(pad, textvariable=self.v_amount, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Method", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_method = tk.StringVar(value="Cash")
        tb.Combobox(pad, textvariable=self.v_method,
                   values=["Cash", "Mobile Money", "Bank Transfer", "Card", "Other"],
                   state="readonly", font=("Segoe UI", 10)).pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Payment", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        try:
            amount = float(self.v_amount.get().strip())
        except Exception:
            self.v_err.set("⚠  Enter a valid amount.")
            return
        if amount <= 0:
            self.v_err.set("⚠  Amount must be greater than zero.")
            return
        new_balance = max(0, self._treatment["_balance"] - amount)
        self._parent_screen._db.post("dental_payments", {
            "treatment_id": self._treatment["id"],
            "patient_id": self._treatment["patient_id"],
            "amount": amount,
            "balance": new_balance,
            "method": self.v_method.get(),
            "status": "Paid" if new_balance <= 0 else "Partial",
        })
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  NEW APPOINTMENT DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class NewAppointmentDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._on_saved = on_saved
        self._selected_patient = None

        self.title("New Appointment")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 460, 620
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="📅  New Appointment", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Patient *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_patient_search = tk.StringVar()
        entry = tk.Entry(pad, textvariable=self.v_patient_search, font=("Segoe UI", 10))
        entry.pack(fill=X, pady=(4, 4))
        entry.bind("<KeyRelease>", lambda e: self._render_patient_matches())
        self._matches_frame = tk.Frame(pad, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self._matches_frame.pack(fill=X, pady=(0, 4))
        self.v_selected_patient_lbl = tk.StringVar(value="No patient selected")
        tk.Label(pad, textvariable=self.v_selected_patient_lbl, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["accent_dk"]).pack(anchor=W, pady=(0, 12))

        tk.Label(pad, text="Dentist", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        dentists = self._parent_screen._dentists()
        self._dentist_map = {d["username"]: d["id"] for d in dentists}
        current_user = (auth.user or {}).get("username", "")
        default_dentist = current_user if current_user in self._dentist_map else next(iter(self._dentist_map), "")
        self.v_dentist = tk.StringVar(value=default_dentist)
        tb.Combobox(pad, textvariable=self.v_dentist, values=list(self._dentist_map.keys()),
                   state="readonly", font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        date_row = tk.Frame(pad, bg=C["white"])
        date_row.pack(fill=X, pady=(0, 12))
        date_col = tk.Frame(date_row, bg=C["white"])
        date_col.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        tk.Label(date_col, text="Date *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_date = tk.StringVar(value=_today())
        tk.Entry(date_col, textvariable=self.v_date, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 0))
        time_col = tk.Frame(date_row, bg=C["white"])
        time_col.pack(side=LEFT, fill=X, expand=True)
        tk.Label(time_col, text="Time *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_time = tk.StringVar(value="09:00")
        tk.Entry(time_col, textvariable=self.v_time, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 0))

        tk.Label(pad, text="Duration (minutes)", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_duration = tk.StringVar(value="30")
        tk.Entry(pad, textvariable=self.v_duration, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Reason", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.txt_reason = _text_area(pad, height=3)
        self.txt_reason.pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Schedule Appointment", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _render_patient_matches(self):
        for w in self._matches_frame.winfo_children():
            w.destroy()
        q = self.v_patient_search.get().strip().lower()
        if not q:
            return
        matches = [p for p in self._parent_screen._patients()
                  if q in (p.get("full_name") or "").lower() or q in (p.get("phone") or "")][:8]
        for p in matches:
            r = tk.Label(self._matches_frame, text=f"{p.get('full_name')}  ·  {p.get('phone', '')}",
                        font=("Segoe UI", 9), bg=C["white"], fg=C["label"], anchor=W, padx=10, pady=6, cursor="hand2")
            r.pack(fill=X)
            r.bind("<Button-1>", lambda e, p=p: self._select_patient(p))

    def _select_patient(self, patient):
        self._selected_patient = patient
        self.v_selected_patient_lbl.set(f"✓ Selected: {patient.get('full_name')}")
        for w in self._matches_frame.winfo_children():
            w.destroy()
        self.v_patient_search.set("")

    def _do_save(self):
        if not self._selected_patient:
            self.v_err.set("⚠  Select a patient first.")
            return
        try:
            appt_dt = datetime.strptime(
                f"{self.v_date.get().strip()} {self.v_time.get().strip()}", "%Y-%m-%d %H:%M")
        except Exception:
            self.v_err.set("⚠  Date must be YYYY-MM-DD and time HH:MM.")
            return
        try:
            duration = int(self.v_duration.get().strip())
        except Exception:
            duration = 30
        staff_id = self._dentist_map.get(self.v_dentist.get())
        self._parent_screen._db.post("dental_appointments", {
            "patient_id": self._selected_patient["id"],
            "staff_id": staff_id,
            "appointment_at": appt_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_mins": duration,
            "reason": self.txt_reason.get("1.0", "end-1c").strip() or None,
            "status": "Scheduled",
        })
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  NEW PRESCRIPTION DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class NewPrescriptionDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._on_saved = on_saved
        self._selected_patient = None
        self._drug_items = []

        self.title("New Prescription")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()
        self._saved = False
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        dlg_w, dlg_h = 520, 860
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _on_close(self):
        # Closed without saving — give back any stock already decremented
        # by drugs added to the (unsaved) list.
        if not self._saved:
            for item in self._drug_items:
                if item.get("quantity"):
                    drug = self._drug_catalog.get(item["drug_name"])
                    if drug:
                        restock_drug(drug["id"], item["quantity"])
        self.destroy()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=18)

        tk.Label(pad, text="💊  New Prescription", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 14))

        tk.Label(pad, text="Patient *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_patient_search = tk.StringVar()
        entry = tk.Entry(pad, textvariable=self.v_patient_search, font=("Segoe UI", 10))
        entry.pack(fill=X, pady=(4, 4))
        entry.bind("<KeyRelease>", lambda e: self._render_patient_matches())
        self._matches_frame = tk.Frame(pad, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self._matches_frame.pack(fill=X, pady=(0, 4))
        self.v_selected_patient_lbl = tk.StringVar(value="No patient selected")
        tk.Label(pad, textvariable=self.v_selected_patient_lbl, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["accent_dk"]).pack(anchor=W, pady=(0, 12))

        tk.Frame(pad, bg=C["border"], height=1).pack(fill=X, pady=(0, 12))

        tk.Label(pad, text="Medications", font=("Segoe UI", 10, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self._drugs_card = tk.Frame(pad, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self._drugs_card.pack(fill=BOTH, expand=True, pady=(6, 10))
        self._render_drug_items()

        add_row = tk.Frame(pad, bg=C["section_bg"])
        add_row.pack(fill=X, pady=(0, 12))
        inner = tk.Frame(add_row, bg=C["section_bg"])
        inner.pack(fill=X, padx=12, pady=12)

        self.v_dosage = tk.StringVar()
        self.v_frequency = tk.StringVar()
        self.v_duration = tk.StringVar()
        self.v_qty = tk.StringVar()

        drugs = self._parent_screen._db.get("dental_drugs") or []
        drugs = sorted(drugs, key=lambda d: d["name"])
        self._drug_catalog = {d["name"]: d for d in drugs}
        self._all_drug_names = list(self._drug_catalog.keys())

        tk.Label(inner, text="Drug — type to search, or pick from the list",
                font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(
                row=0, column=0, sticky=W, columnspan=2)
        self.v_drug = tk.StringVar(value=next(iter(self._drug_catalog), ""))
        self._drug_combo = tb.Combobox(inner, textvariable=self.v_drug, values=self._all_drug_names,
                                       font=("Segoe UI", 9), width=38)  # editable, not readonly — searchable
        self._drug_combo.grid(row=1, column=0, sticky=W, columnspan=2, pady=(2, 8))
        self._drug_combo.bind("<KeyRelease>", self._filter_drug_combo)
        self._drug_combo.bind("<<ComboboxSelected>>", lambda e: self._autofill_drug())
        self._drug_combo.bind("<FocusOut>", lambda e: self._autofill_drug())

        tk.Label(inner, text="Dosage", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=2, column=0, sticky=W)
        tk.Entry(inner, textvariable=self.v_dosage, font=("Segoe UI", 9), width=20).grid(row=3, column=0, sticky=W, pady=(2, 8))
        tk.Label(inner, text="Frequency", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=2, column=1, sticky=W, padx=(8, 0))
        tk.Entry(inner, textvariable=self.v_frequency, font=("Segoe UI", 9), width=20).grid(row=3, column=1, sticky=W, padx=(8, 0), pady=(2, 8))

        tk.Label(inner, text="Duration", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=4, column=0, sticky=W)
        tk.Entry(inner, textvariable=self.v_duration, font=("Segoe UI", 9), width=20).grid(row=5, column=0, sticky=W, pady=(2, 8))
        tk.Label(inner, text="Qty to Dispense (blank = none from stock)",
                font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=4, column=1, sticky=W, padx=(8, 0))
        tk.Entry(inner, textvariable=self.v_qty, font=("Segoe UI", 9), width=20).grid(
            row=5, column=1, sticky=W, padx=(8, 0), pady=(2, 8))

        tk.Label(inner, text="Instructions", font=("Segoe UI", 8, "bold"), bg=C["section_bg"], fg=C["sub"]).grid(row=6, column=0, sticky=W, columnspan=2)
        self.txt_instructions = _text_area(inner, height=3)
        self.txt_instructions.grid(row=7, column=0, columnspan=2, sticky=EW, pady=(2, 8))
        self._autofill_drug()

        add_btn = tk.Label(inner, text="＋ Add Drug", font=("Segoe UI", 9, "bold"),
                           bg=C["accent"], fg=C["white"], padx=16, pady=6, cursor="hand2")
        add_btn.grid(row=8, column=0, sticky=W, pady=(2, 0))
        add_btn.bind("<Button-1>", lambda e: self._add_drug())

        tk.Label(pad, text="Notes", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.txt_notes = _text_area(pad, height=3)
        self.txt_notes.pack(fill=X, pady=(4, 12))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Prescription", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _render_patient_matches(self):
        for w in self._matches_frame.winfo_children():
            w.destroy()
        q = self.v_patient_search.get().strip().lower()
        if not q:
            return
        matches = [p for p in self._parent_screen._patients()
                  if q in (p.get("full_name") or "").lower() or q in (p.get("phone") or "")][:8]
        for p in matches:
            r = tk.Label(self._matches_frame, text=f"{p.get('full_name')}  ·  {p.get('phone', '')}",
                        font=("Segoe UI", 9), bg=C["white"], fg=C["label"], anchor=W, padx=10, pady=6, cursor="hand2")
            r.pack(fill=X)
            r.bind("<Button-1>", lambda e, p=p: self._select_patient(p))

    def _select_patient(self, patient):
        self._selected_patient = patient
        self.v_selected_patient_lbl.set(f"✓ Selected: {patient.get('full_name')}")
        for w in self._matches_frame.winfo_children():
            w.destroy()
        self.v_patient_search.set("")

    def _render_drug_items(self):
        for w in self._drugs_card.winfo_children():
            w.destroy()
        if not self._drug_items:
            tk.Label(self._drugs_card, text="No drugs added yet.",
                     font=("Segoe UI", 9), bg=C["white"], fg=C["hint"], padx=10, pady=14).pack()
        for i, d in enumerate(self._drug_items):
            bg = C["white"] if i % 2 == 0 else C["row_alt"]
            r = tk.Frame(self._drugs_card, bg=bg)
            r.pack(fill=X)
            details = "  ".join(filter(None, [d.get("dosage"), d.get("frequency"), d.get("duration")]))
            if d.get("quantity"):
                details += f"  ·  dispensing {d['quantity']:g}"
            tk.Label(r, text=d["drug_name"], font=("Segoe UI", 9, "bold"), bg=bg, fg=C["label"],
                     padx=10, pady=8, width=20, anchor=W).pack(side=LEFT)
            tk.Label(r, text=details, font=("Segoe UI", 8), bg=bg, fg=C["sub"],
                     padx=10, pady=8, width=26, anchor=W).pack(side=LEFT)
            rm = tk.Label(r, text="✕", font=("Segoe UI", 9), bg=bg, fg=C["red"], cursor="hand2", padx=8)
            rm.pack(side=LEFT)
            rm.bind("<Button-1>", lambda e, idx=i: self._remove_drug(idx))

    def _filter_drug_combo(self, event=None):
        # Editable combobox doubling as a search box: typing filters the
        # dropdown list to names containing the typed substring.
        if event is not None and event.keysym in ("Up", "Down", "Return", "Tab"):
            return
        typed = self.v_drug.get().strip().lower()
        matches = [n for n in self._all_drug_names if typed in n.lower()] if typed else self._all_drug_names
        self._drug_combo["values"] = matches
        if typed and matches:
            self._drug_combo.event_generate("<Down>")

    def _autofill_drug(self):
        drug = self._drug_catalog.get(self.v_drug.get())
        if drug:
            self.v_dosage.set(drug.get("default_dosage") or "")
            self.v_frequency.set(drug.get("default_frequency") or "")
            self.v_duration.set(drug.get("default_duration") or "")

    def _add_drug(self):
        name = self.v_drug.get().strip()
        if not name:
            messagebox.showwarning("Missing Drug", "Select a drug from the catalog.", parent=self)
            return

        qty_text = self.v_qty.get().strip()
        qty = None
        if qty_text:
            try:
                qty = float(qty_text)
            except Exception:
                messagebox.showwarning("Invalid Quantity", "Quantity to dispense must be a number.", parent=self)
                return

        drug = self._drug_catalog.get(name)
        if qty and drug:
            available = drug.get("quantity_in_stock", 0)
            if qty > available:
                if not messagebox.askyesno(
                        "Low Stock",
                        f"Only {available:g} {drug.get('unit', 'units')} of {name} in stock, "
                        f"but {qty:g} requested. Dispense anyway?", parent=self):
                    return
            new_stock = dispense_drug(drug["id"], qty)
            drug["quantity_in_stock"] = new_stock  # keep local catalog snapshot in sync this session

        self._drug_items.append({
            "drug_name": name,
            "dosage": self.v_dosage.get().strip(),
            "frequency": self.v_frequency.get().strip(),
            "duration": self.v_duration.get().strip(),
            "instructions": self.txt_instructions.get("1.0", "end-1c").strip(),
            "quantity": qty,
        })
        self.txt_instructions.delete("1.0", "end")
        self.v_qty.set("")
        self._render_drug_items()

    def _remove_drug(self, idx):
        item = self._drug_items[idx]
        if item.get("quantity"):
            drug = self._drug_catalog.get(item["drug_name"])
            if drug:
                restock_drug(drug["id"], item["quantity"])
                drug["quantity_in_stock"] = drug.get("quantity_in_stock", 0) + item["quantity"]
        del self._drug_items[idx]
        self._render_drug_items()

    def _do_save(self):
        if not self._selected_patient:
            self.v_err.set("⚠  Select a patient first.")
            return
        if not self._drug_items:
            self.v_err.set("⚠  Add at least one drug.")
            return
        db = self._parent_screen._db
        role = (auth.user or {}).get("role", "")
        staff_id = _current_uid() if role == "dentist" else None
        rx = db.post("dental_prescriptions", {
            "patient_id": self._selected_patient["id"],
            "staff_id": staff_id,
            "notes": self.txt_notes.get("1.0", "end-1c").strip() or None,
        })
        for d in self._drug_items:
            db.post("dental_prescription_items", {"prescription_id": rx["id"], **d})
        self._saved = True
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  NEW RECALL DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class NewRecallDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._on_saved = on_saved
        self._selected_patient = None

        self.title("New Recall")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 440, 500
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="🔔  New Recall", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Patient *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_patient_search = tk.StringVar()
        entry = tk.Entry(pad, textvariable=self.v_patient_search, font=("Segoe UI", 10))
        entry.pack(fill=X, pady=(4, 4))
        entry.bind("<KeyRelease>", lambda e: self._render_patient_matches())
        self._matches_frame = tk.Frame(pad, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self._matches_frame.pack(fill=X, pady=(0, 4))
        self.v_selected_patient_lbl = tk.StringVar(value="No patient selected")
        tk.Label(pad, textvariable=self.v_selected_patient_lbl, font=("Segoe UI", 9, "bold"),
                 bg=C["white"], fg=C["accent_dk"]).pack(anchor=W, pady=(0, 12))

        tk.Label(pad, text="Due Date *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        from datetime import timedelta
        self.v_due = tk.StringVar(value=(date.today() + timedelta(days=180)).isoformat())
        tk.Entry(pad, textvariable=self.v_due, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 12))

        tk.Label(pad, text="Reason", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.txt_reason = _text_area(pad, height=3, value="6-month checkup")
        self.txt_reason.pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Recall", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _render_patient_matches(self):
        for w in self._matches_frame.winfo_children():
            w.destroy()
        q = self.v_patient_search.get().strip().lower()
        if not q:
            return
        matches = [p for p in self._parent_screen._patients()
                  if q in (p.get("full_name") or "").lower() or q in (p.get("phone") or "")][:8]
        for p in matches:
            r = tk.Label(self._matches_frame, text=f"{p.get('full_name')}  ·  {p.get('phone', '')}",
                        font=("Segoe UI", 9), bg=C["white"], fg=C["label"], anchor=W, padx=10, pady=6, cursor="hand2")
            r.pack(fill=X)
            r.bind("<Button-1>", lambda e, p=p: self._select_patient(p))

    def _select_patient(self, patient):
        self._selected_patient = patient
        self.v_selected_patient_lbl.set(f"✓ Selected: {patient.get('full_name')}")
        for w in self._matches_frame.winfo_children():
            w.destroy()
        self.v_patient_search.set("")

    def _do_save(self):
        if not self._selected_patient:
            self.v_err.set("⚠  Select a patient first.")
            return
        due = self.v_due.get().strip()
        try:
            datetime.strptime(due, "%Y-%m-%d")
        except Exception:
            self.v_err.set("⚠  Due date must be YYYY-MM-DD.")
            return
        self._parent_screen._db.post("dental_recalls", {
            "patient_id": self._selected_patient["id"],
            "due_date": due,
            "reason": self.txt_reason.get("1.0", "end-1c").strip() or None,
            "status": "Pending",
        })
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  ADD DRUG DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class AddDrugDialog(tk.Toplevel):

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._on_saved = on_saved

        self.title("Add Drug")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 460, 640
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text="📦  Add Drug", font=("Georgia", 15, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 14))

        tk.Label(pad, text="Name *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_name = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_name, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        tk.Label(pad, text="Category", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_category = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_category, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        row1 = tk.Frame(pad, bg=C["white"])
        row1.pack(fill=X, pady=(0, 10))
        for label, attr, default in [("Default Dosage", "v_dosage", ""), ("Default Frequency", "v_frequency", "")]:
            col = tk.Frame(row1, bg=C["white"])
            col.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
            tk.Label(col, text=label, font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
            var = tk.StringVar(value=default)
            setattr(self, attr, var)
            tk.Entry(col, textvariable=var, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 0))

        tk.Label(pad, text="Default Duration", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_duration = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_duration, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        row2 = tk.Frame(pad, bg=C["white"])
        row2.pack(fill=X, pady=(0, 10))
        for label, attr, default in [("Unit", "v_unit", "tablets"), ("Initial Stock", "v_qty", "0"),
                                     ("Reorder Level", "v_reorder", "0")]:
            col = tk.Frame(row2, bg=C["white"])
            col.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
            tk.Label(col, text=label, font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
            var = tk.StringVar(value=default)
            setattr(self, attr, var)
            tk.Entry(col, textvariable=var, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 0))

        tk.Label(pad, text="Unit Cost (UGX)", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_cost = tk.StringVar(value="0")
        tk.Entry(pad, textvariable=self.v_cost, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Save Drug", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        name = self.v_name.get().strip()
        if not name:
            self.v_err.set("⚠  Drug name is required.")
            return
        try:
            qty = float(self.v_qty.get().strip() or 0)
            reorder = float(self.v_reorder.get().strip() or 0)
            cost = float(self.v_cost.get().strip() or 0)
        except Exception:
            self.v_err.set("⚠  Stock, reorder level and cost must be numbers.")
            return
        try:
            add_dental_drug(
                name, category=self.v_category.get().strip() or None,
                default_dosage=self.v_dosage.get().strip() or None,
                default_frequency=self.v_frequency.get().strip() or None,
                default_duration=self.v_duration.get().strip() or None,
                unit=self.v_unit.get().strip() or "tablets",
                quantity_in_stock=qty, reorder_level=reorder, unit_cost=cost,
            )
        except Exception as e:
            self.v_err.set(f"⚠  {e}")
            return
        self.destroy()
        self._on_saved()


# ═════════════════════════════════════════════════════════════════════════════
#  RESTOCK DRUG DIALOG
# ═════════════════════════════════════════════════════════════════════════════
class RestockDrugDialog(tk.Toplevel):

    def __init__(self, parent, drug, on_saved):
        super().__init__(parent)
        self._parent_screen = parent
        self._drug = drug
        self._on_saved = on_saved

        self.title(f"Restock — {drug['name']}")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.grab_set()
        self.focus_set()

        dlg_w, dlg_h = 400, 420
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{dlg_w}x{dlg_h}+{(sw - dlg_w) // 2}+{(sh - dlg_h) // 2}")
        self.minsize(min(dlg_w, 360), min(dlg_h, 320))

        self._build()

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        pad = tk.Frame(self, bg=C["white"])
        pad.pack(fill=BOTH, expand=True, padx=24, pady=20)

        tk.Label(pad, text=f"↻  Restock {self._drug['name']}", font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W, pady=(0, 6))
        tk.Label(pad, text=f"Current stock: {self._drug.get('quantity_in_stock', 0):g} {self._drug.get('unit', '')}",
                 font=("Segoe UI", 9), bg=C["white"], fg=C["sub"]).pack(anchor=W, pady=(0, 16))

        tk.Label(pad, text="Quantity to Add *", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_qty = tk.StringVar()
        tk.Entry(pad, textvariable=self.v_qty, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        tk.Label(pad, text="Unit Cost (UGX)", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_cost = tk.StringVar(value=str(self._drug.get("unit_cost", 0)))
        tk.Entry(pad, textvariable=self.v_cost, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        tk.Label(pad, text="Batch Number", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_batch = tk.StringVar(value=self._drug.get("batch_number") or "")
        tk.Entry(pad, textvariable=self.v_batch, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 10))

        tk.Label(pad, text="Expiry Date (YYYY-MM-DD)", font=("Segoe UI", 9, "bold"), bg=C["white"], fg=C["label"]).pack(anchor=W)
        self.v_expiry = tk.StringVar(value=self._drug.get("expiry_date") or "")
        tk.Entry(pad, textvariable=self.v_expiry, font=("Segoe UI", 10)).pack(fill=X, pady=(4, 16))

        self.v_err = tk.StringVar()
        tk.Label(pad, textvariable=self.v_err, font=("Segoe UI", 8), bg=C["white"], fg=C["error"]).pack(anchor=W, pady=(0, 6))

        save_btn = tk.Label(pad, text="Add Stock", font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"], padx=14, pady=10, cursor="hand2")
        save_btn.pack(fill=X)
        save_btn.bind("<Button-1>", lambda e: self._do_save())

    def _do_save(self):
        try:
            qty = float(self.v_qty.get().strip())
            if qty <= 0:
                raise ValueError
        except Exception:
            self.v_err.set("⚠  Enter a quantity greater than zero.")
            return
        try:
            cost = float(self.v_cost.get().strip()) if self.v_cost.get().strip() else None
        except Exception:
            self.v_err.set("⚠  Unit cost must be a number.")
            return
        restock_drug(self._drug["id"], qty, unit_cost=cost,
                    batch_number=self.v_batch.get().strip() or None,
                    expiry_date=self.v_expiry.get().strip() or None)
        self.destroy()
        self._on_saved()
