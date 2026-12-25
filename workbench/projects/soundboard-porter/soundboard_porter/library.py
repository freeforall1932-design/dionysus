"""Local soundboard library: <library>/index.json + sounds/<guild>/ files.

Layout
------
    library/
      index.json                      # schema_version + sounds[] (upsert by key)
      sounds/<guild_id>/              # "default" or "unsorted" when unknown
        <sound_id>.mp3|.ogg           # captured from the CDN
        local-<sha12>.mp3             # hand-dropped files (keyed by content)

Record key: ``sound_id`` when captured, otherwise ``local-<sha256[:12]>`` —
the same file dropped twice never creates a second entry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .paths import resolve_library_file, resolve_under, safe_component

SCHEMA_VERSION = 1
DEFAULT_GUILD = "unsorted"


def _index_path(library_dir: str | Path) -> Path:
    return Path(library_dir) / "index.json"


def load_index(library_dir: str | Path) -> dict:
    path = _index_path(library_dir)
    if not path.is_file():
        return {"schema_version": SCHEMA_VERSION, "sounds": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("sounds"), list):
        raise ValueError(f"{path}: expected an object with a 'sounds' list")
    data.setdefault("schema_version", SCHEMA_VERSION)
    return data


def save_index(library_dir: str | Path, index: dict) -> None:
    path = _index_path(library_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, path)


def record_key(record: dict) -> str:
    sound_id = record.get("sound_id")
    if sound_id:
        return str(sound_id)
    return "local-" + str(record.get("sha256", ""))[:12]


def make_record(
    *,
    relpath: str,
    sha256: str,
    source: str,
    sound_id: str | None = None,
    name: str,
    guild_id: str | None = None,
    guild_name: str | None = None,
    volume: float = 1.0,
    emoji: str | None = None,
    emoji_id: str | None = None,
    available: bool = True,
    captured_on: str | None = None,
) -> dict:
    return {
        "sound_id": sound_id,
        "name": name,
        "guild_id": guild_id,
        "guild_name": guild_name,
        "volume": volume,
        "emoji": emoji,
        "emoji_id": emoji_id,
        "available": available,
        "relpath": relpath,
        "sha256": sha256,
        "source": source,
        "captured_on": captured_on or date.today().isoformat(),
    }


def upsert_sound(index: dict, record: dict) -> bool:
    """Insert or update one record by its key. Returns True when changed."""
    key = record_key(record)
    sounds = index.setdefault("sounds", [])
    for position, existing in enumerate(sounds):
        if record_key(existing) == key:
            merged = {**existing, **record}
            if merged == existing:
                return False
            sounds[position] = merged
            return True
    sounds.append(record)
    return True


def index_hand_drop(
    library_dir: str | Path,
    files: list[str | Path],
    guild_id: str = DEFAULT_GUILD,
    guild_name: str | None = None,
    move: bool = False,
) -> dict:
    """Index MP3/OGG files the owner already has (extraction route 2).

    First-wins by content: re-indexing a renamed copy of an already-known
    file is a no-op, so ``changed`` counts genuinely new entries.
    """
    root = Path(library_dir).resolve()
    guild_id = safe_component(guild_id, "guild_id")
    sounds_dir = resolve_under(root, root / "sounds" / guild_id)
    sounds_dir.mkdir(parents=True, exist_ok=True)
    index = load_index(root)
    known = {record_key(sound) for sound in index.get("sounds", [])}
    changed = 0
    for file in files:
        src = Path(file)
        data = src.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        key = "local-" + sha[:12]
        if key in known:
            continue
        ext = src.suffix.lower() or ".mp3"
        if len(ext) > 10 or not ext[1:].isalnum():
            ext = ".mp3"
        dest = resolve_under(root, sounds_dir / f"{key}{ext}")
        if not dest.exists():
            if move:
                shutil.move(str(src), str(dest))
            else:
                dest.write_bytes(data)
        record = make_record(
            sound_id=None,
            name=src.stem,
            guild_id=guild_id,
            guild_name=guild_name,
            relpath=dest.relative_to(root).as_posix(),
            sha256=sha,
            source="hand-drop",
        )
        upsert_sound(index, record)
        known.add(key)
        changed += 1
    save_index(root, index)
    return {"files": len(files), "changed": changed, "total": len(index["sounds"])}


@dataclass(frozen=True)
class SoundRow:
    """One playable entry in library order — the pad's slot list."""

    slot: int
    name: str
    guild_id: str | None
    guild_name: str | None
    emoji: str | None
    volume: float
    available: bool
    relpath: str
    abspath: Path
    exists: bool
    source: str
    sound_id: str | None = None


def sound_rows(library_dir: str | Path, index: dict | None = None) -> list[SoundRow]:
    """Rows in index order; slot == position. Missing files stay listed
    (``exists=False``) so bindings do not shift when a file is absent."""
    root = Path(library_dir).resolve()
    index = index if index is not None else load_index(root)
    rows: list[SoundRow] = []
    for position, sound in enumerate(index.get("sounds", [])):
        relpath = str(sound.get("relpath") or "")
        try:
            abspath = resolve_library_file(root, relpath) if relpath else root
            exists = bool(relpath) and abspath.is_file()
        except (OSError, ValueError):
            # Keep the row for stable slot numbering, but never play an
            # absolute, traversing, or symlink-escaping path.
            abspath = root / ".invalid"
            exists = False
        volume_raw = sound.get("volume")
        rows.append(
            SoundRow(
                slot=position,
                name=str(sound.get("name") or f"sound-{position}"),
                guild_id=sound.get("guild_id"),
                guild_name=sound.get("guild_name"),
                emoji=sound.get("emoji"),
                volume=1.0 if volume_raw is None else float(volume_raw),
                available=bool(sound.get("available", True)),
                relpath=relpath,
                abspath=abspath,
                exists=exists,
                source=str(sound.get("source") or "unknown"),
                sound_id=sound.get("sound_id"),
            )
        )
    return rows


class LibraryView:
    """Slot lookup over a library directory (what the runner consumes)."""

    def __init__(self, library_dir: str | Path, index: dict | None = None):
        self.library_dir = Path(library_dir).resolve()
        self.index = index if index is not None else load_index(self.library_dir)
        self.rows = sound_rows(self.library_dir, self.index)

    def row(self, slot: int) -> SoundRow | None:
        if 0 <= slot < len(self.rows):
            return self.rows[slot]
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="soundboard-porter library",
        description="Manage the local soundboard library index.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    drop = sub.add_parser("handdrop", help="index MP3/OGG files you already have")
    drop.add_argument("files", nargs="+", type=Path, help="audio files to index")
    drop.add_argument("--guild", default=DEFAULT_GUILD, help="guild id tag")
    drop.add_argument("--guild-name", default=None, help="display name for the guild")
    drop.add_argument("--library", type=Path, required=True, help="library root")
    drop.add_argument("--move", action="store_true", help="move files instead of copying")
    args = parser.parse_args(argv)

    if args.command == "handdrop":
        missing = [str(f) for f in args.files if not f.is_file()]
        if missing:
            print(f"error: not a file: {', '.join(missing)}", file=sys.stderr)
            return 2
        summary = index_hand_drop(
            args.library,
            args.files,
            guild_id=args.guild,
            guild_name=args.guild_name,
            move=args.move,
        )
        print(
            f"indexed {summary['files']} file(s): {summary['changed']} new/updated, "
            f"{summary['total']} total in {args.library / 'index.json'}"
        )
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
