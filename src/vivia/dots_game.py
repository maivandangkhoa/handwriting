"""Pure logic of the connect-the-dots game (port of Vivia's DotsGame.kt): progress through the current picture,
completion and picture wrapping. No Qt."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Picture:
    """One picture: normalised (0..1) points visited in order; the last joins back to the first."""
    name: str                                   # strings key
    points: tuple[tuple[float, float], ...]
    fill: str                                   # colour of the finished shape


def _pts(*v: float) -> tuple:
    return tuple((v[i], v[i + 1]) for i in range(0, len(v), 2))


PICTURES = [
    Picture("pic_star", _pts(0.5, 0.05, 0.62, 0.36, 0.95, 0.38, 0.69, 0.58, 0.79, 0.92,
                             0.5, 0.72, 0.21, 0.92, 0.31, 0.58, 0.05, 0.38, 0.38, 0.36), "#FDD835"),
    Picture("pic_house", _pts(0.5, 0.05, 0.9, 0.4, 0.8, 0.4, 0.8, 0.95, 0.58, 0.95, 0.58, 0.65,
                              0.42, 0.65, 0.42, 0.95, 0.2, 0.95, 0.2, 0.4, 0.1, 0.4), "#E53935"),
    Picture("pic_fish", _pts(0.05, 0.5, 0.25, 0.28, 0.5, 0.2, 0.75, 0.32, 0.95, 0.15, 0.88, 0.5,
                             0.95, 0.85, 0.75, 0.68, 0.5, 0.8, 0.25, 0.72), "#FB8C00"),
    Picture("pic_boat", _pts(0.5, 0.05, 0.5, 0.55, 0.85, 0.55, 0.95, 0.65, 0.8, 0.9, 0.2, 0.9,
                             0.05, 0.65, 0.15, 0.55), "#1E88E5"),
    Picture("pic_heart", _pts(0.5, 0.3, 0.38, 0.12, 0.2, 0.1, 0.06, 0.25, 0.08, 0.48, 0.28, 0.72,
                              0.5, 0.93, 0.72, 0.72, 0.92, 0.48, 0.94, 0.25, 0.8, 0.1, 0.62, 0.12), "#F48FB1"),
]


class DotsGame:
    def __init__(self, pictures: list[Picture] | None = None):
        self.pictures = pictures or PICTURES
        self.index = 0
        self.reached = 0        # number of dots already touched

    @property
    def picture(self) -> Picture:
        return self.pictures[self.index]

    @property
    def count(self) -> int:
        return len(self.picture.points)

    @property
    def next(self) -> int:
        """0-based index of the dot to touch next; equals `count` when done."""
        return self.reached

    @property
    def done(self) -> bool:
        return self.reached >= self.count

    def touch(self, i: int) -> bool:
        """Touching dot `i` (0-based). True when it was the expected next dot."""
        if self.done or i != self.reached:
            return False
        self.reached += 1
        return True

    def step(self, delta: int) -> None:
        """Moves by `delta` pictures with wrapping and restarts progress."""
        self.index = (self.index + delta) % len(self.pictures)
        self.reached = 0

    def next_picture(self) -> None:
        self.step(1)
