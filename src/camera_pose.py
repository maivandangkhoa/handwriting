"""Where a camera stands relative to the projection wall, from its calibration alone (port of vivia's CameraPose).

The wall -> image homography of a pinhole camera is K·[r1 r2 t] (focal length from an assumed field of view). From it
the camera centre in wall coordinates follows, and with it the parallax "lean": a fingertip hovering a distance z in
front of the canvas centre maps to a canvas point z·lean away from the point under it. Two cameras tell touch from
hover by how far apart their leans are (`spread`). Wall units: canvas widths, origin at the canvas top-left, y down.
Mirroring or flipping the view only flips the sign of the camera's distance, which is taken absolute.
"""
import math

import cv2
import numpy as np

from . import config

Point = tuple[float, float]


def centre(view_corners: list[Point], frame_size: tuple[int, int], canvas_size: tuple[int, int],
           hfov_deg: float = config.STEREO_HFOV_DEG) -> np.ndarray | None:
    """Camera centre (x, y, distance from the wall) in canvas widths, from where the camera sees the canvas corners
    (TL, TR, BR, BL, view pixels); None if they do not solve."""
    fw, fh = frame_size
    sh = canvas_size[1] / canvas_size[0]
    f = 0.5 / math.tan(math.radians(hfov_deg) / 2)            # focal length in image widths
    wall = np.array([(0, 0), (1, 0), (1, sh), (0, sh)], dtype=np.float32)
    rays = np.array([((x / fw - 0.5) / f, (y / fw - fh / fw / 2) / f) for x, y in view_corners], dtype=np.float32)
    g = cv2.getPerspectiveTransform(wall, rays)
    if not np.all(np.isfinite(g)):
        return None
    m1, m2, m3 = g[:, 0], g[:, 1], g[:, 2]
    scale = 2 / (np.linalg.norm(m1) + np.linalg.norm(m2))
    sign = -scale if m3[2] < 0 else scale                       # the wall is in front of the camera
    r1, r2, t = m1 * sign, m2 * sign, m3 * sign
    r = np.stack([r1, r2, np.cross(r1, r2)])                    # rows = the rotation's columns
    c = -(r @ t)                                                # camera centre in wall coordinates: -Rᵀt
    if abs(c[2]) < 1e-6:
        return None
    return np.array([c[0], c[1], abs(c[2])])


def lean(view_corners: list[Point], frame_size: tuple[int, int], canvas_size: tuple[int, int]) -> Point | None:
    """Where this camera puts a fingertip hovering in front of the canvas centre, relative to the point under it, per
    unit of hover (canvas widths both)."""
    c = centre(view_corners, frame_size, canvas_size)
    if c is None:
        return None
    sh = canvas_size[1] / canvas_size[0]
    return (float((0.5 - c[0]) / c[2]), float((sh / 2 - c[1]) / c[2]))


def spread(a: Point, b: Point) -> float:
    """How far apart two cameras put a hovering fingertip, per unit of hover. vivia 2026-12-07: two cameras either
    side of the screen 0.94 (worked), two side by side 0.28 (could not tell a hover from a touch)."""
    return math.dist(a, b)
