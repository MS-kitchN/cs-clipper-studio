"""In-game elements, X-ray and voices: the generated console commands."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recorder


def style(**kw):
    st = recorder.full_style({})
    for k, v in kw.items():
        st[k].update(v) if isinstance(v, dict) else st.__setitem__(k, v)
    return st


class Elements(unittest.TestCase):
    def test_defaults_change_nothing(self):
        st = recorder.full_style({})
        self.assertEqual(recorder.element_commands(st), [])
        self.assertEqual(recorder.xray_commands(st), [])
        self.assertEqual(recorder.sky_commands(st), [])

    def test_commands(self):
        st = recorder.full_style({"elements": {"smoke": {"on": True, "t": "#ff0000", "ct": "#0000ff"},
                                                "killfeed": {"on": True, "t": "#102030", "ct": "#a0b0c0"},
                                                "flash": {"on": True, "strength": 50}}})
        c = recorder.element_commands(st)
        self.assertIn("mirv_colors smokes t 255 0 0", c)           # smokes: RGB only
        self.assertIn("mirv_colors smokes ct 0 0 255", c)
        self.assertIn("mirv_deathmsg colors t 16 32 48 255", c)
        self.assertIn("mirv_noflash 0.5", c)

    def test_bad_colours_are_ignored(self):
        st = recorder.full_style({"elements": {"smoke": {"on": True, "t": "red; quit", "ct": ""}}})
        self.assertEqual(recorder.element_commands(st), [])

    def test_xray(self):
        st = recorder.full_style({"xray": {"mode": "outline", "color_on": True, "t": "#ff0000", "ct": "#00ff00", "hide_smoke": True}})
        c = recorder.xray_commands(st)
        self.assertEqual(c[0], "spec_show_xray 1")
        self.assertIn("mirv_colors glow t 255 0 0 255", c)
        self.assertIn("mirv_glow projectiles smokes CT 0", c)

    def test_sky_tint_is_separate(self):
        st = recorder.full_style({"sky": {"tint": True, "color": "#112233"}})
        self.assertEqual(recorder.sky_commands(st)[0], "mirv_sky color 17 34 51 255")

    def test_cfg_has_voices_before_playdemo_and_xray_per_clip(self):
        cfg = dict(recorder.DEFAULT_CONFIG); cfg["output_dir"] = "/tmp/out"
        clips = [{"id": "a", "player": "p", "steamid": "76561198000000001", "round": 1, "label": "x", "kills": 1,
                  "first_tick": 1300, "start_tick": 1000, "end_tick": 1640}]
        st = {"voices": True, "xray": {"mode": "outline"}, "hud_style": "spectator"}
        job = recorder.plan_job({"demo": "/nonexistent.dem", "map": "de_inferno", "tickrate": 64, "clips": clips, "sequence": ["a"]}, cfg, st)
        text = job["passes"][0]["cfg_text"] if "passes" in job else job["cfg_text"]
        self.assertLess(text.index("tv_listen_voice_indices -1"), text.index("playdemo"))
        self.assertIn("tv_listen_voice_indices_h -1", text)
        self.assertGreaterEqual(text.count("spec_show_xray 1"), 3)     # ticks 2 and 12 + the clip
        self.assertTrue(any("Player voices" in w for w in job["warnings"]))


if __name__ == "__main__":
    unittest.main()
