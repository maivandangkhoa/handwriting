"""Paints the projected keyboard on the logical canvas: the typed text on top, the keys below, lit when struck."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen

from .keyboard_layout import KEYS, LAYOUT_H, LAYOUT_W
from .typing_view import KB_UNIT, KB_X, KB_Y, KB_ROW_H

FLASH_S = 0.3
MAX_TEXT = 400     # characters kept visible; older text scrolls off the front


def paint_keyboard(p: QPainter, to_w, scale: float, kb, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    session = kb.session
    fired = session.last_fired[0] if session.last_fired and now - session.last_fired[1] < FLASH_S else None
    under = session.active_keys()

    def rect(x, y, w, h) -> QRectF:
        return QRectF(to_w((x, y)), to_w((x + w, y + h)))

    def font(px: int, family: str = "Helvetica") -> QFont:
        f = QFont(family)
        f.setPixelSize(max(int(px * scale), 6))
        return f

    p.setPen(QPen(QColor(90, 90, 100), max(2 * scale, 1)))
    p.setBrush(QColor(22, 22, 28))
    p.drawRoundedRect(rect(40, 24, 1200, 190), 10 * scale, 10 * scale)
    p.setPen(QColor(245, 245, 245))
    p.setFont(font(44, "Menlo"))
    text = session.text[-MAX_TEXT:].replace("\t", "    ") + "▌"
    p.drawText(rect(60, 34, 1160, 172), Qt.TextWordWrap | Qt.AlignBottom, text)
    if not session.text or kb.phase != "play":
        p.setPen(QColor(150, 150, 150))
        p.setFont(font(24))
        p.drawText(rect(60, 34, 1160, 60), Qt.AlignLeft, kb.hint)

    p.setFont(font(24))
    for key in KEYS:
        cell = rect(KB_X + key.x * KB_UNIT + 3, KB_Y + key.y * KB_ROW_H + 3, key.w * KB_UNIT - 6, key.h * KB_ROW_H - 6)
        p.setPen(QPen(QColor(120, 120, 130), max(2 * scale, 1)))
        p.setBrush(QColor(60, 200, 110) if key == fired else QColor(70, 120, 210) if key in under else QColor(48, 48, 54))
        p.drawRoundedRect(cell, 8 * scale, 8 * scale)
        p.setPen(QColor(240, 240, 240))
        p.drawText(cell, Qt.AlignCenter, key.name)

    p.setBrush(QColor(255, 170, 40))
    p.setPen(QPen(QColor(255, 255, 255), max(2 * scale, 1)))
    for x, y in session.fingertips.values():
        if 0 <= x <= LAYOUT_W and 0 <= y <= LAYOUT_H:
            p.drawEllipse(QPointF(to_w((KB_X + x * KB_UNIT, KB_Y + y * KB_ROW_H))), 7 * scale, 7 * scale)
