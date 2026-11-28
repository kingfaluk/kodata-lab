"""
ui/orders.py
============
Test Orders management.

- Larger, more spacious cards and table rows
- New Order wizard as a large centred DIALOG (replaces slide-in panel)
- Status progression: Pending → Collected (direct) → Completed (via Results)
- Clean stats, filter pills, and expandable order details
- Patient selection in the wizard is a true toggle (click to select,
  click again to deselect) — advancing to the next step always goes
  through the Continue button, matching the Tests step.
- Deleting an order is restricted to admin accounts only.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox, simpledialog
from datetime import datetime, date

from data_service import auth

# ── PALETTE ────────────────────────────────────────────────────────────────────
C = {
    "bg":          "#F0F4F8",
    "white":       "#FFFFFF",
    "border":      "#E2E8F0",
    "border_soft": "#F1F5F9",
    "accent":      "#00C896",
    "accent_dk":   "#009970",
    "accent_lt":   "#E6FAF4",
    "accent_glow": "#B5F0DC",
    "blue":        "#0066FF",
    "blue_lt":     "#EBF2FF",
    "red":         "#FF4757",
    "red_lt":      "#FFF0F0",
    "gold":        "#FFB800",
    "gold_lt":     "#FFFBEB",
    "purple":      "#8B5CF6",
    "purple_lt":   "#F3EEFF",
    "label":       "#0F172A",
    "label2":      "#1E293B",
    "sub":         "#0F172A",
    "hint":        "#0F172A",
    "row_alt":     "#FAFBFC",
    "row_hover":   "#F0FDF8",
    "header_bg":   "#0F172A",
    "header_fg":   "#CBD5E0",
    "input_br":    "#CBD5E0",
    "input_foc":   "#00C896",
    "error":       "#FF4757",
    "section_bg":  "#F8FAFC",
    "tint_card":   "#FBFCFD",
}

STATUS_META = {
    "Ordered/Awaiting Payment": (C["gold"], C["gold_lt"], "$"),
    "Paid/Authorized": (C["accent_dk"], C["accent_lt"], "$"),
    "Sample Collected": (C["blue"], C["blue_lt"], "C"),
    "Sample Received": (C["blue"], C["blue_lt"], "R"),
    "Sample Rejected": (C["red"], C["red_lt"], "!"),
    "In Process": (C["purple"], C["purple_lt"], ">"),
    "Results Entered": (C["blue"], C["blue_lt"], "E"),
    "Verified": (C["accent_dk"], C["accent_lt"], "V"),
    "Pending":   (C["gold"],   C["gold_lt"],   "⏳"),
    "Collected": (C["blue"],   C["blue_lt"],   "🧪"),
    "Completed": (C["accent"], C["accent_lt"], "✓"),
    "Cancelled": (C["red"],    C["red_lt"],    "✕"),
}

AVATAR_COLORS = [
    ("#0066FF","#EBF2FF"), ("#00C896","#E6FAF4"),
    ("#FF6B6B","#FFF0F0"), ("#FFB800","#FFFBEB"),
    ("#8B5CF6","#F3EEFF"), ("#EC4899","#FDF2F8"),
    ("#06B6D4","#ECFEFF"), ("#F97316","#FFF7ED"),
]


def _avatar_color(name):
    idx = sum(ord(c) for c in (name or "?")) % len(AVATAR_COLORS)
    return AVATAR_COLORS[idx]


def _fade_btn(btn, normal, hover):
    """Attach a simple hover color-swap to a tk.Button."""
    btn.bind("<Enter>", lambda e: btn.config(bg=hover))
    btn.bind("<Leave>", lambda e: btn.config(bg=normal))


def _is_admin():
    """True only if the currently logged-in user's role is exactly 'admin'.

    Defensive by design: any missing/odd shape on auth.user (None, a dict
    without 'role', a non-dict, etc.) resolves to False so deletion is
    blocked by default rather than silently allowed.
    """
    user = getattr(auth, "user", None)
    if not isinstance(user, dict):
        return False
    return str(user.get("role", "")).strip().lower() == "admin"


# ═════════════════════════════════════════════════════════════════════════════
#  NEW ORDER DIALOG — large 3-step wizard
# ═════════════════════════════════════════════════════════════════════════════
class NewOrderDialog(tk.Toplevel):
    """
    Large modal dialog containing the 3-step New Order wizard.
    Steps: (1) Select Patient  (2) Select Tests  (3) Confirm & Create

    on_create(patient, selected_tests) is called on the final step;
    the caller is responsible for the DB write and reloading.
    """

    STEPS = ["Patient", "Tests", "Confirm"]

    def __init__(self, parent, patients, tests, all_components, on_create):
        super().__init__(parent)
        self._patients       = patients
        self._tests          = tests
        self._all_components = all_components
        self._on_create      = on_create

        self._selected_patient = None
        self._selected_tests   = {}   # tid → test dict
        self._form_step        = 0

        self.title("New Test Order")
        self.resizable(True, True)
        self.configure(bg=C["white"])
        self.transient(parent)
        self.grab_set()
        self.focus_set()

        # Size: large but bounded — remembered so the maximize toggle can
        # restore back to it.
        self._restore_geom = None
        self._is_maxed     = False

        W, H = 880, 700
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W = min(W, sw - 80)
        H = min(H, sh - 80)
        x  = (sw - W) // 2
        y  = (sh - H) // 2
        self.geometry(f"{W}x{H}+{x}+{y}")
        self.minsize(720, 580)

        self._build()
        self._render_step()

        # F11 toggles maximize too, in addition to the titlebar button.
        self.bind("<F11>", lambda e: self._toggle_maximize())

    # ── window state ─────────────────────────────────────────────────────────
    def _toggle_maximize(self):
        if not self._is_maxed:
            self._restore_geom = self.geometry()
            try:
                # Works on Windows; Linux/Mac fall through to manual fullscreen.
                self.state("zoomed")
            except tk.TclError:
                sw = self.winfo_screenwidth()
                sh = self.winfo_screenheight()
                self.geometry(f"{sw}x{sh}+0+0")
            self._is_maxed = True
            self._max_btn.config(text="❐")
        else:
            try:
                self.state("normal")
            except tk.TclError:
                pass
            if self._restore_geom:
                self.geometry(self._restore_geom)
            self._is_maxed = False
            self._max_btn.config(text="▢")

    # ── chrome ───────────────────────────────────────────────────────────────
    def _build(self):
        # The whole dialog skeleton uses grid on `self` with explicit row
        # weights instead of pack(). Only the body row (patient/test list +
        # sidebar) is allowed to expand; every other row (accent bar, header,
        # step indicator, footer nav) is pinned to its natural size. This is
        # what keeps the Cancel/Back/Continue footer visible at any window
        # size, including maximized — with plain pack(), a widget packed
        # with expand=True earlier in the stack can claim space that pushes
        # later-packed siblings (like the footer) outside the visible area
        # once the window grows beyond its original geometry.
        self.columnconfigure(0, weight=1)
        self.rowconfigure(5, weight=1)   # body row — the only one that grows

        # Top accent bar
        tk.Frame(self, bg=C["accent"], height=5).grid(row=0, column=0, sticky=EW)

        # ── Header ───────────────────────────────────────────────────────────
        hdr = tk.Frame(self, bg=C["white"])
        hdr.grid(row=1, column=0, sticky=EW, padx=32, pady=(20, 0))
        hdr.columnconfigure(0, weight=1)

        title_col = tk.Frame(hdr, bg=C["white"])
        title_col.grid(row=0, column=0, sticky=W)
        tk.Label(title_col, text="🧾  New Test Order",
                 font=("Georgia", 18, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(title_col,
                 text="Select a patient, choose tests, then confirm.",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(2, 0))

        for w in (hdr, title_col):
            w.bind("<Double-Button-1>", lambda e: self._toggle_maximize())

        win_btns = tk.Frame(hdr, bg=C["white"])
        win_btns.grid(row=0, column=1, sticky=E)

        close = tk.Label(win_btns, text="✕", font=("Segoe UI", 14),
                         bg=C["white"], fg=C["hint"], cursor="hand2",
                         padx=10, pady=4)
        close.pack(side=RIGHT)
        close.bind("<Button-1>", lambda e: self.destroy())
        close.bind("<Enter>", lambda e: close.config(bg=C["red_lt"], fg=C["red"]))
        close.bind("<Leave>", lambda e: close.config(bg=C["white"], fg=C["hint"]))

        self._max_btn = tk.Label(win_btns, text="▢", font=("Segoe UI", 12),
                         bg=C["white"], fg=C["hint"], cursor="hand2",
                         padx=10, pady=4)
        self._max_btn.pack(side=RIGHT, padx=(0, 4))
        self._max_btn.bind("<Button-1>", lambda e: self._toggle_maximize())
        self._max_btn.bind("<Enter>", lambda e: self._max_btn.config(
            bg=C["section_bg"], fg=C["label"]))
        self._max_btn.bind("<Leave>", lambda e: self._max_btn.config(
            bg=C["white"], fg=C["hint"]))

        tk.Frame(self, bg=C["border"], height=1).grid(
            row=2, column=0, sticky=EW, pady=(16, 0))

        # ── Step progress bar ───────────────────────────────────────────────
        step_wrap = tk.Frame(self, bg=C["section_bg"])
        step_wrap.grid(row=3, column=0, sticky=EW)
        step_inner = tk.Frame(step_wrap, bg=C["section_bg"])
        step_inner.pack(fill=X, padx=32, pady=14)

        self._step_dots  = []
        self._step_lbls  = []
        self._step_lines = []

        for i, name in enumerate(self.STEPS):
            col = tk.Frame(step_inner, bg=C["section_bg"])
            col.pack(side=LEFT)

            dot = tk.Label(col, text=str(i+1), width=3,
                           font=("Segoe UI", 9, "bold"),
                           bg=C["input_br"], fg=C["white"],
                           pady=4)
            dot.pack(side=LEFT)

            lbl = tk.Label(col, text=name,
                           font=("Segoe UI", 8),
                           bg=C["section_bg"], fg=C["hint"],
                           padx=6)
            lbl.pack(side=LEFT)

            self._step_dots.append(dot)
            self._step_lbls.append(lbl)

            if i < len(self.STEPS) - 1:
                sep = tk.Frame(step_inner, bg=C["border"], height=2, width=60)
                sep.pack(side=LEFT, padx=8)
                self._step_lines.append(sep)

        tk.Frame(self, bg=C["border"], height=1).grid(row=4, column=0, sticky=EW)

        # ── Body: left (step content) + right (summary sidebar) ────────────
        body = tk.Frame(self, bg=C["white"])
        body.grid(row=5, column=0, sticky=NSEW)
        body.columnconfigure(0, weight=3, minsize=420)
        body.columnconfigure(1, weight=1, minsize=300)
        body.rowconfigure(0, weight=1)


        # Step content area
        self.step_body = tk.Frame(body, bg=C["white"])
        self.step_body.grid(row=0, column=0, sticky=NSEW, padx=32, pady=20)
        self.step_body.columnconfigure(0, weight=1)
        self.step_body.rowconfigure(1, weight=1)

        # Right sidebar — persistent summary
        sidebar = tk.Frame(body, bg=C["section_bg"],
                           highlightbackground=C["border"],
                           highlightthickness=1)
        sidebar.grid(row=0, column=1, sticky=NSEW)

        tk.Label(sidebar, text="ORDER SUMMARY",
                 font=("Segoe UI", 8, "bold"),
                 bg=C["section_bg"], fg=C["hint"],
                 padx=20, pady=14).pack(anchor=W)
        tk.Frame(sidebar, bg=C["border"], height=1).pack(fill=X)

        # Patient summary
        self._sb_pt_card = tk.Frame(sidebar, bg=C["section_bg"])
        self._sb_pt_card.pack(fill=X, padx=20, pady=(14, 0))

        self._sb_pt_av = tk.Canvas(self._sb_pt_card, width=34, height=34,
                                    bg=C["section_bg"], highlightthickness=0)
        self._sb_pt_txt = tk.Frame(self._sb_pt_card, bg=C["section_bg"])

        tk.Label(self._sb_pt_card, text="PATIENT",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["section_bg"], fg=C["hint"]).pack(anchor=W)

        self._sb_pt_row = tk.Frame(self._sb_pt_card, bg=C["section_bg"])
        self._sb_pt_row.pack(anchor=W, fill=X, pady=(4, 0))

        tk.Frame(sidebar, bg=C["border"], height=1).pack(fill=X, pady=(14, 0))

        tk.Label(sidebar, text="SELECTED TESTS",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["section_bg"], fg=C["hint"],
                 padx=20, pady=8).pack(anchor=W)

        # Scrollable test summary list
        sb_list_wrap = tk.Frame(sidebar, bg=C["section_bg"])
        sb_list_wrap.pack(fill=BOTH, expand=True, padx=0)
        sb_list_wrap.columnconfigure(0, weight=1)
        sb_list_wrap.rowconfigure(0, weight=1)

        self._sb_canvas = tk.Canvas(sb_list_wrap, bg=C["section_bg"],
                                    highlightthickness=0)
        sb_vsb = tb.Scrollbar(sb_list_wrap, orient=VERTICAL,
                               command=self._sb_canvas.yview)
        self._sb_canvas.configure(yscrollcommand=sb_vsb.set)
        self._sb_canvas.grid(row=0, column=0, sticky=NSEW)
        sb_vsb.grid(row=0, column=1, sticky=NS)

        self._sb_list = tk.Frame(self._sb_canvas, bg=C["section_bg"])
        self._sb_win  = self._sb_canvas.create_window(
            (0, 0), window=self._sb_list, anchor=NW)
        self._sb_list.bind("<Configure>", lambda e:
            self._sb_canvas.configure(scrollregion=self._sb_canvas.bbox("all")))
        self._sb_canvas.bind("<Configure>", lambda e:
            self._sb_canvas.itemconfig(self._sb_win, width=e.width))

        tk.Frame(sidebar, bg=C["border"], height=1).pack(fill=X)

        # Total footer
        total_bar = tk.Frame(sidebar, bg=C["label"])
        total_bar.pack(fill=X, side=BOTTOM)
        tb_in = tk.Frame(total_bar, bg=C["label"])
        tb_in.pack(fill=X, padx=20, pady=12)
        tk.Label(tb_in, text="TOTAL",
                 font=("Segoe UI", 8, "bold"),
                 bg=C["label"], fg=C["hint"]).pack(side=LEFT)
        self._sb_total_var = tk.StringVar(value="UGX 0")
        tk.Label(tb_in, textvariable=self._sb_total_var,
                 font=("Georgia", 14, "bold"),
                 bg=C["label"], fg=C["accent"]).pack(side=RIGHT)

        # ── Footer nav bar ───────────────────────────────────────────────────
        tk.Frame(self, bg=C["border"], height=1).grid(row=6, column=0, sticky=EW)
        nav = tk.Frame(self, bg=C["section_bg"])
        nav.grid(row=7, column=0, sticky=EW)
        nav_in = tk.Frame(nav, bg=C["section_bg"])
        nav_in.pack(fill=X, padx=32, pady=14)

        self.v_ferror = tk.StringVar()
        tk.Label(nav_in, textvariable=self.v_ferror,
                 font=("Segoe UI", 8, "bold"), fg=C["error"],
                 bg=C["section_bg"], wraplength=480,
                 justify=LEFT).pack(side=LEFT, fill=X, expand=True)

        cancel_btn = tk.Button(nav_in, text="Cancel",
                  font=("Segoe UI", 9, "bold"),
                  bg=C["section_bg"], fg=C["sub"],
                  activebackground=C["border"],
                  relief=FLAT, bd=0, padx=18, pady=10,
                  cursor="hand2",
                  command=self.destroy)
        cancel_btn.pack(side=RIGHT, padx=(10, 0))
        _fade_btn(cancel_btn, C["section_bg"], C["border"])

        self.back_btn = tk.Button(nav_in, text="← Back",
                                  font=("Segoe UI", 9),
                                  bg=C["section_bg"], fg=C["hint"],
                                  activebackground=C["input_br"],
                                  relief=FLAT, bd=0, padx=14, pady=10,
                                  cursor="hand2", command=self._prev_step)
        self.back_btn.pack(side=RIGHT, padx=4)

        self.next_btn = tk.Button(nav_in, text="Continue →",
                                  font=("Segoe UI", 11, "bold"),
                                  bg=C["accent"], fg=C["white"],
                                  activebackground=C["accent_dk"],
                                  activeforeground=C["white"],
                                  relief=FLAT, bd=0, padx=28, pady=12,
                                  cursor="hand2", command=self._next_step)
        self.next_btn.pack(side=RIGHT)
        self._next_btn_normal = C["accent"]
        _fade_btn(self.next_btn, C["accent"], C["accent_dk"])

        self.bind("<Escape>", lambda e: self.destroy())

    # ── step renderer ────────────────────────────────────────────────────────
    def _render_step(self):
        # Update step indicators
        for i, (dot, lbl) in enumerate(zip(self._step_dots, self._step_lbls)):
            if i < self._form_step:
                dot.config(bg=C["accent"], fg=C["white"], text="✓")
                lbl.config(fg=C["accent_dk"], font=("Segoe UI", 8, "bold"))
            elif i == self._form_step:
                dot.config(bg=C["label"], fg=C["white"], text=str(i+1))
                lbl.config(fg=C["label"], font=("Segoe UI", 8, "bold"))
            else:
                dot.config(bg=C["input_br"], fg=C["white"], text=str(i+1))
                lbl.config(fg=C["hint"], font=("Segoe UI", 8))

        # Update connector lines
        for i, line in enumerate(self._step_lines):
            line.config(bg=C["accent"] if i < self._form_step else C["border"])

        self.back_btn.config(state=NORMAL if self._form_step > 0 else DISABLED)
        is_last = self._form_step == 2
        self.next_btn.config(text="✓  Create Order" if is_last else "Continue →")

        for w in self.step_body.winfo_children():
            w.destroy()
        self.v_ferror.set("")

        [self._step_patient, self._step_tests, self._step_confirm][self._form_step]()
        self._update_sidebar()
        self._update_next_btn_state()

    def _update_next_btn_state(self):
        """Visually disable the Continue button when its step prerequisite
        isn't met yet, so the user gets feedback before clicking."""
        ready = True
        if self._form_step == 0:
            ready = self._selected_patient is not None
        elif self._form_step == 1:
            ready = bool(self._selected_tests)

        if ready:
            self.next_btn.config(state=NORMAL, bg=C["accent"], cursor="hand2")
            _fade_btn(self.next_btn, C["accent"], C["accent_dk"])
        else:
            self.next_btn.config(state=NORMAL, bg=C["input_br"], cursor="arrow")
            self.next_btn.unbind("<Enter>")
            self.next_btn.unbind("<Leave>")

    # ── sidebar update ───────────────────────────────────────────────────────
    def _update_sidebar(self):
        # Patient card
        for w in self._sb_pt_row.winfo_children():
            w.destroy()

        if self._selected_patient:
            pt = self._selected_patient
            name = pt.get("full_name", "—")
            fg, av_bg = _avatar_color(name)

            av = tk.Canvas(self._sb_pt_row, width=30, height=30,
                           bg=C["section_bg"], highlightthickness=0)
            av.pack(side=LEFT, padx=(0, 8))
            av.create_oval(1, 1, 29, 29, fill=av_bg, outline="")
            initials = "".join(x[0].upper() for x in name.split()[:2]) or "?"
            av.create_text(15, 15, text=initials,
                           font=("Segoe UI", 8, "bold"), fill=fg)

            txt = tk.Frame(self._sb_pt_row, bg=C["section_bg"])
            txt.pack(side=LEFT, fill=X, expand=True)
            tk.Label(txt, text=name, font=("Segoe UI", 10, "bold"),
                     bg=C["section_bg"], fg=C["label"],
                     wraplength=150, justify=LEFT, anchor=W).pack(anchor=W)
            tk.Label(txt,
                     text=f"ID #{pt.get('id', 0):04d}  ·  {pt.get('phone','—') or '—'}",
                     font=("Segoe UI", 8),
                     bg=C["section_bg"], fg=C["hint"], anchor=W).pack(anchor=W)
        else:
            tk.Label(self._sb_pt_row, text="No patient selected yet",
                     font=("Segoe UI", 9, "italic"),
                     bg=C["section_bg"], fg=C["hint"]).pack(anchor=W)

        # Test list in sidebar
        for w in self._sb_list.winfo_children():
            w.destroy()

        if not self._selected_tests:
            tk.Label(self._sb_list, text="No tests selected yet.",
                     font=("Segoe UI", 8, "italic"),
                     bg=C["section_bg"], fg=C["hint"],
                     padx=20, pady=8).pack(anchor=W)
        else:
            for i, t in enumerate(self._selected_tests.values()):
                sbg = C["section_bg"] if i % 2 == 0 else C["white"]
                r   = tk.Frame(self._sb_list, bg=sbg)
                r.pack(fill=X)
                tk.Label(r, text=f"🧫  {t.get('test_name','—')}",
                         font=("Segoe UI", 8),
                         bg=sbg, fg=C["label"],
                         padx=20, pady=6, anchor=W).pack(side=LEFT, fill=X, expand=True)
                price = t.get("price", 0) or 0
                tk.Label(r, text=f"UGX {price:,.0f}",
                         font=("Segoe UI", 8, "bold"),
                         bg=sbg, fg=C["accent"],
                         padx=14, pady=6).pack(side=RIGHT)

        total = sum((t.get("price", 0) or 0)
                    for t in self._selected_tests.values())
        self._sb_total_var.set(f"UGX {total:,.0f}")

    # ═══════════════════════════════════════════════════════════════════════════
    #  STEP 1 — PATIENT
    # ═══════════════════════════════════════════════════════════════════════════
    def _step_patient(self):
        f = self.step_body
        f.rowconfigure(2, weight=1)

        head = tk.Frame(f, bg=C["white"])
        head.grid(row=0, column=0, sticky=EW, pady=(0, 10))
        tk.Label(head, text="Select a Patient",
                 font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT, anchor=W)
        if self._selected_patient:
            tk.Label(head, text="1 selected",
                     font=("Segoe UI", 8, "bold"),
                     bg=C["accent_lt"], fg=C["accent_dk"],
                     padx=10, pady=3).pack(side=RIGHT)

        # Search bar
        sw = tk.Frame(f, bg=C["input_br"], padx=1, pady=1)
        sw.grid(row=1, column=0, sticky=EW, pady=(0, 10))
        si = tk.Frame(sw, bg=C["white"])
        si.pack(fill=X)
        tk.Label(si, text="🔍", font=("Segoe UI Emoji", 11),
                 bg=C["white"], fg=C["hint"], padx=10).pack(side=LEFT)
        self.v_pt_search = tk.StringVar()
        self.v_pt_search.trace_add("write", lambda *a: self._render_patient_list())
        pt_entry = tk.Entry(si, textvariable=self.v_pt_search,
                 font=("Segoe UI", 10), bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, insertwidth=2)
        pt_entry.pack(side=LEFT, fill=X, expand=True, ipady=10, padx=(0, 12))
        pt_entry.bind("<FocusIn>", lambda e: sw.config(bg=C["input_foc"]))
        pt_entry.bind("<FocusOut>", lambda e: sw.config(bg=C["input_br"]))

        # Scrollable patient list
        list_card = tk.Frame(f, bg=C["white"],
                             highlightbackground=C["border"], highlightthickness=1)
        list_card.grid(row=2, column=0, sticky=NSEW)
        list_card.columnconfigure(0, weight=1)
        list_card.rowconfigure(0, weight=1)

        self.pt_canvas = tk.Canvas(list_card, bg=C["white"], highlightthickness=0)
        pvsb = tb.Scrollbar(list_card, orient=VERTICAL, command=self.pt_canvas.yview)
        self.pt_canvas.configure(yscrollcommand=pvsb.set)
        self.pt_canvas.grid(row=0, column=0, sticky=NSEW)
        pvsb.grid(row=0, column=1, sticky=NS)

        self.pt_list = tk.Frame(self.pt_canvas, bg=C["white"])
        self._pcw = self.pt_canvas.create_window((0, 0), window=self.pt_list, anchor=NW)
        self.pt_list.bind("<Configure>", lambda e:
            self.pt_canvas.configure(scrollregion=self.pt_canvas.bbox("all")))
        self.pt_canvas.bind("<Configure>", lambda e:
            self.pt_canvas.itemconfig(self._pcw, width=e.width))

        # Helper hint below the list
        hint = tk.Label(f, text="Tip: click a patient to select them, click again to change your mind.",
                 font=("Segoe UI", 8), bg=C["white"], fg=C["hint"])
        hint.grid(row=3, column=0, sticky=W, pady=(8, 0))

        self._render_patient_list()

    def _render_patient_list(self):
        for w in self.pt_list.winfo_children():
            w.destroy()

        q = self.v_pt_search.get().strip().lower() \
            if hasattr(self, "v_pt_search") else ""
        pts = self._patients
        if q:
            pts = [p for p in pts
                   if q in str(p.get("full_name", "")).lower()
                   or q in str(p.get("phone", "")).lower()]

        if not pts:
            empty = tk.Frame(self.pt_list, bg=C["white"])
            empty.pack(fill=X, pady=40)
            tk.Label(empty, text="🔍", font=("Segoe UI Emoji", 28),
                     bg=C["white"], fg=C["border"]).pack()
            tk.Label(empty, text="No matching patients",
                     font=("Segoe UI", 10, "bold"),
                     bg=C["white"], fg=C["sub"]).pack(pady=(8, 0))
            return

        for p in pts:
            self._render_patient_option(p)

    def _render_patient_option(self, p):
        pid    = p.get("id")
        is_sel = (self._selected_patient is not None and
                  pid == self._selected_patient.get("id"))
        bg   = C["accent_lt"] if is_sel else C["white"]
        row  = tk.Frame(self.pt_list, bg=bg, cursor="hand2")
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        # Left status strip
        strip = tk.Frame(row, bg=C["accent"] if is_sel else bg, width=4)
        strip.pack(side=LEFT, fill=Y)

        inner = tk.Frame(row, bg=bg)
        inner.pack(fill=X, padx=16, pady=12)

        name      = p.get("full_name", "Unknown")
        fg, av_bg = _avatar_color(name)

        av = tk.Canvas(inner, width=40, height=40, bg=bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(0, 14))
        av.create_oval(2, 2, 38, 38, fill=av_bg, outline="")
        initials = "".join(x[0].upper() for x in (name or "?").split()[:2]) or "?"
        av.create_text(20, 20, text=initials,
                       font=("Segoe UI", 10, "bold"), fill=fg)

        col = tk.Frame(inner, bg=bg)
        col.pack(side=LEFT, fill=X, expand=True)
        tk.Label(col, text=name, font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        tk.Label(col,
                 text=f"ID #{p.get('id', 0):04d}  ·  {p.get('phone','—') or '—'}",
                 font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"], anchor=W).pack(anchor=W)

        # Selection indicator: a real checkbox-style toggle, not a navigation cue
        chk = tk.Label(inner, text="●" if is_sel else "○",
                       font=("Segoe UI", 14),
                       bg=bg, fg=C["accent"] if is_sel else C["input_br"])
        chk.pack(side=RIGHT, padx=8)
        if is_sel:
            tk.Label(inner, text="Selected — click to deselect",
                     font=("Segoe UI", 8, "bold"),
                     bg=bg, fg=C["accent_dk"]).pack(side=RIGHT, padx=8)

        def _toggle(e, pt=p, this_id=pid):
            cur_id = (self._selected_patient.get("id")
                      if self._selected_patient else None)
            if cur_id == this_id:
                self._selected_patient = None      # deselect
            else:
                self._selected_patient = pt         # select (replaces any prior pick)
            self._render_patient_list()
            self._update_sidebar()
            self._update_next_btn_state()

        # Tk events do not bubble from child widgets to their parent. Bind the
        # complete row subtree so clicking the name, phone, avatar, or status
        # text selects the patient just like clicking the empty row area.
        def _bind_click_tree(widget):
            widget.bind("<Button-1>", _toggle)
            for child in widget.winfo_children():
                _bind_click_tree(child)

        _bind_click_tree(row)

        def _hover_in(e, r=row, i=inner, c=col, b=bg):
            if not is_sel:
                hover_bg = C["row_hover"]
                r.config(bg=hover_bg); i.config(bg=hover_bg); c.config(bg=hover_bg)
                for ww in i.winfo_children():
                    try: ww.config(bg=hover_bg)
                    except Exception: pass
                for ww in c.winfo_children():
                    try: ww.config(bg=hover_bg)
                    except Exception: pass

        def _hover_out(e, r=row, i=inner, c=col, b=bg):
            if not is_sel:
                r.config(bg=b); i.config(bg=b); c.config(bg=b)
                for ww in i.winfo_children():
                    try: ww.config(bg=b)
                    except Exception: pass
                for ww in c.winfo_children():
                    try: ww.config(bg=b)
                    except Exception: pass

        row.bind("<Enter>", _hover_in)
        row.bind("<Leave>", _hover_out)

    # ═══════════════════════════════════════════════════════════════════════════
    #  STEP 2 — TESTS
    # ═══════════════════════════════════════════════════════════════════════════
    def _step_tests(self):
        f = self.step_body
        f.rowconfigure(2, weight=1)

        name = self._selected_patient.get("full_name", "Patient") \
            if self._selected_patient else "Patient"

        head = tk.Frame(f, bg=C["white"])
        head.grid(row=0, column=0, sticky=EW, pady=(0, 10))
        tk.Label(head, text=f"Select Tests for {name}",
                 font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT, anchor=W)
        if self._selected_tests:
            n = len(self._selected_tests)
            tk.Label(head, text=f"{n} selected",
                     font=("Segoe UI", 8, "bold"),
                     bg=C["accent_lt"], fg=C["accent_dk"],
                     padx=10, pady=3).pack(side=RIGHT)

        # Search
        sw = tk.Frame(f, bg=C["input_br"], padx=1, pady=1)
        sw.grid(row=1, column=0, sticky=EW, pady=(0, 10))
        si = tk.Frame(sw, bg=C["white"])
        si.pack(fill=X)
        tk.Label(si, text="🔍", font=("Segoe UI Emoji", 11),
                 bg=C["white"], fg=C["hint"], padx=10).pack(side=LEFT)
        self.v_test_search = tk.StringVar()
        self.v_test_search.trace_add("write", lambda *a: self._render_test_list())
        test_entry = tk.Entry(si, textvariable=self.v_test_search,
                 font=("Segoe UI", 10), bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, insertwidth=2)
        test_entry.pack(side=LEFT, fill=X, expand=True, ipady=10, padx=(0, 12))
        test_entry.bind("<FocusIn>", lambda e: sw.config(bg=C["input_foc"]))
        test_entry.bind("<FocusOut>", lambda e: sw.config(bg=C["input_br"]))

        # Test list
        list_card = tk.Frame(f, bg=C["white"],
                             highlightbackground=C["border"], highlightthickness=1)
        list_card.grid(row=2, column=0, sticky=NSEW)
        list_card.columnconfigure(0, weight=1)
        list_card.rowconfigure(0, weight=1)

        self.test_canvas = tk.Canvas(list_card, bg=C["white"], highlightthickness=0)
        tvsb = tb.Scrollbar(list_card, orient=VERTICAL, command=self.test_canvas.yview)
        self.test_canvas.configure(yscrollcommand=tvsb.set)
        self.test_canvas.grid(row=0, column=0, sticky=NSEW)
        tvsb.grid(row=0, column=1, sticky=NS)

        self.test_list = tk.Frame(self.test_canvas, bg=C["white"])
        self._tlw = self.test_canvas.create_window(
            (0, 0), window=self.test_list, anchor=NW)
        self.test_list.bind("<Configure>", lambda e:
            self.test_canvas.configure(scrollregion=self.test_canvas.bbox("all")))
        self.test_canvas.bind("<Configure>", lambda e:
            self.test_canvas.itemconfig(self._tlw, width=e.width))

        self._render_test_list()

    def _render_test_list(self):
        for w in self.test_list.winfo_children():
            w.destroy()

        q = self.v_test_search.get().strip().lower() \
            if hasattr(self, "v_test_search") else ""
        tests = self._tests
        if q:
            tests = [t for t in tests
                     if q in str(t.get("test_name", "")).lower()
                     or q in str(t.get("category", "")).lower()]

        if not tests:
            empty = tk.Frame(self.test_list, bg=C["white"])
            empty.pack(fill=X, pady=40)
            tk.Label(empty, text="🔍", font=("Segoe UI Emoji", 28),
                     bg=C["white"], fg=C["border"]).pack()
            tk.Label(empty, text="No tests match",
                     font=("Segoe UI", 10, "bold"),
                     bg=C["white"], fg=C["sub"]).pack(pady=(8, 0))
            return

        for t in tests:
            self._render_test_option(t)

    def _render_test_option(self, t):
        tid    = t.get("id")
        is_sel = tid in self._selected_tests
        bg     = C["accent_lt"] if is_sel else C["white"]
        row    = tk.Frame(self.test_list, bg=bg, cursor="hand2")
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        strip = tk.Frame(row, bg=C["accent"] if is_sel else bg, width=4)
        strip.pack(side=LEFT, fill=Y)

        inner = tk.Frame(row, bg=bg)
        inner.pack(fill=X, padx=16, pady=12)

        cb = tk.Label(inner,
                      text="☑" if is_sel else "☐",
                      font=("Segoe UI Emoji", 16),
                      bg=bg,
                      fg=C["accent"] if is_sel else C["hint"],
                      padx=4)
        cb.pack(side=LEFT, padx=(0, 12))

        col = tk.Frame(inner, bg=bg)
        col.pack(side=LEFT, fill=X, expand=True)
        tk.Label(col, text=t.get("test_name", "Unknown"),
                 font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        cat_row = tk.Frame(col, bg=bg)
        cat_row.pack(anchor=W)
        tk.Label(cat_row, text=t.get("category", "—"),
                 font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"]).pack(side=LEFT)

        price = t.get("price", 0) or 0
        tk.Label(inner, text=f"UGX {price:,.0f}",
                 font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["accent"],
                 padx=12).pack(side=RIGHT)

        def _toggle(e, ti=tid, test=t):
            if ti in self._selected_tests:
                del self._selected_tests[ti]
            else:
                self._selected_tests[ti] = test
            self._render_test_list()
            self._update_sidebar()
            self._update_next_btn_state()

        for w in [row, inner, col, cb, strip]:
            w.bind("<Button-1>", _toggle)

        def _hover_in(e, r=row, i=inner, c=col, cc=cat_row, b=bg):
            if not is_sel:
                hb = C["row_hover"]
                for ww in (r, i, c, cc):
                    ww.config(bg=hb)
                for ww in i.winfo_children():
                    try: ww.config(bg=hb)
                    except Exception: pass
                for ww in c.winfo_children():
                    try: ww.config(bg=hb)
                    except Exception: pass

        def _hover_out(e, r=row, i=inner, c=col, cc=cat_row, b=bg):
            if not is_sel:
                for ww in (r, i, c, cc):
                    ww.config(bg=b)
                for ww in i.winfo_children():
                    try: ww.config(bg=b)
                    except Exception: pass
                for ww in c.winfo_children():
                    try: ww.config(bg=b)
                    except Exception: pass

        row.bind("<Enter>", _hover_in)
        row.bind("<Leave>", _hover_out)

    # ═══════════════════════════════════════════════════════════════════════════
    #  STEP 3 — CONFIRM
    # ═══════════════════════════════════════════════════════════════════════════
    def _step_confirm(self):
        f = self.step_body
        f.rowconfigure(3, weight=1)

        tk.Label(f, text="Review & Confirm Order",
                 font=("Georgia", 14, "bold"),
                 bg=C["white"], fg=C["label"]).grid(
            row=0, column=0, sticky=W, pady=(0, 14))

        # Patient card
        pt     = self._selected_patient or {}
        p_card = tk.Frame(f, bg=C["blue_lt"],
                          highlightbackground=C["blue"], highlightthickness=1)
        p_card.grid(row=1, column=0, sticky=EW, pady=(0, 16))

        pi = tk.Frame(p_card, bg=C["blue_lt"])
        pi.pack(fill=X, padx=18, pady=14)

        name = pt.get("full_name", "—")
        fg, av_bg = _avatar_color(name)
        av = tk.Canvas(pi, width=44, height=44, bg=C["blue_lt"], highlightthickness=0)
        av.pack(side=LEFT, padx=(0, 14))
        av.create_oval(2, 2, 42, 42, fill=C["white"], outline="")
        initials = "".join(x[0].upper() for x in name.split()[:2]) or "?"
        av.create_text(22, 22, text=initials,
                       font=("Segoe UI", 11, "bold"), fill=C["blue"])

        pcol = tk.Frame(pi, bg=C["blue_lt"])
        pcol.pack(side=LEFT, fill=X, expand=True)
        tk.Label(pcol, text="PATIENT",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["blue_lt"], fg=C["blue"]).pack(anchor=W)
        tk.Label(pcol, text=name,
                 font=("Segoe UI", 13, "bold"),
                 bg=C["blue_lt"], fg=C["label"]).pack(anchor=W)
        tk.Label(pcol,
                 text=f"ID #{pt.get('id', 0):04d}  ·  {pt.get('phone','—') or '—'}",
                 font=("Segoe UI", 8),
                 bg=C["blue_lt"], fg=C["sub"]).pack(anchor=W)

        # Tests table
        lbl_row = tk.Frame(f, bg=C["white"])
        lbl_row.grid(row=2, column=0, sticky=EW, pady=(0, 6))
        tk.Label(lbl_row, text=f"ORDERED TESTS  ({len(self._selected_tests)})",
                 font=("Segoe UI", 8, "bold"),
                 bg=C["white"], fg=C["hint"]).pack(side=LEFT)

        tw_wrap = tk.Frame(f, bg=C["white"],
                           highlightbackground=C["border"], highlightthickness=1)
        tw_wrap.grid(row=3, column=0, sticky=NSEW)

        tw_canvas = tk.Canvas(tw_wrap, bg=C["white"], highlightthickness=0)
        tw_vsb    = tb.Scrollbar(tw_wrap, orient=VERTICAL, command=tw_canvas.yview)
        tw_canvas.configure(yscrollcommand=tw_vsb.set)
        tw_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        tw_vsb.pack(side=RIGHT, fill=Y)

        tw = tk.Frame(tw_canvas, bg=C["white"])
        tw_win = tw_canvas.create_window((0, 0), window=tw, anchor=NW)
        tw.bind("<Configure>", lambda e:
            tw_canvas.configure(scrollregion=tw_canvas.bbox("all")))
        tw_canvas.bind("<Configure>", lambda e:
            tw_canvas.itemconfig(tw_win, width=e.width))

        for i, t in enumerate(self._selected_tests.values()):
            bg    = C["white"] if i % 2 == 0 else C["row_alt"]
            trow  = tk.Frame(tw, bg=bg)
            trow.pack(fill=X)
            tk.Frame(trow, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

            tk.Label(trow, text=f"🧫  {t.get('test_name','—')}",
                     font=("Segoe UI", 10),
                     bg=bg, fg=C["label"],
                     anchor=W, padx=16, pady=10).pack(side=LEFT, fill=X, expand=True)

            price  = t.get("price", 0) or 0
            tk.Label(trow, text=f"UGX {price:,.0f}",
                     font=("Segoe UI", 10, "bold"),
                     bg=bg, fg=C["accent"],
                     padx=16).pack(side=RIGHT)

        # Grand total footer inside the confirm step too, for clarity
        total = sum((t.get("price", 0) or 0)
                    for t in self._selected_tests.values())
        tot_row = tk.Frame(f, bg=C["section_bg"])
        tot_row.grid(row=4, column=0, sticky=EW, pady=(10, 0))
        ti = tk.Frame(tot_row, bg=C["section_bg"])
        ti.pack(fill=X, padx=14, pady=8)
        tk.Label(ti, text="GRAND TOTAL", font=("Segoe UI", 8, "bold"),
                 bg=C["section_bg"], fg=C["hint"]).pack(side=LEFT)
        tk.Label(ti, text=f"UGX {total:,.0f}", font=("Georgia", 13, "bold"),
                 bg=C["section_bg"], fg=C["accent_dk"]).pack(side=RIGHT)

    # ─────────────────────────────────────────────────────────────────────────────
    #  NAV
    # ─────────────────────────────────────────────────────────────────────────────
    def _prev_step(self):
        if self._form_step > 0:
            self._form_step -= 1
            self._render_step()

    def _next_step(self):
        self.v_ferror.set("")

        if self._form_step == 0:
            if not self._selected_patient:
                self.v_ferror.set("⚠   Please select a patient to continue.")
                return
            self._form_step = 1

        elif self._form_step == 1:
            if not self._selected_tests:
                self.v_ferror.set("⚠   Please select at least one test to continue.")
                return
            self._form_step = 2

        elif self._form_step == 2:
            self._submit()
            return

        self._render_step()

    def _submit(self):
        self.next_btn.config(state=DISABLED, text="Creating…", bg=C["input_br"])
        self.back_btn.config(state=DISABLED)
        self.update()
        try:
            self._on_create(self._selected_patient, self._selected_tests)
            self.destroy()
        except Exception as e:
            self.v_ferror.set(f"⚠  {e}")
            self.next_btn.config(state=NORMAL, text="✓  Create Order", bg=C["accent"])
            self.back_btn.config(state=NORMAL)


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN SCREEN
# ═════════════════════════════════════════════════════════════════════════════
class OrdersScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db         = db
        self._orders     = []
        self._filtered   = []
        self._patients   = []
        self._tests      = []
        self._components = []
        self._comp_cache = {}
        self._expanded   = set()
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
        inner.pack(fill=X, padx=28, pady=18)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        title_row = tk.Frame(left, bg=C["white"])
        title_row.pack(anchor=W)
        tk.Label(title_row, text="🧾",
                 font=("Segoe UI Emoji", 20),
                 bg=C["white"]).pack(side=LEFT, padx=(0, 10))
        title_col = tk.Frame(title_row, bg=C["white"])
        title_col.pack(side=LEFT)
        tk.Label(title_col, text="Test Orders",
                 font=("Georgia", 19, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(title_col,
                 text="Create new orders · track sample collection · mark ready for results",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=(1, 0))

        right = tk.Frame(inner, bg=C["white"])
        right.pack(side=RIGHT)

        sw = tk.Frame(right, bg=C["input_br"], padx=1, pady=1)
        sw.pack(side=LEFT, padx=(0, 14))
        si = tk.Frame(sw, bg=C["white"])
        si.pack()
        tk.Label(si, text="🔍", font=("Segoe UI Emoji", 11),
                 bg=C["white"], fg=C["hint"], padx=10).pack(side=LEFT)
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._apply_filter())
        search_entry = tk.Entry(si, textvariable=self.v_search,
                 font=("Segoe UI", 10), bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, width=22, insertwidth=2)
        search_entry.pack(side=LEFT, ipady=10, padx=(0, 12))
        search_entry.bind("<FocusIn>", lambda e: sw.config(bg=C["input_foc"]))
        search_entry.bind("<FocusOut>", lambda e: sw.config(bg=C["input_br"]))

        add_btn = tk.Button(right, text="＋  New Order",
                            font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"],
                            activebackground=C["accent_dk"],
                            activeforeground=C["white"],
                            relief=FLAT, bd=0, padx=22, pady=11,
                            cursor="hand2", command=self._open_new_order)
        add_btn.pack(side=LEFT)
        _fade_btn(add_btn, C["accent"], C["accent_dk"])

    # ── Stats / filter pills ─────────────────────────────────────────────────
    def _build_stats(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=1, column=0, sticky=EW, padx=28, pady=(16, 0))

        cards = tk.Frame(wrap, bg=C["bg"])
        cards.pack(fill=X)
        self._stat_total     = self._stat_card(cards, "Total Orders", "0", C["label"],  C["white"],     "📋")
        self._stat_pending   = self._stat_card(cards, "Pending",      "0", C["gold"],   C["gold_lt"],   "⏳")
        self._stat_collected = self._stat_card(cards, "Collected",    "0", C["blue"],   C["blue_lt"],   "🧪")
        self._stat_completed = self._stat_card(cards, "Completed",    "0", C["accent"], C["accent_lt"], "✓")

        filter_row = tk.Frame(wrap, bg=C["bg"])
        filter_row.pack(fill=X, pady=(16, 0))

        left_chips = tk.Frame(filter_row, bg=C["bg"])
        left_chips.pack(side=LEFT)
        tk.Label(left_chips, text="FILTER",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["bg"], fg=C["hint"]).pack(side=LEFT, padx=(0, 10))

        self._filter_chips = {}
        for name in ["All", "Awaiting Payment", "Paid", "Specimen", "In Process",
                     "Results Entered", "Verified", "Completed", "Cancelled"]:
            chip = tk.Label(left_chips, text=name,
                            font=("Segoe UI", 8, "bold"),
                            bg=C["white"], fg=C["sub"],
                            padx=12, pady=5, cursor="hand2",
                            highlightbackground=C["input_br"],
                            highlightthickness=1)
            chip.pack(side=LEFT, padx=(0, 6))
            chip.bind("<Button-1>", lambda e, n=name: self._set_filter(n))
            self._filter_chips[name] = chip
        self._set_filter("All")

        hint = tk.Frame(filter_row, bg=C["accent_lt"])
        hint.pack(side=RIGHT)
        tk.Label(hint,
                 text="💡  To mark orders as Completed, enter results in 🔬 Results",
                 font=("Segoe UI", 8),
                 bg=C["accent_lt"], fg=C["accent_dk"],
                 padx=12, pady=5).pack()

    def _stat_card(self, parent, label, value, fg, bg, icon):
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.pack(side=LEFT, padx=7, fill=X, expand=True)
        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(fill=X, padx=16, pady=14)
        top = tk.Frame(inner, bg="transparent", corner_radius=0)
        top.pack(fill=X)
        tk.Label(top, text=icon, font=("Segoe UI Emoji", 15), bg="transparent", fg="white").pack(side=LEFT)
        tk.Label(top, text=label, font=("Segoe UI", 11, "bold"), bg="transparent", fg="white").pack(side=LEFT, padx=8)
        lbl = tk.Label(inner, text=value, font=("Segoe UI", 24, "bold"), bg="transparent", fg="white")
        lbl.pack(anchor=W, pady=(4, 0))
        return lbl

    def _set_filter(self, name):
        self._filter_stat = name
        for k, c in self._filter_chips.items():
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
        wrap.grid(row=2, column=0, sticky=NSEW, padx=28, pady=18)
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
    #  DATA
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
            self._patients   = db.get("patients") or []
            self._tests      = db.get("tests") or []
            self._components = db.get("test_components") or []
            self._comp_cache = {c["id"]: c for c in self._components}
        except Exception as e:
            print(f"[orders] load error: {e}")

        self._update_stats()
        self._apply_filter()

    def _update_stats(self):
        self._stat_total.config(text=str(len(self._orders)))
        awaiting = {"Pending", "Ordered/Awaiting Payment"}
        specimens = {"Sample Collected", "Sample Received", "Sample Rejected"}
        self._stat_pending.config(text=str(sum(
            1 for o in self._orders if o.get("status", "") in awaiting)))
        self._stat_collected.config(text=str(sum(
            1 for o in self._orders if o.get("status", "") in specimens)))
        self._stat_completed.config(text=str(sum(
            1 for o in self._orders if o.get("status", "") == "Completed")))

    def _apply_filter(self):
        if not hasattr(self, "ti"):
            return
        rows = list(self._orders)
        q    = self.v_search.get().strip().lower() \
               if hasattr(self, "v_search") else ""

        if self._filter_stat != "All":
            groups = {
                "Awaiting Payment": {"Pending", "Ordered/Awaiting Payment"},
                "Paid": {"Paid/Authorized"},
                "Specimen": {"Sample Collected", "Sample Received", "Sample Rejected"},
            }
            accepted = groups.get(self._filter_stat, {self._filter_stat})
            rows = [o for o in rows if o.get("status", "") in accepted]

        if q:
            pt_map = {p["id"]: p.get("full_name", "") for p in self._patients}
            rows = [o for o in rows
                    if q in pt_map.get(o.get("patient_id"), "").lower()
                    or q in str(o.get("id", "")).lower()
                    or q in str(o.get("status", "")).lower()]

        rows.sort(key=lambda o: o.get("order_date", ""), reverse=True)
        self._filtered = rows
        self._render_table()

    def _get_order_items(self, order_id):
        try:
            items = self._get_db().get("result_items") or []
            return [r for r in items if r.get("order_id") == order_id]
        except Exception:
            return []

    def _count_filled_results(self, order_id):
        items = self._get_order_items(order_id)
        return sum(1 for r in items
                   if str(r.get("result_value") or "").strip())

    def _recompute_order_status(self, order):
        """Auto-advance Pending → Collected once every result_item for the
        order has a non-empty result_value. Never touches Completed or
        Cancelled — those are set explicitly elsewhere (Results screen)."""
        status = order.get("status", "Pending")
        if status not in ("Pending",):
            return False

        items = self._get_order_items(order.get("id"))
        if not items:
            return False  # nothing to collect yet

        filled = sum(1 for r in items
                     if str(r.get("result_value") or "").strip())

        if filled == len(items):
            try:
                self._get_db().put("test_orders", order.get("id"),
                                   {"status": "Collected"})
                order["status"] = "Collected"
                return True
            except Exception as e:
                print(f"[orders] auto-status error: {e}")
        return False

    # ─────────────────────────────────────────────────────────────────────────────
    #  TABLE RENDER
    # ─────────────────────────────────────────────────────────────────────────────
    def _render_table(self):
        if not hasattr(self, "ti"):
            return
        for w in self.ti.winfo_children():
            w.destroy()
        if not self._filtered:
            self._render_empty_state()
            return
        pt_map = {p["id"]: p for p in self._patients}
        for i, o in enumerate(self._filtered):
            self._render_order_card(i, o, pt_map)

    def _render_empty_state(self):
        empty = tk.Frame(self.ti, bg=C["white"])
        empty.pack(fill=BOTH, expand=True, pady=40)
        tk.Label(empty, text="🧾", font=("Segoe UI Emoji", 54),
                 bg=C["white"], fg=C["border"]).pack(pady=(50, 10))
        if self._filter_stat != "All" or self.v_search.get():
            tk.Label(empty, text="No orders match your filter",
                     font=("Georgia", 14, "bold"),
                     bg=C["white"], fg=C["sub"]).pack()
            tk.Label(empty, text="Try adjusting the filter or search terms.",
                     font=("Segoe UI", 9),
                     bg=C["white"], fg=C["hint"]).pack(pady=(4, 0))
        else:
            tk.Label(empty, text="No orders yet",
                     font=("Georgia", 16, "bold"),
                     bg=C["white"], fg=C["label"]).pack()
            tk.Label(empty,
                     text="Create the first test order for a patient to get started.",
                     font=("Segoe UI", 9),
                     bg=C["white"], fg=C["hint"]).pack(pady=(6, 18))
            cta = tk.Button(empty, text="＋  Create First Order",
                            font=("Segoe UI", 10, "bold"),
                            bg=C["accent"], fg=C["white"],
                            activebackground=C["accent_dk"],
                            activeforeground=C["white"],
                            relief=FLAT, bd=0, padx=26, pady=12,
                            cursor="hand2", command=self._open_new_order)
            cta.pack()
            _fade_btn(cta, C["accent"], C["accent_dk"])

    def _render_order_card(self, idx, order, pt_map):
        oid      = order.get("id", 0)
        status   = order.get("status", "Pending")
        dt       = str(order.get("order_date", ""))[:16].replace("T", " ")
        patient  = pt_map.get(order.get("patient_id"), {})
        name     = patient.get("full_name", "Unknown Patient")
        bg       = C["white"] if idx % 2 == 0 else C["row_alt"]
        expanded = oid in self._expanded

        fg_s, bg_s, icon_s = STATUS_META.get(status, (C["sub"], C["row_alt"], "•"))
        fg_av, bg_av       = _avatar_color(name)

        items    = self._get_order_items(oid)
        tests_map = {t["id"]: t for t in self._tests}
        test_ids  = set()
        total_cost = 0
        for item in items:
            comp = self._comp_cache.get(item.get("component_id"))
            if comp:
                test_ids.add(comp.get("test_id"))
        for tid in test_ids:
            total_cost += tests_map.get(tid, {}).get("price", 0) or 0

        card_wrap = tk.Frame(self.ti, bg=C["white"])
        card_wrap.pack(fill=X, padx=12, pady=6)
        card = tk.Frame(card_wrap, bg=bg,
                        highlightbackground=C["accent"] if expanded else C["border"],
                        highlightthickness=2 if expanded else 1)
        card.pack(fill=X)

        strip = tk.Frame(card, bg=fg_s, width=4)
        strip.pack(side=LEFT, fill=Y)
        content_wrap = tk.Frame(card, bg=bg)
        content_wrap.pack(side=LEFT, fill=BOTH, expand=True)

        header = tk.Frame(content_wrap, bg=bg, cursor="hand2")
        header.pack(fill=X, padx=18, pady=14)

        av = tk.Canvas(header, width=44, height=44, bg=bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(0, 14))
        av.create_oval(2, 2, 42, 42, fill=bg_av, outline="")
        initials = "".join(p[0].upper() for p in (name or "?").split()[:2]) or "?"
        av.create_text(22, 22, text=initials,
                       font=("Segoe UI", 11, "bold"), fill=fg_av)

        nc = tk.Frame(header, bg=bg)
        nc.pack(side=LEFT, fill=X, expand=True)
        tk.Label(nc, text=name, font=("Segoe UI", 12, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        meta_row = tk.Frame(nc, bg=bg)
        meta_row.pack(anchor=W, pady=(2, 0))
        tk.Label(meta_row, text=f"Order #{oid:04d}",
                 font=("Segoe UI", 8, "bold"),
                 bg=bg, fg=C["sub"]).pack(side=LEFT)
        tk.Label(meta_row, text="  ·  ", font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"]).pack(side=LEFT)
        tk.Label(meta_row, text=dt,
                 font=("Segoe UI", 8),
                 bg=bg, fg=C["hint"]).pack(side=LEFT)

        mid = tk.Frame(header, bg=bg)
        mid.pack(side=LEFT, padx=16)
        test_pill = tk.Frame(mid, bg=C["purple_lt"])
        test_pill.pack()
        tk.Label(test_pill,
                 text=f"🧫  {len(test_ids)} test{'s' if len(test_ids) != 1 else ''}",
                 font=("Segoe UI", 8, "bold"),
                 fg=C["purple"], bg=C["purple_lt"],
                 padx=10, pady=4).pack()

        cost_col = tk.Frame(header, bg=bg)
        cost_col.pack(side=LEFT, padx=12)
        tk.Label(cost_col, text="TOTAL",
                 font=("Segoe UI", 7, "bold"),
                 bg=bg, fg=C["hint"]).pack()
        tk.Label(cost_col, text=f"UGX {total_cost:,.0f}",
                 font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["accent_dk"]).pack()

        tk.Label(header, text=f"{icon_s}  {status}",
                 font=("Segoe UI", 9, "bold"),
                 fg=fg_s, bg=bg_s,
                 padx=14, pady=6).pack(side=LEFT, padx=10)

        act = tk.Frame(header, bg=bg)
        act.pack(side=RIGHT)

        if status in ("Pending", "Ordered/Awaiting Payment") and _is_admin():
            auth_btn = tk.Label(
                act, text="Authorize", font=("Segoe UI", 8, "bold"),
                bg=C["gold_lt"], fg=C["gold"], padx=10, pady=5,
                cursor="hand2")
            auth_btn.pack(side=LEFT, padx=3)
            auth_btn.bind(
                "<Button-1>", lambda e, o=order: self._authorize_order(o))

        if status == "Paid/Authorized":
            sample_btn = tk.Label(
                act, text="Collect Sample", font=("Segoe UI", 8, "bold"),
                bg=C["blue_lt"], fg=C["blue"], padx=10, pady=5,
                cursor="hand2")
            sample_btn.pack(side=LEFT, padx=3)
            sample_btn.bind(
                "<Button-1>", lambda e, o=order: self._record_specimen(o, "Collected"))
        elif status == "Sample Collected":
            receive_btn = tk.Label(
                act, text="Receive / Reject", font=("Segoe UI", 8, "bold"),
                bg=C["blue_lt"], fg=C["blue"], padx=10, pady=5,
                cursor="hand2")
            receive_btn.pack(side=LEFT, padx=3)
            receive_btn.bind(
                "<Button-1>", lambda e, o=order: self._record_specimen(o, "Receive"))
        elif status == "Sample Received":
            start_btn = tk.Label(
                act, text="Start Test", font=("Segoe UI", 8, "bold"),
                bg=C["purple_lt"], fg=C["purple"], padx=10, pady=5,
                cursor="hand2")
            start_btn.pack(side=LEFT, padx=3)
            start_btn.bind("<Button-1>", lambda e, o=order: self._start_testing(o))

        if status == "Collected":
            tk.Label(act, text="→ Enter Results",
                     font=("Segoe UI", 8, "bold"),
                     bg=C["accent_lt"], fg=C["accent_dk"],
                     padx=10, pady=5).pack(side=LEFT, padx=3)
        elif status == "Pending" and test_ids:
            filled = self._count_filled_results(oid)
            total_items = len(items)
            if total_items:
                tk.Label(act, text=f"⏳ {filled}/{total_items} results entered",
                         font=("Segoe UI", 8),
                         bg=C["gold_lt"], fg=C["gold"],
                         padx=10, pady=5).pack(side=LEFT, padx=3)

        arrow = tk.Label(act, text="▼" if expanded else "▶",
                         font=("Segoe UI", 9),
                         bg=bg, fg=C["accent_dk"] if expanded else C["hint"],
                         padx=10, pady=5, cursor="hand2")
        arrow.pack(side=LEFT, padx=(3, 0))

        # Delete is admin-only. Non-admins simply don't see the button at
        # all (rather than a disabled/greyed one) — this keeps the row
        # actions clean for the common case (techs/managers reviewing
        # orders) instead of advertising an action they can't use.
        if _is_admin():
            del_btn = tk.Label(act, text="🗑",
                               font=("Segoe UI Emoji", 11),
                               bg=C["red_lt"], fg=C["red"],
                               padx=8, pady=4, cursor="hand2")
            del_btn.pack(side=LEFT, padx=3)
            del_btn.bind("<Button-1>", lambda e, o=order: self._confirm_delete(o))
            del_btn.bind("<Enter>", lambda e, w=del_btn: w.config(bg=C["red"], fg=C["white"]))
            del_btn.bind("<Leave>", lambda e, w=del_btn: w.config(bg=C["red_lt"], fg=C["red"]))

        def _toggle(e, o_id=oid):
            if o_id in self._expanded:
                self._expanded.discard(o_id)
            else:
                self._expanded.add(o_id)
            self._render_table()

        for w in [header, arrow, av, nc]:
            w.bind("<Button-1>", _toggle)

        if expanded:
            self._render_order_details(content_wrap, oid, tests_map, test_ids)

    def _render_order_details(self, parent, order_id, tests_map, test_ids):
        wrap = tk.Frame(parent, bg=C["section_bg"])
        wrap.pack(fill=X)
        tk.Frame(wrap, bg=C["border"], height=1).pack(fill=X)
        inner = tk.Frame(wrap, bg=C["section_bg"])
        inner.pack(fill=X, padx=18, pady=14)
        tk.Label(inner, text="ORDERED TESTS",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["section_bg"], fg=C["hint"]).pack(anchor=W, pady=(0, 8))

        if not test_ids:
            tk.Label(inner, text="No tests attached to this order.",
                     font=("Segoe UI", 9),
                     bg=C["section_bg"], fg=C["hint"]).pack(anchor=W)
            return

        total = 0
        for tid in test_ids:
            test  = tests_map.get(tid, {})
            price = test.get("price", 0) or 0
            total += price
            t_row = tk.Frame(inner, bg=C["white"],
                             highlightbackground=C["border"], highlightthickness=1)
            t_row.pack(fill=X, pady=3)
            rin = tk.Frame(t_row, bg=C["white"])
            rin.pack(fill=X, padx=14, pady=9)
            tk.Label(rin, text="🧫", font=("Segoe UI Emoji", 11),
                     bg=C["white"]).pack(side=LEFT)
            info = tk.Frame(rin, bg=C["white"])
            info.pack(side=LEFT, padx=10, fill=X, expand=True)
            tk.Label(info, text=test.get("test_name", "Unknown"),
                     font=("Segoe UI", 10, "bold"),
                     bg=C["white"], fg=C["label"], anchor=W).pack(anchor=W)
            tk.Label(info, text=test.get("category", "—"),
                     font=("Segoe UI", 8),
                     bg=C["white"], fg=C["hint"], anchor=W).pack(anchor=W)
            tk.Label(rin, text=f"UGX {price:,.0f}",
                     font=("Segoe UI", 10, "bold"),
                     bg=C["white"], fg=C["accent_dk"]).pack(side=RIGHT)

        total_bar = tk.Frame(inner, bg=C["label"])
        total_bar.pack(fill=X, pady=(10, 0))
        tb_in = tk.Frame(total_bar, bg=C["label"])
        tb_in.pack(fill=X, padx=14, pady=10)
        tk.Label(tb_in, text="GRAND TOTAL",
                 font=("Segoe UI", 8, "bold"),
                 bg=C["label"], fg=C["hint"]).pack(side=LEFT)
        tk.Label(tb_in, text=f"UGX {total:,.0f}",
                 font=("Georgia", 14, "bold"),
                 bg=C["label"], fg=C["accent"]).pack(side=RIGHT)

    # ─────────────────────────────────────────────────────────────────────────────
    #  DIALOG LAUNCHER
    # ─────────────────────────────────────────────────────────────────────────────
    def _open_new_order(self):
        if not self._patients:
            messagebox.showwarning("No patients",
                                   "Please register at least one patient first.")
            return
        if not self._tests:
            messagebox.showwarning("No tests",
                                   "Please add at least one test to the catalogue first.")
            return

        def _on_create(patient, selected_tests):
            db       = self._get_db()
            order    = db.post("test_orders", {
                "patient_id": patient.get("id"),
                "staff_id":   (auth.user or {}).get("id"),
                "status":     "Ordered/Awaiting Payment",
            })
            order_id = order.get("id")
            all_comps = db.get("test_components") or []
            for tid in selected_tests:
                comps = [c for c in all_comps if c.get("test_id") == tid]
                for comp in comps:
                    db.post("result_items", {
                        "order_id":      order_id,
                        "component_id":  comp.get("id"),
                        "unit":          comp.get("unit"),
                        "reference_min": comp.get("reference_min"),
                        "reference_max": comp.get("reference_max"),
                    })
            self._load()
            messagebox.showinfo("Order Created",
                                f"Order #{order_id:04d} created successfully.",
                                parent=self.winfo_toplevel())

        NewOrderDialog(
            self.winfo_toplevel(),
            patients=self._patients,
            tests=self._tests,
            all_components=self._components,
            on_create=_on_create,
        )

    # ─────────────────────────────────────────────────────────────────────────────
    #  ACTIONS
    # ─────────────────────────────────────────────────────────────────────────────
    def _record_specimen(self, order, action):
        """Create/advance a specimen accession with an explicit audit trail."""
        db = self._get_db()
        oid = order.get("id")
        user_id = (auth.user or {}).get("id")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        specimens = [s for s in (db.get("order_specimens") or [])
                     if str(s.get("order_id")) == str(oid)]

        if action == "Collected":
            default_accession = f"LAB-{datetime.now():%Y%m%d}-{int(oid):04d}"
            accession = simpledialog.askstring(
                "Collect Sample", "Accession / sample number:",
                initialvalue=default_accession, parent=self.winfo_toplevel())
            if not accession:
                return
            sample_type = simpledialog.askstring(
                "Collect Sample", "Sample type and container:",
                parent=self.winfo_toplevel())
            if not sample_type:
                return
            db.post("order_specimens", {
                "order_id": oid,
                "accession_number": accession.strip(),
                "sample_type": sample_type.strip(),
                "collected_by": user_id,
                "collected_at": now,
                "condition": "Awaiting receipt",
                "status": "Collected",
            })
            db.put("test_orders", oid, {"status": "Sample Collected"})
        else:
            if not specimens:
                messagebox.showerror("No Sample", "No collected sample was found.")
                return
            specimen = sorted(specimens, key=lambda s: s.get("id", 0))[-1]
            accepted = messagebox.askyesno(
                "Receive Sample",
                "Is the sample correctly labelled and acceptable for testing?",
                parent=self.winfo_toplevel())
            if accepted:
                condition = simpledialog.askstring(
                    "Sample Condition", "Condition on receipt:",
                    initialvalue="Acceptable", parent=self.winfo_toplevel()) or "Acceptable"
                db.put("order_specimens", specimen.get("id"), {
                    "received_by": user_id, "received_at": now,
                    "condition": condition.strip(), "status": "Received",
                    "updated_at": now,
                })
                db.put("test_orders", oid, {"status": "Sample Received"})
            else:
                reason = simpledialog.askstring(
                    "Reject Sample", "Rejection reason (required):",
                    parent=self.winfo_toplevel())
                if not reason:
                    return
                db.put("order_specimens", specimen.get("id"), {
                    "received_by": user_id, "received_at": now,
                    "condition": "Rejected", "status": "Rejected",
                    "rejection_reason": reason.strip(), "updated_at": now,
                })
                db.put("test_orders", oid, {"status": "Sample Rejected"})
        self._load()

    def _authorize_order(self, order):
        reason = simpledialog.askstring(
            "Authorize Testing",
            "Enter credit, waiver, insurance, or approval reason:",
            parent=self.winfo_toplevel())
        if not reason:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._get_db().put("test_orders", order.get("id"), {
            "status": "Paid/Authorized",
            "payment_authorized": 1,
            "authorization_reason": reason.strip(),
            "authorized_by": (auth.user or {}).get("id"),
            "authorized_at": now,
        })
        self._load()

    def _start_testing(self, order):
        self._get_db().put("test_orders", order.get("id"), {
            "status": "In Process"
        })
        self._load()

    def _confirm_delete(self, order):
        # Defensive re-check: the delete button is only ever rendered for
        # admins (see _render_order_card), but this guard means deletion
        # stays blocked even if _confirm_delete is ever invoked some other
        # way (e.g. a future keyboard shortcut or bulk action).
        if not _is_admin():
            messagebox.showerror(
                "Permission Denied",
                "Only an admin can delete test orders.",
                parent=self.winfo_toplevel())
            return

        oid = order.get("id")
        if not messagebox.askyesno(
                "Confirm Delete",
                f"Delete Order #{oid:04d}?\n\n"
                "This will remove all related results and cannot be undone.",
                icon="warning",
                parent=self.winfo_toplevel()):
            return
        try:
            db    = self._get_db()
            items = self._get_order_items(oid)
            for item in items:
                db.delete("result_items", item.get("id"))
            db.delete("test_orders", oid)
            self._load()
        except Exception as e:
            messagebox.showerror("Error", str(e))
