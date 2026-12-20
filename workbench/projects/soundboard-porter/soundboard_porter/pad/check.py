"""``python3 -m soundboard_porter.pad check`` — validate config + library
anywhere (no Windows, no audio). Exits 0 = ready, 1 = unusable, 2 = bad
config/library; prints a binding table either way.
"""

from __future__ import annotations

from pathlib import Path

from ..library import sound_rows
from .config import ConfigError, load_config
from .keymap import Keymap


def build_report(config_path: str | Path, library_dir: str | None = None) -> tuple[int, list[str]]:
    lines: list[str] = []
    try:
        config = load_config(config_path)
    except ConfigError as error:
        return 2, [f"config error: {error}"]
    try:
        keymap = Keymap.from_config(config)
    except ConfigError as error:
        return 2, [f"keymap error: {error}"]

    root = Path(library_dir) if library_dir else Path(config.library_dir)
    lines.append(f"config:   {config_path}")
    lines.append(f"library:  {root}")
    if not (root / "index.json").is_file():
        return 2, lines + [
            "error: no index.json — run the extraction (README walkthrough) "
            "or hand-drop files first"
        ]

    try:
        rows = sound_rows(root)
    except (ValueError, OSError) as error:  # corrupt/unreadable index.json
        return 2, lines + [f"error: cannot read index: {error}"]
    lines.append(f"sounds:   {len(rows)} indexed")
    if not rows:
        return 1, lines + ["error: library is empty — nothing to bind"]

    problems = 0
    warnings = 0
    bound_slots: set[int] = set()
    lines.append("")
    lines.append("  combo        slot  file     name")
    for combo, slot in keymap.sound_bindings:
        if slot in bound_slots:
            lines.append(f"  WARN {combo} -> slot {slot} bound twice")
            warnings += 1
            continue
        bound_slots.add(slot)
        row = rows[slot] if slot < len(rows) else None
        if row is None:
            lines.append(f"  WARN {combo} -> slot {slot} (out of range, ignored)")
            warnings += 1
            continue
        file_state = "ok" if row.exists else "MISSING"
        if not row.exists:
            problems += 1
        emoji = f"{row.emoji} " if row.emoji else ""
        lines.append(
            f"  {combo:<12} #{slot:<4} {file_state:<8} {emoji}{row.name}"
        )

    unbound = [r for r in rows if r.slot not in bound_slots]
    lines.append("")
    lines.append(
        f"bound: {len(bound_slots)} slot(s); unbound: {len(unbound)} sound(s)"
    )
    if config.mic_device == "default":
        lines.append("mic:      system default input (set mic_device to pin one)")
    else:
        lines.append(f"mic:      {config.mic_device!r}")
    lines.append(f"cable:    playback -> {config.playback_device!r}")
    if problems:
        lines.append(f"result:   {problems} missing file(s), {warnings} warning(s)")
        return 1, lines
    lines.append(f"result:   ready ({warnings} warning(s))")
    return 0, lines
