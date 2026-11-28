"""
ui/tests.py
===========
Catalogue & Inventory Management.
- Manage Tests, Components, and linked Inventory defaults
- Manage dynamic Test Categories
- Manage Inventory Items (Stock, Reorder levels)
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from tkinter import ttk
from tkinter import messagebox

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
    "purple":     "#8B5CF6",
    "purple_lt":  "#F3EEFF",
    "pink":       "#EC4899",
    "pink_lt":    "#FDF2F8",
    "cyan":       "#06B6D4",
    "cyan_lt":    "#ECFEFF",
    "label":      "#0F172A",
    "sub":        "#475569",
    "hint":       "#94A3B8",
    "row_alt":    "#F8FAFC",
    "row_hover":  "#F0FDF8",
    "header_bg":  "#0F172A",
    "header_fg":  "#94A3B8",
    "input_br":   "#CBD5E0",
    "input_foc":  "#00C896",
    "error":      "#FF4757",
    "section_bg": "#F8FAFC",
}

DYNAMIC_COLORS = [
    (C["blue"],   C["blue_lt"]),
    (C["red"],    C["red_lt"]),
    (C["gold"],   C["gold_lt"]),
    (C["purple"], C["purple_lt"]),
    (C["cyan"],   C["cyan_lt"]),
    (C["accent"], C["accent_lt"]),
    (C["pink"],   C["pink_lt"]),
]

def get_cat_color(cat_id):
    if not cat_id:
        return (C["sub"], C["row_alt"])
    idx = int(cat_id) % len(DYNAMIC_COLORS)
    return DYNAMIC_COLORS[idx]


class TestsScreen(tk.Frame):

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db = db

        # Shared Data Caches
        self._categories   = []
        self._inventory    = []
        self._tests        = []
        self._components   = []
        self._inv_defaults = []

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build_topbar()
        self._build_tabs()

        # Containers for the 3 main views
        self.container_tests      = tk.Frame(self, bg=C["bg"])
        self.container_categories = tk.Frame(self, bg=C["bg"])
        self.container_inventory  = tk.Frame(self, bg=C["bg"])
        self.container_history    = tk.Frame(self, bg=C["bg"])

        # Build individual views
        self._build_tests_view()
        self._build_categories_view()
        self._build_inventory_view()
        self._build_history_view()

        # Initial Load & Show Tests
        self._load_all_data()
        self._switch_tab("Tests")

    def _get_db(self):
        if self._db:
            return self._db
        from data_service import db
        return db

    # ─────────────────────────────────────────────────────────────────────────────
    #  UTILITIES & HELPERS
    # ─────────────────────────────────────────────────────────────────────────────
    def _create_scrollable_area(self, parent):
        """Creates a safe, fully cross-platform scrollable canvas."""
        canvas = tk.Canvas(parent, bg=C["white"], highlightthickness=0)
        vsb    = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)

        inner_frame = tk.Frame(canvas, bg=C["white"])
        window_id   = canvas.create_window((0, 0), window=inner_frame, anchor="nw")

        def on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(e):
            canvas.itemconfig(window_id, width=e.width)

        inner_frame.bind("<Configure>", on_frame_configure)
        canvas.bind("<Configure>", on_canvas_configure)

        def _on_mousewheel(event):
            try:
                if sys.platform == "darwin":
                    canvas.yview_scroll(int(-1 * event.delta), "units")
                else:
                    canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except Exception:
                pass

        def _bind(event):
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            canvas.bind_all("<Button-4>", lambda e: canvas.yview_scroll(-1, "units"))
            canvas.bind_all("<Button-5>", lambda e: canvas.yview_scroll(1, "units"))

        def _unbind(event):
            canvas.unbind_all("<MouseWheel>")
            canvas.unbind_all("<Button-4>")
            canvas.unbind_all("<Button-5>")

        canvas.bind("<Enter>", _bind)
        canvas.bind("<Leave>", _unbind)

        return canvas, vsb, inner_frame

    # ─────────────────────────────────────────────────────────────────────────────
    #  DATA LOADING
    # ─────────────────────────────────────────────────────────────────────────────
    def _load_all_data(self):
        db = self._get_db()
        try:
            self._categories   = db.get("saas_test_categories")        or []
            self._inventory    = db.get("saas_inventory_items")         or []
            self._tests        = db.get("saas_tests")                   or []
            self._components   = db.get("saas_test_components")         or []
            self._inv_defaults = db.get("saas_test_inventory_defaults") or []
        except Exception as e:
            print(f"[TestsScreen] Data load error: {e}")

        self._refresh_tests_table()
        self._refresh_categories_table()
        self._refresh_inventory_table()
        self._refresh_history_table()
        self._build_test_filter_chips()

    def get_category_name(self, cat_id):
        for c in self._categories:
            if c.get("id") == cat_id:
                return c.get("name")
        return "Unknown"

    def get_inventory_name(self, inv_id):
        for i in self._inventory:
            if i.get("id") == inv_id:
                return f"{i.get('name')} ({i.get('unit')})"
        return "Unknown Item"

    # ─────────────────────────────────────────────────────────────────────────────
    #  HEADER & TABS
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, sticky=tk.EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=tk.X, padx=24, pady=14)

        tk.Label(inner, text="Catalogue & Inventory", font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=tk.W)
        tk.Label(inner, text="Manage laboratory tests, categories, and inventory consumables",
                 font=("Segoe UI", 9), bg=C["white"], fg=C["hint"]).pack(anchor=tk.W)

    def _build_tabs(self):
        self.tab_frame = tk.Frame(self, bg=C["white"], highlightbackground=C["border"], highlightthickness=1)
        self.tab_frame.grid(row=1, column=0, sticky=tk.EW)

        self.tab_btns = {}
        for tab_name in ["Tests", "Categories", "Inventory Items", "Inventory History"]:
            btn = tk.Button(
                self.tab_frame, text=tab_name, font=("Segoe UI", 10, "bold"),
                bg=C["white"], fg=C["sub"], relief=tk.FLAT, bd=0, padx=20, pady=8,
                cursor="hand2", command=lambda t=tab_name: self._switch_tab(t),
            )
            btn.pack(side=tk.LEFT)
            self.tab_btns[tab_name] = btn

    def _switch_tab(self, tab_name):
        for name, btn in self.tab_btns.items():
            if name == tab_name:
                btn.config(fg=C["accent"], bg=C["row_hover"])
            else:
                btn.config(fg=C["sub"], bg=C["white"])

        self.container_tests.grid_forget()
        self.container_categories.grid_forget()
        self.container_inventory.grid_forget()
        self.container_history.grid_forget()

        if tab_name == "Tests":
            self.container_tests.grid(row=2, column=0, sticky=tk.NSEW)
        elif tab_name == "Categories":
            self.container_categories.grid(row=2, column=0, sticky=tk.NSEW)
        elif tab_name == "Inventory Items":
            self.container_inventory.grid(row=2, column=0, sticky=tk.NSEW)
        elif tab_name == "Inventory History":
            self._refresh_history_table()
            self.container_history.grid(row=2, column=0, sticky=tk.NSEW)

    def _build_history_view(self):
        parent = self.container_history
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)
        header = tk.Frame(parent, bg=C["bg"])
        header.grid(row=0, column=0, sticky=tk.EW, padx=24, pady=14)
        tk.Label(
            header, text="Inventory Movement History",
            font=("Segoe UI", 13, "bold"), bg=C["bg"], fg=C["accent"],
        ).pack(side=tk.LEFT)
        tk.Label(
            header,
            text="Tracks stock added, adjusted and consumed by Lab and Dentistry.",
            font=("Segoe UI", 9), bg=C["bg"], fg=C["hint"],
        ).pack(side=tk.LEFT, padx=14)
        tk.Button(
            header, text="Refresh", command=self._refresh_history_table,
            bg=C["accent"], fg="white", relief=tk.FLAT, padx=14, pady=6,
        ).pack(side=tk.RIGHT)

        table = tk.Frame(parent, bg=C["white"])
        table.grid(row=1, column=0, sticky=tk.NSEW, padx=24, pady=(0, 18))
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        columns = ("time", "department", "item", "movement", "quantity",
                   "balance", "user", "reference")
        self.history_tree = ttk.Treeview(
            table, columns=columns, show="headings", selectmode="browse")
        for key, label, width, anchor in (
            ("time", "Date / Time", 145, tk.CENTER),
            ("department", "Department", 90, tk.CENTER),
            ("item", "Item", 190, tk.W),
            ("movement", "Movement", 90, tk.CENTER),
            ("quantity", "Quantity", 75, tk.CENTER),
            ("balance", "Balance", 75, tk.CENTER),
            ("user", "Recorded By", 130, tk.W),
            ("reference", "Reference / Notes", 180, tk.W),
        ):
            self.history_tree.heading(key, text=label)
            self.history_tree.column(
                key, width=width, anchor=anchor,
                stretch=key in ("item", "reference"))
        yscroll = ttk.Scrollbar(
            table, orient="vertical", command=self.history_tree.yview)
        xscroll = ttk.Scrollbar(
            table, orient="horizontal", command=self.history_tree.xview)
        self.history_tree.configure(
            yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.history_tree.grid(row=0, column=0, sticky=tk.NSEW)
        yscroll.grid(row=0, column=1, sticky=tk.NS)
        xscroll.grid(row=1, column=0, sticky=tk.EW)

    def _refresh_history_table(self):
        if not hasattr(self, "history_tree"):
            return
        self.history_tree.delete(*self.history_tree.get_children())
        db = self._get_db()
        movements = db.get("inventory_movements") or []
        staff = {str(row.get("id")): row.get("username", "System")
                 for row in (db.get("staff") or [])}
        lab_items = {str(row.get("id")): row.get("name", "Unknown")
                     for row in self._inventory}
        dental_items = {str(row.get("id")): row.get("name", "Unknown")
                        for row in (db.get("dental_drugs") or [])}
        for row in sorted(
            movements, key=lambda value: value.get("created_at", ""), reverse=True
        ):
            department = str(row.get("item_type") or "lab").title()
            item_map = dental_items if department.lower() == "dental" else lab_items
            reference = row.get("notes") or ""
            if row.get("reference_type") and row.get("reference_id"):
                reference = f"{row['reference_type'].title()} #{row['reference_id']}"
            self.history_tree.insert("", "end", values=(
                row.get("created_at", ""), department,
                item_map.get(str(row.get("item_id")), "Unknown"),
                str(row.get("movement_type", "")).replace("_", " ").title(),
                row.get("quantity", 0), row.get("balance_after", 0),
                staff.get(str(row.get("staff_id")), "System"), reference,
            ))

    # ─────────────────────────────────────────────────────────────────────────────
    #  VIEW 1: TESTS
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_tests_view(self):
        self.container_tests.columnconfigure(0, weight=1)
        self.container_tests.columnconfigure(1, weight=0)
        self.container_tests.rowconfigure(1, weight=1)

        # Filters Bar
        tb_frame = tk.Frame(self.container_tests, bg=C["bg"])
        tb_frame.grid(row=0, column=0, columnspan=2, sticky=tk.EW, padx=24, pady=14)

        sw = tk.Frame(tb_frame, bg=C["input_br"], padx=1, pady=1)
        sw.pack(side=tk.RIGHT)
        si = tk.Frame(sw, bg=C["white"])
        si.pack()
        tk.Label(si, text="🔍", bg=C["white"], fg=C["hint"], padx=8).pack(side=tk.LEFT)
        self.v_test_search = tk.StringVar()
        self.v_test_search.trace_add("write", lambda *a: self._refresh_tests_table())
        tk.Entry(si, textvariable=self.v_test_search, font=("Segoe UI", 10), bg=C["white"],
                 relief=tk.FLAT, bd=0, width=20).pack(side=tk.LEFT, ipady=6, padx=(0, 10))

        tk.Button(
            tb_frame, text="＋ New Test", font=("Segoe UI", 9, "bold"),
            bg=C["accent"], fg=C["white"], relief=tk.FLAT, padx=15, pady=6,
            cursor="hand2", command=self._open_test_form,
        ).pack(side=tk.RIGHT, padx=10)

        self.chips_frame = tk.Frame(tb_frame, bg=C["bg"])
        self.chips_frame.pack(side=tk.LEFT, fill=tk.X)
        self._test_filter_cat = None

        # Table Wrapper
        wrap = tk.Frame(self.container_tests, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=1, column=0, sticky=tk.NSEW, padx=24, pady=(0, 16))
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        self.tc_tests, vsb_tests, self.ti = self._create_scrollable_area(wrap)
        self.tc_tests.grid(row=0, column=0, sticky=tk.NSEW)
        vsb_tests.grid(row=0, column=1, sticky=tk.NS)

        self._build_test_form_panel()

    def _build_test_filter_chips(self):
        for w in self.chips_frame.winfo_children():
            w.destroy()

        btn_all = tk.Label(self.chips_frame, text="All", font=("Segoe UI", 8, "bold"),
                           bg=C["label"], fg=C["white"], padx=10, pady=5, cursor="hand2")
        btn_all.pack(side=tk.LEFT, padx=(0, 5))
        btn_all.bind("<Button-1>", lambda e: self._set_test_filter(None))

        for cat in self._categories:
            fg, bg = get_cat_color(cat.get("id"))
            btn = tk.Label(
                self.chips_frame, text=cat.get("name"), font=("Segoe UI", 8, "bold"),
                bg=C["white"], fg=C["sub"], padx=10, pady=5, cursor="hand2",
                highlightbackground=C["border"], highlightthickness=1,
            )
            btn.pack(side=tk.LEFT, padx=3)
            btn.bind("<Button-1>", lambda e, cid=cat.get("id"): self._set_test_filter(cid))

    def _set_test_filter(self, cat_id):
        self._test_filter_cat = cat_id
        self._refresh_tests_table()

    def _refresh_tests_table(self):
        if not hasattr(self, "ti"):
            return
        for w in self.ti.winfo_children():
            w.destroy()

        q    = self.v_test_search.get().lower()
        rows = self._tests

        if self._test_filter_cat:
            rows = [t for t in rows if t.get("category_id") == self._test_filter_cat]
        if q:
            rows = [t for t in rows if q in t.get("test_name", "").lower()]

        if not rows:
            tk.Label(self.ti, text="No tests found.", bg=C["white"], fg=C["hint"], pady=40).pack()
            return

        for idx, test in enumerate(rows):
            tid      = test.get("id")
            name     = test.get("test_name")
            cat_id   = test.get("category_id")
            cat_name = self.get_category_name(cat_id)
            price    = test.get("price", 0)

            bg             = C["white"] if idx % 2 == 0 else C["row_alt"]
            fg_cat, bg_cat = get_cat_color(cat_id)

            card = tk.Frame(self.ti, bg=bg)
            card.pack(fill=tk.X)
            tk.Frame(card, bg=C["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X)

            header = tk.Frame(card, bg=bg)
            header.pack(fill=tk.X, padx=15, pady=10)

            nc = tk.Frame(header, bg=bg)
            nc.pack(side=tk.LEFT, fill=tk.X, expand=True)
            tk.Label(nc, text=name, font=("Segoe UI", 10, "bold"), bg=bg, fg=C["label"]).pack(anchor=tk.W)
            tk.Label(nc, text=cat_name, font=("Segoe UI", 7, "bold"),
                     fg=fg_cat, bg=bg_cat, padx=6).pack(anchor=tk.W, pady=(2, 0))

            tk.Label(header, text=f"UGX {price:,.0f}" if price else "—",
                     font=("Segoe UI", 10, "bold"), bg=bg, fg=C["accent"]).pack(side=tk.LEFT, padx=15)

            act = tk.Frame(header, bg=bg)
            act.pack(side=tk.RIGHT)
            tk.Button(act, text="✎ Edit", bg=C["blue_lt"], fg=C["blue"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda t=test: self._open_test_form(t)).pack(side=tk.LEFT, padx=2)
            tk.Button(act, text="🗑", bg=C["red_lt"], fg=C["red"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda t=test: self._delete_test(t)).pack(side=tk.LEFT, padx=2)

    def _delete_test(self, test):
        if not messagebox.askyesno("Confirm", f"Delete test '{test.get('test_name')}'?"):
            return
        try:
            db  = self._get_db()
            tid = test.get("id")

            # Cascade: delete components and inventory defaults first
            for c in [x for x in self._components if x.get("test_id") == tid]:
                db.delete("saas_test_components", c.get("id"))
            for i in [x for x in self._inv_defaults if x.get("test_id") == tid]:
                db.delete("saas_test_inventory_defaults", i.get("id"))

            db.delete("saas_tests", tid)
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # --- Test Form Panel ---
    def _build_test_form_panel(self):
        self.fp_test = tk.Frame(self.container_tests, bg=C["white"],
                                highlightbackground=C["border"], highlightthickness=1, width=500)
        self.fp_test.grid_propagate(False)

        fh = tk.Frame(self.fp_test, bg=C["white"])
        fh.pack(fill=tk.X, padx=20, pady=15)
        self.v_test_ftitle = tk.StringVar(value="New Test")
        tk.Label(fh, textvariable=self.v_test_ftitle, font=("Georgia", 14, "bold"),
                 bg=C["white"]).pack(side=tk.LEFT)
        tk.Button(fh, text="✕", bg=C["white"], fg=C["hint"], relief=tk.FLAT,
                  cursor="hand2", command=self._close_test_form).pack(side=tk.RIGHT)

        tk.Frame(self.fp_test, bg=C["accent"], height=3).pack(fill=tk.X, padx=20)

        # Form scrollable body
        fc, fvsb, self.fb_test = self._create_scrollable_area(self.fp_test)
        fc.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(20, 0), pady=(10, 0))
        fvsb.pack(side=tk.RIGHT, fill=tk.Y, pady=(10, 0))

        # Basic Info
        self.vt_id    = None
        self.vt_name  = tk.StringVar()
        self.vt_price = tk.StringVar()

        self._section_lbl(self.fb_test, "🔬 Test Details")
        self._entry_field(self.fb_test, "Test Name *", self.vt_name)

        # Category Dropdown
        tk.Label(self.fb_test, text="Category *", font=("Segoe UI", 8, "bold"),
                 bg=C["white"]).pack(anchor=tk.W, pady=(5, 0))
        self.cb_test_cat = ttk.Combobox(self.fb_test, state="readonly", font=("Segoe UI", 9))
        self.cb_test_cat.pack(fill=tk.X, pady=(2, 10))

        self._entry_field(self.fb_test, "Price (UGX)", self.vt_price)

        # Components
        self._section_lbl(self.fb_test, "🧪 Components")
        self.frame_t_comps = tk.Frame(self.fb_test, bg=C["white"])
        self.frame_t_comps.pack(fill=tk.X, pady=5)
        tk.Button(self.fb_test, text="＋ Add Component", bg=C["blue_lt"], fg=C["blue"],
                  relief=tk.FLAT, command=self._add_comp_row).pack(fill=tk.X, pady=5)

        # Inventory Links
        self._section_lbl(self.fb_test, "📦 Inventory Used (per test)")
        self.frame_t_inv = tk.Frame(self.fb_test, bg=C["white"])
        self.frame_t_inv.pack(fill=tk.X, pady=5)
        tk.Button(self.fb_test, text="＋ Add Inventory Item", bg=C["gold_lt"], fg=C["gold"],
                  relief=tk.FLAT, command=self._add_inv_row).pack(fill=tk.X, pady=5)

        # Save
        tk.Button(self.fb_test, text="Save Test", font=("Segoe UI", 10, "bold"),
                  bg=C["accent"], fg=C["white"], relief=tk.FLAT, pady=10,
                  command=self._save_test).pack(fill=tk.X, pady=20)

    def _section_lbl(self, parent, text):
        tk.Label(parent, text=text, font=("Segoe UI", 9, "bold"),
                 bg=C["section_bg"], fg=C["sub"], anchor=tk.W,
                 padx=10, pady=5).pack(fill=tk.X, pady=(15, 5))

    def _entry_field(self, parent, label, var):
        tk.Label(parent, text=label, font=("Segoe UI", 8, "bold"),
                 bg=C["white"]).pack(anchor=tk.W, pady=(5, 0))
        tk.Entry(parent, textvariable=var, font=("Segoe UI", 10),
                 bg=C["row_alt"], relief=tk.FLAT).pack(fill=tk.X, ipady=6, pady=(2, 5))

    def _add_comp_row(self, name="", unit="", rmin="", rmax=""):
        row = tk.Frame(self.frame_t_comps, bg=C["row_alt"],
                       highlightbackground=C["border"], highlightthickness=1)
        row.pack(fill=tk.X, pady=3, ipady=4)

        v_name = tk.StringVar(value=name)
        v_unit = tk.StringVar(value=unit)
        v_min  = tk.StringVar(value=str(rmin) if rmin not in (None, "") else "")
        v_max  = tk.StringVar(value=str(rmax) if rmax not in (None, "") else "")

        top = tk.Frame(row, bg=C["row_alt"])
        top.pack(fill=tk.X, padx=5, pady=2)
        tk.Entry(top, textvariable=v_name, width=20, font=("Segoe UI", 9)).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(top, text="✕", bg=C["red_lt"], fg=C["red"], relief=tk.FLAT,
                  command=row.destroy).pack(side=tk.RIGHT)

        bot = tk.Frame(row, bg=C["row_alt"])
        bot.pack(fill=tk.X, padx=5, pady=2)
        tk.Label(bot, text="Unit:", bg=C["row_alt"], font=("Segoe UI", 7)).pack(side=tk.LEFT)
        tk.Entry(bot, textvariable=v_unit, width=8, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)
        tk.Label(bot, text="Min:", bg=C["row_alt"], font=("Segoe UI", 7)).pack(side=tk.LEFT)
        tk.Entry(bot, textvariable=v_min, width=6, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)
        tk.Label(bot, text="Max:", bg=C["row_alt"], font=("Segoe UI", 7)).pack(side=tk.LEFT)
        tk.Entry(bot, textvariable=v_max, width=6, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)

        self._comp_vars.append((v_name, v_unit, v_min, v_max, row))

    def _add_inv_row(self, inv_id=None, qty=1):
        row = tk.Frame(self.frame_t_inv, bg=C["row_alt"],
                       highlightbackground=C["border"], highlightthickness=1)
        row.pack(fill=tk.X, pady=3, ipady=4, padx=5)

        cb = ttk.Combobox(row, state="readonly", font=("Segoe UI", 9), width=25)
        cb['values'] = [f"{i['name']} ({i['unit']})" for i in self._inventory]
        cb.pack(side=tk.LEFT, padx=5, pady=5)

        selected = False
        if inv_id:
            for idx, inv in enumerate(self._inventory):
                if inv.get("id") == inv_id:
                    cb.current(idx)
                    selected = True
                    break
        if not selected and self._inventory:
            # New (non-edit) row — default to the first item so the combobox
            # shows something immediately instead of looking blank/empty,
            # even though cb['values'] was always populated correctly.
            cb.current(0)

        tk.Label(row, text="Qty:", bg=C["row_alt"], font=("Segoe UI", 8)).pack(side=tk.LEFT)
        v_qty = tk.StringVar(value=str(qty))
        tk.Entry(row, textvariable=v_qty, width=5, font=("Segoe UI", 9)).pack(side=tk.LEFT, padx=5)
        tk.Button(row, text="✕", bg=C["red_lt"], fg=C["red"], relief=tk.FLAT,
                  command=row.destroy).pack(side=tk.RIGHT, padx=5)

        self._inv_vars.append((cb, v_qty, row))

    def _open_test_form(self, test=None):
        self._comp_vars = []
        self._inv_vars  = []
        for w in self.frame_t_comps.winfo_children(): w.destroy()
        for w in self.frame_t_inv.winfo_children():   w.destroy()

        self.cb_test_cat['values'] = [c.get("name") for c in self._categories]

        if test:
            self.vt_id = test.get("id")
            self.v_test_ftitle.set("Edit Test")
            self.vt_name.set(test.get("test_name", ""))
            self.vt_price.set(str(test.get("price", "")))

            cat_name = self.get_category_name(test.get("category_id"))
            if cat_name in self.cb_test_cat['values']:
                self.cb_test_cat.set(cat_name)

            for c in [x for x in self._components if x.get("test_id") == self.vt_id]:
                self._add_comp_row(c.get("component_name"), c.get("unit"),
                                   c.get("reference_min"), c.get("reference_max"))

            for i in [x for x in self._inv_defaults if x.get("test_id") == self.vt_id]:
                self._add_inv_row(i.get("inventory_item_id"), i.get("quantity_used"))
        else:
            self.vt_id = None
            self.v_test_ftitle.set("New Test")
            self.vt_name.set("")
            self.vt_price.set("")
            if self._categories:
                self.cb_test_cat.current(0)
            self._add_comp_row()

        self.fp_test.grid(row=1, column=1, sticky=tk.NS, padx=(10, 24), pady=(0, 16))

    def _close_test_form(self):
        self.fp_test.grid_forget()

    def _save_test(self):
        name     = self.vt_name.get().strip()
        cat_name = self.cb_test_cat.get()
        if not name or not cat_name:
            messagebox.showerror("Validation", "Test Name and Category are required.")
            return

        cat_id = next((c.get("id") for c in self._categories if c.get("name") == cat_name), None)
        try:
            price = float(self.vt_price.get().strip() or 0)
        except Exception:
            price = 0

        # Gather Components
        valid_comps = []
        for vn, vu, vmin, vmax, row in self._comp_vars:
            if not row.winfo_exists():
                continue
            cname = vn.get().strip()
            if not cname:
                continue
            valid_comps.append({
                "component_name": cname,
                "unit":           vu.get().strip() or None,
                "reference_min":  float(vmin.get()) if vmin.get() else None,
                "reference_max":  float(vmax.get()) if vmax.get() else None,
            })

        # Gather Inventory Links
        valid_invs = []
        for cb, vqty, row in self._inv_vars:
            if not row.winfo_exists() or cb.current() < 0:
                continue
            inv_id = self._inventory[cb.current()].get("id")
            try:
                qty = float(vqty.get())
            except Exception:
                qty = 1
            valid_invs.append({"inventory_item_id": inv_id, "quantity_used": qty})

        payload = {"test_name": name, "category_id": cat_id, "price": price}
        db      = self._get_db()

        try:
            if self.vt_id:
                db.put("saas_tests", self.vt_id, payload)
                test_id = self.vt_id
                # Wipe old comps & invs before re-saving
                for c in [x for x in self._components if x.get("test_id") == test_id]:
                    db.delete("saas_test_components", c.get("id"))
                for i in [x for x in self._inv_defaults if x.get("test_id") == test_id]:
                    db.delete("saas_test_inventory_defaults", i.get("id"))
            else:
                new_t   = db.post("saas_tests", payload)
                test_id = new_t.get("id")

            for c in valid_comps:
                db.post("saas_test_components", {**c, "test_id": test_id})
            for i in valid_invs:
                db.post("saas_test_inventory_defaults", {**i, "test_id": test_id})

            self._close_test_form()
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ─────────────────────────────────────────────────────────────────────────────
    #  VIEW 2: CATEGORIES
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_categories_view(self):
        self.container_categories.columnconfigure(0, weight=1)
        self.container_categories.columnconfigure(1, weight=0)
        self.container_categories.rowconfigure(0, weight=1)

        # Table Wrapper
        wrap = tk.Frame(self.container_categories, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=0, column=0, sticky=tk.NSEW, padx=24, pady=24)

        # Header
        th = tk.Frame(wrap, bg=C["header_bg"])
        th.pack(fill=tk.X, side=tk.TOP)
        tk.Label(th, text="CATEGORY NAME", font=("Segoe UI", 8, "bold"),
                 bg=C["header_bg"], fg=C["header_fg"], width=25, anchor=tk.W).pack(
                 side=tk.LEFT, padx=15, pady=8)
        tk.Label(th, text="DESCRIPTION", font=("Segoe UI", 8, "bold"),
                 bg=C["header_bg"], fg=C["header_fg"], anchor=tk.W).pack(
                 side=tk.LEFT, fill=tk.X, expand=True)

        # Body
        body = tk.Frame(wrap, bg=C["white"])
        body.pack(fill=tk.BOTH, expand=True)

        self.tc_cat_canvas, vsb_cat, self.tc_cat = self._create_scrollable_area(body)
        self.tc_cat_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb_cat.pack(side=tk.RIGHT, fill=tk.Y)

        self._build_cat_form_panel()

    def _refresh_categories_table(self):
        if not hasattr(self, "tc_cat"):
            return
        for w in self.tc_cat.winfo_children():
            w.destroy()

        for idx, cat in enumerate(self._categories):
            bg  = C["white"] if idx % 2 == 0 else C["row_alt"]
            row = tk.Frame(self.tc_cat, bg=bg)
            row.pack(fill=tk.X)
            tk.Frame(row, bg=C["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X)

            tk.Label(row, text=cat.get("name"), font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=C["label"], width=25, anchor=tk.W).pack(
                     side=tk.LEFT, padx=15, pady=10)
            tk.Label(row, text=cat.get("description", "") or "—", font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True)

            act = tk.Frame(row, bg=bg)
            act.pack(side=tk.RIGHT, padx=10)
            tk.Button(act, text="✎", bg=C["blue_lt"], fg=C["blue"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda c=cat: self._open_cat_form(c)).pack(side=tk.LEFT, padx=2)
            tk.Button(act, text="🗑", bg=C["red_lt"], fg=C["red"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda c=cat: self._delete_cat(c)).pack(side=tk.LEFT, padx=2)

    def _delete_cat(self, cat):
        cat_name  = cat.get("name")
        cat_id    = cat.get("id")
        linked_tests = [t for t in self._tests if t.get("category_id") == cat_id]

        # Warn user if tests will also be deleted
        if linked_tests:
            n   = len(linked_tests)
            msg = (
                f"Delete category '{cat_name}'?\n\n"
                f"This will also permanently delete {n} linked test(s) "
                f"and all their components and inventory links."
            )
        else:
            msg = f"Delete category '{cat_name}'?"

        if not messagebox.askyesno("Confirm Delete", msg):
            return

        try:
            db = self._get_db()

            for test in linked_tests:
                tid = test.get("id")

                # Delete test's components first
                for c in [x for x in self._components if x.get("test_id") == tid]:
                    db.delete("saas_test_components", c.get("id"))

                # Delete test's inventory defaults
                for i in [x for x in self._inv_defaults if x.get("test_id") == tid]:
                    db.delete("saas_test_inventory_defaults", i.get("id"))

                # Now delete the test itself
                db.delete("saas_tests", tid)

            # Finally delete the category
            db.delete("saas_test_categories", cat_id)
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _build_cat_form_panel(self):
        self.fp_cat = tk.Frame(self.container_categories, bg=C["white"],
                               highlightbackground=C["border"], highlightthickness=1, width=350)
        self.fp_cat.grid_propagate(False)

        fh = tk.Frame(self.fp_cat, bg=C["white"])
        fh.pack(fill=tk.X, padx=20, pady=15)
        self.v_cat_ftitle = tk.StringVar(value="New Category")
        tk.Label(fh, textvariable=self.v_cat_ftitle, font=("Georgia", 14, "bold"),
                 bg=C["white"]).pack(side=tk.LEFT)

        self.vc_id   = None
        self.vc_name = tk.StringVar()
        self.vc_desc = tk.StringVar()

        self._entry_field(self.fp_cat, "Category Name *", self.vc_name)
        self._entry_field(self.fp_cat, "Description", self.vc_desc)

        tk.Button(self.fp_cat, text="Save Category", font=("Segoe UI", 10, "bold"),
                  bg=C["accent"], fg=C["white"], relief=tk.FLAT, pady=8,
                  command=self._save_cat).pack(fill=tk.X, padx=20, pady=20)
        tk.Button(self.fp_cat, text="Cancel", bg=C["white"], fg=C["hint"],
                  relief=tk.FLAT, command=self._close_cat_form).pack(fill=tk.X, padx=20)

        # Add button
        tk.Button(
            self.container_categories, text="＋ New Category", font=("Segoe UI", 9, "bold"),
            bg=C["accent"], fg=C["white"], relief=tk.FLAT, padx=15, pady=6,
            cursor="hand2", command=self._open_cat_form,
        ).grid(row=0, column=0, sticky=tk.NE, padx=24, pady=(10, 0))

    def _open_cat_form(self, cat=None):
        if cat:
            self.vc_id = cat.get("id")
            self.v_cat_ftitle.set("Edit Category")
            self.vc_name.set(cat.get("name", ""))
            self.vc_desc.set(cat.get("description", ""))
        else:
            self.vc_id = None
            self.v_cat_ftitle.set("New Category")
            self.vc_name.set("")
            self.vc_desc.set("")
        self.fp_cat.grid(row=0, column=1, sticky=tk.NS, padx=(0, 24), pady=24)

    def _close_cat_form(self):
        self.fp_cat.grid_forget()

    def _save_cat(self):
        name = self.vc_name.get().strip()
        if not name:
            messagebox.showerror("Validation", "Name is required.")
            return
        payload = {"name": name, "description": self.vc_desc.get().strip()}
        try:
            if self.vc_id:
                self._get_db().put("saas_test_categories", self.vc_id, payload)
            else:
                self._get_db().post("saas_test_categories", payload)
            self._close_cat_form()
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ─────────────────────────────────────────────────────────────────────────────
    #  VIEW 3: INVENTORY
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_inventory_view(self):
        self.container_inventory.columnconfigure(0, weight=1)
        self.container_inventory.columnconfigure(1, weight=0)
        self.container_inventory.rowconfigure(0, weight=1)

        # Table Wrapper
        wrap = tk.Frame(self.container_inventory, bg=C["white"],
                        highlightbackground=C["border"], highlightthickness=1)
        wrap.grid(row=0, column=0, sticky=tk.NSEW, padx=24, pady=24)

        # Header
        th   = tk.Frame(wrap, bg=C["header_bg"])
        th.pack(fill=tk.X, side=tk.TOP)
        cols = [("ITEM NAME", 200), ("UNIT", 80), ("IN STOCK", 80), ("UNIT COST", 100)]
        for title, w in cols:
            tk.Label(th, text=title, font=("Segoe UI", 8, "bold"),
                     bg=C["header_bg"], fg=C["header_fg"], width=w // 8, anchor=tk.W).pack(
                     side=tk.LEFT, padx=10, pady=8)

        # Body
        body = tk.Frame(wrap, bg=C["white"])
        body.pack(fill=tk.BOTH, expand=True)

        self.tc_inv_canvas, vsb_inv, self.tc_inv = self._create_scrollable_area(body)
        self.tc_inv_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb_inv.pack(side=tk.RIGHT, fill=tk.Y)

        self._build_inv_form_panel()

    def _refresh_inventory_table(self):
        if not hasattr(self, "tc_inv"):
            return
        for w in self.tc_inv.winfo_children():
            w.destroy()

        for idx, inv in enumerate(self._inventory):
            bg      = C["white"] if idx % 2 == 0 else C["row_alt"]
            row     = tk.Frame(self.tc_inv, bg=bg)
            row.pack(fill=tk.X)
            tk.Frame(row, bg=C["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X)

            stk       = float(inv.get("quantity_in_stock", 0))
            reorder   = float(inv.get("reorder_level", 0))
            stk_color = C["error"] if stk <= reorder else C["label"]

            tk.Label(row, text=inv.get("name"), font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=C["label"], width=200 // 8, anchor=tk.W).pack(side=tk.LEFT, padx=10, pady=10)
            tk.Label(row, text=inv.get("unit"), font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], width=80 // 8, anchor=tk.W).pack(side=tk.LEFT, padx=10)
            tk.Label(row, text=f"{stk:g}", font=("Segoe UI", 9, "bold"),
                     bg=bg, fg=stk_color, width=80 // 8, anchor=tk.W).pack(side=tk.LEFT, padx=10)
            tk.Label(row, text=f"{inv.get('unit_cost', 0):,.0f}", font=("Segoe UI", 9),
                     bg=bg, fg=C["sub"], width=100 // 8, anchor=tk.W).pack(side=tk.LEFT, padx=10)

            act = tk.Frame(row, bg=bg)
            act.pack(side=tk.RIGHT, padx=10)
            tk.Button(act, text="✎", bg=C["blue_lt"], fg=C["blue"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda i=inv: self._open_inv_form(i)).pack(side=tk.LEFT, padx=2)
            tk.Button(act, text="🗑", bg=C["red_lt"], fg=C["red"], relief=tk.FLAT, bd=0,
                      cursor="hand2", command=lambda i=inv: self._delete_inv(i)).pack(side=tk.LEFT, padx=2)

    def _delete_inv(self, inv):
        if not messagebox.askyesno("Confirm", f"Delete inventory item '{inv.get('name')}'?"):
            return
        try:
            self._get_db().delete("saas_inventory_items", inv.get("id"))
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _build_inv_form_panel(self):
        self.fp_inv = tk.Frame(self.container_inventory, bg=C["white"],
                               highlightbackground=C["border"], highlightthickness=1, width=350)
        self.fp_inv.grid_propagate(False)

        fh = tk.Frame(self.fp_inv, bg=C["white"])
        fh.pack(fill=tk.X, padx=20, pady=15)
        self.v_inv_ftitle = tk.StringVar(value="New Item")
        tk.Label(fh, textvariable=self.v_inv_ftitle, font=("Georgia", 14, "bold"),
                 bg=C["white"]).pack(side=tk.LEFT)

        self.vi_id      = None
        self.vi_name    = tk.StringVar()
        self.vi_unit    = tk.StringVar()
        self.vi_cost    = tk.StringVar()
        self.vi_stock   = tk.StringVar()
        self.vi_reorder = tk.StringVar()

        self._entry_field(self.fp_inv, "Item Name *", self.vi_name)
        self._entry_field(self.fp_inv, "Unit (e.g. kit, ml, swab) *", self.vi_unit)
        self._entry_field(self.fp_inv, "Unit Cost (UGX)", self.vi_cost)

        cols = tk.Frame(self.fp_inv, bg=C["white"])
        cols.pack(fill=tk.X, padx=20, pady=5)
        c1 = tk.Frame(cols, bg=C["white"])
        c1.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))
        c2 = tk.Frame(cols, bg=C["white"])
        c2.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(5, 0))

        tk.Label(c1, text="Current Stock", font=("Segoe UI", 8, "bold"), bg=C["white"]).pack(anchor=tk.W)
        tk.Entry(c1, textvariable=self.vi_stock, font=("Segoe UI", 10),
                 bg=C["row_alt"], relief=tk.FLAT).pack(fill=tk.X, ipady=6, pady=2)

        tk.Label(c2, text="Reorder Lvl", font=("Segoe UI", 8, "bold"), bg=C["white"]).pack(anchor=tk.W)
        tk.Entry(c2, textvariable=self.vi_reorder, font=("Segoe UI", 10),
                 bg=C["row_alt"], relief=tk.FLAT).pack(fill=tk.X, ipady=6, pady=2)

        tk.Button(self.fp_inv, text="Save Item", font=("Segoe UI", 10, "bold"),
                  bg=C["accent"], fg=C["white"], relief=tk.FLAT, pady=8,
                  command=self._save_inv).pack(fill=tk.X, padx=20, pady=20)
        tk.Button(self.fp_inv, text="Cancel", bg=C["white"], fg=C["hint"],
                  relief=tk.FLAT, command=self._close_inv_form).pack(fill=tk.X, padx=20)

        # Add button
        tk.Button(
            self.container_inventory, text="＋ New Item", font=("Segoe UI", 9, "bold"),
            bg=C["accent"], fg=C["white"], relief=tk.FLAT, padx=15, pady=6,
            cursor="hand2", command=self._open_inv_form,
        ).grid(row=0, column=0, sticky=tk.NE, padx=24, pady=(10, 0))

    def _open_inv_form(self, inv=None):
        if inv:
            self.vi_id = inv.get("id")
            self.v_inv_ftitle.set("Edit Item")
            self.vi_name.set(inv.get("name", ""))
            self.vi_unit.set(inv.get("unit", ""))
            self.vi_cost.set(str(inv.get("unit_cost", "")))
            self.vi_stock.set(str(inv.get("quantity_in_stock", "")))
            self.vi_reorder.set(str(inv.get("reorder_level", "")))
        else:
            self.vi_id = None
            self.v_inv_ftitle.set("New Item")
            self.vi_name.set("")
            self.vi_unit.set("")
            self.vi_cost.set("0")
            self.vi_stock.set("0")
            self.vi_reorder.set("0")
        self.fp_inv.grid(row=0, column=1, sticky=tk.NS, padx=(0, 24), pady=24)

    def _close_inv_form(self):
        self.fp_inv.grid_forget()

    def _save_inv(self):
        name = self.vi_name.get().strip()
        unit = self.vi_unit.get().strip()
        if not name or not unit:
            messagebox.showerror("Validation", "Name and Unit are required.")
            return

        def safe_flt(val):
            try:
                return float(val)
            except Exception:
                return 0.0

        payload = {
            "name":               name,
            "unit":               unit,
            "unit_cost":          safe_flt(self.vi_cost.get()),
            "quantity_in_stock":  safe_flt(self.vi_stock.get()),
            "reorder_level":      safe_flt(self.vi_reorder.get()),
        }
        try:
            if self.vi_id:
                self._get_db().put("saas_inventory_items", self.vi_id, payload)
            else:
                self._get_db().post("saas_inventory_items", payload)
            self._close_inv_form()
            self._load_all_data()
        except Exception as e:
            messagebox.showerror("Error", str(e))
