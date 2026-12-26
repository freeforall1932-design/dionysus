"""Media storage housekeeping — quota, cleanup and scratch space.

The owner rule (2026-11-30) is unchanged: **audio uploads are capped at 1 GiB
and video has no per-file size cap** because a video is streamed to disk and
never held in RAM. That rule is about a *single request*.

This module covers the other half of the problem: the app writes every upload,
its work directory, its preview proxy and its output SRT under
``~/.foreign-dub-foundation/media`` and, until now, never removed any of them.
A few dozen runs filled the user's disk. Nothing here changes the per-file
caps; it adds

* a **total** quota across everything stored under the media root
  (``FOREIGN_DUB_MAX_MEDIA_GB``; ``0`` means unlimited, so the default
  behaviour is byte-for-byte what it was),
* a **sweep** that removes scratch directories and stale work directories,
* a scratch root that the sweep can actually reach, so per-request temporary
  directories stop leaking into the system temp folder.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

# The media root is defined by app/web.py; this module takes it as an argument
# so it stays importable and testable on its own.
DEFAULT_QUOTA_ENV = "FOREIGN_DUB_MAX_MEDIA_GB"
DEFAULT_RETENTION_HOURS_ENV = "FOREIGN_DUB_MEDIA_RETENTION_HOURS"
SCRATCH_DIR_NAME = "tmp"
WORK_DIR_PREFIX = "work_"


def media_root() -> Path:
    """The media root the app writes to."""
    return Path.home() / ".foreign-dub-foundation" / "media"


def scratch_root(root: Path | None = None) -> Path:
    """Where per-request scratch directories are created.

    Inside the media root on purpose: a scratch directory in the system temp
    folder is unreachable by the sweep, so it leaked on every request.
    """
    base = root or media_root()
    return base / SCRATCH_DIR_NAME


def quota_bytes(env: dict[str, str] | None = None) -> int:
    """The total media quota in bytes; 0 means unlimited."""
    source = env if env is not None else os.environ
    raw = (source.get(DEFAULT_QUOTA_ENV) or "").strip()
    if not raw:
        return 0
    try:
        gigabytes = float(raw)
    except ValueError:
        return 0
    if gigabytes <= 0:
        return 0
    return int(gigabytes * (1024 ** 3))


def retention_hours(env: dict[str, str] | None = None) -> float:
    """How long a work directory or scratch directory may live, in hours."""
    source = env if env is not None else os.environ
    raw = (source.get(DEFAULT_RETENTION_HOURS_ENV) or "").strip()
    if not raw:
        return 24.0
    try:
        hours = float(raw)
    except ValueError:
        return 24.0
    return hours if hours > 0 else 24.0


def tree_size(root: Path) -> int:
    """Total size of every regular file under *root*."""
    if not root.is_dir():
        return 0
    total = 0
    for path in root.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
            elif path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def _age_hours(path: Path, now: float) -> float:
    try:
        return max(0.0, (now - path.stat().st_mtime) / 3600.0)
    except OSError:
        return 0.0


def sweep(
    root: Path | None = None,
    *,
    hours: float | None = None,
    now: float | None = None,
) -> dict[str, object]:
    """Remove stale scratch and work directories; never touch job outputs.

    Returns a small report so a caller (or a test) can see what was removed.
    """
    base = root or media_root()
    if not base.is_dir():
        return {"removed": [], "freed_bytes": 0}
    limit = retention_hours() if hours is None else hours
    moment = time.time() if now is None else now
    removed: list[str] = []
    freed = 0

    scratch = base / SCRATCH_DIR_NAME
    if scratch.is_dir():
        for path in sorted(scratch.iterdir()):
            if not path.is_dir():
                continue
            if _age_hours(path, moment) < limit:
                continue
            freed += tree_size(path)
            shutil.rmtree(path, ignore_errors=True)
            removed.append(path.name)

    for path in sorted(base.iterdir()):
        if not path.is_dir() or not path.name.startswith(WORK_DIR_PREFIX):
            continue
        if _age_hours(path, moment) < limit:
            continue
        freed += tree_size(path)
        shutil.rmtree(path, ignore_errors=True)
        removed.append(path.name)

    return {"removed": removed, "freed_bytes": freed}


def enforce_quota(root: Path | None = None, *, limit: int | None = None) -> dict[str, object]:
    """Report whether the media root is over its quota.

    The oldest *scratch* and *work* directories are swept first. Job outputs
    (uploads, SRTs, previews) are never deleted here: losing a user's
    finished subtitles is worse than a full disk, so this reports rather than
    destroys. The caller decides what to do with the answer.
    """
    base = root or media_root()
    ceiling = quota_bytes() if limit is None else limit
    used = tree_size(base)
    if ceiling <= 0:
        return {"used_bytes": used, "quota_bytes": 0, "over_quota": False}
    if used <= ceiling:
        return {"used_bytes": used, "quota_bytes": ceiling, "over_quota": False}
    swept = sweep(base)
    used = tree_size(base)
    return {
        "used_bytes": used,
        "quota_bytes": ceiling,
        "over_quota": used > ceiling,
        "swept": swept["removed"],
        "freed_bytes": swept["freed_bytes"],
    }


def new_scratch_dir(prefix: str, root: Path | None = None) -> Path:
    """Create a scratch directory the sweep will eventually reclaim."""
    import tempfile

    base = scratch_root(root)
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(base)))
