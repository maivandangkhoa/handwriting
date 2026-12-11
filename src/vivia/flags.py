"""Flags drawn with the painter (port of Vivia's Flags.kt): en = USA, vi = Vietnam, ko = South Korea."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF

from . import ui


def draw(p: QPainter, lang: str, r: QRectF, alpha: int = 255) -> None:
    """`alpha` 0..255 dims the flag (the unselected languages)."""
    p.save()
    p.setOpacity(p.opacity() * alpha / 255)
    p.save()
    p.setClipRect(r, Qt.IntersectClip)
    {"vi": _vietnam, "ko": _korea}.get(lang, _usa)(p, r)
    p.restore()
    ui.stroke(p, QColor(255, 255, 255, 120), 2)
    p.drawRect(r)
    p.restore()


def _usa(p: QPainter, r: QRectF) -> None:
    sh = r.height() / 13
    for i in range(13):
        ui.fill(p, "#B22234" if i % 2 == 0 else "#FFFFFF")
        p.drawRect(ui.rect(r.left(), r.top() + i * sh, r.right(), r.top() + (i + 1) * sh + 1))
    canton = ui.rect(r.left(), r.top(), r.left() + r.width() * 0.4, r.top() + sh * 7)
    ui.fill(p, "#3C3B6E")
    p.drawRect(canton)
    ui.fill(p, "#FFFFFF")
    for row in range(4):
        for col in range(5):
            p.drawEllipse(QPointF(canton.left() + canton.width() * (col + 0.5) / 5,
                                  canton.top() + canton.height() * (row + 0.5) / 4), sh * 0.45, sh * 0.45)


def _vietnam(p: QPainter, r: QRectF) -> None:
    ui.fill(p, "#DA251D")
    p.drawRect(r)
    ui.fill(p, "#FFFF00")
    c, big = r.center(), r.height() * 0.3
    star = QPolygonF()
    for i in range(10):
        a = math.radians(-90 + i * 36)
        rad = big if i % 2 == 0 else big * 0.382
        star.append(QPointF(c.x() + rad * math.cos(a), c.y() + rad * math.sin(a)))
    p.drawPolygon(star)


def _korea(p: QPainter, r: QRectF) -> None:
    ui.fill(p, "#FFFFFF")
    p.drawRect(r)
    cx, cy, rad = r.center().x(), r.center().y(), r.height() * 0.22
    disc = ui.rect(cx - rad, cy - rad, cx + rad, cy + rad)
    p.save()
    p.translate(cx, cy)
    p.rotate(-33.7)
    p.translate(-cx, -cy)
    ui.fill(p, "#CD2E3A")
    ui.arc(p, disc, 180, 180, True)
    ui.fill(p, "#0047A0")
    ui.arc(p, disc, 0, 180, True)
    ui.fill(p, "#CD2E3A")
    p.drawEllipse(QPointF(cx - rad / 2, cy), rad / 2, rad / 2)
    ui.fill(p, "#0047A0")
    p.drawEllipse(QPointF(cx + rad / 2, cy), rad / 2, rad / 2)
    p.restore()
    ui.fill(p, "#000000")     # four trigrams: three short bars in each corner, pointing at the centre
    bw, bh = r.width() * 0.16, r.height() * 0.035
    gap = bh * 1.6
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        p.save()
        p.translate(cx + sx * r.width() * 0.33, cy + sy * r.height() * 0.3)
        p.rotate(33.7 if sx == sy else -33.7)
        for k in (-1, 0, 1):
            p.drawRect(ui.rect(-bw / 2, k * gap - bh / 2, bw / 2, k * gap + bh / 2))
        p.restore()
