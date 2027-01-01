"""Starts Skyrim and types into its console, so that the tests need nobody at the keyboard.

Throwaway. It sends ordinary key presses and never touches the game's memory or files. Every key
is sent only while Skyrim is the active window, so nothing can be typed into another program.

Usage: python game.py start | quit | forward | look FILE.png | key NAME | console "COMMAND" ...
"""

import ctypes
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

import numpy as np

GAME_DIR = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Skyrim Special Edition")
user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
user32.GetForegroundWindow.restype = user32.FindWindowW.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

# Scan codes are positions on a US keyboard, which is what the game listens to.
ROWS = {0x02: "1234567890-=", 0x10: "qwertyuiop[]", 0x1E: "asdfghjkl;'", 0x2C: "zxcvbnm,./"}
KEYS = {char: first + i for first, row in ROWS.items() for i, char in enumerate(row)}
KEYS |= {" ": 0x39, "enter": 0x1C, "escape": 0x01, "console": 0x29, "shift": 0x2A, "f10": 0x44}
KEYS |= {"down": 0xE050, "up": 0xE048}


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("padding", wintypes.DWORD),
        ("virtual_key", wintypes.WORD),
        ("scan_code", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_void_p),
        ("unused", ctypes.c_ubyte * 8),  # Windows expects the size of its largest input type
    ]


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("padding", wintypes.DWORD),
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_void_p),
    ]


def window() -> int | None:
    return user32.FindWindowW(None, "Skyrim Special Edition")


def process_id() -> int:
    owner = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window(), ctypes.byref(owner))
    return owner.value


class FocusLost(Exception):
    """Someone is using the PC, or another window came forward."""


def has_focus() -> bool:
    return bool(window()) and user32.GetForegroundWindow() == window()


def require_focus() -> None:
    if not has_focus():
        raise FocusLost("Skyrim is not the active window, so no key was sent")


def idle_seconds() -> float:
    """How long since anyone touched the keyboard or mouse."""
    last = (wintypes.DWORD * 2)(8, 0)
    user32.GetLastInputInfo(last)
    return (ctypes.windll.kernel32.GetTickCount() - last[1]) % 2**32 / 1000


def picture() -> np.ndarray:
    """The screen as grey levels, 1280 wide, but only while it shows the game."""
    from PySide6.QtGui import QImage

    image = screenshot().convertToFormat(QImage.Format.Format_Grayscale8)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1)
    return pixels[:, :1280].astype(float)


def screenshot() -> "QImage":  # noqa: F821
    from PySide6.QtWidgets import QApplication

    global app  # Qt allows one per program, and it must outlive the picture
    app = QApplication.instance() or QApplication([])
    require_focus()
    return app.primaryScreen().grabWindow(0).scaledToWidth(1280).toImage()


def has_line(row: int, left: int, right: int) -> bool:
    """Is there a thin bright line across the screen here? Menus have them, scenery does not."""
    grey = picture()[:, left:right]
    line = grey[row - 3 : row + 3].max(axis=0)
    beside = np.maximum(grey[row - 9 : row - 6].max(axis=0), grey[row + 6 : row + 9].max(axis=0))
    return float(np.mean(line > beside + 25)) > 0.5


def paused() -> bool:
    """Skyrim opens its menu when it loses focus. That stops all sound, and Enter would save."""
    return has_line(103, 260, 1020)  # 0.98 of the line found in the menu, at most 0.11 in play


def question() -> bool:
    """The game asks each new character about Survival Mode, and pauses until it is answered."""
    return has_line(505, 470, 810)


def answer_no() -> None:
    """The question ignores the keyboard. The pointer starts in the middle of the screen."""
    for dx, dy, flags in [(3, 18, 0x1)] * 10 + [(0, 0, 0x2), (0, 0, 0x4)]:
        require_focus()
        event = MouseInput(0, 0, dx, dy, 0, flags, 0, None)
        user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event))
        time.sleep(0.05)
    time.sleep(1.5)
    if question():
        raise SystemExit("The Survival Mode question is still open")


def console_open() -> bool:
    """Look, do not count key presses: loading a place closes the console without one."""
    grey = picture()
    rows = np.abs(np.diff(grey[448:690, 24:60], axis=1)).mean(axis=1)
    power = np.abs(np.fft.rfft((rows - rows.mean()) * np.hanning(len(rows)), 2048)) ** 2
    frequency = np.fft.rfftfreq(2048)
    text = power[np.abs(frequency - 1 / 7.7) < 0.006].sum()  # lines of text are 7.7 rows apart
    # At least 0.76 when open and at most 0.11 when closed, once start() has filled it with text.
    return text / (power[frequency > 1 / 40].sum() + 1e-9) > 0.4


