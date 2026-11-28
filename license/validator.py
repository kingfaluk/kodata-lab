"""
License validation: online verification with offline grace-period fallback.
Call check_license() once at startup, before the main app window opens.
"""
import json
import socket
import sqlite3
import sys
import datetime
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from typing import Optional

if getattr(sys, "frozen", False):
    _ROOT = Path(sys.executable).parent
else:
    _ROOT = Path(__file__).parent.parent
_LICENSE_DB = _ROOT / "app_license.db"
_CONFIG     = _ROOT / "config.json"

_SIDEBAR_BG = "#1a2e4a"
_DANGER     = "#e74c3c"
_FG_LIGHT   = "#ecf0f1"
_INFO       = "#2980b9"


# ── helpers ───────────────────────────────────────────────────────────────────

def _read_config() -> dict:
    if not _CONFIG.exists():
        return {}
    with open(_CONFIG) as f:
        return json.load(f)


def _has_internet(host: str = "8.8.8.8", port: int = 53, timeout: int = 3) -> bool:
    try:
        socket.setdefaulttimeout(timeout)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((host, port))
        return True
    except OSError:
        return False


def _post_json(url: str, payload: dict) -> Optional[dict]:
    import json as _json
    import urllib.error
    import urllib.request
    try:
        data = _json.dumps(payload).encode()
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "KODATA-LAB/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return _json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        # "expired" / "invalid" come back as HTTP 403 with a JSON body — read
        # it, otherwise an expired key looks like "server unreachable".
        try:
            return _json.loads(exc.read())
        except Exception:
            return None
    except Exception:
        return None


# ── UI helpers ────────────────────────────────────────────────────────────────

def _lock_app(message: str, renew: bool = False) -> None:
    """Show the lock screen. Exits the process — unless `renew` is set and the
    customer chooses to pay: then the renewal wizard opens, and once it has
    re-activated the key the license is checked again and the app opens."""
    chose_renew = {"value": False}

    def _renew() -> None:
        chose_renew["value"] = True
        root.destroy()

    root = tk.Tk()
    root.title("KODATA LAB — License Error")
    root.geometry("520x300")
    root.resizable(False, False)
    root.configure(bg=_SIDEBAR_BG)
    root.eval("tk::PlaceWindow . center")

    tk.Label(
        root, text="Access Denied",
        font=("Segoe UI", 16, "bold"), bg=_SIDEBAR_BG, fg=_DANGER,
    ).pack(pady=(44, 8))
    tk.Label(
        root, text=message,
        font=("Segoe UI", 10), bg=_SIDEBAR_BG, fg=_FG_LIGHT,
        wraplength=420, justify="center",
    ).pack(pady=(0, 20))
    btn_row = tk.Frame(root, bg=_SIDEBAR_BG)
    btn_row.pack()
    if renew:
        tk.Button(
            btn_row, text="  Renew / Pay Now  ", command=_renew,
            font=("Segoe UI", 10, "bold"), bg="#27ae60", fg="white",
            relief="flat", padx=16, pady=6, cursor="hand2",
        ).pack(side="left", padx=(0, 10))
    tk.Button(
        btn_row, text="  Close  ", command=root.destroy,
        font=("Segoe UI", 10, "bold"), bg=_DANGER, fg="white",
        relief="flat", padx=16, pady=6, cursor="hand2",
    ).pack(side="left")
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()

    if chose_renew["value"]:
        from setup.wizard import run_upgrade_wizard
        run_upgrade_wizard()   # returns once the renewed key is re-activated
        check_license()        # re-check; opens the app if now valid
        return
    sys.exit(1)


def _show_warning_dialog(days_left: int) -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showwarning(
        "License Verification — KODATA LAB",
        f"Could not reach the license server.\n\n"
        f"You have {days_left} grace day(s) remaining before the app locks.\n"
        f"Please connect to the internet to verify your license.",
    )
    root.destroy()


# ── license DB ────────────────────────────────────────────────────────────────

def _read_license_row() -> Optional[tuple]:
    if not _LICENSE_DB.exists():
        return None
    conn = sqlite3.connect(str(_LICENSE_DB))
    try:
        row = conn.execute(
            "SELECT license_key, machine_id, plan, max_devices, "
            "expires_at, last_verified, grace_days FROM license WHERE id = 1"
        ).fetchone()
    finally:
        conn.close()
    return row


