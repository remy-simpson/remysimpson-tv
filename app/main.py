from __future__ import annotations

import sys


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
        from app.ui.main_window import MainWindow
    except ImportError:
        print("PySide6 manque. Lance run.bat pour installer les dépendances.")
        return 1
    app = QApplication(sys.argv)
    app.setApplicationName("remysimpson TV Simple Player")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
