"""Cinematic shots: geometry, windows, camera path file, and the recording script."""
import math, sys, unittest
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cinematic as C
import recorder


def walk(n=24, yaw=0.0, turn=0.0):
    """A player walking along +X (yaw 0), optionally turning."""
    return [{"tick": 1000 + i * 8, "t": 100.0 + i * 0.125, "x": 100.0 + i * 10, "y": 50.0, "z": 0.0,
             "yaw": yaw + turn * i} for i in range(n)]


class Maths(unittest.TestCase):
    def test_look_at_axes(self):
        self.assertAlmostEqual(C.look_at((0, 0, 0), (10, 0, 0))[1], 0)
        self.assertAlmostEqual(C.look_at((0, 0, 0), (0, 10, 0))[1], 90)
        self.assertAlmostEqual(C.look_at((0, 0, 0), (-10, 0, 0))[1], 180)
        self.assertLess(C.look_at((0, 0, 100), (50, 0, 0))[0], 0 + 90)      # looking down = positive pitch
        self.assertGreater(C.look_at((0, 0, 100), (50, 0, 0))[0], 0)
        self.assertLess(C.look_at((0, 0, 0), (50, 0, 100))[0], 0)           # looking up = negative pitch

    def test_ease(self):
        self.assertEqual((C.ease(0), C.ease(1)), (0, 1))
        self.assertAlmostEqual(C.ease(0.5), 0.5)


class Shots(unittest.TestCase):
    def test_every_shot_makes_keys_in_time_order(self):
        for shot in C.SHOTS:
            keys = C.keyframes(shot, walk())
            self.assertEqual(len(keys), 24 + 2, shot)                       # + one guard key at each end
            self.assertEqual([k["t"] for k in keys], sorted(k["t"] for k in keys), shot)
            self.assertGreater(keys[0]["fov"], 30, shot)
            self.assertLess(keys[0]["fov"], 140, shot)

    def test_camera_looks_at_the_player(self):
        # for the orbit the camera must always point at the player
        for k, s in zip(C.keyframes("orbit", walk())[1:-1], walk()):
            dx, dy = s["x"] - k["x"], s["y"] - k["y"]
            want = math.degrees(math.atan2(dy, dx))
            diff = (k["yaw"] - want + 180) % 360 - 180
            self.assertAlmostEqual(diff, 0, places=3)

    def test_hero_is_in_front_and_low(self):
        keys = C.keyframes("hero", walk())
        k, s = keys[1], walk()[0]
        self.assertGreater(k["x"], s["x"] + 50)                              # the player walks towards +X, camera ahead of him
        self.assertLess(k["z"], 64)                                          # below eye height
        self.assertGreater(k["fov"], 90)                                     # wide lens
        self.assertTrue(-180 < (k["yaw"] % 360) - 180 < 180)

    def test_hero_pushes_in(self):
        keys = C.keyframes("hero", walk())
        d0 = math.hypot(keys[1]["x"] - 100, keys[1]["y"] - 50)
        d1 = math.hypot(keys[-2]["x"] - 330, keys[-2]["y"] - 50)
        self.assertLess(d1, d0)

    def test_distance_scale(self):
        near = C.keyframes("hero", walk(), 0.5)[1]
        far = C.keyframes("hero", walk(), 2.0)[1]
        self.assertGreater(abs(far["x"] - 100), abs(near["x"] - 100))

    def test_no_long_way_round(self):
        # yaw wraps 350 -> 10 degrees: the camera must not spin 340 degrees between two keys
        s = walk()
        for i, p in enumerate(s):
            p["yaw"] = (350 + i * 2) % 360
        for shot in C.SHOTS:
            ys = [k["yaw"] for k in C.keyframes(shot, s)]
            self.assertLess(max(abs(a - b) for a, b in zip(ys, ys[1:])), 60, shot)

    def test_orbit_swings_about_140_degrees(self):
        keys = C.keyframes("orbit", walk(yaw=0))
        a = [math.degrees(math.atan2(k["y"] - 50, k["x"] - (100 + 10 * i))) for i, k in enumerate(keys[1:-1])]
        self.assertAlmostEqual((a[-1] - a[0]) % 360, 140, delta=2)


