"""Cross-platform path, filename, cookie, and hashing utilities."""

from __future__ import annotations

import hashlib
import os
import re
import sys
import urllib.parse
from pathlib import Path

MAX_FILENAME_COMPONENT_LENGTH = 140


def get_app_base_path() -> Path:
    """Return the app root directory (works as plain script or PyInstaller bundle)."""
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        exe_dir = Path(sys.executable).resolve().parent
        internal_dir = exe_dir / "_internal"
        return internal_dir if internal_dir.is_dir() else exe_dir
    return Path(__file__).resolve().parent


def clean_filename(name: str) -> str:
    """Sanitize a filename across Windows, macOS, and Linux."""
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", str(name)).strip()
    if not cleaned:
        return "untitled_file"
    base, ext = os.path.splitext(cleaned)
    max_base = MAX_FILENAME_COMPONENT_LENGTH - len(ext)
    if len(base) > max_base > 0:
        base = base[:max_base]
    return (base + ext).rstrip(". ") or "untitled_file"


def clean_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", str(name))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return "untitled_folder"
    return cleaned[:MAX_FILENAME_COMPONENT_LENGTH].rstrip(". ") or "untitled_folder"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_cookie_string(cookie_string: str) -> dict[str, str]:
    """Parse 'name=value; name2=value2' into a dict."""
    cookies: dict[str, str] = {}
    if not cookie_string:
        return cookies
    for item in cookie_string.split(";"):
        parts = item.split("=", 1)
        if len(parts) == 2:
            name = parts[0].strip()
            value = parts[1].strip()
            if name:
                cookies[name] = value
    return cookies


def _cookie_target_host(target_domain: str | None) -> str | None:
    """Normalize a hostname, host:port, or URL used for cookie scoping."""
    if not target_domain:
        return None
    value = str(target_domain).strip().lower()
    if "://" in value:
        try:
            return (urllib.parse.urlsplit(value).hostname or "").rstrip(".") or None
        except ValueError:
            return None
    if value.startswith("[") and "]" in value:
        return value[1 : value.index("]")].rstrip(".")
    if value.count(":") == 1:
        host, port = value.rsplit(":", 1)
        if port.isdigit():
            value = host
    return value.rstrip(".") or None


def _cookie_domain_matches(host: str, domain: str) -> bool:
    """Match a cookie domain only at a dot boundary, never a bare suffix."""
    domain = domain.strip().lower().lstrip(".").rstrip(".")
    if not host or not domain:
        return False
    return host == domain or host.endswith("." + domain)


def load_cookies_from_netscape_file(
    filepath: str | Path,
    target_domain: str | None = None,
) -> dict[str, str]:
    """Load cookies from a 7-column Netscape cookies.txt file."""
    cookies: dict[str, str] = {}
    path = Path(filepath)
    if not path.is_file():
        return cookies
    host_match = _cookie_target_host(target_domain)
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 7:
                continue
            domain, name, value = parts[0].lower(), parts[5], parts[6]
            if not name:
                continue
            if host_match:
                if _cookie_domain_matches(host_match, domain):
                    cookies[name] = value
            else:
                cookies[name] = value
    except Exception:
        pass
    return cookies


def prepare_cookie_header(
    cookie_text: str = "",
    cookie_file: str | Path | None = None,
    app_dir: Path | None = None,
    target_domain: str | None = None,
) -> tuple[str, str | None]:
    """Return (Cookie header string, resolved cookies.txt path if any)."""
    resolved_file: str | None = None
    cookies: dict[str, str] = {}

    if cookie_file and Path(cookie_file).is_file():
        resolved_file = str(Path(cookie_file))
        cookies = load_cookies_from_netscape_file(resolved_file, target_domain)
    elif app_dir:
        default_file = app_dir / "cookies.txt"
        if default_file.is_file():
            resolved_file = str(default_file)
            cookies = load_cookies_from_netscape_file(resolved_file, target_domain)

    if not cookies and cookie_text.strip():
        cookies = parse_cookie_string(cookie_text.strip())

    header = "; ".join(f"{k}={v}" for k, v in cookies.items())
    if any(ord(char) < 32 or ord(char) == 127 for char in header):
        raise ValueError("cookie header contains control characters")
    return header, resolved_file
