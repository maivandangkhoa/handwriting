"""Where the hand tracker looks each frame: a hybrid search that keeps far-off hands big enough for MediaPipe.

MediaPipe shrinks whatever it is given to ~192 px to find a palm, so a far-off hand in a big region is too small.
  board   the base region (calibrated canvas + margin, or the whole frame) in VIDEO mode: the plain behaviour, kept
          while the hand is big enough there, so near the camera nothing changes
  follow  a square around the hand, cut from the camera's full-resolution frame, a small hand fills a good part.
          It stays put while the hand stays well inside it and about the same size, so MediaPipe tracks (and
          smooths) the hand from frame to frame; a crop chasing the hand every frame made a still finger jitter
  scan    no hand: alternate the base region with one overlapping tile of it, so a near hand is still found within
          two frames and a far one within 2 x tiles frames
Only for one hand: a crop around one hand would lose the other.
"""
import numpy as np

from . import config
from .hand_tracker import Box


def _box_of(base: Box | None, frame_size: tuple[int, int]) -> Box:
    return base if base is not None else (0, 0, frame_size[0], frame_size[1])


def tiles(region: Box, grid=config.HAND_TILE_GRID, size=config.HAND_TILE_SIZE) -> list[Box]:
    """Overlapping tiles covering `region`, row by row."""
    x0, y0, x1, y1 = region
    tw, th = int((x1 - x0) * size), int((y1 - y0) * size)
    cols, rows = grid
    out = []
    for r in range(rows):
        for c in range(cols):
            tx = x0 + (c * (x1 - x0 - tw) // (cols - 1) if cols > 1 else 0)
            ty = y0 + (r * (y1 - y0 - th) // (rows - 1) if rows > 1 else 0)
            out.append((tx, ty, tx + tw, ty + th))
    return out


def hand_size(hand: np.ndarray) -> float:
    """Longest side of the landmarks' bounding box, in pixels."""
    return float(max(np.ptp(hand[:, 0]), np.ptp(hand[:, 1])))


def follow_box(hand: np.ndarray, frame_size: tuple[int, int]) -> Box:
    """Square around the hand, `HAND_FOLLOW_SCALE` x its size, shifted (not shrunk) to stay inside the frame."""
    w, h = frame_size
    side = int(min(max(config.HAND_FOLLOW_SCALE * hand_size(hand), config.HAND_FOLLOW_MIN_PX), w, h))
    cx = (hand[:, 0].min() + hand[:, 0].max()) / 2
    cy = (hand[:, 1].min() + hand[:, 1].max()) / 2
    x0 = int(min(max(cx - side / 2, 0), w - side))
    y0 = int(min(max(cy - side / 2, 0), h - side))
    return (x0, y0, x0 + side, y0 + side)


class HandSearch:
    def __init__(self):
        self.state = "board"
        self._follow: Box | None = None
        self._misses = 0
        self._tile = 0
        self._base_turn = True      # scan: is the next look at the whole base region?

    def plan(self, base: Box | None, frame_size: tuple[int, int]) -> tuple[Box | None, str, str]:
        """(roi, tracker mode, what) for the coming frame; what is "base", "tile" or "follow"."""
        if self.state == "follow":
            return self._follow, "follow", "follow"
        if self.state == "scan" and not self._base_turn:
            ts = tiles(_box_of(base, frame_size))
            return ts[self._tile % len(ts)], "image", "tile"
        return base, "video", "base"

    def observe(self, hand: np.ndarray | None, looked: str, base: Box | None, frame_size: tuple[int, int]) -> None:
        """Update the state from what the planned look found (`hand` in full-frame pixels, or None)."""
        if hand is None:
            if looked == "follow":
                self._misses += 1
                if self._misses < config.HAND_FOLLOW_MISSES:
                    return
            if looked == "tile":
                self._tile += 1
            self.state, self._base_turn = "scan", looked != "base"
            return
        if looked != "tile":            # judge the hand against the region it would be searched in
            region = _box_of(base, frame_size)
            threshold = config.HAND_SMALL_FRACTION * max(region[2] - region[0], region[3] - region[1])
            if looked == "follow":
                threshold *= config.HAND_BIG_HYSTERESIS
            if hand_size(hand) >= threshold:
                self.state = "board"
                return
        keep = self.state == "follow" and looked == "follow" and self._fits(hand)
        self.state, self._misses = "follow", 0
        if not keep:
            self._follow = follow_box(hand, frame_size)

    def _fits(self, hand: np.ndarray) -> bool:
        """The hand is still well inside the follow crop and about the size the crop was cut for."""
        x0, y0, x1, y1 = self._follow
        side = x1 - x0
        m = config.HAND_FOLLOW_EDGE * side
        inside = (hand[:, 0].min() >= x0 + m and hand[:, 0].max() <= x1 - m and
                  hand[:, 1].min() >= y0 + m and hand[:, 1].max() <= y1 - m)
        want = max(config.HAND_FOLLOW_SCALE * hand_size(hand), config.HAND_FOLLOW_MIN_PX)
        return inside and 1 / config.HAND_FOLLOW_RESIZE <= side / want <= config.HAND_FOLLOW_RESIZE

    def detect(self, tracker, frame: np.ndarray, base: Box | None, full: np.ndarray | None = None):
        """One frame through `tracker` (a HandTracker): returns the Detection and, while following a hand, the crop
        used (for the preview; the scan tiles change every frame and would only flicker there). `full`: the same
        frame at the camera's full resolution, which the follow crop is cut from."""
        size = (frame.shape[1], frame.shape[0])
        roi, mode, looked = self.plan(base, size)
        det = tracker.detect(frame, roi, mode, full if looked == "follow" else None)
        self.observe(det.landmarks_px, looked, base, size)
        return det, (roi if looked == "follow" else None)
