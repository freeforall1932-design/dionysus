"""Parse a captured Discord soundboard payload and fetch the sounds.

Extraction route 1 of 3 (the route chosen first on 2026-12-19): the owner
opens a server's Soundboard in Discord, copies the ``SOUNDBOARD_SOUNDS``
gateway frame from DevTools (Network -> WebSocket -> Messages), saves it as
JSON, and runs this parser. Read-only: we observe a frame Discord already
sent and fetch the same files from the public CDN. No client modification,
no user token, no bot.

The parser is deliberately shape-tolerant because the exact live frame has
not been seen yet (R4): it accepts a full gateway frame, the bare ``d``
object, an ``{"items": [...]}`` wrapper, a bare list, or a dump of several
messages that includes the opcode-31 request riding along.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .paths import resolve_under, safe_component

CDN_URL = "https://cdn.discordapp.com/soundboard-sounds/{sound_id}"
USER_AGENT = "soundboard-porter/0.1 (personal sound library archiver)"
_MAX_DEPTH = 8


class ExtractError(Exception):
    """The payload contains no usable soundboard sounds."""


@dataclass(frozen=True)
class SoundRef:
    sound_id: str
    name: str
    guild_id: str | None = None
    volume: float = 1.0
    emoji: str | None = None
    emoji_id: str | None = None
    available: bool = True

    @property
    def cdn_url(self) -> str:
        return CDN_URL.format(sound_id=self.sound_id)


@dataclass(frozen=True)
class LibraryFile:
    ref: SoundRef
    relpath: str  # posix, relative to the library root
    sha256: str
    source: str = "capture"


def _ref_from_item(item: object, guild_id: str | None) -> SoundRef | None:
    if not isinstance(item, dict):
        return None
    sound_id = item.get("sound_id")
    if sound_id is None or not str(sound_id).strip():
        return None
    sound_id = str(sound_id)
    try:
        volume = float(item.get("volume", 1.0))
    except (TypeError, ValueError):
        volume = 1.0
    item_guild = item.get("guild_id")
    guild = str(item_guild) if item_guild else guild_id
    emoji_id = item.get("emoji_id")
    return SoundRef(
        sound_id=sound_id,
        name=str(item.get("name") or sound_id),
        guild_id=guild or None,
        volume=min(max(volume, 0.0), 1.0),
        emoji=item.get("emoji_name") or None,
        emoji_id=str(emoji_id) if emoji_id else None,
        available=bool(item.get("available", True)),
    )


def _collect(payload: object, out: list[SoundRef], inherited_guild: str | None, depth: int) -> None:
    if depth > _MAX_DEPTH:
        return
    if isinstance(payload, list):
        for element in payload:
            _collect(element, out, inherited_guild, depth + 1)
        return
    if not isinstance(payload, dict):
        return
    sound_keys = ("soundboard_sounds", "items", "sound_id")
    if "guild_ids" in payload and not any(k in payload for k in sound_keys):
        # The opcode-31 request itself: skip when it rides along in a dump.
        return
    if isinstance(payload.get("soundboard_sounds"), list):
        guild = str(payload["guild_id"]) if payload.get("guild_id") else inherited_guild
        for item in payload["soundboard_sounds"]:
            ref = _ref_from_item(item, guild)
            if ref is not None:
                out.append(ref)
        return
    if isinstance(payload.get("items"), list):
        _collect(payload["items"], out, inherited_guild, depth + 1)
        return
    if "t" in payload or "d" in payload:  # gateway frame
        _collect(payload.get("d"), out, inherited_guild, depth + 1)
        return
    if "sound_id" in payload:
        ref = _ref_from_item(payload, inherited_guild)
        if ref is not None:
            out.append(ref)
        return
    if "d" in payload:
        _collect(payload.get("d"), out, inherited_guild, depth + 1)


def parse_capture(payload: object) -> list[SoundRef]:
    """Extract unique SoundRefs from a captured payload.

    Raises ExtractError when the payload holds no usable sounds, with a
    targeted message when it is the opcode-31 request rather than a response.
    """
    collected: list[SoundRef] = []
    _collect(payload, collected, None, 0)
    seen: set[str] = set()
    refs: list[SoundRef] = []
    for ref in collected:
        if ref.sound_id in seen:
            continue
        seen.add(ref.sound_id)
        refs.append(ref)
    if not refs:
        if _is_request_shaped(payload):
            raise ExtractError(
                "payload is the Request Soundboard Sounds (opcode 31) command "
                "itself; capture the SOUNDBOARD_SOUNDS response frame instead"
            )
        raise ExtractError("no soundboard sounds found in payload")
    return refs


def _is_request_shaped(payload: object) -> bool:
    """True when the payload (or its ``d``) is the opcode-31 request itself."""
    if not isinstance(payload, dict):
        return False
    sound_keys = ("soundboard_sounds", "items", "sound_id")
    if "guild_ids" in payload and not any(k in payload for k in sound_keys):
        return True
    inner = payload.get("d")
    return _is_request_shaped(inner) if inner is not None else False


def http_fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed CDN host
        return response.read()


def _sniff_ext(data: bytes) -> str:
    return ".ogg" if data[:4] == b"OggS" else ".mp3"


def download_sounds(
    refs: list[SoundRef],
    library_dir: str | Path,
    fetcher=None,
    overwrite: bool = False,
) -> tuple[list[LibraryFile], list[tuple[SoundRef, str]]]:
    """Fetch each sound into <library>/sounds/<guild>/<sound_id>.<ext>.

    ``fetcher(url) -> bytes`` defaults to the real CDN over HTTP; tests inject
    a fake. Existing files are reused unless ``overwrite``. Returns
    (downloaded, failed) so one bad sound never aborts the rest.
    """
    fetch = fetcher or http_fetch
    root = Path(library_dir).resolve()
    ok: list[LibraryFile] = []
    failed: list[tuple[SoundRef, str]] = []
    for ref in refs:
        try:
            # Validate before constructing a URL or touching the filesystem.
            sound_id = safe_component(ref.sound_id, "sound_id")
            guild_id = safe_component(ref.guild_id or "default", "guild_id")
            folder = resolve_under(root, root / "sounds" / guild_id)
            path: Path | None = None
            if not overwrite:
                for ext in (".mp3", ".ogg"):
                    candidate = resolve_under(root, folder / f"{sound_id}{ext}")
                    if candidate.is_file():
                        path = candidate
                        break
            if path is not None:
                data = path.read_bytes()
            else:
                data = fetch(CDN_URL.format(sound_id=sound_id))
                if not data:
                    raise ExtractError(f"empty response for sound {sound_id}")
                path = resolve_under(root, folder / f"{sound_id}{_sniff_ext(data)}")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            ok.append(
                LibraryFile(
                    ref=ref,
                    relpath=path.relative_to(root).as_posix(),
                    sha256=hashlib.sha256(data).hexdigest(),
                )
            )
        except Exception as error:  # noqa: BLE001 - report per sound, keep going
            failed.append((ref, str(error)))
    return ok, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="soundboard-porter extract",
        description="Parse a DevTools-captured SOUNDBOARD_SOUNDS payload and "
        "download the sounds into a local library.",
    )
    parser.add_argument("capture", type=Path, help="JSON file saved from DevTools")
    parser.add_argument(
        "--library",
        type=Path,
        required=True,
        help="library root (will hold sounds/ and index.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="parse and list the sounds, download nothing",
    )
    args = parser.parse_args(argv)

    try:
        payload = json.loads(args.capture.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"error: cannot read capture: {error}", file=sys.stderr)
        return 2
    try:
        refs = parse_capture(payload)
    except ExtractError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(f"{len(refs)} sound(s) in capture")
    if args.dry_run:
        for ref in refs:
            print(
                f"  {ref.sound_id}  {ref.name!r}  guild={ref.guild_id or '-'}"
                f"  volume={ref.volume}  available={ref.available}"
            )
        return 0

    from .library import load_index, make_record, save_index, upsert_sound

    downloaded, failed = download_sounds(refs, args.library)
    index = load_index(args.library)
    for item in downloaded:
        upsert_sound(
            index,
            make_record(
                sound_id=item.ref.sound_id,
                name=item.ref.name,
                guild_id=item.ref.guild_id,
                volume=item.ref.volume,
                emoji=item.ref.emoji,
                emoji_id=item.ref.emoji_id,
                available=item.ref.available,
                relpath=item.relpath,
                sha256=item.sha256,
                source=item.source,
            ),
        )
    save_index(args.library, index)
    for item in downloaded:
        print(f"  ok    {item.relpath}")
    for ref, error in failed:
        print(f"  FAIL  {ref.sound_id} ({ref.name!r}): {error}", file=sys.stderr)
    print(f"indexed {len(downloaded)} sound(s) into {args.library / 'index.json'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
