"""
recorder.py - turns a list of clips into video using CS2 + HLAE + FFmpeg.

Used by app.py (the app) and also usable from the command line:
    python recorder.py record selection.json [--dry-run]
    python recorder.py finalize recordings/<folder>

What happens when recording:
  1. A CS2 config file is generated. HLAE's tick scheduler (mirv_cmd) jumps to each clip,
     puts the camera on the player, optionally turns on the live-player HUD (mirv_pov),
     and starts/stops HLAE's frame-accurate recorder (mirv_streams).
  2. CS2 is started through HLAE in -insecure mode (never use it for matchmaking/FACEIT).
  3. FFmpeg adds the audio to each take, applies the visual effects (motion blur, color,
     edge blur, input overlay), joins the clips in your sequence order, adds transitions and music.

Two kinds of settings:
  config  = this PC (paths, advanced commands)       -> config.json
  style   = how a video looks (resolution, effects)  -> chosen per job in the app
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import quiet  # noqa: F401  (no flashing console windows on Windows)
import cinematic
import cs2_folder
import effects
import input_overlay
import moments
import skins
import talking
import weather

import paths

HERE = paths.DATA_DIR
CONFIG_PATH = HERE / "config.json"
STEAMID64_BASE = 76561197960265728  # steamid64 - this = 32-bit account id
CFG_NAME = "cs_clipper_run"
SCRIPT_LOADED = "[cs-clipper] script loaded"      # printed into console.log by the first line of the script
CLOCK_MARK = "[cs-clipper] camera clock"           # printed after each cinematic shot, read by check_camera_clock()
CINE_CFG = "cs_clipper_cine"       # small cfg that loads the camera path (cinematic.py)
MIN_HLAE = (2, 194, 0)              # first HLAE with mirv_pov for CS2

OLD_POV_DEFAULTS = ("mirv_pov 0; mirv_pov 1", "mirv_pov 0; mirv_pov {slot}")

# ------------------------------------------------------------------ settings

DEFAULT_CONFIG = {
    # --- this PC (Settings screen in the app) ---
    "hlae_path": r"C:\Program Files (x86)\HLAE\HLAE.exe",
    "cs2_path": r"C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive",
    "output_dir": str(HERE / "recordings"),
    "ffmpeg_path": "",           # empty = HLAE's bundled FFmpeg, or the one on PATH
    "auto_launch": True,         # False = only print the values for HLAE's Custom Loader window
    "check_updates": True,       # look for a newer version on GitHub when the app starts (updater.py)
    "own_cfg_folder": True,      # True = the recording scripts stay in the app's folder (cs2_folder.py), not in game/csgo/cfg
    "cine_sync": False,          # True = line the camera path up with the game clock at every shot (switched on by check_camera_clock)
    "extra_launch_args": "",
    "my_name": "",               # your in-game name: selected automatically when a demo opens
    "steam_avatars": True,       # look up players' Steam profile pictures (steamcommunity.com)

    # --- camera + live HUD commands ---
    # Number of the player's slot is read from the demo for every clip.
    "spec_command": "spec_mode 2; spec_player {slot}",
    "spec_slot_offset": 1,       # spec_player number = demo user id + this
    # Switches the player's own HUD on (HLAE mirv_pov). HLAE says: "Forces POV to the given player. Must be set
    # before loading a demo." so this runs BEFORE playdemo. Accepted by HLAE: userid (0..63) or x<SteamID64>.
    # Placeholders: {slot} {userid} {accountid} {steamid64} {name}
    "pov_command": "mirv_pov x{steamid64}",

    # --- optional tools ---
    "skin_dll_path": "",         # optional DLL chosen by the user, loaded into CS2 with mirv_loadlibrary
    "reshade_preset_path": "",   # ReShade preset (.ini), used when "ReShade" is switched on in a job
}

ENCODERS = {
    "x264":       ("CPU - x264 (works everywhere, slowest)", "-c:v libx264 -preset fast -crf {q} -pix_fmt yuv420p"),
    "nvenc":      ("NVIDIA - NVENC H.264 (fast)", "-c:v h264_nvenc -preset p5 -cq {q} -pix_fmt yuv420p"),
    "nvenc_hevc": ("NVIDIA - NVENC HEVC (smaller files)", "-c:v hevc_nvenc -preset p5 -cq {q} -pix_fmt yuv420p"),
    "amf":        ("AMD - AMF H.264", "-c:v h264_amf -quality quality -rc cqp -qp_i {q} -qp_p {q} -pix_fmt yuv420p"),
    "qsv":        ("Intel - QuickSync H.264", "-c:v h264_qsv -global_quality {q} -pix_fmt nv12"),
}
# fast, near-lossless encodes for the in-between file when effects are applied afterwards
INTERMEDIATE = {
    "x264": "-c:v libx264 -preset ultrafast -crf 10 -pix_fmt yuv420p",
    "nvenc": "-c:v h264_nvenc -preset p1 -cq 12 -pix_fmt yuv420p",
    "nvenc_hevc": "-c:v hevc_nvenc -preset p1 -cq 12 -pix_fmt yuv420p",
    "amf": "-c:v h264_amf -quality speed -rc cqp -qp_i 12 -qp_p 12 -pix_fmt yuv420p",
    "qsv": "-c:v h264_qsv -global_quality 12 -pix_fmt nv12",
}

DEFAULT_STYLE = {
    "width": 1920, "height": 1080, "fps": 60,
    "encoder": "x264", "quality": 18,
    "close_cs2": True,          # quit CS2 after the last clip
    "concat": True,             # also join all clips into highlight.mp4
    # "live" = the watched player's own HUD (HLAE mirv_pov), "spectator" = CS2's spectator HUD,
    # "killfeed" = crosshair + kill feed only, "none" = no HUD
    "hud_style": "live",
    "trueview": False,
    "stretch43": False,         # CS2 renders 4:3 (same height), FFmpeg stretches it to width x height
    "hide_demo_ui": True, "hide_build_info": True, "hide_spec_clutter": True,
    "record_audio": True, "preroll_seconds": 2.0,
    "transition": "cut", "transition_seconds": 0.5,
    "music_path": "", "music_volume": 0.25,
    "motion_blur": 0,           # 0 = off, else the recording frame rate to blend down from (300 / 600 / 900)
    "dof": effects.default_dof(),
    "grade": effects.default_grade(),
    "camera": effects.default_camera(),
    "inputs": input_overlay.default_options(),
    "weather": weather.default_options(),      # screen-space snow / rain / fog / lightning (weather.py)
    "reshade": {"on": False},
    # cinematic camera shots (cinematic.py): the shot for each clip is stored on the clip itself (clip["cine"])
    "talking": talking.default_options(),      # "who is talking" list (talking.py)
    "cinematic": {"hide_hud": True, "distance": 1.0, "view_command": "spec_mode 3", "blur": "video", "camera": "auto", "timing": 0},
    # skin picker (skins.py): loadouts written into DemoTools2.cfg before CS2 starts.
    # players = {steamid: {"name", "loadout"}}, everyone = loadout for players without their own, presets = {name: loadout}
    "skin": {"on": False, "any_model": True, "players": {}, "everyone": None, "presets": {}},
    # sky via HLAE's mirv_sky (CS2): material = path of a sky .vmat_c, color = RGBA override,
    # clouds = "default" | "on" | "off", cloud_color = RGB override (hex strings like "#aabbcc" or "")
    # "on" = custom sky material + clouds on/off, "tint" = the colour overrides
    "sky": {"on": False, "tint": False, "material": "", "color": "#7aa7ff", "clouds": "default", "cloud_color": "#ffffff"},
    # in-game elements (HLAE mirv_colors / mirv_deathmsg / mirv_noflash); every group is off until ticked
    "elements": {
        "killfeed": {"on": False, "t": "#e8a33d", "ct": "#5d9cec",
                     "mode": "team", "mine": "#5ad17a", "enemy": "#e5483b",   # mode: team | highlight | solo | relative, see killfeed_for_clip()
                     "look_on": False, "border": "#ffd23f", "background": "#000000", "background_alpha": 60,
                     "local_background": "#000000", "local_alpha": 75},
        "smoke": {"on": False, "t": "#e8a33d", "ct": "#5d9cec"},
        "trails": {"on": False, "t": "#e8a33d", "ct": "#5d9cec", "width": 0},
        "teamid": {"on": False, "t": "#e8a33d", "ct": "#5d9cec"},
        "flash": {"on": False, "strength": 100},          # % of the flashbang effect that is removed
    },
    # X-ray = CS2's own spectator outline (spec_show_xray). mode: "off" | "outline"
    "xray": {"mode": "off", "color_on": False, "t": "#ff5a4f", "ct": "#4fa8ff", "hide_smoke": False,
             "hud": "killfeed",      # HUD during X-ray when the video uses the live-player HUD (that HUD and X-ray exclude each other, see moments.py)
             "method": "take"},      # "take" = record those parts in a second session, "live" = try to force the outline under the live HUD
    "voices": False,                 # hear players in demos that contain voice data
    "voices_mode": "all",            # whose voices: all | team (the watched player's team) | enemy | player (only the watched player)
    "extra_cmds": "",
}


# Sky materials shipped with CS2 (names from the Valve Developer Community "Counter-Strike 2 Sky List").
# Only cs_italy_s2_skybox_2 has its path confirmed in HLAE's own mirv_sky documentation; the others follow the same
# folder pattern and are marked unverified in the UI. If one does nothing, use a custom path (see README).
SKY_PRESETS = [
    {"name": "Italy (cs_italy)", "material": "materials/skybox/cs_italy_s2_skybox_2.vmat_c", "verified": True},
    {"name": "Inferno", "material": "materials/skybox/s2_de_inferno_sky01.vmat_c", "verified": False},
    {"name": "Mirage", "material": "materials/skybox/sky_de_mirage.vmat_c", "verified": False},
    {"name": "Anubis", "material": "materials/skybox/sky_de_annubis.vmat_c", "verified": False},
    {"name": "Vertigo", "material": "materials/skybox/sky_de_vertigo.vmat_c", "verified": False},
    {"name": "Nuke", "material": "materials/skybox/sky_de_nuke.vmat_c", "verified": False},
    {"name": "Office", "material": "materials/skybox/sky_cs_office.vmat_c", "verified": False},
    {"name": "Ancient", "material": "materials/skybox/sky_hr_aztec_02_lighting.vmat_c", "verified": False},
    {"name": "Dust2", "material": "materials/skybox/sky_de_dust2.vmat_c", "verified": False},
    {"name": "Overpass", "material": "materials/skybox/sky_de_overpass_01.vmat_c", "verified": False},
]
_SKY_PATH = re.compile(r"^(?!/)(?!.*\.\.)[A-Za-z0-9_./-]+\.vmat_c$")
_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _rgb(hexstr: str):
    m = _HEX.match(str(hexstr or "").strip())
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else None


def sky_commands(style: dict) -> list[str]:
    """HLAE mirv_sky commands for the style (empty if the sky is left alone). Must run after the map has loaded."""
    sk = (style or {}).get("sky") or {}
    cmds = []
    if sk.get("on"):
        mat = str(sk.get("material", "")).strip()
        if mat and _SKY_PATH.match(mat):
            cmds.append(f"mirv_sky material {mat}")
        if sk.get("clouds") in ("on", "off"):
            cmds.append(f"mirv_sky clouds draw {1 if sk['clouds'] == 'on' else 0}")
    if sk.get("tint"):
        col = _rgb(sk.get("color"))
        if col:
            cmds.append(f"mirv_sky color {col[0]} {col[1]} {col[2]} 255")
        cc = _rgb(sk.get("cloud_color"))
        if cc:
            cmds.append(f"mirv_sky clouds color {cc[0]} {cc[1]} {cc[2]}")
    return cmds


KILLFEED_FILL = 110          # 0-255, how solid the coloured box of the watched player's kills is ("highlight")


def _col(hexstr, alpha=255, rgb_only=False):
    c = _rgb(hexstr)
    if not c:
        return None
    return f"{c[0]} {c[1]} {c[2]}" + ("" if rgb_only else f" {int(max(0, min(255, alpha)))}")


def element_commands(style: dict) -> list[str]:
    """
    Console commands for the in-game elements (colours of the killfeed, smoke, grenade trails, team-id marks, X-ray
    outline, flash strength). All are HLAE commands documented on the advancedfx wiki (mirv_colors, mirv_deathmsg,
    mirv_glow, mirv_noflash) except spec_show_xray, which is CS2's own spectator command. Empty = nothing changed.
    """
    el = (style or {}).get("elements") or {}
    out: list[str] = []

    kf = el.get("killfeed") or {}
    if kf.get("on") and kf.get("mode", "team") == "team":          # the other modes are sent per clip, see killfeed_for_clip()
        for side in ("t", "ct"):
            c = _col(kf.get(side))
            if c:
                out.append(f"mirv_deathmsg colors {side} {c}")
    if kf.get("look_on"):
        for key, name, alpha in (("border", "border", 255),
                                 ("background", "background", round(float(kf.get("background_alpha", 60)) * 2.55)),
                                 ("local_background", "backgroundLocal", round(float(kf.get("local_alpha", 75)) * 2.55))):
            c = _col(kf.get(key), alpha)
            if c:
                out.append(f"mirv_deathmsg colors {name} {c}")

    sm = el.get("smoke") or {}
    if sm.get("on"):
        for side in ("t", "ct"):
            c = _col(sm.get(side), rgb_only=True)       # smokes accept RGB only
            if c:
                out.append(f"mirv_colors smokes {side} {c}")

    tr = el.get("trails") or {}
    if tr.get("on"):
        for side in ("t", "ct"):
            c = _col(tr.get(side))
            if c:
                out.append(f"mirv_colors trails {side} {c}")
        w = float(tr.get("width") or 0)
        if w > 0:
            out.append(f"mirv_colors trails width {w:g}")

    ti = el.get("teamid") or {}
    if ti.get("on"):
        for side in ("t", "ct"):
            c = _col(ti.get(side))
            if c:
                out.append(f"mirv_colors teamid {side} {c}")

    fl = el.get("flash") or {}
    if fl.get("on"):
        out.append(f"mirv_noflash {max(0.0, min(1.0, float(fl.get('strength', 100)) / 100.0)):g}")
    return out


def xray_commands(style: dict, show: str | None = None) -> list[str]:
    """X-ray outline and its colours. These are re-sent for every clip because glow colours refresh when the spectated player changes.
    show: "all" = on, "parts" = only prepared, because the clip's X-ray effects switch it on and off, None = what the X-Ray setting says."""
    xr = (style or {}).get("xray") or {}
    if show is None:
        show = "all" if xr.get("mode") == "outline" else ""
    if not show:
        return []
    out = [f"spec_show_xray {1 if show == 'all' else 0}"]
    if xr.get("color_on"):
        for side in ("t", "ct"):
            c = _col(xr.get(side))
            if c:
                out.append(f"mirv_colors glow {side} {c}")
    if xr.get("hide_smoke"):
        out += ["mirv_glow projectiles smokes T 0", "mirv_glow projectiles smokes CT 0"]
    return out


