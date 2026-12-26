"""
Skin picker backend: turns the loadouts chosen in the app into DemoTools2's own config file.

DemoTools2 (janglijoshi, MIT) reads DemoTools2.cfg from the folder of its DLL when it is loaded. The
line format below is the one printed inside the DLL itself (its header comment of the file it writes):

    player <xuid> <name>
    gun|knife|gloves <definition index> paint=<n> wear=<float> seed=<n> stattrak=<n> [stickers=a,b,c,d,e]
                                         [charm=id charmseed=n] name=<text>
    agent agents/models/....vmdl
      prefix t. or ct. (t.gun, ct.knife, t.agent ...) for one side only; no prefix = both sides

So the app can write the loadout itself and nobody needs to open DemoTools2's Insert menu.
Nothing here starts CS2 or touches the game. The only file written is that one cfg (the original is
copied to DemoTools2.cfg.cs-clipper-backup once).

A loadout is {"t": {slot: item}, "ct": {slot: item}} where slot is "knife", "gloves", "agent" or
"gun:<definition index>"; an item is {"def", "paint", "wear", "seed", "st", "name"} (agent: {"path"}).
"""
import json
import re
import shutil
from pathlib import Path

import paths

CFG_NAME = "DemoTools2.cfg"
BACKUP_SUFFIX = ".cs-clipper-backup"
MARKER = "# cs-clipper skin picker wrote this player"
ITEM_RE = re.compile(r"^\s*(?:t\.|ct\.)?(?:gun|knife|gloves|agent)\b")
NAME_MAX = 20                      # CS2 name tags are 20 characters at most

_CAT = None


def catalogue() -> dict:
    global _CAT
    if _CAT is None:
        p = paths.RES_DIR / "web" / "assets" / "items.json"
        _CAT = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"weapons": [], "skins": {}, "agents": []}
    return _CAT


def _weapon(defidx: int):
    return next((w for w in catalogue()["weapons"] if w["d"] == defidx), None)


def _kind(w) -> str:
    return "knife" if w["g"] == "Knives" else "gloves" if w["g"] == "Gloves" else "gun"


def clean_steamid(v) -> str | None:
    s = str(v or "").strip()
    return s if re.fullmatch(r"7656\d{13}", s) else None


def clean_name(v, limit=64) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(v or ""))).strip()[:limit]


def clean_item(slot: str, item) -> dict | None:
    """Validated copy of one item, or None if it is not a real catalogue entry."""
    if not isinstance(item, dict):
        return None
    cat = catalogue()
    if slot == "agent":
        path = str(item.get("path", ""))
        return {"path": path} if any(a["p"] == path for a in cat["agents"]) else None
    try:
        d = int(item.get("def"))
        paint = int(item.get("paint", 0))
    except (TypeError, ValueError):
        return None
    w = _weapon(d)
    if not w or _kind(w) != (slot if slot in ("knife", "gloves") else "gun"):
        return None
    if slot.startswith("gun:") and slot != f"gun:{d}":
        return None
    if not any(s["p"] == paint for s in cat["skins"].get(str(d), [])):
        return None
    try:
        wear = min(1.0, max(0.0, float(item.get("wear", 0.0001))))
        seed = min(1000, max(0, int(item.get("seed", 0))))
        st = int(item.get("st", -1))
    except (TypeError, ValueError):
        return None
    st = -1 if st < 0 else min(st, 999999)
    return {"def": d, "paint": paint, "wear": wear, "seed": seed, "st": st, "name": clean_name(item.get("name"), NAME_MAX)}


def clean_loadout(lo) -> dict:
    out = {"t": {}, "ct": {}}
    for side in ("t", "ct"):
        for slot, item in ((lo or {}).get(side) or {}).items():
            if slot in ("knife", "gloves", "agent") or re.fullmatch(r"gun:\d{1,3}", str(slot)):
                it = clean_item(slot, item)
                if it:
                    out[side][slot] = it
    return out


def item_line(prefix: str, slot: str, it: dict) -> str:
    if slot == "agent":
        return f"{prefix}agent {it['path']}"
    kind = "gun" if slot.startswith("gun:") else slot
    line = f"{prefix}{kind} {it['def']} paint={it['paint']} wear={it['wear']:.6f} seed={it['seed']} stattrak={it['st']}"
    if it["name"]:
        line += f" name={it['name']}"                      # last on the line: the text runs to the end of it
    return line


def loadout_lines(lo: dict) -> list[str]:
    """Item lines for one player. Identical items on both sides are written once without a prefix."""
    lo = clean_loadout(lo)
    out = []
    for slot in sorted(set(lo["t"]) | set(lo["ct"]), key=lambda s: (s != "knife", s != "gloves", s != "agent", s)):
        t, c = lo["t"].get(slot), lo["ct"].get(slot)
        if slot != "agent" and t and t == c:
            out.append(item_line("", slot, t))
        else:
            if t:
                out.append(item_line("t.", slot, t))
            if c:
                out.append(item_line("ct.", slot, c))
    return out


def player_block(steamid: str, name: str, lo: dict) -> list[str]:
    lines = loadout_lines(lo)
    if not lines:
        return []
    return [f"player {steamid} {clean_name(name, 32) or 'player'}", *lines]


