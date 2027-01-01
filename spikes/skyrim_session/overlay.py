"""Phase 0 item 3: a see-through, click-through window that stays on top without taking focus.

Throwaway. It shows each line it reads from standard input, and closes when the input ends.

Usage: python overlay.py check     (tests it on the desktop; needs no game)
"""

import ctypes
import subprocess
import sys
import threading
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # work in real pixels, not scaled ones
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
ctypes.windll.gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
MARK = (40, 200, 80)  # a solid square in the corner, so a test can see whether it is on screen


def show() -> None:
    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QWidget

    class Reader(QObject):
        line = Signal(str)
        ended = Signal()

        def run(self) -> None:
            for text in sys.stdin:
                self.line.emit(text.strip())
            self.ended.emit()

    app = QApplication([])
    flags = (
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint
        | Qt.WindowType.Tool  # no taskbar button
        | Qt.WindowType.WindowTransparentForInput  # clicks go to the game
        | Qt.WindowType.WindowDoesNotAcceptFocus
    )
    window = QWidget(None, flags)
    window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    mark, label = QFrame(), QLabel("")
    mark.setFixedSize(24, 24)
    mark.setStyleSheet(f"background: rgb{MARK};")
    label.setStyleSheet("color: white; font-size: 30px; font-weight: 600;")
    panel = QFrame()
    panel.setObjectName("panel")
    panel.setStyleSheet("#panel { background: rgba(0, 0, 0, 170); }")
    inner, outer = QHBoxLayout(panel), QHBoxLayout(window)
    for row in (inner, outer):
        row.setContentsMargins(0, 0, 0, 0)
    inner.addWidget(mark, alignment=Qt.AlignmentFlag.AlignTop)
    inner.addWidget(label, stretch=1)
    outer.addWidget(panel)
    window.resize(900, 90)
    screen = app.primaryScreen().geometry()
    window.move(screen.center().x() - 450, int(screen.height() * 0.8))
    window.show()
    print(int(window.winId()), flush=True)
    reader = Reader()
    reader.line.connect(label.setText)
    reader.ended.connect(app.quit)
    threading.Thread(target=reader.run, daemon=True).start()
    app.exec()


class Overlay:
    """Runs the window in its own process, as a hung test must not freeze it."""

    def __enter__(self) -> "Overlay":
        command = [sys.executable, __file__, "show"]
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
        )
        self.handle = int(self.process.stdout.readline())
        return self

    def say(self, text: str) -> None:
        self.process.stdin.write(text + "\n")
        self.process.stdin.flush()

    def __exit__(self, *_error: object) -> None:
        self.process.stdin.close()
        self.process.wait()


def probe(overlay: Overlay, focus_before: int) -> dict[str, bool]:
    """Ask Windows, not Qt, how the window behaves."""
    time.sleep(1)
    box = wintypes.RECT()
    user32.GetWindowRect(overlay.handle, ctypes.byref(box))
    screen = user32.GetDC(None)
    colour = ctypes.windll.gdi32.GetPixel(screen, box.left + 5, box.top + 5)
    user32.ReleaseDC(None, screen)
    middle = wintypes.POINT((box.left + box.right) // 2, (box.top + box.bottom) // 2)
    return {
        "visible on screen": (colour & 255, colour >> 8 & 255, colour >> 16 & 255) == MARK,
        "clicks pass through": user32.WindowFromPoint(middle) != overlay.handle,
        "focus not taken": user32.GetForegroundWindow() == focus_before,
    }


if __name__ == "__main__":
    if sys.argv[1:] == ["show"]:
        show()
    else:
        before = user32.GetForegroundWindow()
        with Overlay() as overlay:
            overlay.say("Trap click, left")
            for question, answer in probe(overlay, before).items():
                print(f"{question}: {'yes' if answer else 'NO'}")
