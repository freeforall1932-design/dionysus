"""Pad configuration: one JSON file, strict validation, sensible defaults."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path


class ConfigError(ValueError):
    """The pad config is invalid; the message lists every problem."""


def _default_sounds() -> dict[str, int]:
    return {f"f{i + 1}": i for i in range(12)}


@dataclass
class PadConfig:
    library_dir: str = "library"
    playback_device: str = "CABLE Input"  # substring of the VB-Cable endpoint
    mic_device: str = "default"  # substring, or "default" for system default
    max_sound_seconds: float = 8.0  # watchdog: a clip longer than this is stuck
    volume_scale: float = 1.0  # global volume multiplier for played sounds
    ramp_ms: float = 10.0  # mic duck/unduck ramp (click prevention)
    sounds: dict[str, int] = field(default_factory=_default_sounds)
    quit: str = "ctrl+shift+q"
    cable_test: str = "ctrl+shift+t"
    test_tone_hz: int = 440
    test_tone_seconds: float = 1.5

    @classmethod
    def from_dict(cls, data: object) -> PadConfig:
        if not isinstance(data, dict):
            raise ConfigError("config must be a JSON object")
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        problems: list[str] = []
        if unknown:
            problems.append(f"unknown key(s): {', '.join(unknown)}")
        kwargs: dict = {}
        for name in known:
            if name in data:
                kwargs[name] = data[name]
        try:
            config = cls(**kwargs)
        except TypeError as error:
            raise ConfigError(str(error)) from error
        problems += config.validate()
        if problems:
            raise ConfigError("; ".join(problems))
        return config

    def validate(self) -> list[str]:
        problems: list[str] = []
        if not isinstance(self.library_dir, str) or not self.library_dir.strip():
            problems.append("library_dir must be a non-empty string")
        if not isinstance(self.playback_device, str) or not self.playback_device.strip():
            problems.append("playback_device must be a non-empty string")
        if not isinstance(self.mic_device, str) or not self.mic_device.strip():
            problems.append("mic_device must be a non-empty string")
        if not isinstance(self.max_sound_seconds, (int, float)) or self.max_sound_seconds <= 0:
            problems.append("max_sound_seconds must be > 0")
        if not isinstance(self.volume_scale, (int, float)) or not 0 < self.volume_scale <= 4:
            problems.append("volume_scale must be in (0, 4]")
        if not isinstance(self.ramp_ms, (int, float)) or not 0 <= self.ramp_ms <= 500:
            problems.append("ramp_ms must be in [0, 500]")
        if not isinstance(self.sounds, dict) or not self.sounds:
            problems.append("sounds must be a non-empty object of combo -> slot")
        else:
            for combo, slot in self.sounds.items():
                if not isinstance(combo, str) or not combo.strip():
                    problems.append("sounds keys must be non-empty combo strings")
                elif not isinstance(slot, int) or isinstance(slot, bool) or slot < 0:
                    problems.append(f"sounds[{combo!r}] must be a slot index >= 0")
        for name in ("quit", "cable_test"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"{name} must be a non-empty combo string")
        if not isinstance(self.test_tone_hz, int) or not 20 <= self.test_tone_hz <= 20000:
            problems.append("test_tone_hz must be an int in [20, 20000]")
        if not isinstance(self.test_tone_seconds, (int, float)) or self.test_tone_seconds <= 0:
            problems.append("test_tone_seconds must be > 0")
        return problems

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}


def load_config(path: str | Path) -> PadConfig:
    """Load a config file; a missing file yields defaults (first run)."""
    path = Path(path)
    if not path.is_file():
        return PadConfig()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path}: not valid JSON ({error})") from error
    return PadConfig.from_dict(data)


def save_config(path: str | Path, config: PadConfig) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(config.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
