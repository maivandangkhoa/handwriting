"""MediaPipe Hand Landmarker wrapper (CPU, VIDEO running mode). No Qt, no camera."""
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from . import config

log = logging.getLogger(__name__)

# MediaPipe hand landmark index 8 = INDEX_FINGER_TIP (21 landmarks, 0 = wrist).
INDEX_FINGER_TIP = 8
HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
    (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


Box = tuple[int, int, int, int]   # x0, y0, x1, y1 in raw-frame pixels (x1, y1 exclusive)


def crop_box(points: list[tuple[float, float]], frame_size: tuple[int, int],
             margin: float = config.HAND_ROI_MARGIN, max_area: float = config.HAND_ROI_MAX_AREA) -> Box | None:
    """Bounding box of `points` padded by `margin` x its larger side and clipped to the frame; None when that is
    (nearly) the whole frame anyway, or degenerate."""
    w, h = frame_size
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    pad = margin * max(max(xs) - min(xs), max(ys) - min(ys))
    x0, y0 = max(0, int(min(xs) - pad)), max(0, int(min(ys) - pad))
    x1, y1 = min(w, int(max(xs) + pad + 1)), min(h, int(max(ys) + pad + 1))
    if x1 - x0 < 32 or y1 - y0 < 32 or (x1 - x0) * (y1 - y0) > max_area * w * h:
        return None
    return (x0, y0, x1, y1)


class ModelError(RuntimeError):
    """Model asset missing or MediaPipe failed to initialise; the message is shown to the user."""


@dataclass
class Detection:
    landmarks_px: np.ndarray | None   # (21, 2) raw-frame pixels of the first hand, or None
    hand_count: int
    inference_ms: float               # time spent in detect_for_video only (not end-to-end latency)
    hands: list = field(default_factory=list)        # every detected hand, each (21, 2) raw-frame pixels
    handedness: list = field(default_factory=list)   # "Left"/"Right" per hand (MediaPipe's label)
    frame: np.ndarray | None = None                  # the BGR frame this detection came from
    pose: np.ndarray | None = None                   # (33, 3) body landmarks as frame fractions + visibility (Mirror dance): the first body
    poses: list = field(default_factory=list)        # every detected body, each (33, 3) (up to config.DANCE_MAX_PEOPLE)

    @property
    def tip_px(self) -> tuple[float, float] | None:
        if self.landmarks_px is None:
            return None
        x, y = self.landmarks_px[INDEX_FINGER_TIP]
        return float(x), float(y)


class HandTracker:
    def __init__(self, model_path: Path = config.MODEL_PATH, num_hands: int = config.NUM_HANDS):
        self.num_hands = num_hands
        self._model_path = model_path
        if not Path(model_path).is_file():
            raise ModelError(
                f"Hand Landmarker model not found at {model_path}. Run: python scripts/download_model.py"
            )
        self._landmarker = self._create(vision.RunningMode.VIDEO)
        self._still = None      # IMAGE-mode twin for crops that move every frame; created on first use
        self._last_ts_ms = -1

    def _create(self, mode):
        loose = self.num_hands > 1   # typing: favour finding both hands over avoiding the occasional false hand
        try:
            options = vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self._model_path)),
                running_mode=mode,
                num_hands=self.num_hands,
                min_hand_detection_confidence=config.TYPING_MIN_CONFIDENCE if loose else config.MIN_DETECTION_CONFIDENCE,
                min_hand_presence_confidence=config.TYPING_MIN_CONFIDENCE if loose else config.MIN_PRESENCE_CONFIDENCE,
                min_tracking_confidence=config.TYPING_MIN_CONFIDENCE if loose else config.MIN_TRACKING_CONFIDENCE,
            )
            return vision.HandLandmarker.create_from_options(options)
        except Exception as exc:  # MediaPipe raises bare RuntimeError/ValueError for bad assets
            log.exception("HandLandmarker init failed")
            raise ModelError(f"Could not initialise MediaPipe with {self._model_path}: {exc}") from exc

    def detect(self, frame_bgr: np.ndarray, roi: Box | None = None, still: bool = False) -> Detection:
        """Hands in `frame_bgr`, or only in its `roi` (x0, y0, x1, y1 pixels); landmarks are always in full-frame
        pixels and `Detection.frame` is the full frame. `still`: treat the image on its own (IMAGE mode), for a
        crop that moves between frames, which VIDEO mode's frame-to-frame tracking would misplace."""
        x0, y0 = (roi[0], roi[1]) if roi else (0, 0)
        crop = frame_bgr[roi[1]:roi[3], roi[0]:roi[2]] if roi else frame_bgr
        h, w = crop.shape[:2]
        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        start = time.perf_counter()
        if still:
            if self._still is None:
                self._still = self._create(vision.RunningMode.IMAGE)
            result = self._still.detect(image)
        else:
            ts = max(int(time.monotonic() * 1000), self._last_ts_ms + 1)  # must strictly increase
            self._last_ts_ms = ts
            result = self._landmarker.detect_for_video(image, ts)
        ms = (time.perf_counter() - start) * 1000.0
        if not result.hand_landmarks:
            return Detection(None, 0, ms, frame=frame_bgr)
        hands = [np.array([[x0 + lm.x * w, y0 + lm.y * h] for lm in hand], dtype=np.float32)
                 for hand in result.hand_landmarks]
        labels = [(cats[0].category_name if cats else "") for cats in result.handedness]
        return Detection(hands[0], len(hands), ms, hands, labels, frame_bgr)

    def close(self) -> None:
        self._landmarker.close()
        if self._still is not None:
            self._still.close()
