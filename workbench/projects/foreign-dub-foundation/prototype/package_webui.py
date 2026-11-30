#!/usr/bin/env python3
"""Build a portable zip of the web UI (no Qt, no third-party deps).

Usage: python3 package_webui.py [--out DIST]
Default output: DIST/subtitle-studio-web-<version>.zip
"""
from __future__ import annotations

import argparse
import hashlib
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INCLUDE = [
    "README.md",
    "package_real_app.py",
    "DIST_HOW_TO_RUN.txt",
    "run_web.py",
    "run_web_exe.py",
    "package_webui.py",
    "build_standalone_html.py",
    "subtitle_studio_web.spec",
    "requirements.txt",
    ".gitignore",
    "app",
    "samples",
    "tests",
]
EXCLUDE_DIRS = {"__pycache__", ".venv", ".mypy_cache"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def iter_files() -> list[Path]:
    files: list[Path] = []
    for name in INCLUDE:
        p = ROOT / name
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if not f.is_file():
                    continue
                if any(part in EXCLUDE_DIRS for part in f.parts):
                    continue
                if f.suffix in EXCLUDE_SUFFIX:
                    continue
                files.append(f)
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "DIST"))
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    zip_path = out_dir / f"subtitle-studio-web-{stamp}.zip"
    files = iter_files()
    if not files:
        raise SystemExit("no files to package")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            arc = Path("subtitle-studio-web") / f.relative_to(ROOT)
            zf.write(f, arc.as_posix())
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    print(f"wrote {zip_path} ({zip_path.stat().st_size} bytes)")
    print(f"sha256={digest}")
    print(f"files={len(files)}")
    # sidecar checksum for CI
    (out_dir / (zip_path.name + ".sha256")).write_text(
        f"{digest}  {zip_path.name}\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
