"""
taskbar_icon.py - gives the app window a sharp taskbar icon (Windows only; does nothing elsewhere).

The interface is a Chrome/Edge window, and the browser shrinks one picture for the taskbar, which looks blurry.
This asks Windows for our own window and hands it the icon in exactly the size the taskbar draws
(24 pixels at 100 % scaling, 36 at 150 %, 48 at 200 %). It only touches the window with this app's exact title.
"""
import sys
import threading
import time
from pathlib import Path

WM_GETICON, WM_SETICON, ICON_SMALL, ICON_BIG = 0x7F, 0x80, 0, 1
IMAGE_ICON, LR_LOADFROMFILE, SMTO_ABORTIFHUNG = 1, 0x10, 2


def sizes(dpi: int) -> dict:
    """{which icon: pixels}. "Big" is the one the taskbar uses, "small" the one in the title bar."""
    scale = (dpi or 96) / 96
    return {ICON_BIG: round(24 * scale), ICON_SMALL: round(16 * scale)}


def _user32():
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.LoadImageW.restype, u.LoadImageW.argtypes = w.HANDLE, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]
    u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    u.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, ctypes.POINTER(ctypes.c_size_t)]
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = u.GetDpiForWindow.argtypes = [w.HWND]
    return u


def find_windows(u, title: str) -> list:
    import ctypes
    from ctypes import wintypes as w
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        text = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(hwnd, text, 256)
        if text.value == title and u.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True
    u.EnumWindows(each, 0)
    return found


def send(u, hwnd, msg, which, value=0) -> int:
    import ctypes
    out = ctypes.c_size_t(0)
    u.SendMessageTimeoutW(hwnd, msg, which, value, SMTO_ABORTIFHUNG, 500, ctypes.byref(out))
    return out.value


def apply(u, title: str, ico: Path, loaded: dict) -> int:
    """Set the icon on our window(s) where it isn't set yet. Returns how many icons were changed."""
    n = 0
    for hwnd in find_windows(u, title):
        for which, px in sizes(u.GetDpiForWindow(hwnd)).items():
            if px not in loaded:
                loaded[px] = u.LoadImageW(None, str(ico), IMAGE_ICON, px, px, LR_LOADFROMFILE)
            icon = loaded[px]
            if icon and send(u, hwnd, WM_GETICON, which) != icon:       # the browser puts its own back after loading the page
                send(u, hwnd, WM_SETICON, which, icon)
                n += 1
    return n


def keep(title: str, ico: Path) -> None:
    """Start a small background loop that sets the icon and sets it again if the browser replaces it."""
    if sys.platform != "win32" or not Path(ico).is_file():
        return

    def loop():
        loaded, started = {}, time.time()
        try:
            u = _user32()
            while True:
                apply(u, title, ico, loaded)
                time.sleep(1 if time.time() - started < 30 else 5)
        except Exception as e:                            # noqa: BLE001 - an icon must never stop the app
            print(f"Taskbar icon: {e}")
    threading.Thread(target=loop, daemon=True).start()
