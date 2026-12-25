"""
No flashing console windows.

On Windows, every command-line program this app starts (ffmpeg, ffprobe, tasklist, taskkill, powershell ...)
gets its own console window unless it is started with CREATE_NO_WINDOW. With Windows Terminal as the default
terminal that shows up as blank terminal windows popping up and closing again (the app polls for CS2 every
few seconds, and ffmpeg runs when a recording is encoded).

Importing this module makes every subprocess.Popen in the program start without a console window.
It does nothing on other systems and never hides graphical programs (HLAE, CS2, the app window).
"""
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_CONSOLE = 0x00000010


def install() -> None:
    if sys.platform != "win32" or getattr(subprocess.Popen, "_cs_clipper_quiet", False):
        return
    original = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        if not flags & (DETACHED_PROCESS | CREATE_NEW_CONSOLE):
            kwargs["creationflags"] = flags | CREATE_NO_WINDOW
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    subprocess.Popen._cs_clipper_quiet = True


install()
