"""Hybrid hand search: base region while the hand is big, follow crop when small, scan when lost."""
import numpy as np

from src import config
from src.hand_search import HandSearch, follow_box, tiles

FRAME = (1280, 720)
BASE = (200, 100, 1000, 600)     # 800 x 500: "small" below 0.12 * 800 = 96 px


def hand_at(cx, cy, size):
    """21 landmarks spread over a size x size box centred on (cx, cy)."""
    rng = np.linspace(-size / 2, size / 2, 21)
    return np.stack([cx + rng, cy + rng[::-1]], axis=1).astype(np.float32)


class FakeTracker:
    """Returns `hand` if its centre lies inside the roi it is asked about (None roi = whole frame)."""
    def __init__(self):
        self.hand = None
        self.calls = []
        self.sources = []

    def detect(self, frame, roi=None, mode="video", source=None):
        self.calls.append((roi, mode))
        self.sources.append(source)
        found = self.hand
        if found is not None and roi is not None:
            cx, cy = found.mean(axis=0)
            if not (roi[0] <= cx < roi[2] and roi[1] <= cy < roi[3]):
                found = None
        return type("Det", (), {"landmarks_px": found})()


FRAME_IMG = np.zeros((720, 1280, 3), dtype=np.uint8)


def test_big_hand_stays_on_the_base_region_in_video_mode():
    s, t = HandSearch(), FakeTracker()
    t.hand = hand_at(600, 300, 200)
    for _ in range(5):
        _, crop = s.detect(t, FRAME_IMG, BASE)
    assert s.state == "board" and crop is None
    assert all(call == (BASE, "video") for call in t.calls)     # exactly the old behaviour


def test_small_hand_is_followed_with_a_crop_that_moves_only_when_needed():
    s, t = HandSearch(), FakeTracker()
    t.hand = hand_at(600, 300, 40)
    s.detect(t, FRAME_IMG, BASE)
    assert s.state == "follow"
    _, crop = s.detect(t, FRAME_IMG, BASE)
    assert t.calls[-1][1] == "follow"                           # tracked on the follow landmarker
    assert crop[2] - crop[0] == config.HAND_FOLLOW_MIN_PX       # 2.5 x 40 = 100 < minimum
    for step in range(1, 6):                                    # the hand moves 40 px a frame: the crop goes with it
        t.hand = hand_at(600 + 40 * step, 300, 40)
        s.detect(t, FRAME_IMG, BASE)
    _, crop = s.detect(t, FRAME_IMG, BASE)
    assert s.state == "follow" and crop[0] < 800 < crop[2]


def test_follow_returns_to_base_once_the_hand_is_clearly_big():
    s, t = HandSearch(), FakeTracker()
    t.hand = hand_at(600, 300, 40)
    s.detect(t, FRAME_IMG, BASE)
    t.hand = hand_at(600, 300, 100)          # above 96 but under the 1.3 x hysteresis: keep following
    s.detect(t, FRAME_IMG, BASE)
    assert s.state == "follow"
    t.hand = hand_at(600, 300, 140)
    s.detect(t, FRAME_IMG, BASE)
    assert s.state == "board"


def test_lost_hand_scans_alternating_base_and_tiles():
    s, t = HandSearch(), FakeTracker()
    t.hand = hand_at(600, 300, 40)
    s.detect(t, FRAME_IMG, BASE)
    t.hand = None
    for _ in range(config.HAND_FOLLOW_MISSES):
        s.detect(t, FRAME_IMG, BASE)
    assert s.state == "scan"
    t.calls.clear()
    for _ in range(6):
        _, crop = s.detect(t, FRAME_IMG, BASE)
        assert crop is None                      # scan tiles are not drawn on the preview
    ts = tiles(BASE)
    assert t.calls == [(BASE, "video"), (ts[0], "image"), (BASE, "video"), (ts[1], "image"), (BASE, "video"),
                       (ts[2], "image")]


def test_scan_finds_a_far_hand_in_a_tile():
    s, t = HandSearch(), FakeTracker()
    s.detect(t, FRAME_IMG, BASE)                 # nothing: scan
    t.hand = hand_at(900, 550, 30)               # bottom-right, tiny
    for _ in range(8):
        s.detect(t, FRAME_IMG, BASE)
        if s.state == "follow":
            break
    assert s.state == "follow"


def test_tiles_overlap_and_cover_the_region():
    ts = tiles(BASE)
    assert len(ts) == 4
    assert ts[0][:2] == BASE[:2] and ts[-1][2:] == BASE[2:]
    assert ts[0][2] > ts[1][0]                   # neighbours overlap


def test_follow_box_stays_inside_the_frame():
    x0, y0, x1, y1 = follow_box(hand_at(10, 10, 80), FRAME)
    assert (x0, y0) == (0, 0) and x1 - x0 == y1 - y0 == 200


def test_a_still_jittering_hand_keeps_the_same_crop_cut_from_the_full_frame():
    s, t = HandSearch(), FakeTracker()
    full = np.zeros((1080, 1920, 3), dtype=np.uint8)
    t.hand = hand_at(600, 300, 50)
    s.detect(t, FRAME_IMG, BASE, full)
    crops = set()
    for dx, dy, size in ((3, -2, 52), (-4, 3, 47), (2, 4, 55), (-3, -3, 45)):   # MediaPipe's frame-to-frame noise
        t.hand = hand_at(600 + dx, 300 + dy, size)
        crops.add(s.detect(t, FRAME_IMG, BASE, full)[1])
    assert len(crops) == 1                       # the crop stays put: MediaPipe keeps tracking (and smoothing)
    assert t.sources[-1] is full                 # the follow crop is cut from the full-resolution frame
    t.hand = hand_at(600, 300, 110)              # the hand came much closer (still under the "big" threshold x 1.3)
    s.detect(t, FRAME_IMG, BASE, full)
    assert s.detect(t, FRAME_IMG, BASE, full)[1] not in crops
