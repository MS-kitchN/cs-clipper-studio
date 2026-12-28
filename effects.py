"""
effects.py - the "Visual" and "Camera" features.

Two kinds of effects live here:

  1. IN-GAME   console commands that are written into the CS2 script (weapon bob, viewmodel,
               TrueView, your own extra commands).  See CONSOLE TABLE below: if Valve renames a
               command, fix it in that one place.
  2. POST      FFmpeg filters applied after recording (motion blur, color grading, world tints,
               edge blur "fake DOF", input overlay).  These are exact: what the preview shows
               in the app is produced by the very same FFmpeg filters.

Every number in `style` is optional; a neutral value means "do nothing".
"""

import io
import math
import subprocess
from pathlib import Path

import weather

HERE = Path(__file__).resolve().parent

# ====================================================================== CONSOLE TABLE
# name used by the app -> (CS2 command, value for 100 % / the game's default)
BOB_CVARS = {
    "vert":  ("cl_bobamt_vert", 0.25),
    "lat":   ("cl_bobamt_lat", 0.40),
    "cycle": ("cl_bobcycle", 0.98),
    "lower": ("cl_bob_lower_amt", 21),
}
NEW_BOB_CVAR = "cl_usenewbob"
RECOIL_CVAR = "viewmodel_recoil"
VIEWMODEL_CVARS = {"fov": "viewmodel_fov", "x": "viewmodel_offset_x", "y": "viewmodel_offset_y", "z": "viewmodel_offset_z"}
TRUEVIEW_COMMAND = "cl_demo_predict 2"   # TrueView: the demo shows what the player really saw


# the scope setting of the game (Settings > Game > Sniper Sights > Show Scoped Sniper Rifle Inaccuracy = No)
CLASSIC_SCOPE_COMMAND = "cl_sniper_show_inaccuracy 0"


def default_camera() -> dict:
    return {
        "bob_on": False, "bob_strength": 100, "bob_cycle": 0.98, "bob_lower": 21, "new_bob": True,
        "recoil": True,
        "vm_on": False, "vm_fov": 68, "vm_x": 0.0, "vm_y": 0.0, "vm_z": 0.0,
        "vm_hand": "default",                 # default (leave the game as is) | right | left  (cl_prefer_lefthanded)
        "tracers": "default",                 # default (leave the game as is) | on | off   (r_drawtracers_firstperson)
        "classic_scope": False,               # old plain AWP/scout scope: hides the newer inaccuracy lines (cl_sniper_show_inaccuracy 0)
    }


def console_commands(style: dict) -> list[str]:
    """In-game commands for the style (run once before the first clip)."""
    cam = {**default_camera(), **(style.get("camera") or {})}
    cmds: list[str] = []
    if style.get("trueview"):
        cmds.append(TRUEVIEW_COMMAND)
    if cam["bob_on"]:
        s = max(0.0, float(cam["bob_strength"]) / 100.0)
        cmds.append(f"{BOB_CVARS['vert'][0]} {BOB_CVARS['vert'][1] * s:.3f}")
        cmds.append(f"{BOB_CVARS['lat'][0]} {BOB_CVARS['lat'][1] * s:.3f}")
        cmds.append(f"{BOB_CVARS['cycle'][0]} {float(cam['bob_cycle']):.3f}")
        cmds.append(f"{BOB_CVARS['lower'][0]} {float(cam['bob_lower']):g}")
        cmds.append(f"{NEW_BOB_CVAR} {1 if cam['new_bob'] else 0}")
    if not cam["recoil"]:
        cmds.append(f"{RECOIL_CVAR} 0")
    if cam.get("tracers") in ("on", "off"):
        cmds.append(f"r_drawtracers_firstperson {1 if cam['tracers'] == 'on' else 0}")
    if cam.get("classic_scope"):
        cmds.append(CLASSIC_SCOPE_COMMAND)
    if cam.get("vm_hand") in ("right", "left"):
        cmds.append(f"cl_prefer_lefthanded {1 if cam['vm_hand'] == 'left' else 0}")
    if cam["vm_on"]:
        cmds.append(f"{VIEWMODEL_CVARS['fov']} {float(cam['vm_fov']):g}")
        for axis in "xyz":
            cmds.append(f"{VIEWMODEL_CVARS[axis]} {float(cam['vm_' + axis]):g}")
    for line in str(style.get("extra_cmds") or "").replace(";", "\n").splitlines():
        line = line.strip()
        if line and not line.startswith("//"):
            cmds.append(line)
    return cmds


