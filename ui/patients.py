"""
ui/patients.py
==============
Patient Registration & Management.
Fields: name, age, gender, phone, NIN/passport,
        weight, address, next of kin + contact, photo.
Features: live search table, slide-in form, stats bar,
          avatar initials, phone uniqueness check.
"""

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ui import ctk_compat as tk
from ui import hybrid_widgets as tb
import customtkinter as ctk
from ttkbootstrap.constants import *
from tkinter import messagebox, filedialog
from datetime import date

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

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
    "nav_bg":     "#F1F5F9",
    "section_bg": "#F8FAFC",
}

AVATAR_COLORS = [
    ("#0066FF","#EBF2FF"), ("#00C896","#E6FAF4"),
    ("#FF6B6B","#FFF0F0"), ("#FFB800","#FFFBEB"),
    ("#8B5CF6","#F3EEFF"), ("#EC4899","#FDF2F8"),
    ("#06B6D4","#ECFEFF"), ("#F97316","#FFF7ED"),
]
GENDERS = ["Male", "Female", "Other"]
ID_TYPES = ["NIN", "Passport", "Driving Licence", "Other"]


def _avatar_color(name):
    idx = sum(ord(c) for c in (name or "?")) % len(AVATAR_COLORS)
    return AVATAR_COLORS[idx]


