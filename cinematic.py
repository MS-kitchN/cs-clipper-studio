"""
cs-clipper Studio - cinematic camera shots (original design, written for this project).

What it does
  A normal clip is recorded from the player's eyes. A cinematic shot instead flies the camera around the player
  (low hero angle, orbit, crane ...) for a few seconds, using HLAE's camera path (mirv_campath).

How it works (three small steps, each easy to change)
  1. read_track()   reads where the player was (X, Y, Z, yaw) and the game clock from the demo.
  2. SHOTS[...]     every shot is one small function: for a moment `u` (0 -> 1) it returns where the camera is
                    and what it looks at. Add your own shot by adding one function + one line in SHOTS.
  3. campath_xml()  writes the keyframes as an HLAE camera-path file; recorder.py loads it with mirv_campath and
                    switches the camera path on/off at the right ticks.

Units: Source units for positions, degrees for angles, seconds of the demo's game clock for time.
Camera path files: <campath><points><p t x y z fov rx ry rz/></points></campath>
   rx = roll, ry = pitch, rz = yaw (as used by other tools that write HLAE camera paths).
Not tested in the game yet - see the README ("Not tested yet").
"""
from __future__ import annotations

import math
from xml.sax.saxutils import quoteattr

STEP_TICKS = 8            # one keyframe every 8 ticks (0.125 s at 64 tick); the path interpolates between them
CUT_GAP = 0.004           # a hard cut jumps over this many seconds (about a quarter of a frame at 60 fps)
GUARD_SECONDS = 1 / 64    # extra key one tick before/after the shot so the camera eases in/out
EYE = 64.0                # eye height above the player's feet (standing), Source units
HEAD = 58.0               # the point the camera looks at (upper chest / head)

WHERE = {
    "start": "First seconds of the clip",
    "end": "Last seconds of the clip",
    "first_kill": "Around the first kill",
    "last_kill": "Around the last kill",
    "whole": "Whole clip",
}


# ---------------------------------------------------------------- small maths helpers
def ease(u: float) -> float:
    """Smooth start and end (smoothstep)."""
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def unit(yaw_deg: float) -> tuple[float, float]:
    r = math.radians(yaw_deg)
    return math.cos(r), math.sin(r)


def look_at(cam: tuple[float, float, float], target: tuple[float, float, float]) -> tuple[float, float]:
    """(pitch, yaw) in degrees so a camera at `cam` looks at `target`. Source: positive pitch looks DOWN."""
    dx, dy, dz = target[0] - cam[0], target[1] - cam[1], target[2] - cam[2]
    return -math.degrees(math.atan2(dz, math.hypot(dx, dy))), math.degrees(math.atan2(dy, dx))


def at(p: dict, yaw: float, forward: float = 0.0, right: float = 0.0, up: float = 0.0) -> tuple[float, float, float]:
    """A point relative to the player: `forward` along where he looks, `right` to his right, `up` above his feet."""
    fx, fy = unit(yaw)
    rx, ry = unit(yaw - 90)
    return p["x"] + fx * forward + rx * right, p["y"] + fy * forward + ry * right, p["z"] + up


# ---------------------------------------------------------------- the shots
# A shot gets: p = the player right now {x, y, z, yaw}, u = progress 0..1 (already eased), k = distance scale,
# y0 = the player's yaw at the start of the shot. It returns (camera position, look-at point, fov).
def shot_hero(p, u, k, y0, q=None):
    """Low angle in front of the player, slowly pushing in. Wide lens, looks up at the face."""
    cam = at(p, p["yaw"], forward=lerp(130, 85, u) * k, right=lerp(26, 14, u) * k, up=lerp(10, 30, u))
    return cam, at(p, p["yaw"], up=HEAD + 4), lerp(108, 96, u)


def shot_orbit(p, u, k, y0, q=None):
    """Starts behind the player and swings around him while following his movement."""
    a = y0 + 180 + 140 * u                      # direction from the player to the camera
    cx, cy = unit(a)
    d = 135 * k
    cam = (p["x"] + cx * d, p["y"] + cy * d, p["z"] + lerp(70, 55, u))
    return cam, (p["x"], p["y"], p["z"] + HEAD), 90


