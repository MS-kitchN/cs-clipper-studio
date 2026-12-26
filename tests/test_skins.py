"""Skin picker: catalogue sanity, validation, the DemoTools2.cfg text and how an existing cfg is kept."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import skins

SID = "76561198000000001"
SID2 = "76561198000000002"
KNIFE = {"def": 507, "paint": 38, "wear": 0.01, "seed": 661, "st": -1, "name": ""}
GLOVES = {"def": 5030, "paint": 10045, "wear": 0.2, "seed": 3, "st": -1, "name": ""}
AK = {"def": 7, "paint": 490, "wear": 0.05, "seed": 12, "st": 250, "name": "Ace\nof spades"}


def ak_paint():
    return skins.catalogue()["skins"]["7"][1]["p"]


class Catalogue(unittest.TestCase):
    def test_contents(self):
        c = skins.catalogue()
        self.assertGreaterEqual(len(c["weapons"]), 60)
        self.assertGreaterEqual(len(c["agents"]), 60)
        # the agent model paths are the ones DemoTools2 itself lists
        self.assertTrue(all(a["p"].startswith("agents/models/") and a["p"].endswith(".vmdl") for a in c["agents"]))
        for d, rows in c["skins"].items():
            self.assertTrue(rows, d)
            self.assertEqual(len({r["p"] for r in rows}), len(rows), "duplicate paint in " + d)
        self.assertTrue(any(w["d"] == 507 and w["n"] == "Karambit" for w in c["weapons"]))
        self.assertTrue(any(r["p"] == 38 for r in c["skins"]["507"]))


class Validation(unittest.TestCase):
    def test_rejects_unknown_and_wrong_slot(self):
        self.assertIsNone(skins.clean_item("knife", {**KNIFE, "paint": 999999}))
        self.assertIsNone(skins.clean_item("knife", {**GLOVES}))            # gloves are not a knife
        self.assertIsNone(skins.clean_item("gloves", {**KNIFE}))
        self.assertIsNone(skins.clean_item("gun:7", {**KNIFE}))
        self.assertIsNone(skins.clean_item("agent", {"path": "agents/models/x/../../evil.vmdl"}))
        self.assertIsNone(skins.clean_item("knife", "x"))

    def test_clamps_and_cleans(self):
        it = skins.clean_item("gun:7", {**AK, "paint": ak_paint(), "wear": 7, "seed": 99999, "name": "A" * 50 + "\r\nplayer 1 x"})
        self.assertEqual(it["wear"], 1.0)
        self.assertEqual(it["seed"], 1000)
        self.assertNotIn("\n", it["name"])
        self.assertLessEqual(len(it["name"]), skins.NAME_MAX)

    def test_steamid(self):
        self.assertEqual(skins.clean_steamid(SID), SID)
        for bad in ("", "123", "7656119800000000x", "76561198000000001\nplayer 1", None):
            self.assertIsNone(skins.clean_steamid(bad))


class Lines(unittest.TestCase):
    def test_both_sides_are_unprefixed(self):
        lo = {"t": {"knife": KNIFE}, "ct": {"knife": KNIFE}}
        self.assertEqual(skins.loadout_lines(lo), ["knife 507 paint=38 wear=0.010000 seed=661 stattrak=-1"])

    def test_one_side_and_agents(self):
        a_t = next(a for a in skins.catalogue()["agents"] if a["t"] == "t")["p"]
        a_ct = next(a for a in skins.catalogue()["agents"] if a["t"] == "ct")["p"]
        lo = {"t": {"gloves": GLOVES, "agent": {"path": a_t}}, "ct": {"agent": {"path": a_ct}}}
        lines = skins.loadout_lines(lo)
        self.assertIn(f"t.agent {a_t}", lines)
        self.assertIn(f"ct.agent {a_ct}", lines)
        self.assertIn("t.gloves 5030 paint=10045 wear=0.200000 seed=3 stattrak=-1", lines)
        self.assertFalse([l for l in lines if l.startswith("ct.gloves")])

    def test_name_is_last_and_single_line(self):
        it = {**AK, "paint": ak_paint()}
        line = skins.loadout_lines({"t": {"gun:7": it}, "ct": {"gun:7": it}})[0]
        self.assertTrue(line.startswith("gun 7 paint="))
        self.assertIn("stattrak=250 name=Ace of spades", line)
        self.assertEqual(len(line.splitlines()), 1)

    def test_empty_loadout_writes_nothing(self):
        self.assertEqual(skins.player_block(SID, "x", {"t": {}, "ct": {}}), [])


class Merge(unittest.TestCase):
    EXISTING = ("# DemoTools2 settings.\nmenu_key=45\n      # virtual-key code\nknife_models=0  # 0 = never\n"
                "gloves=0\nagents=0\nany_model=0\nmixed_ok_versions=14000\n\n"
                "# player <xuid> <name>, then: gun|knife|gloves ...\n"
                f"player {SID2} someoneElse\nknife 500 paint=0 wear=0.000100 seed=1 stattrak=-1\n\n"
                f"player {SID} oldname\nknife 505 paint=0 wear=0.000100 seed=1 stattrak=-1\n")

    def test_keeps_the_rest_and_replaces_our_player(self):
        lo = {"t": {"knife": KNIFE}, "ct": {"knife": KNIFE}}
        text = skins.merge_cfg(self.EXISTING, {SID: ("kitchN", lo)}, {"knife_models": 1, "any_model": 1})
        self.assertIn("menu_key=45", text)
        self.assertIn("mixed_ok_versions=14000", text)
        self.assertIn("knife_models=1  # 0 = never".replace("  # 0 = never", ""), text)
        self.assertNotIn("knife_models=0", text)
        self.assertIn("any_model=1", text)
        self.assertIn(f"player {SID2} someoneElse\nknife 500", text)            # someone else's block is untouched
        self.assertEqual(text.count(f"player {SID} "), 1)
        self.assertNotIn("oldname", text)
        self.assertIn(f"player {SID} kitchN\nknife 507 paint=38", text)

    def test_idempotent(self):
        lo = {"t": {"knife": KNIFE}, "ct": {"knife": KNIFE}}
        a = skins.merge_cfg(self.EXISTING, {SID: ("kitchN", lo)}, {"knife_models": 1})
        b = skins.merge_cfg(a, {SID: ("kitchN", lo)}, {"knife_models": 1})
        self.assertEqual(a, b)

    def test_fresh_file(self):
        lo = {"t": {"gloves": GLOVES}, "ct": {"gloves": GLOVES}}
        text = skins.merge_cfg("", {SID: ("a", lo)}, {"gloves": 1, "any_model": 1})
        self.assertIn("gloves=1", text)
        self.assertIn(f"player {SID} a\ngloves 5030", text)


class Job(unittest.TestCase):
    def skin(self):
        lo = {"t": {"knife": KNIFE}, "ct": {"knife": KNIFE}}
        return {"on": True, "any_model": True, "players": {SID: {"name": "kitchN", "loadout": lo}},
                "everyone": {"t": {"gloves": GLOVES}, "ct": {"gloves": GLOVES}}}

    def test_everyone_fills_the_rest(self):
        ps = [{"steamid": SID, "name": "kitchN"}, {"steamid": SID2, "name": "b"}, {"steamid": "bogus", "name": "c"}]
        out = skins.players_for_job(self.skin(), ps)
        self.assertEqual(set(out), {SID, SID2})
        self.assertIn("knife", out[SID][1]["t"])
        self.assertIn("gloves", out[SID2][1]["t"])

    def test_apply_writes_next_to_the_dll(self):
        with tempfile.TemporaryDirectory() as d:
            dll = Path(d) / "DemoTools2.dll"
            dll.write_bytes(b"MZ")
            (Path(d) / "DemoTools2.cfg").write_text("menu_key=45\n")
            out = skins.apply_for_job({"skin_dll_path": str(dll)}, {"skin": self.skin()},
                                      [{"steamid": SID, "name": "kitchN"}], lambda *_: None)
            self.assertEqual(out, Path(d) / "DemoTools2.cfg")
            text = out.read_text()
            self.assertIn("menu_key=45", text)
            self.assertIn("knife_models=1", text)
            self.assertIn("any_model=1", text)
            self.assertTrue((Path(d) / "DemoTools2.cfg.cs-clipper-backup").read_text().startswith("menu_key=45"))

    def test_off_or_missing_dll_writes_nothing(self):
        sk = self.skin()
        self.assertIsNone(skins.apply_for_job({"skin_dll_path": "/nope/x.dll"}, {"skin": sk}, [{"steamid": SID}]))
        sk["on"] = False
        with tempfile.TemporaryDirectory() as d:
            dll = Path(d) / "DemoTools2.dll"
            dll.write_bytes(b"MZ")
            self.assertIsNone(skins.apply_for_job({"skin_dll_path": str(dll)}, {"skin": sk}, [{"steamid": SID}]))
            self.assertFalse((Path(d) / "DemoTools2.cfg").exists())


if __name__ == "__main__":
    unittest.main()
