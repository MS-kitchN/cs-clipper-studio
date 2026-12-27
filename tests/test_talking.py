"""The "who is talking" list: timing, who may appear, drawing, and the FFmpeg filter."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import effects, recorder, talking

SPEECH = {"1": [(100, 300), (900, 1000)], "2": [(200, 500)], "3": [(250, 260)]}


class Timing(unittest.TestCase):
    def test_rows_in_order_of_starting(self):
        self.assertEqual([s for s, _ in talking.rows_at(SPEECH, 255, None, 5)], ["1", "2", "3"])
        self.assertEqual([s for s, _ in talking.rows_at(SPEECH, 400, None, 5)], ["2"])
        self.assertEqual(talking.rows_at(SPEECH, 700, None, 5), [])
        self.assertEqual([s for s, _ in talking.rows_at(SPEECH, 950, None, 5)], ["1"])

    def test_limit_keeps_the_newest(self):
        self.assertEqual([s for s, _ in talking.rows_at(SPEECH, 255, None, 2)], ["2", "3"])

    def test_only_chosen_players(self):
        self.assertEqual([s for s, _ in talking.rows_at(SPEECH, 255, {"2"}, 5)], ["2"])


class Who(unittest.TestCase):
    clip = {"steamid": "1", "steam_mine": ["1", "2"], "steam_enemy": ["3", "4"]}

    def test_follows_voice_choice(self):
        o = talking.clean({"only_audible": True})
        self.assertIsNone(talking.audible_set(self.clip, o, True, "all"))
        self.assertEqual(talking.audible_set(self.clip, o, True, "team"), {"1", "2"})
        self.assertEqual(talking.audible_set(self.clip, o, True, "enemy"), {"3", "4"})
        self.assertEqual(talking.audible_set(self.clip, o, True, "player"), {"1"})

    def test_everyone_when_voices_are_off_or_option_off(self):
        self.assertIsNone(talking.audible_set(self.clip, talking.clean({}), False, "team"))
        self.assertIsNone(talking.audible_set(self.clip, talking.clean({"only_audible": False}), True, "team"))


class Drawing(unittest.TestCase):
    def test_picture_size_and_content(self):
        o = talking.clean({})
        w, h = talking.canvas_size(o, 1080)
        im = talking.draw([("kitchN", 3, 0), ("Nordikk_", 2, 1)], o, 1080)
        self.assertEqual(im.size, (w, h))
        self.assertIsNotNone(im.getbbox())
        self.assertIsNone(talking.draw([], o, 1080).getbbox())          # nobody talking = fully transparent

    def test_scale(self):
        a = talking.canvas_size(talking.clean({"scale": 100}), 1080)
        b = talking.canvas_size(talking.clean({"scale": 200}), 1080)
        self.assertGreater(b[0], a[0] * 1.8)

    def test_bad_values_are_cleaned(self):
        o = talking.clean({"position": "nowhere", "scale": 9999, "rows": 0})
        self.assertEqual((o["position"], o["scale"], o["rows"]), ("left", 250, 1))


class Pipeline(unittest.TestCase):
    def test_turning_it_on_means_post_processing(self):
        self.assertFalse(effects.needs_post({"fps": 60}))
        self.assertTrue(effects.needs_post({"fps": 60, "talking": {"on": True}}))

    def test_filter_graph_lays_the_list_over_the_picture(self):
        g, _ = effects.build_filter_graph({"fps": 60, "talking": {"on": True}}, 1920, 1080, 60, talk_index=1, talk_xy=talking.xy_expr({"position": "left"}))
        self.assertIn("[1:v]format=rgba[tk]", g)
        self.assertIn("overlay=x=main_h*0.03:y=main_h*0.74-overlay_h", g)

    def test_positions(self):
        self.assertIn("main_w-overlay_w", talking.xy_expr({"position": "top-right"}))
        self.assertTrue(talking.xy_expr({"position": "top-left"}).endswith("y=main_h*0.03"))

    def test_default_style_has_it_off(self):
        self.assertFalse(recorder.full_style({})["talking"]["on"])


if __name__ == "__main__":
    unittest.main()
