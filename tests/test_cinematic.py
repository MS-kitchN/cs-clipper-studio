"""Cinematic shots: geometry, windows, camera path file, and the recording script."""
import math, sys, unittest
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cinematic as C
import recorder


VICTIM = {"x": 500.0, "y": 50.0, "z": 0.0, "yaw": 180.0}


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
            keys = C.keyframes(shot, walk(), 1.0, None, VICTIM)
            self.assertEqual(len(keys), 24 + 2 + (1 if shot in C.CUTS else 0), shot)   # + a guard key at each end, + one per cut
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
            ys = [k["yaw"] for k in C.keyframes(shot, s, 1.0, None, VICTIM)]
            self.assertLess(max(abs(a - b) for a, b in zip(ys, ys[1:])), 60, shot)

    def test_orbit_swings_about_140_degrees(self):
        keys = C.keyframes("orbit", walk(yaw=0))
        a = [math.degrees(math.atan2(k["y"] - 50, k["x"] - (100 + 10 * i))) for i, k in enumerate(keys[1:-1])]
        self.assertAlmostEqual((a[-1] - a[0]) % 360, 140, delta=2)


class MoreShots(unittest.TestCase):
    def test_pov_out_starts_at_the_eyes(self):
        k = C.keyframes("pov_out", walk())[1]
        self.assertAlmostEqual(k["x"], 100, delta=0.01)
        self.assertAlmostEqual(k["z"], C.EYE, delta=0.01)
        self.assertAlmostEqual(k["yaw"], 0, delta=0.5)                       # looks where he looks (+X)

    def test_dolly_zoom_keeps_the_player_the_same_size(self):
        import math
        keys = C.keyframes("dolly", walk(yaw=0), 1.0, {"smooth": False})[1:-1]
        sizes = [2 * math.tan(math.radians(k["fov"] / 2)) and math.hypot(k["x"] - s["x"], k["y"] - s["y"]) * math.tan(math.radians(k["fov"] / 2))
                 for k, s in zip(keys, walk())]
        self.assertAlmostEqual(min(sizes), max(sizes), delta=0.5)
        self.assertLess(keys[-1]["fov"], keys[0]["fov"] - 30)                # the lens zooms in a lot

    def test_spin_is_a_full_circle(self):
        keys = C.keyframes("spin", walk(), 1.0, {"smooth": False})[1:-1]
        a = [math.degrees(math.atan2(k["y"] - 50, k["x"] - (100 + 10 * i))) for i, k in enumerate(keys)]
        total = 0.0
        for x, y in zip(a, a[1:]):
            total += (y - x + 180) % 360 - 180                               # each step is small, so unwrap it
        self.assertAlmostEqual(total, 360, delta=3)

    def test_topdown_looks_down(self):
        self.assertGreater(C.keyframes("topdown", walk())[3]["pitch"], 80)

    def test_killcam_stands_behind_the_victim(self):
        k = C.keyframes("killcam", walk(), 1.0, None, VICTIM)[1]
        self.assertGreater(k["x"], VICTIM["x"])                              # killer walks in from -X, camera is beyond the victim
        self.assertLess(abs((k["yaw"] % 360) - 180), 40)                     # and looks back towards the killer

    def test_killcam_needs_the_victim(self):
        clip = {"steamid": "1", "player": "a", "round": 1, "start_tick": 0, "end_tick": 640, "cine": {"shot": "killcam"}}
        xml, warns = C.prepare("nonexistent.dem", [clip], {}, 64)
        self.assertIsNone(xml)
        self.assertTrue(any("who was killed" in w for w in warns))
        self.assertNotIn("cine_window", clip)


class FrontFollow(unittest.TestCase):
    def moving(self, n=24):
        """walks forward, strafes right then left, crouches in the middle, looks around a little"""
        out = []
        for i in range(n):
            out.append({"tick": i * 8, "t": 100 + i / 8, "x": i * 6.0, "y": 25.0 * math.sin(i / 4), "z": 0.0,
                        "yaw": 10 * math.sin(i / 5), "duck": 1.0 if 10 <= i <= 14 else 0.0})
        return out

    def test_frontsway_is_in_front_low_and_looks_at_him(self):
        for k, s in zip(C.keyframes("frontsway", self.moving())[1:-1], self.moving()):
            self.assertLess(k["z"], 40)
            self.assertGreater(math.hypot(k["x"] - s["x"], k["y"] - s["y"]), 100)
            self.assertLess(k["pitch"], 0)                                      # looking up (negative pitch = up)
            self.assertGreaterEqual(k["fov"], 95)

    def test_frontsway_rolls_both_ways(self):
        rolls = [k["roll"] for k in C.keyframes("frontsway", self.moving())]
        self.assertGreater(max(rolls), 3)
        self.assertLess(min(rolls), -3)

    def test_mirror_flips_the_roll(self):
        a = [k["roll"] for k in C.keyframes("frontsway", self.moving())]
        b = [k["roll"] for k in C.keyframes("frontsway", self.moving(), 1.0, {"mirror": True})]
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, -y, places=6)

    def test_headfollow_keeps_a_fixed_distance_and_drops_when_crouching(self):
        keys, track = C.keyframes("headfollow", self.moving())[1:-1], self.moving()
        for k, s in zip(keys, track):
            self.assertAlmostEqual(math.hypot(k["x"] - s["x"], k["y"] - s["y"]), 90, delta=0.01)
        self.assertLess(keys[12]["z"], keys[2]["z"] - 10)

    def test_headfollow_stays_in_front_of_where_he_looks(self):
        keys = C.keyframes("headfollow", self.moving())[1:-1]
        for k, s in zip(keys, self.moving()):
            ahead = math.degrees(math.atan2(k["y"] - s["y"], k["x"] - s["x"]))
            self.assertLess(abs((ahead - s["yaw"] + 180) % 360 - 180), 12)      # a little lag is fine

    def test_cut_jumps_in_a_hair_of_time(self):
        keys = C.keyframes("frontcut", self.moving())
        jumps = [(a, b) for a, b in zip(keys, keys[1:]) if math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])) > 40]
        self.assertEqual(len(jumps), 1)
        a, b = jumps[0]
        self.assertLess(b["t"] - a["t"], 0.01)
        self.assertEqual([k["t"] for k in keys], sorted(k["t"] for k in keys))

    def test_cut_goes_from_low_to_head_height(self):
        keys = C.keyframes("frontcut", self.moving())
        self.assertLess(keys[2]["z"], 40)
        self.assertGreater(keys[-3]["z"], 40)

    def test_sway_strength(self):
        roll = lambda sway: [k["roll"] for k in C.keyframes("frontsway", self.moving(), 1.0, {"sway": sway})]
        for a, b, z, x in zip(roll(100), roll(200), roll(0), roll(300)):
            self.assertAlmostEqual(b, 2 * a, places=6)
            self.assertEqual(z, 0)
            self.assertLessEqual(abs(x), C.MAX_SWAY)
        self.assertEqual(C.clean_options({})["sway"], 100)
        self.assertEqual(C.clean_options({"sway": 0})["sway"], 0)

    def test_swaying_shots_are_marked_for_the_page(self):
        self.assertEqual({s["id"] for s in C.shot_list() if s["sway"]}, {"frontsway", "headfollow", "frontcut"})

    def test_old_samples_without_crouch_still_work(self):
        for shot in ("frontsway", "headfollow", "frontcut"):
            self.assertTrue(C.keyframes(shot, walk()))


