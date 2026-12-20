"""Windows-only audio: mic (gated) + soundboard playback -> VB-Cable.

This module imports sounddevice/soundfile/numpy at import time and must only
be imported on Windows by pad/__main__.py (run / cable-test commands).

Signal flow (the no-leak guarantee):

    microphone ──► [MicGate ducking] ──┐
                                       ├──► CABLE Input ──► CABLE Output ──► Discord
    soundboard file ──► volume scale ──┘

Nothing else is ever connected to the cable: system audio, Discord playback
and the browser have no path into it. While a sound plays the mic gain
ramps to exactly 0 (Q4: sound-only), then ramps back.
"""

from __future__ import annotations

import threading

import numpy as np
import sounddevice as sd
import soundfile as sf

from .mixer_logic import MicGate


class AudioError(RuntimeError):
    """The audio stack could not be set up; message says what to fix."""


def find_device(substring: str, kind: str) -> int | None:
    """Index of the first device whose name contains ``substring``.

    kind: "input" or "output". Returns None for "default" (PortAudio
    default). Raises AudioError when nothing matches.
    """
    needle = substring.strip().lower()
    if needle == "default":
        return None
    want_input = kind == "input"
    for index, device in enumerate(sd.query_devices()):
        channels = device["max_input_channels"] if want_input else device["max_output_channels"]
        if channels and needle in str(device["name"]).lower():
            return index
    listing = ", ".join(
        str(d["name"])
        for d in sd.query_devices()
        if (d["max_input_channels"] if want_input else d["max_output_channels"])
    )
    raise AudioError(
        f"no {kind} device matching {substring!r} — available: {listing or '(none)'}. "
        "Install VB-Cable (https://vb-audio.com/Cable/) and retry."
    )


def _resample(data: np.ndarray, source_sr: int, target_sr: int) -> np.ndarray:
    if source_sr == target_sr or data.size == 0:
        return data
    n_out = max(1, int(round(len(data) * target_sr / source_sr)))
    x_old = np.linspace(0.0, 1.0, len(data))
    x_new = np.linspace(0.0, 1.0, n_out)
    return np.stack(
        [np.interp(x_new, x_old, data[:, channel]) for channel in range(data.shape[1])],
        axis=1,
    ).astype(np.float32)


def _fit_channels(block: np.ndarray, channels: int) -> np.ndarray:
    """(n, src_ch) -> (n, channels) so it can be added to outdata."""
    src = block.shape[1]
    if src == channels:
        return block
    if channels == 1:
        return block.mean(axis=1, keepdims=True)
    if src == 1:
        return np.repeat(block, channels, axis=1)
    # 2 -> more channels: pad by repeating the last channel
    pad = np.repeat(block[:, -1:], channels - src, axis=1)
    return np.concatenate([block, pad], axis=1)


