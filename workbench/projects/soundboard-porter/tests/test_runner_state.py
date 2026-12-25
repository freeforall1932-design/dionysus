"""In-flight state regressions for sound and cable-test playback."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soundboard_porter.pad.config import PadConfig  # noqa: E402
from soundboard_porter.pad.runner import PadRunner, TriggerResult  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.value = 0.0

    def now(self) -> float:
        return self.value


class Mixer:
    def __init__(self) -> None:
        self.during_play = None
        self.during_tone = None
        self.stops = 0

    def play(self, path: str, volume: float) -> None:
        if self.during_play:
            self.during_play()

    def tone(self, hz: float, seconds: float) -> None:
        if self.during_tone:
            self.during_tone()

    def stop(self) -> None:
        self.stops += 1


def runner_for(mixer: Mixer, clock: Clock) -> PadRunner:
    row = SimpleNamespace(exists=True, abspath=Path("sound.mp3"), volume=1.0)
    view = SimpleNamespace(row=lambda slot: row if slot == 0 else None)
    return PadRunner(PadConfig(max_sound_seconds=5), view, mixer, clock=clock)


class RunnerStateTests(unittest.TestCase):
    def test_sound_is_visible_as_playing_while_mixer_blocks(self):
        mixer = Mixer()
        clock = Clock()
        runner = runner_for(mixer, clock)
        observed = []

        def during_play():
            observed.append((runner.status.playing, runner.status.current_slot))
            self.assertEqual(runner.trigger(0), TriggerResult.BUSY)

        mixer.during_play = during_play
        self.assertEqual(runner.trigger(0), TriggerResult.STARTED)
        self.assertEqual(observed, [(True, 0)])
        self.assertFalse(runner.status.playing)
        self.assertIsNone(runner.status.current_slot)

    def test_cable_test_is_active_and_covered_by_busy_watchdog(self):
        mixer = Mixer()
        clock = Clock()
        runner = runner_for(mixer, clock)
        observed = []

        def during_tone():
            observed.append(runner.status.playing)
            self.assertEqual(runner.trigger(0), TriggerResult.BUSY)
            self.assertFalse(runner.cable_test())
            clock.value = 6.0
            self.assertTrue(runner.watchdog_check())

        mixer.during_tone = during_tone
        self.assertTrue(runner.cable_test())
        self.assertEqual(observed, [True])
        self.assertEqual(mixer.stops, 1)
        self.assertEqual(runner.status.watchdog_stops, 1)
        self.assertFalse(runner.status.playing)


if __name__ == "__main__":
    unittest.main()
