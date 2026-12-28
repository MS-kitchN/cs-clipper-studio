"""
moments.py - effects that are only on for a moment: at one kill, or for a whole clip (added in the sequence editor).

A clip has a list clip["fx"]. One entry looks like this:
    {"id": "f1", "kind": "slowmo", "tick": 4711, "before": 0.4, "after": 0.6, "speed": 50}
tick = the kill it belongs to (demo tick), before / after = seconds around it. Without "tick" it covers the whole clip.

Where each kind happens:
    xray    CS2's spectator outline. See "X-ray and the live HUD" below.
    zoom    in the game: head_camera.js narrows the lens before every frame, so the HUD stays as it is
    hud     in the game: cl_drawhud 0 / 1
    cmd     in the game: your own console commands when it starts and when it ends
    slowmo  afterwards (FFmpeg): the clip is recorded with more frames per second, and that part is stretched
    look    afterwards (FFmpeg): one of the color presets, only for that part

X-ray and the live HUD
    HLAE's live-player HUD (mirv_pov) tells CS2 "this is not a TV demo, you ARE this player". CS2 only draws X-ray for spectators, so with
    that HUD spec_show_xray does nothing. Therefore the X-ray parts are recorded once more in a second CS2 session without mirv_pov, and laid
    over the normal recording at the same place (overlay_inserts). Both come from the same demo ticks, so they match, and the short blend
    looks like X-ray fading in.

To add a kind: one line in KINDS (the page builds its form from that), then use it in game_commands() or in the FFmpeg part.
"""
import effects

# id: (name, blurb, seconds before, seconds after, extra settings {key: (label, default, min, max, unit)})
KINDS = {
    "xray": ("X-ray", "Players are outlined through walls.", 2.0, 0.3, {}),
    "slowmo": ("Slow motion", "Slows this part down, sound included.", 0.3, 0.7, {"speed": ("Speed", 50, 25, 90, "%")}),
    "zoom": ("Zoom in", "Smoothly zooms in and back out. The HUD stays the same size.", 0.4, 0.4, {"amount": ("Zoom", 160, 105, 400, "%")}),
    "look": ("Color look", "A color preset only for this part.", 0.2, 1.0, {"strength": ("Strength", 100, 10, 100, "%")}),
    "hud": ("Hide the HUD", "No HUD during this part.", 0.5, 1.0, {}),
    "cmd": ("Console commands", "Runs your own CS2 or HLAE commands at the start and at the end.", 1.0, 1.0, {}),
}
LOOKS = {k: v[0] for k, v in effects.GRADE_PRESETS.items() if k != "none"}
MAX_SECONDS = 30.0
EASE = 0.18                    # seconds the zoom needs to get in, and out
BLEND = 0.12                   # seconds the X-ray part fades in and out
GAP = 0.5                      # X-ray parts closer together than this are recorded as one
MAX_REC_FPS = 1920             # slow motion never asks CS2 for more frames per second than this
XRAY_HUD = {"killfeed": "Kill feed only", "spectator": "Spectator HUD", "none": "No HUD"}


def _num(v, default, lo, hi):
    try:
        return min(hi, max(lo, float(v)))
    except (TypeError, ValueError):
        return default


def clean_commands(text) -> list[str]:
    """Your commands as a list. They end up inside "..." in the script, so quotes are not possible there."""
    out = []
    for line in str(text or "").replace(";", "\n").splitlines():
        line = line.replace('"', "").strip()
        if line and not line.startswith("//"):
            out.append(line[:200])
    return out[:20]


