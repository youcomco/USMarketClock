from __future__ import annotations

import signal
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from src.main_window import MarketClockWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    win = MarketClockWindow()
    app.aboutToQuit.connect(win.tray.hide)

    stop_requested = False

    def handle_sigint(_signum, _frame) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, handle_sigint)

    # بیدار کردن دوره‌ای مفسر پایتون تا Ctrl+C روی ویندوز سریع و بی‌خطا پردازش بشه
    sig_timer = QTimer()
    sig_timer.setInterval(300)

    def check_sigint() -> None:
        if stop_requested:
            app.quit()

    sig_timer.timeout.connect(check_sigint)
    sig_timer.start()

    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()


# END OF main.py