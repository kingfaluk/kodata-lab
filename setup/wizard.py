"""
First-launch setup wizard — KODATA LAB (single-computer only).

Unlike the pharmacy POS wizard, this product has no "Multiple Computers"
mode: the database is always local SQLite (lab_saas.db). The wizard is just
plan selection -> checkout/payment -> license activation.

run_wizard_if_needed() is the single public entry point.
It checks whether config.json AND app_license.db both exist;
if either is missing it shows the appropriate wizard step(s)
and blocks until the wizard completes.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import tkinter as tk
import customtkinter as ctk
import traceback
from pathlib import Path
from typing import Callable, Optional

# When frozen by PyInstaller __file__ lives in sys._MEIPASS (read-only).
# Writable files must sit next to the .exe instead.
if getattr(sys, "frozen", False):
    _ROOT = Path(sys.executable).parent
else:
    _ROOT = Path(__file__).parent.parent
_CONFIG_PATH  = _ROOT / "config.json"
_LICENSE_PATH = _ROOT / "app_license.db"

# ── hard-coded API URL — same backend/plans as the pharmacy POS app ──────────
# Licensing / payments server used by the setup wizard. Point this at your own
# server (see docs/LICENSING.md for the API it must provide).
API_URL = "https://license.example.com/api"

# ── debug log (Desktop, so it's visible even though the .exe has no console) ─
_LOG_PATH = Path.home() / "Desktop" / "kodata_lab_setup_debug.log"


def _log(msg: str) -> None:
    """Append a timestamped line to the Desktop debug log. Never raises."""
    try:
        import datetime
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass


# ── colour / font constants ───────────────────────────────────────────────────
_HEADER_BG  = "#1a2e4a"
_HEADER_FG  = "#ecf0f1"
_BODY_BG    = "#ffffff"
_BTN_BG     = "#2980b9"
_BTN_FG     = "#ffffff"
_DANGER     = "#e74c3c"
_SUCCESS    = "#27ae60"
_TEXT       = "#2d3436"
_MUTED      = "#636e72"
_BORDER     = "#dfe6e9"
_FONT       = "Segoe UI"


def _ensure_cryptography() -> None:
    """Install cryptography package silently if missing."""
    try:
        import cryptography  # noqa: F401
    except ImportError:
        import subprocess
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "cryptography"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


# ── small UI helpers ──────────────────────────────────────────────────────────

def _btn(parent, text: str, command: Callable, bg: str = _BTN_BG,
         fg: str = _BTN_FG, width: int = 0) -> tk.Button:
    kw = dict(font=(_FONT, 10, "bold"), bg=bg, fg=fg,
              relief="flat", padx=14, pady=7, cursor="hand2",
              activebackground=bg, activeforeground=fg)
    if width:
        kw["width"] = width
    b = tk.Button(parent, text=text, command=command, **kw)
    b.bind("<Enter>", lambda _: b.configure(bg=_darken(bg)))
    b.bind("<Leave>", lambda _: b.configure(bg=bg))
    return b


def _darken(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i+2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(max(0, r-20), max(0, g-20), max(0, b-20))


def _label(parent, text: str, size: int = 10, bold: bool = False,
           color: str = _TEXT, wrap: int = 0) -> tk.Label:
    weight = "bold" if bold else "normal"
    kw = dict(text=text, font=(_FONT, size, weight),
              bg=_BODY_BG, fg=color, justify="center")
    if wrap:
        kw["wraplength"] = wrap
    return tk.Label(parent, **kw)


def _entry(parent, placeholder: str = "", show: str = "") -> tk.Entry:
    e = tk.Entry(parent, font=(_FONT, 11), relief="solid",
                 bd=1, highlightthickness=1,
                 highlightbackground=_BORDER, highlightcolor=_BTN_BG,
                 fg=_TEXT, bg="#f8f9fa", show=show)
    if placeholder:
        e.insert(0, placeholder)
        e.configure(fg=_MUTED)

        def _on_focus_in(_):
            if e.get() == placeholder:
                e.delete(0, tk.END)
                e.configure(fg=_TEXT)

        def _on_focus_out(_):
            if not e.get():
                e.insert(0, placeholder)
                e.configure(fg=_MUTED)

        e.bind("<FocusIn>",  _on_focus_in)
        e.bind("<FocusOut>", _on_focus_out)
    return e


def _duration_str(days: int) -> tuple[str, str]:
    """Return (short_period, long_label) for a plan's duration_days."""
    if days == 1:
        return "/ day",   "1 day"
    if days == 7:
        return "/ week",  "1 week"
    if days == 14:
        return "/ 2 wks", "2 weeks"
    if days == 30:
        return "/ month", "1 month"
    if days == 90:
        return "/ 3 mo",  "3 months"
    if days == 180:
        return "/ 6 mo",  "6 months"
    if days == 365:
        return "/ year",  "1 year"
    if days < 7:
        return f"/ {days} days",  f"{days} days"
    if days < 30:
        w = days // 7
        return f"/ {w} wk{'s' if w>1 else ''}", f"{w} week{'s' if w>1 else ''}"
    if days < 365:
        m = days // 30
        return f"/ {m} mo",  f"{m} month{'s' if m>1 else ''}"
    y = days // 365
    return f"/ {y} yr{'s' if y>1 else ''}", f"{y} year{'s' if y>1 else ''}"


