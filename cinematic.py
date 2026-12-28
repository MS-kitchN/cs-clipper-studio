"""
cs-clipper Studio - cinematic camera shots (original design, written for this project).

What it does
  A normal clip is recorded from the player's eyes. A cinematic shot instead flies the camera around the player
  (low hero angle, orbit, crane ...) for a few seconds, using HLAE's camera path (mirv_campath).

How it works (three small steps, each easy to change)
  1. read_track()   reads where the player was (X, Y, Z, yaw) and the game clock from the demo.
  2. SHOTS[...]     every shot is one small function: for a moment `u` (0 -> 1) it returns where the camera is
                    and what it looks at. Add your own shot by adding one function + one line in SHOTS.
     CAMERA[...]    how the camera is mounted: does it travel with the player, stand on the map, or turn with him?
                    Every shot works with every mount; keyframes() puts the two together.
  3. campath_xml()  writes the keyframes as an HLAE camera-path file; recorder.py loads it with mirv_campath and
                    switches the camera path on/off at the right ticks.
  4. rig()          for the two cameras that hang on the player's model ("head" and "float"). The demo doesn't store how his
                    head moves, so head_camera.js does this inside the game (HLAE runs it before every frame). rig() writes the
                    table it plays. The camera path of step 3 is still made and films if the script can't find the player's head.

Units: Source units for positions, degrees for angles, seconds of the demo's game clock for time.
Camera path files: <campath><points><p t x y z fov rx ry rz/></points></campath>
   rx = roll, ry = pitch, rz = yaw (as used by other tools that write HLAE camera paths).
What has and has not been tried in the game: see the README ("Not tested yet").
"""
from __future__ import annotations

import math
from xml.sax.saxutils import quoteattr

STEP_TICKS = 2            # one keyframe every 2 ticks (1/32 s), joined by straight lines: close enough to stay glued to a strafing player
CUT_GAP = 0.004           # a hard cut jumps over this many seconds (about a quarter of a frame at 60 fps)
GUARD_SECONDS = 1 / 8     # the first and last view are held this long before/after the shot
EYE = 64.0                # eye height above the player's feet (standing), Source units
HEAD = 58.0               # the point the camera looks at (upper chest / head)

WHERE = {
    "start": "First seconds of the clip",
    "end": "Last seconds of the clip",
    "first_kill": "Around the first kill",
    "last_kill": "Around the last kill",
    "whole": "Whole clip",
}

