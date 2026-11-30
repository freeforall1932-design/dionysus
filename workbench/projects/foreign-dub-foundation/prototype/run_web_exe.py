#!/usr/bin/env python3
"""PyInstaller entry: one console/window exe that serves the web UI.

No Qt. Bundles app/ + static/ + samples/ so the exe is self-contained.
"""
from __future__ import annotations

import sys
from pathlib import Path


def _bundle_root() -> Path:
    """Folder that contains app/, static is under app/static, samples/."""
    if getattr(sys, "frozen", False):
        # onefile: PyInstaller extracts to sys._MEIPASS
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def main() -> int:
    root = _bundle_root()
    # Ensure import path for app package when frozen
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    # When frozen, app lives at root/app — static path resolution in web.py
    # uses Path(__file__), which PyInstaller keeps under _MEIPASS/app/web.py.
    from app.web import main as web_main

    # Default: local only, open browser (exe UX)
    argv = sys.argv[1:]
    return web_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
