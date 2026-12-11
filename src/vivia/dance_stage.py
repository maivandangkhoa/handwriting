"""The Mirror dance stage (port of Vivia's Dance.kt `Stage`): one person, copied by a cartoon character. The stage is
the camera picture mirrored (like a mirror), HEIGHT px tall and as wide as the camera's aspect makes it; no calibration.

The dancer itself (smoothed joints, wrist trails, raised-hands hold) and the "is this a person" test are this repo's
projector_dance ones, which Vivia's were ported from."""
from ..dance_figure import CHARACTERS
from ..projector_dance import JOINTS, LOST_S, Dancer, is_person

HEIGHT = 720.0


class Stage:
    def __init__(self, characters: int = len(CHARACTERS)):
        self._characters = characters
        self.dancer: Dancer | None = None
        self.width = HEIGHT * 16 / 9
        self._character = 0       # kept when the dancer steps away, so they come back as the same animal
        self._now = 0.0

    def update(self, poses: list, aspect: float, t: float) -> None:
        """One tracker result: `poses` = bodies as (33, 3) arrays of camera fractions + visibility, `aspect` = camera
        width / height, `t` seconds."""
        self._now = t
        self.width = HEIGHT * aspect
        pose = next((q for q in poses if is_person(q)), None)
        if pose is None:
            if self.dancer is not None and t - self.dancer.seen >= LOST_S:
                self.dancer = None
            return
        if self.dancer is None:
            self.dancer = Dancer(self._character, lambda: self._now)
        d = self.dancer
        d.update({name: ((1.0 - float(pose[i, 0])) * self.width, float(pose[i, 1]) * HEIGHT, float(pose[i, 2]))
                  for name, i in JOINTS.items()}, t)
        if d.watch_raised_hands(t):
            self.next_character()

    def next_character(self) -> None:
        self._character = (self._character + 1) % self._characters
        if self.dancer is not None:
            self.dancer.character = self._character

    def paw(self):
        """The paw (wrist) nearest the left edge, in stage px: the dancer's pointer for the game menu."""
        if self.dancer is None:
            return None
        wrists = [self.dancer.joints[k] for k in ("l_wrist", "r_wrist") if k in self.dancer.joints]
        return min(wrists, key=lambda q: q[0], default=None)
