"""
Draws the app icon in every size Windows asks for:  python tools/make_icons.py      (needs: pip install playwright pillow)

A big logo shrunk to 24 pixels turns to mush, so there are three drawings: big (the real logo), middle (thicker, no ticks)
and small (a bold ring and a large play sign). Each size is drawn on its own, never scaled down from another one.
Writes web/assets/icon.ico (taskbar + the .exe), web/assets/icon.png and icon-16/32/48.png (browser tab icon).
"""
import io
import re
import struct
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "web" / "assets"
SIZES = (16, 20, 24, 28, 30, 32, 36, 40, 48, 60, 64, 72, 96, 128, 256)

DEFS = """<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#26345a"/><stop offset="1" stop-color="#10172a"/></linearGradient>
<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#62b6ff"/><stop offset="1" stop-color="#9a7bff"/></linearGradient></defs>"""


def small(px: int) -> str:
    """Up to 32 pixels: everything sits on whole pixels."""
    u = 24 / px                                       # one real pixel in the 24-unit drawing
    ring = max(2, round(px / 10)) * u
    r = 12 - u * max(1, round(px / 24)) - ring / 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{px}" height="{px}">{DEFS}'
            f'<circle cx="12" cy="12" r="{r}" fill="url(#bg)" stroke="url(#ring)" stroke-width="{ring}"/>'
            '<path d="M9 6.8v10.4L17.4 12z" fill="#fff" stroke="#fff" stroke-width=".8" stroke-linejoin="round"/></svg>')


def middle(px: int) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="{px}" height="{px}">{DEFS}'
            '<rect width="256" height="256" rx="60" fill="url(#bg)"/>'
            '<circle cx="128" cy="128" r="88" fill="none" stroke="url(#ring)" stroke-width="21" stroke-linecap="round" '
            'stroke-dasharray="108 30.2" transform="rotate(9.8 128 128)"/>'
            '<path d="M106 87v82l66-41z" fill="#fff" stroke="#fff" stroke-width="13" stroke-linejoin="round"/></svg>')


def big(px: int) -> str:
    svg = re.sub(r"<metadata>.*?</metadata>", "", (ASSETS / "logo.svg").read_text(encoding="utf-8"), flags=re.S)
    return svg.replace('width="256" height="256"', f'width="{px}" height="{px}"', 1)


def write_ico(pngs: dict, path: Path) -> None:
    """An .ico holding the PNG of every size exactly as drawn (Pillow would scale them all from one picture)."""
    head, offset, body = struct.pack("<HHH", 0, 1, len(pngs)), 6 + 16 * len(pngs), b""
    for px, data in sorted(pngs.items()):
        head += struct.pack("<BBBBHHII", px % 256, px % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    path.write_bytes(head + body)


def main():
    from PIL import Image
    from playwright.sync_api import sync_playwright
    pngs = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 256, "height": 256}, device_scale_factor=1)
        for px in SIZES:
            svg = small(px) if px <= 32 else middle(px) if px <= 72 else big(px)
            page.set_content(f'<body style="margin:0;background:transparent"><div style="width:{px}px;height:{px}px;line-height:0">{svg}</div></body>')
            shot = page.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": px, "height": px})
            out = io.BytesIO()
            Image.open(io.BytesIO(shot)).convert("RGBA").save(out, "PNG")
            pngs[px] = out.getvalue()
        b.close()
    write_ico(pngs, ASSETS / "icon.ico")
    (ASSETS / "icon.png").write_bytes(pngs[256])
    for px in (16, 32, 48):
        (ASSETS / f"icon-{px}.png").write_bytes(pngs[px])
    print("icon.ico:", ", ".join(map(str, sorted(pngs))))


if __name__ == "__main__":
    main()
