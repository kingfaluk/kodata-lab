# -*- mode: python ; coding: utf-8 -*-
import sys
import os
from pathlib import Path
import customtkinter
import ttkbootstrap

APP_DIR = Path(SPECPATH)

ctk_dir = Path(customtkinter.__file__).parent
ctk_datas = [(str(ctk_dir / "assets"), "customtkinter/assets")]

# ── ttkbootstrap theme assets ─────────────────────────────────────────────────
# Older ttkbootstrap releases shipped icons under an "assets" folder; newer
# ones (1.x) embed them in icons.py instead, so only bundle the dirs that
# actually exist in whatever version is installed.
ttkbootstrap_dir = Path(ttkbootstrap.__file__).parent
ttkbootstrap_datas = [
    (str(ttkbootstrap_dir / sub), f"ttkbootstrap/{sub}")
    for sub in ("themes", "assets")
    if (ttkbootstrap_dir / sub).is_dir()
]

# ── reportlab data files (fonts/encodings it loads at runtime) ───────────────
import reportlab
reportlab_dir = Path(reportlab.__file__).parent
reportlab_datas = [
    (str(reportlab_dir / sub), f"reportlab/{sub}")
    for sub in ("fonts",)
    if (reportlab_dir / sub).is_dir()
]

# reportlab.graphics.barcode loads its widget submodules (code128, qr, etc.)
# dynamically at runtime rather than via a static `import` PyInstaller's
# analyzer can trace — without this, results_pdf.py's QR-code signature
# block fails with "No module named reportlab.graphics.barcode.code128" and
# the app reports reportlab as missing entirely, even though core reportlab
# (used by every other PDF screen) works fine.
from PyInstaller.utils.hooks import collect_submodules
reportlab_barcode_submodules = collect_submodules("reportlab.graphics.barcode")

a = Analysis(
    [str(APP_DIR / "main.py")],
    pathex=[str(APP_DIR)],
    binaries=[],
    datas=[
        # App logo asset
        (str(APP_DIR / "data" / "image.png"), "data"),
        *ctk_datas,
        *ttkbootstrap_datas,
        *reportlab_datas,
    ],
    hiddenimports=[
        # default account passwords (git-ignored, optional)
        "database.seed_credentials",
        # cryptography (license encryption)
        "cryptography",
        "cryptography.fernet",
        "cryptography.hazmat.primitives.kdf.pbkdf2",
        "cryptography.hazmat.primitives.hashes",
        "cryptography.hazmat.backends",
        "cryptography.hazmat.backends.openssl",
        "cryptography.hazmat.backends.openssl.backend",
        # ttkbootstrap
        "customtkinter",
        "ttkbootstrap",
        "ttkbootstrap.themes",
        "ttkbootstrap.style",
        # pillow
        "PIL",
        "PIL.Image",
        "PIL.ImageTk",
        # reportlab (PDF exports — results, receipts, reports, accounting)
        "reportlab",
        "reportlab.pdfgen",
        "reportlab.pdfgen.canvas",
        "reportlab.platypus",
        "reportlab.lib",
        "reportlab.lib.pagesizes",
        "reportlab.lib.styles",
        "reportlab.lib.units",
        "reportlab.lib.colors",
        "reportlab.lib.utils",
        "reportlab.pdfbase",
        "reportlab.pdfbase._fontdata",
        "reportlab.graphics",
        *reportlab_barcode_submodules,
        # qrcode (results PDF header QR code, via ui/pdf_export.py)
        "qrcode",
        "qrcode.image.pil",
        "qrcode.image.base",
        # tkinter
        "tkinter",
        "tkinter.ttk",
        "tkinter.messagebox",
        "tkinter.filedialog",
        "tkinter.font",
        # stdlib that PyInstaller sometimes misses
        "winreg",
        "uuid",
        "platform",
        "socket",
        "urllib.request",
        "urllib.parse",
        "urllib.error",
        "sqlite3",
        "json",
        "threading",
        "webbrowser",
        "hashlib",
        # desktop auto-updater
        "requests",
        "requests.adapters",
        "urllib3",
        "certifi",
        "packaging",
        "packaging.version",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Heavy packages not used by the app
        "numpy", "scipy", "pandas", "matplotlib",
        "cv2", "torch", "onnxruntime",
        "rembg", "moviepy", "imageio",
        "mysql", "mysql.connector",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KODATA_LAB",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # no black console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # No uac_admin=True — the app doesn't need elevation (pure SQLite, no
    # MySQL service install, unlike Pharmacy's wizard).
    icon=str(APP_DIR / "data" / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="KODATA_LAB",
)
