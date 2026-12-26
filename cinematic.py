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
GUARD_SECONDS = 1 / 64    # extra key one tick before/after the shot so the camera eases in/out
EYE = 64.0                # eye height above the player's feet (standing), Source units
HEAD = 58.0               # the point the camera looks at (upper chest / head)

WHERE = {
    "start": "First seconds of the clip",
    "end": "Last seconds of the clip",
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
def shot_hero(p, u, k, y0):
    """Low angle in front of the player, slowly pushing in. Wide lens, looks up at the face."""
    cam = at(p, p["yaw"], forward=lerp(130, 85, u) * k, right=lerp(26, 14, u) * k, up=lerp(10, 30, u))
    return cam, at(p, p["yaw"], up=HEAD + 4), lerp(108, 96, u)


def shot_orbit(p, u, k, y0):
    """Starts behind the player and swings around him while following his movement."""
    a = y0 + 180 + 140 * u                      # direction from the player to the camera
    cx, cy = unit(a)
    d = 135 * k
    cam = (p["x"] + cx * d, p["y"] + cy * d, p["z"] + lerp(70, 55, u))
    return cam, (p["x"], p["y"], p["z"] + HEAD), 90


def shot_reveal(p, u, k, y0):
    """Starts close on the face and pulls back and up to show the whole player."""
    cam = at(p, p["yaw"], forward=lerp(48, 210, u) * k, right=lerp(6, 40, u) * k, up=lerp(EYE, 100, u))
    return cam, at(p, p["yaw"], up=lerp(HEAD + 6, HEAD - 6, u)), lerp(68, 100, u)


def shot_chase(p, u, k, y0):
    """Behind and above the player, looking where he looks (a classic third-person follow shot)."""
    cam = at(p, p["yaw"], forward=-lerp(125, 105, u) * k, right=0, up=lerp(88, 80, u))
    return cam, at(p, p["yaw"], forward=260, up=EYE - 4), 96


def shot_shoulder(p, u, k, y0):
    """Close over the right shoulder, looking down his line of sight."""
    cam = at(p, p["yaw"], forward=-lerp(62, 48, u) * k, right=lerp(34, 30, u) * k, up=lerp(EYE + 10, EYE + 6, u))
    return cam, at(p, p["yaw"], forward=300, up=EYE - 6), lerp(88, 80, u)


def shot_side(p, u, k, y0):
    """Profile tracking shot from the player's left side; the camera glides ahead of him."""
    cam = at(p, p["yaw"], forward=lerp(-40, 55, u) * k, right=-150 * k, up=lerp(46, 58, u))
    return cam, at(p, p["yaw"], forward=10, up=HEAD - 6), 82


def shot_crane(p, u, k, y0):
    """Rises from low behind the player to a high view looking down on him."""
    cam = at(p, y0, forward=-lerp(80, 170, u) * k, right=lerp(20, 0, u) * k, up=lerp(24, 270, u))
    return cam, (p["x"], p["y"], p["z"] + lerp(HEAD, 10, u)), lerp(95, 70, u)


# id -> (name, short description, function, default seconds, default place in the clip)
SHOTS = {
    "hero":     ("Hero low angle", "Low camera in front of the player, wide lens, slow push-in.", shot_hero, 3.0, "start"),
    "orbit":    ("Orbit", "Swings 140 degrees around the player while he moves.", shot_orbit, 4.0, "end"),
    "reveal":   ("Reveal pull-back", "Starts on the face, pulls back and up.", shot_reveal, 3.0, "start"),
    "chase":    ("Chase cam", "Behind and above, following his view.", shot_chase, 4.0, "whole"),
    "shoulder": ("Over the shoulder", "Close behind his right shoulder.", shot_shoulder, 4.0, "whole"),
    "side":     ("Side track", "Profile tracking shot from the left.", shot_side, 3.0, "last_kill"),
    "crane":    ("Crane up", "Rises from the ground to a top-down view.", shot_crane, 4.0, "end"),
}


def shot_list() -> list[dict]:
    """For the UI."""
    return [{"id": k, "name": v[0], "blurb": v[1], "seconds": v[3], "where": v[4]} for k, v in SHOTS.items()]


# ---------------------------------------------------------------- windows and tracks
def window(clip: dict, where: str, seconds: float, tickrate: int = 64) -> tuple[int, int]:
    """(first tick, last tick) of the shot inside the clip."""
    s, e = int(clip["start_tick"]), int(clip["end_tick"])
    n = max(1, int(round(seconds * tickrate)))
    if where == "end":
        a, b = e - n, e
    elif where == "last_kill":
        last = int(clip.get("last_tick") or max(s, e - 2 * tickrate))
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
    df = DemoParser(demo).parse_ticks(["X", "Y", "Z", "yaw", "game_time"], ticks=sorted(wanted))
    df["steamid"] = df["steamid"].astype(str)
    rows: dict[str, dict[int, dict]] = {}
    for sid, tick, x, y, z, yaw, gt in zip(df["steamid"], df["tick"], df["X"], df["Y"], df["Z"], df["yaw"], df["game_time"]):
        rows.setdefault(sid, {})[int(tick)] = {"tick": int(tick), "t": float(gt), "x": float(x), "y": float(y),
                                              "z": float(z), "yaw": float(yaw)}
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


# ---------------------------------------------------------------- keyframes and the HLAE file
def keyframes(shot: str, samples: list[dict], distance: float = 1.0) -> list[dict]:
    """Camera keyframes for one shot. Each key = {t, x, y, z, pitch, yaw, roll, fov}."""
    fn = SHOTS[shot][2]
    samples = [dict(s) for s in samples]
    _smooth_yaw(samples)
    y0 = samples[0]["yaw"]
    n = len(samples)
    keys, last_yaw = [], None
    for i, p in enumerate(samples):
        u = ease(i / (n - 1)) if n > 1 else 0.0
        cam, tgt, fov = fn(p, u, distance, y0)
        pitch, yaw = look_at(cam, tgt)
        if last_yaw is not None:                      # keep the camera from spinning the long way round
            while yaw - last_yaw > 180:
                yaw -= 360
            while yaw - last_yaw < -180:
                yaw += 360
        last_yaw = yaw
        keys.append({"t": p["t"], "x": cam[0], "y": cam[1], "z": cam[2], "pitch": pitch, "yaw": yaw, "roll": 0.0, "fov": fov})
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
            "view_command": str(s.get("view_command", "spec_mode 3") or "spec_mode 3")}


