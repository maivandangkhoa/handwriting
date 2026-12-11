"""Hand tracking restricted to the region around the projected canvas."""
from types import SimpleNamespace

import numpy as np

from src.hand_tracker import HandTracker, crop_box
from src.projector_surface import ProjectorSurface

FRAME = (1280, 720)


def test_crop_box_pads_and_clips():
    box = crop_box([(400, 200), (800, 200), (800, 500), (400, 500)], FRAME, margin=0.25)
    assert box == (300, 100, 901, 601)     # pad = 0.25 * 400 on every side
    edge = crop_box([(0, 0), (300, 0), (300, 200), (0, 200)], FRAME, margin=0.25)
    assert edge[:2] == (0, 0)               # clipped to the frame


def test_crop_box_skips_nearly_whole_frame():
    assert crop_box([(20, 20), (1260, 20), (1260, 700), (20, 700)], FRAME) is None


class _Surface(ProjectorSurface):
    def _geometry_found(self):
        pass


def test_hand_roi_follows_mirror():
    s = _Surface(FRAME, (1280, 720), mirror=True, flip_vertical=False)
    assert s.hand_roi() is None                       # not calibrated yet: whole frame
    view = [(100, 100), (500, 100), (500, 400), (100, 400)]   # canvas on the left of the (mirrored) preview
    s.mapper.calibrate(view)
    x0, y0, x1, y1 = s.hand_roi()
    assert x0 > 640 and x1 <= 1280                    # ... is on the right of the raw frame
    assert y0 < 100 and y1 > 400


class _FakeLandmarker:
    def __init__(self):
        self.shape = None

    def detect_for_video(self, image, ts):
        self.shape = image.numpy_view().shape
        lm = [SimpleNamespace(x=0.5, y=0.5)] * 21
        return SimpleNamespace(hand_landmarks=[lm], handedness=[[SimpleNamespace(category_name="Right")]])


def test_detect_in_roi_returns_full_frame_coordinates():
    tracker = HandTracker.__new__(HandTracker)
    tracker._landmarker, tracker._last_ts_ms, tracker.num_hands = _FakeLandmarker(), -1, 1
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    det = tracker.detect(frame, (300, 100, 700, 500))
    assert tracker._landmarker.shape[:2] == (400, 400)   # only the crop reaches MediaPipe
    assert det.tip_px == (500.0, 300.0)                   # centre of the crop, in frame pixels
    assert det.frame is frame
