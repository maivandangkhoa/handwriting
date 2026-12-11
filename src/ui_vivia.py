"""Hosting Vivia's screen (mode 10) in the main window: the shell and its projector app, the HUD's live values, the
tracker following bodies while the Mirror dance shows, and a ~30 Hz tick so games animate without camera results.
Mixed into MainWindow."""
import os
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import config
from .canvas import CANVAS_SIZE
from .projector_vivia import ProjectorVivia
from .vivia.shell import Shell
from .vivia.view import QtStore

VIVIA_MODE = 10


class ViviaHost:
    def _build_vivia(self, mirror: bool, flip_v: bool) -> ProjectorVivia:
        self.vivia_shell = Shell(QtStore(self.settings))
        self.vivia = ProjectorVivia(self.vivia_shell, self.mapper.frame_size, CANVAS_SIZE, mirror, flip_v)
        self.vivia.on_calibrate = self._calibrate_projector
        self.vivia.on_mirror = lambda: self.mirror_chk.setChecked(not self.mirror_chk.isChecked())
        self.vivia_shell.on_game_changed = lambda game: self._vivia_tracking()
        self._vivia_timer = QTimer(self, interval=33, timeout=self._vivia_tick)
        self._vivia_timer.start()
        return self.vivia

    def _vivia_tracking(self):
        self.vivia_shell.set_active(self.mode == VIVIA_MODE)
        """Bodies for the Mirror dance, one hand otherwise; the hand-search crop only around a calibrated screen."""
        if self.worker is not None and self.mode == VIVIA_MODE:
            self.worker.pose = self.vivia.wants_pose
            self.worker.num_hands = config.NUM_HANDS
        self._sync_hand_roi()

    def _vivia_tick(self):
        if self.mode != VIVIA_MODE:
            return
        shell, w = self.vivia_shell, self.worker
        shell.fps = round(w.fps.rate()) if w is not None else 0
        shell.status = "" if w is not None else "camera stopped: Start Camera"
        shell.calibrated, shell.mirror = self.vivia.mapper.calibrated, self.vivia.mapper.mirror
        self.vivia.tick(time.monotonic())
        self.canvas.update()

    def _vivia_result(self, image, det):
        self.vivia_shell.preview = image
        now = time.monotonic()
        self.vivia.on_detection(det, now)
        folder = os.environ.get("FINGERTRACE_DEBUG_DIR")    # keep a camera frame (hand skeleton drawn) twice a second
        if folder and now - getattr(self, "_vivia_dump_at", 0.0) > 0.5:
            self._vivia_dump_at = now
            self._vivia_dumps = (getattr(self, "_vivia_dumps", 0) + 1) % 40
            image.save(os.path.join(folder, f"vivia_{self._vivia_dumps:02d}.jpg"), quality=80)

    def start_vivia(self, screen: int | None = None):
        """Vivia's screen alone, full screen like on the projector (`python app.py --vivia [screen]`): switches to
        Vivia, starts the camera and opens the canvas on `screen` (default: the last one, usually the projector)."""
        self.app_box.setCurrentIndex(VIVIA_MODE)
        self._on_app_selected(VIVIA_MODE)
        if self.worker is None and self.opener is None:
            self._start_camera()
        self._open_projector(len(QApplication.screens()) - 1 if screen is None else screen)