def prepare(demo: str, clips: list[dict], style: dict | None, tickrate: int = 64) -> tuple[str | None, list[str]]:
    """Look at every clip that has a shot (clip["cine"] = {shot, where, seconds}). Adds clip["cine_window"] =
    (first tick, last tick) to the clips that got one. Returns (camera path xml or None, warnings)."""
    todo, warns = [], []
    for c in clips:
        cine = c.get("cine")
        if not cine or cine.get("shot") not in SHOTS:
            c.pop("cine_window", None)
            continue
        _name, _b, _fn, secs, where = SHOTS[cine["shot"]]
        sec = min(30.0, max(1.0, float(cine.get("seconds") or secs)))
        todo.append((c, cine["shot"], window(c, cine.get("where") or where, sec, tickrate)))
    if not todo:
        return None, warns
    opts = settings(style)
    try:
        tracks = read_track(demo, [(str(c["steamid"]), a, b) for c, _s, (a, b) in todo])
    except Exception as e:
        for c, *_ in todo:
            c.pop("cine_window", None)
        return None, [f"Cinematic shots skipped: could not read the player's movement from the demo ({e})."]
    keys = []
    for c, shot, (a, b) in todo:
        samples = tracks.get((str(c["steamid"]), a, b)) or []
        if len(samples) < 3:
            c.pop("cine_window", None)
            warns.append(f"Cinematic shot skipped for {c.get('player', '?')} round {c.get('round', '?')}: "
                         "the player is not alive (or not in the demo) during that time.")
            continue
        c["cine_window"] = (samples[0]["tick"], samples[-1]["tick"])
        keys += keyframes(shot, samples, opts["distance"])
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
    keys = keyframes(shot, samples, distance)[1:-1]
    return {"player": [[s["x"], s["y"]] for s in samples],
            "cam": [[k["x"], k["y"], k["yaw"], k["fov"]] for k in keys]}