# ====================================================================== COLOR
# All values are -100..100 and add up; 0 = untouched.
#   brightness contrast saturation gamma temperature tint        (basic)
#   sh_r sh_g sh_b / mid_r ... / hi_r ...                       (color balance of shadows/mids/highlights)
#   sharpness vignette grain                                     (0..100)
NEUTRAL = {
    "brightness": 0, "contrast": 0, "saturation": 0, "gamma": 0, "temperature": 0, "tint": 0,
    "sh_r": 0, "sh_g": 0, "sh_b": 0, "mid_r": 0, "mid_g": 0, "mid_b": 0, "hi_r": 0, "hi_g": 0, "hi_b": 0,
    "sharpness": 0, "vignette": 0, "grain": 0,
}

GRADE_PRESETS = {
    "none":      ("None", {}),
    "natural":   ("Natural pop", {"contrast": 8, "saturation": 10, "sharpness": 12}),
    "cinematic": ("Cinematic", {"contrast": 18, "saturation": -8, "temperature": 6, "sh_b": 10, "hi_r": 6, "hi_b": -6, "vignette": 25, "sharpness": 8}),
    "warm":      ("Warm", {"temperature": 30, "saturation": 6, "contrast": 4, "brightness": 2}),
    "cool":      ("Cool", {"temperature": -30, "saturation": 2, "contrast": 4}),
    "vivid":     ("Vivid", {"saturation": 35, "contrast": 12, "sharpness": 15}),
    "faded":     ("Faded film", {"contrast": -14, "saturation": -22, "brightness": 6, "sh_b": 8, "hi_r": 5, "grain": 25}),
    "punch":     ("High contrast", {"contrast": 30, "saturation": 12, "gamma": -6, "sharpness": 10}),
    "mono":      ("Almost mono", {"saturation": -80, "contrast": 15}),
}

# World tints: a mood for the whole picture (applied to the final frame, HUD included).
WORLD_TINTS = {
    "none":      ("Off", {}),
    "summer":    ("Summer", {"temperature": 38, "saturation": 14, "contrast": 6, "brightness": 3, "hi_r": 5, "hi_b": -6}),
    "winter":    ("Winter", {"temperature": -42, "saturation": -20, "contrast": 5, "brightness": 4, "sh_b": 12, "mid_b": 5}),
    "spring":    ("Spring", {"temperature": 8, "tint": -14, "saturation": 22, "brightness": 4, "gamma": 6}),
    "autumn":    ("Autumn", {"temperature": 32, "tint": 6, "saturation": 12, "contrast": 8, "mid_r": 5, "sh_r": 3, "sh_b": -4}),
    "sunset":    ("Golden hour", {"temperature": 55, "tint": 8, "contrast": 10, "saturation": 10, "vignette": 20}),
    "night":     ("Night", {"temperature": -32, "brightness": -14, "contrast": 12, "saturation": -12, "sh_b": 16, "vignette": 30}),
    "overcast":  ("Overcast", {"saturation": -28, "contrast": -6, "temperature": -8, "brightness": 2}),
}


def default_grade() -> dict:
    return {"preset": "none", "world": "none", "world_strength": 100, "strength": 100, **{k: 0 for k in NEUTRAL}}