# How the camera is mounted. "turn" was the only way before 3.13 and looks like spectating.
CAMERA = {
    "head": "Bolted to his head",
    "float": "Floats with him",
    "follow": "Follow, no turning",
    "path": "Straight track",
    "world": "Fixed, pans to him",
    "still": "Fixed, no movement",
    "turn": "Turns with him",
}
# The two cameras played by head_camera.js:
#   turn   0..1  how much the camera turns when he aims somewhere else
#   motion 0..   how strongly it copies what his head does on top of that: lean, recoil, peek (1 = exactly)
#   bob    0..1  0 = pinned to his head, 1 = pinned to his body, so his head moves around in the picture
ON_MODEL = {
    "head": {"turn": 1.0, "motion": 1.0, "bob": 0.0},
    "float": {"turn": 0.12, "motion": 0.3, "bob": 1.0},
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


# The next shots may also return a constant tilt (roll in degrees, negative = the world leans to the right) and a sway (roll that
# follows his strafing; the "Sway strength" tweak scales it).
# p["duck"] = 0 standing .. 1 crouched, p["lean"] = -1 .. 1, how fast he moves sideways across the picture.
def shot_front_sway(p, u, k, y0, q=None):
    """In front of him and below his face, looking up, slanted horizon that rocks when he strafes."""
    d = 18 * p.get("duck", 0.0)
    return at(p, p["yaw"], forward=64 * k, up=44 - d), at(p, p["yaw"], up=53 - d), 90, -18.0, 8.0 * p.get("lean", 0.0)


def shot_head_follow(p, u, k, y0, q=None):
    """Tight head-and-shoulders shot, a little to the side. He is left of the middle, the world he runs through on the right."""
    head = EYE - 18 * p.get("duck", 0.0)
    return at(p, p["yaw"] - 20, forward=52 * k, up=head - 6), at(p, p["yaw"], right=-12, up=head - 8), 90, -3.0, 0.0


def shot_front_cut(p, u, k, y0, q=None):
    """The two shots above back to back with a hard cut."""
    return shot_front_sway(p, u, k, y0, q) if u < 0.5 else shot_head_follow(p, u, k, y0, q)


def shot_tripod(p, u, k, y0, q=None):
    """A camera on a tripod ahead of him, at chest height."""
    return at(p, p["yaw"], forward=170 * k, right=60 * k, up=46), at(p, p["yaw"], up=HEAD - 8), 72


def shot_floorcam(p, u, k, y0, q=None):
    """A camera lying on the floor that he runs past."""
    return at(p, p["yaw"], forward=60 * k, right=80 * k, up=7), at(p, p["yaw"], up=HEAD - 12), 92


def shot_slider(p, u, k, y0, q=None):
    """The camera slides sideways across his front on a straight rail."""
    return at(p, p["yaw"], forward=140 * k, right=lerp(-90, 90, u) * k, up=44), at(p, p["yaw"], up=HEAD - 6), 76


def shot_track(p, u, k, y0, q=None):
    """Beside him on a straight track at a steady speed; he drifts around in the picture."""
    return at(p, p["yaw"], forward=30 * k, right=-150 * k, up=50), at(p, p["yaw"], up=HEAD - 8), 72


# "frontsway" on the "head" camera: straight in front of his face. The tilt is not added here, it is the lean of his own head.
FACE = ((64.0, 0.0, 0.0), (0.0, 0.0, 0.0), 90)
SWAYS = ("frontsway", "frontcut")      # shots with a sway: the page shows the "Sway strength" slider
CUTS = {"frontcut": 0.5}      # shots that jump (not glide) to a new camera position at this point of the shot
TURNERS = ("chase", "shoulder")        # shots that only make sense when the camera turns with his view


# id -> (name, short description, function, default seconds, default place in the clip, needs the victim)
SHOTS = {
    "frontsway": ("Low front, tilted", "Hangs on his head and films his face. When he peeks, leans, crouches or shoots, the whole world moves.", shot_front_sway, 3.0, "last_kill", False),
    "headfollow": ("Head follow", "Close beside his face. Travels with his body, hardly turns, and his head moves around in the picture.", shot_head_follow, 3.0, "last_kill", False),
    "frontcut": ("Low front, cut to head", "The two shots above back to back with a hard cut.", shot_front_cut, 5.0, "last_kill", False),
    "tripod":   ("Tripod", "Stands on the map ahead of him and pans as he moves.", shot_tripod, 3.0, "start", False),
    "floorcam": ("Floor cam", "Lies on the floor while he runs past.", shot_floorcam, 3.0, "start", False),
    "slider":   ("Slider", "Slides across his front on a straight rail.", shot_slider, 3.0, "last_kill", False),
    "track":    ("Track alongside", "Glides beside him at a steady speed.", shot_track, 3.0, "start", False),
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
    "killcam":  ("Kill cam", "Behind the victim, looking at the killer.", shot_killcam, 3.0, "last_kill", True),
}


def default_camera(shot: str) -> str:
    if shot in TURNERS:
        return "turn"
    if shot in ("frontsway", "frontcut"):
        return "head"
    if shot == "headfollow":
        return "float"
    return "path" if shot == "track" else "world" if shot in ("tripod", "floorcam", "slider", "killcam") else "follow"


def shot_list() -> list[dict]:
    """For the UI."""
    return [{"id": k, "name": v[0], "blurb": v[1], "seconds": v[3], "where": v[4], "victim": v[5], "sway": k in SWAYS, "camera": default_camera(k),
             "camera_name": "Head, then floating" if k == "frontcut" else CAMERA[default_camera(k)]} for k, v in SHOTS.items()]


# ---------------------------------------------------------------- windows and tracks
def window(clip: dict, where: str, seconds: float, tickrate: int = 64) -> tuple[int, int]:
    """(first tick, last tick) of the shot inside the clip."""
    s, e = int(clip["start_tick"]), int(clip["end_tick"])
    n = max(1, int(round(seconds * tickrate)))
    if where == "end":
        a, b = e - n, e
    elif where.startswith("kill:") and where[5:].isdigit():          # one certain kill, chosen in the sequence editor
        a = int(where[5:]) - int(0.3 * n)
        b = a + n
        if a >= e or b <= s:                                          # that kill is no longer in the clip
            a, b = s, s + n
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


def _unwrap_yaw(samples: list[dict]) -> None:
    """No 359 -> 1 jumps, in place."""
    prev = None
    for s in samples:
        if prev is not None:
            s["yaw"] = prev + (s["yaw"] - prev + 180) % 360 - 180
        prev = s["yaw"]


def soften(values: list[float], times: list[float], seconds: float) -> list[float]:
    """Average each value with its neighbours in time (bell curve). It looks both ways, so the result never trails behind."""
    if seconds <= 0:
        return list(values)
    out, lo, n = [], 0, len(values)
    for i in range(n):
        while times[lo] < times[i] - 3 * seconds:
            lo += 1
        total = weight = 0.0
        for j in range(lo, n):
            d = times[j] - times[i]
            if d > 3 * seconds:
                break
            w = math.exp(-0.5 * (d / seconds) ** 2)
            total, weight = total + w * values[j], weight + w
        out.append(total / weight)
    return out


def main_yaw(shot: str, samples: list[dict], focus: int | None) -> float:
    """The one direction a camera that doesn't turn is lined up with: where he looks at the kill, else his usual direction."""
    if shot == "pov_out":                               # starts at his eyes
        return samples[0]["yaw"]
    if focus is not None and samples[0]["tick"] <= focus <= samples[-1]["tick"]:
        return min(samples, key=lambda s: abs(s["tick"] - focus))["yaw"]
    return sorted(s["yaw"] for s in samples)[len(samples) // 2]


# ---------------------------------------------------------------- keyframes and the HLAE file
OPTION_LIMITS = {"fov": (-40, 40), "height": (-60, 200), "tilt": (-30, 30), "angle": (-180, 180), "loose": (0, 100)}
LOOSE_SECONDS = 0.35      # looseness 100 = the camera smooths his movement over about this long
HEIGHT_SECONDS = 0.04     # a crouch-jump flips "standing" to "crouched" in one tick; the camera takes it a little slower
HEAD_SECONDS = 0.06       # "head", when the camera path has to do it: his aim, with the smallest jitters taken out
TURN_SECONDS = 0.25       # "turn": the camera swings this softly instead of copying every flick
NEAR = 70.0               # a camera standing on the map keeps at least this far from him
FAR = 1100.0              # ... and beyond this he is tiny (a warning is shown)
SWAY_LIMITS = (0, 300)        # percent; 100 = as designed, 0 = level camera
MAX_SWAY = 45.0               # degrees, so a strong sway never turns the picture on its side


def clean_options(cine: dict | None) -> dict:
    """The per-clip tweaks: mirror (flip left/right), fov (lens +/- degrees), height (camera up/down, units),
    tilt (roll in degrees), smooth (ease in and out), sway (percent), angle (walk the camera around him, degrees),
    loose (0 = glued to him, 100 = floats), turn (percent, only for ON_MODEL cameras; None = as designed)."""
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
    try:
        out["turn"] = min(100.0, max(0.0, float(c["turn"])))
    except (KeyError, TypeError, ValueError):
        out["turn"] = None
    return out


def _mirror(cam, tgt, p):
    """Flip camera and look-at point to the other side of the player (left <-> right of his line of sight)."""
    rx, ry = unit(p["yaw"] - 90)
    def flip(pt):
        dx, dy = pt[0] - p["x"], pt[1] - p["y"]
        c = dx * rx + dy * ry
        return (pt[0] - 2 * c * rx, pt[1] - 2 * c * ry, pt[2])
    return flip(cam), flip(tgt)


def _keys(shot, samples, yaws, base, soft, camera, k, o, victim) -> list[dict]:
    """One camera key per sample. base = the point the shot is built around (the player, a spot on the map, a point on a track)."""
    fn, n, cut = SHOTS[shot][2], len(samples), CUTS.get(shot)
    on_map = camera in ("world", "still", "path")
    y0 = yaws[0]
    keys, last_yaw, last_u = [], None, 0.0
    for i, p in enumerate(samples):
        raw = i / (n - 1) if n > 1 else 0.0
        u = ease(raw) if o["smooth"] and not cut else raw
        b = dict(p, x=base[i][0], y=base[i][1], z=base[i][2], yaw=yaws[i])
        res = fn(b, u, k, y0, victim)
        cam, tgt, fov = res[:3]
        tilt = res[3] if len(res) > 3 else 0.0
        sway = max(-MAX_SWAY, min(MAX_SWAY, res[4] * o["sway"] / 100)) if len(res) > 4 else 0.0
        if on_map:                                      # a camera on the map doesn't move when he crouches
            cam, still_tgt = fn(dict(b, duck=0.0), u, k, y0, victim)[:2]
            tgt = still_tgt if camera == "still" else tgt
        if o["mirror"]:
            cam, tgt = _mirror(cam, tgt, b)
            tilt, sway = -tilt, -sway
        if camera in ("world", "path"):                 # aim at him instead of at the spot
            tgt = tuple(tgt[a] + soft[i][a] - base[i][a] for a in range(3))
        cam = (cam[0], cam[1], cam[2] + o["height"])
        pitch, yaw = look_at(cam, tgt)
        if last_yaw is not None:                        # keep the camera from spinning the long way round
            yaw = last_yaw + (yaw - last_yaw + 180) % 360 - 180
        last_yaw = yaw
        if cut and keys and last_u < cut <= u:          # a hard cut: hold the old view until a hair before the new one
            keys.append(dict(keys[-1], t=p["t"] - CUT_GAP))
        last_u = u
        keys.append({"t": p["t"], "x": cam[0], "y": cam[1], "z": cam[2], "pitch": pitch, "yaw": yaw, "roll": o["tilt"] + tilt + sway,
                     "fov": min(150.0, max(20.0, fov + o["fov"])),
                     "dist": math.dist(cam, (p["x"], p["y"], p["z"] + HEAD))})
    return keys


def keyframes(shot: str, samples: list[dict], distance: float = 1.0, options: dict | None = None, victim: dict | None = None,
              camera: str | None = None, focus: int | None = None) -> list[dict]:
    """Camera keyframes for one shot. Each key = {t, x, y, z, pitch, yaw, roll, fov, dist to the player}.
    camera = one of CAMERA (None = the shot's own), focus = tick of the kill the camera is lined up with."""
    o = clean_options(options)
    camera = camera if camera in CAMERA else default_camera(shot)
    samples = [dict(s, duck=s.get("duck", 0.0)) for s in samples]
    _unwrap_yaw(samples)
    times = [s["t"] for s in samples]
    loose = o["loose"] / 100 * LOOSE_SECONDS

    if camera in ("turn", "head"):
        yaws = [y + o["angle"] for y in soften([s["yaw"] for s in samples], times, HEAD_SECONDS if camera == "head" else TURN_SECONDS)]
    else:
        yaws = [main_yaw(shot, samples, focus) + o["angle"]] * len(samples)

    # how fast he crosses the picture, for the sway
    side = [s["x"] * unit(yaws[0] - 90)[0] + s["y"] * unit(yaws[0] - 90)[1] for s in samples]
    speed = [(side[min(i + 1, len(side) - 1)] - side[max(i - 1, 0)]) / max(1e-3, times[min(i + 1, len(side) - 1)] - times[max(i - 1, 0)])
             for i in range(len(side))]
    for s, v in zip(samples, soften(speed, times, 0.12)):
        s["lean"] = max(-1.0, min(1.0, v / 220))

    for s, d in zip(samples, soften([s["duck"] for s in samples], times, HEIGHT_SECONDS)):
        s["duck"] = d
    pan = max(loose, 0.05) if camera in ("world", "path") else loose
    soft = list(zip(*(soften([s[a] for s in samples], times, max(pan, HEIGHT_SECONDS) if a == "z" else pan) for a in "xyz")))
    if camera in ("follow", "turn", "head", "float"):
        keys = _keys(shot, samples, yaws, soft, soft, camera, distance, o, victim)
    else:
        n, first, last = len(samples), soft[0], soft[-1]
        track = [tuple(lerp(first[a], last[a], i / max(1, n - 1)) for a in range(3)) for i in range(n)]
        if camera == "path":
            spots = [track]
        elif shot == "pov_out":
            spots = [[first] * n]
        elif shot == "killcam" and focus is not None:
            spots = [[soft[min(range(n), key=lambda i: abs(samples[i]["tick"] - focus))]] * n]
        elif camera == "still":
            spots = [[soft[n // 2]] * n]
        else:
            spots = [[soft[round(f / 8 * (n - 1))]] * n for f in range(9)]
        keys = None                                     # the closest spot where he never runs into the camera
        for scale in (1.0, 1.4, 2.0, 3.0):
            tries = [_keys(shot, samples, yaws, b, soft, camera, distance * scale, o, victim) for b in spots]
            good = [t for t in tries if min(x["dist"] for x in t) >= NEAR]
            if good:
                keys = min(good, key=lambda t: sum(x["dist"] for x in t))
                break
            best = max(tries, key=lambda t: min(x["dist"] for x in t))
            keys = best if keys is None or min(x["dist"] for x in best) > min(x["dist"] for x in keys) else keys
            if shot in ("pov_out", "killcam"):          # these have to start where they start
                break
    return [dict(keys[0], t=keys[0]["t"] - GUARD_SECONDS)] + keys + [dict(keys[-1], t=keys[-1]["t"] + GUARD_SECONDS)]


RIG_ROWS = 48             # rows of the table per shot; head_camera.js joins them with straight lines


def on_model(shot: str, camera: str | None) -> bool:
    """Is this shot played by head_camera.js? (Not the kill cam: that one stands behind the victim.)"""
    return (camera if camera in CAMERA else default_camera(shot)) in ON_MODEL and not SHOTS[shot][5]


def rig(shot: str, distance: float, options: dict | None, camera: str | None) -> list[list[float]]:
    """The shot as a table for head_camera.js. Row = [progress 0..1, camera x y z, pitch, yaw, roll, fov, turn, motion, bob, lean].
    x = in front of him, y = to his LEFT, z = up, measured from his head. lean = tilt that is only added when his real lean is unknown."""
    o, fn, cut = clean_options(options), SHOTS[shot][2], CUTS.get(shot)
    him = {"x": 0.0, "y": 0.0, "z": -EYE, "yaw": 0.0, "duck": 0.0, "lean": 0.0}
    times = [i / RIG_ROWS for i in range(RIG_ROWS + 1)]
    steps = [(t, t) for t in times]                         # (where the row sits, which moment of the shot it shows)
    if cut:                                                 # a hard cut: two rows at the same moment, the old view and the new one
        steps = [x for x in steps if x[0] != cut] + [(cut, cut - 1e-6), (cut, cut)]
        steps.sort()
    rows, last_yaw = [], None
    for at_u, raw in steps:
        u = ease(raw) if o["smooth"] and not cut else raw
        mount = camera if camera in ON_MODEL else "float" if cut and raw >= cut else default_camera(shot)
        how, face, lean = ON_MODEL[mount], mount == "head" and (shot == "frontsway" or (cut and raw < cut)), 0.0
        if face:
            cam, tgt, fov, tilt = tuple(v * distance for v in FACE[0]), FACE[1], FACE[2], 0.0
            lean = shot_front_sway(him, u, 1.0, 0.0)[3]
        else:
            res = fn(him, u, distance, 0.0, None)
            cam, tgt, fov, tilt = res[0], res[1], res[2], res[3] if len(res) > 3 else 0.0
        if o["mirror"]:
            cam, tgt = _mirror(cam, tgt, him)
            tilt, lean = -tilt, -lean
        fx, fy = unit(o["angle"])
        cam, tgt = ((p[0] * fx - p[1] * fy, p[0] * fy + p[1] * fx, p[2]) for p in (cam, tgt))
        cam = (cam[0], cam[1], cam[2] + o["height"])
        pitch, yaw = look_at(cam, tgt)
        if last_yaw is not None:
            yaw = last_yaw + (yaw - last_yaw + 180) % 360 - 180
        last_yaw = yaw
        turn = how["turn"] if o["turn"] is None else o["turn"] / 100
        rows.append([round(v, 5) for v in (at_u, *cam, pitch, yaw, o["tilt"] + tilt, min(150.0, max(20.0, fov + o["fov"])),
                                           turn, how["motion"] * o["sway"] / 100, how["bob"], lean)])
    return rows


def campath_xml(keys: list[dict]) -> str:
    """HLAE camera path file. Keys must be in time order."""
    keys = sorted(keys, key=lambda k: k["t"])
    # linear: HLAE's default (cubic) curve overshoots at hard cuts and between two clips
    lines = ['<?xml version="1.0" encoding="utf-8"?>', '<campath positionInterp="linear" rotationInterp="sLinear" fovInterp="linear">', "  <points>"]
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
            "camera": s.get("camera") if s.get("camera") in CAMERA else None,
            "timing": min(100.0, max(-100.0, float(s.get("timing") or 0))) / 1000,
            "view_command": str(s.get("view_command", "spec_mode 3") or "spec_mode 3"),
            "blur": -1 if s.get("blur", -1) in (None, "", "video", -1, "-1") else int(float(s["blur"]))}


def prepare(demo: str, clips: list[dict], style: dict | None, tickrate: int = 64) -> tuple[str | None, list[str]]:
    """Look at every clip that has a shot (clip["cine"] = {shot, where, seconds, + tweaks}). Adds clip["cine_window"] =
    (first tick, last tick) to the clips that got one. Returns (camera path xml or None, warnings)."""
    todo, warns = [], []
    for c in clips:
        cine = c.get("cine")
        c.pop("cine_rig", None)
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
            requests.append((str(c["last_victim"]), max(0, lt - 16), lt - 1))
    try:
        tracks = read_track(demo, requests)
    except Exception as e:
        for c, *_ in todo:
            c.pop("cine_window", None)
        return None, warns + [f"Cinematic shots skipped: could not read the player's movement from the demo ({e})."]
    made = []                                               # (clip, keys) of every shot
    for c, shot, (a, b) in todo:
        who = f"{c.get('player', '?')} round {c.get('round', '?')}"
        samples = tracks.get((str(c["steamid"]), a, b)) or []
        victim = None
        if SHOTS[shot][5]:
            lt = int(c.get("last_tick") or b)
            vs = tracks.get((str(c["last_victim"]), max(0, lt - 16), lt - 1)) or []
            victim = vs[-1] if vs else None
        if len(samples) < 3 or (SHOTS[shot][5] and victim is None):
            c.pop("cine_window", None)
            warns.append(f"Cinematic shot skipped for {who}: the player (or the victim) is not alive during that time.")
            continue
        cine = c["cine"]
        camera = cine.get("camera") or (None if shot == "killcam" else opts["camera"])
        kill = c.get("first_tick") if cine.get("where") == "first_kill" else c.get("last_tick") or c.get("first_tick")
        if str(cine.get("where")).startswith("kill:"):
            kill = str(cine["where"])[5:]
        keys = keyframes(shot, samples, opts["distance"], cine, victim, camera, int(kill) if kill else None)
        if max(k["dist"] for k in keys) > FAR:
            warns.append(f"Cinematic shot for {who}: he runs far away from the fixed camera. Make the shot shorter or use the camera \"{CAMERA['follow']}\".")
        for k in keys:
            k["t"] += opts["timing"]
        c["cine_window"] = (samples[0]["tick"], samples[-1]["tick"])
        if on_model(shot, camera):                          # played by head_camera.js; the camera path is the safety net
            _unwrap_yaw(samples)
            c["cine_rig"] = {"steamid": str(c["steamid"]), "name": c.get("player") or "", "yaw": round(main_yaw(shot, samples, int(kill) if kill else None), 3),
                             "seconds": round(max(0.1, samples[-1]["t"] - samples[0]["t"]), 4),
                             "loose": round(clean_options(cine)["loose"] / 100 * LOOSE_SECONDS, 4),
                             "rows": rig(shot, opts["distance"], cine, camera)}
        made.append((c, keys))
    # All shots share one camera path, in the order of the game clock, so two shots can't be on at the same moment.
    made.sort(key=lambda m: m[1][1]["t"])
    path, prev = [], None
    for c, keys in made:
        if prev and keys[1]["t"] <= prev[-2]["t"]:
            for k in ("cine_window", "cine_keys", "cine_rig"):
                c.pop(k, None)
            warns.append(f"Cinematic shot skipped for {c.get('player', '?')} round {c.get('round', '?')}: it happens at the same moment as another shot. "
                         "Record it as a separate video.")
            continue
        if prev and keys[0]["t"] <= prev[-1]["t"]:          # close together: share the gap
            mid = (prev[-2]["t"] + keys[1]["t"]) / 2
            prev[-1]["t"], keys[0]["t"] = mid - 1e-4, mid + 1e-4
        c["cine_keys"] = (len(path) + 1, len(path) + len(keys) - 2)      # numbers of its first and last real key in the file
        path += keys
        prev = keys
    if not path:
        return None, warns
    warns.append("The cinematic camera is not checked against walls. If a wall is in the way, use Tweak > Angle or a smaller distance.")
    return campath_xml(path), warns


def preview(shot: str, distance: float = 1.0, camera: str | None = None) -> dict:
    """A top-down sketch of a shot for the Cinematic tab: a player who strafes and looks around for 3 seconds, and the camera.
    Units are Source units; the page only draws it."""
    samples = [{"tick": i * 8, "t": i / 8, "x": i * 9.0, "y": 22 * math.sin(i / 3.5), "z": 0.0, "yaw": 35 * math.sin(i / 5)}
               for i in range(24)]
    victim = {"x": 23 * 9.0 + 260, "y": 40.0, "z": 0.0, "yaw": 180.0}
    keys = keyframes(shot, samples, distance, None, victim, camera, focus=samples[-1]["tick"] if SHOTS[shot][5] else None)[1:-1]
    return {"player": [[s["x"], s["y"]] for s in samples],
            "cam": [[k["x"], k["y"], k["yaw"], k["fov"]] for k in keys]}
