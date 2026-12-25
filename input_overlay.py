"""
input_overlay.py - shows the player's key presses (W A S D, jump, crouch, mouse buttons) on the video.

The demo file records which buttons every player held on every tick, so the overlay is
exact. It is drawn with Pillow and laid over each clip by FFmpeg (see recorder.finalize).
"""

from pathlib import Path

# demoparser2 column  ->  key shown
BUTTON_COLUMNS = {
    "FORWARD": "W", "LEFT": "A", "BACK": "S", "RIGHT": "D",
    "JUMP": "SPACE", "DUCK": "CTRL", "is_walking": "SHIFT", "FIRE": "M1", "RIGHTCLICK": "M2",
}
CORNERS = ("bottom-left", "bottom-right", "top-left", "top-right")


def default_options() -> dict:
    return {
        "on": False, "corner": "bottom-left", "scale": 100, "opacity": 92,
        "color": "#e8467c", "show_mouse": True, "show_extra": True,   # extra = shift / ctrl / space row
        "label_size": 100,
    }


def _font(size: int):
    from PIL import ImageFont
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _hex(c: str):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (232, 70, 124)


def draw(pressed: set, opts: dict, video_height: int = 1080):
    """RGBA image of the overlay for a set of pressed keys, sized for a video of `video_height`."""
    from PIL import Image, ImageDraw

    o = {**default_options(), **(opts or {})}
    unit = max(24, int(round(52 * (video_height / 1080) * float(o["scale"]) / 100.0)))
    gap = max(3, unit // 9)
    SS = 3                                                          # supersampling for smooth corners
    u, g = unit * SS, gap * SS
    rad = u // 6
    accent = _hex(o["color"])
    alpha = int(255 * max(0.1, min(1.0, float(o["opacity"]) / 100.0)))
    font = _font(int(u * 0.42 * float(o["label_size"]) / 100))
    small = _font(int(u * 0.26 * float(o["label_size"]) / 100))

    cluster_w = 3 * u + 2 * g
    mouse_w = int(u * 1.55) if o["show_mouse"] else 0
    width = cluster_w + (g * 3 + mouse_w if o["show_mouse"] else 0)
    rows = 2 + (1 if o["show_extra"] else 0)
    height = rows * u + (rows - 1) * g
    im = Image.new("RGBA", (width + 2, height + 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def key(x, y, w, h, label, on, f=font):
        fill = (*accent, alpha) if on else (14, 14, 20, int(alpha * 0.62))
        line = (255, 255, 255, int(alpha * (0.95 if on else 0.55)))
        d.rounded_rectangle([x, y, x + w, y + h], rad, fill=fill, outline=line, width=max(2, SS))
        tw = d.textlength(label, font=f)
        th = f.size if hasattr(f, "size") else u * 0.4
        d.text((x + (w - tw) / 2, y + (h - th) / 2 - th * 0.08), label, font=f,
               fill=(255, 255, 255, alpha if on else int(alpha * 0.9)))

    key(u + g, 0, u, u, "W", "W" in pressed)
    key(0, u + g, u, u, "A", "A" in pressed)
    key(u + g, u + g, u, u, "S", "S" in pressed)
    key(2 * (u + g), u + g, u, u, "D", "D" in pressed)
    if o["show_extra"]:
        y = 2 * (u + g)
        w3 = (cluster_w - 2 * g) // 3
        key(0, y, w3, u, "SHIFT", "SHIFT" in pressed, small)
        key(w3 + g, y, w3, u, "CTRL", "CTRL" in pressed, small)
        key(2 * (w3 + g), y, w3, u, "JUMP", "SPACE" in pressed, small)

    if o["show_mouse"]:
        import math
        from PIL import ImageChops
        mx, my = cluster_w + g * 3, 0
        mh = int(u * 2 + g)
        body = (14, 14, 20, int(alpha * 0.62))
        outline = (255, 255, 255, int(alpha * 0.55))
        # a gaming-mouse outline: squarish, narrower at the front (top) and wider at the back
        n, taper, pts = 3.1, 0.13, []
        a, b, cx, cy = mouse_w / 2, mh / 2, mx + mouse_w / 2, my + mh / 2
        for k in range(200):
            th = 2 * math.pi * k / 200
            c, sn = math.cos(th), math.sin(th)
            px = a * math.copysign(abs(c) ** (2 / n), c)
            py = b * math.copysign(abs(sn) ** (2 / n), sn)
            px *= (1 - taper) + taper * ((py / b + 1) / 2)
            pts.append((cx + px, cy + py))
        d.polygon(pts, fill=body, outline=outline, width=max(2, SS))
        half, btn_h = mouse_w // 2, int(mh * 0.42)
        shape = Image.new("L", im.size, 0)
        ImageDraw.Draw(shape).polygon(pts, fill=255)
        for side, name in ((0, "M1"), (1, "M2")):
            if name in pressed:
                clip = Image.new("L", im.size, 0)
                ImageDraw.Draw(clip).rectangle(
                    [mx + side * half + (SS * 2 if side else 0), my, mx + (side + 1) * half - (0 if side else SS * 2), my + btn_h], fill=255)
                region = ImageChops.multiply(shape, clip)
                im.paste(Image.new("RGBA", im.size, (*accent, alpha)), (0, 0), region)
                d = ImageDraw.Draw(im)
        d.polygon(pts, outline=outline, width=max(2, SS))                  # redraw the outline over any fill
        d.line([mx + half, my + SS * 2, mx + half, my + btn_h], fill=outline, width=max(2, SS))
        # the two button fronts end in a curved edge, then the palm area
        arc = [(mx + SS * 3 + (mouse_w - SS * 6) * t / 40, my + btn_h + math.sin(math.pi * t / 40) * -u * 0.06) for t in range(41)]
        d.line(arc, fill=outline, width=max(2, SS))
        ww, wh = int(u * 0.17), int(btn_h * 0.5)                          # scroll wheel
        d.rounded_rectangle([mx + half - ww // 2, my + int(btn_h * 0.16), mx + half + ww // 2, my + int(btn_h * 0.16) + wh],
                            ww // 2.2, fill=(255, 255, 255, int(alpha * 0.45)), outline=outline, width=max(1, SS // 2))
    return im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)


def position(corner: str, overlay_size, video_size, margin_frac=0.028) -> tuple[int, int]:
    ow, oh = overlay_size
    vw, vh = video_size
    m = int(vh * margin_frac)
    x = m if corner.endswith("left") else vw - ow - m
    y = m if corner.startswith("top") else vh - oh - m
    return x, y


def overlay_xy_expr(corner: str, margin_frac=0.028) -> str:
    """FFmpeg overlay x:y expression for a corner (margin is a fraction of the video height)."""
    m = f"main_h*{margin_frac}"
    x = m if corner.endswith("left") else f"main_w-overlay_w-{m}"
    y = m if corner.startswith("top") else f"main_h-overlay_h-{m}"
    return f"x={x}:y={y}"


def read_button_states(demo_path: str, wanted: list[tuple[str, int, int]]):
    """
    wanted = [(steamid, first_tick, last_tick), ...]
    Returns {(steamid, tick): frozenset(keys)} for every tick in those ranges.
    One parse for all clips (parsing is the slow part).
    """
    from demoparser2 import DemoParser

    tick_set = set()
    for _sid, a, b in wanted:
        tick_set.update(range(int(a), int(b) + 2))
    cols = list(BUTTON_COLUMNS)
    df = DemoParser(demo_path).parse_ticks(cols + ["steamid"], ticks=sorted(tick_set))
    sids = {str(w[0]) for w in wanted}
    df["steamid"] = df["steamid"].astype(str)
    df = df[df["steamid"].isin(sids)]
    out = {}
    cols = [c for c in cols if c in df.columns]          # a column the parser doesn't know is simply skipped
    arrays = {c: df[c].to_numpy() for c in cols}
    for i, (sid, tick) in enumerate(zip(df["steamid"].to_numpy(), df["tick"].to_numpy())):
        out[(sid, int(tick))] = frozenset(BUTTON_COLUMNS[c] for c in cols if arrays[c][i])
    return out


def stream_frames(proc_stdin, states: dict, steamid: str, first_tick: int, tickrate: int, fps: int,
                  frames: int, opts: dict, video_height: int):
    """Write `frames` raw RGBA frames (one per output video frame) to FFmpeg's stdin."""
    cache: dict[frozenset, bytes] = {}
    size = None
    last = frozenset()
    for n in range(frames):
        tick = first_tick + int(n * tickrate / fps)
        keys = states.get((str(steamid), tick), last)
        last = keys
        raw = cache.get(keys)
        if raw is None:
            img = draw(set(keys), opts, video_height).convert("RGBA")
            size = img.size
            raw = img.tobytes()
            cache[keys] = raw
        proc_stdin.write(raw)
    return size


def overlay_size(opts: dict, video_height: int):
    return draw(set(), opts, video_height).size
