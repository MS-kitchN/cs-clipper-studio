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


SID = "76561198000000001"


class KillfeedRelative(unittest.TestCase):
    def st(self, mode="relative"):
        return recorder.full_style({"elements": {"killfeed": {"on": True, "mode": mode, "t": "#e8a33d", "ct": "#5d9cec", "mine": "#00ff00", "enemy": "#ff0000"}}})

    def test_team_mode_is_unchanged(self):
        cmds = recorder.element_commands(self.st("team"))
        self.assertTrue(any(c.startswith("mirv_deathmsg colors t ") for c in cmds))
        self.assertEqual(recorder.killfeed_for_clip(self.st("team"), 2, SID), [])

    def test_relative_is_sent_per_clip_not_globally(self):
        self.assertFalse([c for c in recorder.element_commands(self.st()) if " colors t " in c or " colors ct " in c])

    def test_colours_follow_the_clips_team(self):
        t = recorder.killfeed_for_clip(self.st(), 2, SID)
        ct = recorder.killfeed_for_clip(self.st(), 3, SID)
        self.assertEqual(len(t), 2)
        mine_t = [c for c in t if " colors t " in c][0].split()[-4:]
        mine_ct = [c for c in ct if " colors ct " in c][0].split()[-4:]
        self.assertEqual(mine_t, mine_ct)                      # the watched player's team always gets the "mine" colour
        enemy_t = [c for c in ct if " colors t " in c][0].split()[-4:]
        self.assertNotEqual(mine_t, enemy_t)

    def test_unknown_team_sends_nothing(self):
        self.assertEqual(recorder.killfeed_for_clip(self.st(), None, SID), [])

    def test_highlight_marks_only_his_lines_and_leaves_names_alone(self):
        c = recorder.killfeed_for_clip(self.st("highlight"), 2, SID)
        self.assertEqual(c[0], "mirv_deathmsg filter clear")
        self.assertIn(f"mirv_deathmsg filter add attackerMatch=x{SID} attackerIsLocal=1 lastRule=1", c)
        self.assertIn(f"mirv_deathmsg filter add attackerMatch=!x{SID} attackerIsLocal=0 lastRule=1", c)
        self.assertIn("mirv_deathmsg colors border 0 255 0 255", c)
        self.assertFalse([x for x in c if " colors t " in x or " colors ct " in x or "block" in x])

    def test_solo_hides_the_others_and_colours_by_side(self):
        c = recorder.killfeed_for_clip(self.st("solo"), 3, SID)
        self.assertIn(f"mirv_deathmsg filter add attackerMatch=!x{SID} block=1 lastRule=1", c)
        self.assertIn("mirv_deathmsg colors ct 0 255 0 255", c)
        self.assertIn("mirv_deathmsg colors t 255 0 0 255", c)

    def test_only_team_mode_colours_names_globally(self):
        for mode in ("highlight", "solo", "relative"):
            self.assertFalse([c for c in recorder.element_commands(self.st(mode)) if " colors t " in c or " colors ct " in c], mode)

    def test_an_older_style_without_colours_uses_the_defaults(self):
        for mode in ("highlight", "solo", "relative"):
            self.assertGreaterEqual(len(recorder.killfeed_for_clip({"elements": {"killfeed": {"on": True, "mode": mode}}}, 2, SID)), 2, mode)

    def test_unknown_player_sends_nothing(self):
        for mode in ("highlight", "solo"):
            self.assertEqual(recorder.killfeed_for_clip(self.st(mode), 2, None), [])

    def test_two_players_in_one_video_each_get_their_own_rules(self):
        clips = [{"id": str(i), "steamid": str(int(SID) + i), "player": "p", "team": 2, "start_tick": 1000 + 8000 * i, "end_tick": 1400 + 8000 * i, "round": 1 + i} for i in range(2)]
        cfg = recorder.make_run(recorder.load_config(create=False), {"elements": self.st("highlight")["elements"]})
        text = recorder.build_cfg({"demo": "x.dem", "map": "de_x", "tickrate": 64}, cfg, clips, Path("/tmp/out"))
        for c in clips:
            self.assertEqual(text.count(f"attackerMatch=x{c['steamid']} "), 2)
        for line in text.splitlines():
            if "attackerMatch" in line:
                self.assertLess(line.index("filter clear"), line.index("filter add"))
                self.assertEqual(line.count('"'), 2)

    def test_script_has_the_command_at_each_clip(self):
        sel = {"demo": "x.dem", "map": "de_x", "tickrate": 64}
        clips = [{"id": "a", "steamid": "76561198000000001", "player": "a", "team": 2, "start_tick": 1000, "end_tick": 1400, "round": 1},
                 {"id": "b", "steamid": "76561198000000001", "player": "a", "team": 3, "start_tick": 9000, "end_tick": 9400, "round": 16}]
        cfg = recorder.make_run(recorder.load_config(create=False), {"elements": self.st()["elements"]})
        text = recorder.build_cfg(sel, cfg, clips, Path("/tmp/out"))
        self.assertEqual(text.count("mirv_deathmsg colors t "), 4)       # 2 clips x 2 retries
        self.assertEqual(text.count("mirv_deathmsg colors ct "), 4)


class CameraAndOverlay(unittest.TestCase):
    def test_hand_command(self):
        import effects
        self.assertEqual(effects.console_commands({"camera": {"vm_hand": "default"}}), [])
        self.assertIn("cl_prefer_lefthanded 1", effects.console_commands({"camera": {"vm_hand": "left"}}))
        self.assertIn("cl_prefer_lefthanded 0", effects.console_commands({"camera": {"vm_hand": "right"}}))

    def test_slim_mouse_is_narrower_and_not_taller_than_the_cluster(self):
        import input_overlay as io
        cap = io.draw({"M1"}, {"mouse_shape": "capsule", "show_extra": True}, 1080)
        slim = io.draw({"M1"}, {"mouse_shape": "slim", "show_extra": True}, 1080)
        self.assertLess(slim.width, cap.width)
        self.assertEqual(slim.height, cap.height)


if __name__ == "__main__":
    unittest.main()
