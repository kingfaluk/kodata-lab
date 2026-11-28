"""
Application entry point — KODATA LAB.
Usage:  python main.py
"""
import sys
import traceback
import tkinter as tk
import customtkinter as ctk
from tkinter import messagebox
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from database.db import init_db
from setup.wizard import run_wizard_if_needed
from license.validator import check_license
from backup_service import backup_if_due
from ui import prefs


def main() -> None:
    run_wizard_if_needed()
    check_license()

    try:
        init_db()
    except Exception as exc:
        root = ctk.CTk()
        root.withdraw()
        messagebox.showerror(
            "Database Error",
            f"Failed to initialise database:\n\n{exc}\n\n{traceback.format_exc()}",
        )
        root.destroy()
        sys.exit(1)

    try:
        from login_screen import LoginScreen
        ctk.set_default_color_theme("green")
        ctk.set_appearance_mode(
            "dark" if prefs.get_theme() == "dark" else "light")
        root = ctk.CTk()
        root.withdraw()
        try:
            backup_if_due()
        except Exception:
            pass
        LoginScreen(root)
        root.mainloop()
    except Exception as exc:
        messagebox.showerror(
            "Application Error",
            f"An unexpected error occurred:\n\n{exc}\n\n{traceback.format_exc()}",
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
