#!/usr/bin/env python3
"""Install a pinned, checksum-verified yt-dlp build into the archive's bin/.

The archiver runs yt-dlp as a subprocess, so the binary has to be trustworthy.
Downloading whatever ``releases/latest`` happens to be and marking it
executable turns "install yt-dlp" into first-run code execution from an
unverified source. This helper pins one release, verifies its SHA-256 against
the hash published with that release, and installs nothing on a mismatch.

    python3 fetch_ytdlp.py --dest bin          # install the pinned build
    python3 fetch_ytdlp.py --dest bin --check  # report an existing install

To bump the pin: add the new release's two asset hashes to PINS and change
YTDLP_VERSION. The hashes are the ones yt-dlp publishes in the release's
``SHA2-256SUMS`` file.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

# The pinned release and the SHA-256 of its two release assets.
YTDLP_VERSION = "2026.12.12"
PINS: dict[str, dict[str, str]] = {
    "2026.12.12": {
        "yt-dlp": "64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf",
        "yt-dlp.exe": "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
    },
}

RELEASE_URL = "https://github.com/yt-dlp/yt-dlp/releases/download/{version}/{name}"
CHUNK = 1024 * 1024


def asset_name() -> str:
    """The release asset that matches this machine."""
    if os.name == "nt" or platform.system() == "Windows":
        return "yt-dlp.exe"
    return "yt-dlp"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path) -> None:
    request = urllib.request.Request(
        url, headers={"User-Agent": "PortableWebArchive/1.0"}
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        with dest.open("wb") as out:
            while True:
                chunk = response.read(CHUNK)
                if not chunk:
                    break
                out.write(chunk)


def install(dest_dir: Path) -> Path:
    """Download, verify and install the pinned yt-dlp build.

    Raises SystemExit on a checksum mismatch without touching dest_dir.
    """
    name = asset_name()
    pins = PINS.get(YTDLP_VERSION, {})
    expected = pins.get(name)
    if not expected:
        raise SystemExit(
            f"No pinned checksum for {name} at yt-dlp {YTDLP_VERSION}; "
            "add it to PINS in fetch_ytdlp.py."
        )
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / name
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp) / name
        url = RELEASE_URL.format(version=YTDLP_VERSION, name=name)
        print(f"Downloading yt-dlp {YTDLP_VERSION} ({name})...", flush=True)
        download(url, staged)
        actual = sha256_of(staged)
        if actual != expected:
            raise SystemExit(
                "Refusing to install yt-dlp: SHA-256 mismatch.\n"
                f"  expected {expected}\n"
                f"  actual   {actual}\n"
                f"  file     {staged}\n"
                "Nothing was installed. Re-run once the network is trusted, "
                "or install yt-dlp yourself."
            )
        shutil.copyfile(staged, target)
    try:
        target.chmod(0o755)
    except OSError:
        pass
    print(f"Installed yt-dlp {YTDLP_VERSION} -> {target}")
    return target


def check(dest_dir: Path) -> int:
    name = asset_name()
    target = dest_dir / name
    if not target.is_file():
        print(f"No yt-dlp at {target}")
        return 1
    actual = sha256_of(target)
    expected = PINS.get(YTDLP_VERSION, {}).get(name, "")
    if expected and actual == expected:
        print(f"yt-dlp at {target} matches the pinned {YTDLP_VERSION} build")
    else:
        print(
            f"yt-dlp at {target} (sha256 {actual}) is not the pinned "
            f"{YTDLP_VERSION} build"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=Path("bin"))
    parser.add_argument(
        "--check", action="store_true", help="report an existing install instead"
    )
    args = parser.parse_args(argv)
    if args.check:
        return check(args.dest)
    try:
        install(args.dest)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 — the launcher prints this
        print(f"Could not install yt-dlp: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