def resolve(clip: dict, tickrate: int = 64) -> list[dict]:
    """clip["fx"] -> the same effects with real ticks "a" and "b" inside the clip, sorted. What is not inside the clip is left out."""
    if not clip.get("fx"):
        return []
    s, e = int(clip["start_tick"]), int(clip["end_tick"])
    out = []
    for f in clip["fx"]:
        if not isinstance(f, dict) or f.get("kind") not in KINDS:
            continue
        name, _blurb, before, after, extra = KINDS[f["kind"]]
        if f.get("tick") is None:
            a, b = s, e
        else:
            t = int(f["tick"])
            a = t - round(_num(f.get("before"), before, 0, MAX_SECONDS) * tickrate)
            b = t + round(_num(f.get("after"), after, 0, MAX_SECONDS) * tickrate)
        a, b = max(a, s), min(b, e)
        if b - a < 4:
            continue
        r = {"kind": f["kind"], "a": a, "b": b}
        for key, (_label, default, lo, hi, _unit) in extra.items():
            r[key] = _num(f.get(key), default, lo, hi)
        if f["kind"] == "look":
            r["preset"] = f["preset"] if f.get("preset") in LOOKS else "mono"
        if f["kind"] == "cmd":
            r["start"], r["end"] = clean_commands(f.get("start")), clean_commands(f.get("end"))
        out.append(r)
    return sorted(out, key=lambda r: (r["a"], r["b"]))


def merged(windows, gap=0) -> list[tuple[int, int]]:
    """Joins ranges that overlap or are closer than gap."""
    out = []
    for a, b in sorted(windows):
        if out and a <= out[-1][1] + gap:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def xray_windows(clip: dict, style: dict, tickrate: int = 64) -> list[tuple[int, int]]:
    """Where this clip needs X-ray: everywhere (X-Ray = Outline) or at its X-ray effects."""
    s, e = int(clip["start_tick"]), int(clip["end_tick"])
    if ((style or {}).get("xray") or {}).get("mode") == "outline":
        return [(s, e)]
    return merged([(f["a"], f["b"]) for f in resolve(clip, tickrate) if f["kind"] == "xray"], round(GAP * tickrate))


# ------------------------------------------------------------ in the game

def needs_script(clip: dict) -> bool:
    return any(f["kind"] == "zoom" for f in resolve(clip))


def game_commands(clip: dict, tickrate: int, hud_back: int) -> list[tuple[int, str]]:
    """[(tick, command)] for zoom, hud and cmd. hud_back = what cl_drawhud goes back to."""
    out = []
    for f in resolve(clip, tickrate):
        if f["kind"] == "zoom":
            out.append((f["a"], f"cs_clipper_cam zoom {f['amount'] / 100:.3f} {(f['b'] - f['a']) / tickrate:.3f} {EASE}"))
        elif f["kind"] == "cmd":
            out += [(f["a"], c) for c in f["start"]] + [(f["b"], c) for c in f["end"]]
    for a, b in hud_windows(clip, tickrate):
        out += [(a, "cl_drawhud 0"), (b, f"cl_drawhud {hud_back}")]
    return sorted(out, key=lambda x: x[0])


def hud_windows(clip: dict, tickrate: int = 64) -> list[tuple[int, int]]:
    return merged([(f["a"], f["b"]) for f in resolve(clip, tickrate) if f["kind"] == "hud"], 4)


# ------------------------------------------------------------ afterwards (FFmpeg)

def slow_parts(clip: dict, tickrate: int = 64) -> list[tuple[float, float, float]]:
    """[(from, to, speed)] in seconds from the start of the recording. Where two overlap, the first one wins."""
    zero, out = int(clip.get("rec_start_tick", clip["start_tick"])), []
    for f in resolve(clip, tickrate):
        if f["kind"] == "slowmo":
            a, b = max(0.0, (f["a"] - zero) / tickrate), (f["b"] - zero) / tickrate
            a = max(a, out[-1][1]) if out else a
            if b - a > 0.03:
                out.append((a, b, f["speed"] / 100))
    return out


def extra_seconds(clip: dict, tickrate: int = 64) -> float:
    """How much longer slow motion makes this clip."""
    return sum((b - a) * (1 / s - 1) for a, b, s in slow_parts(clip, tickrate))


def frames_needed(clip: dict, fps: int, tickrate: int = 64) -> int:
    """Frames per second the picture needs before it is slowed down, so slow motion is not a slide show: 50% -> twice as many."""
    slowest = min([s for _a, _b, s in slow_parts(clip, tickrate)], default=1.0)
    k = 1
    while k < 1 / slowest - 0.01 and fps * (k + 1) <= MAX_REC_FPS:
        k += 1
    return fps * k


