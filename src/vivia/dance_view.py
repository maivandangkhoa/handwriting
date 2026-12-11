"""Mirror dance (port of Vivia's DanceView.kt): the camera watches one person and a cartoon animal copies their moves,
like a mirror. Raise both hands above the head for a second to change animal. Bodies come from the pose tracker
through `on_poses`, not the fingertip; left / right change the music, OK the animal."""
import logging
import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter

from .. import dance_music
from ..dance_figure import BACKGROUND, paint_figure, paint_trails
from . import ui
from .dance_stage import HEIGHT, Stage
from .strings import tr
from .view import View

log = logging.getLogger(__name__)
TEXT, BAR = QColor(235, 235, 235), QColor(60, 230, 90)
SONGS = dance_music.SONG_NAMES


class DanceView(View):
    title_key = "game_dance"
    hint_key = "hint_dance"

    def __init__(self, shell):
        super().__init__(shell)
        self.stage = Stage()
        self.song = 1                     # 0 = music off, else SONGS[song - 1]
        self._music = None                # the DancePlayer, created the first time a song plays
        self._on_screen = False
        self._k, self._ox, self._oy = 1.0, 0.0, 0.0     # stage px -> view px: uniform scale, stage centred

    def on_poses(self, poses: list, aspect: float, t: float):
        """One tracker result. Returns the paw nearest the menu in normalised view coordinates (the dancer's pointer,
        so they can pick another game), or None."""
        self.stage.update(poses, aspect, t)
        self._fit()
        paw = self.stage.paw()
        if paw is None or self.width == 0 or self.height == 0:
            return None
        return ((self._ox + paw[0] * self._k) / self.width, (self._oy + paw[1] * self._k) / self.height)

    def _fit(self) -> None:
        if self.width == 0:
            return
        self._k = min(self.width / self.stage.width, self.height / HEIGHT)
        self._ox = (self.width - self.stage.width * self._k) / 2
        self._oy = (self.height - HEIGHT * self._k) / 2

    def on_size_changed(self, w: float, h: float) -> None:
        self._fit()

    def primary(self) -> None:
        self.stage.next_character()

    def step(self, delta: int) -> None:
        self.song = (self.song + delta) % (len(SONGS) + 1)
        self._sync_music()

    def shown(self) -> None:
        self._on_screen = True
        self._sync_music()

    def hidden(self) -> None:
        self._on_screen = False
        self._sync_music()

    def _sync_music(self) -> None:
        """Music plays only while the dance is on screen."""
        want = SONGS[self.song - 1] if self._on_screen and self.song > 0 else None
        if not self.synth.enabled or (self._music is None and want is None):
            return
        try:
            if self._music is None:
                self._music = dance_music.DancePlayer()
            self._music.play(want)
        except Exception as exc:          # no audio support: the dance still works, silently
            log.error("Dance music unavailable: %s", exc)
            self.synth.enabled = False

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), BACKGROUND)
        d = self.stage.dancer
        if d is not None:
            p.save()
            p.translate(self._ox, self._oy)
            p.scale(self._k, self._k)
            paint_trails(p, d.trails)
            paint_figure(p, d.joints, d.name, time.monotonic())
            if d.progress > 0 and "nose" in d.joints:
                x, y = d.joints["nose"]
                p.fillRect(QRectF(x - 60, y - 90, 120 * d.progress, 10), BAR)
            p.restore()
        left, size = self.width * 0.16, self.height * 0.035
        ui.text(p, tr("dance_stand_back" if d is None else "dance_raise_hands"), left, size * 1.6, size, TEXT, "left")
        tune = tr("dance_music_off") if self.song == 0 else "♪ " + SONGS[self.song - 1]
        ui.text(p, tune, left, size * 3, size, TEXT, "left")
