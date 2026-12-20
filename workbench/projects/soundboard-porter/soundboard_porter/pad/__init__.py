"""The pad: overlay, mixer and push-to-talk ducking (P1).

Pure modules (tested anywhere): config, keymap, mixer_logic, runner, check.
Windows-only modules (imported lazily by __main__): windows_audio, hotkeys,
overlay. Nothing in this package imports sounddevice/PySide6/pynput at
module import time, so the test suite and CI run on Linux.
"""

from __future__ import annotations
