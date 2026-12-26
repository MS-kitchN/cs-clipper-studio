"""
cs2_folder.py - keeps the recording scripts OUT of the CS2 game folder.

CS2 normally only finds .cfg files in game/csgo/cfg. HLAE can give it a second place to look: the environment variable
USRLOCALCSGO (HLAE calls it the "moviemaking config parent folder"). The app points it at its own folder:

    <app data>/cs2_config/cfg/cs_clipper_run.cfg      the recording script
    <app data>/cs2_config/cfg/cs_clipper_cine.cfg     loads the camera path (cinematic shots)
    <app data>/cs2_config/cfg/cs2_video.txt ...       a fresh COPY of your CS2 settings for every recording

CS2 also reads and saves its own settings there while it records, so your real settings are only ever read, never changed.
Switch: Settings > "Keep recording scripts out of the CS2 folder" (config key own_cfg_folder).
"""
import shutil
import sys
from pathlib import Path

import paths

FOLDER = paths.DATA_DIR / "cs2_config"
SCRIPTS = ("cs_clipper_run.cfg", "cs_clipper_cine.cfg")          # the only files this app ever writes to a cfg folder
SETTINGS = ("cs2_*.txt", "cs2_*.vcfg")                           # video, sound, crosshair, viewmodel, keys


def game_cfg_dir(cs2_path) -> Path:
    return Path(cs2_path) / "game" / "csgo" / "cfg"


def cfg_dir(cs2_path, own: bool) -> Path:
    return FOLDER / "cfg" if own else game_cfg_dir(cs2_path)


def env_args(own: bool) -> list[str]:
    """HLAE options. HLAE remembers the last -addEnv, so a harmless one is sent when the folder is not used."""
    return ["-addEnv", f"USRLOCALCSGO={FOLDER}" if own else "CS_CLIPPER=1"]


def remove_scripts(cs2_path) -> list[str]:
    """Delete this app's two files from the game folder. Returns the names that could NOT be deleted."""
    stuck = []
    for name in SCRIPTS:
        try:
            (game_cfg_dir(cs2_path) / name).unlink(missing_ok=True)
        except OSError:
            stuck.append(name)
    return stuck


# ------------------------------------------------------------ your CS2 settings
def _steam_registry() -> tuple[str, int]:
    """(Steam folder, account id that is logged in) from the Windows registry; ("", 0) if unknown."""
    if sys.platform != "win32":
        return "", 0
    import winreg

    def read(key, name, default):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return default
    return (str(read(r"Software\Valve\Steam", "SteamPath", "")),
            int(read(r"Software\Valve\Steam\ActiveProcess", "ActiveUser", 0) or 0))


def find_settings(cs2_path) -> Path | None:
    """Steam/userdata/<account>/730/local/cfg of the logged-in account, else the one used most recently."""
    steam, account = _steam_registry()
    roots = [Path(steam)] if steam else []
    roots += list(Path(cs2_path).parents)[2:3]                   # <Steam>/steamapps/common/<game>
    for root in roots:
        mine = root / "userdata" / str(account) / "730" / "local" / "cfg"
        if account and (mine / "cs2_video.txt").is_file():
            return mine
    found = [f for root in roots for f in root.glob("userdata/*/730/local/cfg/cs2_video.txt")]
    return max(found, key=lambda f: f.stat().st_mtime).parent if found else None


def prepare(cs2_path, log=print) -> Path:
    """Make the folder and put a fresh copy of your CS2 settings in it. Returns the cfg folder."""
    dst = FOLDER / "cfg"
    dst.mkdir(parents=True, exist_ok=True)
    src = find_settings(cs2_path)
    if src is None:
        log("Warning: your CS2 video settings were not found, so CS2 may record with its default graphics. "
            "If the video looks different, turn off Settings > Keep recording scripts out of the CS2 folder.")
        return dst
    n = 0
    for pattern in SETTINGS:
        for f in src.glob(pattern):
            try:
                shutil.copyfile(f, dst / f.name)
                n += 1
            except OSError as e:
                log(f"Warning: could not copy your CS2 setting file {f.name} ({e}).")
    log(f"Copied {n} CS2 settings files (video, crosshair, viewmodel ...) for this recording. Your own are not changed.")
    return dst