def shot_reveal(p, u, k, y0, q=None):
    """Starts close on the face and pulls back and up to show the whole player."""
    cam = at(p, p["yaw"], forward=lerp(48, 210, u) * k, right=lerp(6, 40, u) * k, up=lerp(EYE, 100, u))
    return cam, at(p, p["yaw"], up=lerp(HEAD + 6, HEAD - 6, u)), lerp(68, 100, u)


def shot_chase(p, u, k, y0, q=None):
    """Behind and above the player, looking where he looks (a classic third-person follow shot)."""
    cam = at(p, p["yaw"], forward=-lerp(125, 105, u) * k, right=0, up=lerp(88, 80, u))
    return cam, at(p, p["yaw"], forward=260, up=EYE - 4), 96


def shot_shoulder(p, u, k, y0, q=None):
    """Close over the right shoulder, looking down his line of sight."""
    cam = at(p, p["yaw"], forward=-lerp(62, 48, u) * k, right=lerp(34, 30, u) * k, up=lerp(EYE + 10, EYE + 6, u))
    return cam, at(p, p["yaw"], forward=300, up=EYE - 6), lerp(88, 80, u)


def shot_side(p, u, k, y0, q=None):
    """Profile tracking shot from the player's left side; the camera glides ahead of him."""
    cam = at(p, p["yaw"], forward=lerp(-40, 55, u) * k, right=-150 * k, up=lerp(46, 58, u))
    return cam, at(p, p["yaw"], forward=10, up=HEAD - 6), 82


def shot_crane(p, u, k, y0, q=None):
    """Rises from low behind the player to a high view looking down on him."""
    cam = at(p, y0, forward=-lerp(80, 170, u) * k, right=lerp(20, 0, u) * k, up=lerp(24, 270, u))
    return cam, (p["x"], p["y"], p["z"] + lerp(HEAD, 10, u)), lerp(95, 70, u)


def shot_pov_out(p, u, k, y0, q=None):
    """Starts exactly at his eyes, looking where he looks, then pulls back and up into a chase view."""
    cam = at(p, p["yaw"], forward=-lerp(0, 150, u) * k, up=lerp(EYE, 92, u))
    return cam, at(p, p["yaw"], forward=lerp(500, 0, u), up=lerp(EYE, HEAD, u)), lerp(90, 96, u)


def shot_dolly_zoom(p, u, k, y0, q=None):
    """Vertigo effect: the camera backs away while the lens zooms in, so the player keeps his size and the world stretches."""
    d0 = 70 * k
    d = lerp(70, 230, u) * k
    fov = 2 * math.degrees(math.atan(d0 * math.tan(math.radians(50)) / d))
    return at(p, p["yaw"], forward=d, up=EYE + 4), at(p, p["yaw"], up=HEAD + 4), fov


def shot_spin(p, u, k, y0, q=None):
    """A full 360 degree circle around the player, close and slightly low."""
    a = y0 + 180 + 360 * u
    cx, cy = unit(a)
    d = 120 * k
    return (p["x"] + cx * d, p["y"] + cy * d, p["z"] + lerp(55, 75, u)), (p["x"], p["y"], p["z"] + HEAD), 85


def shot_spiral(p, u, k, y0, q=None):
    """Circles the player while rising and drifting outwards, ending high above him."""
    a = y0 + 180 + 270 * u
    cx, cy = unit(a)
    d = lerp(110, 210, u) * k
    return (p["x"] + cx * d, p["y"] + cy * d, p["z"] + lerp(30, 230, u)), (p["x"], p["y"], p["z"] + lerp(HEAD, 20, u)), lerp(90, 78, u)


def shot_topdown(p, u, k, y0, q=None):
    """Straight above the player, looking down, slowly descending while he runs."""
    return at(p, p["yaw"], forward=-15, up=lerp(430, 280, u) * k), at(p, p["yaw"], forward=25, up=0), 78


def shot_flyby(p, u, k, y0, q=None):
    """Starts far ahead on his right, whips past him and ends close beside him."""
    e = u * u * (3 - 2 * u)
    cam = at(p, p["yaw"], forward=lerp(330, -110, e) * k, right=lerp(170, 65, u) * k, up=lerp(50, 72, u))
    return cam, at(p, p["yaw"], up=HEAD), lerp(68, 100, u)