class Options(unittest.TestCase):
    def test_mirror_flips_sides(self):
        a = C.keyframes("hero", walk())[1]
        b = C.keyframes("hero", walk(), 1.0, {"mirror": True})[1]
        self.assertAlmostEqual(a["x"], b["x"], places=3)                     # same distance ahead
        self.assertAlmostEqual(a["y"] - 50, -(b["y"] - 50), places=3)        # other side

    def test_lens_height_tilt(self):
        base = C.keyframes("orbit", walk())[2]
        t = C.keyframes("orbit", walk(), 1.0, {"fov": 10, "height": 30, "tilt": 8})[2]
        self.assertAlmostEqual(t["fov"] - base["fov"], 10, places=3)
        self.assertAlmostEqual(t["z"] - base["z"], 30, places=3)
        self.assertEqual(t["roll"], 8)

    def test_options_are_limited(self):
        o = C.clean_options({"fov": 999, "height": "x", "tilt": -999})
        self.assertEqual((o["fov"], o["height"], o["tilt"]), (40, 0, -30))
        self.assertTrue(o["smooth"])

    def test_linear_motion_without_smoothing(self):
        a = C.keyframes("crane", walk(), 1.0, {"smooth": False})
        b = C.keyframes("crane", walk())
        self.assertNotAlmostEqual(a[3]["z"], b[3]["z"], places=1)


class Blur(unittest.TestCase):
    def run_cfg(self, shot_blur, video_blur=0, fps=60):
        st = {"fps": fps, "motion_blur": video_blur, "cinematic": {"blur": shot_blur}}
        return recorder.make_run(recorder.load_config(create=False), st)

    def clips(self):
        return [{"id": "a", "cine_window": (1, 2)}, {"id": "b"}]

    def test_shot_blur_records_those_clips_faster(self):
        run = self.run_cfg(600)
        clips = self.clips()
        recorder.apply_shot_blur(run, clips)
        self.assertEqual(clips[0]["rec_fps"], 600)                           # 60 fps x 10 frames per output frame
        self.assertNotIn("rec_fps", clips[1])
        self.assertTrue(run["post"])                                         # blending needs the encode step

    def test_same_as_video_changes_nothing(self):
        run = self.run_cfg("video")
        clips = self.clips()
        recorder.apply_shot_blur(run, clips)
        self.assertNotIn("rec_fps", clips[0])
        self.assertFalse(run["post"])

    def test_off_for_shots_while_video_has_blur(self):
        run = self.run_cfg(0, video_blur=600)
        clips = self.clips()
        recorder.apply_shot_blur(run, clips)
        self.assertEqual(clips[0]["rec_fps"], 60)

    def test_script_sets_the_record_fps_per_clip(self):
        run = self.run_cfg(600)
        clips = [{"id": "a", "steamid": "76561198000000001", "player": "a", "team": 2, "start_tick": 1000, "end_tick": 1400, "round": 1, "user_id": 1,
                  "cine": {"shot": "hero"}, "cine_window": (1000, 1100)},
                 {"id": "b", "steamid": "76561198000000001", "player": "a", "team": 2, "start_tick": 5000, "end_tick": 5400, "round": 2, "user_id": 1}]
        recorder.apply_shot_blur(run, clips)
        text = recorder.build_cfg({"demo": "x.dem", "map": "m", "tickrate": 64}, run, clips, Path("/tmp/out"))
        fps_lines = [l for l in text.splitlines() if "mirv_streams record fps" in l and "addAtTick" in l]
        self.assertEqual([l.split('fps ')[1].strip('"') for l in fps_lines], ["600", "60"])
        self.assertIn("mirv_streams record fps 60", text.split("// ---- HUD")[0])      # the starting value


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