def grade_params(style: dict) -> dict:
    """Preset + world tint + manual sliders, added up and scaled by the strength sliders."""
    g = {**default_grade(), **(style.get("grade") or {})}
    out = dict(NEUTRAL)
    k = float(g["strength"]) / 100.0
    for key, val in GRADE_PRESETS.get(g["preset"], GRADE_PRESETS["none"])[1].items():
        out[key] += val * k
    kw = float(g["world_strength"]) / 100.0
    for key, val in WORLD_TINTS.get(g["world"], WORLD_TINTS["none"])[1].items():
        out[key] += val * kw
    for key in NEUTRAL:
        out[key] += float(g.get(key, 0))
    return out


def _c(v, lo=-1.0, hi=1.0):
    return max(lo, min(hi, v))


def grade_filters(style: dict) -> list[str]:
    """FFmpeg filter fragments for the color settings (empty list = nothing to do)."""
    p = grade_params(style)
    f: list[str] = []

    if any(abs(p[k]) > 0.01 for k in ("brightness", "contrast", "saturation", "gamma")):
        f.append(
            "eq=brightness={:.4f}:contrast={:.4f}:saturation={:.4f}:gamma={:.4f}".format(
                _c(p["brightness"] / 100 * 0.25), max(0.1, 1 + p["contrast"] / 100 * 0.6),
                max(0.0, 1 + p["saturation"] / 100), max(0.2, 2 ** (-p["gamma"] / 100))
            )
        )

    t, tint = p["temperature"] / 100.0, p["tint"] / 100.0
    cb = {
        "rs": p["sh_r"] / 100 + 0.05 * t, "gs": p["sh_g"] / 100 - 0.03 * tint, "bs": p["sh_b"] / 100 - 0.05 * t,
        "rm": p["mid_r"] / 100 + 0.12 * t, "gm": p["mid_g"] / 100 - 0.10 * tint, "bm": p["mid_b"] / 100 - 0.12 * t,
        "rh": p["hi_r"] / 100 + 0.07 * t, "gh": p["hi_g"] / 100 - 0.05 * tint, "bh": p["hi_b"] / 100 - 0.07 * t,
    }
    if any(abs(v) > 0.002 for v in cb.values()):
        f.append("colorbalance=" + ":".join(f"{k}={_c(v):.4f}" for k, v in cb.items()))

    if p["sharpness"] > 0.5:
        f.append(f"unsharp=5:5:{_c(p['sharpness'] / 100 * 1.4, 0, 2):.3f}:5:5:0")
    if p["vignette"] > 0.5:
        # FFmpeg's "angle" is the lens angle: bigger = darker corners (default PI/5 is already clearly visible)
        angle = 0.12 + _c(p["vignette"] / 100, 0, 1) * 0.75
        f.append(f"vignette=angle={angle:.4f}:eval=init")
    if p["grain"] > 0.5:
        f.append(f"noise=alls={int(_c(p['grain'], 0, 100) / 100 * 22)}:allf=t")
    return f


# ====================================================================== DOF (edge blur)

def default_dof() -> dict:
    return {"on": False, "strength": 40, "focus": 55}


def dof_params(style: dict):
    d = {**default_dof(), **(style.get("dof") or {})}
    return bool(d["on"]), float(d["strength"]), float(d["focus"])