def killfeed_for_clip(style: dict, team, steamid=None) -> list[str]:
    """
    Killfeed commands that depend on the watched player, sent again for every clip. HLAE has ONE name colour per side
    (mirv_deathmsg colors t|ct recolours every line on screen), so a single player can't get his own name colour. Modes:
      highlight  only his kills get a coloured box: his lines are marked as the "local player's", which have their own
                 border and background. Names keep the normal team colours.
      solo       his kills in the two colours, all other kills hidden, so the colours are on his lines only.
      relative   his whole team in one colour, the enemy team in the other (all kills).
    team 2 = T, 3 = CT. Unknown team / player = nothing.
    """
    kf = {**DEFAULT_STYLE["elements"]["killfeed"], **(((style or {}).get("elements") or {}).get("killfeed") or {})}
    mode = kf.get("mode")
    if not kf.get("on") or mode not in ("highlight", "solo", "relative"):
        return []
    mine, enemy = _col(kf.get("mine")), _col(kf.get("enemy"))
    sid = str(steamid or "")
    out = []
    if mode in ("highlight", "solo"):
        if not sid.isdigit():
            return []
        out.append("mirv_deathmsg filter clear")                 # the rules of the clip before
    if mode == "highlight":
        if not mine:
            return []
        return out + [f"mirv_deathmsg filter add attackerMatch=x{sid} attackerIsLocal=1 lastRule=1",
                      f"mirv_deathmsg filter add attackerMatch=!x{sid} attackerIsLocal=0 lastRule=1",
                      f"mirv_deathmsg colors border {mine}",
                      f"mirv_deathmsg colors backgroundLocal {_col(kf.get('mine'), KILLFEED_FILL)}"]
    if mode == "solo":
        out.append(f"mirv_deathmsg filter add attackerMatch=!x{sid} block=1 lastRule=1")
    if team in (2, 3) and mine and enemy:
        t_col, ct_col = (mine, enemy) if team == 2 else (enemy, mine)
        out += [f"mirv_deathmsg colors t {t_col}", f"mirv_deathmsg colors ct {ct_col}"]
    return out


def full_style(style: dict | None) -> dict:
    """DEFAULT_STYLE + the user's values (nested groups are merged too)."""
    out = json.loads(json.dumps(DEFAULT_STYLE))
    for k, v in (style or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def video_args(style: dict) -> str:
    return ENCODERS.get(style["encoder"], ENCODERS["x264"])[1].format(q=int(style["quality"]))


def make_run(cfg: dict, style: dict | None) -> dict:
    """Flat settings for one job: this PC's config + the style (what build_cfg / finalize read)."""
    st = full_style(style)
    run = dict(cfg)
    run.update({
        "style": st,
        "width": effects.output_size(st)[0], "height": effects.output_size(st)[1], "fps": int(st["fps"]),   # the finished video
        "render_width": effects.render_size(st)[0],           # what CS2 draws at (4:3 when stretching)
        "video_args": video_args(st),
        "hud_style": st["hud_style"],
        "hide_demo_ui": st["hide_demo_ui"], "hide_build_info": st["hide_build_info"],
        "hide_spec_clutter": st["hide_spec_clutter"],
        "record_audio": st["record_audio"], "preroll_seconds": float(st["preroll_seconds"]),
        "transition": st["transition"], "transition_seconds": float(st["transition_seconds"]),
        "music_path": st["music_path"], "music_volume": float(st["music_volume"]),
        "quit_when_done": st["close_cs2"], "concat": st.get("concat", True),
    })
    n = effects.blur_factor(st, run["fps"])
    run["record_fps"] = run["fps"] * n
    run["post"] = effects.needs_post(st)
    run["record_args"] = INTERMEDIATE.get(st["encoder"], INTERMEDIATE["x264"]) if run["post"] else run["video_args"]
    return run


def estimate_bytes(run: dict, seconds: float) -> int:
    """Rough disk use of a job (recorded takes + final files)."""
    px = run["width"] * run["height"]
    q = 2 ** ((18 - int(run["style"]["quality"])) / 6)
    final = seconds * px * run["fps"] * 0.085 * q / 8
    if run["post"]:
        return int(final * 2 + seconds * px * run["record_fps"] * 0.03 / 8)
    return int(final * 2)


# ------------------------------------------------------------------ config

def load_config(create=True) -> dict:
    if not CONFIG_PATH.exists():
        if create:
            CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, indent=2))
        return dict(DEFAULT_CONFIG)
    cfg = dict(DEFAULT_CONFIG)
    user = json.loads(CONFIG_PATH.read_text())
    cfg.update({k: v for k, v in user.items() if k in DEFAULT_CONFIG})
    # migrate older versions of this tool
    if cfg.get("spec_command") in (
        "spec_player_by_accountid {accountid}",
        "spec_mode 2; spec_player_by_accountid {accountid}; spec_player_by_name {name}",
    ):
        cfg["spec_command"] = DEFAULT_CONFIG["spec_command"]
    if cfg.get("pov_command") in OLD_POV_DEFAULTS:
        cfg["pov_command"] = DEFAULT_CONFIG["pov_command"]
    if user.get("hlae_path") is not None:
        cfg["hlae_path"] = _fix_hlae_path(cfg["hlae_path"])
    return cfg


def _fix_hlae_path(p: str) -> str:
    """Accept the HLAE folder as well as HLAE.exe."""
    hp = Path(p)
    if hp.is_dir() and (hp / "HLAE.exe").is_file():
        return str(hp / "HLAE.exe")
    return p


def save_config(cfg: dict) -> None:
    keep = {k: cfg[k] for k in DEFAULT_CONFIG if k in cfg}
    CONFIG_PATH.write_text(json.dumps(keep, indent=2))


