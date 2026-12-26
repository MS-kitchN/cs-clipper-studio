"""
radar.py - map radars and map pictures.

Radars: web/assets/radars/<map>.png (and <map>_lower.png for two-floor maps such as Nuke and
Vertigo). Where a map has no radar picture, one is drawn from the demo itself: it plots where
players walked, which outlines the walkable areas of any map.

Map pictures (the cards): web/assets/maps/<map>.webp, or your own file in map_images/
(for example  map_images/de_inferno.jpg ), which wins over the bundled picture.
"""

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import paths

MAP_IMAGES = paths.DATA_DIR / "map_images"
ASSETS = paths.RES_DIR / "web" / "assets"
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")

# How a 1024 px radar picture maps onto the game world (from the map's overview file):
#   pixel_x = (x - pos_x) / scale      pixel_y = (pos_y - y) / scale
# z_split: positions at or below this height are on the lower floor (maps with a _lower radar).
VALVE_RADARS = {
    "de_dust2": dict(pos_x=-2476, pos_y=3239, scale=4.4),
    "de_inferno": dict(pos_x=-2087, pos_y=3870, scale=4.9),
    "de_mirage": dict(pos_x=-3230, pos_y=1713, scale=5.0),
    "de_nuke": dict(pos_x=-3453, pos_y=2887, scale=7.0, z_split=-495),
    "de_overpass": dict(pos_x=-4831, pos_y=1781, scale=5.2),
    "de_vertigo": dict(pos_x=-3168, pos_y=1762, scale=4.0, z_split=11700),
    "de_ancient": dict(pos_x=-2953, pos_y=2164, scale=5.0),
    "de_anubis": dict(pos_x=-2796, pos_y=3328, scale=5.22),
    "de_cache": dict(pos_x=-2000, pos_y=3250, scale=5.5),
    "de_cbble": dict(pos_x=-3840, pos_y=3072, scale=6.0),
    "de_train": dict(pos_x=-2308, pos_y=2078, scale=4.082077, z_split=-50),
}
FIT_NEEDED = 0.85    # share of walked positions that must land on the radar, else the generated radar is used


def radar_files(map_name: str) -> list[tuple[str, Path]]:
    """[(floor name, file)] for the bundled radar of a map, upper floor first."""
    out = []
    for floor, suffix in (("upper", ""), ("lower", "_lower")):
        f = ASSETS / "radars" / f"{map_name}{suffix}.png"
        if f.exists():
            out.append((floor, f))
    return out


def fit_fraction(map_name: str, xs, ys) -> float:
    """How much of the walked area lands on the radar picture (guards against wrong map numbers)."""
    info, files = VALVE_RADARS.get(map_name), radar_files(map_name)
    if not info or not files or len(xs) == 0:
        return 0.0
    mask = None
    for _, f in files:
        a = np.asarray(Image.open(f).convert("RGBA"))[..., 3] > 40
        mask = a if mask is None else (mask | a)
    mask = np.asarray(Image.fromarray((mask * 255).astype("uint8")).filter(ImageFilter.MaxFilter(13))) > 0
    px = np.round((np.asarray(xs) - info["pos_x"]) / info["scale"]).astype(int)
    py = np.round((info["pos_y"] - np.asarray(ys)) / info["scale"]).astype(int)
    ok = (px >= 0) & (px < mask.shape[1]) & (py >= 0) & (py < mask.shape[0])
    hit = np.zeros(len(px), bool)
    hit[ok] = mask[py[ok], px[ok]]
    return float(hit.mean())


def valve_radar(map_name: str):
    """The bundled radar description for the UI, or None. Floors: [{'name','url'}]."""
    info, files = VALVE_RADARS.get(map_name), radar_files(map_name)
    if not info or not files:
        return None
    size = 1024
    return {
        "kind": "map",
        "levels": [{"name": n, "url": f"/web/assets/radars/{f.name}"} for n, f in files],
        "bounds": [info["pos_x"], info["pos_x"] + size * info["scale"], info["pos_y"] - size * info["scale"], info["pos_y"]],
        "z_split": info.get("z_split") if len(files) > 1 else None,
    }


def map_pictures() -> list[dict]:
    """Every picture that can be used on a map card: your map_images/ first, then the bundled ones."""
    out, seen = [], set()
    for folder, base in ((MAP_IMAGES, "/map_images/"), (ASSETS / "maps", "/web/assets/maps/")):
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() in IMG_EXT and f.stem.lower() not in seen:
                seen.add(f.stem.lower())
                out.append({"name": f.stem.lower(), "url": base + f.name, "mine": base == "/map_images/"})
    return out


def picture_for(map_name: str) -> str | None:
    for m in map_pictures():
        if m["name"] == (map_name or "").lower():
            return m["url"]
    return None


def sample_positions(demo_path: str, rounds: list[dict], step: int = 8):
    """X/Y of every player, every `step` ticks, while rounds are live."""
    xs, ys, _ = sample_positions3(demo_path, rounds, step)
    return xs, ys


