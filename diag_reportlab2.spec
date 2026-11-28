# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['_diag_reportlab2.py'],
    pathex=[],
    binaries=[],
    datas=[('E:\\SAAS\\venv\\Lib\\site-packages\\reportlab\\fonts', 'reportlab/fonts')],
    hiddenimports=['reportlab', 'reportlab.pdfgen', 'reportlab.pdfgen.canvas', 'reportlab.platypus', 'reportlab.lib', 'reportlab.lib.pagesizes', 'reportlab.lib.styles', 'reportlab.lib.units', 'reportlab.lib.colors', 'reportlab.lib.utils', 'reportlab.pdfbase', 'reportlab.pdfbase._fontdata', 'reportlab.graphics', 'reportlab.graphics.barcode'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='diag_reportlab2',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