def ffmpeg_candidates(cfg: dict) -> list[Path]:
    """Places an FFmpeg usually is, in the order they are tried (only the first existing one is used)."""
    hlae = Path(cfg.get("hlae_path") or ".").parent
    env = lambda k: Path(os.environ[k]) if os.environ.get(k) else None
    out = [hlae / "ffmpeg" / "bin" / "ffmpeg.exe", hlae / "ffmpeg" / "ffmpeg.exe", hlae / "ffmpeg.exe",
           HERE / "ffmpeg.exe", HERE / "ffmpeg" / "bin" / "ffmpeg.exe",
           Path("C:/ffmpeg/bin/ffmpeg.exe"), Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe"),
           Path("C:/ProgramData/chocolatey/bin/ffmpeg.exe")]
    for var, rel in (("LOCALAPPDATA", "Microsoft/WinGet/Links/ffmpeg.exe"), ("USERPROFILE", "scoop/shims/ffmpeg.exe"),
                     ("USERPROFILE", "ffmpeg/bin/ffmpeg.exe"), ("APPDATA", "FFmpeg/bin/ffmpeg.exe")):
        if env(var):
            out.append(env(var) / rel)
    winget = env("LOCALAPPDATA")                  # winget unpacks Gyan.FFmpeg into a package folder
    if winget and (winget / "Microsoft/WinGet/Packages").is_dir():
        out += sorted((winget / "Microsoft/WinGet/Packages").glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"))
    return out


def find_ffmpeg(cfg: dict) -> str:
    """The path typed in Settings, else HLAE's own copy, else one on PATH, else the usual install folders."""
    if cfg.get("ffmpeg_path"):
        return cfg["ffmpeg_path"]
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    for c in ffmpeg_candidates(cfg):
        if c.is_file():
            return str(c)
    return "ffmpeg"


def ffmpeg_ok(cfg: dict) -> bool:
    ff = find_ffmpeg(cfg)
    return bool(shutil.which(ff) or Path(ff).is_file())


FFMPEG_HELP = ("FFmpeg was not found, so the finished video cannot be made (and the colour preview cannot be drawn). "
               "Install it with 'winget install Gyan.FFmpeg' in a Command Prompt, then restart the app. "
               "Or download a build from https://www.gyan.dev/ffmpeg/builds/ (ffmpeg-release-essentials.zip), unzip it, and in "
               "Settings put the path of ffmpeg.exe (the one in the bin folder) into the FFmpeg field.")


def file_version(path: str):
    """(major, minor, patch) of an .exe/.dll on Windows, or None."""
    if sys.platform != "win32" or not Path(path).is_file():
        return None
    try:
        import ctypes
        from ctypes import wintypes
        ver = ctypes.windll.version
        size = ver.GetFileVersionInfoSizeW(path, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        ver.GetFileVersionInfoW(path, 0, size, buf)
        ptr, ln = ctypes.c_void_p(), wintypes.UINT()
        if not ver.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(ln)):
            return None
        vals = (wintypes.DWORD * 13).from_address(ptr.value)
        ms, ls = vals[4], vals[5]
        return (ms >> 16, ms & 0xFFFF, ls >> 16)
    except Exception:
        return None


def check_setup(cfg: dict) -> dict:
    """What the app shows in Settings: are the paths right, is HLAE new enough."""
    hlae = Path(_fix_hlae_path(cfg["hlae_path"]))
    cs2 = Path(cfg["cs2_path"]) / "game" / "bin" / "win64" / "cs2.exe"
    ver = file_version(str(hlae))
    ff_ok = ffmpeg_ok(cfg)
    res = {
        "hlae": hlae.is_file(), "cs2": cs2.is_file(), "ffmpeg": ff_ok,
        "hlae_version": ".".join(map(str, ver)) if ver else None,
        "hlae_old": bool(ver and ver < MIN_HLAE),
        "hook": (hlae.parent / "x64" / "AfxHookSource2.dll").is_file(),
        "skin_dll": bool(cfg.get("skin_dll_path")) and Path(cfg["skin_dll_path"]).is_file(),
        "reshade_ini": (Path(cfg["cs2_path"]) / "game" / "bin" / "win64" / "ReShade.ini").is_file(),
    }
    return res


# ------------------------------------------------------------ cfg building

def fade_pad_seconds(run_cfg: dict) -> float:
    """Extra footage added to both ends of every clip when clips are joined with crossfades."""
    if run_cfg.get("transition") == "fade" and run_cfg.get("concat", True):
        return max(0.0, float(run_cfg.get("transition_seconds", 0.0)))
    return 0.0


def prepare_clips(clips: list[dict], tickrate: int, preroll_s: float, fade_pad_s: float = 0.0):
    """
    Return (clips in recording order, warnings).
    Recording order = ascending demo ticks (the game can only skip forward cheaply).
    Each clip gets a pre-roll; clips that overlap an earlier one get trimmed.

    fade_pad_s: a crossfade blends the last/first `transition_seconds` of two neighbouring clips,
    which would half-hide a kill sitting at the edge of a clip. Recording that much extra at both
    ends keeps everything you chose clear of the blend.
    """
    preroll = int(preroll_s * tickrate)
    pad = int(round(fade_pad_s * tickrate))
    warnings = []
    out: list[dict] = []
    ordered = []
    for c in clips:
        c = dict(c)
        if pad:
            c["start_tick"] = max(1, int(c["start_tick"]) - pad)
            c["end_tick"] = int(c["end_tick"]) + pad
        ordered.append(c)
    for c in sorted(ordered, key=lambda c: c["start_tick"]):
        if out:
            prev_end = out[-1]["end_tick"]
            if c["start_tick"] - preroll < prev_end + 6:
                c["start_tick"] = max(c["start_tick"], prev_end + 6 + preroll)
        if c["start_tick"] >= c["end_tick"] - 32:
            warnings.append(f"Clip '{c.get('label', '')}' (round {c.get('round', '?')}) overlaps an earlier clip and was skipped.")
            continue
        out.append(c)
    return out, warnings


def lookup_user_ids(demo: str, clips: list[dict]) -> None:
    """Add 'user_id' (the player's slot in this demo) to every clip, read at the clip's start tick.
    Also adds 'slots_mine' / 'slots_enemy': the slots of the player's teammates and of the other team
    at that tick (used to pick whose voices to play)."""
    from demoparser2 import DemoParser  # imported here so --help works without it

    ticks = sorted({int(c["start_tick"]) for c in clips})
    df = DemoParser(demo).parse_ticks(["steamid", "user_id", "team_num"], ticks=ticks)
    df["steamid"] = df["steamid"].astype(str)
    lookup, at_tick = {}, {}
    for sid, t, u, tm in zip(df["steamid"], df["tick"], df["user_id"], df["team_num"]):
        lookup[(str(sid), int(t))] = (int(u), int(tm))
        at_tick.setdefault(int(t), []).append((int(u), int(tm), str(sid)))
    for c in clips:
        hit = lookup.get((str(c["steamid"]), int(c["start_tick"])))
        c["user_id"] = hit[0] if hit else None
        if hit and hit[1] in (2, 3):
            others = [(u, tm, s) for u, tm, s in at_tick[int(c["start_tick"])] if tm in (2, 3)]
            c["slots_mine"] = sorted(u for u, tm, _s in others if tm == hit[1])
            c["slots_enemy"] = sorted(u for u, tm, _s in others if tm != hit[1])
            c["steam_mine"] = sorted(s for _u, tm, s in others if tm == hit[1])          # same players by Steam id (the talking list)
            c["steam_enemy"] = sorted(s for _u, tm, s in others if tm != hit[1])
            c["teams"] = {s: tm for _u, tm, s in others}


def _bits(slots, low: bool) -> int:
    v = sum(1 << (s if low else s - 32) for s in slots if (s < 32) == low)
    return v - (1 << 32) if v >= (1 << 31) else v           # the console takes it as a signed 32-bit number


def voice_masks(clips: list[dict], mode: str) -> tuple[int, int, str | None]:
    """(tv_listen_voice_indices, tv_listen_voice_indices_h, warning) for one CS2 session.
    The two numbers are one 64-bit field with one bit per player slot (slots 0-31 and 32-63). -1 = everybody.
    'team' / 'enemy' are relative to the player each clip follows. A session can only have one setting, so if its
    clips follow players from both teams the choice is ambiguous and everybody is played instead."""
    if mode not in ("team", "enemy", "player"):
        return -1, -1, None
    if any(c.get("user_id") is None for c in clips):
        return -1, -1, "Could not read the player slots from the demo, so everyone's voice is played."
    if mode == "player":
        slots = {c["user_id"] for c in clips}
    else:
        key, other = ("slots_mine", "slots_enemy") if mode == "team" else ("slots_enemy", "slots_mine")
        if any(key not in c for c in clips):
            return -1, -1, "Could not read the teams from the demo, so everyone's voice is played."
        chosen = [set(c[key]) for c in clips]
        opposite = [set(c[other]) for c in clips]
        if any(a & b for a in chosen for b in opposite):
            return -1, -1, ("This session follows players from both teams, so 'my team' / 'enemy team' voices are ambiguous: "
                            "everyone's voice is played. Make one video per team to hear one side.")
        slots = set().union(*chosen)
    return _bits(slots, True), _bits(slots, False), None


def _fill(template: str, clip: dict, cfg: dict) -> str:
    """Fill {slot} etc. in a ;-separated command template for one clip."""
    uid = clip.get("user_id")
    account = int(clip["steamid"]) - STEAMID64_BASE
    vals = dict(
        slot=(uid + int(cfg["spec_slot_offset"])) if uid is not None else 0,
        userid=uid if uid is not None else 0,
        accountid=account, steamid64=clip["steamid"], name=clip.get("player", ""),
    )
    return "; ".join(p.strip().format(**vals) for p in template.split(";") if p.strip())


def apply_fx_fps(run_cfg: dict, clips: list[dict], tickrate: int) -> None:
    """Slow motion needs more recorded frames; slow motion, looks and X-ray parts need the encode step."""
    fps = int(run_cfg["fps"])
    for c in clips:
        rec, need = int(c.get("rec_fps") or run_cfg["record_fps"]), moments.frames_needed(c, fps, tickrate)
        c.pop("no_blur", None)
        if need > fps:
            c["no_blur"] = rec <= fps                               # the extra frames are for slow motion, not for motion blur
            c["rec_fps"] = -(-rec // need) * need                   # a multiple of both, so no frame is ever half used
    if not run_cfg["post"] and any(moments.has_look(c) or c.get("inserts") for c in clips):
        run_cfg["post"] = True
        run_cfg["record_args"] = INTERMEDIATE.get(run_cfg["style"]["encoder"], INTERMEDIATE["x264"])


def apply_shot_blur(run_cfg: dict, clips: list[dict]) -> None:
    """Cinematic shots can have their own motion blur (Cinematic tab). A clip with a shot is then recorded at its own
    frame rate (clip["rec_fps"]) and blended down to the video's frame rate when it is encoded."""
    st = run_cfg["style"]
    blur = cinematic.settings(st)["blur"]
    for c in clips:
        c.pop("rec_fps", None)
    if blur < 0:
        return
    fps = int(run_cfg["fps"])
    rf = fps * effects.blur_factor({"motion_blur": blur}, fps)
    for c in clips:
        if c.get("cine_window"):
            c["rec_fps"] = rf
    if any(c.get("rec_fps", run_cfg["record_fps"]) > fps for c in clips) and not run_cfg["post"]:
        run_cfg["post"] = True                      # the blending happens in the encode step
        run_cfg["record_args"] = INTERMEDIATE.get(st["encoder"], INTERMEDIATE["x264"])


def cine_xml_path(out_dir: Path, pass_no: int) -> Path:
    return out_dir / f"cinematic_p{pass_no}.xml"


def cine_cfg_text(xml_path: Path) -> str:
    """cs_clipper_cine.cfg: (re)load the camera path of this CS2 session and keep it switched off until a shot starts."""
    p = str(xml_path).replace("\\", "/")
    return f'// Generated by cs-clipper - safe to delete.\nmirv_campath clear\nmirv_campath load "{p}"\nmirv_campath enabled 0\n'


def head_js_path(out_dir: Path, pass_no: int) -> Path:
    return out_dir / f"head_camera_p{pass_no}.js"


def head_js_text(clips: list[dict]) -> str:
    """head_camera.js with this session's shots filled in, "" if no clip has a cinematic shot. Numbers the shots (clip["cine_rig_no"]).
    Without a head shot the script is still loaded, because it prints the marks check_camera_clock() looks for."""
    rigs = []
    for c in clips:
        c.pop("cine_rig_no", None)
        if c.get("cine_window") and c.get("cine_rig"):
            c["cine_rig_no"] = len(rigs)
            rigs.append(c["cine_rig"])
    if not head_js_needed(clips):
        return ""
    # ASCII only, so a player name can't break the file whatever encoding HLAE reads it with
    return (paths.RES_DIR / "head_camera.js").read_text(encoding="utf-8").replace("/*SHOTS*/[]", json.dumps(rigs), 1)


def head_js_needed(clips: list[dict]) -> bool:
    return any(c.get("cine_window") or moments.needs_script(c) or c.get("force_glow") for c in clips)


def build_cfg(sel: dict, cfg: dict, clips: list[dict], out_dir: Path, pass_no: int = 1) -> str:
    tickrate = sel.get("tickrate", 64)
    preroll = int(cfg["preroll_seconds"] * tickrate)
    style = cfg.get("style") or full_style({})
    live = cfg["hud_style"] == "live"
    lead = 64 if live else 40  # ticks after the jump before recording may start

    def spec_for(clip: dict) -> str:
        if clip.get("user_id") is None:  # slot unknown: fall back to the account id command
            return f"spec_mode 2; spec_player_by_accountid {int(clip['steamid']) - STEAMID64_BASE}"
        return _fill(cfg["spec_command"], clip, cfg)

    def pov_for(clip: dict) -> str:
        tmpl = clip.get("pov_command", cfg["pov_command"] if live else "")
        if not str(tmpl).strip():
            return ""
        return _fill(tmpl, clip, cfg)

    rec_dir = out_dir if pass_no == 1 else out_dir / f"p{pass_no}"
    L = []
    add = L.append
    add("// Generated by cs-clipper - safe to delete.")
    add(f"echo {SCRIPT_LOADED}")                          # script_not_found() looks for this in console.log
    add(f"// {len(clips)} clip(s), HUD style: {cfg['hud_style']}, {cfg['width']}x{cfg['height']} @ {cfg['fps']} fps"
        + (f", CS2 renders {cfg['render_width']}x{cfg['height']} (4:3) and it is stretched to {cfg['width']}x{cfg['height']}"
           if cfg.get('render_width', cfg['width']) != cfg['width'] or cfg.get('style', {}).get('stretch43') else "")
        + (f", recorded at {cfg['record_fps']} fps for motion blur" if cfg['record_fps'] != cfg['fps'] else ""))
    add("")
    skin = style.get("skin", {}).get("on") and cfg.get("skin_dll_path")
    if skin:
        add("// ---- custom DLL chosen by the user (HLAE mirv_loadlibrary) ----")
        add(f'mirv_loadlibrary "{cfg["skin_dll_path"]}"')
        add("")
    add("// ---- HLAE recording setup ----")
    add(f'mirv_streams record name "{rec_dir}"')
    add(f"mirv_streams record fps {cfg['record_fps']}")
    add("mirv_streams record screen enabled 1")
    add(f"mirv_streams record startMovieWav {1 if cfg['record_audio'] else 0}")
    add(
        'mirv_streams settings add ffmpeg cs_clipper '
        f'"{cfg["record_args"]} {{QUOTE}}{{AFX_STREAM_PATH}}\\\\video.mp4{{QUOTE}}"'
    )
    add("mirv_streams settings edit afxDefault settings cs_clipper")
    add("")
    add("// ---- HUD / game settings ----")
    hs = cfg["hud_style"]
    add(f"cl_drawhud {0 if hs == 'none' else 1}")
    add(f"cl_draw_only_deathnotices {1 if hs == 'killfeed' else 0}")
    if cfg["hide_build_info"]:
        add("r_show_build_info 0")
    if cfg["hide_spec_clutter"]:
        add("cl_spec_show_bindings false")
        add("cl_trueview_show_status 0")
    if live:
        add("cl_drawhud_force_radar -1")
    add("snd_mute_losefocus 0")
    fx = effects.console_commands(style)
    if fx:
        add("")
        add("// ---- camera / weapon effects ----")
        L.extend(fx)
    add("")
    add("// ---- clip schedule (HLAE mirv_cmd: runs when the demo reaches a tick) ----")
    add("mirv_cmd clear")
    if live:
        add('mirv_cmd addAtTick 3 "echo [cs-clipper] mirv_pov status:; mirv_pov"')  # prints the current value into console.log
    sky = sky_commands(style)
    if sky:
        # mirv_sky has to be applied after the map is loaded; ticks 2 and 12 cover "before" and "after" the first jump
        line = "; ".join(sky + ["echo [cs-clipper] mirv_sky applied"])
        add("// ---- sky (HLAE mirv_sky) ----")
        for t in (2, 12):
            add(f'mirv_cmd addAtTick {t} "{line}"')

    elems = element_commands(style)
    # X-ray: "all" = this whole session shows it, "parts" = switched on at the X-ray effects
    show = cfg.get("xray_session") or ("parts" if any(c.get("xray_on") for c in clips) else "" if live else None)
    xray = xray_commands(style, show)
    if elems or xray:
        add("// ---- in-game elements and X-ray (HLAE mirv_colors / mirv_deathmsg / mirv_noflash, CS2 spec_show_xray) ----")
        line = "; ".join(elems + xray + ["echo [cs-clipper] elements applied"])
        for t in (2, 12):
            add(f'mirv_cmd addAtTick {t} "{line}"')
    cine_on = any(c.get("cine_window") for c in clips)
    cs = cinematic.settings(style)
    if cine_on:
        add("// ---- cinematic camera path (HLAE mirv_campath, see cinematic.py) ----")
        for t in (2, 12):
            add(f'mirv_cmd addAtTick {t} "exec {CINE_CFG}"')
    if head_js_needed(clips):
        add("// head camera, zoom, and marks for the log (HLAE mirv_script_load, see head_camera.js)")
        add(f'mirv_script_load "{str(head_js_path(out_dir, pass_no)).replace(chr(92), "/")}"')
    prev_end = 0
    for i, c in enumerate(clips):
        jump = max(c["start_tick"] - preroll, 5, prev_end + 4 if prev_end else 5)
        setup = jump + 16
        start = max(c["start_tick"], jump + lead)
        c["rec_start_tick"] = start
        spec = spec_for(c)
        add(f"// clip {i + 1}: {c['player']} round {c.get('round', '?')} {c.get('label', '')} (slot {c.get('user_id')})")
        if i == 0:
            add(f'mirv_cmd addAtTick 2 "demo_gototick {jump}"')
            if cfg["hide_demo_ui"]:
                add(f'mirv_cmd addAtTick {jump + 6} "demoui"')
        for retry in (0, 8, 16):                # repeat in case the game re-targets the camera
            add(f'mirv_cmd addAtTick {setup + retry} "{spec}"')
        kill_feed = killfeed_for_clip(style, c.get("team"), c.get("steamid"))
        if kill_feed:                           # killfeed of this clip's watched player (his team can change at half time)
            rules = [x for x in kill_feed if " filter " in x]            # the rules stay together in one line, so their order is certain
            looks = [x for x in kill_feed if " filter " not in x]
            for retry in (1, 9):
                for part in filter(None, (rules, looks)):               # two short lines instead of one very long one
                    add(f'mirv_cmd addAtTick {setup + retry} "{"; ".join(part)}"')
        if xray:                                # glow colours refresh when the spectated player changes
            add(f'mirv_cmd addAtTick {setup + 20} "{"; ".join(xray)}"')
        if any(x.get("rec_fps") for x in clips):          # every clip says which frame rate it is recorded at
            add(f'mirv_cmd addAtTick {max(1, start - 2)} "mirv_streams record fps {int(c.get("rec_fps") or cfg["record_fps"])}"')
        windows = c.get("rec_windows")                    # X-ray session: only these parts of the clip are recorded
        for a, b in windows or [(start, None)]:
            add(f'mirv_cmd addAtTick {a} "mirv_streams record start"')
            if b is not None:
                add(f'mirv_cmd addAtTick {b} "mirv_streams record end"')
        hud_off = moments.hud_windows(c, tickrate)
        for a, b in c.get("xray_on") or []:
            on = "cs_clipper_cam glow on" if c.get("force_glow") else "spec_show_xray 1"
            add(f'mirv_cmd addAtTick {max(a, setup + 24)} "{on}"')
            add(f'mirv_cmd addAtTick {b} "{on[:-2] + "off" if c.get("force_glow") else "spec_show_xray 0"}"')
        shot = tuple(c.get("cine_window") or (0, 0)) if cs["hide_hud"] else (0, 0)
        for tk, cmd in moments.game_commands(c, tickrate, 0 if hs == "none" else 1):
            if cmd.startswith("cl_drawhud 1") and shot[0] <= tk < shot[1]:
                continue                                  # a cinematic shot still hides the HUD and brings it back itself
            if tk <= start and " zoom " not in cmd:
                tk = max(setup + 24, start - 2)           # already done in the first recorded frame
            add(f'mirv_cmd addAtTick {tk} "{cmd}"')
        if c.get("cine_window"):
            a2 = max(int(c["cine_window"][0]), start)
            b2 = min(int(c["cine_window"][1]), int(c["end_tick"]))
            a_on = a2 - 2 if a2 <= start + 1 else a2          # a shot at the very start is set up just before recording begins
            a_on = max(a_on, setup + 18)
            add(f'// cinematic shot "{c["cine"]["shot"]}": ticks {a2} to {b2}')
            add(f'mirv_cmd addAtTick {a_on - 3} "exec {CINE_CFG}"')
            first, last = c.get("cine_keys") or (0, 0)
            sync = []
            if cfg.get("cine_sync") and last:             # "the path's time is now the time of this tick", whatever the game clock says
                sync = [f"mirv_campath offset current#{first}{cs['timing'] - (a_on - c['cine_window'][0]) / tickrate:+.4f}"]
            rig_no = c.get("cine_rig_no")
            if rig_no is not None:                        # let the script watch his head for a second first
                add(f'mirv_cmd addAtTick {max(setup + 4, a_on - 64)} "cs_clipper_cam prep {rig_no}"')
            on = [cs["view_command"], *sync, "mirv_campath enabled 1"] + ([f"cs_clipper_cam on {rig_no}"] if rig_no is not None else []) + (["cl_drawhud 0"] if cs["hide_hud"] else [])
            add(f'mirv_cmd addAtTick {a_on} "{"; ".join(on)}"')
            add(f'mirv_cmd addAtTick {a_on + 4} "echo [cs-clipper] campath status:; cs_clipper_cam say [cs-clipper] campath status:; mirv_campath enabled"')
            off = (["cs_clipper_cam off"] if rig_no is not None else []) + ["mirv_campath enabled 0", spec]
            if cs["hide_hud"] and not any(a <= b2 < b for a, b in hud_off):
                off.append(f"cl_drawhud {0 if hs == 'none' else 1}")
            add(f'mirv_cmd addAtTick {b2} "{"; ".join(off)}"')
            if last and b2 == int(c["cine_window"][1]):   # prints game clock minus path clock; harmless, the path is off by now
                add(f'mirv_cmd addAtTick {b2} "echo {CLOCK_MARK}; cs_clipper_cam say {CLOCK_MARK}; mirv_campath offset current#{last}{cs["timing"]:+.4f}; mirv_campath offset; mirv_campath offset none"')
            add(f'mirv_cmd addAtTick {b2 + 6} "{spec}"')
        if not windows:
            add(f'mirv_cmd addAtTick {c["end_tick"]} "mirv_streams record end"')
        prev_end = c["end_tick"]
        if i + 1 < len(clips):
            nxt = max(clips[i + 1]["start_tick"] - preroll, prev_end + 4)
            add(f'mirv_cmd addAtTick {prev_end + 2} "demo_gototick {nxt}"')
        elif cfg["quit_when_done"]:
            add(f'mirv_cmd addAtTick {prev_end + 64} "quit"')
    add("")
    add("// ---- go ----")
    if style.get("voices"):
        add("// player voices: CS2 only plays them when these are set BEFORE the demo loads (-1 = every player slot)")
        lo, hi, _w = voice_masks(clips, style.get("voices_mode", "all"))
        if (lo, hi) != (-1, -1):
            add(f"// whose voices: {style.get('voices_mode')} (one bit per player slot of this demo)")
        add(f"tv_listen_voice_indices {lo}")
        add(f"tv_listen_voice_indices_h {hi}")
    pov = pov_for(clips[0])
    if pov:
        add("// the live-player HUD must be chosen BEFORE the demo loads (HLAE: mirv_pov)")
        add(pov)
    else:
        add("mirv_pov -1")
    add(f'playdemo "{sel["demo"]}"')
    return "\n".join(L) + "\n"


SAFE_FLAG = "-insecure"   # CS2 starts without VAC. Always on: it is not a setting, and extra launch options cannot remove it.


class SafetyError(RuntimeError):
    """CS2 would have been started without -insecure. Nothing is launched."""


def _bad_option(tok: str) -> bool:
    t = tok.lower().lstrip("-+/")
    return "secure" in t or t.startswith("vac") or t in ("steam_secure", "enablevac")


def check_cmdline(cmdline: str) -> None:
    """Hard rule, checked again at the moment of launch: -insecure present, nothing that re-enables VAC."""
    toks = cmdline.split()
    if SAFE_FLAG not in [t.lower() for t in toks]:
        raise SafetyError("Refusing to start CS2: the launch options do not contain -insecure.")
    if any(_bad_option(t) for t in toks if t.lower() != SAFE_FLAG):
        raise SafetyError("Refusing to start CS2: the launch options contain a VAC/secure switch.")


def check_launch(cmd: list) -> None:
    """Last gate before HLAE is started. Every launch in this app goes through start_hlae(), which calls this."""
    parts = [str(c) for c in cmd]
    if "-cmdLine" not in parts or parts.index("-cmdLine") + 1 >= len(parts):
        raise SafetyError("Refusing to start CS2: no launch options were given.")
    prog = parts[parts.index("-programPath") + 1] if "-programPath" in parts[:-1] else ""
    if prog.replace("\\", "/").rsplit("/", 1)[-1].lower() != "cs2.exe":
        raise SafetyError("Refusing to start: the program to launch is not cs2.exe.")
    check_cmdline(parts[parts.index("-cmdLine") + 1])


def launch_settings(cfg: dict):
    """Return (hook_dll, cs2_exe, command_line) for HLAE."""
    hlae_dir = Path(cfg["hlae_path"]).parent
    hook = hlae_dir / "x64" / "AfxHookSource2.dll"
    cs2 = Path(cfg["cs2_path"]) / "game" / "bin" / "win64" / "cs2.exe"
    extra = " ".join(t for t in str(cfg.get("extra_launch_args", "")).split()
                     if not _bad_option(t))     # extra options can add things, never touch VAC
    cmd = (
        f"-steam {SAFE_FLAG} +sv_lan 1 -console -novid -sw -condebug "
        f"-w {cfg.get('render_width', cfg['width'])} -h {cfg['height']} -afxDisableSteamStorage "
        f"+exec {CFG_NAME} {extra}"
    ).strip()
    check_cmdline(cmd)                 # explicit raise (an assert would vanish under python -O)
    return hook, cs2, cmd


def cs2_process_cmdline() -> str | None:
    """The command line Windows reports for the running cs2.exe (authoritative), or None if it can't be read."""
    if sys.platform != "win32":
        return None
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"name='cs2.exe'\" | Select-Object -First 1).CommandLine"],
            capture_output=True, text=True, timeout=20, creationflags=0x08000000)
        out = r.stdout.strip()
        return out or None
    except Exception:
        return None