def write_dof_mask(path: Path, width: int, height: int, focus: float) -> None:
    """White at the edges, black in the sharp centre (used as the alpha of the blurred layer)."""
    import numpy as np
    from PIL import Image

    w, h = max(16, width // 4), max(16, height // 4)       # small: it is smooth anyway, FFmpeg scales it
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    r0 = 0.20 + 0.65 * focus / 100.0
    m = np.clip((d - r0) / 0.55, 0, 1)
    m = m * m * (3 - 2 * m)
    Image.fromarray((m * 255).astype("uint8"), "L").save(path)


# ====================================================================== filter graph

def blur_factor(style: dict, fps: int) -> int:
    """How many frames are recorded per final frame (1 = no motion blur)."""
    mb = int(style.get("motion_blur") or 0)
    if mb <= 0:
        return 1
    return max(2, round(mb / max(1, fps)))


def stretch_on(style: dict) -> bool:
    """True when the "Stretch 4:3" option is ticked."""
    return bool(style.get("stretch43"))


def _even(x: float) -> int:
    return (round(x) // 2) * 2


def sizes(style: dict) -> tuple[tuple[int, int], tuple[int, int]]:
    """((render_w, render_h), (out_w, out_h)): what CS2 draws at, and the size of the finished video.

    Without stretching both are the chosen width x height. With "Stretch 4:3" CS2 always draws 4:3:
      - a wide size (1920x1080): CS2 draws 1440x1080, the video is stretched to 1920x1080
      - a 4:3 size (1440x1080):  CS2 draws 1440x1080, the video is stretched to 1920x1080 (height x 16/9)
    """
    w, h = int(style["width"]), int(style["height"])
    if not stretch_on(style):
        return (w, h), (w, h)
    if w / h > 1.4:
        return (_even(h * 4 / 3), h), (w, h)
    return (w, h), (_even(h * 16 / 9), h)


def render_size(style: dict) -> tuple[int, int]:
    return sizes(style)[0]


def output_size(style: dict) -> tuple[int, int]:
    return sizes(style)[1]


def needs_post(style: dict) -> bool:
    return bool(
        stretch_on(style)
        or blur_factor(style, int(style.get("fps", 60))) > 1
        or grade_filters(style)
        or dof_params(style)[0]
        or (style.get("inputs") or {}).get("on")
        or (style.get("talking") or {}).get("on")
        or weather.active(style.get("weather"))
    )


def build_filter_graph(style: dict, width: int, height: int, fps: int,
                       mask_index: int | None = None, overlay_index: int | None = None,
                       overlay_xy: str = "0:0", with_blur: bool = True, weather_index: int | None = None,
                       talk_index: int | None = None, talk_xy: str = "x=0:y=0", blur_fps: int | None = None,
                       head: list[str] | None = None, src: str = "[0:v]", looks: list[str] | None = None):
    """
    Returns (filter_complex, "[vout]") for input 0 = the recording. Returns (None, None) when
    nothing needs filtering. Extra inputs: mask_index (DOF mask image), overlay_index (input overlay).
    From moments.py: head + src = filter parts that come first and the name of their result, looks = color filters for a part of the clip.
    fps is higher than the video's (blur_fps) when a part of the clip is slowed down afterwards.
    """
    chain: list[str] = []
    if stretch_on(style):                  # 4:3 recording -> output size (non-uniform scale = the stretched look)
        chain.append(f"scale={width}:{height}:flags=lanczos,setsar=1")
    n = blur_factor(style, blur_fps or fps) if with_blur else 1
    if n > 1:
        chain += [f"tmix=frames={n}", f"fps={fps}"]
    chain += grade_filters(style) + (looks or [])
    on, strength, _focus = dof_params(style)

    parts: list[str] = list(head or [])
    cur = src
    if chain:
        parts.append(f"{cur}{','.join(chain)}[g]")
        cur = "[g]"
    if on and mask_index is not None:
        sigma = max(1.0, strength / 100 * 16 * height / 1080)
        parts.append(f"{cur}split[da][db]")
        parts.append(f"[db]gblur=sigma={sigma:.2f}:steps=2[dbl]")
        parts.append(f"[{mask_index}:v]scale={width}:{height},format=gray[dm]")
        parts.append("[dbl][dm]alphamerge[dba]")
        parts.append("[da][dba]overlay=format=auto:shortest=1[d]")
        cur = "[d]"
    if weather_index is not None:                  # falling snow / rain / fog / lightning (weather.py), under the key overlay
        parts.append(f"[{weather_index}:v]scale={width}:{height}:flags=bicubic,format=rgba[wx]")
        parts.append(f"{cur}[wx]overlay=0:0:format=auto:shortest=1[w]")
        cur = "[w]"
    if talk_index is not None:                     # "who is talking" list (talking.py), laid over the finished picture
        parts.append(f"[{talk_index}:v]format=rgba[tk]")
        parts.append(f"{cur}[tk]overlay={talk_xy}:format=auto:shortest=1[t]")
        cur = "[t]"
    if overlay_index is not None:
        parts.append(f"{cur}[{overlay_index}:v]overlay={overlay_xy}:format=auto:shortest=1[o]")
        cur = "[o]"
    if not parts:
        return None, None
    parts.append(f"{cur}null[vout]")
    return ";".join(parts), "[vout]"


# ====================================================================== preview image

def sample_scene(width=960, height=540):
    """A made-up desert-town scene with sky, sand, foliage and skin tones, for judging color settings."""
    from PIL import Image, ImageDraw, ImageFilter

    im = Image.new("RGB", (width, height))
    d = ImageDraw.Draw(im)
    for y in range(height):                                     # sky
        t = y / height
        d.line([(0, y), (width, y)], fill=(int(90 + 120 * t), int(150 + 80 * t), int(235 - 20 * t)))
    d.polygon([(0, height * .62), (width * .12, height * .38), (width * .4, height * .38), (width * .46, height * .62)], fill=(214, 178, 120))
    d.polygon([(width * .46, height * .62), (width * .5, height * .30), (width * .86, height * .30), (width, height * .62)], fill=(196, 150, 96))
    d.rectangle([width * .56, height * .33, width * .64, height * .46], fill=(70, 52, 40))   # window
    d.rectangle([width * .70, height * .33, width * .78, height * .46], fill=(70, 52, 40))
    d.ellipse([width * .05, height * .20, width * .30, height * .50], fill=(60, 140, 70))      # tree
    d.ellipse([width * .12, height * .12, width * .34, height * .40], fill=(80, 165, 85))
    d.rectangle([0, height * .62, width, height], fill=(168, 150, 128))                       # ground
    for i in range(7):
        d.line([(i * width / 6, height), (width * (.3 + i * .07), height * .62)], fill=(140, 124, 106), width=3)
    d.rectangle([width * .60, height * .60, width * .76, height * .78], fill=(176, 64, 48))     # crate
    d.rectangle([width * .62, height * .63, width * .74, height * .66], fill=(224, 196, 150))
    d.ellipse([width * .22, height * .66, width * .30, height * .78], fill=(66, 104, 190))      # blue ball
    d.ellipse([width * .84, height * .66, width * .92, height * .80], fill=(232, 70, 124))      # pink ball
    d.ellipse([width * .44, height * .50, width * .52, height * .66], fill=(224, 172, 140))     # skin tone
    d.rectangle([0, height * .90, width, height], fill=(60, 60, 64))
    return im.filter(ImageFilter.GaussianBlur(0.6))


def preview_png(style: dict, ffmpeg: str, width=960, height=540, source: str | None = None) -> bytes:
    """Run the app's color / edge-blur filters over a sample picture and return a PNG."""
    from PIL import Image
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="csc_prev_"))
    try:
        if source and Path(source).is_file():
            from PIL import ImageOps
            im = ImageOps.fit(Image.open(source).convert("RGB"), (width, height), Image.LANCZOS)   # cover + centre crop
        else:
            im = sample_scene(width, height)
        src = tmp / "in.png"
        im.save(src)
        mask = None
        if dof_params(style)[0]:
            mask = tmp / "mask.png"
            write_dof_mask(mask, width, height, dof_params(style)[2])
        graph, label = build_filter_graph(style, width, height, 1, mask_index=1 if mask else None, with_blur=False)
        out = tmp / "out.png"
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(src)]
        if mask:
            cmd += ["-i", str(mask)]
        if graph:
            cmd += ["-filter_complex", graph, "-map", label]
        cmd += ["-frames:v", "1", str(out)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-600:])
        return out.read_bytes()
    finally:
        for f in tmp.glob("*"):
            f.unlink(missing_ok=True)
        tmp.rmdir()
