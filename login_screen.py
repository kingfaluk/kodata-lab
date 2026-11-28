"""
login_screen.py
===============
Premium animated SaaS login.
Animations: floating particles, scanner line, multi-orbit system,
pulsing rings, typewriter tagline, shimmer button, form slide-in.
"""

import tkinter as tk
import customtkinter as ctk
from tkinter.constants import *

from datetime import datetime
import math, random

from data_service import auth, init_db_service  # DEV_MODE removed

# ── PALETTE ────────────────────────────────────────────────────────────────────
C = {
    "bg_deep":    "#050D1A",
    "bg_dark":    "#080F1E",
    "bg_mid":     "#0C1A32",
    "bg_soft":    "#14243E",
    "accent":     "#00E5A0",
    "accent2":    "#00BFFF",
    "accent_dim": "#009970",
    "accent_glow":"#0A2A20",
    "gold":       "#FFB800",
    "text":       "#EFF6FF",
    "muted":      "#4A6A8A",
    "muted2":     "#2A4060",
    "form_bg":    "#FFFFFF",
    "input_bg":   "#F8FAFC",
    "input_br":   "#E2E8F0",
    "input_foc":  "#00E5A0",
    "label":      "#0F172A",
    "hint":       "#94A3B8",
    "error":      "#FF4757",
}

TAGLINES = [
    "Laboratory Management Platform",
    "Smart. Fast. Reliable.",
    "API-first. Offline-ready.",
    "Built for modern labs.",
]


