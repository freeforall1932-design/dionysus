"""Pad CLI: ``python3 -m soundboard_porter.pad {run,check,cable-test}``.

check runs anywhere (pure). run and cable-test are Windows-only and import
the audio/UI/hotkey stack lazily so Linux CI never touches those modules.
"""

from __future__ import annotations

import argparse
import queue
import sys
import threading

from ..library import LibraryView
from .check import build_report
from .config import ConfigError, PadConfig, load_config
from .keymap import Action, KeyState, Keymap
from .runner import PadRunner


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="soundboard-porter pad",
        description="Overlay pad: play the local soundboard library into "
        "VB-Cable with push-to-talk mic ducking.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("run", "start the pad (Windows: mixer + overlay + hotkeys)"),
        ("check", "validate config and library (works anywhere)"),
        ("cable-test", "play a test tone through the cable (Windows)"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--config", default="pad.json", help="config file (default pad.json)")
        cmd.add_argument("--library", default=None, help="override library_dir")
    return parser


def _load(args) -> PadConfig:  # noqa: ANN001
    config = load_config(args.config)
    if args.library:
        config.library_dir = args.library
    return config


def _cmd_check(args) -> int:  # noqa: ANN001
    code, lines = build_report(args.config, args.library)
    print("\n".join(lines))
    return code


def _cmd_run(args) -> int:  # noqa: ANN001
    if sys.platform != "win32":
        print(
            "the pad runs on Windows (VB-Cable + WASAPI); 'check' works here, "
            "'run' belongs on the Windows machine",
            file=sys.stderr,
        )
        return 2
    try:
        config = _load(args)
    except ConfigError as error:
        print(f"config error: {error}", file=sys.stderr)
        return 2

    code, lines = build_report(args.config, args.library)
    print("\n".join(lines))
    if code == 2:  # unusable config/library — do not open audio for nothing
        return code
    # code 1 (some files missing) still runs: the overlay disables those rows.

    view = LibraryView(config.library_dir)
    if not view.rows:
        print(
            "library is empty — run the extraction first (README walkthrough)",
            file=sys.stderr,
        )
        return 1

    try:
        from . import hotkeys, overlay, windows_audio
    except ImportError as error:
        print(
            f"missing pad dependency: {error}\n"
            "run: pip install -r requirements-windows.txt",
            file=sys.stderr,
        )
        return 2

    try:
        mixer = windows_audio.WindowsMixer(config)
    except windows_audio.AudioError as error:
        print(f"audio error: {error}", file=sys.stderr)
        return 2

    keymap = Keymap.from_config(config)
    runner = PadRunner(config, view, mixer)
    state = KeyState(keymap)

    actions: queue.Queue = queue.Queue()
    quit_event = threading.Event()
    stop_workers = threading.Event()

    def dispatch(action) -> None:  # noqa: ANN001
        actions.put(action)

    def worker() -> None:
        while not stop_workers.is_set():
            try:
                action = actions.get(timeout=0.2)
            except queue.Empty:
                continue
            if action.kind == "quit":
                quit_event.set()
            elif action.kind == "cable_test":
                runner.cable_test()
            elif action.kind == "sound" and action.slot is not None:
                runner.trigger(action.slot)

    def watchdog() -> None:
        while not stop_workers.is_set():
            runner.watchdog_check()
            stop_workers.wait(0.5)

    def get_status() -> dict:
        audio = mixer.status()
        return {
            "playing": runner.status.playing,
            "ducking": audio.get("ducking", False),
            "has_mic": audio.get("has_mic", False),
            "playback": audio.get("playback", "?"),
            "xruns": audio.get("xruns", 0),
            "last": (
                runner.status.last_result.value if runner.status.last_result else "—"
            ),
            "quit": quit_event.is_set(),
        }

    threading.Thread(target=worker, name="pad-worker", daemon=True).start()
    threading.Thread(target=watchdog, name="pad-watchdog", daemon=True).start()
    hotkeys_service = hotkeys.HotkeyService(state, dispatch)
    hotkeys_service.start()
    print(
        f"pad running — {len(view.rows)} sound(s), mic: {mixer.device_names['mic']}, "
        f"cable in: {mixer.device_names['playback']}\n"
        f"quit: {config.quit} · cable-test: {config.cable_test}"
    )

    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication(sys.argv)
        slot_keys = {slot: combo for combo, slot in keymap.sound_bindings}
        window = overlay.PadWindow(
            view.rows,
            slot_keys,
            on_play=lambda slot: actions.put(Action("sound", slot)),
            on_quit=quit_event.set,
            get_status=get_status,
        )
        window.show()
        exit_code = app.exec()
    except ImportError as error:
        print(
            f"missing UI dependency: {error}\n"
            "run: pip install -r requirements-windows.txt",
            file=sys.stderr,
        )
        exit_code = 2
    finally:
        stop_workers.set()
        quit_event.set()
        hotkeys_service.stop()
        mixer.close()
    return exit_code


def _cmd_cable_test(args) -> int:  # noqa: ANN001
    if sys.platform != "win32":
        print("cable-test runs on Windows only", file=sys.stderr)
        return 2
    try:
        config = _load(args)
    except ConfigError as error:
        print(f"config error: {error}", file=sys.stderr)
        return 2
    try:
        from . import windows_audio
    except ImportError as error:
        print(f"missing pad dependency: {error}", file=sys.stderr)
        return 2
    try:
        mixer = windows_audio.WindowsMixer(config)
    except windows_audio.AudioError as error:
        print(f"audio error: {error}", file=sys.stderr)
        return 2
    print(
        "cable-test checklist:\n"
        "  1. Discord > Settings > Voice & Video > Input Device = CABLE Output\n"
        "  2. Output Device stays on your normal headphones/speakers\n"
        "  3. Watch Discord's input meter while the tone plays — it must move\n"
        "  4. Speak into your mic: the meter must move only while the pad runs\n"
        "If the meter never moves, the cable pair is wrong (see README)."
    )
    try:
        mixer.tone(config.test_tone_hz, config.test_tone_seconds)
        print(f"played {config.test_tone_seconds}s tone at {config.test_tone_hz}Hz")
    finally:
        mixer.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "check":
        return _cmd_check(args)
    if args.command == "run":
        return _cmd_run(args)
    if args.command == "cable-test":
        return _cmd_cable_test(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
