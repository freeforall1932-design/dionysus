#!/usr/bin/env python3
"""Assemble a real-app style Windows folder (windeployqt-inspired layout).

After `pyinstaller subtitle_studio_web.spec` produces dist/SubtitleStudioWeb.exe,
this copies:
  SubtitleStudioWeb/SubtitleStudioWeb.exe
  SubtitleStudioWeb/subtitle-studio-offline.html
  SubtitleStudioWeb/HOW_TO_RUN.txt
  SubtitleStudioWeb/README-app.txt
into a zip suitable for double-click use (no Python install).

Qt is not used; the exe embeds the stdlib server and opens the browser.
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE = ROOT / "dist" / "SubtitleStudioWeb.exe"
OFFLINE = ROOT / "DIST" / "subtitle-studio-offline.html"
HOWTO = ROOT / "DIST_HOW_TO_RUN.txt"


def main() -> int:
    if not EXE.is_file():
        raise SystemExit(f"missing {EXE} — run pyinstaller first")
    app_dir = ROOT / "dist" / "SubtitleStudioWeb"
    app_dir.mkdir(parents=True, exist_ok=True)
    (app_dir / "SubtitleStudioWeb.exe").write_bytes(EXE.read_bytes())
    if OFFLINE.is_file():
        (app_dir / "subtitle-studio-offline.html").write_bytes(OFFLINE.read_bytes())
    if HOWTO.is_file():
        (app_dir / "HOW_TO_RUN.txt").write_bytes(HOWTO.read_bytes())
    (app_dir / "README-app.txt").write_text(
        "Subtitle Studio (web UI packaged as a desktop-style exe)\\n"
        "===========================================================\\n"
        "Double-click SubtitleStudioWeb.exe.\\n"
        "A local server starts and your default browser opens the app window.\\n"
        "This is intentional: no Qt/OpenGL required; the browser is the UI shell.\\n"
        "\\n"
        "Folder layout mirrors windeployqt-style distribution:\\n"
        "  everything needed is in this folder; copy the whole folder.\\n",
        encoding="utf-8",
    )
    zip_path = ROOT / "dist" / "SubtitleStudioWeb-win64.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(app_dir.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(app_dir.parent).as_posix())
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"wrote {zip_path} ({zip_path.stat().st_size} bytes)")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
