"""Console programs must start without a console window on Windows (no ghost terminals)."""
import importlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def run() -> list[str]:
    fails = []
    real_platform, real_init = sys.platform, subprocess.Popen.__init__
    had_flag = hasattr(subprocess.Popen, "_cs_clipper_quiet")      # already installed (the real app on Windows)
    if had_flag:
        del subprocess.Popen._cs_clipper_quiet
    seen = {}
    try:
        subprocess.Popen.__init__ = lambda self, *a, **k: seen.update(k)       # stand-in for the real constructor
        sys.platform = "win32"
        import quiet
        importlib.reload(quiet)
        subprocess.Popen(["x"])
        if not seen.get("creationflags", 0) & quiet.CREATE_NO_WINDOW:
            fails.append("plain Popen gets CREATE_NO_WINDOW")
        seen.clear()
        subprocess.Popen(["x"], creationflags=0x200)
        if seen.get("creationflags") != (0x200 | quiet.CREATE_NO_WINDOW):
            fails.append("existing creationflags are kept")
        seen.clear()
        subprocess.Popen(["x"], creationflags=quiet.CREATE_NEW_CONSOLE)
        if seen.get("creationflags") != quiet.CREATE_NEW_CONSOLE:
            fails.append("an explicit new console is respected")
    finally:
        sys.platform = real_platform
        subprocess.Popen.__init__ = real_init
        if hasattr(subprocess.Popen, "_cs_clipper_quiet"):
            del subprocess.Popen._cs_clipper_quiet
        if had_flag:
            subprocess.Popen._cs_clipper_quiet = True
    return fails


if __name__ == "__main__":
    f = run()
    print("QUIET TESTS " + ("FAILED: " + "; ".join(f) if f else "OK"))
    sys.exit(1 if f else 0)