class Files(unittest.TestCase):
    def test_xml_roundtrip(self):
        keys = C.keyframes("crane", walk())
        root = ET.fromstring(C.campath_xml(keys))
        pts = root.findall("./points/p")
        self.assertEqual(len(pts), len(keys))
        self.assertEqual(set(pts[0].attrib), {"t", "x", "y", "z", "fov", "rx", "ry", "rz"})
        self.assertAlmostEqual(float(pts[3].get("rz")), keys[3]["yaw"], places=2)
        self.assertAlmostEqual(float(pts[3].get("ry")), keys[3]["pitch"], places=2)

    def test_windows(self):
        clip = {"start_tick": 1000, "end_tick": 2000, "last_tick": 1700}
        self.assertEqual(C.window(clip, "start", 3), (1000, 1192))
        self.assertEqual(C.window(clip, "end", 3), (1808, 2000))
        self.assertEqual(C.window(clip, "whole", 3), (1000, 2000))
        a, b = C.window(clip, "last_kill", 4)
        self.assertTrue(a < 1700 < b)
        a, b = C.window({"start_tick": 1000, "end_tick": 1100}, "end", 30)    # longer than the clip
        self.assertEqual((a, b), (1000, 1100))

    def test_settings_defaults_and_limits(self):
        self.assertEqual(C.settings({})["view_command"], "spec_mode 3")
        self.assertEqual(C.settings({"cinematic": {"distance": 99}})["distance"], 2.5)
        self.assertTrue(C.settings(None)["hide_hud"])


class Script(unittest.TestCase):
    def cfg(self, **cine):
        sel = {"demo": "x.dem", "map": "de_x", "tickrate": 64}
        clip = {"id": "a", "steamid": "76561198000000001", "player": "a", "team": 2, "start_tick": 1000,
                "end_tick": 1600, "round": 1, "cine": {"shot": "hero"}, "cine_window": (1000, 1192), "user_id": 3}
        clip.update(cine)
        run = recorder.make_run(recorder.load_config(create=False), {})
        return recorder.build_cfg(sel, run, [clip], Path("/tmp/out")), clip

    def test_script_switches_camera_path_on_and_off(self):
        text, _ = self.cfg()
        self.assertIn("exec cs_clipper_cine", text)
        self.assertIn("mirv_campath enabled 1", text)
        self.assertIn("mirv_campath enabled 0", text)
        on = [l for l in text.splitlines() if "mirv_campath enabled 1" in l][0]
        self.assertIn("spec_mode 3", on)
        self.assertIn("cl_drawhud 0", on)
        off = [l for l in text.splitlines() if "mirv_campath enabled 0" in l and "addAtTick" in l][0]
        self.assertIn("spec_mode 2", off)                                    # back to the player's own eyes
        self.assertIn("cl_drawhud 1", off)

    def test_no_shot_no_campath(self):
        text, _ = self.cfg(cine=None, cine_window=None)
        self.assertNotIn("mirv_campath", text)

    def test_cfg_file(self):
        t = recorder.cine_cfg_text(Path("C:/a b/out/cinematic_p1.xml"))
        self.assertIn('mirv_campath load "C:/a b/out/cinematic_p1.xml"', t)
        self.assertLess(t.index("clear"), t.index("load"))

    def test_shot_during_record_start_is_set_up_before_recording(self):
        text, _ = self.cfg()
        rec = int([l for l in text.splitlines() if "addAtTick" in l and "mirv_streams record start" in l][0].split()[2])
        on = int([l for l in text.splitlines() if "addAtTick" in l and "mirv_campath enabled 1" in l][0].split()[2])
        self.assertLessEqual(on, rec)


if __name__ == "__main__":
    unittest.main()
