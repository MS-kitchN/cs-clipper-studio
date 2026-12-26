"""
demo_loader.py - opens a demo for the app: unpack, parse, draw the radar, cache everything.

The result is cached in  cache/<id>/  so opening the same demo again is instant.
"""

import bz2
import hashlib
import json
import shutil
from pathlib import Path

import paths

HERE = paths.DATA_DIR
CACHE_DIR = HERE / "cache"
CACHE_VERSION = 4  # bump when the parsed data changes shape


def prepare_demo(path: str, log) -> str:
    """Return a plain .dem path, unpacking .zst / .bz2 first when needed."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".dem":
        return str(p)
    if suffix not in (".zst", ".bz2"):
        raise RuntimeError("Unsupported file. Choose a .dem, .dem.zst or .dem.bz2 file.")
    dest_name = p.with_suffix("").name
    if not dest_name.lower().endswith(".dem"):
        dest_name += ".dem"
    for folder in (p.parent, HERE / "demos"):
        dest = folder / dest_name
        if dest.exists() and dest.stat().st_size > 0:
            return str(dest)
        tmp = folder / (dest_name + ".part")
        try:
            folder.mkdir(exist_ok=True)
            log(f"Unpacking {p.name} ...")
            if suffix == ".zst":
                import zstandard
                with open(p, "rb") as src, open(tmp, "wb") as out:
                    zstandard.ZstdDecompressor().copy_stream(src, out)
            else:
                with bz2.open(p, "rb") as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
            tmp.replace(dest)
            return str(dest)
        except PermissionError:
            continue  # folder not writable: try the app's own demos folder
    raise RuntimeError("Could not write the unpacked demo anywhere. Unpack it yourself with 7-Zip.")


def demo_id(dem_path: str) -> str:
    p = Path(dem_path)
    st = p.stat()
    return hashlib.sha1(f"{p.resolve()}|{st.st_size}|{int(st.st_mtime)}|{CACHE_VERSION}".encode()).hexdigest()[:12]


def cached(dem_path: str):
    """Cached demo data, or None."""
    try:
        f = CACHE_DIR / demo_id(dem_path) / "demo.json"
        return json.loads(f.read_text()) if f.exists() else None
    except Exception:
        return None


def load_demo(path: str, progress=lambda frac, text: None, log=print) -> dict:
    """Open a demo (any supported file type) and return the data the UI needs."""
    progress(0.02, "Checking file")
    p = Path(path)
    if not p.exists():
        raise RuntimeError(f"File not found: {path}")
    dem = prepare_demo(path, log)
    did = demo_id(dem)
    folder = CACHE_DIR / did
    data_file = folder / "demo.json"
    if data_file.exists():
        data = json.loads(data_file.read_text())
        import radar
        if (data.get("radar") or {}).get("kind") == "generated" and data.get("radar_version", 1) < radar.RADAR_VERSION:
            progress(0.5, "Redrawing the map picture")              # an older, blurrier radar is in the cache
            try:
                xs, ys, _zs = radar.sample_positions3(dem, data["rounds"])
                if len(xs) > 50:
                    data["radar"]["bounds"] = radar.render_radar(xs, ys, folder / "radar.png")
                    data["radar_version"] = radar.RADAR_VERSION
                    data_file.write_text(json.dumps(data))
            except Exception as e:                                  # noqa: BLE001
                log(f"Could not redraw the map picture ({e}); keeping the old one.")
        progress(1.0, "Loaded from cache")
        return data

    from parse_demo import parse_demo
    import radar

    folder.mkdir(parents=True, exist_ok=True)
    progress(0.08, "Parsing demo")
    data = parse_demo(dem, progress=lambda f, t: progress(0.08 + f * 0.5, t))

    progress(0.62, "Preparing radar")
    xs, ys, _zs = radar.sample_positions3(dem, data["rounds"])
    map_name = data["map"] or "unknown"
    rd = radar.valve_radar(map_name)
    if rd:
        fit = radar.fit_fraction(map_name, xs, ys)
        log(f"Radar fit for {map_name}: {fit:.0%} of walked positions are on the radar picture")
        if fit < radar.FIT_NEEDED:
            log("The bundled radar does not fit this demo (map update?). Drawing one from the player movement instead.")
            rd = None
    if not rd and len(xs) > 50:
        bounds = radar.render_radar(xs, ys, folder / "radar.png")
        rd = {"kind": "generated", "levels": [{"name": "all", "url": f"/cache/{did}/radar.png"}],
              "bounds": bounds, "z_split": None}
    progress(0.92, "Making map card")
    pic = radar.render_card(folder / "radar.png", map_name, folder / "card.jpg")

    data.update({
        "id": did,
        "file_name": Path(path).name,
        "file_size": p.stat().st_size,
        "source_path": str(p.resolve()),
        "radar": rd,
        "radar_version": radar.RADAR_VERSION,
        "card_url": pic or f"/cache/{did}/card.jpg",
    })
    data_file.write_text(json.dumps(data))
    progress(1.0, "Done")
    return data
