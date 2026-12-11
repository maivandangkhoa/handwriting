"""Render Vivia's screen for one game to a PNG, without a camera: python scripts/vivia_shot.py mole out.png [x y hold_s]
(x, y = a fingertip held there, as fractions of the whole screen, for hold_s seconds before the shot)."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QImage, QPainter   # noqa: E402
from PySide6.QtWidgets import QApplication   # noqa: E402

from src.vivia import games, ui              # noqa: E402
from src.vivia.shell import Shell, content_point   # noqa: E402


def main() -> None:
    app = QApplication.instance() or QApplication([])   # noqa: F841
    shell = Shell(sound=False)
    shell.set_active(True)
    shell.select(games.by_id(sys.argv[1]))
    if len(sys.argv) > 5:
        point, hold = content_point(float(sys.argv[3]), float(sys.argv[4])), float(sys.argv[5])
        for i in range(int(hold * 30) + 1):
            shell.dispatch(point, True, 100.0 + i / 30)
    image = QImage(ui.SCREEN_W, ui.SCREEN_H, QImage.Format_RGB32)
    painter = QPainter(image)
    shell.paint(painter)
    painter.end()
    image.save(sys.argv[2])


if __name__ == "__main__":
    main()