def set_console(wanted: bool) -> None:
    if console_open() != wanted:
        press("console")
        time.sleep(0.8)
        if console_open() != wanted:
            raise SystemExit(f"The console did not {'open' if wanted else 'close'}")


def bring_forward(idle: float = 20, patience: float = 540) -> None:
    """Take the screen only once the person at the PC has stopped using it."""
    give_up = time.perf_counter() + patience
    while not has_focus():
        if not window():
            raise SystemExit("Skyrim is not running")
        if time.perf_counter() > give_up:
            raise SystemExit("The PC stayed in use, so the test did not start")
        if idle_seconds() >= idle:
            # Windows allows this only to a program that shares the active window's input.
            mine = ctypes.windll.kernel32.GetCurrentThreadId()
            active = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
            user32.AttachThreadInput(mine, active, True)
            user32.ShowWindow(window(), 9)  # restore, if minimised
            user32.SetForegroundWindow(window())
            user32.AttachThreadInput(mine, active, False)
        time.sleep(2)  # the pause menu takes a moment to open
    if paused():
        press("escape")
        time.sleep(1.5)
        if paused():
            raise SystemExit("The pause menu did not close")
    set_console(False)


def undisturbed(measure: Callable[[], object], tries: int = 5) -> object:
    """Skyrim pauses when it loses focus, so a measurement counts only if it never did."""
    for _ in range(tries):
        bring_forward()
        finished, lost = threading.Event(), threading.Event()

        def watch(finished: threading.Event = finished, lost: threading.Event = lost) -> None:
            while not finished.wait(0.05):
                if not has_focus():
                    lost.set()

        watcher = threading.Thread(target=watch)
        watcher.start()
        try:
            result = measure()
            if paused() or console_open() or question():
                lost.set()
        except FocusLost:
            lost.set()
        finally:
            finished.set()
            watcher.join()
        if not lost.is_set():
            return result
        print(
            "Skyrim lost focus or paused, so this measurement is discarded and repeated", flush=True
        )
    raise SystemExit(f"Disturbed {tries} times, so stopping")


def send(name: str, down: bool) -> None:
    code = KEYS[name]
    flags = 0x8 | (0 if down else 0x2) | (0x1 if code > 0xFF else 0)
    event = KeyboardInput(1, 0, 0, code & 0xFF, flags, 0, None)
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
        raise OSError("Windows refused the key press")


def press(name: str) -> None:
    require_focus()
    send(name, True)
    time.sleep(0.04)  # the game looks at the keyboard once per frame
    send(name, False)
    time.sleep(0.04)


def console(*commands: str) -> None:
    """Open the console, run the commands and close it again."""
    if paused():
        raise FocusLost("the pause menu is open")
    set_console(True)
    for command in commands:
        for char in command.lower():
            press(char)
        press("enter")
        time.sleep(0.3)
    set_console(False)


def travel(place: str, seconds: float = 20) -> None:
    """Load a place. The game closes the console itself."""
    set_console(True)
    for char in f"coc {place}":
        press(char)
    press("enter")
    time.sleep(seconds)
    bring_forward()


def start() -> None:
    """Start the game and wait for the main menu, where the console first works."""
    if window():
        raise SystemExit("Skyrim is already running")
    subprocess.Popen([GAME_DIR / "skse64_loader.exe"], cwd=GAME_DIR, env=os.environ)
    for _ in range(90):
        time.sleep(1)
        if has_focus():
            press("console")
            time.sleep(1)
            grey = picture() if has_focus() else np.ones((720, 1280))
            # An open console darkens the lower part: 0.5 of the upper part here, against 0.98.
            if grey[452:470, 200:1200].mean() < 0.65 * grey[430:444, 200:1200].mean():
                for char in "help get 1":  # a long list, which console_open() can recognise
                    press(char)
                press("enter")
                time.sleep(1)
                if not console_open():
                    raise SystemExit("The console cannot be recognised")
                set_console(False)
                print("At the main menu")
                return
    raise SystemExit("The main menu did not appear")


def leave() -> None:
    """Quit at once, without saving."""
    bring_forward()
    set_console(True)
    for char in "qqq":
        press(char)
    press("enter")
    for _ in range(20):
        time.sleep(1)
        if not window():
            return
    raise SystemExit("Skyrim is still running")


if __name__ == "__main__":
    action, arguments = sys.argv[1], sys.argv[2:]
    if action == "start":
        start()
    elif action == "quit":
        leave()
    elif action == "forward":
        bring_forward()
    elif action == "look":
        screenshot().save(arguments[0])
    elif action == "key":
        press(arguments[0])
    elif action == "console":
        console(*arguments)
