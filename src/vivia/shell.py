"""Vivia's screen as one paintable object (port of the layout + routing in Vivia's MainActivity / activity_main.xml):
the game menu on the left, the current game, the info bar (camera preview + HUD) under it.

Everything is laid out for Vivia's 1920x1080 projector screen at density 2; `paint` expects a painter scaled so that
this is the whole screen. The pointer comes in normalised over the *content* area (the screen minus a 12 dp margin).
"""
import logging

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from . import games, ui
from .menu import MenuView
from .sound import Synth
from .strings import language, set_language, tr
from .view import Scores, Store

log = logging.getLogger(__name__)
MARGIN = ui.dp(12)
CONTENT = QRectF(MARGIN, MARGIN, ui.SCREEN_W - 2 * MARGIN, ui.SCREEN_H - 2 * MARGIN)
VIEW_H = CONTENT.height() - ui.dp(ui.INFO_RESERVE_DP)       # games stop short of the info bar
MENU_W = int(CONTENT.width() * 0.155)                       # the menu column owns the full left edge
HUD_COLOR = QColor(255, 255, 255, 0xD0)
HUD_SIZE, HUD_LINE = ui.dp(13), ui.dp(13) * 1.17
FRAME_COLOR = QColor(0, 229, 255)


def content_point(sx: float, sy: float) -> tuple[float, float]:
    """A point of the whole screen (fractions 0..1) as the normalised content coordinates `dispatch` takes."""
    return ((sx * ui.SCREEN_W - CONTENT.left()) / CONTENT.width(), (sy * ui.SCREEN_H - CONTENT.top()) / CONTENT.height())


