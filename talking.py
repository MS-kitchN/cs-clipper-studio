"""
cs-clipper Studio - "who is talking" list (original design, written for this project).

CS2 shows a small list of the players who are talking. HLAE's recordings do not contain it, so this module draws
its own: the demo stores every voice packet with the tick and the speaker, so we know exactly who talks when.

  1. read_speech()  -> {steamid: [(first tick, last tick), ...]}   (voice packets merged into "talking from .. to ..")
  2. rows_at()      -> who is talking at one tick, in the order they started
  3. draw()         -> a small transparent picture of the list
  4. write_layer()  -> a short transparent video of the list for one clip, laid over the clip by FFmpeg (recorder.py)

Needs a demo that contains voice (some FACEIT demos; Valve matchmaking demos have none) and demoparser2's parse_voice().
"""
from __future__ import annotations

import bisect
import subprocess
from pathlib import Path

import input_overlay

POSITIONS = {
    "left": "Left side, above the HUD (like CS2)",
    "bottom-left": "Bottom left corner",
    "top-left": "Top left",
    "top-right": "Top right",
    "bottom-right": "Bottom right",
}
TEAM_COLORS = {2: (234, 179, 74), 3: (106, 168, 255)}       # T, CT
LAYER_FPS = 30                                               # the list changes slowly, 30 pictures a second is plenty
HOLD_SECONDS = 0.35                                          # the name stays a moment after the last voice packet


def default_options() -> dict:
    return {"on": False, "position": "left", "scale": 100, "opacity": 90, "rows": 5,
            "team_colors": True, "only_audible": True}


def clean(opts: dict | None) -> dict:
    o = {**default_options(), **(opts or {})}
    o["position"] = o["position"] if o["position"] in POSITIONS else "left"
    o["scale"] = min(250, max(50, float(o["scale"])))
    o["opacity"] = min(100, max(20, float(o["opacity"])))
    o["rows"] = int(min(10, max(1, float(o["rows"]))))
    return o


# ---------------------------------------------------------------- reading the demo
def read_speech(demo: str, tickrate: int = 64) -> dict[str, list[tuple[int, int]]]:
    """Who talks when. Voice packets come every tick or two while someone speaks; packets closer together than
    HOLD_SECONDS are joined into one stretch."""
    from demoparser2 import DemoParser

    packets = DemoParser(demo).parse_voice()
    if isinstance(packets, dict):                 # an older demoparser2: no ticks, so no timing
        raise RuntimeError("this demoparser2 version does not give voice timing")
    ticks: dict[str, list[int]] = {}
    for p in packets:
        ticks.setdefault(str(p["steamid"]), []).append(int(p["tick"]))
    gap = int(HOLD_SECONDS * tickrate)
    out = {}
    for sid, ts in ticks.items():
        ts.sort()
        runs, a, b = [], ts[0], ts[0]
        for t in ts[1:]:
            if t - b > gap:
                runs.append((a, b + gap))
                a = t
            b = t
        runs.append((a, b + gap))
        out[sid] = runs
    return out


def read_names(demo: str) -> dict[str, str]:
    from demoparser2 import DemoParser

    df = DemoParser(demo).parse_player_info()
    return {str(s): str(n) for s, n in zip(df["steamid"], df["name"])}


def team_map(clip: dict) -> dict:
    """{steamid: 2 | 3} for the clip (JSON stores the numbers as text)."""
    return {str(s): int(t) for s, t in (clip.get("teams") or {}).items()}


def audible_set(clip: dict, opts: dict, voices_on: bool, mode: str) -> set[str] | None:
    """Whose names may appear: everyone, or only the players whose voice is actually played in the video."""
    if not (opts.get("only_audible") and voices_on) or mode not in ("team", "enemy", "player"):
        return None
    if mode == "player":
        return {str(clip["steamid"])}
    key = "steam_mine" if mode == "team" else "steam_enemy"
    return set(map(str, clip[key])) if clip.get(key) else None


def rows_at(speech: dict, tick: int, show: set[str] | None, limit: int) -> list[tuple[str, int]]:
    """[(steamid, first tick of this stretch)] of the players talking at `tick`, oldest first, at most `limit` (the newest)."""
    now = []
    for sid, runs in speech.items():
        if show is not None and sid not in show:
            continue
        i = bisect.bisect_right(runs, (tick, 1 << 60)) - 1
        if i >= 0 and runs[i][0] <= tick <= runs[i][1]:
            now.append((sid, runs[i][0]))
    now.sort(key=lambda r: (r[1], r[0]))
    return now[-limit:]


