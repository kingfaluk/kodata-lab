"""
ui/results.py
=============
Results Entry screen.
PDF generation is delegated to ui/pdf_export.py
"""

import sys, os, subprocess, platform
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
from ttkbootstrap.constants import *
from tkinter import messagebox, filedialog
from datetime import datetime

from data_service import auth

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
}

STATUS_META = {
    "Ordered/Awaiting Payment": (C["gold"], C["gold_lt"], "$"),
    "Paid/Authorized": (C["accent_dk"], C["accent_lt"], "$"),
    "Sample Collected": (C["blue"], C["blue_lt"], "C"),
    "Sample Received": (C["blue"], C["blue_lt"], "R"),
    "Sample Rejected": (C["red"], C["red_lt"], "!"),
    "In Process": (C["gold"], C["gold_lt"], ">"),
    "Results Entered": (C["blue"], C["blue_lt"], "E"),
    "Verified": (C["accent_dk"], C["accent_lt"], "V"),
    "Pending":   (C["gold"],   C["gold_lt"],   "⏳"),
    "Collected": (C["blue"],   C["blue_lt"],   "🧪"),
    "Completed": (C["accent"], C["accent_lt"], "✓"),
    "Cancelled": (C["red"],    C["red_lt"],    "✕"),
}

FLAG_META = {
    "Normal": (C["accent"], C["accent_lt"], "Normal"),
    "High":   (C["red"],    C["red_lt"],    "High ▲"),
    "Low":    (C["blue"],   C["blue_lt"],   "Low ▼"),
    "":       (C["hint"],   C["row_alt"],   "—"),
}

AVATAR_COLORS = [
    ("#0066FF", "#EBF2FF"), ("#00C896", "#E6FAF4"),
    ("#FF6B6B", "#FFF0F0"), ("#FFB800", "#FFFBEB"),
    ("#8B5CF6", "#F3EEFF"), ("#EC4899", "#FDF2F8"),
]


def _avatar_color(name):
    idx = sum(ord(c) for c in (name or "?")) % len(AVATAR_COLORS)
    return AVATAR_COLORS[idx]


def _auto_flag(value_str, ref_min, ref_max):
    if value_str is None or str(value_str).strip() == "":
        return ""
    try:
        v = float(str(value_str).strip())
    except ValueError:
        return ""
    if ref_min is not None and v < float(ref_min):
        return "Low"
    if ref_max is not None and v > float(ref_max):
        return "High"
    if ref_min is not None or ref_max is not None:
        return "Normal"
    return ""