class Shell:
    def __init__(self, store: Store | None = None, sound: bool = True):
        self.store = store or Store()
        self.scores = Scores(self.store)
        self.synth = Synth(sound)
        set_language(self.store.get("language", "en"))
        self.app = games.by_id(self.store.get("lastGame", "")) or games.ALL[0]
        self._views: dict = {}
        self.menu = MenuView()
        self.menu.language = language()
        self.menu.on_select = lambda i: self.select(games.ALL[i])
        self.menu.on_language = self.set_language
        self.menu.resize(CONTENT.width(), CONTENT.height())
        self._refresh_menu()
        self.on_game_changed = lambda game: None
        # what the HUD and the info bar show; the host keeps these current
        self.pen_pinch = False          # Draw: pinch to draw instead of pointing
        self.mirror = False
        self.fps = 0
        self.status = ""                # e.g. camera state, shown in [brackets]
        self.calibrated = False
        self.cameras = 1                # cameras in use: 2 = both calibrated (wall touch possible)
        self.waiting = False            # two cameras, but not both seeing the hand yet
        self.touching = False           # two cameras: the fingertip is on the wall (holds take a third)
        self.preview: QImage | None = None
        self.preview_shown = True
        self.frame_shown = False        # outline of the real screen edge
        self.active = False             # on screen now: the current game's music etc. may run

    # ---- games ----
    @property
    def view(self):
        """The current game's screen (created the first time the game is opened)."""
        v = self._views.get(self.app.id)
        if v is None:
            v = self._views[self.app.id] = self.app.create(self)
            v.resize(CONTENT.width(), VIEW_H)
        return v

    def _refresh_menu(self) -> None:
        self.menu.set_items([tr(g.label) for g in games.ALL])
        self.menu.selected = games.ALL.index(self.app)

    def set_active(self, on: bool) -> None:
        """The host shows (or stops showing) Vivia's screen."""
        if on != self.active:
            self.active = on
            self.view.shown() if on else self.view.hidden()

    def select(self, game) -> None:
        if game is self.app:
            return
        if self.active:
            self.view.hidden()
        self._release()
        self.app = game
        self.store.set("lastGame", game.id)
        self.menu.selected = games.ALL.index(game)
        log.info("app=%s", game.id.upper())
        if self.active:
            self.view.shown()
        self.on_game_changed(game)

    def _release(self) -> None:
        """No hand any more, for every screen."""
        for gid, v in self._views.items():
            v.update_pen(None, False, 0.0) if gid == "draw" else v.update_tips([], 0.0)

    def next_game(self) -> None:
        self.select(games.ALL[(games.ALL.index(self.app) + 1) % len(games.ALL)])

    def set_language(self, tag: str) -> None:
        set_language(tag)
        self.store.set("language", language())
        self.menu.language = language()
        self._refresh_menu()
        for v in self._views.values():
            v.language_changed()

    # ---- input ----
    def dispatch(self, p, down: bool, t: float, tips: list | None = None) -> None:
        """Routes a pointer in normalised content coordinates to the menu, then the running game. `tips` = all five
        fingertips (index first) when known; `down` = pen down (Draw only)."""
        in_menu = self.menu.update(p, t)
        k = CONTENT.height() / VIEW_H     # the menu spans the full content height, games are shorter: rescale y
        scale = lambda q: (q[0], q[1] * k)
        q = scale(p) if p is not None else None
        if self.app.id == "draw":
            self.view.update_pen(None if in_menu else q, down and not in_menu, t)
        else:
            self.view.update_tips([] if in_menu else [scale(x) for x in tips] if tips else [q] if q else [], t)

    def on_poses(self, poses: list, aspect: float, t: float) -> None:
        """Mirror dance: the bodies go to the dance screen, and the dancer's paw nearest the menu becomes the pointer,
        so they can pick another game."""
        if self.app.id != "dance":
            return
        paw = self.view.on_poses(poses, aspect, t)
        self.menu.update(None if paw is None else (paw[0], paw[1] * VIEW_H / CONTENT.height()), t)

    def primary(self) -> None:
        """Remote OK: new game / clear."""
        self.view.clear() if self.app.id == "draw" else self.view.primary()

    def step(self, delta: int) -> None:
        """Remote left / right."""
        if self.app.id == "draw":
            self.view.color_index += delta
        else:
            self.view.step(delta)

    def toggle_pen(self) -> None:
        """Remote up (Draw only): pinch <-> point."""
        if self.app.id == "draw":
            self.pen_pinch = not self.pen_pinch

    # ---- painting ----
    def hud_text(self) -> str:
        common = tr("hud_common", tr("on" if self.mirror else "off"), self.fps, f"   [{self.status}]" if self.status else "")
        state = tr("hud_wall_touch") if self.touching else tr("hud_waiting_hand") if self.waiting else ""
        common += "   " + tr("hud_touch_cameras", self.cameras, state)
        ok = " ✓" if self.calibrated else ""
        if self.app.id == "draw":
            return tr("hud_pen", tr("pen_pinch" if self.pen_pinch else "pen_point"), common, tr("hud_tail_draw", ok))
        return f"{self.view.title}   {common}\n{self.view.hint}  {tr('hud_tail', ok)}"

    def paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(QRectF(0, 0, ui.SCREEN_W, ui.SCREEN_H), ui.BACKGROUND)
        p.save()
        p.translate(CONTENT.topLeft())
        p.save()
        p.setClipRect(QRectF(0, 0, CONTENT.width(), VIEW_H))
        self.view.draw(p)
        p.restore()
        self.menu.draw(p)
        self._paint_info_bar(p)
        p.restore()
        if self.frame_shown:
            e = ui.dp(6) / 2
            ui.stroke(p, FRAME_COLOR, ui.dp(6))
            p.drawRect(ui.rect(e, e, ui.SCREEN_W - e, ui.SCREEN_H - e))

    def _paint_info_bar(self, p: QPainter) -> None:
        w, h, m = CONTENT.width(), CONTENT.height(), ui.dp(4)
        ui.stroke(p, ui.FRAME, ui.dp(1.5))
        p.setBrush(ui.PANEL)
        p.drawRoundedRect(ui.rect(m + MENU_W, h - m - ui.dp(68), w - m, h - m), ui.dp(12), ui.dp(12))
        if self.preview_shown:
            box = QRectF(ui.dp(9) + MENU_W, h - ui.dp(9) - ui.dp(58), ui.dp(104), ui.dp(58))
            p.fillRect(box, Qt.black)
            img = self.preview
            if img is not None and not img.isNull():       # centre-cropped to the box
                k = max(box.width() / img.width(), box.height() / img.height())
                sw, sh = box.width() / k, box.height() / k
                p.drawImage(box, img, QRectF((img.width() - sw) / 2, (img.height() - sh) / 2, sw, sh))
        lines = ui.wrap(self.hud_text(), HUD_SIZE, w - m - ui.dp(8) - ui.dp(130) - MENU_W)
        y = h - ui.dp(20) - HUD_SIZE * 0.24 - HUD_LINE * (len(lines) - 1)
        for line in lines:
            ui.text(p, line, ui.dp(130) + MENU_W, y, HUD_SIZE, HUD_COLOR, align="left")
            y += HUD_LINE
