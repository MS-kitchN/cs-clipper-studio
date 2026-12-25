"""
avatars.py - Steam profile pictures for the players in a demo.

A demo file stores only the players' Steam IDs, not their pictures. This looks each ID up on the
public Steam Community page (steamcommunity.com/profiles/<id>?xml=1), downloads the small avatar
once and keeps it in cache/avatars/. If the lookup fails (offline, private profile, switched off in
Settings) the app shows a coloured badge with the player's initial instead.
"""

import io
import re
import time
import urllib.request
from pathlib import Path

import paths

AVATAR_DIR = paths.DATA_DIR / "cache" / "avatars"
_FAILED: dict[str, float] = {}      # steamid -> time of last failed lookup (do not hammer Steam)
RETRY_AFTER = 600


def _get(url: str, timeout=6) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "cs-clipper-studio"})
    with urllib.request.urlopen(req, timeout=timeout) as r:       # noqa: S310 (fixed https hosts only)
        return r.read(2_000_000)


def avatar_url_from_xml(xml: str) -> str | None:
    m = re.search(r"<avatarFull>\s*(?:<!\[CDATA\[)?\s*(https://[^\s\]<]+)", xml)
    if not m:
        m = re.search(r"<avatarMedium>\s*(?:<!\[CDATA\[)?\s*(https://[^\s\]<]+)", xml)
    return m.group(1) if m else None


def get_avatar(steamid: str, fetch=_get) -> bytes | None:
    """JPEG bytes of the player's avatar (64x64) or None."""
    if not re.fullmatch(r"\d{17}", steamid or ""):
        return None
    f = AVATAR_DIR / f"{steamid}.jpg"
    if f.exists():
        return f.read_bytes()
    if time.time() - _FAILED.get(steamid, 0) < RETRY_AFTER:
        return None
    try:
        xml = fetch(f"https://steamcommunity.com/profiles/{steamid}/?xml=1").decode("utf-8", "replace")
        url = avatar_url_from_xml(xml)
        if not url or not re.match(r"https://[a-z0-9.-]*(steamstatic\.com|steamcommunity\.com|akamaihd\.net)/", url):
            raise RuntimeError("no avatar in profile")
        from PIL import Image
        im = Image.open(io.BytesIO(fetch(url))).convert("RGB").resize((64, 64), Image.LANCZOS)
        AVATAR_DIR.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        f.write_bytes(buf.getvalue())
        return buf.getvalue()
    except Exception:
        _FAILED[steamid] = time.time()
        return None
