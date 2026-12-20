"""pynput adapter: keyboard events -> KeyState -> dispatch(Action).

Windows-only (pynput grabs a global listener); imported lazily by
__main__. run. All combo logic lives in the pure keymap module.
"""

from __future__ import annotations

from typing import Callable

from pynput import keyboard

from .keymap import Action, KeyState

_MODS = {
    keyboard.Key.ctrl_l: "ctrl",
    keyboard.Key.ctrl_r: "ctrl",
    keyboard.Key.shift_l: "shift",
    keyboard.Key.shift_r: "shift",
    keyboard.Key.alt_l: "alt",
    keyboard.Key.alt_r: "alt",
    keyboard.Key.cmd_l: "win",
    keyboard.Key.cmd_r: "win",
}
_NAMED = {
    keyboard.Key.esc: "esc",
    keyboard.Key.space: "space",
    keyboard.Key.tab: "tab",
    keyboard.Key.enter: "enter",
    keyboard.Key.backspace: "backspace",
    keyboard.Key.up: "up",
    keyboard.Key.down: "down",
    keyboard.Key.left: "left",
    keyboard.Key.right: "right",
}
_FKEYS = {getattr(keyboard.Key, f"f{i}"): f"f{i}" for i in range(1, 13)}


def key_name(key) -> str | None:  # noqa: ANN001 - pynput key object
    if key in _MODS:
        return _MODS[key]
    if key in _NAMED:
        return _NAMED[key]
    if key in _FKEYS:
        return _FKEYS[key]
    char = getattr(key, "char", None)
    if isinstance(char, str) and char.isprintable():
        return char.lower()
    return None


class HotkeyService:
    def __init__(self, state: KeyState, dispatch: Callable[[Action], None]):
        self.state = state
        self.dispatch = dispatch
        self._listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )

    def _on_press(self, key) -> None:  # noqa: ANN001
        name = key_name(key)
        if name is None:
            return
        action = self.state.key(name, True)
        if action is not None:
            self.dispatch(action)

    def _on_release(self, key) -> None:  # noqa: ANN001
        name = key_name(key)
        if name is None:
            return
        self.state.key(name, False)

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        try:
            self._listener.stop()
        except Exception:  # noqa: BLE001 - shutdown must not raise
            pass
