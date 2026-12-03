"""Start Agent Pet:  python -m agentpet"""
import sys

from PySide6.QtWidgets import QApplication

from . import config
from .pet import PetWindow
from .storage import Storage
from .tracker import Tracker


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Agent Pet")
    app.setQuitOnLastWindowClosed(False)  # closing the summary window must not quit the pet

    storage = Storage(config.DB_PATH)
    tracker = Tracker(storage)
    tracker.start()

    pet = PetWindow(storage, tracker)
    pet.show()

    code = app.exec()
    tracker.stop()
    sys.exit(code)


if __name__ == "__main__":
    main()
