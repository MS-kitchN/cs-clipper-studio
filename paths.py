r"""
paths.py - where the app finds its own files and where it keeps yours.

RES_DIR  read-only files that ship with the app (the web/ folder: pages, icons, radars)
DATA_DIR files the app creates: config.json, queue, cache, recordings, map_images, browser profile

  - running from the source folder:  both are that folder
  - running as the installed .exe:   DATA_DIR is %LOCALAPPDATA%\cs-clipper-studio
  - set the CS_CLIPPER_DATA environment variable to choose DATA_DIR yourself
"""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
RES_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _data_dir() -> Path:
    env = os.environ.get("CS_CLIPPER_DATA")
    if env:
        return Path(env)
    if FROZEN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "cs-clipper-studio"
    return Path(__file__).resolve().parent


DATA_DIR = _data_dir()
DATA_DIR.mkdir(parents=True, exist_ok=True)