def close_cs2() -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/IM", "cs2.exe"], capture_output=True)


def _kill_cs2(log, why: str, safety) -> None:
    log(f"SAFETY STOP: {why} Closing CS2 now.")
    if safety is not None:
        safety["insecure"] = "missing"
    close_cs2()


def verify_insecure(cfg: dict, started: float, log, safety: dict | None, stop) -> None:
    """
    Read CS2's own console log (-condebug) and confirm the game really started with -insecure.
    If it started without it, close CS2 at once. Runs in a background thread while the game records.
    """
    deadline = time.time() + 150
    while time.time() < deadline and not stop.is_set():
        pc = cs2_process_cmdline()                       # 1) what Windows says the process was started with
        if pc:
            if SAFE_FLAG in [t.lower() for t in pc.replace('"', " ").split()]:
                log("Safety check passed: Windows reports cs2.exe is running with -insecure (VAC is off in this session).")
                if safety is not None:
                    safety["insecure"] = "verified"
            else:
                _kill_cs2(log, "cs2.exe is not running with -insecure.", safety)
            return
        src = console_log_path(cfg)
        try:                                             # 2) CS2's own console log
            if src.is_file() and src.stat().st_mtime >= started - 2:
                for line in src.read_text(errors="replace").splitlines():
                    if "[CommandLine]" in line:
                        if SAFE_FLAG in line.split():
                            log("Safety check passed: CS2 reports it started with -insecure (VAC is off in this session).")
                            if safety is not None:
                                safety["insecure"] = "verified"
                        else:
                            _kill_cs2(log, "CS2 did not start with -insecure.", safety)
                        return
        except OSError:
            pass
        time.sleep(2)
    if safety is not None:
        safety.setdefault("insecure", "unverified")
    log("Could not read CS2's console log to double-check -insecure (the flag is still on the launch command).")


