# SPDX-License-Identifier: GPL-3.0-or-later
"""The boot splash while the launcher loads.

Plymouth leaves its last frame on the screen when it quits, but cage clears
it as it starts, and the launcher then takes seconds (Python, Qt, the main
window) to draw: the TV sat black in between. This window shows the
Plymouth theme's picture (qml/BootSplash.qml) as soon as Qt is up, and
closes once the main window has drawn its first frame.

early() runs before the launcher's own modules are imported (bin/
bigforlinx-home): on a cold boot those imports alone take ~1.4 s.
"""
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEventLoop, QLocale, QTimer, QTranslator, QUrl
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtQuick import QQuickView

HERE = Path(__file__).resolve().parent
THEME = Path("/usr/share/plymouth/themes/bigforlinx")
QML = HERE / "qml" / "BootSplash.qml"
current: "BootSplash | None" = None      # the splash early() showed, for app.main()
_translator: QTranslator | None = None


def uptime() -> float:
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return -1.0


def application() -> QGuiApplication:
    """The launcher's QGuiApplication, created once with its identity and
    translation."""
    global _translator
    app = QGuiApplication.instance()
    if app is not None:
        return app
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    QGuiApplication.setApplicationName("Big ForlinxOS Home")
    QGuiApplication.setOrganizationName("bigforlinx")
    QGuiApplication.setDesktopFileName("bigforlinx-home")
    app = QGuiApplication(sys.argv)
    from .settings import Settings  # json only: cheap
    _translator = QTranslator()
    lang = Settings().get("language") or QLocale.system().name()
    if _translator.load(f"bigforlinx_home_{lang}", str(HERE / "i18n")):
        app.installTranslator(_translator)
    return app


def wanted() -> bool:
    return not os.environ.get("BIGFORLINX_SCREENSHOT") and "--windowed" not in sys.argv


def early() -> None:
    """Qt and the splash on screen first; the launcher loads behind it."""
    global current
    application()
    if wanted() and current is None:
        current = BootSplash()


class BootSplash:
    """Shown at construction; close_after_first_frame() ends it."""

    def __init__(self, theme: Path = THEME, wait_ms: int = 1500):
        self.view: QQuickView | None = None
        if not (theme / "logo.png").is_file():
            return                      # theme not installed (development PC)
        view = QQuickView()
        view.setColor(QColor("black"))
        view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
        view.setTitle("Big ForlinxOS")
        view.rootContext().setContextProperty("splashTheme", QUrl.fromLocalFile(str(theme)).toString() + "/")
        view.setSource(QUrl.fromLocalFile(str(QML)))
        if view.status() != QQuickView.Status.Ready:
            return
        drawn = []
        view.frameSwapped.connect(lambda: drawn.append(True))
        view.showFullScreen()
        self.view = view
        # The rest of main() blocks the event loop: get the first frame out now.
        end = time.monotonic() + wait_ms / 1000
        while not drawn and time.monotonic() < end:
            QGuiApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
        print(f"[boot] splash on screen at {uptime():.2f} s of uptime", flush=True)

    def close_after_first_frame(self, window) -> None:
        """Close once `window` (the main QQuickWindow) has a frame on screen."""
        if self.view is None:
            return
        if window is None:
            self.close()
            return
        done = []

        def swapped():
            if not done:
                done.append(True)
                print(f"[boot] launcher on screen at {uptime():.2f} s of uptime", flush=True)
                QTimer.singleShot(120, self.close)   # the frame reaches the screen first
        window.frameSwapped.connect(swapped)
        QTimer.singleShot(15000, self.close)         # never left over the launcher

    def close(self) -> None:
        if self.view is not None:
            self.view.close()
            self.view.deleteLater()
            self.view = None
