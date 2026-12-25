"""
One-time helper that turns the raw picture folders into the files the app uses.
Run:  python tools/prepare_assets.py <radars_dir> <map_pictures_dir> <weapon_icons_dir>
 - radars: black background is keyed out (so floors can be layered), files renamed de_<map>.png / de_<map>_lower.png
 - map pictures: renamed to de_<map>.webp
 - weapon icons: copied, plus manifest.json with each icon's width/height
"""
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

WEB = Path(__file__).resolve().parent.parent / "web" / "assets"

MAP_PICS = {  # file name (lower case) -> map name
    "cs2_anubis_b_site.webp": "de_anubis", "cs2_dust2.webp": "de_dust2", "cs2_inferno_remake.webp": "de_inferno",
    "de_ancient_cs2.webp": "de_ancient", "de_cache_cs2.webp": "de_cache", "de_mirage_cs2.webp": "de_mirage",
    "de_nuke_cs2.webp": "de_nuke",
}


def key_black(src: Path, dst: Path):
    a = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)
    lum = a.max(axis=2)
    alpha = np.clip((lum - 7.0) / 12.0, 0, 1)
    out = np.dstack([a, alpha * 255]).astype("uint8")
    Image.fromarray(out, "RGBA").save(dst)


def main(radars, pics, weapons):
    for f in Path(radars).glob("*.png"):
        m = re.match(r"(de_[a-z0-9]+?)(_lower)?_radar(_psd)?\.png", f.name.lower())
        if not m:
            continue
        key_black(f, WEB / "radars" / f"{m.group(1)}{m.group(2) or ''}.png")
    for f in Path(pics).glob("*.webp"):
        name = MAP_PICS.get(f.name.lower())
        if name:
            shutil.copy(f, WEB / "maps" / f"{name}.webp")
    manifest = {}
    for f in sorted(Path(weapons).glob("*.svg")):
        txt = f.read_text(encoding="utf-8", errors="replace")
        txt = re.sub(r"<\?xml.*?\?>|<!DOCTYPE.*?>|<!--.*?-->", "", txt, flags=re.S).strip()
        vb = re.search(r'viewBox="([\d.\s-]+)"', txt)
        w, h = [float(x) for x in vb.group(1).split()[2:4]]
        manifest[f.stem] = [round(w, 2), round(h, 2)]
        (WEB / "weapons" / f.name).write_text(txt, encoding="utf-8")
    (WEB / "weapons" / "manifest.json").write_text(json.dumps(manifest))
    print("radars:", sorted(p.name for p in (WEB / "radars").glob("*.png")))
    print("maps:", sorted(p.name for p in (WEB / "maps").glob("*.webp")))
    print("weapons:", len(manifest))


if __name__ == "__main__":
    main(*sys.argv[1:4])
