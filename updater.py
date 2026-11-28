"""Logged, non-blocking updater for KODATA Lab and Dentistry."""
import os
import queue
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from tkinter import TclError
from urllib.parse import urlparse

import customtkinter as ctk
import requests
from packaging.version import Version

from ui import theme
from version import __version__ as CURRENT_VERSION

# Release manifest (see docs/RELEASING.md). Point this at your own update host.
UPDATE_URL = "https://updates.example.com/kodata-lab/latest.json"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"KODATA-LAB-Updater/{CURRENT_VERSION}"
    ),
    "Accept": "application/json",
}


def _log(message):
    try:
        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
        path = base / "updater.log"
        try:
            with path.open("a", encoding="utf-8"):
                pass
        except OSError:
            path = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "KODATA LAB" / "updater.log"
            path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        with path.open("a", encoding="utf-8") as output:
            output.write(f"[{timestamp}] {message}\n")
    except OSError:
        pass


def check_for_update():
    try:
        _log(f"Checking {UPDATE_URL}; installed={CURRENT_VERSION}")
        response = requests.get(UPDATE_URL, timeout=(5, 20), headers=HEADERS)
        _log(
            f"Manifest HTTP {response.status_code}; "
            f"content-type={response.headers.get('content-type', '')}")
        response.raise_for_status()
        info = response.json()
        version, url = str(info.get("version", "")).strip(), str(info.get("url", "")).strip()
        if not version or urlparse(url).scheme != "https":
            raise ValueError("Invalid manifest")
        if Version(version) <= Version(CURRENT_VERSION):
            _log("No newer version")
            return None
        return {"version": version, "url": url, "notes": str(info.get("notes", "")).strip()}
    except Exception as exc:
        _log(f"Check failed: {type(exc).__name__}: {exc}")
        return None


class UpdateDialog(ctk.CTkToplevel):
    def __init__(self, root, info):
        super().__init__(root)
        self._app_root, self.info, self.events = root, info, queue.Queue()
        self.downloading = False
        self.title("KODATA Update")
        self.geometry("520x420")
        self.configure(fg_color=theme.page_bg())
        self.transient(root)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._later)
        card = ctk.CTkFrame(
            self, fg_color=theme.card_bg(), corner_radius=theme.RADIUS,
            border_width=1, border_color=theme.border())
        card.pack(fill="both", expand=True, padx=20, pady=20)
        ctk.CTkLabel(
            card, text="Update Available", text_color=theme.COLOR_INFO,
            font=theme.font_heading(22)).pack(anchor="w", padx=22, pady=(22, 4))
        ctk.CTkLabel(card, text=f"Version {info['version']} is ready (installed: {CURRENT_VERSION}).").pack(
            anchor="w", padx=22, pady=(0, 14))
        notes = ctk.CTkTextbox(
            card, height=160, wrap="word", fg_color=theme.input_bg(),
            text_color=theme.card_fg(), border_width=1,
            border_color=theme.border(), corner_radius=theme.RADIUS_SMALL,
            font=theme.font_normal(12))
        notes.pack(fill="both", expand=True, padx=22)
        notes.insert("1.0", info["notes"] or "Improvements and fixes.")
        notes.configure(state="disabled")
        self.status = ctk.CTkLabel(card, text="")
        self.progress = ctk.CTkProgressBar(card)
        self.progress.set(0)
        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(fill="x", padx=22, pady=20)
        self.later = ctk.CTkButton(buttons, text="Later", command=self._later,
                                   fg_color="transparent", border_width=1)
        self.later.pack(side="right")
        self.now = ctk.CTkButton(buttons, text="Update Now", command=self._start)
        self.now.pack(side="right", padx=8)
        self.after(100, self._poll)

    def _later(self):
        if not self.downloading:
            self.destroy()

    def _start(self):
        self.downloading = True
        self.later.configure(state="disabled")
        self.now.configure(state="disabled", text="Downloading...")
        self.status.pack(fill="x", padx=22, pady=(10, 0))
        self.progress.pack(fill="x", padx=22, pady=(4, 0))
        threading.Thread(target=self._download, daemon=True).start()

    def _download(self):
        path = None
        try:
            with requests.get(self.info["url"], stream=True, timeout=(5, 60), headers=HEADERS) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length", 0))
                fd, raw = tempfile.mkstemp(prefix="KODATA_LAB_Update_", suffix=".exe")
                os.close(fd)
                path = Path(raw)
                received = 0
                with path.open("wb") as output:
                    for chunk in response.iter_content(65536):
                        if chunk:
                            output.write(chunk)
                            received += len(chunk)
                            if total:
                                self.events.put(("progress", received / total))
            self.events.put(("done", path))
        except Exception as exc:
            if path:
                path.unlink(missing_ok=True)
            self.events.put(("error", str(exc)))

    def _poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "progress":
                    self.progress.set(min(value, 1))
                    self.status.configure(text=f"Downloading... {value * 100:.0f}%")
                elif kind == "error":
                    self.downloading = False
                    self.later.configure(state="normal")
                    self.now.configure(state="normal", text="Try Again")
                    self.status.configure(text=f"Download failed: {value}")
                    _log(f"Download failed: {value}")
                else:
                    subprocess.Popen([str(value), "/SILENT"])
                    self._app_root.destroy()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)


def maybe_show_update_dialog(root):
    result = queue.Queue(maxsize=1)
    _log("Startup update check invoked")
    threading.Thread(target=lambda: result.put(check_for_update()), daemon=True).start()

    def poll():
        try:
            info = result.get_nowait()
        except queue.Empty:
            try:
                root.after(100, poll)
            except (RuntimeError, TclError):
                pass
            return
        if info and root.winfo_exists():
            try:
                _log(f"Opening update dialog for version {info['version']}")
                UpdateDialog(root, info)
            except Exception as exc:
                _log(f"Update dialog failed: {type(exc).__name__}: {exc}")
        else:
            _log("Update dialog not shown: no newer update returned")
    root.after(100, poll)