class _LegacyLoginScreen(ctk.CTkToplevel):

    def __init__(self, master=None):
        super().__init__(master)
        self.title("Kodata ltd — Sign In")
        self.minsize(860, 560)
        self.geometry("1100x700")
        self.resizable(True, True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.configure(bg=C["bg_deep"])

        # Animation state
        self._show_pw      = False
        self._alive        = True
        self._pulse_r      = [52, 68, 84]
        self._pulse_dir    = [1, -1, 1]
        self._orbit_angle  = 0.0
        self._scan_y       = 0
        self._scan_dir     = 1
        self._tag_idx      = 0
        self._tag_char     = 0
        self._tag_text     = ""
        self._shimmer_x    = -200
        self._particles    = []
        self._hex_phase    = 0.0

        self._build()
        self._center()
        self.grab_set()

        for _ in range(28):
            self._spawn_particle(random_start=True)

        self._tick_particles()
        self._tick_pulse()
        self._tick_orbit()
        self._tick_scanner()
        self._tick_typewriter()
        self._tick_shimmer()
        self._tick_hex()
        self._check_connection()

        self.after(200, lambda: self.username_entry.focus_set())
        self.bind("<Destroy>", lambda e: self._kill() if e.widget is self else None)

    def _kill(self):
        self._alive = False

    # ─────────────────────────────────────────────────────────────────────────────
    #  LAYOUT
    # ─────────────────────────────────────────────────────────────────────────────
    def _build(self):
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._build_left()
        self._build_right()

    # ─────────────────────────────────────────────────────────────────────────────
    #  LEFT PANEL
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_left(self):
        self.left = tk.Frame(self, bg=C["bg_dark"], width=420)
        self.left.grid(row=0, column=0, sticky=NSEW)
        self.left.grid_propagate(False)

        self.lc = tk.Canvas(self.left, bg=C["bg_dark"], highlightthickness=0)
        self.lc.pack(fill=BOTH, expand=True)
        self.lc.bind("<Configure>", lambda e: self._redraw_static())

        self.update_idletasks()
        self._redraw_static()

    def _W(self): return self.lc.winfo_width()  or 420
    def _H(self): return self.lc.winfo_height() or 700

    def _redraw_static(self):
        self.lc.delete("static")
        W, H = self._W(), self._H()
        c = self.lc

        # ── Deep gradient ────────────────────────────────────────────────
        bands = 60
        for i in range(bands):
            t  = i / bands
            r  = int(0x05 + (0x08 - 0x05) * t)
            g  = int(0x0D + (0x0F - 0x0D) * t)
            b  = int(0x1A + (0x1E - 0x1A) * t)
            y0 = int(H * i / bands)
            y1 = int(H * (i + 1) / bands)
            c.create_rectangle(0, y0, W, y1,
                               fill=f"#{r:02x}{g:02x}{b:02x}",
                               outline="", tags="static")

        # ── Grid lines ──────────────────────────────────────────────────
        cx = W // 2
        vy = int(H * 0.55)
        for x in range(0, W+1, 40):
            c.create_line(x, H, cx + (x-cx)*0.3, vy,
                         fill=C["muted2"], width=1, tags="static")
        for row in range(6):
            t  = row / 5
            y  = int(vy + (H - vy) * (t**1.8))
            x0 = int(cx - (cx * 0.7) * t)
            x1 = int(cx + (cx * 0.7) * t)
            c.create_line(x0, y, x1, y, fill=C["muted2"], width=1, tags="static")

        # ── Corner brackets ─────────────────────────────────────────────
        sz = 22
        for (x1,y1,x2,y2,x3,y3) in [
            (sz,0, 0,0, 0,sz),
            (W-sz,0, W,0, W,sz),
            (0,H-sz, 0,H, sz,H),
            (W-sz,H, W,H, W,H-sz),
        ]:
            c.create_line(x1,y1,x2,y2, fill=C["accent"], width=2, tags="static")
            c.create_line(x2,y2,x3,y3, fill=C["accent"], width=2, tags="static")

        # ── Central glow rings (static base) ────────────────────────────
        self._cx = W // 2
        self._cy = int(H * 0.42)
        cx2, cy2 = self._cx, self._cy

        for r, col in [(110, C["muted2"]), (88, "#0A1E38"), (66, "#0E2540")]:
            c.create_oval(cx2-r, cy2-r, cx2+r, cy2+r,
                         fill=col if r < 90 else "",
                         outline=C["muted2"] if r == 110 else "",
                         width=1, tags="static")

        # ── Orbit paths ──────────────────────────────────────────────────
        for r, dash in [(100, (3,8)), (78, (2,10)), (58, (1,12))]:
            c.create_oval(cx2-r, cy2-r, cx2+r, cy2+r,
                         fill="", outline=C["bg_soft"],
                         width=1, dash=dash, tags="static")

        # ── Scanner placeholder ──────────────────────────────────────────
        self._scan_id = c.create_line(
            0, cy2, W, cy2,
            fill=C["accent"], width=1, tags="scanner"
        )
        self._scan_glow = c.create_rectangle(
            0, cy2-8, W, cy2+8,
            fill=C["accent_glow"], outline="", tags="scanner"
        )
        c.lower("scanner")

        # ── Pulse rings ──────────────────────────────────────────────────
        self._ring_ids = []
        ring_cols = [C["accent"], C["accent2"], C["accent_dim"]]
        for i, (r, col) in enumerate(zip(self._pulse_r, ring_cols)):
            rid = c.create_oval(cx2-r, cy2-r, cx2+r, cy2+r,
                               fill="", outline=col, width=2)
            self._ring_ids.append(rid)

        # ── Orbit dots ───────────────────────────────────────────────────
        self._odots = []
        dot_specs = [
            (100, 0.0,          8, C["accent"]),
            (100, math.pi,      6, C["accent_dim"]),
            (78,  math.pi/2,    5, C["accent2"]),
            (78,  3*math.pi/2,  4, C["accent2"]),
            (58,  math.pi/4,    4, C["accent"]),
            (58,  5*math.pi/4,  3, C["muted"]),
        ]
        for r, phase, size, col in dot_specs:
            x = cx2 + r * math.cos(phase)
            y = cy2 + r * math.sin(phase)
            did = c.create_oval(x-size, y-size, x+size, y+size,
                               fill=col, outline="")
            trail = c.create_oval(x-size+1, y-size+1,
                                  x+size-1, y+size-1,
                                  fill="", outline=col, width=1)
            self._odots.append((r, phase, size, col, did, trail))

        # ── Central logo ─────────────────────────────────────────────────
        c.create_oval(cx2-38, cy2-38, cx2+38, cy2+38,
                     fill=C["bg_mid"], outline=C["accent"], width=2,
                     tags="static")
        c.create_text(cx2, cy2-4, text="🧪",
                     font=("Segoe UI Emoji", 26), fill=C["accent"],
                     tags="static")

        # ── App name + animated tagline ──────────────────────────────────
        c.create_text(cx2, cy2+64, text="Kodata ltd",
                     font=("Georgia", 20, "bold"),
                     fill=C["text"], tags="static")

        self._tag_id = c.create_text(cx2, cy2+88, text="",
                                     font=("Segoe UI", 8),
                                     fill=C["muted"])
        self._cursor_id = c.create_text(cx2+2, cy2+88, text="|",
                                        font=("Segoe UI", 9, "bold"),
                                        fill=C["accent"])

        c.create_line(cx2-36, cy2+100, cx2+36, cy2+100,
                     fill=C["accent"], width=2, tags="static")

        # ── Stat cards ───────────────────────────────────────────────────
        sy = cy2 + 124
        stats = [("55+", "Lab Tests"), ("7d", "Free Trial"), ("100%", "Offline")]
        cw = 82
        gap = 10
        total = len(stats) * cw + (len(stats)-1) * gap
        sx = cx2 - total // 2

        for i, (val, lbl) in enumerate(stats):
            x0 = sx + i * (cw + gap)
            x1 = x0 + cw
            c.create_rectangle(x0, sy, x1, sy+48,
                               fill=C["bg_mid"], outline=C["bg_soft"],
                               width=1, tags="static")
            c.create_rectangle(x0, sy, x1, sy+3,
                               fill=C["accent"], outline="", tags="static")
            c.create_text(x0+cw//2, sy+17,
                         text=val, font=("Georgia", 13, "bold"),
                         fill=C["accent"], tags="static")
            c.create_text(x0+cw//2, sy+35,
                         text=lbl, font=("Segoe UI", 7),
                         fill=C["muted"], tags="static")

        # ── Connection badge ─────────────────────────────────────────────
        by = sy + 66
        c.create_rectangle(cx2-108, by, cx2+108, by+24,
                          fill=C["bg_soft"], outline=C["muted2"],
                          width=1, tags="static")
        self._badge_id = c.create_text(cx2, by+12,
                                       text="●  Checking connection…",
                                       font=("Segoe UI", 8),
                                       fill=C["muted"])

        # ── Hex grid overlay ─────────────────────────────────────────────
        self._hex_ids = []
        hx_positions = [(W-50, 60), (W-90, 40), (W-30, 90),
                       (W-70, 100), (W-110, 70)]
        for hx, hy in hx_positions:
            hid = c.create_text(hx, hy, text="⬡",
                               font=("Segoe UI", 14),
                               fill=C["muted2"])
            self._hex_ids.append((hid, hx, hy))

        # ── Footer ───────────────────────────────────────────────────────
        c.create_text(cx2, H-16,
                     text=f"© {datetime.now().year} Kodata ltd · vis.quickdockacess.com",
                     font=("Segoe UI", 7), fill=C["bg_soft"], tags="static")

    # ─────────────────────────────────────────────────────────────────────────────
    #  ANIMATIONS
    # ─────────────────────────────────────────────────────────────────────────────

    def _spawn_particle(self, random_start=False):
        W, H = self._W(), self._H()
        x    = random.randint(0, W)
        y    = random.randint(0, H) if random_start else H + 4
        size = random.choice([1, 1, 1, 2, 2, 3])
        speed= random.uniform(0.3, 1.2)
        drift= random.uniform(-0.3, 0.3)
        cols = [C["accent"], C["accent2"], C["muted"], C["text"]]
        col  = random.choices(cols, weights=[4, 2, 3, 1])[0]
        alpha_steps = [col, C["muted2"], C["bg_soft"]]
        col  = random.choice(alpha_steps[:1] + [col])
        pid  = self.lc.create_oval(x-size, y-size, x+size, y+size,
                                   fill=col, outline="")
        self._particles.append([pid, x, y, size, speed, drift, col])

    def _tick_particles(self):
        if not self._alive:
            return
        W, H = self._W(), self._H()
        dead = []
        for p in self._particles:
            pid, x, y, size, speed, drift, col = p
            y    -= speed
            x    += drift
            p[1]  = x
            p[2]  = y
            try:
                self.lc.coords(pid, x-size, y-size, x+size, y+size)
                if y < H * 0.2:
                    self.lc.itemconfig(pid, fill=C["muted2"])
                else:
                    self.lc.itemconfig(pid, fill=col)
            except tk.TclError:
                pass
            if y < -10:
                dead.append(p)
        for p in dead:
            try: self.lc.delete(p[0])
            except: pass
            self._particles.remove(p)
            self._spawn_particle()
        self.after(30, self._tick_particles)

    def _tick_pulse(self):
        if not self._alive:
            return
        try:
            cx, cy = self._cx, self._cy
            speeds = [0.45, 0.30, 0.55]
            cols   = [C["accent"], C["accent2"], C["accent_dim"]]
            mins   = [42, 60, 74]
            maxs   = [64, 82, 96]
            for i, (rid, col) in enumerate(zip(self._ring_ids, cols)):
                r = self._pulse_r[i]
                self.lc.coords(rid, cx-r, cy-r, cx+r, cy+r)
                ratio = (r - mins[i]) / (maxs[i] - mins[i])
                if col == C["accent"]:
                    g = int(0xE5 * (1 - ratio * 0.65))
                    outline = f"#00{g:02x}A0"
                elif col == C["accent2"]:
                    b = int(0xFF * (1 - ratio * 0.65))
                    outline = f"#00{int(0xBF*(1-ratio*0.4)):02x}{b:02x}"
                else:
                    g = int(0x99 * (1 - ratio * 0.5))
                    outline = f"#00{g:02x}72"
                self.lc.itemconfig(rid, outline=outline)
                self._pulse_r[i] += self._pulse_dir[i] * speeds[i]
                if self._pulse_r[i] > maxs[i]: self._pulse_dir[i] = -1
                if self._pulse_r[i] < mins[i]: self._pulse_dir[i] =  1
        except tk.TclError:
            pass
        self.after(22, self._tick_pulse)

    def _tick_orbit(self):
        if not self._alive:
            return
        try:
            cx, cy = self._cx, self._cy
            speeds = [0.012, 0.012, -0.018, -0.018, 0.025, -0.025]
            new_dots = []
            for i, (r, phase, size, col, did, trail) in enumerate(self._odots):
                phase += speeds[i]
                x = cx + r * math.cos(phase)
                y = cy + r * math.sin(phase)
                self.lc.coords(did, x-size, y-size, x+size, y+size)
                tx = cx + r * math.cos(phase - 0.15 * (1 if speeds[i]>0 else -1))
                ty = cy + r * math.sin(phase - 0.15 * (1 if speeds[i]>0 else -1))
                ts = max(1, size - 1)
                self.lc.coords(trail, tx-ts, ty-ts, tx+ts, ty+ts)
                new_dots.append((r, phase, size, col, did, trail))
            self._odots = new_dots
            self._orbit_angle += 0.012
        except tk.TclError:
            pass
        self.after(18, self._tick_orbit)

    def _tick_scanner(self):
        if not self._alive:
            return
        try:
            W, H = self._W(), self._H()
            cy   = self._cy
            span = 140
            y    = cy - span + self._scan_y
            self.lc.coords(self._scan_id, 0, y, W, y)
            self.lc.coords(self._scan_glow, 0, y-6, W, y+6)
            ratio = abs(self._scan_y - span) / span
            g_val = int(0xE5 * (1 - ratio * 0.8))
            col   = f"#00{g_val:02x}A0"
            self.lc.itemconfig(self._scan_id, fill=col)
            glow_g = max(0, int(g_val * 0.12))
            glow_b = max(0, int(0xA0 * 0.12))
            self.lc.itemconfig(self._scan_glow,
                               fill=f"#00{glow_g:02x}{glow_b:02x}")
            self._scan_y += 1.0 * self._scan_dir
            if self._scan_y > span * 2: self._scan_dir = -1
            if self._scan_y < 0:        self._scan_dir =  1
        except tk.TclError:
            pass
        self.after(16, self._tick_scanner)

    def _tick_typewriter(self):
        if not self._alive:
            return
        try:
            tagline = TAGLINES[self._tag_idx]
            if self._tag_char <= len(tagline):
                self._tag_text = tagline[:self._tag_char]
                self.lc.itemconfig(self._tag_id, text=self._tag_text)
                cx = self._cx
                cy = self._cy
                char_w = 5.5
                tx = cx + (len(self._tag_text) - len(tagline)) * char_w / 2 + 2
                self.lc.coords(self._cursor_id,
                               tx + len(self._tag_text)*char_w*0.4, cy + 88)
                self._tag_char += 1
                self.after(65, self._tick_typewriter)
            else:
                self.after(2200, self._erase_typewriter)
        except tk.TclError:
            pass

    def _erase_typewriter(self):
        if not self._alive:
            return
        try:
            if self._tag_char > 0:
                self._tag_char -= 1
                self._tag_text = TAGLINES[self._tag_idx][:self._tag_char]
                self.lc.itemconfig(self._tag_id, text=self._tag_text)
                self.after(28, self._erase_typewriter)
            else:
                self._tag_idx = (self._tag_idx + 1) % len(TAGLINES)
                self.after(400, self._tick_typewriter)
        except tk.TclError:
            pass

    def _tick_shimmer(self):
        if not self._alive:
            return
        try:
            if hasattr(self, "_shimmer_canvas"):
                W = self._shimmer_canvas.winfo_width() or 300
                self._shimmer_canvas.delete("shimmer")
                x = self._shimmer_x
                self._shimmer_canvas.create_polygon(
                    x-20, 0,  x+10, 0,
                    x+30, 44, x+0,  44,
                    fill="#1E6B52", outline="", tags="shimmer"
                )
                self._shimmer_x += 3
                if self._shimmer_x > W + 60:
                    self._shimmer_x = -60
        except tk.TclError:
            pass
        self.after(25, self._tick_shimmer)

    def _tick_hex(self):
        if not self._alive:
            return
        try:
            self._hex_phase += 0.04
            for i, (hid, hx, hy) in enumerate(self._hex_ids):
                phase = self._hex_phase + i * 0.8
                t   = (math.sin(phase) + 1) / 2
                r   = int(0x14 + (0x00 - 0x14) * t)
                g   = int(0x24 + (0xE5 - 0x24) * t * 0.4)
                b   = int(0x3E + (0xA0 - 0x3E) * t * 0.3)
                col = f"#{r:02x}{g:02x}{b:02x}"
                self.lc.itemconfig(hid, fill=col)
        except tk.TclError:
            pass
        self.after(50, self._tick_hex)

    def _check_connection(self):
        def _do():
            try:
                from data_service import _api_is_up
                up = _api_is_up()
            except Exception:
                up = False
            try:
                if up:
                    self.lc.itemconfig(self._badge_id,
                                      text="●  Connected to remote API",
                                      fill=C["accent"])
                else:
                    self.lc.itemconfig(self._badge_id,
                                      text="●  Offline — local database mode",
                                      fill=C["gold"])
            except tk.TclError:
                pass
        self.after(1000, _do)

    # ─────────────────────────────────────────────────────────────────────────────
    #  RIGHT PANEL
    # ─────────────────────────────────────────────────────────────────────────────
    def _build_right(self):
        self.right = tk.Frame(self, bg=C["form_bg"])
        self.right.grid(row=0, column=1, sticky=NSEW)
        self.right.columnconfigure(0, weight=1)
        self.right.rowconfigure(0, weight=1)

        card = tk.Frame(self.right, bg=C["form_bg"])
        card.place(relx=0.5, rely=0.5, anchor=CENTER)

        # ── Heading ───────────────────────────────────────────────────────
        tk.Label(card, text="Welcome back",
                 font=("Georgia", 24, "bold"),
                 bg=C["form_bg"], fg=C["label"]).pack(anchor=W)

        tk.Label(card, text="Sign in to your Kodata ltd workspace",
                 font=("Segoe UI", 10),
                 bg=C["form_bg"], fg=C["hint"]).pack(anchor=W, pady=(3, 0))

        # Accent bar
        bar = tk.Frame(card, bg=C["form_bg"], height=4)
        bar.pack(fill=X, pady=(10, 26))
        tk.Frame(bar, bg=C["accent"],     width=32, height=4).pack(side=LEFT)
        tk.Frame(bar, bg=C["accent2"],    width=16, height=4).pack(side=LEFT, padx=3)
        tk.Frame(bar, bg=C["accent_dim"], width=8,  height=4).pack(side=LEFT)

        # ── Username ──────────────────────────────────────────────────────
        self._lbl(card, "Username")
        self._u_brd = tk.Frame(card, bg=C["input_br"], padx=1, pady=1)
        self._u_brd.pack(fill=X, pady=(4, 14))
        u_in = tk.Frame(self._u_brd, bg=C["input_bg"])
        u_in.pack(fill=X)
        self._ico(u_in, "👤")
        self.v_user = tk.StringVar()
        self.username_entry = tk.Entry(
            u_in, textvariable=self.v_user,
            font=("Segoe UI", 11), bg=C["input_bg"],
            fg=C["label"], relief=FLAT, bd=0,
            insertwidth=2, width=26
        )
        self.username_entry.pack(side=LEFT, ipady=12, padx=(0, 10))
        self._brd_focus(self._u_brd, self.username_entry)

        # ── Password ──────────────────────────────────────────────────────
        self._lbl(card, "Password")
        self._pw_brd = tk.Frame(card, bg=C["input_br"], padx=1, pady=1)
        self._pw_brd.pack(fill=X, pady=(4, 8))
        pw_in = tk.Frame(self._pw_brd, bg=C["input_bg"])
        pw_in.pack(fill=X)
        self._ico(pw_in, "🔒")
        self.v_pw = tk.StringVar()
        self.pw_entry = tk.Entry(
            pw_in, textvariable=self.v_pw,
            font=("Segoe UI", 11), bg=C["input_bg"],
            fg=C["label"], relief=FLAT, bd=0,
            show="•", insertwidth=2, width=22
        )
        self.pw_entry.pack(side=LEFT, ipady=12)
        self._eye = tk.Label(pw_in, text="👁",
                             font=("Segoe UI Emoji", 11),
                             bg=C["input_bg"], fg=C["hint"],
                             padx=12, cursor="hand2")
        self._eye.pack(side=RIGHT)
        self._eye.bind("<Button-1>", self._toggle_pw)
        self._brd_focus(self._pw_brd, self.pw_entry)

        # ── Options ───────────────────────────────────────────────────────
        opt = tk.Frame(card, bg=C["form_bg"])
        opt.pack(fill=X, pady=(8, 20))
        self.v_remember = tk.BooleanVar()
        ctk.CTkSwitch(opt, text="Keep me signed in",
                      variable=self.v_remember,
                      progress_color=C["accent"],
                      button_color=C["accent"]).pack(side=LEFT)

        # ── Sign in button with shimmer canvas ───────────────────────────
        btn_wrap = tk.Frame(card, bg=C["accent"], padx=0, pady=0)
        btn_wrap.pack(fill=X)

        self._shimmer_canvas = tk.Canvas(
            btn_wrap, bg=C["accent"],
            highlightthickness=0, height=44
        )
        self._shimmer_canvas.pack(fill=X)

        self.login_btn = tk.Label(
            self._shimmer_canvas,
            text="Sign In  →",
            font=("Segoe UI", 11, "bold"),
            bg=C["accent"], fg=C["bg_deep"],
            cursor="hand2"
        )
        self._shimmer_canvas.create_window(
            0, 0, window=self.login_btn, anchor=NW,
            width=340, height=44
        )
        self._shimmer_canvas.configure(width=340)

        self.login_btn.bind("<Button-1>", lambda e: self._do_login())
        self.login_btn.bind("<Enter>",
                            lambda e: self.login_btn.config(bg=C["accent_dim"]))
        self.login_btn.bind("<Leave>",
                            lambda e: self.login_btn.config(bg=C["accent"]))
        self.bind("<Return>", lambda e: self._do_login())

        # ── Error ─────────────────────────────────────────────────────────
        self.v_error = tk.StringVar()
        tk.Label(card, textvariable=self.v_error,
                 font=("Segoe UI", 9), fg=C["error"],
                 bg=C["form_bg"], wraplength=340,
                 justify=LEFT).pack(anchor=W, pady=(10, 0))

        # Version
        tk.Label(self.right, text="v1.0.0",
                 font=("Segoe UI", 7),
                 bg=C["form_bg"], fg=C["input_br"]
                 ).place(relx=1.0, rely=1.0, anchor=SE, x=-14, y=-10)

    # ─────────────────────────────────────────────────────────────────────────────
    #  HELPERS
    # ─────────────────────────────────────────────────────────────────────────────
    def _lbl(self, parent, text):
        tk.Label(parent, text=text,
                 font=("Segoe UI", 9, "bold"),
                 bg=C["form_bg"], fg=C["label"],
                 anchor=W).pack(fill=X)

    def _ico(self, parent, icon):
        tk.Label(parent, text=icon,
                 font=("Segoe UI Emoji", 11),
                 bg=C["input_bg"], fg=C["hint"],
                 padx=12).pack(side=LEFT)

    def _brd_focus(self, border, entry):
        entry.bind("<FocusIn>",  lambda e: border.config(bg=C["input_foc"]))
        entry.bind("<FocusOut>", lambda e: border.config(bg=C["input_br"]))

    def _toggle_pw(self, event=None):
        self._show_pw = not self._show_pw
        self.pw_entry.config(show="" if self._show_pw else "•")
        self._eye.config(fg=C["accent"] if self._show_pw else C["hint"])

    # ─────────────────────────────────────────────────────────────────────────────
    #  ACTIONS
    # ─────────────────────────────────────────────────────────────────────────────
    def _do_login(self):
        self.v_error.set("")
        u = self.v_user.get().strip()
        p = self.v_pw.get().strip()
        if not u:
            self.v_error.set("⚠   Please enter your username.")
            self.username_entry.focus_set()
            return
        if not p:
            self.v_error.set("⚠   Please enter your password.")
            self.pw_entry.focus_set()
            return

        self.login_btn.config(text="Checking connection…", bg=C["accent_dim"])
        self.update()
        self.after(60, lambda: self._check_then_login(u, p))

    def _check_then_login(self, u, p):
        from data_service import _api_is_up
        if not _api_is_up():
            # Offline mode is expected/normal for this single-computer product —
            # fall straight through to local login instead of blocking.
            pass

        self.login_btn.config(text="Signing in…", bg=C["accent_dim"])
        self.update()
        self.after(60, lambda: self._attempt(u, p))

    def _attempt(self, u, p):
        result = auth.login(u, p)
        self.login_btn.config(text="Sign In  →", bg=C["accent"])
        if result["success"]:
            self._on_success(result)
        else:
            self.v_error.set(f"⚠  {result['error']}")
            self.pw_entry.focus_set()

    def _on_success(self, result):
        db  = init_db_service()
        self.login_btn.config(text="Welcome — opening workspace…", bg=C["accent_dim"])
        self.after(300, lambda: self._open_main(db))

    def _open_main(self, db):
        master = self.master
        self.destroy()
        from main_app import MainApp
        MainApp(master=master, db=db)

    def _on_close(self):
        self._kill()
        try: self.master.destroy()
        except: pass

    def _center(self):
        self.update_idletasks()
        w, h = 1100, 700
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")


class LoginScreen(ctk.CTkToplevel):
    """Centered CTk login card matching the Pharmacy application."""

    def __init__(self, master=None):
        super().__init__(master)
        self.title("KODATA — Sign In")
        self.geometry("1000x700")
        self.minsize(860, 600)
        self.configure(fg_color=("#f4f6fb", "#080f1e"))
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build()
        self._center()
        self.lift()
        self.focus_force()

    def _build(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        card = ctk.CTkFrame(self, width=430, fg_color=("#ffffff", "#0e1828"), corner_radius=14)
        card.grid(row=0, column=0, padx=30, pady=30)

        header = ctk.CTkFrame(card, width=430, fg_color="#080f1e", corner_radius=14)
        header.pack(fill="x")
        inner = ctk.CTkFrame(header, fg_color="transparent")
        inner.pack(pady=26)
        try:
            from pathlib import Path
            from PIL import Image
            image = Image.open(Path(__file__).parent / "data" / "image.png")
            image.thumbnail((120, 120))
            logo = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
            ctk.CTkLabel(inner, image=logo, text="").pack(pady=(0, 8))
            self._logo_ref = logo
        except Exception:
            ctk.CTkLabel(inner, text="🧪", font=("Segoe UI Emoji", 46),
                         text_color="white").pack(pady=(0, 8))
        ctk.CTkLabel(inner, text="KODATA", text_color="white",
                     font=("Segoe UI", 20, "bold")).pack()

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=36, pady=28)
        ctk.CTkLabel(form, text="Username", anchor="w",
                     font=("Segoe UI", 11, "bold")).pack(fill="x")
        self.v_user = tk.StringVar()
        self.username_entry = ctk.CTkEntry(form, textvariable=self.v_user, height=40, corner_radius=9)
        self.username_entry.pack(fill="x", pady=(3, 14))
        ctk.CTkLabel(form, text="Password", anchor="w",
                     font=("Segoe UI", 11, "bold")).pack(fill="x")
        self.v_pw = tk.StringVar()
        self.pw_entry = ctk.CTkEntry(form, textvariable=self.v_pw, show="●", height=40, corner_radius=9)
        self.pw_entry.pack(fill="x", pady=(3, 8))
        self.pw_entry.bind("<Return>", lambda _: self._login())
        self.v_error = tk.StringVar()
        ctk.CTkLabel(form, textvariable=self.v_error, text_color="#ff4b6e",
                     anchor="w", font=("Segoe UI", 10)).pack(fill="x", pady=(0, 14))
        self.login_btn = ctk.CTkButton(
            form, text="Log In", command=self._login, height=42, corner_radius=9,
            fg_color="#00a884", hover_color="#008f70", font=("Segoe UI", 13, "bold"))
        self.login_btn.pack(fill="x")
        ctk.CTkLabel(card, text="© 2026 Kodata Systems. All rights reserved.",
                     text_color=("#64748b", "#9aa5c7"), font=("Segoe UI", 9)).pack(pady=(2, 14))
        self.after(100, self.username_entry.focus_set)

    def _login(self):
        username, password = self.v_user.get().strip(), self.v_pw.get().strip()
        if not username or not password:
            self.v_error.set("Enter both username and password.")
            return
        self.login_btn.configure(state="disabled", text="Signing in…")
        result = auth.login(username, password)
        if not result.get("success"):
            self.login_btn.configure(state="normal", text="Log In")
            self.v_error.set(result.get("error", "Invalid username or password."))
            self.v_pw.set("")
            return
        db, master = init_db_service(), self.master
        self.destroy()
        from main_app import MainApp
        MainApp(master=master, db=db)

    def _on_close(self):
        try: self.master.destroy()
        except Exception: self.destroy()

    def _center(self):
        self.update_idletasks()
        w, h = 1000, 700
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