class WindowsMixer:
    """Blocking play()/tone()/stop() over a callback-driven duplex stream."""

    def __init__(self, config, blocksize: int = 480):
        self.config = config
        self.gate: MicGate | None = None
        self.xruns = 0
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._stop = threading.Event()
        self._buffer: np.ndarray | None = None
        self._pos = 0
        self._duck_for_sound = True

        out_id = find_device(config.playback_device, "output")
        mic_id = find_device(config.mic_device, "input")

        # Resolve "default" to concrete indexes: None inside a device tuple
        # is not reliably supported by sounddevice, and has_mic must reflect
        # whether a real input will actually be captured.
        if out_id is None:
            out_id = sd.default.device[1]
        if mic_id is None:
            mic_id = sd.default.device[0]
        if out_id is None or (isinstance(out_id, int) and out_id < 0):
            raise AudioError(
                "no output device available — install VB-Cable "
                "(https://vb-audio.com/Cable/) and retry"
            )
        if mic_id is None or (isinstance(mic_id, int) and mic_id < 0):
            mic_id = None
        else:
            try:
                if not sd.query_devices(mic_id)["max_input_channels"]:
                    mic_id = None
            except Exception:  # noqa: BLE001 - unusable input == no mic
                mic_id = None

        # The cable defines the rate both ends must share.
        try:
            out_info = sd.query_devices(out_id)
        except Exception as error:  # noqa: BLE001
            raise AudioError(f"cannot query playback device: {error}") from error
        rate = int(out_info["default_samplerate"])

        self.has_mic = mic_id is not None
        self.device_names = {
            "playback": str(out_info["name"]),
            "mic": (
                str(sd.query_devices(mic_id)["name"])
                if mic_id is not None
                else "disabled (no input device)"
            ),
        }
        self.sr = rate
        self.gate = MicGate(ramp_frames=max(1, int(rate * config.ramp_ms / 1000.0)))
        self._has_out_channels = int(out_info["max_output_channels"]) or 2
        channels_out = min(2, self._has_out_channels)

        stream = None
        if self.has_mic:
            try:
                stream = sd.Stream(
                    device=(mic_id, out_id),
                    samplerate=rate,
                    blocksize=blocksize,
                    dtype="float32",
                    channels=(1, channels_out),
                    callback=self._callback,
                )
            except Exception as first_error:  # noqa: BLE001 - fall back, then report
                self.has_mic = False
                self.device_names["mic"] = f"disabled (duplex open failed: {first_error})"
        if stream is None:
            try:
                stream = sd.OutputStream(
                    device=out_id,
                    samplerate=rate,
                    blocksize=blocksize,
                    dtype="float32",
                    channels=channels_out,
                    callback=self._callback,
                )
            except Exception as error:  # noqa: BLE001
                raise AudioError(
                    f"cannot open playback device {config.playback_device!r}: {error}"
                ) from error
        self._stream = stream
        self._stream.start()

    # -- public API -----------------------------------------------------

    def play(self, path: str, volume: float, duck: bool = True) -> None:
        """Decode and play one file; blocks until the last frame is out."""
        try:
            data, source_sr = sf.read(path, dtype="float32", always_2d=True)
        except Exception as error:  # noqa: BLE001
            raise AudioError(f"cannot read {path}: {error}") from error
        data = _resample(data, int(source_sr), self.sr)
        data = np.ascontiguousarray(data * np.float32(volume), dtype=np.float32)
        self._play_array(data, duck=duck)

    def tone(self, hz: float, seconds: float, duck: bool = False) -> None:
        frames = max(1, int(self.sr * seconds))
        timeline = np.arange(frames, dtype=np.float32) / np.float32(self.sr)
        wave = (0.2 * np.sin(2 * np.pi * float(hz) * timeline)).astype(np.float32)
        self._play_array(np.stack([wave, wave], axis=1), duck=duck)

    def stop(self) -> None:
        """Abort playback (watchdog / shutdown); unblocks play()."""
        self._stop.set()
        with self._lock:
            self._buffer = None
        self._done.set()

    def status(self) -> dict:
        return {
            "playing": self._buffer is not None,
            "ducking": bool(self.gate and self.gate.ducking),
            "xruns": self.xruns,
            "has_mic": self.has_mic,
            "sr": self.sr,
            **self.device_names,
        }

    def close(self) -> None:
        try:
            self.stop()
            self._stream.stop()
            self._stream.close()
        except Exception:  # noqa: BLE001 - shutdown must not raise
            pass

    # -- internals ------------------------------------------------------

    def _play_array(self, data: np.ndarray, duck: bool = True) -> None:
        with self._lock:
            if self._buffer is not None:
                raise AudioError("a sound is already playing")
            self._buffer = data
            self._pos = 0
            self._duck_for_sound = duck
            self._stop.clear()
            self._done.clear()
            if duck:
                self.gate.begin()
        self._done.wait()
        with self._lock:
            self._buffer = None
        if duck:
            self.gate.end()

    def _callback(self, indata, outdata, frames, _time, status) -> None:  # noqa: ANN001
        if status:
            self.xruns += 1
        outdata.fill(0)

        sound_block = None
        finished = False
        with self._lock:
            if self._stop.is_set():
                self._buffer = None
            buffer = self._buffer
            if buffer is not None:
                remaining = len(buffer) - self._pos
                take = min(frames, remaining)
                chunk = buffer[self._pos : self._pos + take]
                self._pos += take
                if take < frames:
                    self._buffer = None
                    finished = True
                sound_block = chunk
                ducking = self._duck_for_sound
            else:
                finished = False
                ducking = False

        # Microphone path (gated; ramp is click-free across blocks).
        if indata is not None and self.gate is not None:
            start, end = self.gate.block_curve(frames)
            if ducking and (start > 0.0 or end > 0.0):
                curve = np.linspace(start, end, frames, dtype=np.float32)
                outdata += indata * curve[:, None]
            elif not ducking and (start < 1.0 or end < 1.0):
                curve = np.linspace(start, end, frames, dtype=np.float32)
                outdata += indata * curve[:, None]
            elif not ducking:
                outdata += indata  # fully open: bit-exact passthrough

        if sound_block is not None and sound_block.size:
            fitted = _fit_channels(sound_block, outdata.shape[1])
            if len(fitted) < frames:
                padded = np.zeros((frames, outdata.shape[1]), dtype=np.float32)
                padded[: len(fitted)] = fitted
                fitted = padded
            outdata += fitted

        if finished and not self._done.is_set():
            self._done.set()
