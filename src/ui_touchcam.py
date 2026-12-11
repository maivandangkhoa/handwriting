"""The second ("touch") camera: opened next to the main one, its own tracking worker, a small preview, and its fingertip
fed to the projector app's two-camera touch (stereo_touch.py). Mixed into MainWindow."""
import logging
import time

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QComboBox, QFrame, QLabel, QVBoxLayout, QWidget

from . import config
from .camera import Camera
from .worker import CameraOpener, TrackingWorker

log = logging.getLogger(__name__)
TOUCH_PREVIEW_W = 240
TOUCH_APPS = (1, 3, 5, 6, 10)     # modes that use the two-camera touch: chess, draw on projector, gomoku, colouring, Vivia


class TouchCamera:
    def _build_touchcam(self) -> QWidget:
        self.camera2 = Camera()
        self.worker2: TrackingWorker | None = None
        self.opener2: CameraOpener | None = None
        self.touch_box = QComboBox()
        self.touch_box.activated.connect(self._on_touch_camera_selected)
        self.touch_preview = QLabel("Touch camera off")
        self.touch_preview.setFixedSize(TOUCH_PREVIEW_W, TOUCH_PREVIEW_W * 9 // 16)
        self.touch_preview.setAlignment(Qt.AlignCenter)
        self.touch_preview.setFrameShape(QFrame.Box)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(QLabel("Touch camera (2nd camera, on the other side of the screen)"))
        box.addWidget(self.touch_box)
        box.addWidget(self.touch_preview)
        self.touch_ctl = QWidget()
        self.touch_ctl.setLayout(box)
        self.touch_ctl.setVisible(False)
        return self.touch_ctl

    def _surfaces(self):
        return (self.proj, self.draw_proj, self.piano, self.gomoku, self.coloring, self.animals, self.dance, self.keyboard, self.vivia)

    def _fill_touch_cameras(self, found: list[tuple[int, int, int]]):
        current = self.settings.value("touch_camera", None)
        current = None if current in (None, "", "None") else int(current)
        self.touch_box.clear()
        self.touch_box.addItem("Off (one camera)", None)
        for i, w, h in found:
            self.touch_box.addItem(f"Camera {i} ({w}x{h})", i)
        self.touch_box.setCurrentIndex(max(self.touch_box.findData(current), 0))

    def _on_touch_camera_selected(self, _row: int):
        self.settings.setValue("touch_camera", self.touch_box.currentData())
        self._stop_touch_camera()
        if self.worker is not None:
            self._start_touch_camera()

    def _start_touch_camera(self):
        index = self.touch_box.currentData()
        if index is None or self.opener2 is not None or self.worker2 is not None:
            return
        if index == self.camera_box.currentData():
            self.message = "The touch camera must be another camera than the main one."
            return
        self.touch_preview.setText("Opening touch camera…")
        self.opener2 = CameraOpener(self.camera2, index)
        self.opener2.opened.connect(self._on_touch_opened)
        self.opener2.failed.connect(self._on_touch_open_failed)
        self.opener2.start()

    def _on_touch_opened(self, info):
        if self.opener2 is None:          # stopped while it was opening
            self.camera2.close()
            return
        self.opener2.wait()
        self.opener2 = None
        for app in self._surfaces():
            app.peer.set_frame_size((info.width, info.height))
            app.peer_source = self.camera2.latest
        self.worker2 = TrackingWorker(self.camera2)
        self.worker2.mirror = self.worker2.flip_vertical = False
        self.worker2.result.connect(self._on_touch_result)
        self.worker2.failed.connect(self._on_touch_failed)
        self.worker2.start()
        self.message = "Touch camera on: press Calibrate Projector so both cameras find the screen."

    def _on_touch_open_failed(self, msg: str):
        log.error("touch camera: %s", msg)
        if self.opener2 is not None:
            self.opener2.wait()
            self.opener2 = None
        self.touch_preview.setText("Touch camera failed")
        self.message = f"Touch camera: {msg}"

    def _on_touch_failed(self, msg: str):
        log.error("touch camera worker: %s", msg)
        self._stop_touch_camera()
        self.message = f"Touch camera: {msg}"

    def _stop_touch_camera(self):
        if self.opener2 is not None:
            self.opener2.wait()
            self.opener2 = None
        if self.worker2 is not None:
            self.worker2.stop()
            self.worker2 = None
        self.camera2.close()
        for app in self._surfaces():
            app.peer_source = None
            app.peer.reset()
            app.stereo.reset()
        self.touch_preview.setPixmap(QPixmap())
        self.touch_preview.setText("Touch camera off")

    def _on_touch_result(self, image, det):
        if self.worker2 is None:
            return
        app = self.projector_app
        pixmap = QPixmap.fromImage(image)
        if app is not None and app.peer.calibrated:
            self._outline_canvas(pixmap, app)
        self.touch_preview.setPixmap(pixmap.scaledToWidth(TOUCH_PREVIEW_W, Qt.SmoothTransformation))
        if app is not None:
            app.feed_touch("B", det, time.monotonic())
        self.worker2.roi = app.peer_roi() if app is not None and not self.tracks_bodies else None

    @staticmethod
    def _outline_canvas(pixmap: QPixmap, app):
        view = app.peer.canvas_to_view_many(app._corners())
        if view is None:
            return
        scale = config.PREVIEW_WIDTH / app.peer.frame_size[0]
        p = QPainter(pixmap)
        p.setPen(QPen(QColor(0, 255, 255, 170), 2))
        p.drawPolygon(QPolygonF([QPointF(x * scale, y * scale) for x, y in view]))
        p.end()