class PatientsScreen(tk.Frame):

    COLS = [
        ("",          34,  CENTER),
        ("Patient",   190, W),
        ("Age/Gender",110, CENTER),
        ("Phone",     130, W),
        ("NIN/ID",    120, W),
        ("Registered",100, CENTER),
        ("Actions",    90, CENTER),
    ]

    def __init__(self, master, db=None):
        super().__init__(master, bg=C["bg"])
        self._db          = db
        self._all_rows    = []
        self._filtered    = []
        self._edit_id     = None
        self._photo_path  = None
        self._photo_img   = None   # keep PIL reference

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=0)
        self.rowconfigure(2, weight=1)

        self._build()
        self._load()

    # ─────────────────────────────────────────────────────────────────────────────
    #  TOP BAR
    # ─────────────────────────────────────────────────────────────────────────────
    def _build(self):
        self._build_topbar()
        self._build_stats()
        self._build_table_area()
        self._build_form_panel()

    def _build_topbar(self):
        top = tk.Frame(self, bg=C["white"],
                       highlightbackground=C["border"], highlightthickness=1)
        top.grid(row=0, column=0, columnspan=2, sticky=EW)

        inner = tk.Frame(top, bg=C["white"])
        inner.pack(fill=X, padx=24, pady=14)

        left = tk.Frame(inner, bg=C["white"])
        left.pack(side=LEFT)
        tk.Label(left, text="Patient Registration",
                 font=("Georgia", 17, "bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(left, text="Search, add and manage patient records",
                 font=("Segoe UI", 9),
                 bg=C["white"], fg=C["hint"]).pack(anchor=W)

        right = tk.Frame(inner, bg=C["white"])
        right.pack(side=RIGHT)

        # Search
        sw = tk.Frame(right, bg=C["input_br"], padx=1, pady=1)
        sw.pack(side=LEFT, padx=(0,12))
        si = tk.Frame(sw, bg=C["white"])
        si.pack()
        tk.Label(si, text="🔍", font=("Segoe UI Emoji",10),
                 bg=C["white"], fg=C["hint"], padx=8).pack(side=LEFT)
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._search())
        tk.Entry(si, textvariable=self.v_search,
                 font=("Segoe UI",10), bg=C["white"], fg=C["label"],
                 relief=FLAT, bd=0, width=22,
                 insertwidth=2).pack(side=LEFT, ipady=8, padx=(0,10))

        # Add button
        self.add_btn = tk.Button(
            right, text="＋  New Patient",
            font=("Segoe UI",10,"bold"),
            bg=C["accent"], fg=C["white"],
            activebackground=C["accent_dk"],
            activeforeground=C["white"],
            relief=FLAT, bd=0, padx=18, pady=9,
            cursor="hand2", command=self._open_add
        )
        self.add_btn.pack(side=LEFT)
        self.add_btn.bind("<Enter>",
                          lambda e: self.add_btn.config(bg=C["accent_dk"]))
        self.add_btn.bind("<Leave>",
                          lambda e: self.add_btn.config(bg=C["accent"]))

    # ─────────────────────────────────────────────────────────────────────────────
    #  STATS
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_stats(self):
        bar = tk.Frame(self, bg=C["bg"])
        bar.grid(row=1, column=0, sticky=EW, padx=24, pady=(14,0))

        self._s_total  = self._stat(bar,"Total Patients","0",C["accent"],C["accent_lt"])
        self._s_today  = self._stat(bar,"Today","0",C["blue"],C["blue_lt"])
        self._s_male   = self._stat(bar,"Male","0","#8B5CF6","#F3EEFF")
        self._s_female = self._stat(bar,"Female","0","#EC4899","#FDF2F8")

    def _stat(self, parent, label, value, fg, bg):
        card = tk.Frame(parent, bg=fg, corner_radius=14)
        card.pack(side=LEFT, padx=7, fill=X, expand=True)
        inner = tk.Frame(card, bg="transparent", corner_radius=0)
        inner.pack(fill=X, padx=16, pady=14)
        lbl = tk.Label(inner, text=value,
                       font=("Segoe UI",24,"bold"), bg="transparent", fg="white")
        lbl.pack(anchor=W)
        tk.Label(inner, text=label,
                 font=("Segoe UI",11,"bold"), bg="transparent", fg="white").pack(anchor=W)
        return lbl

    # ─────────────────────────────────────────────────────────────────────────────
    #  TABLE
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_table_area(self):
        wrap = tk.Frame(self, bg=C["bg"])
        wrap.grid(row=2, column=0, sticky=NSEW, padx=24, pady=16)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(1, weight=1)

        # Headers
        hdr = tk.Frame(wrap, bg=C["header_bg"])
        hdr.grid(row=0, column=0, sticky=EW)
        for i, (title, w, anchor) in enumerate(self.COLS):
            tk.Label(hdr, text=title.upper(),
                     font=("Segoe UI",7,"bold"),
                     bg=C["header_bg"], fg=C["header_fg"],
                     width=w//7, anchor=anchor,
                     padx=10, pady=10).grid(row=0, column=i, sticky=EW)
            hdr.columnconfigure(i, weight=1 if i==1 else 0)

        # Canvas + scrollbar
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
        self._tcw = self.tc.create_window((0,0), window=self.ti, anchor=NW)
        self.ti.bind("<Configure>", lambda e:
            self.tc.configure(scrollregion=self.tc.bbox("all")))
        self.tc.bind("<Configure>", lambda e:
            self.tc.itemconfig(self._tcw, width=e.width))
        self.tc.bind_all("<MouseWheel>", lambda e:
            self.tc.yview_scroll(int(-1*(e.delta/120)),"units"))

    # ─────────────────────────────────────────────────────────────────────────────
    #  FORM PANEL
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_form_panel(self):
        self.form_panel = tk.Frame(
            self, bg=C["white"],
            highlightbackground=C["border"], highlightthickness=1,
            width=400
        )
        self.form_panel.grid_propagate(False)

        inner = tk.Frame(self.form_panel, bg=C["white"])
        inner.pack(fill=BOTH, expand=True)

        # ── Header ────────────────────────────────────────────────────────
        fh = tk.Frame(inner, bg=C["white"])
        fh.pack(fill=X, padx=24, pady=(18,0))

        self.v_form_title = tk.StringVar(value="New Patient")
        tk.Label(fh, textvariable=self.v_form_title,
                 font=("Georgia",15,"bold"),
                 bg=C["white"], fg=C["label"]).pack(side=LEFT)
        tk.Button(fh, text="✕",
                  font=("Segoe UI",12), bg=C["white"], fg=C["hint"],
                  activebackground=C["border"],
                  relief=FLAT, bd=0, cursor="hand2",
                  command=self._close_form).pack(side=RIGHT)

        tk.Frame(inner, bg=C["accent"], height=3).pack(fill=X, padx=24, pady=(8,0))

        # ── Scrollable form ───────────────────────────────────────────────
        fc = tk.Canvas(inner, bg=C["white"], highlightthickness=0)
        fvsb = tb.Scrollbar(inner, orient=VERTICAL, command=fc.yview)
        fc.configure(yscrollcommand=fvsb.set)
        fc.pack(side=LEFT, fill=BOTH, expand=True, padx=(24,0), pady=(12,0))
        fvsb.pack(side=RIGHT, fill=Y, pady=(12,0))

        self.fb = tk.Frame(fc, bg=C["white"])
        fw = fc.create_window((0,0), window=self.fb, anchor=NW)
        self.fb.bind("<Configure>", lambda e:
            fc.configure(scrollregion=fc.bbox("all")))
        fc.bind("<Configure>", lambda e:
            fc.itemconfig(fw, width=e.width))

        # ── StringVars ────────────────────────────────────────────────────
        self.v_name     = tk.StringVar()
        self.v_age      = tk.StringVar()
        self.v_gender   = tk.StringVar(value=GENDERS[0])
        self.v_phone    = tk.StringVar()
        self.v_id_type  = tk.StringVar(value=ID_TYPES[0])
        self.v_id_num   = tk.StringVar()
        self.v_weight   = tk.StringVar()
        self.v_address  = tk.StringVar()
        self.v_kin      = tk.StringVar()
        self.v_kin_ph   = tk.StringVar()

        # ── SECTION 1: Personal Info ─────────────────────────────────────
        self._section_hdr(self.fb, "👤  Personal Information")
        self._photo_zone(self.fb)
        self._field(self.fb, "Full Name *",    self.v_name,  "e.g. John Doe")
        self._field(self.fb, "Age",            self.v_age,   "e.g. 35")
        self._field(self.fb, "Weight (kg)",    self.v_weight,"e.g. 72.5")
        self._gender_picker(self.fb)

        # ── SECTION 2: Contact ────────────────────────────────────────────
        self._section_hdr(self.fb, "📱  Contact")
        self._field(self.fb, "Phone Number *", self.v_phone, "+256 700 000 000")
        self._field(self.fb, "Address",        self.v_address,"Street, City")

        # ── SECTION 3: Identification ─────────────────────────────────────
        self._section_hdr(self.fb, "🪪  Identification")
        self._id_type_picker(self.fb)
        self._field(self.fb, "ID Number",      self.v_id_num,"e.g. CM90100012345A")

        # ── SECTION 4: Next of Kin ────────────────────────────────────────
        self._section_hdr(self.fb, "👥  Next of Kin")
        self._field(self.fb, "Full Name",      self.v_kin,   "e.g. Jane Doe")
        self._field(self.fb, "Phone Number",   self.v_kin_ph,"+256 700 000 000")

        # ── Error + Buttons ────────────────────────────────────────────────
        self.v_ferror = tk.StringVar()
        tk.Label(self.fb, textvariable=self.v_ferror,
                 font=("Segoe UI",8), fg=C["error"],
                 bg=C["white"], wraplength=340,
                 justify=LEFT).pack(anchor=W, pady=(8,0))

        self.save_btn = tk.Button(
            self.fb, text="Save Patient",
            font=("Segoe UI",10,"bold"),
            bg=C["accent"], fg=C["white"],
            activebackground=C["accent_dk"],
            activeforeground=C["white"],
            relief=FLAT, bd=0, pady=12,
            cursor="hand2", command=self._save
        )
        self.save_btn.pack(fill=X, pady=(14,4))
        self.save_btn.bind("<Enter>",
                           lambda e: self.save_btn.config(bg=C["accent_dk"]))
        self.save_btn.bind("<Leave>",
                           lambda e: self.save_btn.config(bg=C["accent"]))

        tk.Button(self.fb, text="Cancel",
                  font=("Segoe UI",9), bg=C["white"], fg=C["hint"],
                  activebackground=C["row_alt"],
                  relief=FLAT, bd=0, pady=8,
                  cursor="hand2",
                  command=self._close_form).pack(fill=X, pady=(0,24))

    # ── FORM WIDGET HELPERS ───────────────────────────────────────────────────
    def _section_hdr(self, parent, text, pad=12):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=(pad, 4))
        tk.Label(wrap, text=text,
                 font=("Segoe UI",9,"bold"),
                 bg=C["section_bg"], fg=C["sub"],
                 padx=10, pady=6, anchor=W).pack(fill=X)
        tk.Frame(wrap, bg=C["border"], height=1).pack(fill=X)

    def _field(self, parent, label, var, placeholder="", multiline=False):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=5)
        tk.Label(wrap, text=label,
                 font=("Segoe UI",9,"bold"),
                 bg=C["white"], fg=C["label"],
                 anchor=W).pack(fill=X, pady=(0,3))

        brd = tk.Frame(wrap, bg=C["input_br"], padx=1, pady=1)
        brd.pack(fill=X)
        inner = tk.Frame(brd, bg=C["white"])
        inner.pack(fill=X)

        if multiline:
            txt = tk.Text(inner, height=2, font=("Segoe UI",10),
                          bg=C["white"], fg=C["label"],
                          relief=FLAT, padx=10, pady=8, wrap=tk.WORD)
            txt.pack(fill=X)
            if var.get(): txt.insert("1.0", var.get())
            txt.bind("<KeyRelease>",
                     lambda e: var.set(txt.get("1.0", tk.END).strip()))
            txt.bind("<FocusIn>",  lambda e: brd.config(bg=C["input_foc"]))
            txt.bind("<FocusOut>", lambda e: brd.config(bg=C["input_br"]))
            return

        e = tk.Entry(inner, textvariable=var,
                     font=("Segoe UI",10), bg=C["white"], fg=C["label"],
                     relief=FLAT, bd=0, insertwidth=2)
        e.pack(fill=X, ipady=9, padx=10)
        e.bind("<FocusIn>",  lambda ev: brd.config(bg=C["input_foc"]))
        e.bind("<FocusOut>", lambda ev: brd.config(bg=C["input_br"]))

        if placeholder:
            e.insert(0, placeholder); e.config(fg=C["hint"])
            def _fi(ev, en=e, ph=placeholder, v=var):
                if en.get()==ph: en.delete(0,tk.END); en.config(fg=C["label"])
            def _fo(ev, en=e, ph=placeholder, v=var):
                if not en.get(): en.insert(0,ph); en.config(fg=C["hint"])
                if en.get()==ph: v.set("")
            e.bind("<FocusIn>",  _fi)
            e.bind("<FocusOut>", _fo)

    def _gender_picker(self, parent):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=5)
        tk.Label(wrap, text="Gender",
                 font=("Segoe UI",9,"bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X, pady=(0,5))
        row = tk.Frame(wrap, bg=C["white"])
        row.pack(fill=X)
        self._gbtn = {}
        for g in GENDERS:
            b = tk.Label(row, text=g, font=("Segoe UI",9),
                         bg=C["white"], fg=C["sub"],
                         padx=12, pady=6, cursor="hand2",
                         highlightbackground=C["input_br"], highlightthickness=1)
            b.pack(side=LEFT, padx=(0,6))
            b.bind("<Button-1>", lambda e, gender=g: self._sel_gender(gender))
            self._gbtn[g] = b
        self._sel_gender(GENDERS[0])

    def _sel_gender(self, g):
        self.v_gender.set(g)
        for k, b in self._gbtn.items():
            if k == g:
                b.config(bg=C["accent_lt"], fg=C["accent"],
                         highlightbackground=C["accent"])
            else:
                b.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])

    def _id_type_picker(self, parent):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=5)
        tk.Label(wrap, text="ID Type",
                 font=("Segoe UI",9,"bold"),
                 bg=C["white"], fg=C["label"], anchor=W).pack(fill=X, pady=(0,5))
        row = tk.Frame(wrap, bg=C["white"])
        row.pack(fill=X)
        self._idbtn = {}
        for t in ID_TYPES:
            b = tk.Label(row, text=t, font=("Segoe UI",8),
                         bg=C["white"], fg=C["sub"],
                         padx=10, pady=5, cursor="hand2",
                         highlightbackground=C["input_br"], highlightthickness=1)
            b.pack(side=LEFT, padx=(0,5))
            b.bind("<Button-1>", lambda e, tp=t: self._sel_id_type(tp))
            self._idbtn[t] = b
        self._sel_id_type(ID_TYPES[0])

    def _sel_id_type(self, t):
        self.v_id_type.set(t)
        for k, b in self._idbtn.items():
            if k == t:
                b.config(bg=C["blue_lt"], fg=C["blue"],
                         highlightbackground=C["blue"])
            else:
                b.config(bg=C["white"], fg=C["sub"],
                         highlightbackground=C["input_br"])

    def _photo_zone(self, parent):
        wrap = tk.Frame(parent, bg=C["white"])
        wrap.pack(fill=X, pady=(4, 10))

        # Photo circle preview
        self._photo_canvas = tk.Canvas(wrap, width=90, height=90,
                                       bg=C["white"], highlightthickness=0)
        self._photo_canvas.pack(side=LEFT)
        self._draw_photo_placeholder()

        info = tk.Frame(wrap, bg=C["white"])
        info.pack(side=LEFT, padx=14, anchor=W)

        tk.Label(info, text="Patient Photo",
                 font=("Segoe UI",9,"bold"),
                 bg=C["white"], fg=C["label"]).pack(anchor=W)
        tk.Label(info, text="Optional · JPG or PNG",
                 font=("Segoe UI",7), bg=C["white"],
                 fg=C["hint"]).pack(anchor=W, pady=(2,6))

        up_btn = tk.Button(
            info, text="Upload Photo",
            font=("Segoe UI",8),
            bg=C["white"], fg=C["blue"],
            activebackground=C["blue_lt"],
            relief=FLAT, bd=0,
            padx=10, pady=5,
            cursor="hand2",
            highlightbackground=C["blue"],
            highlightthickness=1,
            command=self._pick_photo
        )
        up_btn.pack(anchor=W)

        self._photo_name = tk.Label(info, text="",
                                    font=("Segoe UI",7),
                                    bg=C["white"], fg=C["hint"])
        self._photo_name.pack(anchor=W, pady=(4,0))

    def _draw_photo_placeholder(self):
        c = self._photo_canvas
        c.delete("all")
        c.create_oval(5, 5, 85, 85, fill=C["row_alt"],
                      outline=C["border"], width=2)
        c.create_text(45, 45, text="👤",
                      font=("Segoe UI Emoji", 28), fill=C["hint"])

    def _pick_photo(self):
        f = filedialog.askopenfilename(
            filetypes=[("Image Files","*.png *.jpg *.jpeg")])
        if not f:
            return
        self._photo_path = f
        name = os.path.basename(f)
        self._photo_name.config(text=f"✓  {name[:22]}", fg=C["accent"])

        if HAS_PIL:
            try:
                img = Image.open(f)
                # Crop to square
                w, h = img.size
                size = min(w, h)
                left = (w - size)//2; top = (h - size)//2
                img  = img.crop((left, top, left+size, top+size))
                img  = img.resize((80, 80), Image.LANCZOS)
                self._photo_img = ImageTk.PhotoImage(img)
                c = self._photo_canvas
                c.delete("all")
                c.create_oval(5, 5, 85, 85, fill=C["white"],
                              outline=C["accent"], width=2)
                c.create_image(45, 45, image=self._photo_img)
            except Exception:
                pass
        else:
            c = self._photo_canvas
            c.delete("all")
            c.create_oval(5,5,85,85, fill=C["accent_lt"],
                          outline=C["accent"], width=2)
            c.create_text(45,45, text="✓",
                          font=("Segoe UI",22,"bold"), fill=C["accent"])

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
            self._all_rows = self._get_db().get("patients") or []
        except Exception as e:
            print(f"[patients] load error: {e}")
            self._all_rows = []
        self._filtered = list(self._all_rows)
        self._update_stats()
        self._render_table()

    def _update_stats(self):
        total  = len(self._all_rows)
        today  = sum(1 for r in self._all_rows
                     if str(r.get("created_at","")).startswith(str(date.today())))
        male   = sum(1 for r in self._all_rows
                     if str(r.get("gender","")).lower()=="male")
        female = sum(1 for r in self._all_rows
                     if str(r.get("gender","")).lower()=="female")
        self._s_total.config(text=str(total))
        self._s_today.config(text=str(today))
        self._s_male.config(text=str(male))
        self._s_female.config(text=str(female))

    def _search(self):
        q = self.v_search.get().strip().lower()
        self._filtered = [
            r for r in self._all_rows
            if not q
            or q in str(r.get("full_name","")).lower()
            or q in str(r.get("phone","")).lower()
            or q in str(r.get("nin","")).lower()
            or q in str(r.get("passport","")).lower()
            or q in str(r.get("address","")).lower()
        ] if q else list(self._all_rows)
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
            tk.Label(empty, text="👤",
                     font=("Segoe UI Emoji",36),
                     bg=C["white"], fg=C["border"]).pack(pady=(50,8))
            msg = ("No results for that search."
                   if self.v_search.get()
                   else "No patients yet. Click ＋ New Patient to get started.")
            tk.Label(empty, text=msg, font=("Segoe UI",9),
                     bg=C["white"], fg=C["hint"]).pack()
            return

        for i, p in enumerate(self._filtered):
            self._render_row(i, p)

    def _render_row(self, idx, p):
        pid  = p.get("id", 0)
        name = p.get("full_name","Unknown")
        age  = str(p.get("age","—")) if p.get("age") else "—"
        gen  = p.get("gender","—") or "—"
        ph   = p.get("phone","—") or "—"
        nin  = (p.get("nin") or p.get("passport") or "—")
        reg  = str(p.get("created_at",""))[:10] or "—"
        bg   = C["white"] if idx % 2 == 0 else C["row_alt"]

        row = tk.Frame(self.ti, bg=bg)
        row.pack(fill=X)
        tk.Frame(row, bg=C["border"], height=1).pack(side=BOTTOM, fill=X)

        ct = tk.Frame(row, bg=bg)
        ct.pack(fill=X)

        # Avatar
        fg_c, av_bg = _avatar_color(name)
        photo_path = p.get("photo")
        canvas_bg = "#0e1828" if ctk.get_appearance_mode() == "Dark" else bg
        av = tk.Canvas(ct, width=38, height=38,
                       bg=canvas_bg, highlightthickness=0)
        av.pack(side=LEFT, padx=(14,8), pady=8)

        if photo_path and HAS_PIL and os.path.exists(str(photo_path)):
            try:
                img = Image.open(photo_path).resize((34,34), Image.LANCZOS)
                # Store on canvas to prevent GC
                if not hasattr(self, "_row_imgs"):
                    self._row_imgs = {}
                self._row_imgs[pid] = ImageTk.PhotoImage(img)
                av.create_oval(2,2,36,36, fill=av_bg, outline="")
                av.create_image(19,19, image=self._row_imgs[pid])
            except Exception:
                self._draw_initials(av, name, fg_c, av_bg)
        else:
            self._draw_initials(av, name, fg_c, av_bg)

        # Name + ID
        nc = tk.Frame(ct, bg=bg)
        nc.pack(side=LEFT, fill=X, expand=True, pady=8)
        tk.Label(nc, text=name,
                 font=("Segoe UI",10,"bold"),
                 bg=bg, fg=C["label"], anchor=W).pack(anchor=W)
        tk.Label(nc, text=f"ID #{pid:04d}",
                 font=("Segoe UI",8), bg=bg,
                 fg=C["hint"], anchor=W).pack(anchor=W)

        # Age / Gender
        g_col = {"male":(C["blue"],C["blue_lt"]),
                 "female":("#EC4899","#FDF2F8")}.get(gen.lower(),(C["sub"],"#F1F5F9"))
        ag_f = tk.Frame(ct, bg=bg, width=110)
        ag_f.pack(side=LEFT, padx=4)
        ag_f.pack_propagate(False)
        tk.Label(ag_f, text=age,
                 font=("Segoe UI",9), bg=bg,
                 fg=C["sub"], anchor=CENTER).pack()
        tk.Label(ag_f, text=gen,
                 font=("Segoe UI",7),
                 fg=g_col[0], bg=g_col[1],
                 padx=6, pady=1).pack()

        # Phone
        tk.Label(ct, text=ph, font=("Segoe UI",9),
                 bg=bg, fg=C["sub"], width=16, anchor=W).pack(side=LEFT)

        # NIN
        tk.Label(ct, text=nin[:14], font=("Segoe UI",8),
                 bg=bg, fg=C["hint"], width=14, anchor=W).pack(side=LEFT)

        # Date
        tk.Label(ct, text=reg, font=("Segoe UI",8),
                 bg=bg, fg=C["hint"], width=11,
                 anchor=CENTER).pack(side=LEFT)

        # Actions
        act = tk.Frame(ct, bg=bg)
        act.pack(side=LEFT, padx=10)

        eb = tk.Label(act, text="✎",
                      font=("Segoe UI Emoji",11),
                      bg=C["blue_lt"], fg=C["blue"],
                      padx=7, pady=4, cursor="hand2")
        eb.pack(side=LEFT, padx=2)
        eb.bind("<Button-1>", lambda e, pt=p: self._open_edit(pt))

        db = tk.Label(act, text="🗑",
                      font=("Segoe UI Emoji",11),
                      bg=C["red_lt"], fg=C["red"],
                      padx=7, pady=4, cursor="hand2")
        db.pack(side=LEFT, padx=2)
        db.bind("<Button-1>", lambda e, pt=p: self._confirm_delete(pt))

        # Hover
        def _on(e, r=row, c=ct, b=bg):
            r.config(bg=C["row_hover"]); c.config(bg=C["row_hover"])
            for ch in c.winfo_children():
                try: ch.config(bg=C["row_hover"])
                except: pass
        def _off(e, r=row, c=ct, b=bg):
            r.config(bg=b); c.config(bg=b)
            for ch in c.winfo_children():
                try: ch.config(bg=b)
                except: pass
        row.bind("<Enter>", _on); row.bind("<Leave>", _off)
        ct.bind("<Enter>",  _on); ct.bind("<Leave>",  _off)

    def _draw_initials(self, canvas, name, fg, bg):
        canvas.create_oval(2,2,36,36, fill=bg, outline="")
        initials = "".join(p[0].upper() for p in (name or "?").split()[:2])
        canvas.create_text(19,19, text=initials,
                           font=("Segoe UI",9,"bold"), fill=fg)

    # ─────────────────────────────────────────────────────────────────────────────
    #  FORM OPEN / CLOSE
    # ─────────────────────────────────────────────────────────────────────────────
    def _open_add(self):
        self._edit_id   = None
        self._photo_path = None
        self.v_form_title.set("New Patient")
        self.save_btn.config(text="Save Patient")
        for v in [self.v_name, self.v_age, self.v_phone,
                  self.v_id_num, self.v_weight, self.v_address,
                  self.v_kin, self.v_kin_ph]:
            v.set("")
        self._sel_gender(GENDERS[0])
        self._sel_id_type(ID_TYPES[0])
        self._draw_photo_placeholder()
        self._photo_name.config(text="")
        self.v_ferror.set("")
        self._show_form()

    def _open_edit(self, p):
        self._edit_id    = p.get("id")
        self._photo_path = p.get("photo")
        self.v_form_title.set("Edit Patient")
        self.save_btn.config(text="Update Patient")
        self.v_name.set(p.get("full_name",""))
        self.v_age.set(str(p.get("age","")) if p.get("age") else "")
        self.v_phone.set(p.get("phone","") or "")
        self.v_weight.set(str(p.get("weight","")) if p.get("weight") else "")
        self.v_address.set(p.get("address","") or "")
        self.v_kin.set(p.get("next_of_kin","") or "")
        self.v_kin_ph.set(p.get("next_of_kin_phone","") or "")

        # ID type
        if p.get("passport"):
            self.v_id_num.set(p.get("passport",""))
            self._sel_id_type("Passport")
        else:
            self.v_id_num.set(p.get("nin","") or "")
            self._sel_id_type("NIN")

        gender = p.get("gender", GENDERS[0]) or GENDERS[0]
        self._sel_gender(gender if gender in GENDERS else GENDERS[0])

        # Photo preview
        if self._photo_path and HAS_PIL and os.path.exists(str(self._photo_path)):
            try:
                img = Image.open(self._photo_path)
                w,h = img.size; s=min(w,h)
                img = img.crop(((w-s)//2,(h-s)//2,(w+s)//2,(h+s)//2))
                img = img.resize((80,80), Image.LANCZOS)
                self._photo_img = ImageTk.PhotoImage(img)
                c = self._photo_canvas; c.delete("all")
                c.create_oval(5,5,85,85,fill=C["white"],
                              outline=C["accent"],width=2)
                c.create_image(45,45,image=self._photo_img)
                self._photo_name.config(
                    text=f"✓  {os.path.basename(self._photo_path)[:22]}",
                    fg=C["accent"])
            except Exception:
                self._draw_photo_placeholder()
        else:
            self._draw_photo_placeholder()
            self._photo_name.config(text="")

        self.v_ferror.set("")
        self._show_form()

    def _show_form(self):
        self.form_panel.grid(row=2, column=1, sticky=NSEW, pady=16)

    def _close_form(self):
        self.form_panel.grid_forget()

    # ─────────────────────────────────────────────────────────────────────────────
    #  SAVE / DELETE
    # ─────────────────────────────────────────────────────────────────────────────
    def _save(self):
        self.v_ferror.set("")
        name = self.v_name.get().strip()
        if not name:
            self.v_ferror.set("⚠   Full name is required.")
            return

        # Age validation
        age = None
        if self.v_age.get().strip():
            try:
                age = int(self.v_age.get().strip())
                if not 0 <= age <= 150: raise ValueError
            except ValueError:
                self.v_ferror.set("⚠   Age must be a number between 0 and 150.")
                return

        # Weight validation
        weight = None
        if self.v_weight.get().strip():
            try:
                weight = float(self.v_weight.get().strip())
                if weight <= 0: raise ValueError
            except ValueError:
                self.v_ferror.set("⚠   Weight must be a valid number (kg).")
                return

        phone = self.v_phone.get().strip() or None

        # Phone required
        if not phone:
            self.v_ferror.set("⚠   Phone number is required.")
            return

        # Phone uniqueness
        existing = self._get_db().get("patients") or []
        for pt in existing:
            if str(pt.get("phone","")).strip() == phone:
                if self._edit_id and pt.get("id") == self._edit_id:
                    continue
                self.v_ferror.set(
                    f"⚠   Phone already registered to "
                    f"\"{pt.get('full_name','another patient')}\".")
                return

        # Build payload
        id_type = self.v_id_type.get()
        id_num  = self.v_id_num.get().strip() or None

        payload = {
            "full_name":       name,
            "age":             age,
            "gender":          self.v_gender.get(),
            "phone":           phone,
            "nin":             id_num if id_type == "NIN" else None,
            "passport":        id_num if id_type == "Passport" else None,
            "weight":          weight,
            "address":         self.v_address.get().strip() or None,
            "next_of_kin":     self.v_kin.get().strip() or None,
            "next_of_kin_phone": self.v_kin_ph.get().strip() or None,
            "photo":           self._photo_path,
        }

        self.save_btn.config(state=DISABLED, text="Saving…")
        self.update()

        try:
            if self._edit_id:
                self._get_db().put("patients", self._edit_id, payload)
            else:
                self._get_db().post("patients", payload)
            self._close_form()
            self._load()
        except Exception as e:
            self.v_ferror.set(f"⚠  {e}")
        finally:
            self.save_btn.config(
                state=NORMAL,
                text="Update Patient" if self._edit_id else "Save Patient")

    def _confirm_delete(self, p):
        name = p.get("full_name","this patient")
        if not messagebox.askyesno(
                "Confirm Delete",
                f"Delete \"{name}\"?\n\nThis will also remove their test orders and results.",
                icon="warning"):
            return
        try:
            self._get_db().delete("patients", p.get("id"))
            self._load()
        except Exception as e:
            messagebox.showerror("Error", str(e))
