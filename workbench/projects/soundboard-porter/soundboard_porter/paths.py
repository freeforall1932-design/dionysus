"""Filesystem containment helpers for library-controlled paths."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath


_COMPONENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def safe_component(value: object, label: str) -> str:
    """Validate an identifier before using it as one path component."""
    text = str(value or "")
    if not _COMPONENT_RE.fullmatch(text) or ".." in text:
        raise ValueError(f"{label} must be a safe single path component")
    return text


def resolve_under(root: str | Path, candidate: str | Path) -> Path:
    """Resolve *candidate* and reject symlinks or paths outside *root*."""
    root_path = Path(root).resolve()
    resolved = Path(candidate).resolve()
    if not resolved.is_relative_to(root_path):
        raise ValueError("path escapes the library root")
    return resolved


def resolve_library_file(root: str | Path, relpath: str) -> Path:
    """Resolve a portable relative library path without absolute/traversal input."""
    if not isinstance(relpath, str) or not relpath or "\\" in relpath:
        raise ValueError("library relpath must be a non-empty POSIX relative path")
    pure = PurePosixPath(relpath)
    windows = PureWindowsPath(relpath)
    if pure.is_absolute() or windows.is_absolute() or windows.drive:
        raise ValueError("absolute library relpaths are not allowed")
    if any(part in (".", "..") for part in pure.parts):
        raise ValueError("library relpath contains a traversal component")
    return resolve_under(root, Path(root) / Path(*pure.parts))
