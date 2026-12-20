"""Offline tests for pad config, keymap and the check command."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter.pad.check import build_report  # noqa: E402
from soundboard_porter.pad.config import (  # noqa: E402
    ConfigError,
    PadConfig,
    load_config,
    save_config,
)
from soundboard_porter.pad.keymap import (  # noqa: E402
    KeyState,
    Keymap,
    format_combo,
    parse_combo,
)
from soundboard_porter.library import LibraryView, sound_rows  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_defaults_when_file_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = load_config(Path(tmp) / "pad.json")
        self.assertEqual(config.playback_device, "CABLE Input")
        self.assertEqual(config.sounds["f1"], 0)
        self.assertEqual(config.quit, "ctrl+shift+q")

    def test_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pad.json"
            config = PadConfig(library_dir="mylib", volume_scale=0.7)
            save_config(path, config)
            loaded = load_config(path)
        self.assertEqual(loaded.library_dir, "mylib")
        self.assertAlmostEqual(loaded.volume_scale, 0.7)

    def test_unknown_key_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigError, "unknown key"):
            PadConfig.from_dict({"playback_device": "CABLE Input", "typo_key": 1})

    def test_bad_values_rejected(self) -> None:
        for bad in (
            {"volume_scale": 0},
            {"volume_scale": 99},
            {"max_sound_seconds": -1},
            {"ramp_ms": 5000},
            {"sounds": {}},
            {"sounds": {"f1": -3}},
            {"sounds": {"f1": "one"}},
            {"library_dir": ""},
            {"test_tone_hz": 5},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ConfigError):
                    PadConfig.from_dict(bad)

    def test_invalid_json_is_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pad.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(path)


class KeymapTests(unittest.TestCase):
    def test_parse_combo_normalises(self) -> None:
        mods, key = parse_combo("Control+Shift+Q")
        self.assertEqual(mods, frozenset({"ctrl", "shift"}))
        self.assertEqual(key, "q")

    def test_parse_combo_bare_function_key(self) -> None:
        self.assertEqual(parse_combo("F5"), (frozenset(), "f5"))

    def test_parse_combo_rejects_junk(self) -> None:
        for bad in ("", "ctrl+", "+q", "hyper+q", "ctrl+nosuchkey", "ctrl+shift"):
            with self.subTest(bad=bad):
                with self.assertRaises(ConfigError):
                    parse_combo(bad)

    def test_format_combo_orders_modifiers(self) -> None:
        self.assertEqual(
            format_combo(frozenset({"shift", "ctrl", "win"}), "q"),
            "ctrl+shift+win+q",
        )

    def test_keymap_resolves_exact_modifiers(self) -> None:
        config = PadConfig(sounds={"f1": 0, "ctrl+shift+q": 1})
        config.quit = "ctrl+alt+q"
        keymap = Keymap.from_config(config)
        action = keymap.resolve("f1", frozenset())
        self.assertEqual((action.kind, action.slot), ("sound", 0))
        self.assertEqual(keymap.resolve("q", frozenset({"ctrl", "shift"})).slot, 1)
        # Exact match only: ctrl alone is not ctrl+shift.
        self.assertIsNone(keymap.resolve("q", frozenset({"ctrl"})))
        self.assertIsNone(keymap.resolve("f2", frozenset()))

    def test_duplicate_combo_rejected(self) -> None:
        config = PadConfig(sounds={"f1": 0})
        config.quit = "f1"
        with self.assertRaisesRegex(ConfigError, "bound twice"):
            Keymap.from_config(config)

    def test_keystate_tracks_modifiers_and_ignores_repeats(self) -> None:
        config = PadConfig(sounds={"ctrl+shift+p": 3})
        keymap = Keymap.from_config(config)
        state = KeyState(keymap)
        state.mod("ctrl", True)
        state.mod("shift", True)
        first = state.key("p", True)
        repeat = state.key("p", True)  # key-repeat while held: no second action
        self.assertEqual(first.slot, 3)
        self.assertIsNone(repeat)
        release = state.key("p", False)
        self.assertIsNone(release)
        state.mod("shift", False)
        self.assertIsNone(state.key("p", True))  # shift released -> no match
        state.mod("ctrl", False)
        state.mod("alt", True)
        self.assertIsNone(state.key("p", True))  # alt alone does not match
        # Modifier keys route through mod(), not the binding table.
        self.assertIsNone(state.key("ctrl", True))

    def test_sound_bindings_sorted_by_slot(self) -> None:
        config = PadConfig(sounds={"f2": 1, "f1": 0, "f9": 1})
        bindings = Keymap.from_config(config).sound_bindings
        self.assertEqual(bindings, [("f1", 0), ("f2", 1), ("f9", 1)])


def _make_library(tmp: str, with_file: bool = True) -> str:
    from soundboard_porter.library import load_index, make_record, save_index

    root = Path(tmp) / "library"
    if with_file:
        sounds = root / "sounds" / "613"
        sounds.mkdir(parents=True)
        (sounds / "111.mp3").write_bytes(b"ID3fake")
        relpath = "sounds/613/111.mp3"
    else:
        root.mkdir(parents=True, exist_ok=True)
        relpath = "sounds/613/missing.mp3"
    index = load_index(root)
    index["sounds"].append(
        make_record(
            sound_id="111",
            name="Yay",
            guild_id="613",
            emoji="🎉",
            relpath=relpath,
            sha256="a" * 64,
            source="capture",
        )
    )
    save_index(root, index)
    return str(root)


class LibraryViewTests(unittest.TestCase):
    def test_rows_and_slot_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_library(tmp)
            rows = sound_rows(root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].slot, 0)
            self.assertEqual(rows[0].name, "Yay")
            self.assertTrue(rows[0].exists)
            view = LibraryView(root)
            self.assertEqual(view.row(0).sound_id, "111")
            self.assertIsNone(view.row(1))
            self.assertIsNone(view.row(-1))

    def test_missing_file_still_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_library(tmp, with_file=False)
            row = sound_rows(root)[0]
            self.assertFalse(row.exists)

    def test_zero_volume_is_preserved(self) -> None:
        from soundboard_porter.library import load_index, make_record, save_index

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            (root / "sounds" / "g").mkdir(parents=True)
            (root / "sounds" / "g" / "1.mp3").write_bytes(b"x")
            index = load_index(root)
            index["sounds"].append(
                make_record(
                    sound_id="1",
                    name="muted",
                    guild_id="g",
                    volume=0.0,
                    relpath="sounds/g/1.mp3",
                    sha256="d" * 64,
                    source="capture",
                )
            )
            save_index(root, index)
            self.assertEqual(sound_rows(root)[0].volume, 0.0)


class CheckCommandTests(unittest.TestCase):
    def test_ready_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_library(tmp)
            config_path = Path(tmp) / "pad.json"
            save_config(config_path, PadConfig(library_dir=root))
            code, lines = build_report(config_path)
        text = "\n".join(lines)
        self.assertEqual(code, 0, text)
        self.assertIn("ready", text)
        self.assertIn("Yay", text)
        self.assertIn("f1", text)

    def test_missing_index_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "pad.json"
            save_config(config_path, PadConfig(library_dir=str(Path(tmp) / "nope")))
            code, lines = build_report(config_path)
        self.assertEqual(code, 2)
        self.assertIn("index.json", "\n".join(lines))

    def test_bad_config_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "pad.json"
            config_path.write_text(json.dumps({"volume_scale": -1}), encoding="utf-8")
            code, lines = build_report(config_path)
        self.assertEqual(code, 2)
        self.assertIn("config error", "\n".join(lines))

    def test_out_of_range_binding_warns_but_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_library(tmp)
            config_path = Path(tmp) / "pad.json"
            save_config(
                config_path,
                PadConfig(library_dir=root, sounds={"f1": 0, "f2": 5}),
            )
            code, lines = build_report(config_path)
        text = "\n".join(lines)
        self.assertEqual(code, 0, text)
        self.assertIn("out of range", text)

    def test_missing_file_fails_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_library(tmp, with_file=False)
            config_path = Path(tmp) / "pad.json"
            save_config(config_path, PadConfig(library_dir=root))
            code, lines = build_report(config_path)
        self.assertEqual(code, 1)
        self.assertIn("MISSING", "\n".join(lines))

    def test_corrupt_index_is_exit_2_not_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            root.mkdir()
            (root / "index.json").write_text("{broken", encoding="utf-8")
            config_path = Path(tmp) / "pad.json"
            save_config(config_path, PadConfig(library_dir=str(root)))
            code, lines = build_report(config_path)
        self.assertEqual(code, 2)
        self.assertIn("cannot read index", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
