"""
weather.py - falling snow, rain, embers, dust, fog and lightning drawn over the finished picture.

This is a *screen-space* effect made by this app (numpy + OpenCV), not something inside the game: the particles
are laid over the whole video (including the HUD) and do not hide behind walls. CS2 and HLAE have no documented
way to spawn weather in a demo, so this is the honest, testable way to get the look.

Every particle position is a pure function of the time, so any frame can be drawn on its own (this is how the
settings preview works) and a layer for a video is just frames 0, 1, 2 ... written to FFmpeg.
"""

import math

import numpy as np

KINDS = [("none", "Not selected"), ("snow", "Snow"), ("blizzard", "Blizzard"), ("rain", "Rain"),
         ("embers", "Embers"), ("dust", "Dust motes")]


def default_options() -> dict:
    return {
        "particles": "none",        # none | snow | blizzard | rain | embers | dust
        "amount": 50,               # 0..100 (50 = a normal amount)
        "speed": 50,                # 0..100 (50 = normal)
        "size": 50,                 # 0..100
        "wind": 0,                  # -100 (left) .. 100 (right)
        "opacity": 85,              # 5..100
        "color": "",                # "" = natural colour of the kind, or "#rrggbb"
        "lightning": {"on": False, "intensity": 60, "interval": 8},     # strength 0..100, seconds between strikes 2..60
        "fog": {"on": False, "density": 35, "color": "#aab4c0"},        # density 0..100
    }


def merged(opts: dict | None) -> dict:
    o = default_options()
    for k, v in (opts or {}).items():
        if isinstance(v, dict) and isinstance(o.get(k), dict):
            o[k].update(v)
        else:
            o[k] = v
    return o


def active(opts: dict | None) -> bool:
    o = merged(opts)
    return o["particles"] not in ("none", "", None) or bool(o["lightning"]["on"]) or bool(o["fog"]["on"])


def _hex(c, fallback):
    c = str(c or "").lstrip("#")
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) == 6 else fallback
    except ValueError:
        return fallback


# base numbers at 1080p: count, fall speed (px/s, + = down), radius range (px), default colour
_KIND = {
    "snow":     dict(n=1000, vy=(55, 150), r=(1.7, 5.4), col=(255, 255, 255), a=(0.6, 1.0)),
    "blizzard": dict(n=2200, vy=(260, 620), r=(0.9, 2.4), col=(245, 250, 255), a=(0.35, 0.85)),
    "rain":     dict(n=1100, vy=(1300, 1900), r=(0.7, 1.3), col=(196, 212, 232), a=(0.22, 0.55)),
    "embers":   dict(n=220, vy=(-130, -35), r=(2.0, 4.8), col=(255, 150, 45), a=(0.7, 1.0)),
    "dust":     dict(n=320, vy=(3, 14), r=(1.4, 3.8), col=(255, 244, 224), a=(0.3, 0.75)),
}