def shot_portrait(p, u, k, y0, q=None):
    """Tight telephoto close-up of his face with a tiny sideways drift."""
    return at(p, p["yaw"], forward=lerp(165, 145, u) * k, right=lerp(18, -18, u) * k, up=EYE - 2), at(p, p["yaw"], up=EYE - 2), 38


def shot_skim(p, u, k, y0, q=None):
    """Ground level behind and beside him, wide lens, looking along the floor past his feet."""
    return at(p, p["yaw"], forward=-lerp(130, 90, u) * k, right=lerp(45, -45, u) * k, up=8), at(p, p["yaw"], forward=140, up=38), 106


def shot_drone(p, u, k, y0, q=None):
    """High and wide, slowly circling like a drone looking down on him."""
    a = y0 + 180 + 100 * u
    cx, cy = unit(a)
    d = 270 * k
    return (p["x"] + cx * d, p["y"] + cy * d, p["z"] + 230), (p["x"], p["y"], p["z"] + HEAD - 10), 75


def shot_sweep(p, u, k, y0, q=None):
    """Sweeps across the front of the player (55 degrees left to 55 degrees right), low and close."""
    a = p["yaw"] + lerp(-55, 55, u)
    cx, cy = unit(a)
    d = lerp(150, 120, u) * k
    return (p["x"] + cx * d, p["y"] + cy * d, p["z"] + lerp(30, 45, u)), (p["x"], p["y"], p["z"] + HEAD), 90


def shot_killcam(p, u, k, y0, q=None):
    """The kill from behind the victim: the camera stands behind the player who was killed and looks at the killer."""
    dx, dy = p["x"] - q["x"], p["y"] - q["y"]
    n = math.hypot(dx, dy) or 1.0
    d = lerp(120, 80, u) * k
    cam = (q["x"] - dx / n * d, q["y"] - dy / n * d, q["z"] + 70)
    return cam, (p["x"], p["y"], p["z"] + HEAD), lerp(82, 70, u)


# "Front follow" shots: the camera hangs in FRONT of the player at a fixed distance, turns with his view and lags a little
# behind it, so every strafe, stop and crouch makes the picture sway. keyframes() adds p["lag"] / p["lag2"] (his yaw, slowly
# and quickly smoothed), p["side"] (sideways speed), p["el"] (seconds since the shot began) and p["duck"] (0 standing, 1 crouched).
def _sway(p, amount=1.0):
    """Roll in degrees: leans with his sideways speed and with how far his view has swung ahead of the camera."""
    lean = -max(-12.0, min(12.0, p.get("side", 0.0) * 0.035))
    swing = max(-10.0, min(10.0, (p["yaw"] - p.get("lag", p["yaw"])) * 0.25))
    return amount * (lean + swing + 7.0 * math.sin(2 * math.pi * p.get("el", 0.0) / 2.3))


def shot_front_sway(p, u, k, y0, q=None):
    """Low camera in front of him, looking up, wide lens, tilting and swaying with his movement."""
    yaw = p.get("lag", p["yaw"])
    cam = at(p, yaw, forward=lerp(170, 150, u) * k, up=22 - 8 * p.get("duck", 0.0))
    return cam, (p["x"], p["y"], p["z"] + HEAD - 6 - 14 * p.get("duck", 0.0)), 100, _sway(p)


def shot_head_follow(p, u, k, y0, q=None):
    """Tight head-and-shoulders shot from the front at a fixed distance. It follows his head, so crouching drops it."""
    yaw = p.get("lag2", p["yaw"])
    head = EYE - 18 * p.get("duck", 0.0)
    cam = at(p, yaw, forward=90 * k, up=head - 8)
    return cam, (p["x"], p["y"], p["z"] + head), 80, _sway(p, 0.35)


def shot_front_cut(p, u, k, y0, q=None):
    """The two front-follow shots back to back: low and swaying, then a hard cut to the tight head follow."""
    if u < 0.5:
        return shot_front_sway(p, u * 2, k, y0, q)
    return shot_head_follow(p, (u - 0.5) * 2, k, y0, q)


