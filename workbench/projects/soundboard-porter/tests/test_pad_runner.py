"""Offline tests for the pad runner, mic gate and windows-free fakes."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter.library import LibraryView, load_index, make_record, save_index  # noqa: E402
from soundboard_porter.pad.config import PadConfig  # noqa: E402
from soundboard_porter.pad.mixer_logic import MicGate  # noqa: E402
from soundboard_porter.pad.runner import PadRunner, TriggerResult  # noqa: E402


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class FakeMixer:
    """Records calls; can re-enter trigger (busy test) or run the watchdog."""

    def __init__(self, play_seconds: float = 1.0, error: Exception | None = None):
        self.play_seconds = play_seconds
        self.error = error
        self.plays: list[tuple[str, float]] = []
        self.tones: list[tuple[float, float]] = []
        self.stops = 0
        self.on_play = None  # callable invoked inside play()

    def play(self, path: str, volume: float) -> None:
        self.plays.append((path, volume))
        # Playback takes time: advance the injected clock first so watchdog
        # checks fired from on_play see the elapsed duration.
        clock = getattr(self, "clock", None)
        if clock is not None:
            clock.advance(self.play_seconds)
        if self.on_play is not None:
            self.on_play()
        if self.error is not None:
            raise self.error

    def stop(self) -> None:
        self.stops += 1

    def tone(self, hz: float, seconds: float) -> None:
        self.tones.append((hz, seconds))


def _make_view(tmp: str, missing: bool = False) -> LibraryView:
    root = Path(tmp) / "library"
    if not missing:
        sounds = root / "sounds" / "613"
        sounds.mkdir(parents=True)
        (sounds / "111.mp3").write_bytes(b"ID3fake")
        relpath = "sounds/613/111.mp3"
    else:
        root.mkdir(parents=True, exist_ok=True)
        relpath = "sounds/613/gone.mp3"
    index = load_index(root)
    index["sounds"].append(
        make_record(
            sound_id="111",
            name="Yay",
            guild_id="613",
            volume=0.5,
            relpath=relpath,
            sha256="b" * 64,
            source="capture",
        )
    )
    save_index(root, index)
    return LibraryView(root)


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = PadConfig(max_sound_seconds=8.0, volume_scale=2.0)

    def _runner(self, missing: bool = False, mixer: FakeMixer | None = None):
        view = _make_view(self.tmp.name, missing=missing)
        clock = FakeClock()
        mixer = mixer or FakeMixer()
        mixer.clock = clock  # type: ignore[attr-defined]
        runner = PadRunner(self.config, view, mixer, clock=clock)
        return runner, mixer, clock

    def test_trigger_plays_with_scaled_volume(self) -> None:
        runner, mixer, _ = self._runner()
        result = runner.trigger(0)
        self.assertEqual(result, TriggerResult.STARTED)
        self.assertEqual(len(mixer.plays), 1)
        path, volume = mixer.plays[0]
        self.assertTrue(path.endswith("111.mp3"))
        self.assertAlmostEqual(volume, 0.5 * 2.0)  # sound volume * volume_scale
        self.assertFalse(runner.status.playing)
        self.assertEqual(runner.status.last_result, TriggerResult.STARTED)

    def test_out_of_range_slot(self) -> None:
        runner, mixer, _ = self._runner()
        self.assertEqual(runner.trigger(7), TriggerResult.OUT_OF_RANGE)
        self.assertEqual(runner.trigger(-1), TriggerResult.OUT_OF_RANGE)
        self.assertEqual(mixer.plays, [])

    def test_missing_file(self) -> None:
        runner, mixer, _ = self._runner(missing=True)
        self.assertEqual(runner.trigger(0), TriggerResult.MISSING_FILE)
        self.assertEqual(mixer.plays, [])

    def test_busy_while_playing(self) -> None:
        runner, mixer, _ = self._runner()
        results: list[TriggerResult] = []

        def reenter() -> None:
            results.append(runner.trigger(0))

        mixer.on_play = reenter
        first = runner.trigger(0)
        self.assertEqual(first, TriggerResult.STARTED)
        self.assertEqual(results, [TriggerResult.BUSY])

    def test_error_during_play_is_reported_not_raised(self) -> None:
        mixer = FakeMixer(error=RuntimeError("device unplugged"))
        runner, _, _ = self._runner(mixer=mixer)
        result = runner.trigger(0)
        self.assertEqual(result, TriggerResult.ERROR)
        self.assertIn("device unplugged", runner.status.last_error)
        self.assertFalse(runner.status.playing)
        # The pad is usable again after an error.
        mixer.error = None
        self.assertEqual(runner.trigger(0), TriggerResult.STARTED)

    def test_watchdog_stops_a_stuck_sound(self) -> None:
        mixer = FakeMixer(play_seconds=20.0)  # clip "hangs" for 20s
        runner, _, clock = self._runner(mixer=mixer)

        def check_mid_play() -> None:
            # Watchdog fires from its own thread while play() blocks.
            self.assertTrue(runner.watchdog_check())
            self.assertEqual(mixer.stops, 1)

        mixer.on_play = check_mid_play
        runner.trigger(0)
        self.assertEqual(runner.status.watchdog_stops, 1)
        self.assertFalse(runner.status.playing)
        # After the stop the clock is past the deadline; idle watchdog is quiet.
        clock.advance(100)
        self.assertFalse(runner.watchdog_check())

    def test_watchdog_quiet_when_sound_is_short(self) -> None:
        runner, mixer, _ = self._runner()  # play_seconds=1.0 < 8s
        runner.trigger(0)
        self.assertFalse(runner.watchdog_check())
        self.assertEqual(mixer.stops, 0)

    def test_cable_test_plays_tone_and_skips_while_playing(self) -> None:
        runner, mixer, _ = self._runner()
        self.assertTrue(runner.cable_test())
        self.assertEqual(mixer.tones, [(440, 1.5)])

        def reenter() -> None:
            self.assertFalse(runner.cable_test())

        mixer.on_play = reenter
        runner.trigger(0)


class MicGateTests(unittest.TestCase):
    def test_starts_open(self) -> None:
        gate = MicGate(ramp_frames=4)
        self.assertFalse(gate.ducking)
        self.assertEqual(gate.block_curve(4), (1.0, 1.0))

    def test_begin_ramps_to_silence_over_ramp_frames(self) -> None:
        gate = MicGate(ramp_frames=4)
        gate.begin()
        self.assertEqual(gate.block_curve(4), (1.0, 0.0))
        self.assertTrue(gate.silenced)
        self.assertEqual(gate.block_curve(8), (0.0, 0.0))  # stays silent

    def test_end_ramps_back_to_full(self) -> None:
        gate = MicGate(ramp_frames=4)
        gate.begin()
        gate.block_curve(4)
        gate.end()
        self.assertEqual(gate.block_curve(4), (0.0, 1.0))
        self.assertFalse(gate.ducking)
        self.assertFalse(gate.silenced)

    def test_curve_is_continuous_across_partial_blocks(self) -> None:
        gate = MicGate(ramp_frames=6)
        gate.begin()
        curves = [gate.block_curve(2) for _ in range(3)]
        expected = [(1.0, 2 / 3), (2 / 3, 1 / 3), (1 / 3, 0.0)]
        for (start, end), (want_start, want_end) in zip(curves, expected):
            self.assertAlmostEqual(start, want_start, places=9)
            self.assertAlmostEqual(end, want_end, places=9)
        # Next block starts exactly where the previous ended (no click).
        self.assertEqual(gate.block_curve(2)[0], curves[-1][1])
        self.assertTrue(gate.silenced)

    def test_partial_ramp_then_reversal(self) -> None:
        gate = MicGate(ramp_frames=10)
        gate.begin()
        start, end = gate.block_curve(4)  # halfway down
        self.assertAlmostEqual(start, 1.0)
        self.assertAlmostEqual(end, 0.6)
        gate.end()  # change of mind mid-ramp
        start, end = gate.block_curve(4)
        self.assertAlmostEqual(start, 0.6)
        self.assertGreater(end, start)


if __name__ == "__main__":
    unittest.main()
