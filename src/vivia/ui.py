"""The one look of every Vivia control (port of Vivia's Ui.kt) plus the few drawing helpers that make a QPainter
behave like the Android canvas the screens were written for.

Everything is in pixels of Vivia's 1920x1080 projector screen (density 2: 1 dp = 2 px); the shell scales the painter.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen

SCREEN_W, SCREEN_H = 1920, 1080
DENSITY = 2.0
BASE, HOVER = QColor("#2A2A2A"), QColor("#37474F")
ACTIVE, PROGRESS = QColor("#2E7D32"), QColor("#00E676")
PANEL, FRAME = QColor("#1C1C1C"), QColor("#5A5A5A")
BACKGROUND = QColor("#101010")
WHITE = QColor("#FFFFFF")
PANEL_PAD = 14.0
INFO_RESERVE_DP, INFO_BAR_DP = 76.0, 72.0     # each game view's bottom margin (room for the info bar); bar + its margin
FAMILIES = ["Roboto", "Helvetica Neue", "Arial"]

# The one colour palette shared by Draw and Colouring (18 colours = 3 columns x 6 rows).
PALETTE = [QColor(c) for c in (
    "#E53935", "#FB8C00", "#FDD835", "#43A047", "#1E88E5", "#8E24AA",
    "#F48FB1", "#8D6E63", "#C0CA33", "#00897B", "#00ACC1", "#40C4FF",
    "#3949AB", "#E040FB", "#D7B899", "#9E9E9E", "#455A64", "#FFFFFF")]
PALETTE_COLS = 3


def dp(v: float) -> float:
    return v * DENSITY


# ---- painter helpers (Android Paint -> QPainter) ----
def fill(p: QPainter, color) -> None:
    """Android FILL paint: shapes drawn next are filled with `color`, no outline."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))


def stroke(p: QPainter, color, width: float, round_cap: bool = False, round_join: bool = False) -> None:
    """Android STROKE paint: shapes drawn next are outlined only."""
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.RoundCap if round_cap else Qt.FlatCap)
    pen.setJoinStyle(Qt.RoundJoin if round_join else Qt.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)


