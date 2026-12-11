"""Vivia's sounds (port of Synth.kt): piano-ish notes and the right / wrong jingles, synthesised once each and played
through Qt's QSoundEffect, so a press only restarts playback. Without audio support everything stays silent."""
import logging
import tempfile
from pathlib import Path

import numpy as np

from ..piano_sound import wav_bytes

log = logging.getLogger(__name__)
RATE = 22050
SECONDS = 1.0
WRONG, RIGHT = -1, -2


def note(midi: int) -> np.ndarray:
    f = 440.0 * 2.0 ** ((midi - 69) / 12.0)
    t = np.arange(int(RATE * SECONDS)) / RATE
    wave = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) * np.exp(-2 * t) \
        + 0.25 * np.sin(6 * np.pi * f * t) * np.exp(-3 * t)
    return wave / 1.75 * np.exp(-3.0 * t) * np.minimum(1.0, t * 200) * 0.7


def buzzer() -> np.ndarray:
    """"Ttaeng": a single dull metallic clang (inharmonic partials, sharp attack, pitch sags a little)."""
    t = np.arange(int(RATE * 0.9)) / RATE
    base = 260.0 * (1.0 - 0.05 * np.minimum(1.0, t * 6))
    w = sum(a * np.sin(2 * np.pi * base * r * t) * np.exp(-(3.5 + 2.5 * k) * t)
            for k, (r, a) in enumerate(zip((1.0, 1.51, 2.14, 2.76, 3.9), (1.0, 0.8, 0.6, 0.45, 0.3))))
    knock = np.sin(2 * np.pi * 90.0 * t) * np.exp(-40 * t)        # low "thunk" on the hit
    return (w / 2.6 + 0.5 * knock) * np.minimum(1.0, t * 1000) * 0.85


def ding_dong_dang() -> np.ndarray:
    """Three bright chime hits (G5, E5, C6)."""
    hit = 0.2
    pcm = np.zeros(int(RATE * (hit * 2 + 0.9)))
    for k, f in enumerate((784.0, 659.3, 1046.5)):
        start = int(k * hit * RATE)
        t = np.arange(len(pcm) - start) / RATE
        bell = np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t) * np.exp(-4 * t) \
            + 0.2 * np.sin(6 * np.pi * f * t) * np.exp(-6 * t)
        pcm[start:] += bell * np.exp(-(3.5 if k == 2 else 7.0) * t) * np.minimum(1.0, t * 500)
    return pcm / 2.2 * 0.8


class Synth:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._effects: dict = {}
        self._folder = None

    def play(self, midi: int) -> None:
        self._play(midi, lambda: note(midi))

    def play_wrong(self) -> None:
        self._play(WRONG, buzzer)

    def play_right(self) -> None:
        self._play(RIGHT, ding_dong_dang)

    def _play(self, key: int, pcm) -> None:
        if not self.enabled:
            return
        try:
            effect = self._effects.get(key) or self._load(key, pcm())
            effect.stop()
            effect.play()
        except Exception as exc:        # no audio support: the games still work, silently
            log.error("Vivia sound unavailable: %s", exc)
            self.enabled = False

    def _load(self, key: int, samples: np.ndarray):
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QSoundEffect
        if self._folder is None:
            self._folder = tempfile.TemporaryDirectory(prefix="fingertrace_vivia_")
        path = Path(self._folder.name) / f"{key}.wav"
        path.write_bytes(wav_bytes(samples, RATE))
        effect = QSoundEffect()
        effect.setSource(QUrl.fromLocalFile(str(path)))
        effect.setVolume(0.9)
        self._effects[key] = effect
        return effect