# ------------------------------------------------------------------ launch

def cs2_running() -> bool:
    if sys.platform != "win32":
        return False
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq cs2.exe"], capture_output=True, text=True
    ).stdout
    return "cs2.exe" in out.lower()


def wait_for_cs2(log, should_stop=None, appear_timeout=240, max_hours=4, on_poll=None) -> bool:
    log("Waiting for CS2 to start ...")
    t0 = time.time()
    while not cs2_running():
        if should_stop and should_stop():
            return False
        if time.time() - t0 > appear_timeout:
            log("CS2 never appeared. Start it manually (see README) and use 'Finalize' afterwards.")
            return False
        time.sleep(3)
    log("CS2 is running. Recording happens now - don't touch the game window. "
        "It closes itself after the last clip.")
    t0 = time.time()
    while cs2_running():
        if should_stop and should_stop():
            return False
        if time.time() - t0 > max_hours * 3600:
            log("Gave up waiting after 4 hours.")
            return False
        if on_poll:
            on_poll()
        time.sleep(4)
    time.sleep(3)
    return True


def start_hlae(cmd: list[str], log):
    """Start HLAE. The only place CS2 gets launched from; refuses anything without -insecure.
    If Windows refuses (some HLAE builds need admin rights), retry elevated."""
    check_launch(cmd)
    env = {k: v for k, v in os.environ.items() if k.upper() != "USRLOCALCSGO"}      # only our -addEnv decides this
    try:
        subprocess.Popen(cmd, env=env)
        return
    except OSError as e:
        log(f"Normal launch failed ({e}). Retrying as administrator - accept the Windows prompt ...")
    if sys.platform != "win32":
        raise
    import ctypes
    params = subprocess.list2cmdline(cmd[1:])
    ok = ctypes.windll.shell32.ShellExecuteW(None, "runas", cmd[0], params, None, 1)
    if ok <= 32:
        raise RuntimeError(
            "Could not start HLAE even as administrator. Check that the HLAE path in Settings "
            "points to HLAE.exe itself, or turn off auto-launch and use HLAE's Custom Loader."
        )


# ---------------------------------------------------------------- ReShade

def reshade_ini(cfg: dict) -> Path:
    return Path(cfg["cs2_path"]) / "game" / "bin" / "win64" / "ReShade.ini"


def reshade_apply(cfg: dict, log):
    """Point an installed ReShade at the chosen preset. Returns a function that restores the old setting."""
    ini, preset = reshade_ini(cfg), cfg.get("reshade_preset_path", "")
    if not preset or not Path(preset).is_file():
        log("ReShade: no preset chosen (Settings > Tools). Skipped.")
        return lambda: None
    if not ini.is_file():
        log(f"ReShade: {ini.name} not found in the CS2 folder - install ReShade for cs2.exe first. Skipped.")
        return lambda: None
    old = ini.read_text(encoding="utf-8", errors="replace")
    if re.search(r"(?mi)^PresetPath=.*$", old):
        new = re.sub(r"(?mi)^PresetPath=.*$", lambda m: f"PresetPath={preset}", old)
    else:
        new = old + f"\n[GENERAL]\nPresetPath={preset}\n"
    ini.write_text(new, encoding="utf-8")
    log(f"ReShade: using preset {Path(preset).name}")
    return lambda: ini.write_text(old, encoding="utf-8")


# --------------------------------------------------------------- finalize

def run(cmd: list[str]):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(str(c) for c in cmd[:3])} ...\n{r.stderr[-1500:]}")


