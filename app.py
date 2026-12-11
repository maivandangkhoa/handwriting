"""FingerTrace PoC entry point."""
import logging
import sys

from PySide6.QtWidgets import QApplication

from src.ui import MainWindow


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    if "--vivia" in sys.argv:      # Vivia's projector screen alone, full screen: python app.py --vivia [screen index]
        after = sys.argv[sys.argv.index("--vivia") + 1:]
        window.start_vivia(int(after[0]) if after and after[0].isdigit() else None)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