def wanted_switches(loadouts: list[dict], any_model: bool) -> dict:
    """Settings DemoTools2 needs so that picked models are used at all."""
    sw = {}
    slots = {s for lo in loadouts for side in ("t", "ct") for s in clean_loadout(lo)[side]}
    if "knife" in slots:
        sw["knife_models"] = 1
    if "gloves" in slots:
        sw["gloves"] = 1
    if "agent" in slots:
        sw["agents"] = 1
    if sw:
        sw["any_model"] = 1 if any_model else 0
    return sw


# ------------------------------------------------------------------ cfg file

def _split_blocks(text: str):
    """(kept lines, {xuid: block lines}) - a block is 'player <xuid> ...' plus the item lines that follow
    (and the comment line we put in front of our own blocks)."""
    kept, blocks, cur, marker = [], {}, None, None
    for ln in text.splitlines():
        m = re.match(r"^\s*player\s+(\d+)\b", ln)
        if ln.strip().startswith(MARKER):
            marker, cur = ln, None
        elif m:
            cur = blocks.setdefault(m.group(1), [])
            if marker:
                cur.append(marker)
                marker = None
            cur.append(ln)
        elif cur is not None and ITEM_RE.match(ln):
            cur.append(ln)
        else:
            cur = None
            kept.append(ln)
    return kept, blocks


def merge_cfg(existing: str, players: dict, switches: dict) -> str:
    """
    existing: current DemoTools2.cfg text ('' if none). players: {steamid: (name, loadout)}.
    Everything not written by us stays as it is; players we write replace their old block.
    """
    kept, _old = _split_blocks(existing)
    for key, val in switches.items():
        pat = re.compile(rf"^{re.escape(key)}=\S*", re.M)
        text = "\n".join(kept)
        if pat.search(text):
            kept = pat.sub(f"{key}={val}", text).split("\n")
        else:
            at = next((i for i, l in enumerate(kept) if re.match(r"^\s*#\s*player\b", l)), len(kept))
            kept.insert(at, f"{key}={val}")
    mine = {}
    for sid, (name, lo) in players.items():
        blk = player_block(sid, name, lo)
        if blk:
            mine[sid] = [f"{MARKER} (steamid {sid}) - edit it in cs-clipper Studio", *blk]
    # players in the file that are not ours stay
    _k, old = _split_blocks(existing)
    keep_blocks = [b for sid, b in old.items() if sid not in mine]
    while kept and not kept[-1].strip():
        kept.pop()
    out = kept + [""]
    for b in keep_blocks + list(mine.values()):
        out += b + [""]
    return "\n".join(out).rstrip() + "\n"


def cfg_path_for(dll_path: str) -> Path:
    return Path(dll_path).parent / CFG_NAME


def write_cfg(dll_path: str, players: dict, switches: dict, log=print) -> Path | None:
    """Write DemoTools2.cfg next to the DLL. Returns the path, or None if there was nothing to write."""
    players = {k: v for k, v in players.items() if player_block(k, v[0], v[1])}
    if not players:
        return None
    path = cfg_path_for(dll_path)
    existing = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    bak = path.with_name(path.name + BACKUP_SUFFIX)
    if existing and not bak.exists():
        shutil.copy2(path, bak)
    path.write_text(merge_cfg(existing, players, switches), encoding="utf-8")
    log(f"Skins: wrote {len(players)} player loadout(s) to {path}")
    return path


# ------------------------------------------------------------------ what a job writes

def players_for_job(skin: dict, demo_players: list[dict]) -> dict:
    """{steamid: (name, loadout)} for the players of one demo: their own loadout, else the 'everyone' one."""
    skin = skin or {}
    own = skin.get("players") or {}
    everyone = clean_loadout(skin.get("everyone")) if skin.get("everyone") else None
    out = {}
    for p in demo_players or []:
        sid = clean_steamid(p.get("steamid"))
        if not sid:
            continue
        lo = (own.get(sid) or {}).get("loadout")
        if lo and loadout_lines(lo):
            out[sid] = (p.get("name") or "", lo)
        elif everyone and loadout_lines(everyone):
            out[sid] = (p.get("name") or "", everyone)
    return out


def apply_for_job(cfg: dict, style: dict, demo_players: list[dict], log=print) -> Path | None:
    skin = (style or {}).get("skin") or {}
    dll = cfg.get("skin_dll_path") or ""
    if not skin.get("on") or not dll or not Path(dll).is_file():
        return None
    players = players_for_job(skin, demo_players)
    if not players:
        return None
    sw = wanted_switches([lo for _n, lo in players.values()], bool(skin.get("any_model", True)))
    return write_cfg(dll, players, sw, log)


def preview(skin: dict, demo_players: list[dict]) -> str:
    """The text that would be written, for the 'Show config' button."""
    players = players_for_job(skin, demo_players)
    if not players:
        return "(nothing to write: no player in this demo has a loadout yet)"
    sw = wanted_switches([lo for _n, lo in players.values()], bool((skin or {}).get("any_model", True)))
    return merge_cfg("", players, sw)
