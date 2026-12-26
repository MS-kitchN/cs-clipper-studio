"""
parse_demo.py - demo parsing for the CS2 highlight tool.

Can be used two ways:
  1. As a library:   from parse_demo import parse_demo, build_clips
  2. As a CLI:       python parse_demo.py match.dem --player kitchN
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from demoparser2 import DemoParser

TICKRATE = 64  # CS2 Premier / matchmaking / FACEIT demos run at 64 tick
MULTIKILL_NAMES = {2: "double kill", 3: "triple kill", 4: "quad kill", 5: "ace"}


# ----------------------------------------------------------------- parsing

def _get_rounds(parser: DemoParser) -> list[dict]:
    """One dict per round: start_tick, live_tick (freeze time over), end_tick."""
    starts = sorted(parser.parse_event("round_start")["tick"].tolist())
    ends = sorted(parser.parse_event("round_end")["tick"].tolist())
    freeze_ends = sorted(parser.parse_event("round_freeze_end")["tick"].tolist())

    rounds = []
    for i, start in enumerate(starts):
        next_start = starts[i + 1] if i + 1 < len(starts) else float("inf")
        end = next((e for e in ends if start < e <= next_start), None)
        if end is None:
            continue  # warmup / incomplete round
        live = next((f for f in freeze_ends if start <= f <= end), start)
        rounds.append({"start_tick": int(start), "live_tick": int(live), "end_tick": int(end)})

    for n, r in enumerate(rounds, start=1):
        r["round"] = n
    return rounds


def _assign_round(tick: int, rounds: list[dict]) -> int:
    for r in rounds:
        if r["start_tick"] <= tick <= r["end_tick"]:
            return r["round"]
    return 0  # not inside a round (warmup)


def mark_knife_rounds(rounds: list[dict], kills) -> None:
    """
    FACEIT/PUG demos often start with a knife round (sides are picked afterwards).
    It is not a scored round, so in-game round numbers are one lower than demo round numbers.
    Adds 'knife' (bool) and 'game_round' (the number the game shows; 0 for the knife round).
    `kills` is an iterable of (tick, weapon_name).
    """
    if not rounds:
        return
    first = rounds[0]
    ignore = {"world", "planted_c4", "worldspawn", "trigger_hurt", "nan", "none", ""}  # deaths with no attacker
    weapons = [str(w).lower() for t, w in kills
               if first["start_tick"] <= t <= first["end_tick"] and str(w).lower() not in ignore]
    knife = bool(weapons) and all("knife" in w or "bayonet" in w for w in weapons)
    for r in rounds:
        r["knife"] = knife and r is first
        r["game_round"] = 0 if r["knife"] else r["round"] - (1 if knife else 0)


def _flags(row) -> list[str]:
    flags = []
    if row.get("headshot"):
        flags.append("headshot")
    if row.get("noscope"):
        flags.append("noscope")
    if row.get("attackerinair"):
        flags.append("airborne")
    if row.get("attackerblind"):
        flags.append("blind")
    if row.get("thrusmoke"):
        flags.append("thru_smoke")
    if row.get("penetrated", 0):
        flags.append("wallbang")
    return flags


def _i(v):
    """int(v) or None for NaN / missing."""
    try:
        return None if pd.isna(v) else int(v)
    except (TypeError, ValueError):
        return None


def _s(v):
    """str(v) or '' for NaN / missing (steamids are kept as strings: they are bigger than JS can hold)."""
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def parse_demo(path, progress=None) -> dict:
    """Parse a .dem file into a plain dict (JSON-serialisable)."""
    say = progress or (lambda *a: None)
    path = Path(path)
    parser = DemoParser(str(path))
    header = parser.parse_header()
    say(0.15, "Reading rounds")
    rounds = _get_rounds(parser)

    say(0.3, "Reading kills")
    df = parser.parse_event("player_death", player=["X", "Y", "Z", "team_num"])
    df = df.sort_values("tick")

    stats: dict[str, dict] = {}

    def who(steamid, name):
        st = stats.setdefault(steamid, {"steamid": steamid, "name": name, "kills": 0, "deaths": 0, "assists": 0})
        st["name"] = name or st["name"]
        return st

    kills = []
    for _, k in df.iterrows():
        rnd = _assign_round(int(k["tick"]), rounds)
        if rnd == 0:
            continue  # warmup
        att, vic, ast = _s(k["attacker_steamid"]), _s(k["user_steamid"]), _s(k.get("assister_steamid"))
        if vic:
            who(vic, _s(k["user_name"]))["deaths"] += 1
        if not att or att == vic:
            continue  # suicide / world damage: counts as a death only
        who(att, _s(k["attacker_name"]))["kills"] += 1
        if ast:
            who(ast, _s(k.get("assister_name")))["assists"] += 1
        kills.append({
            "id": len(kills),
            "tick": int(k["tick"]),
            "time_s": round(k["tick"] / TICKRATE, 2),
            "round": rnd,
            "attacker": _s(k["attacker_name"]),
            "attacker_steamid": att,
            "attacker_team": _i(k.get("attacker_team_num")),
            "victim": _s(k["user_name"]),
            "victim_steamid": vic,
            "victim_team": _i(k.get("user_team_num")),
            "assister": _s(k.get("assister_name")),
            "assister_steamid": ast,
            "weapon": _s(k["weapon"]),
            "distance": round(float(k.get("distance", 0) or 0), 1),
            "flags": _flags(k) + (["assisted_flash"] if k.get("assistedflash") else []),
            "ax": None if pd.isna(k.get("attacker_X")) else round(float(k["attacker_X"]), 1),
            "ay": None if pd.isna(k.get("attacker_Y")) else round(float(k["attacker_Y"]), 1),
            "vx": None if pd.isna(k.get("user_X")) else round(float(k["user_X"]), 1),
            "vy": None if pd.isna(k.get("user_Y")) else round(float(k["user_Y"]), 1),
            "az": None if pd.isna(k.get("attacker_Z")) else round(float(k["attacker_Z"]), 1),
            "vz": None if pd.isna(k.get("user_Z")) else round(float(k["user_Z"]), 1),
        })

    mark_knife_rounds(rounds, [(k["tick"], k["weapon"]) for k in kills])
    for k in kills:
        k["game_round"] = next((r["game_round"] for r in rounds if r["round"] == k["round"]), k["round"])

    players = sorted(stats.values(), key=lambda p: -p["kills"])
    last = rounds[-1]["end_tick"] if rounds else 0
    return {
        "demo_path": str(path.resolve()),
        "map": header.get("map_name"),
        "tickrate": TICKRATE,
        "duration_s": round(last / TICKRATE),
        "rounds": rounds,
        "players": players,
        "kills": kills,
    }


# ------------------------------------------------------------ clip building

def build_clips(kills, rounds, pad_seconds=3.0, max_gap_seconds=12.0, end_tail_seconds=2.0):
    """
    Group each player's kills into clips.
    Kills by the same player in the same round go in one clip, unless there is
    a gap longer than max_gap_seconds between two kills (then they split).
    Clips never start before the round goes live. A clip may run past the end of the round
    (round_end fires the moment the last enemy dies), so a kill at the very end of a round
    still gets its full pad and at least `end_tail_seconds` after the round ended, as long
    as that stays before the next round starts.
    """
    pad = int(pad_seconds * TICKRATE)
    gap = int(max_gap_seconds * TICKRATE)
    tail = int(end_tail_seconds * TICKRATE)
    bounds = {r["round"]: r for r in rounds}
    by_start = sorted(rounds, key=lambda r: r["start_tick"])
    after_round = {r["round"]: (by_start[i + 1]["start_tick"] - TICKRATE if i + 1 < len(by_start) else r["end_tick"] + 4 * TICKRATE)
                   for i, r in enumerate(by_start)}          # latest tick a clip of this round may reach

    def clip_end(last_kill_tick, b):
        want = last_kill_tick + pad
        if want >= b["end_tick"]:                              # the round ends inside the pad: do not cut it off there
            want = max(want, b["end_tick"] + tail)
        return max(last_kill_tick + 1, min(want, after_round[b["round"]]))

    groups: dict[tuple, list[dict]] = {}
    for k in kills:
        groups.setdefault((k["attacker_steamid"], k["round"]), []).append(k)

    clips = []
    for (steamid, rnd), ks in groups.items():
        ks.sort(key=lambda k: k["tick"])
        runs, run = [], [ks[0]]
        for k in ks[1:]:
            if k["tick"] - run[-1]["tick"] > gap:
                runs.append(run)
                run = []
            run.append(k)
        runs.append(run)

        b = bounds[rnd]
        for run in runs:
            n = len(run)
            clips.append({
                "player": run[0]["attacker"],
                "steamid": steamid,
                "team": run[0].get("attacker_team"),          # 2 = T, 3 = CT in this round (used by the killfeed colours)
                "round": rnd,
                "game_round": bounds[rnd].get("game_round", rnd),
                "kills": n,
                "label": MULTIKILL_NAMES.get(n, "kill") if n > 1 else "kill",
                "first_tick": run[0]["tick"],
                "last_tick": run[-1]["tick"],
                "last_victim": run[-1].get("victim_steamid"),
                "start_tick": max(run[0]["tick"] - pad, b["live_tick"]),
                "end_tick": clip_end(run[-1]["tick"], b),
                "weapons": [k["weapon"] for k in run],
                "flags": sorted({f for k in run for f in k["flags"]}),
            })

    clips.sort(key=lambda c: (c["round"], c["first_tick"]))
    return clips


# --------------------------------------------------------------------- CLI

def main():
    ap = argparse.ArgumentParser(description="Parse a CS2 demo into JSON.")
    ap.add_argument("demo", type=Path, help="path to .dem file")
    ap.add_argument("-o", "--output", type=Path, help="output JSON path")
    ap.add_argument("--player", help="print this player's clips (substring match)")
    args = ap.parse_args()

    if not args.demo.exists():
        sys.exit(f"File not found: {args.demo}")

    data = parse_demo(args.demo)
    data["suggested_clips"] = build_clips(data["kills"], data["rounds"])

    out = args.output or args.demo.with_suffix(".json")
    out.write_text(json.dumps(data, indent=2))
    print(f"Map: {data['map']} | {len(data['rounds'])} rounds | {len(data['kills'])} kills")
    print(f"Wrote {out}")

    if args.player:
        q = args.player.lower()
        print(f"\nClips for players matching '{args.player}':")
        for c in data["suggested_clips"]:
            if q in c["player"].lower():
                extra = f" [{', '.join(c['flags'])}]" if c["flags"] else ""
                print(f"  R{c['game_round']:>2}  {c['label']:<11} {', '.join(c['weapons'])}{extra}")


if __name__ == "__main__":
    main()
