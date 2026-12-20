"""The mic gate: ducks the microphone to silence while a sound plays.

Pure gain arithmetic — the Windows mixer calls block_curve() once per audio
block and scales the mic samples between the returned endpoints, so the
ramp is click-free and exactly silence (Q4: sound-only while triggered).
"""

from __future__ import annotations


class MicGate:
    def __init__(self, ramp_frames: int = 480):
        self.ramp_frames = max(1, int(ramp_frames))
        self._gain = 1.0
        self._ducking = False

    @property
    def ducking(self) -> bool:
        return self._ducking

    @property
    def gain(self) -> float:
        """Current gain (end of the last block served)."""
        return self._gain

    @property
    def silenced(self) -> bool:
        return self._ducking and self._gain <= 0.0

    def begin(self) -> None:
        """Start ducking: gain ramps 1 -> 0 over ramp_frames."""
        self._ducking = True

    def end(self) -> None:
        """Stop ducking: gain ramps 0 -> 1 over ramp_frames."""
        self._ducking = False

    def block_curve(self, frames: int) -> tuple[float, float]:
        """Advance the ramp by ``frames`` and return (start, end) gains.

        The caller scales sample i by lerp(start, end, i / frames), so the
        curve is continuous across blocks (next start == previous end).
        """
        frames = max(1, int(frames))
        target = 0.0 if self._ducking else 1.0
        step = frames / self.ramp_frames
        start = self._gain
        if start < target:
            self._gain = min(target, start + step)
        else:
            self._gain = max(target, start - step)
        if abs(self._gain - target) < 1e-9:
            self._gain = target  # snap: float drift must reach true silence
        return start, self._gain
