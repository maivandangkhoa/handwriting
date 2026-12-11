"""Mechanical-keyboard sounds: a sharp switch click, then the body of the key bottoming out ("thock").

Synthesised once (a few variants per kind of key, so repeated presses do not sound identical) and played through Qt's
QSoundEffect, several effects per variant so fast typing overlaps instead of cutting itself off.
"""
import tempfile
from pathlib import Path

import numpy as np

from .piano_sound import RATE, wav_bytes

VARIANTS = 3
POOL = 3          # effects per variant: rapid presses overlap
# kind -> (body pitch Hz, body decay s, click level, length s)
KINDS = {"key": (230.0, 0.018, 0.55, 0.12), "space": (140.0, 0.030, 0.45, 0.16), "big": (170.0, 0.024, 0.5, 0.14)}
BIG_KEYS = {"\n", "\b", "\t"}


def kind_of(char: str) -> str:
    return "space" if char == " " else "big" if char in BIG_KEYS else "key"


def render(kind: str, variant: int) -> np.ndarray:
    pitch, decay, click_level, length = KINDS[kind]
    rng = np.random.default_rng(1000 * (list(KINDS).index(kind) + 1) + variant)
    t = np.arange(int(RATE * length)) / RATE
    pitch *= 1 + 0.06 * (variant - 1)
    # click: a few ms of band-passed noise (differencing keeps the high part) plus a bright ringing at ~3 kHz
    noise = np.diff(rng.standard_normal(t.size + 1))
    click = noise * np.exp(-t / 0.0012) + 0.6 * np.sin(2 * np.pi * 3100 * t) * np.exp(-t / 0.0015)
    # thock: the case resonating, starting slightly after the click, with a second softer partial
    tb = np.maximum(t - 0.004, 0.0)
    body = (np.sin(2 * np.pi * pitch * tb) + 0.5 * np.sin(2 * np.pi * pitch * 2.3 * tb)) * np.exp(-tb / decay)
    body *= (t >= 0.004)
    # a faint second, lower tap when the key returns and hits the stem
    tr = np.maximum(t - 0.05, 0.0)
    rebound = 0.25 * np.sin(2 * np.pi * 1.3 * pitch * tr) * np.exp(-tr / 0.012) * (t >= 0.05)
    out = click_level * click / np.max(np.abs(click)) + 0.9 * body + rebound
    out *= np.minimum((length - t) / 0.01, 1.0)
    return 0.8 * out / np.max(np.abs(out))


class KeySounds:
    def __init__(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QSoundEffect
        self._folder = tempfile.TemporaryDirectory(prefix="fingertrace_keys_")
        self._effects: dict[str, list[list]] = {}
        self._next = 0
        for kind in KINDS:
            groups = []
            for v in range(VARIANTS):
                path = Path(self._folder.name) / f"{kind}{v}.wav"
                path.write_bytes(wav_bytes(render(kind, v)))
                pool = []
                for _ in range(POOL):
                    e = QSoundEffect()
                    e.setSource(QUrl.fromLocalFile(str(path)))
                    e.setVolume(0.9)
                    pool.append(e)
                groups.append(pool)
            self._effects[kind] = groups

    def play(self, char: str) -> None:
        self._next += 1
        pool = self._effects[kind_of(char)][self._next % VARIANTS]
        pool[(self._next // VARIANTS) % POOL].play()