SWAYS = ("frontsway", "headfollow", "frontcut")      # shots that use _sway(): the page shows the "Sway strength" slider
CUTS = {"frontcut": 0.5}      # shots that jump (not glide) to a new camera position at this point of the shot


# id -> (name, short description, function, default seconds, default place in the clip, needs the victim)
SHOTS = {
    "hero":     ("Hero low angle", "Low camera in front of the player, wide lens, slow push-in.", shot_hero, 3.0, "start", False),
    "pov_out":  ("POV pull-out", "Starts at his eyes, then pulls back into a third-person view.", shot_pov_out, 3.0, "start", False),
    "reveal":   ("Reveal pull-back", "Starts on the face, pulls back and up.", shot_reveal, 3.0, "start", False),
    "portrait": ("Face close-up", "Tight telephoto portrait of his face.", shot_portrait, 3.0, "start", False),
    "dolly":    ("Dolly zoom", "Vertigo effect: backs away while zooming in.", shot_dolly_zoom, 3.0, "start", False),
    "orbit":    ("Orbit", "Swings 140 degrees around the player while he moves.", shot_orbit, 4.0, "end", False),
    "spin":     ("Full spin", "A full 360 degree circle around the player.", shot_spin, 4.0, "last_kill", False),
    "spiral":   ("Spiral rise", "Circles him while rising to a high view.", shot_spiral, 4.0, "end", False),
    "sweep":    ("Front sweep", "Sweeps across his front, low and close.", shot_sweep, 3.0, "last_kill", False),
    "flyby":    ("Fly-by", "Whips past him from far ahead.", shot_flyby, 3.0, "start", False),
    "chase":    ("Chase cam", "Behind and above, following his view.", shot_chase, 4.0, "whole", False),
    "shoulder": ("Over the shoulder", "Close behind his right shoulder.", shot_shoulder, 4.0, "whole", False),
    "side":     ("Side track", "Profile tracking shot from the left.", shot_side, 3.0, "last_kill", False),
    "skim":     ("Ground skim", "Floor level behind him, wide lens.", shot_skim, 4.0, "whole", False),
    "crane":    ("Crane up", "Rises from the ground to a top-down view.", shot_crane, 4.0, "end", False),
    "drone":    ("Drone circle", "High and wide, slowly circling.", shot_drone, 4.0, "end", False),
    "topdown":  ("Top-down follow", "Straight above him, looking down.", shot_topdown, 4.0, "whole", False),
    "frontsway": ("Front sway", "Low camera in front of him, swaying and tilting with his strafes.", shot_front_sway, 3.0, "start", False),
    "headfollow": ("Head follow", "Tight shot from the front at a fixed distance, follows his head and crouches.", shot_head_follow, 3.0, "whole", False),
    "frontcut": ("Front sway, cut to head", "Low swaying front shot, then a cut to the tight head follow.", shot_front_cut, 5.0, "start", False),
    "killcam":  ("Kill cam", "Behind the victim, looking at the killer.", shot_killcam, 3.0, "last_kill", True),
}


def shot_list() -> list[dict]:
    """For the UI."""
    return [{"id": k, "name": v[0], "blurb": v[1], "seconds": v[3], "where": v[4], "victim": v[5], "sway": k in SWAYS} for k, v in SHOTS.items()]