def has_look(clip: dict | None) -> bool:
    return bool(clip) and any(f["kind"] in ("slowmo", "look") for f in resolve(clip))


def look_filters(clip: dict, tickrate: int = 64) -> list[str]:
    """The color looks as FFmpeg filters that are only on between two times."""
    zero, out = int(clip.get("rec_start_tick", clip["start_tick"])), []
    for f in resolve(clip, tickrate):
        if f["kind"] == "look":
            a, b = (f["a"] - zero) / tickrate, (f["b"] - zero) / tickrate
            for flt in effects.grade_filters({"grade": {"preset": f["preset"], "strength": f["strength"]}}):
                out.append(f"{flt}:enable='between(t,{a:.4f},{b:.4f})'")
    return out


def slow_video(parts, fps: int) -> str:
    """Stretches the slow parts and brings the video to its final frame rate."""
    expr = "T"
    shift = 0.0
    terms = []                                       # time before the first slow part stays; after each part everything moves later
    for a, b, s in parts:
        terms.append((a, b, s, shift))
        shift += (b - a) * (1 / s - 1)
    expr = f"T+{shift:.6f}"
    for a, b, s, before in reversed(terms):
        expr = f"if(lt(T,{a:.6f}),T+{before:.6f},if(lt(T,{b:.6f}),{a + before:.6f}+(T-{a:.6f})/{s:.6f},{expr}))"
    return f"setpts='({expr})/TB',fps={fps}"


def slow_audio(src: str, parts, out: str = "[aout]", rate: int = 48000) -> str:
    """The same for the sound. Slowed sound also gets deeper, like a record player."""
    cuts, t = [], 0.0
    for a, b, s in parts:
        if a > t:
            cuts.append((t, a, 1.0))
        cuts.append((a, b, s))
        t = b
    cuts.append((t, None, 1.0))
    n = len(cuts)
    g = [f"{src}aresample={rate},asplit={n}" + "".join(f"[as{i}]" for i in range(n))]
    for i, (a, b, s) in enumerate(cuts):
        slow = f",asetrate={round(rate * s)},aresample={rate}" if s < 1 else ""
        g.append(f"[as{i}]atrim=start={a:.6f}" + (f":end={b:.6f}" if b is not None else "") + f",asetpts=PTS-STARTPTS{slow}[ac{i}]")
    g.append("".join(f"[ac{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1{out}")
    return ";".join(g)


def overlay_inserts(inserts, rec_fps: int, length: float) -> tuple[list[str], str]:
    """Lays the X-ray recordings over the main one. inserts = [(input number, starts at second, seconds long)].
    Returns (FFmpeg filter parts, name of the result)."""
    parts, cur = [], "[0:v]"
    for n, (idx, at, secs) in enumerate(inserts):
        at = round(at * rec_fps) / rec_fps
        fade = min(BLEND, secs / 4)
        fx = ["format=yuva420p"]
        if at > 0.05:                                # no fade where the clip itself begins or ends
            fx.append(f"fade=t=in:st=0:d={fade:.3f}:alpha=1")
        if at + secs < length - 0.05:
            fx.append(f"fade=t=out:st={secs - fade:.3f}:d={fade:.3f}:alpha=1")
        fx.append(f"setpts=PTS-STARTPTS+{at:.6f}/TB")
        parts.append(f"[{idx}:v]setpts=PTS-STARTPTS,{','.join(fx)}[xr{n}]")
        parts.append(f"{cur}[xr{n}]overlay=0:0:eof_action=pass:format=auto[xm{n}]")
        cur = f"[xm{n}]"
    return parts, cur


def for_page() -> dict:
    """What the sequence editor needs to build its menus."""
    return {"kinds": {k: {"name": v[0], "blurb": v[1], "before": v[2], "after": v[3],
                          "extra": {n: dict(zip(("label", "def", "min", "max", "unit"), x)) for n, x in v[4].items()}} for k, v in KINDS.items()},
            "looks": LOOKS, "xray_hud": XRAY_HUD}