# ---------------------------------------------------------------- drawing
def _metrics(opts: dict, height: int) -> dict:
    k = (height / 1080) * float(opts["scale"]) / 100
    rh = max(18, int(round(34 * k)))
    return {"k": k, "rh": rh, "gap": max(3, rh // 6), "w": int(round(300 * k))}


def canvas_size(opts: dict, height: int) -> tuple[int, int]:
    m = _metrics(opts, height)
    return m["w"], opts["rows"] * m["rh"] + (opts["rows"] - 1) * m["gap"]


def draw(rows: list[tuple[str, int | None, int]], opts: dict, height: int):
    """RGBA picture of the list. rows = [(name, team, phase)] oldest first; phase 0..2 animates the speaker waves."""
    from PIL import Image, ImageDraw

    o = clean(opts)
    m = _metrics(o, height)
    rh, gap, w = m["rh"], m["gap"], m["w"]
    cw, ch = canvas_size(o, height)
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    a = o["opacity"] / 100
    font = input_overlay._font(int(rh * 0.48))
    up = o["position"] in ("left", "bottom-left", "bottom-right")      # lists at the bottom grow upwards
    for i, (name, team, phase) in enumerate(rows[-o["rows"]:]):
        slot = (len(rows[-o["rows"]:]) - 1 - i) if up else i
        y = ch - rh - slot * (rh + gap) if up else slot * (rh + gap)
        label = name if len(name) <= 20 else name[:19] + "\u2026"
        tw = d.textlength(label, font=font)
        pw = min(w, int(rh * 1.3 + tw + rh * 0.5))
        d.rounded_rectangle([0, y, pw, y + rh], rh // 3, fill=(12, 14, 20, int(215 * a)))
        col = TEAM_COLORS.get(team) if o["team_colors"] else None
        if col:
            d.rounded_rectangle([0, y, max(3, rh // 8), y + rh], 2, fill=(*col, int(255 * a)))
        _speaker(d, rh * 0.5 + 4, y + rh / 2, rh * 0.5, phase, (*(col or (255, 255, 255)), int(255 * a)))
        d.text((rh * 1.22, y + (rh - font.size) / 2 - rh * 0.04), label, font=font, fill=(240, 242, 246, int(255 * a)))
    return im


def _speaker(d, cx: float, cy: float, s: float, phase: int, fill):
    """A small loudspeaker with 0-3 sound waves."""
    u = s * 0.34
    d.polygon([(cx - 1.4 * u, cy - 0.55 * u), (cx - 0.5 * u, cy - 0.55 * u), (cx + 0.5 * u, cy - 1.3 * u),
               (cx + 0.5 * u, cy + 1.3 * u), (cx - 0.5 * u, cy + 0.55 * u), (cx - 1.4 * u, cy + 0.55 * u)], fill=fill)
    for n in range(1, phase + 2):
        r = u * (0.9 + 0.75 * n)
        d.arc([cx + 0.2 * u - r * 0.6, cy - r, cx + 0.2 * u + r * 0.6 + u * 0.3, cy + r], -50, 50, fill=fill, width=max(2, int(s * 0.1)))


def preview(opts: dict, height: int = 1080):
    """For the settings dialog: three made-up speakers on a dark scene."""
    from PIL import Image

    o = clean(opts)
    cw, ch = canvas_size(o, height)
    rows = [("Nordikk_", 3, 0), ("kitchN", 2, 1), ("Sbka_bhai", 3, 2)]
    return draw(rows, o, height), (cw, ch)


# ---------------------------------------------------------------- the layer laid over a clip
def xy_expr(opts: dict) -> str:
    """FFmpeg overlay x:y for the list (fractions of the video height as margins)."""
    pos = clean(opts)["position"]
    m = "main_h*0.03"
    x = f"main_w-overlay_w-{m}" if pos.endswith("right") else m
    if pos == "left":
        y = "main_h*0.74-overlay_h"
    elif pos.startswith("top"):
        y = m
    else:
        y = f"main_h-overlay_h-{m}"
    return f"x={x}:y={y}"


def write_layer(ffmpeg: str, out: Path, speech: dict, show: set[str] | None, names: dict, teams: dict,
                first_tick: int, seconds: float, opts: dict, height: int, tickrate: int = 64) -> Path | None:
    """Transparent video of the list for one clip (None when nobody talks during it)."""
    o = clean(opts)
    frames = int(seconds * LAYER_FPS) + 2
    cw, ch = canvas_size(o, height)
    cache: dict = {}
    seq, any_row = [], False
    for n in range(frames):
        tick = first_tick + int(n * tickrate / LAYER_FPS)
        rows = rows_at(speech, tick, show, o["rows"])
        any_row = any_row or bool(rows)
        phase = (n // 5) % 3                                   # waves change about 6 times a second
        seq.append((tuple((names.get(s, "player"), teams.get(s), phase) for s, _t in rows)))
    if not any_row:
        return None
    cmd = [ffmpeg, "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cw}x{ch}", "-framerate", str(LAYER_FPS), "-i", "pipe:0",
           "-c:v", "qtrle", "-pix_fmt", "argb", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        for rows in seq:
            raw = cache.get(rows)
            if raw is None:
                raw = cache[rows] = draw(list(rows), o, height).tobytes()
            p.stdin.write(raw)
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            p.stdin.close()
        except OSError:
            pass
    return out if p.wait() == 0 else None
