"""USB camera capture on a background thread with a single latest-frame slot."""
import logging
import sys
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from . import config
from .metrics import RateCounter

log = logging.getLogger(__name__)


class CameraError(RuntimeError):
    """Camera could not be opened or was lost; the message is shown to the user."""


@dataclass(frozen=True)
class CameraInfo:
    width: int          # the working frame every app gets (at most the REQUEST size)
    height: int
    fps: float
    capture: tuple[int, int] = (0, 0)   # what the camera actually delivers (the full-resolution frame)


def working_frame(full: np.ndarray) -> np.ndarray:
    """`full` scaled down to the REQUEST width (aspect kept), or `full` itself when it is not wider."""
    h, w = full.shape[:2]
    if w <= config.CAMERA_REQUEST_WIDTH:
        return full
    size = (config.CAMERA_REQUEST_WIDTH, round(h * config.CAMERA_REQUEST_WIDTH / w))
    return cv2.resize(full, size, interpolation=cv2.INTER_AREA)


def _open_capture(index: int) -> cv2.VideoCapture:
    backend = cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
    return cv2.VideoCapture(index, backend)


def _read_with_warmup(cap: cv2.VideoCapture, timeout: float = config.CAMERA_WARMUP_SECONDS):
    """First reads often fail while the camera starts up (common with USB cameras); retry until timeout."""
    deadline = time.monotonic() + timeout
    while True:
        ok, frame = cap.read()
        if ok and frame is not None:
            return frame
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.05)


def list_cameras(count: int = config.CAMERA_PROBE_COUNT) -> list[tuple[int, int, int]]:
    """(index, width, height) of cameras that open and deliver a frame. Briefly opens each camera."""
    found = []
    for i in range(count):
        cap = _open_capture(i)
        try:
            if cap.isOpened() and (frame := _read_with_warmup(cap)) is not None:
                found.append((i, frame.shape[1], frame.shape[0]))
        finally:
            cap.release()
    return found


class Camera:
    def __init__(self):
        self._cap: cv2.VideoCapture | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._full: np.ndarray | None = None      # the full-resolution frame `_frame` was scaled from
        self._taken = 0.0
        self._seq = 0
        self.error: str | None = None
        self.fps = RateCounter(config.METRICS_WINDOW_SECONDS)
        self.info: CameraInfo | None = None

    @property
    def frames_read(self) -> int:
        return self._seq

    def open(self, index: int) -> CameraInfo:
        self.close()
        cap = _open_capture(index)
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Cannot open camera {index}. Check the USB connection and that your terminal/IDE has "
                "camera permission (System Settings > Privacy & Security > Camera)."
            )
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_CAPTURE_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_CAPTURE_HEIGHT)
        cap.set(cv2.CAP_PROP_FPS, config.CAMERA_REQUEST_FPS)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        frame = _read_with_warmup(cap)
        if frame is None:
            cap.release()
            raise CameraError(f"Camera {index} opened but returned no frame (permission denied or busy?).")
        work = working_frame(frame)
        h, w = work.shape[:2]
        capture = (frame.shape[1], frame.shape[0])
        self.info = CameraInfo(w, h, cap.get(cv2.CAP_PROP_FPS) or 0.0, capture)  # actual values, not the request
        log.info("Camera %d opened: %dx%d (apps get %dx%d), driver-reported %.1f FPS", index, *capture, w, h,
                 self.info.fps)
        self._cap, self.error, self._seq = cap, None, 0
        self._frame, self._full, self._taken = work, frame, time.monotonic()
        self.fps.reset()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()
        return self.info

    def latest(self) -> tuple[int, np.ndarray] | None:
        """(sequence number, frame) of the newest frame, or None. Older frames are never queued."""
        with self._lock:
            return None if self._frame is None else (self._seq, self._frame)

    def latest_stamped(self) -> tuple[int, np.ndarray, float] | None:
        """`latest` plus when the frame was read (time.monotonic()), to pair frames of two cameras by capture time."""
        with self._lock:
            return None if self._frame is None else (self._seq, self._frame, self._taken)

    def full(self, seq: int) -> np.ndarray | None:
        """The full-resolution frame of sequence number `seq` (from `latest_stamped`), None once a newer one came."""
        with self._lock:
            return self._full if seq == self._seq else None

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        with self._lock:
            self._frame = self._full = None

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok or frame is None:
                failures += 1
                if failures >= config.CAMERA_MAX_READ_FAILURES:
                    self.error = "Camera disconnected or stopped delivering frames."
                    log.error(self.error)
                    return
                continue
            failures = 0
            taken = time.monotonic()
            work = working_frame(frame)
            with self._lock:
                self._frame, self._full, self._taken = work, frame, taken
                self._seq += 1
            self.fps.tick()
