"""The animals of the colouring screen (port of Vivia's Animals.kt): simple shape-built animals with big regions a
fingertip can hit. A part is a QPainterPath outlined in a 0..100 square (y down); later parts lie on top of earlier ones."""
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QPolygonF


@dataclass(frozen=True)
class Animal:
    name: str                    # strings key
    parts: tuple


def _oval(cx: float, cy: float, rx: float, ry: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QRectF(cx - rx, cy - ry, 2 * rx, 2 * ry))
    return path


def _circle(cx: float, cy: float, r: float) -> QPainterPath:
    return _oval(cx, cy, r, r)


def _poly(*xy: float) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)]))
    path.closeSubpath()
    return path


def _rect(left: float, top: float, right: float, bottom: float) -> QPainterPath:
    return _poly(left, top, right, top, right, bottom, left, bottom)


ALL = [
    Animal("animal_cat", (
        _oval(50, 84, 26, 14),                                          # body
        _poly(24, 40, 28, 12, 46, 30), _poly(76, 40, 72, 12, 54, 30),   # ears
        _oval(50, 54, 30, 26),                                          # head
        _circle(39, 50, 6), _circle(61, 50, 6),                         # eyes
        _poly(45, 60, 55, 60, 50, 67),                                  # nose
    )),
    Animal("animal_fish", (
        _poly(40, 34, 56, 12, 64, 36), _poly(44, 66, 56, 88, 62, 64),   # fins
        _poly(70, 50, 96, 28, 96, 72),                                  # tail
        _oval(44, 50, 33, 21),                                          # body
        _oval(40, 56, 18, 8),                                           # belly
        _circle(28, 44, 5),                                             # eye
    )),
    Animal("animal_duck", (
        _oval(44, 68, 34, 22),                                          # body
        _oval(38, 66, 17, 11),                                          # wing
        _circle(68, 32, 17),                                            # head
        _poly(82, 28, 98, 34, 82, 42),                                  # beak
        _circle(72, 27, 3.5),                                           # eye
    )),
    Animal("animal_elephant", (
        _rect(30, 70, 42, 94), _rect(60, 70, 72, 94),                   # legs
        _oval(56, 56, 32, 22),                                          # body
        _poly(84, 50, 94, 60, 90, 76, 84, 66),                          # tail
        _poly(20, 54, 36, 58, 28, 90, 12, 90),                          # trunk
        _circle(30, 44, 17),                                            # head
        _circle(46, 40, 12),                                            # ear
        _circle(25, 38, 3),                                             # eye
    )),
]