def probe_duration(ffmpeg: str, path: Path) -> float:
    r = subprocess.run([ffmpeg, "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", r.stderr)
    if not m:
        raise RuntimeError(f"Could not read the length of {path.name}")
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def join_with_fades(ffmpeg: str, clips: list[Path], out: Path, cfg: dict):
    t = float(cfg["transition_seconds"])
    durs = [probe_duration(ffmpeg, c) for c in clips]
    t = max(0.05, min(t, min(durs) / 2 - 0.05))
    audio = cfg["record_audio"]
    cmd = [ffmpeg, "-y"]
    for c in clips:
        cmd += ["-i", str(c)]
    parts, v_prev, a_prev, acc = [], "[0:v]", "[0:a]", durs[0]
    for i in range(1, len(clips)):
        v_out, a_out = f"[v{i}]", f"[a{i}]"
        parts.append(f"{v_prev}[{i}:v]xfade=transition=fade:duration={t}:offset={acc - t:.3f}{v_out}")
        if audio:
            parts.append(f"{a_prev}[{i}:a]acrossfade=d={t}{a_out}")
        v_prev, a_prev, acc = v_out, a_out, acc + durs[i] - t
    cmd += ["-filter_complex", ";".join(parts), "-map", v_prev]
    cmd += shlex.split(cfg["video_args"])
    if audio:
        cmd += ["-map", a_prev, "-c:a", "aac", "-b:a", "192k"]
    cmd.append(str(out))
    run(cmd)


def add_music(ffmpeg: str, video: Path, cfg: dict, log):
    music = Path(cfg["music_path"])
    if not music.is_file():
        log(f"Music file not found, skipped: {music}")
        return
    vol = float(cfg["music_volume"])
    out = video.with_name(video.stem + "_music.mp4")
    if cfg["record_audio"]:
        flt = (f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
    else:
        flt = f"[1:a]volume={vol}[a]"
    run([ffmpeg, "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(music),
         "-filter_complex", flt, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)])
    shutil.move(str(out), str(video))
    log("Added background music.")


def encode_take(ffmpeg: str, video: Path, audio: Path | None, out: Path, run_cfg: dict,
                clip: dict | None, button_states: dict | None, work: Path, log, weather_file: Path | None = None,
                talk_file: Path | None = None, inserts: list | None = None):
    """One recorded take -> one finished clip (audio muxed, effects applied).
    inserts = [(video file, second in this take where it starts)]: X-ray parts recorded in another session."""
    st, tr = run_cfg["style"], int(run_cfg.get("tickrate", 64))
    W, H, fps = run_cfg["width"], run_cfg["height"], run_cfg["fps"]
    if clip and clip.get("rec_fps"):                 # a clip with a cinematic shot can have its own motion blur
        st = {**st, "motion_blur": int(clip["rec_fps"]) if int(clip["rec_fps"]) > fps and not clip.get("no_blur") else 0}
    opts = {**input_overlay.default_options(), **(st.get("inputs") or {})}
    use_inputs = bool(opts["on"] and clip and button_states is not None)
    has_fx = (effects.stretch_on(st) or effects.blur_factor(st, fps) > 1 or effects.grade_filters(st)
              or effects.dof_params(st)[0] or use_inputs or weather_file or talk_file or inserts or moments.has_look(clip))
    if not has_fx:                                   # nothing to apply: just add the audio
        cmd = [ffmpeg, "-y", "-i", str(video)]
        if audio:
            cmd += ["-i", str(audio), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest"]
        else:
            cmd += ["-c", "copy"]
        run(cmd + [str(out)])
        return

    cmd = [ffmpeg, "-y", "-i", str(video)]
    if audio:
        cmd += ["-i", str(audio)]
    idx = 1 + (1 if audio else 0)
    mask_idx = overlay_idx = None
    on, _strength, focus = effects.dof_params(st)
    if on:
        mask = work / "dof_mask.png"
        effects.write_dof_mask(mask, W, H, focus)
        cmd += ["-loop", "1", "-framerate", str(fps), "-i", str(mask)]
        mask_idx, idx = idx, idx + 1

    weather_idx = None
    if weather_file:
        cmd += ["-i", str(weather_file)]
        weather_idx, idx = idx, idx + 1

    talk_idx = None
    if talk_file:
        cmd += ["-i", str(talk_file)]
        talk_idx, idx = idx, idx + 1

    ow = oh = 0
    if use_inputs:
        ow, oh = input_overlay.overlay_size(opts, H)
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{ow}x{oh}", "-framerate", str(fps), "-i", "pipe:0"]
        overlay_idx, idx = idx, idx + 1

    head, src = [], "[0:v]"
    if inserts:
        placed = []
        for path, at in inserts:
            cmd += ["-i", str(path)]
            placed.append((idx, at, probe_duration(ffmpeg, path)))
            idx += 1
        head, src = moments.overlay_inserts(placed, int((clip or {}).get("rec_fps") or run_cfg["record_fps"]), probe_duration(ffmpeg, video))
    slow = moments.slow_parts(clip, tr) if clip else []
    work_fps = moments.frames_needed(clip, fps, tr) if slow else fps

    graph, label = effects.build_filter_graph(
        st, W, H, work_fps, blur_fps=fps, head=head, src=src, looks=moments.look_filters(clip, tr) if clip else [], mask_index=mask_idx, overlay_index=overlay_idx,
        overlay_xy=input_overlay.overlay_xy_expr(opts), weather_index=weather_idx,
        talk_index=talk_idx, talk_xy=talking.xy_expr(st.get("talking")),
    )
    sound = "1:a"
    if slow:
        graph = (graph + ";" if graph else "") + f"{label or '[0:v]'}{moments.slow_video(slow, fps)}[vslow]"
        label = "[vslow]"
        if audio:
            graph += ";" + moments.slow_audio("[1:a]", slow)
            sound = "[aout]"
    cmd += ["-filter_complex", graph, "-map", label]
    if audio:
        cmd += ["-map", sound, "-c:a", "aac", "-b:a", "192k"]
    cmd += shlex.split(run_cfg["video_args"]) + ["-shortest", str(out)]

    err = (work / "ffmpeg_last.log").open("w")
    if use_inputs:
        dur = probe_duration(ffmpeg, video)
        frames = int(dur * fps) + 3
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err, stdout=subprocess.DEVNULL)
        try:
            input_overlay.stream_frames(
                p.stdin, button_states, clip["steamid"], int(clip.get("rec_start_tick", clip["start_tick"])),
                int(run_cfg.get("tickrate", 64)), fps, frames, opts, H,
            )
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                p.stdin.close()
            except OSError:
                pass
        rc = p.wait()
    else:
        rc = subprocess.run(cmd, stderr=err, stdout=subprocess.DEVNULL).returncode
    err.close()
    if rc != 0:
        tail = (work / "ffmpeg_last.log").read_text(errors="replace")[-1500:]
        raise RuntimeError(f"FFmpeg failed while applying effects to {video.name}:\n{tail}")


def read_talk_data(run_cfg: dict, demo: str | None, log) -> dict | None:
    """Voice timing and names for the "who is talking" list (read once per job), or None when it is off."""
    st = run_cfg["style"]
    if not (run_cfg.get("post", True) and (st.get("talking") or {}).get("on") and demo and Path(demo).exists()):
        return None
    log("Reading who talks when from the demo ...")
    try:
        speech = talking.read_speech(demo, int(run_cfg.get("tickrate", 64)))
        if not speech:
            log("The demo has no voice data, so the talking list is left out.")
            return None
        return {"speech": speech, "names": talking.read_names(demo)}
    except Exception as e:
        log(f"Warning: could not read the voice data ({e}). The talking list is left out.")
        return None


def make_talk_layer(ffmpeg: str, run_cfg: dict, clip: dict | None, video: Path, work: Path, n: int,
                    data: dict | None, log) -> Path | None:
    if not data or not clip:
        return None
    st = run_cfg["style"]
    opts = talking.clean(st.get("talking"))
    show = talking.audible_set(clip, opts, bool(st.get("voices")), st.get("voices_mode", "all"))
    try:
        secs = probe_duration(ffmpeg, video)
        return talking.write_layer(ffmpeg, work / f"talk_{n}.mov", data["speech"], show, data["names"], talking.team_map(clip),
                                   int(clip.get("rec_start_tick", clip["start_tick"])), secs, opts,
                                   min(int(run_cfg["height"]), 2160), int(run_cfg.get("tickrate", 64)))
    except Exception as e:
        log(f"Warning: talking list skipped for clip {n + 1} ({e})")
        return None


def finalize(out_dir: Path, cfg: dict, log=print, progress=None) -> Path | None:
    """
    Build the finished videos from the takes in `out_dir`.
    Settings come from the job (settings.json) so a re-run reproduces the same look;
    paths (ffmpeg, ...) come from `cfg`.
    """
    out_dir = Path(out_dir)
    sfile = out_dir / "settings.json"
    run_cfg = dict(cfg)
    if "style" not in run_cfg and sfile.exists():
        saved = json.loads(sfile.read_text())
        run_cfg = {**saved, **{k: cfg[k] for k in ("ffmpeg_path", "hlae_path") if k in cfg}}
    elif "style" not in run_cfg:
        run_cfg = make_run(cfg, None)
    ffmpeg = find_ffmpeg(run_cfg)
    if not ffmpeg_ok(run_cfg):
        raise RuntimeError(FFMPEG_HELP + f" Your recording is safe: when FFmpeg works, press Encode again on this folder: {out_dir}")
    say = progress or (lambda f, t: None)

    takes = sorted(p for p in out_dir.glob("take*") if p.is_dir())
    for extra in sorted(out_dir.glob("p[0-9]*"), key=lambda q: int(q.name[1:]) if q.name[1:].isdigit() else 0):
        takes += sorted(p for p in extra.glob("take*") if p.is_dir())
    if not takes:
        raise RuntimeError(f"No take folders found in {out_dir}. Did the recording run?")

    order, sequence, names, clip_meta, demo = [], [], {}, {}, None
    sel_path = out_dir / "selection.json"
    if sel_path.exists():
        meta = json.loads(sel_path.read_text())
        order = meta.get("recording_order", [])
        sequence = meta.get("sequence", [])
        names = meta.get("names", {})
        clip_meta = {c["id"]: c for c in meta.get("clips", [])}
        demo = meta.get("demo")
        run_cfg["tickrate"] = meta.get("tickrate", 64)

    work = out_dir / "work"
    work.mkdir(exist_ok=True)
    st = run_cfg["style"]

    button_states = None
    opts = {**input_overlay.default_options(), **(st.get("inputs") or {})}
    if run_cfg["post"] and opts["on"] and demo and Path(demo).exists():
        say(0.02, "Reading key presses from the demo")
        log("Reading key presses from the demo ...")
        fps, tr = run_cfg["fps"], run_cfg.get("tickrate", 64)
        wanted = []
        for i in range(len(takes)):
            c = clip_meta.get(order[i]) if i < len(order) else None
            if c:
                a = int(c.get("rec_start_tick", c["start_tick"]))
                wanted.append((c["steamid"], a, int(c["end_tick"]) + 2))
        button_states = input_overlay.read_button_states(demo, wanted) if wanted else {}

    weather_file = None
    if run_cfg["post"] and weather.active(st.get("weather")):
        longest = 0.0
        for take in takes:
            v = next(iter(sorted([*take.glob("*.mp4"), *take.glob("*.mov")])), None)
            if v:
                longest = max(longest, probe_duration(ffmpeg, v))
        if longest:
            say(0.03, "Drawing the weather layer")
            lh = min(int(run_cfg["height"]), 1080)                          # drawn at up to 1080p, scaled up when laid over the clips
            lw = int(round(run_cfg["width"] * lh / run_cfg["height"] / 2)) * 2
            weather_file = work / "weather.mkv"
            log(f"Drawing the weather layer ({lw}x{lh}, {longest:.0f}s) ...")
            weather.write_layer(ffmpeg, weather_file, st["weather"], lw, lh, min(60, int(run_cfg["fps"])), longest + 1)

    talk_data = read_talk_data(run_cfg, demo, log)
    final_dir = out_dir / "clips"
    final_dir.mkdir(exist_ok=True)
    by_id: dict[str, Path] = {}
    produced: list[Path] = []
    take_video = lambda take: next(iter(sorted([*take.glob("*.mp4"), *take.glob("*.mov")])), None)
    inserts: dict[str, list] = {}                                     # X-ray parts: "clip id@first tick" in the recording order
    for take, name in zip(takes, order):
        if "@" in name:
            cid, tick = name.rsplit("@", 1)
            c, video = clip_meta.get(cid), take_video(take)
            if c and video:
                inserts.setdefault(cid, []).append((video, (int(tick) - int(c.get("rec_start_tick", c["start_tick"]))) / run_cfg.get("tickrate", 64)))
    lost = [n for n in order[len(takes):] if "@" in n]
    if lost:
        log(f"Warning: {len(lost)} X-ray part(s) were not recorded, so those moments have no X-ray.")
    for i, take in enumerate(takes):
        if i < len(order) and "@" in order[i]:
            continue
        video = take_video(take)
        audio = next(iter(sorted(take.glob("*.wav"))), None)
        if not video:
            log(f"  skip {take.name}: no video file")
            continue
        cid = order[i] if i < len(order) else f"c{i + 1}"
        label = re.sub(r"[^a-z0-9]+", "-", names.get(cid, "").lower()).strip("-")
        out = final_dir / f"clip_{i + 1:02d}{'_' + label if label else ''}.mp4"
        say(0.05 + 0.8 * i / len(takes), f"Encoding clip {i + 1} of {len(takes)}")
        talk_file = make_talk_layer(ffmpeg, run_cfg, clip_meta.get(cid), video, work, i, talk_data, log)
        encode_take(ffmpeg, video, audio, out, run_cfg, clip_meta.get(cid), button_states, work, log, weather_file, talk_file, inserts.get(cid))
        by_id[cid] = out
        produced.append(out)
        log(f"  {out.name}")

    # the final video follows the order from the sequencer, not the recording order
    ordered = [by_id[c] for c in sequence if c in by_id] or produced
    if not ordered:
        return None
    if not st.get("concat", True):
        log(f"Done. Clips are in {final_dir}")
        say(1.0, "Done")
        return final_dir
    highlight = out_dir / "highlight.mp4"
    say(0.9, "Joining clips")
    if len(ordered) == 1:
        shutil.copy(ordered[0], highlight)
    elif run_cfg["transition"] == "fade":
        log("Joining clips with fades ...")
        join_with_fades(ffmpeg, ordered, highlight, run_cfg)
    else:
        listfile = final_dir / "list.txt"
        listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in ordered))
        run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
             "-c", "copy", str(highlight)])
    if run_cfg.get("music_path"):
        add_music(ffmpeg, highlight, run_cfg, log)
    shutil.rmtree(work, ignore_errors=True)
    log(f"Done: {highlight}")
    say(1.0, "Done")
    return highlight


