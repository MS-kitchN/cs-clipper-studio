"""Rebuild web/assets/items.json, the skin / knife / glove / agent catalogue used by the skin picker.

Run it yourself when Valve adds new items:   python tools/build_items.py

Source: the community item database ByMykel/CSGO-API (public JSON generated from the game files). Only
what the picker needs is kept: names, definition indexes, paint-kit numbers, rarity colour, float range
and one picture URL per finish. The pictures are not copied; the browser loads them from Steam when
the picker is open (and shows plain text if it is offline).
"""
import json
import sys
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/"
OUT = Path(__file__).resolve().parent.parent / "web" / "assets" / "items.json"
IMG_PREFIX = "https://community.akamai.steamstatic.com/economy/image/"
GROUPS = {"Pistols": "Pistols", "Rifles": "Rifles", "SMGs": "SMGs", "Heavy": "Heavy", "Equipment": "Pistols",
          "Knives": "Knives", "Gloves": "Gloves"}
WEAR_ORDER = ["Factory New", "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred"]


def fetch(name):
    print("downloading", name)
    with urllib.request.urlopen(BASE + name, timeout=120) as r:
        return json.load(r)


def img(url):
    if not url:
        return ""
    return url[len(IMG_PREFIX):] if url.startswith(IMG_PREFIX) else url


def build(skins_raw, agents_raw):
    weapons, skins = {}, {}
    for x in skins_raw:
        grp = GROUPS.get(x["category"]["name"])
        if not grp:
            continue
        w = x["weapon"]
        d = int(w["weapon_id"])
        wid = w["id"]
        if wid.startswith("sfui_"):               # the plain "vanilla" knife entries use a HUD id
            wid = wid  # keep: the real class name comes from the finished entries below
        wp = weapons.setdefault(d, {"d": d, "c": "", "n": w["name"], "g": grp})
        if not wid.startswith("sfui_"):
            wp["c"] = wid
        pi = x.get("paint_index")
        paint = int(pi) if pi not in (None, "") else 0
        pat = (x.get("pattern") or {}).get("name") or ("Vanilla" if paint == 0 else f"Finish {paint}")
        per = skins.setdefault(d, {})
        e = per.get(paint)
        wear = (x.get("wear") or {}).get("name")
        rank = WEAR_ORDER.index(wear) if wear in WEAR_ORDER else 9
        if e is None:
            e = per[paint] = {"p": paint, "n": pat, "c": (x.get("rarity") or {}).get("color", "#b0c3d9"),
                              "lo": x.get("min_float"), "hi": x.get("max_float"), "st": 0, "i": "", "_r": 99,
                              "lg": 1 if x.get("legacy_model") else 0}
        if x.get("stattrak"):
            e["st"] = 1
        if rank < e["_r"] and x.get("image"):
            e["_r"], e["i"] = rank, img(x["image"])
    out_skins = {}
    for d, per in skins.items():
        rows = []
        for e in per.values():
            e.pop("_r", None)
            if e["lo"] is None:
                e["lo"], e["hi"] = 0.0, 1.0
            rows.append(e)
        rows.sort(key=lambda e: (e["p"] != 0, e["n"].lower()))
        out_skins[str(d)] = rows
    agents = []
    for a in agents_raw:
        path = a.get("model_player")
        if not path or not path.startswith("agents/models/") or not path.endswith(".vmdl"):
            continue
        agents.append({"p": path, "n": a["name"], "t": "t" if a["team"]["id"] == "terrorists" else "ct",
                       "c": (a.get("rarity") or {}).get("color", "#b0c3d9"), "i": img(a.get("image"))})
    agents.sort(key=lambda a: (a["t"], a["n"].lower()))
    wl = sorted(weapons.values(), key=lambda w: (w["g"], w["n"].lower()))
    return {"v": 1, "source": "ByMykel/CSGO-API", "weapons": wl, "skins": out_skins, "agents": agents,
            "img_prefix": IMG_PREFIX}


def main():
    skins_raw = fetch("skins_not_grouped.json")
    agents_raw = fetch("agents.json")
    data = build(skins_raw, agents_raw)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    n = sum(len(v) for v in data["skins"].values())
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB): {len(data['weapons'])} weapons, {n} finishes, {len(data['agents'])} agents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