def sample_positions3(demo_path: str, rounds: list[dict], step: int = 8):
    """X, Y and Z of every player, every `step` ticks, while rounds are live."""
    from demoparser2 import DemoParser

    ticks = []
    for r in rounds:
        ticks += range(r["live_tick"], r["end_tick"], step)
    if not ticks:
        return np.array([]), np.array([]), np.array([])
    df = DemoParser(demo_path).parse_ticks(["X", "Y", "Z"], ticks=ticks).dropna()
    return df["X"].to_numpy(dtype=float), df["Y"].to_numpy(dtype=float), df["Z"].to_numpy(dtype=float)


def _bounds(xs, ys, pad=0.07):
    """Square world-space bounds around the walked area."""
    x0, x1 = np.percentile(xs, [0.2, 99.8])
    y0, y1 = np.percentile(ys, [0.2, 99.8])
    span = max(x1 - x0, y1 - y0) * (1 + pad * 2)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [float(cx - span / 2), float(cx + span / 2), float(cy - span / 2), float(cy + span / 2)]


RADAR_VERSION = 2          # bump when render_radar looks different: cached generated radars are redrawn once


def _upscale(a, size):
    """Smooth enlargement of a float picture (0..1): contours are cut at full size, so they stay clean."""
    return np.clip(np.asarray(Image.fromarray(a.astype("float32"), "F").resize((size, size), Image.BICUBIC)), 0, 1)


def render_radar(xs, ys, out_png: Path, size: int = 1024) -> list[float]:
    """
    Write a transparent PNG (light areas = walked ground) and return the world bounds
    [xmin, xmax, ymin, ymax] that the picture covers (square). Image y grows downwards,
    world y grows upwards:  px = (x - xmin) / (xmax - xmin) * size,  py = (ymax - y) / (ymax - ymin) * size
    """
    b = _bounds(xs, ys)
    n = 320
    hist, _, _ = np.histogram2d(
        (b[3] - ys) / (b[3] - b[2]) * n, (xs - b[0]) / (b[1] - b[0]) * n,
        bins=n, range=[[0, n], [0, n]],
    )
    # blur the visit counts so the trails join up into areas
    img = Image.fromarray(np.clip(np.log1p(hist) / max(np.log1p(hist).max(), 1e-6) * 255, 0, 255).astype("uint8"))
    soft = np.asarray(img.filter(ImageFilter.GaussianBlur(1.7)), dtype=float) / 255.0
    soft = soft / max(soft.max(), 1e-6)
    # everything below is done at the final size (the old version cut the shapes at 320 px and enlarged them: blocky)
    big = _upscale(soft, size)
    walk = np.clip((big - 0.035) / 0.07, 0, 1)                      # walkable mask (soft edge)
    blur = Image.fromarray((walk * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.6 * size / n))
    rim = np.clip(walk - np.asarray(blur, dtype=float) / 255.0, 0, 1)
    shade = 0.30 + 0.35 * np.clip(big, 0, 1) ** 0.5                 # busier ground is a little brighter
    alpha = np.clip(walk * shade + rim * 1.6, 0, 1)
    rgba = np.zeros((size, size, 4), dtype="uint8")
    rgba[..., :3] = 235
    rgba[..., 3] = (alpha * 255).astype("uint8")
    Image.fromarray(rgba, "RGBA").save(out_png)
    return b


def render_card(radar_png: Path | None, map_name: str, out_jpg: Path, size=(640, 360)) -> str | None:
    """
    Map card. Returns the URL of a picture when one exists (yours or a bundled one), otherwise
    draws a generated card into out_jpg and returns None.
    """
    url = picture_for(map_name)
    if url:
        return url
    w, h = size
    hue = int(hashlib.sha1(map_name.encode()).hexdigest()[:4], 16) % 360
    bg = Image.new("RGB", size)
    px = bg.load()
    c1 = Image.new("HSV", (1, 1), (int(hue / 360 * 255), 120, 70)).convert("RGB").getpixel((0, 0))
    c2 = Image.new("HSV", (1, 1), (int((hue + 40) % 360 / 360 * 255), 150, 28)).convert("RGB").getpixel((0, 0))
    for y in range(h):
        for x in range(0, w):
            t = (x / w * 0.6 + y / h * 0.4)
            px[x, y] = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
    if radar_png and radar_png.exists():
        rd = Image.open(radar_png).convert("RGBA")
        side = int(h * 1.18)
        rd = rd.resize((side, side), Image.LANCZOS)
        layer = Image.new("RGBA", size, (0, 0, 0, 0))
        layer.paste(rd, (w - side + int(side * 0.04), (h - side) // 2), rd)
        bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    shade = Image.new("L", size, 0)
    d = ImageDraw.Draw(shade)
    d.rectangle([0, int(h * 0.45), w, h], fill=170)
    shade = shade.filter(ImageFilter.GaussianBlur(40))
    bg = Image.composite(Image.new("RGB", size, (6, 6, 10)), bg, shade)
    bg.save(out_jpg, quality=88)
    return None
