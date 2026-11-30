# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec — web UI only, no Qt/PySide6.
# Build: pyinstaller --noconfirm subtitle_studio_web.spec
from pathlib import Path

block_cipher = None
root = Path(SPECPATH)

datas = [
    (str(root / "app" / "static"), "app/static"),
    (str(root / "samples"), "samples"),
]

a = Analysis(
    [str(root / "run_web_exe.py")],
    pathex=[str(root)],
    binaries=[],
    datas=datas,
    hiddenimports=["app", "app.web", "app.cues", "app.subtitle_io", "app.settings",
                   "app.review", "app.providers", "app.providers.base",
                   "app.providers.mock", "app.providers.gemini_stub"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PySide6", "PyQt5", "PyQt6", "tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="SubtitleStudioWeb",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # keep console for logs; set False for silent windowed exe
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
