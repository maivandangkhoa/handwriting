"""Keyboard on a projector: the keyboard is projected with the typed text above it, the camera watches the fingertips,
struck keys are typed (and sound, if `player` is set).

A press needs two things, because one RGB camera cannot see depth:
  * motion: the fingertip moved *relative to its own wrist* and then paused, so a hand travelling over the keys
    (all fingers moving together) types nothing, only a finger that actually taps does;
  * shadow: the fingertip is on the surface, judged by the shadow touch detector like chess does (calibrated by
    touching, then hovering over a ring). If the shadow cannot be calibrated, motion alone decides.
Geometry calibration and the shadow phases (learn -> touch -> hover) are ProjectorChess's, driven through the small
`KeyboardSurface` stand-in for a game.
"""
import math

from PySide6.QtGui import QPainter

from . import config
from .hand_slots import HandSlots
from .hand_tracker import Detection
from .keyboard_proj_view import paint_keyboard
from .projector_chess import ProjectorChess
from .projector_surface import ProjectorSurface
from .typing_session import FINGERTIPS, TypingSession
from .typing_view import KB_ROW_H, KB_UNIT, KB_X, KB_Y

MAX_HAND_SPEED = 3.0     # key units/s: a hand travelling faster than this is moving, not typing
HAND_EMA = 0.4
REFRACTORY_S = 0.3       # after a hand types a key, that hand cannot type another for this long
DWELL_S = 0.2            # a fingertip must stay put this long (longer than the typing mode's) to count as a press
SENSITIVITY = 5
RING = (KB_X + 7 * KB_UNIT, KB_Y + 2.5 * KB_ROW_H)   # canvas point of the touch / hover reference ring


class KeyboardSurface:
    """What ProjectorChess needs of a game: geometry for its reference ring, and somewhere to put the pointer."""
    origin, square, revision, carry = (KB_X, KB_Y), KB_UNIT, 0, False

    def __init__(self):
        self.pointer = None

    def update(self, pointer, touching: bool) -> None:
        self.pointer = pointer


class ProjectorKeyboard(ProjectorChess):
    paints_canvas = True
    markers = ProjectorSurface.markers               # corner discs of the canvas, not a board's
    marker_radius = ProjectorSurface.marker_radius
    ready_note = "Ready: tap the keys. A fingertip only types when it touches the surface."
    hold_note = "The shadow cannot tell touch from hover here: keys are typed from finger motion alone."

    def __init__(self, frame_size: tuple[int, int], canvas_size: tuple[int, int], mirror: bool, flip_vertical: bool):
        super().__init__(KeyboardSurface(), frame_size, canvas_size, mirror, flip_vertical)
        self.player = None              # anything with play(char); None = silent
        self.session = TypingSession()
        self.slots = HandSlots()
        self.session.set_sensitivity(SENSITIVITY)
        self.session._detector.dwell = DWELL_S
        self.session.allow = self._allow
        self._wrist: dict[int, tuple[float, float, float]] = {}   # slot -> (x, y, t) of the last wrist sample
        self._hand_speed: dict[int, float] = {}
        self._last_press: dict[int, float] = {}
        self._on_surface: dict[str, bool] = {}
        self.message = "Open the keyboard on the projector screen, then press Calibrate Projector."

    # ---- what the canvas should show ----
    @property
    def target(self):
        return RING if self.phase in ("touch", "hover") else None

    @property
    def hint(self) -> str:
        return super().hint or "Move a fingertip onto a key and tap it"

    @property
    def playing(self) -> bool:
        return self.phase == "play" and self.mapper.calibrated

    def clear(self) -> None:
        self.session.clear()

    # ---- state ----
    def _forget_hands(self) -> None:
        self.session.update({}, 0.0)
        self.slots.reset()
        self._wrist, self._hand_speed, self._last_press, self._on_surface = {}, {}, {}, {}

    def _geometry_found(self) -> None:
        self._forget_hands()
        super()._geometry_found()

    def _camera_lost(self) -> None:
        self._forget_hands()
        super()._camera_lost()

    def _allow(self, fid: str, now: float) -> bool:
        """A detected press counts only on the surface (when the shadow works), once per hand at a time, and not while
        the whole hand is travelling over the keys."""
        slot = int(fid[4:fid.index("-")])
        if not self.hold_only and not self._on_surface.get(fid, False):
            return False
        if self._hand_speed.get(slot, 0.0) > MAX_HAND_SPEED or now - self._last_press.get(slot, -1e9) < REFRACTORY_S:
            return False
        self._last_press[slot] = now
        return True

    def _track_wrist(self, slot: int, wrist, now: float) -> None:
        prev = self._wrist.get(slot)
        if prev is not None and now > prev[2]:
            v = math.dist(wrist, prev[:2]) / (now - prev[2])
            self._hand_speed[slot] = HAND_EMA * v + (1 - HAND_EMA) * self._hand_speed.get(slot, 0.0)
        self._wrist[slot] = (*wrist, now)

    # ---- per frame ----
    def _play_step(self, det: Detection, now: float) -> None:
        mapped = [[None if (m := self.mapper.map((float(x), float(y)), clamp=False)) is None
                   else ((m[0] - KB_X) / KB_UNIT, (m[1] - KB_Y) / KB_ROW_H) for x, y in hand] for hand in det.hands]
        if not mapped:
            self.detector.observe_empty(det.frame, now)    # no hand: keep the empty-scene model current
            self._forget_hands()
            self.message = "" if self.detector.ready or self.hold_only else "Memorising the keyboard… keep your hand away."
            return
        self.message = self.hold_note if self.hold_only else ""
        ids = iter(self.slots.assign([m[0] for m in mapped if m[0] is not None]))
        points, motion, tips = {}, {}, []
        for h, hand in enumerate(mapped):
            slot = next(ids) if hand[0] is not None else None
            if slot is None:
                continue
            self._track_wrist(slot, hand[0], now)
            for name, idx in FINGERTIPS.items():
                if hand[idx] is not None:
                    fid = f"hand{slot}-{name}"
                    points[fid] = hand[idx]
                    motion[fid] = (hand[idx][0] - hand[0][0], hand[idx][1] - hand[0][1])
                    tips.append((fid, h, idx))
        if not self.hold_only and self.detector.calibrated:
            flags = self.detector.measure_tips(det.frame, [h for h in det.hands], [(h, i) for _, h, i in tips])
            self._on_surface = {fid: f for (fid, _, _), f in zip(tips, flags)}
        for key in self.session.update(points, now, motion):
            if self.player is not None:
                self.player.play(key.char)

    def stats_text(self) -> str:
        if self.phase != "play":
            return f"touch: {self.phase}"
        mode = "motion only" if self.hold_only else f"{sum(self._on_surface.values())} on surface (shadow)"
        return (f"characters typed : {len(self.session.text)}\nfingertips       : {len(self.session.fingertips)}\n"
                f"touch            : {mode}")

    def pointer_ring(self):
        return None

    def paint(self, p: QPainter, to_w, scale: float) -> None:
        paint_keyboard(p, to_w, scale, self)
