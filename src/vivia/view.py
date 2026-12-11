"""What every Vivia screen is: a rectangle of the projected screen that draws itself and is driven by the fingertip
(port of Vivia's PointerApp + the bits of android.view.View the screens rely on), and the small persisted settings."""
from PySide6.QtGui import QPainter

from .strings import tr


class Store:
    """Small persisted settings: a dict here (tests), QSettings in the app (`QtStore`)."""

    def __init__(self):
        self._values: dict = {}

    def get(self, key: str, default=None):
        return self._values.get(key, default)

    def set(self, key: str, value) -> None:
        self._values[key] = value


class QtStore(Store):
    def __init__(self, settings, prefix: str = "vivia/"):
        self._settings, self._prefix = settings, prefix

    def get(self, key: str, default=None):
        value = self._settings.value(self._prefix + key, default)
        return int(value) if isinstance(default, int) and not isinstance(default, bool) and value is not None else value

    def set(self, key: str, value) -> None:
        self._settings.setValue(self._prefix + key, value)


class Scores:
    """Personal bests per game id. `best` is None until a first result is recorded. Higher is better unless
    `lower_is_better` (e.g. fewest moves)."""

    def __init__(self, store: Store):
        self._store = store

    def best(self, game_id: str) -> int | None:
        value = self._store.get(f"best_{game_id}", -1)
        return value if value >= 0 else None

    def record(self, game_id: str, value: int, lower_is_better: bool = False) -> bool:
        """Records `value`; True when it is a new personal best. 0 points / 0 moves is no result."""
        if value <= 0:
            return False
        old = self.best(game_id)
        better = old is None or (value < old if lower_is_better else value > old)
        if better:
            self._store.set(f"best_{game_id}", value)
        return better


class View:
    """A game screen. Subclasses lay out in `on_size_changed`, take the fingertip in `update` (normalised 0..1 of
    their own rectangle, None = no hand) and paint in `draw` (own pixels, origin top-left). The shell repaints about
    30 times a second, so animations just read the clock in `draw`."""
    title_key = ""
    hint_key = ""

    def __init__(self, shell):
        self.shell = shell
        self.scores: Scores = shell.scores
        self.synth = shell.synth
        self.width = self.height = 0.0

    @property
    def title(self) -> str:
        return tr(self.title_key)

    @property
    def hint(self) -> str:
        """One-line help shown in the HUD."""
        return tr(self.hint_key)

    def resize(self, w: float, h: float) -> None:
        self.width, self.height = float(w), float(h)
        self.on_size_changed(self.width, self.height)

    def on_size_changed(self, w: float, h: float) -> None:
        pass

    def language_changed(self) -> None:
        """Texts changed: views that cache strings in their layout override this."""

    def shown(self) -> None:
        """This screen became the current game."""

    def hidden(self) -> None:
        """Another game was chosen (stop music, drop held notes…)."""

    def update(self, p, t: float) -> None:
        pass

    def update_tips(self, tips: list, t: float) -> None:
        """All five fingertips (index first, then middle, ring, pinky, thumb); empty when there is no hand. Apps that
        play chords override this; the others get the index tip."""
        self.update(tips[0] if tips else None, t)

    def primary(self) -> None:
        """Remote OK key: new game / clear."""

    def step(self, delta: int) -> None:
        """Remote left / right keys."""

    def draw(self, p: QPainter) -> None:
        pass