# ------------------------------------------------------------ console log

def console_log_path(cfg: dict) -> Path:
    """Where CS2 writes console.log (-condebug): the game folder, or the app's own folder if it is there and newer."""
    spots = [Path(cfg["cs2_path"]) / "game" / "csgo" / "console.log", cs2_folder.FOLDER / "console.log"]
    there = [p for p in spots if p.is_file()]
    return max(there, key=lambda p: p.stat().st_mtime) if there else spots[0]


def remove_console_log(cfg: dict) -> None:
    try:
        console_log_path(cfg).unlink(missing_ok=True)
    except OSError:
        pass


def script_not_found(cfg: dict) -> bool:
    """True if CS2 says it could not open the recording script (it would then sit in the main menu for ever)."""
    try:
        text = console_log_path(cfg).read_text(errors="replace")
    except OSError:
        return False
    return SCRIPT_LOADED not in text and any(
        CFG_NAME in line and ("couldn't exec" in line.lower() or "unable to read" in line.lower()) for line in text.splitlines())


def camera_clock(text: str) -> list[float]:
    """Seconds between the game clock and the camera path's clock, one number per cinematic shot, from console.log."""
    out, lines = [], text.splitlines()
    for n, line in enumerate(lines):
        if CLOCK_MARK in line:
            for after in lines[n + 1:n + 20]:
                m = re.search(r"Current value:\s*(-?[\d.]+)", after)
                if m:
                    out.append(float(m.group(1)))
                    break
    return out


def check_camera_clock(text: str, run_cfg: dict, log) -> None:
    """HLAE only moves the camera while the game clock is inside the path's times. If the clocks disagree, CS2 shows its normal
    spectator camera instead: say so and switch cine_sync on, so the next recording is right."""
    off = camera_clock(text)
    if not off:
        return
    worst = max(off, key=abs)
    if abs(worst) < 0.25:
        log(f"Cinematic camera check: OK, the game and the camera path run on the same clock (difference {worst:.3f}s).")
    elif run_cfg.get("cine_sync"):
        log(f"Cinematic camera check: the clocks differ by {worst:.2f}s and the app corrected for it.")
    else:
        log(f"Warning: the cinematic shots did NOT play. The camera path clock is off by {worst:.2f}s, so CS2 showed its normal "
            "spectator camera. The app has switched on Cinematic > Sync camera to game clock. Record this video again.")
        if CONFIG_PATH.exists():
            save_config({**load_config(create=False), "cine_sync": True})


HEAD_MARK = "[cs-clipper] head camera:"            # printed by head_camera.js


def check_head_camera(text: str, wanted: int, log) -> None:
    """Did the shots that hang on the player's head really do that? (wanted = how many there were)"""
    if not wanted:
        return
    said = []
    for part in (line.split(HEAD_MARK, 1)[1].strip("\r\n") for line in text.splitlines() if HEAD_MARK in line):
        if part.startswith(" ... ") and said:            # a long message comes in pieces
            said[-1] += part[5:]
        else:
            said.append(part.strip())
    ok, bad = sum(" OK, " in x for x in said), [x for x in said if "FAILED" in x]
    point = next((x.split(" point ", 1)[1].split(",")[0] for x in said if " point " in x), "?")
    if ok >= wanted:
        log(f"Head camera check: OK, {ok} shot(s) were attached to the player's head (model point: {point}).")
        for x in said:                                    # what it measured: needed to judge whether that point really is his head
            log("  " + x)
    elif not said:
        log("Warning: the head camera script did not start, so its shots used the plain camera path (no head movement). It needs HLAE 2.190 or newer.")
    else:
        log(f"Warning: {wanted - ok} head camera shot(s) used the plain camera path instead (no head movement). "
            f"Reason: {bad[0] if bad else 'the shot did not finish'}. Please send the diagnostics file of this job.")


def read_console_log(cfg: dict, out_dir: Path, log) -> str:
    """Copy CS2's console.log (written because of -condebug) next to the job and report what mirv_pov printed."""
    src = console_log_path(cfg)
    if not src.is_file():
        return ""
    text = src.read_text(errors="replace")
    (out_dir / "console.log").write_text(
        text if len(text) <= 400_000 else text[:100_000] + "\n... (cut) ...\n" + text[-300_000:], encoding="utf-8")
    lines = text.splitlines()
    hits = []
    for n, line in enumerate(lines):
        low = line.lower()
        if "[cs-clipper] mirv_pov" in low:
            hits += [l for l in lines[n + 1:n + 6] if "current value" in l.lower() or "mirv_pov" in l.lower()]
        elif "[cs-clipper] campath" in low:
            hits += [l for l in lines[n + 1:n + 4] if "mirv_campath" in l.lower() or "enabled" in l.lower()]
        elif "mirv_campath" in low and "echo" not in low and "[cs-clipper]" not in low and ("error" in low or "unknown" in low or "could not" in low or "fail" in low):
            hits.append(line)
        elif "unknown command" in low and ("mirv_pov" in low or "mirv_sky" in low):
            hits.append(line)
        elif "unknown command" in low and any(w in low for w in ("mirv_colors", "mirv_deathmsg", "mirv_glow", "mirv_noflash", "spec_show_xray")):
            hits.append(line)
        elif any(w in low for w in ("mirv_colors", "mirv_deathmsg", "mirv_glow", "mirv_noflash")) and "[cs-clipper]" not in low and "echo" not in low and "error" in low:
            hits.append(line)
        elif "mirv_sky" in low and "[cs-clipper]" not in low and "echo" not in low:
            hits.append(line)                     # whatever mirv_sky printed (errors, "material not found" ...)
    hits = [h for h in hits if h.strip()]
    if hits:
        excerpt = "\n".join(dict.fromkeys(hits))
        (out_dir / "mirv_pov_console.txt").write_text(excerpt, encoding="utf-8")
        log("What CS2/HLAE printed about mirv_pov:\n  " + excerpt.replace("\n", "\n  "))
        return excerpt
    return ""


# ------------------------------------------------------------------- job

def plan_job(sel: dict, cfg: dict, style: dict | None, log=print) -> dict:
    """
    Work out everything about a job without starting the game.
    sel = {"demo", "map", "tickrate", "clips": [...], "sequence": [ids in final order]}
    Returns {run, clips, warnings, cfg_text, meta, seconds, est_bytes, out_name}
    """
    run_cfg = make_run(cfg, style)
    tickrate = sel.get("tickrate", 64)
    pad_s = fade_pad_seconds(run_cfg)
    clips, warnings = prepare_clips(sel["clips"], tickrate, run_cfg["preroll_seconds"], pad_s)
    if pad_s:
        warnings.append(f"Crossfade is on: every clip was recorded {pad_s:g}s longer at both ends so kills at the edges are not hidden in the blend.")
    sty = run_cfg["style"]
    if sty.get("voices") and not run_cfg["record_audio"]:
        warnings.append("Player voices are on but 'Record audio' is off, so the video will have no sound at all.")
    if sty.get("voices"):
        warnings.append("Player voices only exist in demos recorded with voice (some FACEIT demos; Valve matchmaking demos have none). If the demo has none, the video is simply silent for voices.")
    if not clips:
        raise RuntimeError("Nothing to record - the sequence is empty.")
    if Path(sel["demo"]).exists():
        try:
            lookup_user_ids(sel["demo"], clips)
        except Exception as e:
            warnings.append(f"Could not read slot numbers from the demo ({e}); using account-id spectating.")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    first = re.sub(r"[^A-Za-z0-9]+", "", clips[0]["player"]) or "clips"
    out_name = f"{Path(sel['demo']).stem}_{first}_{stamp}"
    out_dir = Path(run_cfg["output_dir"]) / out_name
    # The live-player HUD is chosen before a demo loads, so every player needs their own CS2 pass.
    live = run_cfg["hud_style"] == "live"
    # X-ray doesn't exist under the live HUD (see moments.py), so there it gets a CS2 session of its own.
    apart = live and sty["xray"].get("method") != "live"
    groups: dict[str, list[dict]] = {}
    xray_parts = []
    for c in clips:
        for k in ("xray_on", "force_glow", "inserts", "rec_windows"):
            c.pop(k, None)
        wins = moments.xray_windows(c, sty, tickrate)
        whole = wins == [(int(c["start_tick"]), int(c["end_tick"]))]
        if wins and apart and whole:
            groups.setdefault("xray", []).append(c)          # nothing left for the live HUD: record it only once
            continue
        if wins and apart:
            c["inserts"] = wins
            xray_parts.append({**c, "rec_windows": wins, "inserts": None})
        elif wins and (live or sty["xray"].get("mode") != "outline"):
            c["xray_on"], c["force_glow"] = wins, live
        groups.setdefault(str(c["steamid"]) if live else "all", []).append(c)
    whole_xray = groups.pop("xray", [])
    if whole_xray or xray_parts:
        groups["xray"] = sorted(whole_xray + xray_parts, key=lambda c: c["start_tick"])
        hud = moments.XRAY_HUD.get(sty["xray"].get("hud"), "Kill feed only")
        warnings.append(f"CS2 can't draw X-ray under the live-player HUD, so the X-ray parts are recorded in their own CS2 session. HUD there: {hud}.")
    if sty.get("voices") and sty.get("voices_mode", "all") != "all":
        for g in groups.values():
            w = voice_masks(g, sty["voices_mode"])[2]
            if w and w not in warnings:
                warnings.append(w)
    xmls = []
    for g in groups.values():                       # camera paths first: they decide which clips get their own motion blur
        xml = None
        if any(c.get("cine") for c in g) and Path(sel["demo"]).exists():
            xml, cine_warn = cinematic.prepare(sel["demo"], g, sty, tickrate)
            warnings += [w for w in cine_warn if w not in warnings]
        xmls.append(xml)
    everything = [c for g in groups.values() for c in g]
    apply_shot_blur(run_cfg, everything)
    apply_fx_fps(run_cfg, everything, tickrate)
    xray_run = {**run_cfg, "hud_style": sty["xray"].get("hud") if sty["xray"].get("hud") in moments.XRAY_HUD else "killfeed", "xray_session": "all"}
    passes = [{"no": i + 1, "clips": g, "campath_xml": xmls[i], "head_js": head_js_text(g), "xray": key == "xray",
               "cfg_text": build_cfg(sel, xray_run if key == "xray" else run_cfg, g, out_dir, i + 1)}
              for i, (key, g) in enumerate(groups.items())]
    takes = [n for ps in passes for c in ps["clips"] for n in ([f"{c['id']}@{a}" for a, _b in c["rec_windows"]] if c.get("rec_windows") else [c["id"]])]
    clips = [c for ps in passes for c in ps["clips"] if not c.get("rec_windows")]          # recording order
    cfg_text = ("\n// ================= next CS2 session =================\n\n").join(
        (f"// ===== pass {ps['no']} of {len(passes)} =====\n" if len(passes) > 1 else "") + ps["cfg_text"] for ps in passes)
    players = sum(not ps["xray"] for ps in passes)
    if players > 1:
        warnings.append(f"{players} players in this sequence: CS2 will start {players} times "
                        "(the live HUD can only follow one player per session).")
    seconds = sum(c["end_tick"] - c["start_tick"] for c in clips) / tickrate
    meta = {
        "demo": sel["demo"], "map": sel.get("map"), "tickrate": tickrate,
        "players": sel.get("players") or [],
        "recording_order": takes,
        "sequence": sel.get("sequence") or [c["id"] for c in clips],
        "names": {c["id"]: c.get("label", "") for c in clips},
        "clips": clips,
    }
    return {"run": run_cfg, "clips": clips, "passes": passes, "warnings": warnings, "cfg_text": cfg_text, "meta": meta,
            "seconds": seconds, "est_bytes": estimate_bytes(run_cfg, seconds), "out_name": out_name}