def _save_verification(expires_at: str, plan: str) -> None:
    from .encryption import encrypt
    now_enc = encrypt(datetime.datetime.now().isoformat())
    # Normalise to naive ISO string so future comparisons don't fail
    _dt     = datetime.datetime.fromisoformat(expires_at).replace(tzinfo=None)
    exp_enc = encrypt(_dt.isoformat())
    conn = sqlite3.connect(str(_LICENSE_DB))
    try:
        conn.execute(
            "UPDATE license SET expires_at = ?, last_verified = ?, plan = ? WHERE id = 1",
            (exp_enc, now_enc, plan),
        )
        conn.commit()
    finally:
        conn.close()


# ── public entry point ────────────────────────────────────────────────────────

def check_license() -> None:
    """
    Called once at startup (after run_wizard_if_needed).
    Exits the process if the license is invalid or expired.
    """
    from .encryption import decrypt
    from .machine_id import get_machine_id

    row = _read_license_row()
    if row is None:
        _lock_app(
            "No license found.\n\n"
            "Please run the setup wizard to activate your license."
        )
        return

    # Decrypt sensitive fields
    try:
        license_key    = decrypt(row[0])
        stored_mid     = decrypt(row[1])
        expires_at_str = decrypt(row[4])
        last_ver_str   = decrypt(row[5]) if row[5] else None
    except Exception:
        _lock_app(
            "License data could not be read.\n\n"
            "This may be caused by a hardware change.\n"
            "Please contact support to reactivate."
        )
        return

    plan        = row[2] or "standard"
    grace_days  = row[6] or 7

    # Machine ID check
    if stored_mid != get_machine_id():
        _lock_app(
            "This license is not valid for this computer.\n\n"
            "Please contact support."
        )
        return

    now        = datetime.datetime.now()
    expires_at = datetime.datetime.fromisoformat(expires_at_str).replace(tzinfo=None)

    # Local expiry — don't lock yet: the customer may have paid (or admin may
    # have extended the key) since the last check, so ask the server first.
    locally_expired = expires_at < now

    # Online verification
    cfg     = _read_config()
    api_url = cfg.get("api_url", "").rstrip("/")

    if _has_internet() and api_url:
        result = _post_json(
            f"{api_url}/license/verify",
            {"license_key": license_key, "machine_id": stored_mid},
        )
        if result is not None:
            status = result.get("status", "")
            if status == "active":
                expected_product = cfg.get("product") or "lab"
                if result.get("product") != expected_product:
                    _lock_app(
                        "This license belongs to a different KODATA product.\n\n"
                        "Please activate the correct product license."
                    )
                    return
                _save_verification(
                    result.get("expires_at", expires_at_str),
                    result.get("plan", plan),
                )
                return  # open app normally
            elif status == "expired":
                _lock_app(
                    "Your subscription or free period has ended.\n\n"
                    "Please pay to continue using KODATA LAB. "
                    "Your data is safe and will be there when you renew.",
                    renew=True,
                )
                return
            else:  # "invalid" or unknown
                _lock_app(
                    "License invalid.\n\n"
                    "Please contact support."
                )
                return
        # Server unreachable — fall through to grace period

    # Offline and the local expiry has passed — must reach the server.
    if locally_expired:
        _lock_app(
            "Your subscription or free period has ended.\n\n"
            "Please pay to continue using KODATA LAB. If you have already paid, "
            "connect to the internet and open the app again.",
            renew=True,
        )
        return

    # Offline grace period
    if last_ver_str is None:
        _lock_app(
            "Cannot verify your license — no internet connection.\n\n"
            "Please connect to the internet to activate."
        )
        return

    last_verified  = datetime.datetime.fromisoformat(last_ver_str)
    days_elapsed   = (now - last_verified).days
    days_remaining = grace_days - days_elapsed

    if days_remaining <= 0:
        _lock_app(
            f"License verification is {abs(days_remaining)} day(s) overdue.\n\n"
            "Please connect to the internet to verify your license."
        )
        return

    _show_warning_dialog(days_remaining)
    # App opens normally after warning is dismissed