# ---------------------------------------------------------------- windows and tracks
def window(clip: dict, where: str, seconds: float, tickrate: int = 64) -> tuple[int, int]:
    """(first tick, last tick) of the shot inside the clip."""
    s, e = int(clip["start_tick"]), int(clip["end_tick"])
    n = max(1, int(round(seconds * tickrate)))
    if where == "end":
        a, b = e - n, e
    elif where in ("last_kill", "first_kill"):
        last = int(clip.get("last_tick") or max(s, e - 2 * tickrate)) if where == "last_kill" else int(clip.get("first_tick") or s + 2 * tickrate)
        a = last - int(0.3 * n)
        b = a + n
    elif where == "whole":
        a, b = s, e
    else:
        a, b = s, s + n
    a, b = max(s, a), min(e, b)
    if b - a < tickrate // 2:               # never shorter than half a second
        b = min(e, a + tickrate // 2)
        a = max(s, b - tickrate // 2)
    return a, b


def read_track(demo: str, requests: list[tuple[str, int, int]]) -> dict:
    """requests = [(steamid, first tick, last tick)]. Returns {(steamid, first tick, last tick): [sample dicts]}.
    A sample = {tick, t (game clock, seconds), x, y, z, yaw}. One pass through the demo for all shots."""
    from demoparser2 import DemoParser

    wanted = set()
    for _sid, a, b in requests:
        wanted.update(range(a, b + 1, STEP_TICKS))
        wanted.add(b)
    parser, ticks = DemoParser(demo), sorted(wanted)
    try:
        df = parser.parse_ticks(["X", "Y", "Z", "yaw", "game_time", "duck_amount"], ticks=ticks)
        duck = df["duck_amount"].fillna(0.0).astype(float)
    except Exception:                                   # older demoparser2: no crouch information
        df = parser.parse_ticks(["X", "Y", "Z", "yaw", "game_time"], ticks=ticks)
        duck = [0.0] * len(df)
    df["steamid"] = df["steamid"].astype(str)
    rows: dict[str, dict[int, dict]] = {}
    for sid, tick, x, y, z, yaw, gt, d in zip(df["steamid"], df["tick"], df["X"], df["Y"], df["Z"], df["yaw"], df["game_time"], duck):
        rows.setdefault(sid, {})[int(tick)] = {"tick": int(tick), "t": float(gt), "x": float(x), "y": float(y),
                                              "z": float(z), "yaw": float(yaw), "duck": min(1.0, max(0.0, float(d)))}
    out = {}
    for sid, a, b in requests:
        have = rows.get(str(sid), {})
        ticks = sorted(set(range(a, b + 1, STEP_TICKS)) | {b})
        out[(sid, a, b)] = [have[t] for t in ticks if t in have]
    return out


def _smooth_yaw(samples: list[dict]) -> None:
    """Unwrap yaw (no 359 -> 1 jumps) and take the edge off jitter, in place."""
    prev = None
    for s in samples:
        y = s["yaw"]
        if prev is not None:
            while y - prev > 180:
                y -= 360
            while y - prev < -180:
                y += 360
        s["yaw"] = prev = y
    raw = [s["yaw"] for s in samples]
    for i, s in enumerate(samples):
        lo, hi = max(0, i - 1), min(len(raw), i + 2)
        s["yaw"] = sum(raw[lo:hi]) / (hi - lo)


def _motion(samples: list[dict]) -> None:
    """Adds what the front-follow shots need (see the comment above shot_front_sway), in place."""
    t0, lag, lag2 = samples[0]["t"], samples[0]["yaw"], samples[0]["yaw"]
    prev = None
    for s in samples:
        dt = max(1e-3, s["t"] - prev["t"]) if prev else 0.125
        lag += (s["yaw"] - lag) * (1 - math.exp(-dt / 0.45))
        lag2 += (s["yaw"] - lag2) * (1 - math.exp(-dt / 0.12))
        s["lag"], s["lag2"], s["el"] = lag, lag2, s["t"] - t0
        s["duck"] = s.get("duck", 0.0)
        if prev:
            rx, ry = unit(s["yaw"] - 90)
            s["side"] = ((s["x"] - prev["x"]) * rx + (s["y"] - prev["y"]) * ry) / dt
        else:
            s["side"] = 0.0
        prev = s
    if len(samples) > 1:
        samples[0]["side"] = samples[1]["side"]
    side = [s["side"] for s in samples]
    for i, s in enumerate(samples):                     # smooth over three samples, the demo positions are steppy
        lo, hi = max(0, i - 1), min(len(side), i + 2)
        s["side"] = sum(side[lo:hi]) / (hi - lo)


# ---------------------------------------------------------------- keyframes and the HLAE file
OPTION_LIMITS = {"fov": (-40, 40), "height": (-60, 200), "tilt": (-30, 30)}
SWAY_LIMITS = (0, 300)        # percent; 100 = as designed, 0 = level camera
MAX_SWAY = 45.0               # degrees, so a strong sway never turns the picture on its side


def clean_options(cine: dict | None) -> dict:
    """The per-clip tweaks: mirror (flip left/right), fov (lens +/- degrees), height (camera up/down, units),
    tilt (roll in degrees), smooth (ease in and out), sway (strength of the front-follow sway in percent)."""
    c = cine or {}
    out = {"mirror": bool(c.get("mirror")), "smooth": c.get("smooth", True) is not False}
    for k, (lo, hi) in OPTION_LIMITS.items():
        try:
            out[k] = min(hi, max(lo, float(c.get(k) or 0)))
        except (TypeError, ValueError):
            out[k] = 0.0
    try:
        out["sway"] = min(SWAY_LIMITS[1], max(SWAY_LIMITS[0], float(c["sway"])))
    except (KeyError, TypeError, ValueError):
        out["sway"] = 100.0
    return out


def _mirror(cam, tgt, p):
    """Flip camera and look-at point to the other side of the player (left <-> right of his line of sight)."""
    rx, ry = unit(p["yaw"] - 90)
    def flip(pt):
        dx, dy = pt[0] - p["x"], pt[1] - p["y"]
        c = dx * rx + dy * ry
        return (pt[0] - 2 * c * rx, pt[1] - 2 * c * ry, pt[2])
    return flip(cam), flip(tgt)


def keyframes(shot: str, samples: list[dict], distance: float = 1.0, options: dict | None = None, victim: dict | None = None) -> list[dict]:
    """Camera keyframes for one shot. Each key = {t, x, y, z, pitch, yaw, roll, fov}."""
    fn = SHOTS[shot][2]
    o = clean_options(options)
    samples = [dict(s) for s in samples]
    _smooth_yaw(samples)
    _motion(samples)
    y0 = samples[0]["yaw"]
    n = len(samples)
    cut = CUTS.get(shot)
    keys, last_yaw, last_u = [], None, 0.0
    for i, p in enumerate(samples):
        raw = i / (n - 1) if n > 1 else 0.0
        u = ease(raw) if o["smooth"] else raw
        res = fn(p, u, distance, y0, victim)
        cam, tgt, fov = res[:3]
        shot_roll = max(-MAX_SWAY, min(MAX_SWAY, res[3] * o["sway"] / 100)) if len(res) > 3 else 0.0
        if o["mirror"]:
            cam, tgt = _mirror(cam, tgt, p)
            shot_roll = -shot_roll
        cam = (cam[0], cam[1], cam[2] + o["height"])
        pitch, yaw = look_at(cam, tgt)
        if last_yaw is not None:                      # keep the camera from spinning the long way round
            while yaw - last_yaw > 180:
                yaw -= 360
            while yaw - last_yaw < -180:
                yaw += 360
        last_yaw = yaw
        if cut and keys and last_u < cut <= u:          # a hard cut: hold the old view until a hair before the new one
            keys.append(dict(keys[-1], t=p["t"] - CUT_GAP))
        last_u = u
        keys.append({"t": p["t"], "x": cam[0], "y": cam[1], "z": cam[2], "pitch": pitch, "yaw": yaw, "roll": o["tilt"] + shot_roll,
                     "fov": min(150.0, max(20.0, fov + o["fov"]))})
    first, last = dict(keys[0]), dict(keys[-1])
    first["t"] -= GUARD_SECONDS
    last["t"] += GUARD_SECONDS
    return [first] + keys + [last]


def campath_xml(keys: list[dict]) -> str:
    """HLAE camera path file. Keys must be in time order."""
    keys = sorted(keys, key=lambda k: k["t"])
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<campath>", "  <points>"]
    for k in keys:
        a = {"t": f"{k['t']:.5f}", "x": f"{k['x']:.3f}", "y": f"{k['y']:.3f}", "z": f"{k['z']:.3f}",
             "fov": f"{k['fov']:.3f}", "rx": f"{k['roll']:.3f}", "ry": f"{k['pitch']:.3f}", "rz": f"{k['yaw']:.3f}"}
        lines.append("    <p " + " ".join(f"{n}={quoteattr(v)}" for n, v in a.items()) + "/>")
    lines += ["  </points>", "</campath>", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- used by recorder.py
def settings(style: dict | None) -> dict:
    s = dict((style or {}).get("cinematic") or {})
    return {"hide_hud": bool(s.get("hide_hud", True)),
            "distance": min(2.5, max(0.4, float(s.get("distance", 1.0) or 1.0))),
            "view_command": str(s.get("view_command", "spec_mode 3") or "spec_mode 3"),
            "blur": -1 if s.get("blur", -1) in (None, "", "video", -1, "-1") else int(float(s["blur"]))}


def prepare(demo: str, clips: list[dict], style: dict | None, tickrate: int = 64) -> tuple[str | None, list[str]]:
    """Look at every clip that has a shot (clip["cine"] = {shot, where, seconds, + tweaks}). Adds clip["cine_window"] =
    (first tick, last tick) to the clips that got one. Returns (camera path xml or None, warnings)."""
    todo, warns = [], []
    for c in clips:
        cine = c.get("cine")
        if not cine or cine.get("shot") not in SHOTS:
            c.pop("cine_window", None)
            continue
        _name, _b, _fn, secs, where, needs_victim = SHOTS[cine["shot"]]
        if needs_victim and not c.get("last_victim"):
            c.pop("cine_window", None)
            warns.append(f"Kill cam skipped for {c.get('player', '?')} round {c.get('round', '?')}: this clip does not know who was killed "
                         "(make the sequence again with Create sequences).")
            continue
        sec = min(30.0, max(1.0, float(cine.get("seconds") or secs)))
        todo.append((c, cine["shot"], window(c, cine.get("where") or where, sec, tickrate)))
    if not todo:
        return None, warns
    opts = settings(style)
    requests = [(str(c["steamid"]), a, b) for c, _s, (a, b) in todo]
    for c, shot, (a, b) in todo:                            # the victim, a moment before he dies
        if SHOTS[shot][5]:
            lt = int(c.get("last_tick") or b)
            requests.append((str(c["last_victim"]), max(0, lt - 2 * STEP_TICKS), lt - 1))
    try:
        tracks = read_track(demo, requests)
    except Exception as e:
        for c, *_ in todo:
            c.pop("cine_window", None)
        return None, warns + [f"Cinematic shots skipped: could not read the player's movement from the demo ({e})."]
    keys = []
    for c, shot, (a, b) in todo:
        samples = tracks.get((str(c["steamid"]), a, b)) or []
        victim = None
        if SHOTS[shot][5]:
            lt = int(c.get("last_tick") or b)
            vs = tracks.get((str(c["last_victim"]), max(0, lt - 2 * STEP_TICKS), lt - 1)) or []
            victim = vs[-1] if vs else None
        if len(samples) < 3 or (SHOTS[shot][5] and victim is None):
            c.pop("cine_window", None)
            warns.append(f"Cinematic shot skipped for {c.get('player', '?')} round {c.get('round', '?')}: "
                         "the player (or the victim) is not alive during that time.")
            continue
        c["cine_window"] = (samples[0]["tick"], samples[-1]["tick"])
        keys += keyframes(shot, samples, opts["distance"], c.get("cine"), victim)
    if not keys:
        return None, warns
    warns.append("Cinematic shots use HLAE's camera path and have not been tested in the game yet. "
                 "The camera is not checked against walls, so it can pass through them.")
    return campath_xml(keys), warns


def preview(shot: str, distance: float = 1.0) -> dict:
    """A top-down sketch of a shot for the Cinematic tab: a player walking along +X for 3 seconds and the camera path
    around him. Units are Source units; the page only draws it."""
    samples = [{"tick": i * STEP_TICKS, "t": i * STEP_TICKS / 64, "x": i * 9.0, "y": 0.0, "z": 0.0, "yaw": 0.0}
               for i in range(24)]
    victim = {"x": 23 * 9.0 + 260, "y": 40.0, "z": 0.0, "yaw": 180.0}
    keys = keyframes(shot, samples, distance, None, victim)[1:-1]
    return {"player": [[s["x"], s["y"]] for s in samples],
            "cam": [[k["x"], k["y"], k["yaw"], k["fov"]] for k in keys]}