def execute_job(plan: dict, log=print, should_stop=None, progress=None, safety: dict | None = None) -> Path | None:
    """Write the script, start HLAE + CS2, wait for the recording, then encode."""
    run_cfg, meta, cfg_text = plan["run"], plan["meta"], plan["cfg_text"]
    say = progress or (lambda f, t: None)
    out_dir = Path(run_cfg["output_dir"]) / plan["out_name"]
    run_cfg["hlae_path"] = _fix_hlae_path(run_cfg["hlae_path"])
    hook, cs2_exe, cmdline = launch_settings(run_cfg)

    if not Path(meta["demo"]).exists():
        raise RuntimeError(f"Demo not found: {meta['demo']}")
    for label, p in (("HLAE", Path(run_cfg["hlae_path"])), ("CS2", cs2_exe)):
        if not p.is_file():
            raise RuntimeError(f"{label} not found at {p}. Fix the path in Settings.")
    ver = file_version(run_cfg["hlae_path"])
    if run_cfg["hud_style"] == "live" and ver and ver < MIN_HLAE:
        log(f"Warning: HLAE {'.'.join(map(str, ver))} is older than {'.'.join(map(str, MIN_HLAE))}: it has no mirv_pov, "
            "so the live HUD will not appear. Update HLAE or pick another HUD style.")

    if not ffmpeg_ok(run_cfg):                # find out now, not after a 10 minute recording
        raise RuntimeError(FFMPEG_HELP)
    out_dir.mkdir(parents=True, exist_ok=True)
    own = bool(run_cfg.get("own_cfg_folder", True))
    stuck = cs2_folder.remove_scripts(run_cfg["cs2_path"])       # left by older versions; CS2 could pick them instead of the new ones
    if own and stuck:
        log(f"Warning: could not delete {', '.join(stuck)} from the CS2 cfg folder, so that folder is used for this recording.")
        own = False
    passes = plan.get("passes") or [{"no": 1, "clips": plan["clips"], "cfg_text": cfg_text}]

    def write_scripts(ps, own):
        """The script (and camera path) of one CS2 session, into the app's folder or the game's cfg folder."""
        folder = cs2_folder.prepare(run_cfg["cs2_path"], log) if own else cs2_folder.cfg_dir(run_cfg["cs2_path"], False)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{CFG_NAME}.cfg").write_text(ps["cfg_text"])
        if ps.get("campath_xml"):
            xml_path = cine_xml_path(out_dir, ps["no"])
            xml_path.write_text(ps["campath_xml"], encoding="utf-8")
            (folder / f"{CINE_CFG}.cfg").write_text(cine_cfg_text(xml_path))
            log(f"Camera path for the cinematic shots: {xml_path}")
        if ps.get("head_js"):
            head_js_path(out_dir, ps["no"]).write_text(ps["head_js"], encoding="utf-8")
        log(f"Wrote {folder / (CFG_NAME + '.cfg')}" + (" (nothing is written to the CS2 cfg folder)" if own else ""))

    (out_dir / f"{CFG_NAME}.cfg").write_text(cfg_text)
    (out_dir / "selection.json").write_text(json.dumps(meta, indent=2))
    (out_dir / "settings.json").write_text(json.dumps(run_cfg, indent=2))
    try:                                    # skin picker: DemoTools2 reads its cfg when CS2 loads the DLL, so it is written first
        skins.apply_for_job(run_cfg, run_cfg["style"], meta.get("players") or [], log)
    except Exception as e:
        log(f"Warning: could not write the skin loadout ({e}). The recording continues without it.")

    if not run_cfg["auto_launch"]:
        write_scripts(passes[0], own)
        log("auto-launch is off. In HLAE: Tools > Developer > Custom Loader, enter:")
        log(f"  HookDLL     : {hook}\n  ProgramPath : {cs2_exe}\n  CommandLine : {cmdline}\n"
            f"  Environment : {cs2_folder.env_args(own)[1]}")
        log(f"When CS2 closes, use Finalize on this folder:\n  {out_dir}")
        return out_dir

    if cs2_running():
        raise RuntimeError("CS2 is already running. Close it first: the recording has to start CS2 itself "
                           "so it can be launched with -insecure (VAC off).")
    log(f"CS2 will be started with {SAFE_FLAG} (VAC is off for this session, so it cannot join VAC-secured servers).")
    if safety is not None:
        safety["insecure"] = "on"
    restore = None
    if run_cfg["style"].get("reshade", {}).get("on"):
        restore = reshade_apply(run_cfg, log)
    try:
        def session(ps, own, base):
            """One CS2 start. Returns "done", "stopped", or "no script" (CS2 could not open the script)."""
            write_scripts(ps, own)
            remove_console_log(run_cfg)
            say(0.07, "Launching CS2")
            log("Launching HLAE ...")
            started = time.time()
            start_hlae([str(run_cfg["hlae_path"]), "-customLoader", "-noGui", "-autoStart", *cs2_folder.env_args(own),
                        "-hookDllPath", str(hook), "-programPath", str(cs2_exe), "-cmdLine", cmdline], log)
            stop_ev, missing = threading.Event(), []
            threading.Thread(target=verify_insecure, args=(run_cfg, started, log, safety, stop_ev), daemon=True).start()

            def poll():
                n = len([p for p in out_dir.rglob("take*") if p.is_dir()])
                say(0.1 + 0.7 * min(n, all_takes) / all_takes,
                    f"Recording the X-ray parts ({min(n, all_takes)} of {all_takes} recordings)" if ps.get("xray") and n > total else f"Recording clip {min(n, total)} of {total}")
                if own and not missing and n <= base and script_not_found(run_cfg):
                    missing.append(True)
                    close_cs2()

            finished = wait_for_cs2(log, should_stop, on_poll=poll)
            stop_ev.set()
            read_console_log(run_cfg, out_dir, log)
            copy = out_dir / "console.log"
            if own and copy.is_file() and SCRIPT_LOADED in copy.read_text(encoding="utf-8", errors="replace"):
                log("CS2 read the recording script from the app's own folder.")
            if copy.is_file():
                printed = copy.read_text(encoding="utf-8", errors="replace")
                check_camera_clock(printed, run_cfg, log)
                check_head_camera(printed, sum(c.get("cine_rig_no") is not None for c in ps["clips"]), log)
            if finished:
                remove_console_log(run_cfg)              # it is copied to the job folder, so leave nothing behind
            return "no script" if missing else "done" if finished else "stopped"

        total, all_takes = len(plan["clips"]), max(1, len(meta.get("recording_order") or plan["clips"]))
        done_before = 0
        finished = True
        for ps in passes:
            if len(passes) > 1:
                log(f"CS2 session {ps['no']} of {len(passes)} ({'X-ray parts' if ps.get('xray') else ps['clips'][0]['player']})")
            result = session(ps, own, done_before)
            if result == "no script":
                log("CS2 could not read the script from the app's own folder. Trying again with the CS2 cfg folder "
                    "(the files are deleted afterwards). Please report this: it means HLAE or CS2 changed.")
                own = False
                result = session(ps, own, done_before)
            finished = result == "done"
            if not finished:
                break
            done_before += sum(len(c.get("rec_windows") or [1]) for c in ps["clips"])
    finally:
        if restore:
            restore()
        if finished:
            cs2_folder.remove_scripts(run_cfg["cs2_path"])
    if finished:
        log("Encoding with FFmpeg ...")
        finalize(out_dir, run_cfg, log, say)
    else:
        log(f"Recording not finished. When it is, use Finalize on:\n  {out_dir}")
    return out_dir


def make_hud_test(clip: dict, tickrate=64) -> dict:
    """A 4 second test clip of one player, so you can check the live-player HUD in a minute."""
    first = int(clip.get("first_tick", clip["start_tick"] + 192))
    s0 = max(int(clip["start_tick"]), first - 2 * tickrate)
    c = {**clip, "id": "hudtest", "label": "HUD test", "start_tick": s0, "end_tick": s0 + 4 * tickrate,
         "kills": 0, "weapons": [], "flags": []}
    return {"demo": clip["demo"], "map": clip.get("map"), "tickrate": tickrate, "clips": [c], "sequence": ["hudtest"]}


def run_job(sel: dict, cfg: dict, style: dict | None = None, log=print, dry_run=False,
            should_stop=None, progress=None) -> Path | None:
    plan = plan_job(sel, cfg, style, log)
    for w in plan["warnings"]:
        log("Warning: " + w)
    run_cfg = plan["run"]
    log(f"{len(plan['clips'])} clips, ~{plan['seconds']:.0f}s of footage at {run_cfg['width']}x{run_cfg['height']} "
        f"@ {run_cfg['fps']} fps, HUD: {run_cfg['hud_style']}")
    if dry_run:
        hook, cs2_exe, cmdline = launch_settings(run_cfg)
        dry = HERE / "dry_run"
        dry.mkdir(exist_ok=True)
        (dry / f"{CFG_NAME}.cfg").write_text(plan["cfg_text"])
        for ps in plan.get("passes", []):
            if ps.get("campath_xml"):
                (dry / f"cinematic_p{ps['no']}.xml").write_text(ps["campath_xml"], encoding="utf-8")
                (dry / f"{CINE_CFG}.cfg").write_text(cine_cfg_text(dry / f"cinematic_p{ps['no']}.xml"))
            if ps.get("head_js"):
                head_js_path(dry, ps["no"]).write_text(ps["head_js"], encoding="utf-8")
        log(f"[dry run] wrote {dry / (CFG_NAME + '.cfg')}")
        log(plan["cfg_text"])
        log("HLAE custom loader settings:")
        log(f"  HookDLL     : {hook}\n  ProgramPath : {cs2_exe}\n  CommandLine : {cmdline}")
        return None
    return execute_job(plan, log, should_stop, progress)


# --------------------------------------------------------------------- CLI

def cmd_record(args):
    cfg = load_config()
    sel = json.loads(Path(args.selection).read_text())
    for i, c in enumerate(sel["clips"]):  # older selection files: player data at the top level
        c.setdefault("id", f"c{i + 1}")
        c.setdefault("steamid", sel.get("steamid"))
        c.setdefault("player", sel.get("player", "player"))
    try:
        run_job(sel, cfg, sel.get("style"), print, dry_run=args.dry_run)
    except RuntimeError as e:
        sys.exit(str(e))


def cmd_finalize(args):
    try:
        finalize(Path(args.folder), load_config(), print)
    except RuntimeError as e:
        sys.exit(str(e))


def main():
    ap = argparse.ArgumentParser(description="Record CS2 highlight clips via HLAE.")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("record", help="record a selection.json")
    r.add_argument("selection")
    r.add_argument("--dry-run", action="store_true", help="only generate the .cfg and print it")
    r.set_defaults(func=cmd_record)
    f = sub.add_parser("finalize", help="mux + join the takes in a recording folder")
    f.add_argument("folder")
    f.set_defaults(func=cmd_finalize)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
