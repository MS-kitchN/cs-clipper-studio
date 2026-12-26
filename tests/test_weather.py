"""Weather layer: off by default, frames are valid RGBA, a frame depends only on its time."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import effects, weather


class Weather(unittest.TestCase):
    def test_off_by_default(self):
        self.assertFalse(weather.active(weather.default_options()))
        self.assertFalse(effects.needs_post({"weather": weather.default_options(), "fps": 60}))

    def test_on_needs_post(self):
        o = {"particles": "snow"}
        self.assertTrue(weather.active(o))
        self.assertTrue(effects.needs_post({"weather": o, "fps": 60}))

    def test_frames(self):
        for kind in ("snow", "blizzard", "rain", "embers", "dust"):
            lay = weather.Layer({"particles": kind, "fog": {"on": True}, "lightning": {"on": True, "interval": 2}}, 320, 180)
            f = lay.frame(3.0)
            self.assertEqual(f.shape, (180, 320, 4)); self.assertEqual(f.dtype, np.uint8)
            self.assertGreater(int(f[..., 3].max()), 0, kind)
            self.assertTrue(np.array_equal(f, lay.frame(3.0)), "same time, same picture")

    def test_amount_zero_draws_nothing(self):
        f = weather.Layer({"particles": "snow", "amount": 0}, 160, 90).frame(1.0)
        self.assertEqual(int(f[..., 3].max()), 0)

    def test_graph_has_weather_input(self):
        g, _ = effects.build_filter_graph({"fps": 60, "weather": {"particles": "snow"}}, 1280, 720, 60, weather_index=1)
        self.assertIn("[1:v]scale=1280:720", g)
        self.assertIn("overlay=0:0", g)


if __name__ == "__main__":
    unittest.main()
