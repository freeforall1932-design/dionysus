"""Key combos: parse/normalise, bind to actions, track held modifiers.

Pure — the pynput adapter (pad/hotkeys.py) translates device events into
these names ("f1", "q", "ctrl", ...) and nothing here touches a keyboard.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import ConfigError

_MOD_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "option": "alt",
    "shift": "shift",
    "win": "win",
    "cmd": "win",
    "super": "win",
    "meta": "win",
}
_MOD_ORDER = ("ctrl", "alt", "shift", "win")
_NAMED_KEYS = {"esc", "space", "tab", "enter", "backspace", "up", "down", "left", "right"}
_MOD_KEYS = set(_MOD_ALIASES)


def _is_key(name: str) -> bool:
    if name in _NAMED_KEYS:
        return True
    if len(name) == 1 and (name.isascii() and (name.isalnum())):
        return True
    if len(name) >= 2 and name[0] == "f" and name[1:].isdigit():
        return 1 <= int(name[1:]) <= 12
    return False


def parse_combo(text: str) -> tuple[frozenset[str], str]:
    """Parse "ctrl+shift+q" into ({"ctrl","shift"}, "q")."""
    if not isinstance(text, str) or not text.strip():
        raise ConfigError(f"invalid combo: {text!r}")
    parts = [p.strip().lower() for p in text.split("+")]
    if any(not p for p in parts):
        raise ConfigError(f"invalid combo: {text!r}")
    *mod_parts, key = parts
    mods: set[str] = set()
    for part in mod_parts:
        alias = _MOD_ALIASES.get(part)
        if alias is None:
            raise ConfigError(f"unknown modifier {part!r} in combo {text!r}")
        if alias in mods:
            raise ConfigError(f"duplicate modifier {part!r} in combo {text!r}")
        mods.add(alias)
    if key in _MOD_KEYS:
        raise ConfigError(f"combo {text!r} ends with a modifier, not a key")
    if not _is_key(key):
        raise ConfigError(f"unknown key {key!r} in combo {text!r}")
    return frozenset(mods), key


def format_combo(mods: frozenset[str], key: str) -> str:
    ordered = [m for m in _MOD_ORDER if m in mods]
    return "+".join(ordered + [key])


@dataclass(frozen=True)
class Action:
    kind: str  # "sound" | "quit" | "cable_test"
    slot: int | None = None


class Keymap:
    """Resolved bindings: exact (mods, key) -> Action."""

    def __init__(self, bindings: dict[tuple[frozenset[str], str], Action]):
        self._bindings = bindings

    @classmethod
    def from_config(cls, config) -> Keymap:
        bindings: dict[tuple[frozenset[str], str], Action] = {}

        def add(combo: str, action: Action) -> None:
            parsed = parse_combo(combo)
            if parsed in bindings:
                raise ConfigError(f"combo {combo!r} bound twice")
            bindings[parsed] = action

        for combo, slot in config.sounds.items():
            add(combo, Action("sound", slot))
        add(config.quit, Action("quit"))
        add(config.cable_test, Action("cable_test"))
        return cls(bindings)

    def resolve(self, key: str, mods: frozenset[str]) -> Action | None:
        return self._bindings.get((frozenset(mods), key))

    @property
    def sound_bindings(self) -> list[tuple[str, int]]:
        out = [
            (format_combo(mods, key), action.slot)
            for (mods, key), action in self._bindings.items()
            if action.kind == "sound" and action.slot is not None
        ]
        return sorted(out, key=lambda item: (item[1], item[0]))


class KeyState:
    """Tracks held modifiers; emits actions on key-down only (no repeats)."""

    def __init__(self, keymap: Keymap):
        self.keymap = keymap
        self.mods: set[str] = set()
        self._down: set[str] = set()

    def mod(self, name: str, pressed: bool) -> None:
        alias = _MOD_ALIASES.get(name)
        if alias is None:
            return
        if pressed:
            self.mods.add(alias)
        else:
            self.mods.discard(alias)

    def key(self, name: str, pressed: bool) -> Action | None:
        if name in _MOD_KEYS:
            if pressed:
                self.mod(name, True)
            else:
                self.mod(name, False)
            return None
        if not pressed:
            self._down.discard(name)
            return None
        if name in self._down:
            return None  # key-repeat while held: one action per press
        self._down.add(name)
        return self.keymap.resolve(name, frozenset(self.mods))