def with_alpha(color, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


def rect(left: float, top: float, right: float, bottom: float) -> QRectF:
    """Android RectF(left, top, right, bottom)."""
    return QRectF(QPointF(left, top), QPointF(right, bottom))


def inset(r: QRectF, dx: float, dy: float | None = None) -> QRectF:
    dy = dx if dy is None else dy
    return r.adjusted(dx, dy, -dx, -dy)


def contains(r: QRectF, pt) -> bool:
    return pt is not None and r.left() <= pt[0] < r.right() and r.top() <= pt[1] < r.bottom()


def arc(p: QPainter, r: QRectF, start: float, sweep: float, use_center: bool = False) -> None:
    """Android drawArc: degrees, clockwise from 3 o'clock. Uses the current pen / brush (fill -> pie or chord)."""
    a, s = int(round(-start * 16)), int(round(-sweep * 16))
    if p.brush().style() == Qt.NoBrush:
        p.drawArc(r, a, s)
    elif use_center:
        p.drawPie(r, a, s)
    else:
        p.drawChord(r, a, s)


def font(size: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(FAMILIES)
    f.setPixelSize(max(int(round(size)), 1))
    f.setBold(bold)
    return f


def text_width(s: str, size: float, bold: bool = False) -> float:
    return QFontMetricsF(font(size, bold)).horizontalAdvance(s)


def wrap(s: str, size: float, width: float) -> list[str]:
    """`s` broken into lines no wider than `width` at word boundaries (as an Android TextView wraps)."""
    m, out = QFontMetricsF(font(size)), []
    for para in s.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}" if line else word
            if line and m.horizontalAdvance(trial) > width:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


def text(p: QPainter, s: str, x: float, y: float, size: float, color=WHITE, align: str = "center",
         bold: bool = False) -> None:
    """Android drawText: `y` is the baseline; `align` ("left" / "center" / "right") says what `x` is."""
    f = font(size, bold)
    p.setFont(f)
    p.setPen(QColor(color))
    w = QFontMetricsF(f).horizontalAdvance(s) if align != "left" else 0.0
    p.drawText(QPointF(x - (w / 2 if align == "center" else w if align == "right" else 0.0), y), s)


def text_mid(p: QPainter, s: str, cx: float, cy: float, size: float, color=WHITE, align: str = "center",
             bold: bool = False) -> None:
    """Text vertically centred on `cy` (Android's `cy - (descent + ascent) / 2` baseline)."""
    m = QFontMetricsF(font(size, bold))
    text(p, s, cx, cy + (m.ascent() - m.descent()) / 2, size, color, align, bold)


# ---- layout ----
def play_area(w: float, h: float) -> QRectF:
    """The area every screen lays its frames out in, in a game view's own pixels (`w` x `h`): top level with the menu
    panel, left edge one gap right of it, and bottom the same gap above the info bar."""
    top = (h + dp(INFO_RESERVE_DP)) * 0.02 - PANEL_PAD            # = the menu panel's top
    left = w * 0.16
    gap = left - (w * 0.14 + PANEL_PAD)                           # left minus the menu panel's right edge
    return rect(left, top, w * 0.988, h + dp(INFO_RESERVE_DP - INFO_BAR_DP) - gap)


# ---- controls ----
def panel(p: QPainter, r: QRectF, color=PANEL) -> None:
    """Framed rounded container that groups controls or content (menu, palette, side panel, play area)."""
    p.setPen(QPen(FRAME, 3))
    p.setBrush(QColor(color))
    p.drawRoundedRect(r, 24, 24)


def button(p: QPainter, r: QRectF, label: str, cursor, dwell, active: bool = False, holdable: bool = True,
           text_scale: float = 0.4) -> None:
    """Rounded button with a label; `active` = selected/on, `holdable` = show hold progress while hovered."""
    hover = contains(r, cursor)
    rad = r.height() / 4
    fill(p, ACTIVE if active else HOVER if hover else BASE)
    p.drawRoundedRect(r, rad, rad)
    if holdable and hover and dwell.holding_on(lambda a: contains(r, a)):
        fill(p, with_alpha(PROGRESS, 150))
        p.drawRoundedRect(rect(r.left(), r.bottom() - 8, r.left() + r.width() * dwell.progress, r.bottom()), 4, 4)
    text_mid(p, label, r.center().x(), r.center().y(), r.height() * text_scale)


def swatch_grid(area: QRectF, count: int, cols: int = PALETTE_COLS) -> list[tuple[tuple[float, float], float]]:
    """Swatch (centre, radius) laid out as a `cols`-column grid, centred inside `area`; the radius is as big as fits."""
    rows = (count + cols - 1) // cols
    cell = min(area.width() / cols, area.height() / rows)
    x0, y0 = area.center().x() - cell * cols / 2, area.center().y() - cell * rows / 2
    return [((x0 + (i % cols + 0.5) * cell, y0 + (i // cols + 0.5) * cell), cell * 0.34) for i in range(count)]


def on_swatch(pt, c, r: float) -> bool:
    return pt is not None and math.dist(pt, c) <= r * 1.2


def swatch(p: QPainter, c, r: float, color, selected: bool, cursor, dwell) -> None:
    """Colour disc: white ring when selected, grey ring on hover, green arc filling while holding."""
    centre = QPointF(*c)
    fill(p, color)
    p.drawEllipse(centre, r, r)
    hover = on_swatch(cursor, c, r)
    rr = r * 1.25
    if selected or hover:
        stroke(p, WHITE if selected else HOVER, r * 0.25)
        p.drawEllipse(centre, rr, rr)
    if hover and dwell.holding_on(lambda a: on_swatch(a, c, r)):
        stroke(p, PROGRESS, r * 0.25)
        arc(p, rect(c[0] - rr, c[1] - rr, c[0] + rr, c[1] + rr), -90, 360 * dwell.progress)
