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
    """Defaults = the 'rigid' look: thin crisp borders, square-ish keys, red when pressed."""
    return {
        "on": False, "corner": "bottom-left", "scale": 100, "opacity": 95,
        "pos_x": None, "pos_y": None,       # free position, 0-100 % across the room left inside the video (None = use `corner`)
        "color": "#e5383b",                 # fill of a pressed key
        "key_color": "#0d0d12",             # fill of a key that is not pressed
        "key_opacity": 70,                  # how solid the idle key fill is (%)
        "border_color": "#ffffff",          # outline of an idle key
        "border_pressed": "#ffffff",        # outline of a pressed key
        "border_width": 2,                  # px at 1080p (0 = no border)
        "radius": 8,                        # corner rounding, % of the key size (0 = square, 50 = round)
        "text_color": "#ffffff",
        "mouse_shape": "capsule",           # capsule | block | gaming | slim
        "show_mouse": True, "show_extra": True,   # extra = shift / ctrl / space row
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
    import math
    from PIL import Image, ImageChops, ImageDraw

    o = {**default_options(), **(opts or {})}
    k = (video_height / 1080) * float(o["scale"]) / 100.0
    unit = max(24, int(round(52 * k)))
    gap = max(3, unit // 9)
    SS = 3                                                          # supersampling for smooth corners
    u, g = unit * SS, gap * SS
    rad = int(u * max(0.0, min(50.0, float(o["radius"]))) / 100.0)
    bw = int(round(float(o["border_width"]) * k * SS)) if float(o["border_width"]) > 0 else 0
    bw = max(SS, bw) if float(o["border_width"]) > 0 else 0
    accent = _hex(o["color"])
    idle = _hex(o["key_color"])
    b_idle, b_on, txt = _hex(o["border_color"]), _hex(o["border_pressed"]), _hex(o["text_color"])
    alpha = int(255 * max(0.1, min(1.0, float(o["opacity"]) / 100.0)))
    idle_a = int(alpha * max(0.0, min(1.0, float(o["key_opacity"]) / 100.0)))
    font = _font(int(u * 0.42 * float(o["label_size"]) / 100))
    small = _font(int(u * 0.26 * float(o["label_size"]) / 100))

    cluster_w = 3 * u + 2 * g
    slim = o["mouse_shape"] == "slim"                               # long, narrow, straight-sided mouse
    mouse_w = int(u * (1.0 if slim else 1.55)) if o["show_mouse"] else 0
    width = cluster_w + (g * 3 + mouse_w if o["show_mouse"] else 0)
    rows = 2 + (1 if o["show_extra"] else 0)
    height = rows * u + (rows - 1) * g
    pad = bw                                                        # room so the outer border is not clipped
    im = Image.new("RGBA", (width + 2 * pad + 2, height + 2 * pad + 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def fill_for(on):
        return (*accent, alpha) if on else (*idle, idle_a)

    def line_for(on):
        return (*(b_on if on else b_idle), alpha)

    def shape(x, y, w, h, r, on):
        x, y = x + pad, y + pad
        d.rounded_rectangle([x, y, x + w, y + h], r, fill=fill_for(on),
                            outline=line_for(on) if bw else None, width=bw or 1)

    def key(x, y, w, h, label, on, f=font):
        shape(x, y, w, h, rad, on)
        tw = d.textlength(label, font=f)
        th = f.size if hasattr(f, "size") else u * 0.4
        d.text((x + pad + (w - tw) / 2, y + pad + (h - th) / 2 - th * 0.08), label, font=f,
               fill=(*txt, alpha if on else int(alpha * 0.9)))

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
        mx, my = cluster_w + g * 3 + pad, pad
        mh = min(height, int(u * 2.6 + g)) if slim else int(u * 2 + g)
        line = (*b_idle, alpha)
        shape_kind = o["mouse_shape"]
        # the body: a path (polygon) so one mask can be used for the pressed-button fill
        if shape_kind == "gaming":
            n, taper, pts = 3.1, 0.13, []
            a, b, cx, cy = mouse_w / 2, mh / 2, mx + mouse_w / 2, my + mh / 2
            for i in range(200):
                th = 2 * math.pi * i / 200
                c, sn = math.cos(th), math.sin(th)
                px = a * math.copysign(abs(c) ** (2 / n), c)
                py = b * math.copysign(abs(sn) ** (2 / n), sn)
                px *= (1 - taper) + taper * ((py / b + 1) / 2)
                pts.append((cx + px, cy + py))
            d.polygon(pts, fill=(*idle, idle_a))
            body_mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(body_mask).polygon(pts, fill=255)
        else:
            r = mouse_w // 2 if shape_kind == "capsule" else int(mouse_w * 0.3) if slim else rad
            d.rounded_rectangle([mx, my, mx + mouse_w, my + mh], r, fill=(*idle, idle_a))
            body_mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(body_mask).rounded_rectangle([mx, my, mx + mouse_w, my + mh], r, fill=255)
        half, btn_h = mouse_w // 2, int(mh * (0.34 if slim else 0.42))
        for side, name in ((0, "M1"), (1, "M2")):
            if name in pressed:
                clip = Image.new("L", im.size, 0)
                ImageDraw.Draw(clip).rectangle([mx + side * half, my, mx + (side + 1) * half, my + btn_h], fill=255)
                im.paste(Image.new("RGBA", im.size, (*accent, alpha)), (0, 0), ImageChops.multiply(body_mask, clip))
                d = ImageDraw.Draw(im)
        if bw:
            lw = max(1, bw)
            # outline of the body, the split between the two buttons and the line under them
            if shape_kind == "gaming":
                d.line(pts + [pts[0]], fill=line, width=lw, joint="curve")
            else:
                d.rounded_rectangle([mx, my, mx + mouse_w, my + mh], r, outline=line, width=lw)
            d.line([mx + half, my + lw, mx + half, my + btn_h], fill=line, width=lw)
            d.line([mx + lw, my + btn_h, mx + mouse_w - lw, my + btn_h], fill=line, width=lw)
        ww, wh = int(u * 0.17), int(btn_h * 0.5)                          # scroll wheel
        d.rounded_rectangle([mx + half - ww // 2, my + int(btn_h * 0.16), mx + half + ww // 2, my + int(btn_h * 0.16) + wh],
                            ww // 2.2, fill=(*b_idle, int(alpha * 0.55)), outline=line if bw else None, width=max(1, SS // 2))
    return im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)


CORNER_ANCHORS = {"top-left": (0.0, 0.0), "top-right": (1.0, 0.0), "bottom-left": (0.0, 1.0), "bottom-right": (1.0, 1.0)}
MARGIN = 0.028                              # gap to the video edge, as a fraction of the video height


def anchor(opts: dict) -> tuple[float, float]:
    """Where the overlay sits as (x, y) fractions 0..1 of the free room inside the video margin.
    0,0 = top-left corner, 1,1 = bottom-right corner, 0.5,0.5 = centred. A free position (pos_x/pos_y,
    in percent) wins over the older `corner` setting."""
    def pct(v):
        try:
            return min(1.0, max(0.0, float(v) / 100.0))
        except (TypeError, ValueError):
            return None
    ax, ay = pct(opts.get("pos_x")), pct(opts.get("pos_y"))
    if ax is not None and ay is not None:
        return ax, ay
    return CORNER_ANCHORS.get(opts.get("corner"), CORNER_ANCHORS["bottom-left"])


def position(opts_or_corner, overlay_size, video_size, margin_frac=MARGIN) -> tuple[int, int]:
    """Top-left pixel of the overlay in the video. Accepts the options dict (or an old corner name)."""
    opts = opts_or_corner if isinstance(opts_or_corner, dict) else {"corner": opts_or_corner}
    ax, ay = anchor(opts)
    ow, oh = overlay_size
    vw, vh = video_size
    m = int(vh * margin_frac)
    return round(m + ax * max(0, vw - ow - 2 * m)), round(m + ay * max(0, vh - oh - 2 * m))


def overlay_xy_expr(opts_or_corner, margin_frac=MARGIN) -> str:
    """FFmpeg overlay x:y expression (margin is a fraction of the video height)."""
    opts = opts_or_corner if isinstance(opts_or_corner, dict) else {"corner": opts_or_corner}
    ax, ay = anchor(opts)
    m = f"main_h*{margin_frac}"
    return f"x={m}+{ax:.4f}*max(0\\,main_w-overlay_w-2*{m}):y={m}+{ay:.4f}*max(0\\,main_h-overlay_h-2*{m})"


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