class Layer:
    """Draws the effect for a w x h picture. frame(t) -> uint8 RGBA array (straight alpha)."""

    def __init__(self, opts: dict | None, w: int, h: int, seed: int = 11):
        import cv2  # noqa: F401  (imported here so the rest of the app works without it)
        self.o = merged(opts)
        self.w, self.h = int(w), int(h)
        self.k = self.h / 1080.0
        rng = np.random.default_rng(seed)
        o = self.o
        self.kind = o["particles"] if o["particles"] in _KIND else None
        self.opacity = max(0.05, min(1.0, float(o["opacity"]) / 100.0))

        if self.kind:
            p = _KIND[self.kind]
            amount = max(0.0, float(o["amount"])) / 50.0
            n = int(p["n"] * amount)
            sp = max(0.05, float(o["speed"]) / 50.0)
            sz = 0.45 + float(o["size"]) / 50.0 * 0.55           # 0.45 .. 1.55
            wind = float(o["wind"]) / 100.0
            self.n = n
            self.depth = rng.uniform(0.35, 1.0, n)                 # 1 = close to the camera
            self.x0 = rng.uniform(0, self.w, n)
            self.y0 = rng.uniform(0, self.h, n)
            vy = rng.uniform(*p["vy"], n)
            self.vy = vy * sp * self.depth * self.k
            base_vx = {"snow": 0, "blizzard": 330, "rain": 0, "embers": 0, "dust": 9}[self.kind]
            gust = {"snow": 260, "blizzard": 700, "rain": 520, "embers": 220, "dust": 90}[self.kind]
            self.vx = (base_vx * (1 if wind >= 0 else 1) + wind * gust) * self.depth * self.k * (sp if self.kind != "rain" else 1)
            self.sway = rng.uniform(8, 38, n) * self.k * (1.0 if self.kind in ("snow", "embers", "dust") else 0.0)
            self.sway_w = rng.uniform(0.6, 1.7, n)
            self.phase = rng.uniform(0, 6.28, n)
            self.r = rng.uniform(*p["r"], n) * sz * self.depth * self.k
            self.a = rng.uniform(*p["a"], n) * self.depth
            self.flick = rng.uniform(2.0, 7.0, n) if self.kind == "embers" else None
            self.col = _hex(o["color"], p["col"]) if o["color"] else p["col"]
        if o["fog"]["on"]:
            self._fog_setup(rng)
        # strike moments (seconds): random but fixed for the seed, so previews and renders agree
        self.strikes = []
        if o["lightning"]["on"]:
            gap = max(2.0, float(o["lightning"]["interval"]))
            t = gap * rng.uniform(0.3, 0.9)
            while t < 3600:
                self.strikes.append(t)
                t += gap * rng.uniform(0.6, 1.4)

    # ---- fog: a slowly drifting, soft cloud texture (built small, scaled up per frame)
    def _fog_setup(self, rng):
        import cv2
        fh, fw = max(8, self.h // 6), max(8, self.w // 6)
        tex = np.zeros((fh, fw * 2), np.float32)
        for cells, wgt in ((3, 1.0), (7, .55), (15, .3)):
            small = rng.random((max(2, int(cells * fh / fw * 2)), cells * 2)).astype(np.float32)
            tex += wgt * cv2.resize(small, (fw * 2, fh), interpolation=cv2.INTER_CUBIC)
        tex = (tex - tex.min()) / (tex.max() - tex.min() + 1e-6)
        edge = tex[:, :fw].copy()                                  # make it tile horizontally
        blend = np.linspace(0, 1, fw, dtype=np.float32)[None, :]
        tex[:, fw:] = tex[:, fw:] * (1 - blend) + edge * blend
        self.fog_tex = tex
        self.fog_w = fw
        grad = np.linspace(.55, 1.0, fh, dtype=np.float32)[:, None]   # thicker near the ground
        self.fog_grad = grad

    def _fog_alpha(self, t):
        import cv2
        fw = self.fog_w
        shift = int((t * 7.0 * self.k + 0.0) * 1.0) % fw
        win = self.fog_tex[:, shift:shift + fw]
        dens = float(self.o["fog"]["density"]) / 100.0
        a = np.clip((win * 1.25 - 0.05) * self.fog_grad * dens * 0.75, 0, 1)
        return cv2.resize(a, (self.w, self.h), interpolation=cv2.INTER_LINEAR)

    def _flash(self, t):
        e = 0.0
        for s in self.strikes:
            dt = t - s
            if dt < 0:
                break
            if dt > 1.6:
                continue
            v = math.exp(-dt * 10.0) + (0.7 * math.exp(-(dt - 0.2) * 8.0) if dt >= 0.2 else 0.0)
            e = max(e, v)
        return min(0.8, e * float(self.o["lightning"]["intensity"]) / 100.0 * 0.85)

    def frame(self, t: float):
        import cv2
        w, h = self.w, self.h
        out = np.zeros((h, w, 4), np.uint8)
        a_total = np.zeros((h, w), np.float32)

        if self.o["fog"]["on"]:                                   # fog first (behind the particles)
            fa = self._fog_alpha(t)
            fc = np.array(_hex(self.o["fog"]["color"], (170, 180, 192)), np.float32)
            out[..., :3] = fc.astype(np.uint8)
            a_total = fa

        if self.kind and self.n:
            mask = np.zeros((h, w), np.uint8)
            near = np.zeros((h, w), np.uint8)
            x = (self.x0 + self.vx * t + self.sway * np.sin(self.sway_w * t + self.phase)) % w
            y = (self.y0 + self.vy * t) % h
            alpha = self.a.copy()
            if self.flick is not None:
                alpha = alpha * (0.6 + 0.4 * np.sin(t * self.flick + self.phase))
            v = np.clip(alpha * 255, 0, 255).astype(np.int32)
            for i in range(self.n):
                xi, yi, ri, vi = float(x[i]), float(y[i]), float(self.r[i]), int(v[i])
                if self.kind == "rain":
                    ln = max(3.0, abs(self.vy[i]) * 0.022)
                    dx = self.vx[i] / max(1.0, abs(self.vy[i])) * ln
                    cv2.line(mask, (int(xi), int(yi)), (int(xi - dx), int(yi - ln)), vi, max(1, int(round(ri))), cv2.LINE_AA)
                elif self.kind == "blizzard":
                    ln = max(2.0, 0.018 * math.hypot(self.vx[i], self.vy[i]))
                    sp = math.hypot(self.vx[i], self.vy[i]) or 1.0
                    cv2.line(mask, (int(xi), int(yi)), (int(xi - self.vx[i] / sp * ln), int(yi - self.vy[i] / sp * ln)), vi,
                             max(1, int(round(ri * 1.6))), cv2.LINE_AA)
                else:
                    target = near if self.depth[i] > 0.82 else mask       # the closest flakes get a soft focus
                    cv2.circle(target, (int(xi * 16), int(yi * 16)), int(max(0.6, ri) * 16), vi, -1, cv2.LINE_AA, 4)
            if self.kind in ("snow", "dust", "embers"):
                sig = max(0.8, 1.7 * self.k)
                near = cv2.GaussianBlur(near, (0, 0), sig)
                mask = np.maximum(mask, near)
            if self.kind == "embers":                                    # a soft glow around each ember
                glow = cv2.GaussianBlur(mask, (0, 0), max(2.0, 6 * self.k))
                mask = np.maximum(mask, np.clip(glow.astype(np.float32) * 3.5, 0, 230).astype(np.uint8))
            pa = (mask.astype(np.float32) / 255.0) * self.opacity
            nz = pa > 0.002
            if nz.any():
                pc = np.array(self.col, np.float32)
                fa = a_total[nz]
                ap = pa[nz]
                oa = ap + fa * (1 - ap)
                rgb = (pc[None, :] * ap[:, None] + out[nz][:, :3].astype(np.float32) * (fa * (1 - ap))[:, None]) / np.maximum(oa, 1e-4)[:, None]
                out[nz, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
                a_total[nz] = oa

        fl = self._flash(t) if self.strikes else 0.0
        if fl > 0.004:                                                    # a flash lights up the whole picture
            fc = np.array((226, 234, 255), np.float32)
            oa = fl + a_total * (1 - fl)
            rgb = (fc * fl + out[..., :3].astype(np.float32) * (a_total * (1 - fl))[..., None]) / np.maximum(oa, 1e-4)[..., None]
            out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
            a_total = oa
        out[..., 3] = np.clip(a_total * 255, 0, 255).astype(np.uint8)
        return out


def write_layer(ffmpeg: str, path, opts: dict, w: int, h: int, fps: int, seconds: float, progress=None):
    """Render the effect as a lossless video with alpha (FFV1) that the render step lays over each clip."""
    import subprocess
    lay = Layer(opts, w, h)
    frames = int(seconds * fps) + 2
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-framerate", str(fps),
           "-i", "pipe:0", "-an", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "bgra", str(path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for n in range(frames):
            p.stdin.write(lay.frame(n / fps).tobytes())
            if progress and n % 60 == 0:
                progress(n / frames)
    finally:
        try:
            p.stdin.close()
        except OSError:
            pass
    err = p.stderr.read().decode(errors="replace")
    if p.wait() != 0:
        raise RuntimeError("FFmpeg could not write the weather layer:\n" + err[-800:])


def preview_image(opts: dict, base, t: float = 4.0):
    """base = PIL RGB image. Returns a PIL image with the effect drawn on it (what the settings dialog shows)."""
    from PIL import Image
    lay = Layer(opts, base.width, base.height)
    top = Image.fromarray(lay.frame(t), "RGBA")
    return Image.alpha_composite(base.convert("RGBA"), top).convert("RGB")