# ═════════════════════════════════════════════════════════════════════════════
#  RESULTS ENTRY DIALOG (Large, Maximizable)
# ═════════════════════════════════════════════════════════════════════════════
class ResultsEntryDialog(tk.Toplevel):
    def __init__(self, parent, order, patient, db, items, tests, comp_cache, org,
                 inventory, inv_defaults, order_usage, on_update):
        super().__init__(parent)
        self._order        = order
        self._patient      = patient
        self._db           = db
        self._items        = items
        self._tests        = tests
        self._comp_cache   = comp_cache
        self._org          = org
        self._inventory    = inventory
        self._inv_defaults = inv_defaults
        self._order_usage  = order_usage
        self._on_update    = on_update

        self._row_widgets = []
        self._inv_vars    = []

        try:
            self._oid = int(order.get("id", 0))
        except (ValueError, TypeError):
            self._oid = 0

        self.title(f"Results Entry — Order #{self._oid:04d}")
        self.configure(bg=C["white"])
        self.grab_set()

        W, H = 1100, 750
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x  = (sw - W) // 2
        y  = (sh - H) // 2
        self.geometry(f"{W}x{H}+{x}+{y}")
        self.minsize(800, 600)
        self.resizable(True, True)

        self._build()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self):
        tk.Frame(self, bg=C["accent"], height=5).pack(fill=X)
        self._build_header()
        self._build_patient_strip()
        self._build_footer()
        self._build_scrollable_body()

    def _build_header(self):
        hdr = tk.Frame(self, bg=C["white"])
        hdr.pack(fill=X, padx=30, pady=(20, 10))

        tk.Label(hdr, text="🔬  Results Entry",
                 font=("Georgia", 18, "bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)

        is_view_only = self._order.get("status") == "Completed"
        tk.Label(hdr,
                 text="VIEW ONLY (Completed)" if is_view_only else "EDITING",
                 font=("Segoe UI", 9, "bold"),
                 bg=C["accent_lt"] if is_view_only else C["gold_lt"],
                 fg=C["accent_dk"] if is_view_only else C["gold"]).pack(side=LEFT, padx=16, pady=4)

        tk.Button(hdr, text="Close Window", font=("Segoe UI", 10, "bold"),
                  bg=C["white"], fg=C["sub"], activebackground=C["border"],
                  relief=FLAT, bd=0, cursor="hand2", padx=16, pady=6,
                  command=self.destroy).pack(side=RIGHT)

    def _build_patient_strip(self):
        name      = self._patient.get("full_name", "—")
        fg_av, bg_av = _avatar_color(name)

        strip    = tk.Frame(self, bg=C["blue_lt"])
        strip.pack(fill=X)
        strip_in = tk.Frame(strip, bg=C["blue_lt"])
        strip_in.pack(fill=X, padx=30, pady=16)

        av = tk.Canvas(strip_in, width=48, height=48, bg=C["blue_lt"], highlightthickness=0)
        av.pack(side=LEFT)
        av.create_oval(2, 2, 46, 46, fill=bg_av, outline="")
        initials = "".join(x[0].upper() for x in (name or "?").split()[:2])
        av.create_text(24, 24, text=initials, font=("Segoe UI", 12, "bold"), fill=fg_av)

        info = tk.Frame(strip_in, bg=C["blue_lt"])
        info.pack(side=LEFT, padx=16)
        tk.Label(info, text=name,
                 font=("Segoe UI", 14, "bold"),
                 bg=C["blue_lt"], fg=C["label"]).pack(anchor=W)
        age    = self._patient.get("age") or "—"
        gender = self._patient.get("gender") or "—"
        tk.Label(info,
                 text=f"Order #{self._oid:04d}  ·  Age: {age}  ·  {gender}",
                 font=("Segoe UI", 10),
                 bg=C["blue_lt"], fg=C["sub"]).pack(anchor=W)

    def _build_footer(self):
        is_view_only = self._order.get("status") == "Completed"
        reviewer_roles = {
            "admin", "pathologist", "laboratory_manager", "lab_technologist"
        }
        can_verify = str((auth.user or {}).get("role", "")).lower() in reviewer_roles

        foot = tk.Frame(self, bg=C["section_bg"])
        foot.pack(fill=X, side=BOTTOM)
        tk.Frame(foot, bg=C["border"], height=1).pack(fill=X)

        self.v_ferror = tk.StringVar()
        err_row = tk.Frame(foot, bg=C["section_bg"])
        err_row.pack(fill=X, padx=30, pady=(8, 0))
        tk.Label(err_row, textvariable=self.v_ferror,
                 font=("Segoe UI", 9, "bold"),
                 fg=C["error"], bg=C["section_bg"]).pack(anchor=W)

        btns = tk.Frame(foot, bg=C["section_bg"])
        btns.pack(fill=X, padx=30, pady=(8, 16))

        self.draft_btn = tk.Button(btns, text="💾  Save Draft",
                                   font=("Segoe UI", 10, "bold"),
                                   bg=C["white"], fg=C["blue"],
                                   activebackground=C["blue_lt"],
                                   relief=FLAT, bd=0, padx=20, pady=12,
                                   cursor="hand2",
                                   highlightbackground=C["blue"],
                                   highlightthickness=1,
                                   command=lambda: self._save(mark_complete=False))
        self.draft_btn.pack(side=LEFT)

        self.pdf_btn = tk.Button(btns, text="🖨  Print Report",
                                 font=("Segoe UI", 10, "bold"),
                                 bg=C["white"], fg=C["label"],
                                 activebackground=C["row_alt"],
                                 relief=FLAT, bd=0, padx=20, pady=12,
                                 cursor="hand2",
                                 highlightbackground=C["border"],
                                 highlightthickness=1,
                                 command=self._export_pdf)
        self.pdf_btn.pack(side=LEFT, padx=(16, 0))

        self.complete_btn = tk.Button(btns,
                                      text="✓  Mark as Completed",
                                      font=("Segoe UI", 11, "bold"),
                                      bg=C["accent"], fg=C["white"],
                                      activebackground=C["accent_dk"],
                                      activeforeground=C["white"],
                                      relief=FLAT, bd=0, padx=24, pady=12,
                                      cursor="hand2",
                                      command=lambda: self._save(mark_complete=True))
        self.complete_btn.pack(side=RIGHT)
        self.complete_btn.bind("<Enter>", lambda e: self.complete_btn.config(
            bg=C["accent_dk"] if self.complete_btn["state"] != DISABLED else C["accent"]))
        self.complete_btn.bind("<Leave>", lambda e: self.complete_btn.config(bg=C["accent"]))

        if is_view_only:
            self.draft_btn.config(state=DISABLED)
            self.complete_btn.config(state=DISABLED, text="✓  Already Completed")

        if not is_view_only and not can_verify:
            self.complete_btn.config(
                state=DISABLED, text="Reviewer approval required")

    def _build_scrollable_body(self):
        body_wrap = tk.Frame(self, bg=C["white"])
        body_wrap.pack(fill=BOTH, expand=True)

        self.fc = tk.Canvas(body_wrap, bg=C["white"], highlightthickness=0)
        fvsb    = tb.Scrollbar(body_wrap, orient=VERTICAL, command=self.fc.yview)
        self.fc.configure(yscrollcommand=fvsb.set)
        self.fc.pack(side=LEFT, fill=BOTH, expand=True)
        fvsb.pack(side=RIGHT, fill=Y)

        self.fb  = tk.Frame(self.fc, bg=C["white"])
        self._fw = self.fc.create_window((0, 0), window=self.fb, anchor=NW)
        self.fb.bind("<Configure>",
                     lambda e: self.fc.configure(scrollregion=self.fc.bbox("all")))
        self.fc.bind("<Configure>",
                     lambda e: self.fc.itemconfig(self._fw, width=e.width))
        self.fc.bind_all("<MouseWheel>",
                         lambda e: self.fc.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self._render_entry_form()

    # ── Form Rendering ────────────────────────────────────────────────────────

    def _render_entry_form(self):
        if not self._items:
            tk.Label(self.fb, text="No tests found for this order.",
                     font=("Segoe UI", 11),
                     bg=C["white"], fg=C["hint"]).pack(pady=40)
            return

        tests_map = {str(t.get("id")): t for t in self._tests}
        by_test   = {}
        for item in self._items:
            comp = self._comp_cache.get(str(item.get("component_id")))
            if not comp:
                continue
            tid = str(comp.get("test_id"))
            by_test.setdefault(tid, []).append((comp, item))

        for tid, pairs in by_test.items():
            test = tests_map.get(tid, {})
            self._render_test_group(test, pairs)

        self._build_inventory_section()

        tk.Frame(self.fb, bg=C["white"], height=40).pack(fill=X)

    def _render_test_group(self, test, pairs):
        banner    = tk.Frame(self.fb, bg=C["section_bg"])
        banner.pack(fill=X, pady=(20, 0))

        title_row = tk.Frame(banner, bg=C["section_bg"])
        title_row.pack(fill=X, padx=30, pady=16)

        tk.Label(title_row,
                 text="🧫  " + test.get("test_name", "Unknown Test"),
                 font=("Georgia", 14, "bold"),
                 bg=C["section_bg"], fg=C["label"]).pack(side=LEFT)
        tk.Label(title_row,
                 text=f"UGX {float(test.get('price', 0)):,.0f}",
                 font=("Segoe UI", 11, "bold"),
                 bg=C["section_bg"], fg=C["accent"]).pack(side=RIGHT)

        tk.Label(banner,
                 text=f"{test.get('category', '—')}  ·  {len(pairs)} components",
                 font=("Segoe UI", 10),
                 bg=C["section_bg"], fg=C["hint"]).pack(anchor=W, padx=30, pady=(0, 16))

        tk.Frame(self.fb, bg=C["border"], height=1).pack(fill=X)

        for i, (comp, item) in enumerate(pairs):
            self._render_result_block(i, comp, item)

    def _render_result_block(self, idx, comp, item):
        bg    = C["white"] if idx % 2 == 0 else C["row_alt"]
        block = tk.Frame(self.fb, bg=bg)
        block.pack(fill=X)
        tk.Frame(block, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        inner = tk.Frame(block, bg=bg)
        inner.pack(fill=X, padx=30, pady=20)
        inner.columnconfigure(0, weight=3, minsize=300)
        inner.columnconfigure(1, weight=3, minsize=280)
        inner.columnconfigure(2, weight=4, minsize=320)

        # Col 0 — component info
        info_f = tk.Frame(inner, bg=bg)
        info_f.grid(row=0, column=0, sticky=W, padx=(0, 20))

        tk.Label(info_f, text=comp.get("component_name", "—"),
                 font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["label"],
                 wraplength=280, justify=LEFT).pack(anchor=W)

        rmin = item.get("reference_min") or comp.get("reference_min")
        rmax = item.get("reference_max") or comp.get("reference_max")

        if rmin is not None and rmax is not None:
            range_text = f"Normal: {rmin} – {rmax}"
        elif rmin is not None:
            range_text = f"Normal: ≥ {rmin}"
        elif rmax is not None:
            range_text = f"Normal: ≤ {rmax}"
        else:
            range_text = "Qualitative result"

        unit      = item.get("unit") or comp.get("unit") or ""
        meta_text = range_text + (f"  ·  {unit}" if unit else "")
        tk.Label(info_f, text=meta_text,
                 font=("Segoe UI", 10),
                 bg=bg, fg=C["hint"]).pack(anchor=W, pady=(4, 0))

        # Col 1 — result entry + flag
        entry_f = tk.Frame(inner, bg=bg)
        entry_f.grid(row=0, column=1, sticky=W, padx=(0, 20))

        v_value  = tk.StringVar(value=str(item.get("result_value") or ""))
        val_brd  = tk.Frame(entry_f, bg=C["input_br"], padx=1, pady=1)
        val_brd.pack(side=LEFT)
        val_in   = tk.Frame(val_brd, bg=C["white"])
        val_in.pack()
        val_entry = tk.Entry(val_in, textvariable=v_value,
                             font=("Segoe UI", 12, "bold"),
                             bg=C["white"], fg=C["blue"],
                             relief=FLAT, bd=0, width=12, justify=CENTER)
        val_entry.pack(ipady=10, padx=10)
        val_entry.bind("<FocusIn>",  lambda ev, b=val_brd: b.config(bg=C["input_foc"]))
        val_entry.bind("<FocusOut>", lambda ev, b=val_brd: b.config(bg=C["input_br"]))

        if unit:
            tk.Label(entry_f, text=unit,
                     font=("Segoe UI", 10),
                     bg=bg, fg=C["sub"]).pack(side=LEFT, padx=(8, 16))
        else:
            tk.Label(entry_f, text="", bg=bg).pack(side=LEFT, padx=4)

        flag_lbl = tk.Label(entry_f, text="—",
                            font=("Segoe UI", 10, "bold"),
                            bg=C["row_alt"], fg=C["hint"],
                            padx=14, pady=8, width=10)
        flag_lbl.pack(side=LEFT)

        # Col 2 — remarks
        rem_f = tk.Frame(inner, bg=bg)
        rem_f.grid(row=0, column=2, sticky=EW)
        rem_f.columnconfigure(0, weight=1)

        v_rem   = tk.StringVar(value=str(item.get("remarks") or ""))
        rem_brd = tk.Frame(rem_f, bg=C["input_br"], padx=1, pady=1)
        rem_brd.grid(row=0, column=0, sticky=EW)
        rem_in  = tk.Frame(rem_brd, bg=C["white"])
        rem_in.pack(fill=X)
        rem_entry = tk.Entry(rem_in, textvariable=v_rem,
                             font=("Segoe UI", 10),
                             bg=C["white"], fg=C["sub"],
                             relief=FLAT, bd=0, insertwidth=2)
        rem_entry.pack(fill=X, ipady=11, padx=14)

        def _rem_foc_in(ev, e=rem_entry, b=rem_brd):
            b.config(bg=C["input_foc"])
            if e.get() == "Remarks (optional)":
                e.delete(0, tk.END)
                e.config(fg=C["sub"])

        def _rem_foc_out(ev, e=rem_entry, b=rem_brd, var=v_rem):
            b.config(bg=C["input_br"])
            if not e.get():
                e.insert(0, "Remarks (optional)")
                e.config(fg=C["hint"])
            if e.get() == "Remarks (optional)":
                var.set("")

        rem_entry.bind("<FocusIn>",  _rem_foc_in)
        rem_entry.bind("<FocusOut>", _rem_foc_out)

        if not v_rem.get():
            rem_entry.insert(0, "Remarks (optional)")
            rem_entry.config(fg=C["hint"])

        def _update_flag(*args, v=v_value, fl=flag_lbl, mn=rmin, mx=rmax):
            flag       = _auto_flag(v.get(), mn, mx)
            fg, fbg, text = FLAG_META.get(flag, FLAG_META[""])
            fl.config(text=text, fg=fg, bg=fbg)

        v_value.trace_add("write", _update_flag)
        _update_flag()

        if self._order.get("status") == "Completed":
            val_entry.config(state="readonly")
            rem_entry.config(state="readonly")

        self._row_widgets.append({
            "item_id": item.get("id"),
            "v_value": v_value,
            "v_rem":   v_rem,
            "rmin":    rmin,
            "rmax":    rmax,
        })

    # ── Inventory Section ─────────────────────────────────────────────────────

    def _build_inventory_section(self):
        banner    = tk.Frame(self.fb, bg=C["section_bg"])
        banner.pack(fill=X, pady=(20, 0))
        title_row = tk.Frame(banner, bg=C["section_bg"])
        title_row.pack(fill=X, padx=30, pady=16)
        tk.Label(title_row, text="📦  Inventory / Reagents Consumed",
                 font=("Georgia", 14, "bold"),
                 bg=C["section_bg"], fg=C["label"]).pack(side=LEFT)

        tk.Frame(self.fb, bg=C["border"], height=1).pack(fill=X)

        self.inv_frame = tk.Frame(self.fb, bg=C["white"])
        self.inv_frame.pack(fill=X, padx=30, pady=10)

        is_completed = self._order.get("status") == "Completed"

        if is_completed:
            usages = [u for u in self._order_usage
                      if str(u.get("order_id")) == str(self._oid)]
            if not usages:
                tk.Label(self.inv_frame,
                         text="No inventory recorded for this order.",
                         font=("Segoe UI", 10),
                         bg=C["white"], fg=C["hint"]).pack(anchor=W, pady=10)
            else:
                for u in usages:
                    inv_item = next(
                        (i for i in self._inventory
                         if str(i.get("id")) == str(u.get("inventory_item_id"))), {}
                    )
                    name = inv_item.get("name", "Unknown Item")
                    unit = inv_item.get("unit", "")
                    try:
                        qty_str = f"{float(u.get('quantity_used', 0)):g}"
                    except Exception:
                        qty_str = str(u.get("quantity_used", 0))
                    tk.Label(self.inv_frame,
                             text=f"• {name}  —  {qty_str} {unit}",
                             font=("Segoe UI", 10, "bold"),
                             bg=C["white"], fg=C["sub"]).pack(anchor=W, pady=4)
        else:
            # No inventory items available — show a warning instead of empty dropdown
            if not self._inventory:
                tk.Label(self.inv_frame,
                         text="⚠  No inventory items found. Please add items to inventory first.",
                         font=("Segoe UI", 10),
                         bg=C["gold_lt"], fg=C["gold"]).pack(anchor=W, pady=10, padx=5)
                return

            # Pre-populate defaults based on tests in this order
            test_ids  = set()
            for item in self._items:
                comp = self._comp_cache.get(str(item.get("component_id")))
                if comp:
                    test_ids.add(str(comp.get("test_id")))

            usage_map = {}
            for d in self._inv_defaults:
                if str(d.get("test_id")) in test_ids:
                    iid = str(d.get("inventory_item_id"))
                    qty = float(d.get("quantity_used", 1.0))
                    usage_map[iid] = usage_map.get(iid, 0.0) + qty

            for iid, qty in usage_map.items():
                self._add_inv_row(iid, f"{qty:g}")

            # If no defaults, add one blank row so the user isn't staring at nothing
            if not usage_map:
                self._add_inv_row()

            btn_frame = tk.Frame(self.fb, bg=C["white"])
            btn_frame.pack(fill=X, padx=30, pady=(0, 20))
            tk.Button(btn_frame, text="＋ Add Material",
                      font=("Segoe UI", 9, "bold"),
                      bg=C["gold_lt"], fg=C["gold"],
                      relief=FLAT, cursor="hand2",
                      command=self._add_inv_row,
                      padx=12, pady=6).pack(anchor=W)

    def _add_inv_row(self, inv_id=None, qty=1):
        if not self._inventory:
            return

        row = tk.Frame(self.inv_frame, bg=C["row_alt"],
                       highlightbackground=C["border"], highlightthickness=1)
        row.pack(fill=X, pady=3, ipady=4, padx=5)

        # ── State ──────────────────────────────────────────────────────────
        selected_idx = tk.IntVar(value=-1)   # -1 = nothing chosen yet
        popup        = None
        listbox      = None
        _typing      = False                 # guard: suppress trace while we
                                             # programmatically set v_search

        # Pre-select when inv_id is given
        if inv_id:
            for i, inv in enumerate(self._inventory):
                if str(inv.get("id")) == str(inv_id):
                    selected_idx.set(i)
                    break

        # ── Helpers ────────────────────────────────────────────────────────
        def _item_name(inv):
            return inv.get("name", "Unknown")

        def _item_stock(inv):
            try:
                return f"{float(inv.get('quantity_in_stock', 0)):g}"
            except Exception:
                return "0"

        def _item_unit(inv):
            return inv.get("unit", "")

        # ── Left side: Select2-style control ──────────────────────────────
        # Outer border frame (acts as the "input box")
        ctrl_brd = tk.Frame(row, bg=C["input_br"], padx=1, pady=1)
        ctrl_brd.pack(side=LEFT, padx=10, pady=6)

        ctrl_inner = tk.Frame(ctrl_brd, bg=C["white"])
        ctrl_inner.pack(fill=BOTH)

        # ── Chip area (shows the selected item tag) ────────────────────────
        chip_frame = tk.Frame(ctrl_inner, bg=C["white"])
        chip_frame.pack(side=LEFT, fill=Y, padx=(6, 0), pady=4)

        chip_lbl  = None   # the green chip label
        chip_x    = None   # the × on the chip

        def _show_chip(inv_index):
            nonlocal chip_lbl, chip_x
            _clear_chip()
            inv       = self._inventory[inv_index]
            chip_text = f"  {_item_name(inv)}  "

            chip_lbl = tk.Label(chip_frame, text=chip_text,
                                font=("Segoe UI", 9, "bold"),
                                bg=C["accent_lt"], fg=C["accent_dk"],
                                pady=3, padx=2)
            chip_lbl.pack(side=LEFT)

            chip_x = tk.Label(chip_frame, text="×",
                              font=("Segoe UI", 10, "bold"),
                              bg=C["accent_lt"], fg=C["accent_dk"],
                              cursor="hand2", padx=4, pady=3)
            chip_x.pack(side=LEFT)
            chip_x.bind("<Button-1>", lambda e: _clear_selection())

        def _clear_chip():
            nonlocal chip_lbl, chip_x
            if chip_lbl and chip_lbl.winfo_exists():
                chip_lbl.destroy()
            if chip_x and chip_x.winfo_exists():
                chip_x.destroy()
            chip_lbl = None
            chip_x   = None

        def _clear_selection():
            nonlocal _typing
            selected_idx.set(-1)
            _clear_chip()
            _typing = False
            v_search.set("")
            search_entry.config(state="normal")
            search_entry.focus_set()
            ctrl_brd.config(bg=C["input_foc"])

        # ── Search input (shown when nothing selected / user is typing) ────
        v_search     = tk.StringVar()
        search_entry = tk.Entry(ctrl_inner, textvariable=v_search,
                                font=("Segoe UI", 10),
                                bg=C["white"], fg=C["label"],
                                relief=FLAT, bd=0, width=36,
                                insertwidth=2)
        search_entry.pack(side=LEFT, ipady=7, padx=(4, 6))

        # Placeholder effect
        def _ph_in(e):
            ctrl_brd.config(bg=C["input_foc"])
            if search_entry.get() == "Search items…":
                search_entry.delete(0, tk.END)
                search_entry.config(fg=C["label"])

        def _ph_out(e):
            ctrl_brd.config(bg=C["input_br"])
            if not search_entry.get():
                search_entry.insert(0, "Search items…")
                search_entry.config(fg=C["hint"])

        search_entry.bind("<FocusIn>",  _ph_in)
        search_entry.bind("<FocusOut>", _ph_out)

        # Caret / dropdown arrow
        arrow_lbl = tk.Label(ctrl_inner, text="▾",
                             font=("Segoe UI", 9),
                             bg=C["white"], fg=C["hint"],
                             cursor="hand2", padx=6)
        arrow_lbl.pack(side=LEFT)
        arrow_lbl.bind("<Button-1>", lambda e: _toggle_popup())

        # Set initial state
        if selected_idx.get() >= 0:
            _show_chip(selected_idx.get())
            search_entry.config(state="disabled", width=0)
        else:
            search_entry.insert(0, "Search items…")
            search_entry.config(fg=C["hint"])

        # ── Popup ──────────────────────────────────────────────────────────
        def _close_popup():
            nonlocal popup, listbox
            if popup and popup.winfo_exists():
                popup.destroy()
            popup   = None
            listbox = None
            arrow_lbl.config(text="▾")

        def _open_popup(filtered_indices):
            nonlocal popup, listbox
            _close_popup()
            if not filtered_indices:
                return

            ctrl_brd.update_idletasks()
            x = ctrl_brd.winfo_rootx()
            y = ctrl_brd.winfo_rooty() + ctrl_brd.winfo_height() + 2
            w = ctrl_brd.winfo_width()
            h = min(len(filtered_indices), 8) * 32 + 2

            popup = tk.Toplevel(self)
            popup.wm_overrideredirect(True)
            popup.geometry(f"{w}x{h}+{x}+{y}")
            popup.configure(bg=C["border"])
            popup.lift()
            arrow_lbl.config(text="▴")

            # Scrollbar for long lists
            sb  = tk.Scrollbar(popup, orient=VERTICAL)
            lb  = tk.Listbox(popup,
                             font=("Segoe UI", 10),
                             bg=C["white"], fg=C["label"],
                             selectbackground=C["accent"],
                             selectforeground=C["white"],
                             activestyle="none",
                             relief=FLAT, bd=0,
                             highlightthickness=0,
                             yscrollcommand=sb.set)
            sb.config(command=lb.yview)
            sb.pack(side=RIGHT, fill=Y)
            lb.pack(side=LEFT, fill=BOTH, expand=True, padx=1, pady=1)
            listbox = lb
            listbox._idx_map = filtered_indices

            q      = v_search.get().strip().lower()
            tokens = [t for t in q.split() if t] if q not in ("", "search items…") else []

            for fi in filtered_indices:
                inv  = self._inventory[fi]
                name = _item_name(inv)
                unit = _item_unit(inv)
                stk  = _item_stock(inv)
                lb.insert(tk.END, f"  {name}  ({unit})  ·  Stock: {stk}")

            # Highlight first item
            if filtered_indices:
                lb.selection_set(0)
                lb.activate(0)

            def _on_pick(e=None):
                sel = lb.curselection()
                if not sel:
                    return
                inv_index = listbox._idx_map[sel[0]]
                _select_item(inv_index)

            lb.bind("<ButtonRelease-1>", _on_pick)

            # Hover highlight
            def _on_hover(e):
                idx_h = lb.nearest(e.y)
                lb.selection_clear(0, tk.END)
                lb.selection_set(idx_h)
                lb.activate(idx_h)

            lb.bind("<Motion>", _on_hover)

            # Keyboard nav from search entry
            def _nav(e):
                if not lb.winfo_exists():
                    return
                cur = lb.curselection()
                n   = lb.size()
                if not n:
                    return
                i = cur[0] if cur else -1
                if e.keysym == "Down":
                    ni = min(i + 1, n - 1)
                elif e.keysym == "Up":
                    ni = max(i - 1, 0)
                elif e.keysym == "Return":
                    _on_pick()
                    return
                elif e.keysym == "Escape":
                    _close_popup()
                    return
                else:
                    return
                lb.selection_clear(0, tk.END)
                lb.selection_set(ni)
                lb.activate(ni)
                lb.see(ni)

            search_entry.bind("<Down>",   _nav)
            search_entry.bind("<Up>",     _nav)
            search_entry.bind("<Return>", _nav)
            search_entry.bind("<Escape>", lambda e: _close_popup())

            # Close when focus leaves both the popup and the control
            popup.bind("<FocusOut>", lambda e: self.after(150, _maybe_close))

        def _maybe_close():
            try:
                focused = self.focus_get()
                if popup and popup.winfo_exists():
                    if not str(focused).startswith(str(popup)):
                        _close_popup()
            except Exception:
                _close_popup()

        def _toggle_popup():
            if popup and popup.winfo_exists():
                _close_popup()
            else:
                _filter_and_open()

        def _filter_and_open():
            q      = v_search.get().strip().lower()
            tokens = [t for t in q.split() if t] if q not in ("", "search items…") else []
            if not tokens:
                matches = list(range(len(self._inventory)))
            else:
                matches = [
                    i for i, inv in enumerate(self._inventory)
                    if all(t in _item_name(inv).lower() for t in tokens)
                ]
            _open_popup(matches)

        def _select_item(inv_index):
            selected_idx.set(inv_index)
            _show_chip(inv_index)
            # Shrink search entry to 0 width and disable so it's invisible
            search_entry.config(state="normal")
            search_entry.delete(0, tk.END)
            search_entry.config(state="disabled", width=0)
            _close_popup()
            ctrl_brd.config(bg=C["input_br"])
            _check_merge()

        # Typing in the search box
        def _on_type(*args):
            nonlocal _typing
            if _typing:
                return
            q = v_search.get()
            if q in ("", "Search items…"):
                return
            _filter_and_open()

        v_search.trace_add("write", _on_type)

        # Open on click of the whole control when nothing selected
        ctrl_inner.bind("<Button-1>", lambda e: _filter_and_open()
                        if selected_idx.get() < 0 else None)
        search_entry.bind("<FocusIn>", lambda e: (_ph_in(e), _filter_and_open()))

        # ── Qty entry ──────────────────────────────────────────────────────
        tk.Label(row, text="Qty:", bg=C["row_alt"],
                 font=("Segoe UI", 9, "bold")).pack(side=LEFT, padx=(10, 0))

        v_qty = tk.StringVar(value=str(qty))
        tk.Entry(row, textvariable=v_qty, width=8,
                 font=("Segoe UI", 10, "bold"),
                 justify=CENTER).pack(side=LEFT, padx=5)

        # Row remove button
        tk.Button(row, text="✕",
                  bg=C["red_lt"], fg=C["red"],
                  relief=FLAT, cursor="hand2",
                  command=lambda: (_close_popup(), self._remove_inv_row(row, v_qty))
                  ).pack(side=RIGHT, padx=10)

        # ── Register in inv_vars ───────────────────────────────────────────
        var_dict = {"selected_idx": selected_idx, "v_qty": v_qty, "row": row}
        self._inv_vars.append(var_dict)

        # ── Auto-merge duplicate items ─────────────────────────────────────
        def _check_merge():
            idx = selected_idx.get()
            if idx < 0:
                return
            chosen_iid = str(self._inventory[idx].get("id"))
            for other in self._inv_vars:
                if other["row"] == row or not other["row"].winfo_exists():
                    continue
                other_idx = other["selected_idx"].get()
                if other_idx < 0:
                    continue
                if str(self._inventory[other_idx].get("id")) == chosen_iid:
                    try:
                        added = float(v_qty.get())
                    except ValueError:
                        added = 1.0
                    try:
                        existing = float(other["v_qty"].get())
                    except ValueError:
                        existing = 0.0
                    other["v_qty"].set(f"{existing + added:g}")
                    other["row"].config(bg=C["accent_lt"])
                    self.after(400, lambda r=other["row"]:
                               r.config(bg=C["row_alt"]) if r.winfo_exists() else None)
                    _close_popup()
                    self._remove_inv_row(row, v_qty)
                    return

    def _remove_inv_row(self, row, v_qty):
        row.destroy()
        self._inv_vars = [v for v in self._inv_vars if v["row"] != row]

    # ── Save ──────────────────────────────────────────────────────────────────

    def _save(self, mark_complete=False):
        self.v_ferror.set("")

        if mark_complete:
            missing = [rw for rw in self._row_widgets
                       if not (rw["v_value"].get() or "").strip()]
            if missing:
                self.v_ferror.set(
                    f"⚠   {len(missing)} value(s) missing. Fill all fields before marking completed.")
                return

        btn      = self.complete_btn if mark_complete else self.draft_btn
        original = btn.cget("text")
        btn.config(state=DISABLED, text="Saving…")
        self.update()

        try:
            # 1. Save component results
            for rw in self._row_widgets:
                val  = (rw["v_value"].get() or "").strip()
                rem  = (rw["v_rem"].get() or "").strip()
                if rem == "Remarks (optional)":
                    rem = ""
                flag = _auto_flag(val, rw["rmin"], rw["rmax"])

                self._db.put("saas_result_items", rw["item_id"], {
                    "result_value": val or None,
                    "remarks":      rem or None,
                    "flag":         flag or None,
                    "recorded_by":  (auth.user or {}).get("id"),
                    "updated_at":   datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })

            # 2. Inventory deduction (only on completion, only once)
            if mark_complete:
                already_deducted = any(
                    str(u.get("order_id")) == str(self._oid)
                    for u in self._order_usage
                )

                if not already_deducted:
                    # Validate the complete consumption list before changing
                    # any stock, preventing a partially deducted order.
                    for var_dict in self._inv_vars:
                        idx = var_dict["selected_idx"].get()
                        if idx < 0 or idx >= len(self._inventory):
                            continue
                        try:
                            requested = float(var_dict["v_qty"].get())
                        except ValueError:
                            requested = 0.0
                        available = float(
                            self._inventory[idx].get("quantity_in_stock", 0.0))
                        if requested > available:
                            raise ValueError(
                                f"Insufficient stock for "
                                f"{self._inventory[idx].get('name', 'item')}: "
                                f"required {requested:g}, available {available:g}.")
                    for var_dict in self._inv_vars:
                        idx = var_dict["selected_idx"].get()
                        if idx < 0 or idx >= len(self._inventory):
                            continue
                        inv_item = self._inventory[idx]
                        iid      = inv_item.get("id")

                        try:
                            qty = float(var_dict["v_qty"].get())
                        except ValueError:
                            qty = 0.0

                        if qty <= 0:
                            continue

                        current_stock = float(inv_item.get("quantity_in_stock", 0.0))
                        if qty > current_stock:
                            raise ValueError(
                                f"Insufficient stock for {inv_item.get('name', 'item')}: "
                                f"required {qty:g}, available {current_stock:g}.")
                        new_stock = current_stock - qty
                        self._db.put("saas_inventory_items", iid,
                                     {"quantity_in_stock": new_stock})

                        movements = [m for m in self._db.get("inventory_movements")
                                     if str(m.get("item_id")) == str(iid)
                                     and m.get("movement_type") == "usage"
                                     and not m.get("reference_id")]
                        if movements:
                            movement = max(movements, key=lambda m: m.get("id", 0))
                            self._db.put("inventory_movements", movement.get("id"), {
                                "reference_type": "lab_order",
                                "reference_id": self._oid,
                                "staff_id": (auth.user or {}).get("id"),
                                "notes": f"Consumed on completion of order #{self._oid:04d}",
                            })

                        self._db.post("saas_order_inventory_usage", {
                            "order_id":           self._oid,
                            "inventory_item_id":  iid,
                            "quantity_used":      qty,
                            "unit_cost_at_use":   inv_item.get("unit_cost", 0.0),
                            "notes":              "Recorded on completion",
                        })

            # 3. Update order status
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            user_id = (auth.user or {}).get("id")
            order_update = {
                "status": "Completed" if mark_complete else "Results Entered",
                "results_entered_by": user_id,
                "results_entered_at": now,
            }
            if mark_complete:
                order_update.update({
                    "verified_by": user_id,
                    "verified_at": now,
                    "released_at": now,
                })
            self._db.put("saas_test_orders", self._order.get("id"), order_update)

            self._on_update()

            if mark_complete:
                messagebox.showinfo(
                    "Done",
                    "Results saved and inventory successfully deducted.",
                    parent=self)
                self.destroy()
            else:
                self.v_ferror.set("✓ Draft saved successfully.")

        except Exception as e:
            self.v_ferror.set(f"⚠  {e}")
        finally:
            if btn.winfo_exists():
                btn.config(state=NORMAL, text=original)

    # ── PDF Export ────────────────────────────────────────────────────────────

    def _export_pdf(self):
        try:
            from ui.pdf_export import generate_results_pdf, HAS_REPORTLAB
        except ImportError as e:
            messagebox.showerror("Import Error",
                                 f"Cannot load PDF module:\n{e}", parent=self)
            return

        if not HAS_REPORTLAB:
            messagebox.showerror(
                "Missing Dependency",
                "The 'reportlab' package is required.\n\npip install reportlab",
                parent=self)
            return

        # No save-location prompt — generate straight to the reports folder
        # and open it immediately so the user can review and print from
        # their own PDF viewer. They can still "Save As" from there if they
        # want a copy somewhere else.
        reports_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        os.makedirs(reports_dir, exist_ok=True)
        safe_name = (self._patient.get("full_name") or "Patient").replace(" ", "_")
        ts        = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath  = os.path.join(reports_dir, f"Results_Order_{self._oid:04d}_{safe_name}_{ts}.pdf")

        self.pdf_btn.config(text="Generating…", state=DISABLED)
        self.update()

        try:
            order_id = self._order.get("id")
            items_with_components = []
            for item in self._items:
                if item.get("order_id") != order_id:
                    continue
                comp = self._comp_cache.get(item.get("component_id")) or \
                       self._comp_cache.get(str(item.get("component_id")))
                if comp:
                    items_with_components.append((comp, item))
            tests_map = {t["id"]: t for t in self._tests}

            lab_name = self._org.get("name") or "Kodata ltd"
            lab_info = {
                "name":      lab_name,
                "tagline":   self._org.get("tagline", ""),
                "address":   self._org.get("address", "") or "",
                "phone":     self._org.get("phone", "") or "",
                "email":     self._org.get("email", "") or "",
                "website":   self._org.get("website", "") or "",
                "logo_path": self._org.get("logo"),
            }
            user = auth.user or {}
            performer = {
                "full_name": user.get("username", "—"),
                "role":      user.get("role", "lab_technician"),
            }

            try:
                staff_list = self._db.get("staff") or []
            except Exception:
                staff_list = []

            generate_results_pdf(
                filepath               = filepath,
                lab_name                = lab_name,
                order                   = self._order,
                patient                 = self._patient,
                tests_map               = tests_map,
                items_with_components   = items_with_components,
                performer               = performer,
                lab_info                = lab_info,
                staff_list              = staff_list,
            )

            if platform.system() == "Windows":
                os.startfile(filepath)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", filepath])
            else:
                subprocess.Popen(["xdg-open", filepath])
        except PermissionError:
            messagebox.showerror("Permission Error",
                                 f"Cannot write to {filepath}.\nClose the file if it is open.",
                                 parent=self)
        except Exception as e:
            messagebox.showerror("Export Error",
                                 f"An error occurred:\n{e}", parent=self)
        finally:
            self.pdf_btn.config(text="🖨  Print Report", state=NORMAL)


# ═════════════════════════════════════════════════════════════════════════════
#  MAIN SCREEN (RESULTS LISTING)
# ═════════════════════════════════════════════════════════════════════════════
class ResultsScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db           = db
        self._orders       = []
        self._filtered     = []
        self._patients     = []
        self._tests        = []
        self._components   = []
        self._comp_cache   = {}
        self._org          = {}
        self._inventory    = []
        self._inv_defaults = []
        self._order_usage  = []
        self._filter_stat  = "All"

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build()
        self._load()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self):
        self._build_topbar()
        self._build_stats()
        self._build_table()

    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, sticky=EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        tk.Label(left, text="Results Entry",
                 font=("Georgia", 18, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text="Fill in test results for patient orders",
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

    def _build_stats(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=1, column=0, sticky=EW, padx=24, pady=(14, 0))

        cards = tk.Frame(wrap, bg=C["bg"])
        cards.pack(fill=X)

        self._s_awaiting  = self._stat(cards, "Awaiting",  "0", C["gold"],   C["gold_lt"])
        self._s_collected = self._stat(cards, "Collected", "0", C["blue"],   C["blue_lt"])
        self._s_completed = self._stat(cards, "Completed", "0", C["accent"], C["accent_lt"])
        self._s_total     = self._stat(cards, "Total",     "0", C["label"],  C["white"])

        chip_row = tk.Frame(wrap, bg=C["bg"])
        chip_row.pack(fill=X, pady=(16, 0))
        tk.Label(chip_row, text="SHOW:",
                 font=("Segoe UI", 7, "bold"),
                 bg=C["bg"], fg=C["hint"]).pack(side=LEFT, padx=(0, 8))

        self._chips = {}
        for name in ["All", "Pending", "Collected", "Completed"]:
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

    def _stat(self, parent, label, value, fg, bg):
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.pack(side=LEFT, padx=7, fill=X, expand=True)
        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(padx=16, pady=14, fill=X)
        lbl = tk.Label(inner, text=value,
                       font=("Segoe UI", 24, "bold"),
                       bg="transparent", fg="white")
        lbl.pack(anchor=W)
        tk.Label(inner, text=label,
                 font=("Segoe UI", 11, "bold"),
                 bg="transparent", fg="white").pack(anchor=W)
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

        self.tc  = tk.Canvas(card, bg=C["white"], highlightthickness=0)
        vsb      = tb.Scrollbar(card, orient=VERTICAL, command=self.tc.yview)
        self.tc.configure(yscrollcommand=vsb.set)
        self.tc.grid(row=0, column=0, sticky=NSEW)
        vsb.grid(row=0, column=1, sticky=NS)

        self.ti  = tk.Frame(self.tc, bg=C["white"])
        self._tcw = self.tc.create_window((0, 0), window=self.ti, anchor=NW)
        self.ti.bind("<Configure>",
                     lambda e: self.tc.configure(scrollregion=self.tc.bbox("all")))
        self.tc.bind("<Configure>",
                     lambda e: self.tc.itemconfig(self._tcw, width=e.width))
        self.tc.bind_all("<MouseWheel>",
                         lambda e: self.tc.yview_scroll(int(-1 * (e.delta / 120)), "units"))

    # ── Data ──────────────────────────────────────────────────────────────────

    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    def _load(self):
        try:
            db = self._get_db()
            self._orders       = db.get("saas_test_orders")            or []
            self._patients     = db.get("saas_patients")               or []
            self._tests        = db.get("saas_tests")                  or []
            self._components   = db.get("saas_test_components")        or []
            self._comp_cache   = {str(c["id"]): c for c in self._components}
            self._inventory    = db.get("saas_inventory_items")        or []
            self._inv_defaults = db.get("saas_test_inventory_defaults") or []
            self._order_usage  = db.get("saas_order_inventory_usage")  or []

            orgs       = db.get("saas_organizations") or []
            self._org  = orgs[0] if orgs else {}

        except Exception as e:
            print(f"[results] load error: {e}")

        self._update_stats()
        self._apply_filter()

    def _update_stats(self):
        today      = str(datetime.now().date())
        pending    = sum(1 for o in self._orders if o.get("status") == "Pending")
        collected  = sum(1 for o in self._orders if o.get("status") == "Collected")
        done_today = sum(1 for o in self._orders
                         if o.get("status") == "Completed"
                         and str(o.get("order_date", "")).startswith(today))

        self._s_awaiting.config(text=str(pending))
        self._s_collected.config(text=str(collected))
        self._s_completed.config(text=str(done_today))
        self._s_total.config(text=str(len(self._orders)))

    def _apply_filter(self):
        if not hasattr(self, "ti"):
            return
        rows = list(self._orders)
        q    = self.v_search.get().strip().lower() if hasattr(self, "v_search") else ""

        if self._filter_stat != "All":
            rows = [o for o in rows if o.get("status", "") == self._filter_stat]

        if q:
            pt_map = {str(p.get("id")): p.get("full_name", "") for p in self._patients}
            rows   = [o for o in rows
                      if q in pt_map.get(str(o.get("patient_id")), "").lower()
                      or q in str(o.get("id", "")).lower()]

        rows.sort(key=lambda o: o.get("order_date", ""), reverse=True)
        self._filtered = rows
        self._render_table()

    def _order_items(self, order_id):
        try:
            items = self._get_db().get("saas_result_items") or []
            return [r for r in items if str(r.get("order_id")) == str(order_id)]
        except Exception:
            return []

    def _progress(self, order_id):
        items  = self._order_items(order_id)
        total  = len(items)
        filled = sum(1 for i in items
                     if i.get("result_value") not in (None, "", "None"))
        return filled, total

    # ── Table Rendering ───────────────────────────────────────────────────────

    def _render_table(self):
        if not hasattr(self, "ti"):
            return
        for w in self.ti.winfo_children():
            w.destroy()

        if not self._filtered:
            empty = tk.Frame(self.ti, bg=C["white"])
            empty.pack(fill=BOTH, expand=True, pady=40)
            tk.Label(empty, text="🔬", font=("Segoe UI Emoji", 40),
                     bg=C["white"], fg=C["border"]).pack(pady=(20, 10))
            tk.Label(empty, text="No orders found.",
                     font=("Segoe UI", 10),
                     bg=C["white"], fg=C["hint"]).pack()
            return

        pt_map = {str(p.get("id")): p for p in self._patients}
        for i, o in enumerate(self._filtered):
            self._render_order_row(i, o, pt_map)

    def _render_order_row(self, idx, order, pt_map):
        try:
            oid = int(order.get("id", 0))
        except (ValueError, TypeError):
            oid = 0

        status  = order.get("status", "Pending")
        dt      = str(order.get("order_date", ""))[:16].replace("T", " ")
        patient = pt_map.get(str(order.get("patient_id")), {})
        name    = patient.get("full_name", "Unknown")
        bg      = C["white"] if idx % 2 == 0 else C["row_alt"]

        fg_s, bg_s, icon_s = STATUS_META.get(status, (C["sub"], C["row_alt"], "•"))
        fg_av, bg_av       = _avatar_color(name)
        filled, total      = self._progress(oid)
        pct                = (filled / total * 100) if total else 0

        row = tk.Frame(self.ti, bg=bg, cursor="hand2")
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        content = tk.Frame(row, bg=bg)
        content.pack(fill=X, padx=12, pady=8)

        av = tk.Canvas(content, width=42, height=42, bg=bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(8, 12))
        av.create_oval(2, 2, 40, 40, fill=bg_av, outline="")
        initials = "".join(x[0].upper() for x in (name or "?").split()[:2])
        av.create_text(21, 21, text=initials, font=("Segoe UI", 10, "bold"), fill=fg_av)

        nc = tk.Frame(content, bg=bg)
        nc.pack(side=LEFT, fill=X, expand=True)
        tk.Label(nc, text=name,
                 font=("Segoe UI", 11, "bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        tk.Label(nc, text=f"Order #{oid:04d}  ·  {dt}",
                 font=("Segoe UI", 9),
                 bg=bg, fg=C["sub"], anchor=W).pack(anchor=W)

        prog = tk.Frame(content, bg=bg, width=120)
        prog.pack(side=LEFT, padx=16)
        tk.Label(prog, text=f"{filled}/{total} Tests",
                 font=("Segoe UI", 9, "bold"),
                 bg=bg, fg=C["label"]).pack()
        pb_wrap = tk.Frame(prog, bg=C["border"], width=80, height=5)
        pb_wrap.pack(pady=(4, 0))
        pb_wrap.pack_propagate(False)
        pb_col  = C["accent"] if pct == 100 else (C["gold"] if pct > 0 else C["border"])
        tk.Frame(pb_wrap, bg=pb_col).place(relx=0, rely=0,
                                            relwidth=min(pct / 100, 1.0),
                                            relheight=1.0)

        tk.Label(content,
                 text=f"{icon_s} {status}",
                 font=("Segoe UI", 8, "bold"),
                 fg=fg_s, bg=bg_s,
                 padx=12, pady=6).pack(side=LEFT, padx=16)

        btn_text = "Enter Results →" if status in ("Pending", "Collected") else "View Results"
        btn_col  = C["accent"] if status in ("Pending", "Collected") else C["blue"]

        act = tk.Label(content, text=btn_text,
                       font=("Segoe UI", 9, "bold"),
                       bg=btn_col, fg=C["white"],
                       padx=16, pady=8, cursor="hand2")
        act.pack(side=RIGHT, padx=8)
        act.bind("<Button-1>", lambda e, o=order: self._open_entry(o))

        for w in [row, content, nc]:
            w.bind("<Button-1>", lambda e, o=order: self._open_entry(o))

        def _on(e, r=row, c=content, n=nc, p=prog, b=bg):
            for w in [r, c, n, p]:
                w.config(bg=C["row_hover"])
            for child in n.winfo_children():
                child.config(bg=C["row_hover"])
            for child in p.winfo_children():
                if isinstance(child, tk.Label):
                    child.config(bg=C["row_hover"])

        def _off(e, r=row, c=content, n=nc, p=prog, b=bg):
            for w in [r, c, n, p]:
                w.config(bg=b)
            for child in n.winfo_children():
                child.config(bg=b)
            for child in p.winfo_children():
                if isinstance(child, tk.Label):
                    child.config(bg=b)

        row.bind("<Enter>", _on);     row.bind("<Leave>", _off)
        content.bind("<Enter>", _on); content.bind("<Leave>", _off)

    def _open_entry(self, order):
        status = order.get("status", "Pending")
        editable_statuses = {"In Process", "Results Entered", "Verified"}
        if status != "Completed" and status not in editable_statuses:
            messagebox.showwarning(
                "Order Not Ready",
                "Results can only be entered after payment/authorization, sample "
                "receipt, and Start Test.\n\nCurrent status: " + str(status),
                parent=self.winfo_toplevel())
            return

        pt    = next((p for p in self._patients
                      if str(p.get("id")) == str(order.get("patient_id"))), {})
        items = self._order_items(order.get("id"))

        ResultsEntryDialog(
            parent       = self.winfo_toplevel(),
            order        = order,
            patient      = pt,
            db           = self._get_db(),
            items        = items,
            tests        = self._tests,
            comp_cache   = self._comp_cache,
            org          = self._org,
            inventory    = self._inventory,
            inv_defaults = self._inv_defaults,
            order_usage  = self._order_usage,
            on_update    = self._load,
        )