def _post_json(url: str, payload: dict) -> Optional[dict]:
    import json as _json
    import urllib.error
    import urllib.request

    safe_payload = {k: ("***" if "password" in k.lower() else v) for k, v in payload.items()}
    _log(f"POST {url}  payload={safe_payload}")
    try:
        data = _json.dumps(payload).encode()
        req = urllib.request.Request(
            url, data=data,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "KODATA-LAB/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read()
            _log(f"  -> {resp.status} {body[:1000]!r}")
            return _json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read()
        _log(f"  -> HTTPError {exc.code} {body[:1000]!r}")
        # The server usually returns a JSON error body (e.g. "Device limit
        # reached") — surface that real reason instead of the generic
        # "could not reach the server" message every caller falls back to
        # when this returns None. Only fall back to None if the body truly
        # isn't JSON (then it really is an unexpected/connectivity failure).
        try:
            return _json.loads(body)
        except Exception:
            return None
    except Exception as exc:
        _log(f"  -> {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
        return None


def _get_json(url: str, params: dict) -> Optional[dict]:
    import json as _json
    import urllib.error
    import urllib.parse
    import urllib.request

    _log(f"GET {url}  params={params}")
    try:
        full_url = url + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            full_url,
            headers={
                "Accept": "application/json",
                "User-Agent": "KODATA-LAB/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read()
            _log(f"  -> {resp.status} {body[:1000]!r}")
            return _json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read()
        _log(f"  -> HTTPError {exc.code} {body[:1000]!r}")
        # The server usually returns a JSON error body (e.g. "Device limit
        # reached") — surface that real reason instead of the generic
        # "could not reach the server" message every caller falls back to
        # when this returns None. Only fall back to None if the body truly
        # isn't JSON (then it really is an unexpected/connectivity failure).
        try:
            return _json.loads(body)
        except Exception:
            return None
    except Exception as exc:
        _log(f"  -> {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
        return None


# ── wizard class ──────────────────────────────────────────────────────────────

class _Wizard:
    def __init__(self) -> None:
        self._config: dict = {
            "db_type": "sqlite",
            "db_path": "lab_saas.db",
            "api_url": API_URL,
            "license_key": "",
            "product": "",
        }
        self._ugx_rate: float = 3_850.0  # updated live from exchange-rate API
        self._checkout_plan: dict = {}
        if _CONFIG_PATH.exists():
            with open(_CONFIG_PATH) as f:
                self._config.update(json.load(f))
        # Older Lab installations did not store a product field. Treat both
        # a missing value and an empty value as Lab so plan filtering cannot
        # silently remove every plan.
        if not self._config.get("product"):
            self._config["product"] = "lab"

        ctk.set_default_color_theme("green")
        ctk.set_appearance_mode("light")
        self._root = ctk.CTk()
        self._root.title("KODATA LAB — Setup")
        self._root.geometry("560x680")
        self._root.minsize(520, 480)
        self._root.resizable(True, True)
        self._root.configure(bg=_BODY_BG)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._root.eval("tk::PlaceWindow . center")

        self._build_chrome()
        self._content: Optional[tk.Frame] = None

    def _start(self, skip_to_license: bool) -> None:
        if skip_to_license:
            self._show_license()
        elif not self._config.get("product"):
            self._show_product_choice()
        else:
            self._show_plans()

    def _brand(self) -> str:
        return "KODATA DENTAL" if self._config.get("product") == "dentistry" else "KODATA LAB"

    def _show_product_choice(self) -> None:
        self._clear_body()
        self._set_step("Product Selection")
        _label(self._body, "Choose Your Product", size=15, bold=True).pack(pady=(20, 8))
        _label(self._body,
               "Lab and Dentistry use the same plan tiers, but each is purchased separately.",
               size=9, color=_MUTED, wrap=440).pack(pady=(0, 22))

        def choose(product: str) -> None:
            self._config["product"] = product
            self._root.title(f"{self._brand()} — Setup")
            self._brand_label.configure(text=self._brand())
            self._show_plans()

        _btn(self._body, "Laboratory Management", lambda: choose("lab")).pack(fill="x", pady=6)
        _btn(self._body, "Dentistry Management", lambda: choose("dentistry"),
             bg="#00a884").pack(fill="x", pady=6)

    # ── window chrome ─────────────────────────────────────────────────────────

    def _build_chrome(self) -> None:
        header = tk.Frame(self._root, bg=_HEADER_BG, height=80)
        header.pack(fill="x")
        header.pack_propagate(False)
        self._brand_label = tk.Label(
            header, text=self._brand() if self._config.get("product") else "KODATA",
            font=(_FONT, 18, "bold"), bg=_HEADER_BG, fg=_HEADER_FG)
        self._brand_label.pack(side="left", padx=24, pady=18)
        self._step_label = tk.Label(header, text="", font=(_FONT, 9),
                                    bg=_HEADER_BG, fg="#b2bec3")
        self._step_label.pack(side="right", padx=24)

        self._body = tk.Frame(self._root, bg=_BODY_BG, padx=40, pady=28)
        self._body.pack(fill="both", expand=True)

    def _set_step(self, label: str) -> None:
        self._step_label.configure(text=label)

    def _clear_body(self) -> None:
        for w in self._body.winfo_children():
            w.destroy()
        self._content = None

    # ── step 1 : plan selection ───────────────────────────────────────────────

    def _show_plans(self) -> None:
        self._clear_body()
        self._set_step("Step 1 of 2")

        hdr_row = tk.Frame(self._body, bg=_BODY_BG)
        hdr_row.pack(fill="x", pady=(0, 2))
        tk.Label(hdr_row, text="Choose Your Plan",
                 font=(_FONT, 13, "bold"), bg=_BODY_BG, fg=_TEXT).pack(side="left")
        tk.Button(hdr_row, text="Already have a key →",
                  command=self._show_license,
                  font=(_FONT, 9), bg=_BODY_BG, fg=_BTN_BG,
                  relief="flat", cursor="hand2", bd=0,
                  activebackground=_BODY_BG, activeforeground=_BTN_BG,
                  ).pack(side="right")

        if not getattr(self, "_current_license_key", ""):
            paid_card = tk.Frame(self._body, bg="#e8f8f0", padx=14, pady=10)
            paid_card.pack(fill="x", pady=(6, 10))
            tk.Label(paid_card, text="Already paid KODATA directly?",
                     font=(_FONT, 11, "bold"), bg="#e8f8f0", fg=_TEXT,
                     anchor="w").pack(fill="x")
            tk.Label(paid_card,
                     text="If you paid by cash, bank or mobile money, enter the "
                          "license key KODATA gave you. No online payment needed.",
                     font=(_FONT, 9), bg="#e8f8f0", fg=_MUTED, anchor="w",
                     justify="left", wraplength=420).pack(fill="x", pady=(2, 8))
            _btn(paid_card, "Enter License Key  →", self._show_license,
                 bg=_SUCCESS).pack(anchor="w")

        _label(self._body, "Pick a duration, then choose your tier.",
               size=9, color=_MUTED, wrap=440).pack(pady=(0, 8))

        tab_bar = tk.Frame(self._body, bg=_BODY_BG)
        tab_bar.pack(fill="x", pady=(0, 10))

        grid_wrap = tk.Frame(self._body, bg=_BODY_BG)
        grid_wrap.pack(fill="x")

        loading_lbl = tk.Label(grid_wrap, text="Loading plans…",
                               font=(_FONT, 9), bg=_BODY_BG, fg=_MUTED)
        loading_lbl.pack()

        self._tab_btns: dict = {}

        _TAB_LABELS = {
            1: "Daily", 7: "Weekly", 14: "Bi-weekly",
            30: "Monthly", 90: "Quarterly", 180: "6 Months", 365: "Yearly",
        }

        def _render_cards(plans: list, ugx_rate: float) -> None:
            for w in grid_wrap.winfo_children():
                w.destroy()
            for col, plan in enumerate(plans):
                border = tk.Frame(grid_wrap, bg=_BORDER, cursor="hand2")
                border.grid(row=0, column=col, padx=5, sticky="nsew")
                grid_wrap.columnconfigure(col, weight=1)

                inner = tk.Frame(border, bg="#f8f9fa", padx=12, pady=12)
                inner.pack(fill="both", padx=1, pady=1)

                tk.Label(inner, text=plan["label"],
                         font=(_FONT, 10, "bold"), bg="#f8f9fa", fg=_TEXT,
                         anchor="w", wraplength=130).pack(fill="x")

                tk.Frame(inner, bg=_BORDER, height=1).pack(fill="x", pady=(10, 8))

                price = float(plan.get("price", 0))
                days  = int(plan.get("duration_days", 365))
                period, dur_long = _duration_str(days)

                if price == 0:
                    tk.Label(inner, text="Free",
                             font=(_FONT, 18, "bold"), bg="#f8f9fa", fg=_SUCCESS,
                             anchor="w").pack(fill="x")
                    tk.Label(inner, text="no charge",
                             font=(_FONT, 8), bg="#f8f9fa", fg=_MUTED,
                             anchor="w").pack(fill="x")
                else:
                    usd_row = tk.Frame(inner, bg="#f8f9fa")
                    usd_row.pack(fill="x")
                    tk.Label(usd_row, text="$",
                             font=(_FONT, 9, "bold"), bg="#f8f9fa", fg=_HEADER_BG,
                             anchor="sw").pack(side="left", padx=(0, 1), pady=(5, 0))
                    tk.Label(usd_row, text=f"{price:,.2f}",
                             font=(_FONT, 17, "bold"), bg="#f8f9fa", fg=_HEADER_BG,
                             anchor="w").pack(side="left")
                    ugx_amount = price * ugx_rate
                    tk.Label(inner, text=f"UGX {ugx_amount:,.0f}",
                             font=(_FONT, 9, "bold"), bg="#f8f9fa", fg=_BTN_BG,
                             anchor="w").pack(fill="x", pady=(2, 0))
                    tk.Label(inner, text=period,
                             font=(_FONT, 8), bg="#f8f9fa", fg=_MUTED,
                             anchor="w").pack(fill="x")

                tk.Frame(inner, bg=_BORDER, height=1).pack(fill="x", pady=(8, 8))
                tk.Label(inner, text=dur_long,
                         font=(_FONT, 9), bg="#f8f9fa", fg=_TEXT,
                         anchor="w").pack(fill="x", pady=(3, 0))

                tk.Frame(inner, bg=_BORDER, height=1).pack(fill="x", pady=(10, 6))
                action_text = "Get Free  →" if price == 0 else "Buy Now  →"
                action_bg   = _SUCCESS       if price == 0 else "#e67e22"
                tk.Button(
                    inner, text=action_text,
                    command=(lambda p=plan: self._show_checkout(p)),
                    font=(_FONT, 9, "bold"), bg=action_bg, fg=_BTN_FG,
                    relief="flat", padx=8, pady=5, cursor="hand2",
                    activebackground=_darken(action_bg),
                    activeforeground=_BTN_FG,
                ).pack(fill="x")

        def _switch_tab(days: int, grouped: dict, ugx_rate: float) -> None:
            for d, btn in self._tab_btns.items():
                active = (d == days)
                btn.configure(
                    bg=_BTN_BG if active else "#dfe6e9",
                    fg=_BTN_FG if active else _TEXT,
                )
            _render_cards(grouped[days], ugx_rate)

        def _build_tabs(grouped: dict, ugx_rate: float) -> None:
            self._ugx_rate = ugx_rate
            loading_lbl.destroy()

            for days in sorted(grouped.keys()):
                tab_text = _TAB_LABELS.get(days, _duration_str(days)[1])
                btn = tk.Button(
                    tab_bar, text=tab_text,
                    command=(lambda d=days: _switch_tab(d, grouped, ugx_rate)),
                    font=(_FONT, 9, "bold"),
                    bg="#dfe6e9", fg=_TEXT,
                    relief="flat", padx=12, pady=5, cursor="hand2",
                )
                btn.pack(side="left", padx=(0, 4))
                self._tab_btns[days] = btn

            if grouped:
                _switch_tab(sorted(grouped.keys())[0], grouped, ugx_rate)

        def _fetch() -> None:
            import urllib.request as _ur, json as _js

            ugx_rate = 3_850.0
            try:
                req = _ur.Request(
                    "https://api.exchangerate-api.com/v4/latest/USD",
                    headers={"Accept": "application/json", "User-Agent": "KODATA-LAB/1.0"},
                )
                with _ur.urlopen(req, timeout=5) as r:
                    ugx_rate = float(
                        _js.loads(r.read()).get("rates", {}).get("UGX", ugx_rate))
            except Exception:
                pass

            try:
                req = _ur.Request(
                    f"{API_URL}/plans",
                    headers={"Accept": "application/json", "User-Agent": "KODATA-LAB/1.0"},
                )
                with _ur.urlopen(req, timeout=8) as r:
                    product = self._config.get("product") or "lab"
                    plans = [p for p in _js.loads(r.read())
                             if p.get("is_active", True)
                             and p.get("product", "pharmacy") == product]

                grouped: dict = {}
                for p in plans:
                    d = int(p.get("duration_days", 365))
                    grouped.setdefault(d, []).append(p)
                for d in grouped:
                    grouped[d].sort(key=lambda p: int(p.get("max_devices", 1)))

                self._root.after(0, _build_tabs, grouped, ugx_rate)
            except Exception:
                self._root.after(0, lambda: loading_lbl.configure(
                    text="Could not load plans — check your internet connection.\n"
                         "You can still enter your license key manually.",
                    fg=_MUTED,
                ))

        threading.Thread(target=_fetch, daemon=True).start()

    # ── step 1b : checkout / payment ──────────────────────────────────────────

    def _show_checkout(self, plan: dict) -> None:
        self._clear_body()
        self._set_step("Step 1 of 2")
        self._checkout_plan = plan

        import datetime as _dt
        price    = float(plan.get("price", 0))
        is_free  = price == 0
        ugx_rate = self._ugx_rate
        days     = int(plan.get("duration_days", 365))
        period, dur_long = _duration_str(days)

        current_key = getattr(self, "_current_license_key", "")
        base_date   = _dt.date.today()
        if current_key and _LICENSE_PATH.exists():
            try:
                from license.encryption import decrypt
                conn = sqlite3.connect(str(_LICENSE_PATH))
                row = conn.execute(
                    "SELECT expires_at FROM license WHERE id=1"
                ).fetchone()
                conn.close()
                if row:
                    exp = _dt.datetime.fromisoformat(decrypt(row[0])).date()
                    if exp > base_date:
                        base_date = exp
            except Exception:
                pass
        expires_at = base_date + _dt.timedelta(days=days)

        _label(self._body, plan["label"], size=13, bold=True).pack(pady=(0, 4))
        _label(self._body,
               f"{dur_long} — valid until {expires_at.isoformat()}",
               size=9, color=_MUTED).pack(pady=(0, 20))

        card = tk.Frame(self._body, bg="#f8f9fa", padx=18, pady=16)
        card.pack(fill="x")
        if is_free:
            tk.Label(card, text="Free", font=(_FONT, 22, "bold"),
                     bg="#f8f9fa", fg=_SUCCESS).pack()
        else:
            tk.Label(card, text=f"${price:,.2f}", font=(_FONT, 22, "bold"),
                     bg="#f8f9fa", fg=_HEADER_BG).pack()
            tk.Label(card, text=f"UGX {price*ugx_rate:,.0f}  ·  paid via PesaPal",
                     font=(_FONT, 9), bg="#f8f9fa", fg=_MUTED).pack()

        form = tk.Frame(self._body, bg=_BODY_BG)
        form.pack(fill="x", pady=(20, 0))

        def _row(lbl_text: str, placeholder: str) -> tk.Entry:
            tk.Label(form, text=lbl_text, font=(_FONT, 9, "bold"),
                     bg=_BODY_BG, fg=_TEXT, anchor="w").pack(fill="x", pady=(8, 2))
            e = _entry(form, placeholder=placeholder)
            e.pack(fill="x", ipady=5)
            return e

        name_entry  = _row("Full Name",     "Your name")
        email_entry = _row("Email Address", "you@example.com")
        phone_entry = None if is_free else _row("Phone Number", "07XXXXXXXX")

        status_lbl = tk.Label(self._body, text="", font=(_FONT, 9),
                               bg=_BODY_BG, fg=_DANGER, wraplength=440)
        status_lbl.pack(pady=10)

        btn_row = tk.Frame(self._body, bg=_BODY_BG)
        btn_row.pack()

        def _proceed():
            name  = name_entry.get().strip()
            email = email_entry.get().strip()
            if not name or "@" not in email:
                status_lbl.configure(text="Please enter your name and a valid email.")
                return

            proceed_btn.configure(state="disabled")
            status_lbl.configure(text="Processing…", fg=_BTN_BG)

            if is_free:
                def _get_free():
                    result = _post_json(f"{API_URL}/license/free", {
                        "plan_id": plan.get("id"),
                        "customer_name": name, "customer_email": email,
                    })
                    self._root.after(0, _on_free, result)

                def _on_free(result: Optional[dict]) -> None:
                    proceed_btn.configure(state="normal")
                    if result is None or result.get("status") != "ok":
                        status_lbl.configure(
                            text=(result or {}).get(
                                "message", "Could not reach the server. Try again."),
                            fg=_DANGER,
                        )
                        return
                    self._show_license(result.get("license_key", ""))

                threading.Thread(target=_get_free, daemon=True).start()
            else:
                def _pay():
                    payload = {
                        "plan_id": plan.get("id"),
                        "customer_name": name, "customer_email": email,
                        "customer_phone": phone_entry.get().strip(),
                    }
                    # Renewing after the free period / expiry: extend this key
                    # instead of buying a new one.
                    if current_key:
                        payload["upgrade_from_key"] = current_key
                    result = _post_json(f"{API_URL}/payment/initiate", payload)
                    self._root.after(0, _on_payment, result)

                def _on_payment(result: Optional[dict]) -> None:
                    proceed_btn.configure(state="normal")
                    if result is None or not result.get("redirect_url"):
                        status_lbl.configure(
                            text=(result or {}).get(
                                "message", "Could not start payment. Try again."),
                            fg=_DANGER,
                        )
                        return
                    import webbrowser
                    webbrowser.open(result["redirect_url"])
                    self._show_payment_pending()

                threading.Thread(target=_pay, daemon=True).start()

        proceed_text = "Get Free License  →" if is_free else "Pay with PesaPal  →"
        proceed_bg   = _SUCCESS               if is_free else "#e67e22"
        proceed_btn = _btn(btn_row, proceed_text, _proceed, bg=proceed_bg)
        proceed_btn.pack(side="left", padx=(0, 8))
        _btn(btn_row, "← Back", self._show_plans, bg="#636e72").pack(side="left")

    def _show_payment_pending(self) -> None:
        self._clear_body()
        self._set_step("Awaiting Payment")
        _label(self._body, "Complete Payment in Your Browser",
               size=13, bold=True).pack(pady=(20, 6))
        _label(self._body,
               "A payment page opened in your browser. Once payment completes,\n"
               "click below to activate your license.",
               size=9, color=_MUTED, wrap=440).pack(pady=(0, 20))
        btn_row = tk.Frame(self._body, bg=_BODY_BG)
        btn_row.pack()
        renew_key = getattr(self, "_current_license_key", "")
        _btn(btn_row, "I've Paid — Continue  →",
             lambda: self._show_license(renew_key, auto_activate=bool(renew_key))
             ).pack(side="left", padx=(0, 8))
        _btn(btn_row, "← Back", self._show_plans, bg="#636e72").pack(side="left")

    # ── step 2 : license activation ───────────────────────────────────────────

    def _show_license(self, prefill_key: str = "", auto_activate: bool = False) -> None:
        self._clear_body()
        self._set_step("Step 2 of 2")

        _label(self._body, "Activate Your License", size=13, bold=True).pack(pady=(0, 4))
        _label(self._body,
               f"Enter the license key you received when you purchased {self._brand()}.",
               size=9, color=_MUTED, wrap=440).pack(pady=(0, 20))

        form = tk.Frame(self._body, bg=_BODY_BG)
        form.pack(fill="x")
        tk.Label(form, text="License Key",
                 font=(_FONT, 9, "bold"), bg=_BODY_BG, fg=_TEXT,
                 anchor="w").pack(fill="x", pady=(0, 4))

        key_var = tk.StringVar(value=prefill_key)
        key_entry = tk.Entry(form, textvariable=key_var,
                             font=(_FONT, 13), relief="solid", bd=1,
                             highlightthickness=1,
                             highlightbackground=_BORDER,
                             highlightcolor=_BTN_BG,
                             fg=_TEXT, bg="#f8f9fa",
                             justify="center")
        key_entry.pack(fill="x", ipady=6)
        key_entry.focus_set()

        def _format_key(*_):
            raw = key_var.get().upper().replace("-", "").replace(" ", "")
            raw = raw[:16]
            parts = [raw[i:i+4] for i in range(0, len(raw), 4)]
            formatted = "-".join(parts)
            if key_var.get() != formatted:
                key_var.set(formatted)
                key_entry.icursor(tk.END)

        key_var.trace_add("write", _format_key)

        status_lbl = tk.Label(self._body, text="", font=(_FONT, 9),
                               bg=_BODY_BG, wraplength=440)
        status_lbl.pack(pady=10)

        action_row = tk.Frame(self._body, bg=_BODY_BG)
        action_row.pack(fill="x", pady=(8, 0))
        _btn(
            action_row, "← Back to Plans", self._show_plans,
            bg="#636e72",
        ).pack(side="left")
        act_btn = _btn(action_row, "Activate License", None)
        act_btn.pack(side="right")

        def _activate():
            key = key_var.get().strip()
            if len(key) < 19:
                status_lbl.configure(
                    text="Please enter a valid license key (format: XXXX-XXXX-XXXX-XXXX).",
                    fg=_DANGER,
                )
                return

            status_lbl.configure(text="Checking license…", fg=_BTN_BG)
            act_btn.configure(state="disabled")

            def _do_lookup():
                api_url = self._config.get("api_url", API_URL).rstrip("/")
                result = _get_json(f"{api_url}/license/lookup", {"license_key": key})
                self._root.after(0, _on_lookup, result)

            def _on_lookup(result: Optional[dict]) -> None:
                _log(f"lookup result: {result}")
                if result is None:
                    act_btn.configure(state="normal")
                    status_lbl.configure(
                        text="Could not reach the activation server.\n"
                             "Please check your internet connection and try again.",
                        fg=_DANGER,
                    )
                    return

                if result.get("status") != "ok":
                    act_btn.configure(state="normal")
                    status_lbl.configure(
                        text=result.get("message", "License key not recognised."),
                        fg=_DANGER,
                    )
                    return

                if not result.get("is_valid", True):
                    act_btn.configure(state="normal")
                    status_lbl.configure(
                        text="This license has expired. Please renew it first.",
                        fg=_DANGER,
                    )
                    return

                expected_product = self._config.get("product") or "lab"
                actual_product = result.get("product")
                if actual_product != expected_product:
                    act_btn.configure(state="normal")
                    expected_name = "Dentistry" if expected_product == "dentistry" else "Lab"
                    actual_name = "Dentistry" if actual_product == "dentistry" else "Lab"
                    status_lbl.configure(
                        text=f"This is a {actual_name} license. Please use a {expected_name} license.",
                        fg=_DANGER,
                    )
                    return

                _do_activate()

            def _do_activate() -> None:
                status_lbl.configure(text="Activating…", fg=_BTN_BG)

                def _run():
                    api_url = self._config.get("api_url", API_URL).rstrip("/")
                    from license.machine_id import get_machine_id
                    mid = get_machine_id()
                    result = _post_json(
                        f"{api_url}/license/activate",
                        {"license_key": key, "machine_id": mid, "role": "single"},
                    )
                    self._root.after(0, _on_activate, result, key, mid)

                threading.Thread(target=_run, daemon=True).start()

            def _on_activate(result: Optional[dict], key: str, mid: str) -> None:
                _log(f"activate result: {result}")
                act_btn.configure(state="normal")
                if result is None:
                    status_lbl.configure(
                        text="Could not reach the activation server.\n"
                             "Please check your internet connection and try again.",
                        fg=_DANGER,
                    )
                    return

                status = result.get("status", "")
                if status not in ("active", "ok", "success"):
                    msg = result.get("message", "Activation failed. Please check your key.")
                    status_lbl.configure(text=msg, fg=_DANGER)
                    return

                try:
                    self._config["license_key"] = key
                    with open(_CONFIG_PATH, "w") as cf:
                        json.dump(self._config, cf, indent=2)

                    _ensure_cryptography()
                    from license.encryption import encrypt
                    expires_at = result.get("expires_at", "2099-12-31T23:59:59")
                    plan       = result.get("plan", "standard")
                    max_dev    = int(result.get("max_devices", 1))
                    import datetime
                    now_str = datetime.datetime.now().isoformat()

                    conn = sqlite3.connect(str(_LICENSE_PATH))
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS license (
                            id          INTEGER PRIMARY KEY,
                            license_key TEXT NOT NULL,
                            machine_id  TEXT NOT NULL,
                            plan        TEXT,
                            max_devices INTEGER,
                            expires_at  TEXT NOT NULL,
                            last_verified TEXT,
                            grace_days  INTEGER NOT NULL DEFAULT 7
                        )
                    """)
                    conn.execute("""
                        INSERT OR REPLACE INTO license
                            (id, license_key, machine_id, plan, max_devices,
                             expires_at, last_verified, grace_days)
                        VALUES (1, ?, ?, ?, ?, ?, ?, 7)
                    """, (
                        encrypt(key),
                        encrypt(mid),
                        plan,
                        max_dev,
                        encrypt(expires_at),
                        encrypt(now_str),
                    ))
                    conn.commit()
                    conn.close()

                    status_lbl.configure(text="✓  Activated successfully!", fg=_SUCCESS)
                    self._root.after(1200, self._root.destroy)
                except Exception as exc:
                    _log(f"  -> failed saving license locally: {type(exc).__name__}: {exc}\n"
                         f"{traceback.format_exc()}")
                    status_lbl.configure(
                        text=f"Activation succeeded on the server, but saving the license "
                             f"locally failed:\n{exc}",
                        fg=_DANGER,
                    )

            threading.Thread(target=_do_lookup, daemon=True).start()

        act_btn.configure(command=_activate)
        key_entry.bind("<Return>", lambda _: _activate())
        if auto_activate and prefill_key:
            self._root.after(300, _activate)

    # ── lifecycle ─────────────────────────────────────────────────────────────

    def _on_close(self) -> None:
        sys.exit(0)

    def _show_upgrade_plans(self) -> None:
        """Like _show_plans but used for renewals — current key extends expiry."""
        self._current_license_key = self._read_current_key()
        self._show_plans()

    def _read_current_key(self) -> str:
        if not _LICENSE_PATH.exists():
            return ""
        try:
            from license.encryption import decrypt
            conn = sqlite3.connect(str(_LICENSE_PATH))
            row  = conn.execute("SELECT license_key FROM license WHERE id=1").fetchone()
            conn.close()
            return decrypt(row[0]) if row else ""
        except Exception:
            return ""

    def run(self) -> None:
        self._root.mainloop()


# ── public entry point ────────────────────────────────────────────────────────

def run_wizard_if_needed() -> None:
    """
    Call once at startup (before check_license).
    Returns immediately if both config.json and app_license.db exist.
    """
    config_ok  = _CONFIG_PATH.exists()
    license_ok = _LICENSE_PATH.exists()

    if config_ok and license_ok:
        return

    skip_to_license = config_ok and not license_ok

    _ensure_cryptography()
    wizard = _Wizard()
    wizard._start(skip_to_license)
    wizard.run()


def run_upgrade_wizard() -> None:
    """
    Open the plan selection screen so the user can upgrade or renew.
    Call this from your app's Settings / About screen.
    """
    _ensure_cryptography()
    wizard = _Wizard()
    wizard._root.after(0, wizard._show_upgrade_plans)
    wizard.run()
