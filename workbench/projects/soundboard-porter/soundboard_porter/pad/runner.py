"""Pad orchestration: trigger a slot, one sound at a time, watchdog stop.

Ports are injected (MixerPort, clock) so the whole state machine runs in
tests with fakes — no audio, no threads, no sleeps.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol


class MixerPort(Protocol):
    def play(self, path: str, volume: float) -> None:
        """Play one sound to the cable; blocks until finished or stopped."""

    def stop(self) -> None:
        """Abort whatever is playing (watchdog / shutdown)."""

    def tone(self, hz: float, seconds: float) -> None:
        """Play a test tone to the cable (cable-test mode)."""


class Clock(Protocol):
    def now(self) -> float: ...


class MonotonicClock:
    def now(self) -> float:
        return time.monotonic()


class TriggerResult(str, Enum):
    STARTED = "started"
    BUSY = "busy"
    OUT_OF_RANGE = "out-of-range"
    MISSING_FILE = "missing-file"
    ERROR = "error"


@dataclass
class RunnerStatus:
    playing: bool = False
    current_slot: int | None = None
    last_result: TriggerResult | None = None
    last_error: str | None = None
    watchdog_stops: int = 0
    history: list[str] = field(default_factory=list)


class PadRunner:
    def __init__(self, config, view, mixer: MixerPort, clock: Clock | None = None):
        self.config = config
        self.view = view
        self.mixer = mixer
        self.clock = clock or MonotonicClock()
        self.status = RunnerStatus()
        self._lock = threading.Lock()
        self._playing = False
        self._started_at = 0.0

    def trigger(self, slot: int) -> TriggerResult:
        with self._lock:
            if self._playing:
                result = TriggerResult.BUSY
            else:
                row = self.view.row(slot)
                if row is None:
                    result = TriggerResult.OUT_OF_RANGE
                elif not row.exists:
                    result = TriggerResult.MISSING_FILE
                else:
                    self._playing = True
                    self.status.playing = True
                    self._started_at = self.clock.now()
                    self.status.current_slot = slot
                    result = None
            if result is not None:
                self.status.last_result = result
                self.status.history.append(f"{result.value}: slot {slot}")
                return result

        error: str | None = None
        try:
            row = self.view.row(slot)
            volume = row.volume * self.config.volume_scale
            self.mixer.play(str(row.abspath), volume)
        except Exception as exc:  # noqa: BLE001 - reported through status
            error = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self._playing = False
                self.status.playing = False
                self.status.current_slot = None
                if error is None:
                    self.status.last_result = TriggerResult.STARTED
                    self.status.last_error = None
                    self.status.history.append(f"started: slot {slot}")
                else:
                    self.status.last_result = TriggerResult.ERROR
                    self.status.last_error = error
                    self.status.history.append(f"error: slot {slot}: {error}")
        return self.status.last_result

    def watchdog_check(self) -> bool:
        """Stop a stuck sound. Returns True when it intervened."""
        with self._lock:
            if not self._playing:
                return False
            elapsed = self.clock.now() - self._started_at
            if elapsed <= self.config.max_sound_seconds:
                return False
            self.status.watchdog_stops += 1
            self.status.history.append(
                f"watchdog: stopped slot {self.status.current_slot} after {elapsed:.1f}s"
            )
        try:
            self.mixer.stop()
        except Exception:  # noqa: BLE001 - watchdog must never die
            pass
        return True

    def cable_test(self) -> bool:
        """Play the test tone; False when any playback is already active."""
        with self._lock:
            if self._playing:
                return False
            self._playing = True
            self.status.playing = True
            self._started_at = self.clock.now()
            self.status.current_slot = None
            self.status.history.append("cable-test: tone started")
        try:
            self.mixer.tone(self.config.test_tone_hz, self.config.test_tone_seconds)
        finally:
            with self._lock:
                self._playing = False
                self.status.playing = False
                self.status.history.append("cable-test: tone finished")
        return True
