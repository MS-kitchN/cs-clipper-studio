"""Cinematic shots: geometry, windows, camera path file, and the recording script."""
import math, sys, unittest, unittest.mock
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

    def spinning(self, n=60):
        """runs and strafes while turning all the way round (what a rigid camera copies and a real one ignores)"""
        return [{"tick": i * 2, "t": 100 + i / 32, "x": i * 5.0, "y": 40.0 * math.sin(i / 6), "z": 0.0, "yaw": (i * 9.0) % 360,
                 "duck": 1.0 if 25 <= i <= 35 else 0.0} for i in range(n)]

    def test_the_camera_never_turns_with_him(self):
        for shot in ("frontsway", "headfollow"):
            for track in (self.moving(), self.spinning()):
                keys = C.keyframes(shot, track)[1:-1]
                for angle in ("yaw", "pitch"):
                    self.assertLess(max(k[angle] for k in keys) - min(k[angle] for k in keys), 0.01, (shot, angle))

    def test_he_stays_in_one_spot_of_the_picture(self):
        for shot, dist in (("frontsway", 72), ("headfollow", 52)):
            track = [dict(s, duck=0.0) for s in self.spinning()]
            offs = [(k["x"] - s["x"], k["y"] - s["y"], k["z"]) for k, s in zip(C.keyframes(shot, track)[1:-1], track)]
            for o in offs:
                self.assertLess(math.dist(o, offs[0]), 0.01, shot)              # same offset at every moment
            self.assertAlmostEqual(math.hypot(offs[0][0], offs[0][1]), dist, places=3)

    def test_crouching_lowers_the_camera_without_a_snap(self):
        for shot in ("frontsway", "headfollow"):
            z = [k["z"] for k in C.keyframes(shot, self.spinning())[1:-1]]
            self.assertAlmostEqual(z[0] - z[30], 18, delta=0.5)
            self.assertLess(max(abs(a - b) for a, b in zip(z, z[1:])), 9, shot)

    def test_low_front_is_low_looks_up_and_is_tilted(self):
        for k in C.keyframes("frontsway", self.moving()):
            self.assertLess(k["z"], 40)
            self.assertLess(k["pitch"], 0)                                      # negative = up
            self.assertLess(k["roll"], -3)

    def test_low_front_rocks_when_he_strafes(self):
        rolls = [k["roll"] for k in C.keyframes("frontsway", self.moving())]
        self.assertGreater(max(rolls) - min(rolls), 3)

    def test_mirror_flips_the_roll(self):
        a = [k["roll"] for k in C.keyframes("frontsway", self.moving())]
        b = [k["roll"] for k in C.keyframes("frontsway", self.moving(), 1.0, {"mirror": True})]
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, -y, places=6)

    def test_cut_jumps_in_a_hair_of_time(self):
        keys = C.keyframes("frontcut", self.moving())
        jumps = [(a, b) for a, b in zip(keys, keys[1:]) if math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])) > 20 and b["t"] - a["t"] < 0.01]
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
        for a, b, z in zip(roll(100), roll(200), roll(0)):
            self.assertAlmostEqual(b - z, 2 * (a - z), places=6)
            self.assertAlmostEqual(z, -12, places=6)                            # the constant tilt stays
        self.assertEqual(C.clean_options({})["sway"], 100)
        self.assertEqual(C.clean_options({"sway": 0})["sway"], 0)

    def test_swaying_shots_are_marked_for_the_page(self):
        self.assertEqual({s["id"] for s in C.shot_list() if s["sway"]}, {"frontsway", "frontcut"})

    def test_old_samples_without_crouch_still_work(self):
        for shot in ("frontsway", "headfollow", "frontcut"):
            self.assertTrue(C.keyframes(shot, walk()))


class Mounts(unittest.TestCase):
    """follow / path / world / still / turn: the same shot on a different kind of camera."""
    track = FrontFollow.spinning

    def keys(self, camera, shot="hero", **o):
        return C.keyframes(shot, self.track(), 1.0, o, None, camera)[1:-1]

    def spread(self, keys, *axes):
        return max(max(k[a] for k in keys) - min(k[a] for k in keys) for a in axes)

    def test_every_shot_works_with_every_camera(self):
        for shot in C.SHOTS:
            for camera in C.CAMERA:
                ks = C.keyframes(shot, self.track(), 1.0, None, VICTIM, camera, 80)
                self.assertEqual([k["t"] for k in ks], sorted(k["t"] for k in ks), (shot, camera))
                self.assertTrue(all(math.isfinite(v) for k in ks for v in k.values()), (shot, camera))

    def test_fixed_spot_stands_still_and_pans_to_him(self):
        ks = self.keys("world", "tripod")
        self.assertLess(self.spread(ks, "x", "y", "z"), 1e-6)
        self.assertGreater(self.spread(ks, "yaw"), 10)
        for k, s in zip(ks, self.track()):
            want = math.degrees(math.atan2(s["y"] - k["y"], s["x"] - k["x"]))
            self.assertLess(abs((k["yaw"] - want + 180) % 360 - 180), 6)

    def test_he_never_runs_through_a_fixed_camera(self):
        for shot in ("tripod", "floorcam", "slider", "hero", "headfollow", "frontsway"):
            self.assertGreaterEqual(min(k["dist"] for k in self.keys("world", shot)), C.NEAR, shot)

    def test_still_does_not_move_at_all(self):
        self.assertLess(self.spread(self.keys("still", "tripod"), "x", "y", "z", "yaw", "pitch"), 1e-6)

    def test_track_is_straight_and_steady(self):
        ks = self.keys("path", "track")
        steps = [(b["x"] - a["x"], b["y"] - a["y"]) for a, b in zip(ks, ks[1:])]
        for s in steps:
            self.assertLess(math.dist(s, steps[0]), 1e-6)
        self.assertGreater(math.hypot(*steps[0]), 1)

    def test_turn_still_turns_but_softly(self):
        self.assertGreater(self.spread(self.keys("turn"), "yaw"), 300)

    def test_lined_up_with_where_he_looks_at_the_kill(self):
        ks = C.keyframes("hero", self.track(), 1.0, {"smooth": False}, None, "follow", 40)      # tick 40 = sample 20: he looks to 180
        self.assertLess(ks[5]["x"], self.track()[4]["x"] - 50)

    def test_angle_walks_the_camera_around_him(self):
        a, b = self.keys("follow", "headfollow")[0], self.keys("follow", "headfollow", angle=90)[0]
        self.assertAlmostEqual((b["yaw"] - a["yaw"]) % 360, 90, places=3)

    def test_looseness_lets_him_drift(self):
        s = self.track()
        off = lambda loose: [k["y"] - p["y"] for k, p in zip(self.keys("follow", "headfollow", loose=loose), s)]
        self.assertLess(max(off(0)) - min(off(0)), 0.01)
        self.assertGreater(max(off(100)) - min(off(100)), 10)

    def test_path_file_uses_straight_lines_between_keys(self):
        root = ET.fromstring(C.campath_xml(self.keys("follow")).split("?>", 1)[1])
        self.assertEqual((root.get("positionInterp"), root.get("rotationInterp"), root.get("fovInterp")), ("linear", "sLinear", "linear"))


class Prepare(unittest.TestCase):
    def run_it(self, *starts, **style):
        clips = [{"steamid": "1", "player": "a", "round": i, "start_tick": s, "end_tick": s + 640, "cine": {"shot": "hero", "where": "start", "seconds": 3}}
                 for i, s in enumerate(starts)]

        def track(_demo, reqs):
            return {r: [{"tick": t, "t": t / 64, "x": t * 1.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "duck": 0.0} for t in range(r[1], r[2] + 1, 2)] for r in reqs}
        with unittest.mock.patch.object(C, "read_track", track):
            xml, warns = C.prepare("x.dem", clips, {"cinematic": style}, 64)
        return clips, [float(p.get("t")) for p in ET.fromstring(xml.split("?>", 1)[1]).iter("p")], warns

    def test_key_numbers_point_at_the_first_and_last_tick(self):
        clips, times, _ = self.run_it(5000, 1000)                              # recorded out of order
        for c in clips:
            for key, tick in zip(c["cine_keys"], c["cine_window"]):
                self.assertAlmostEqual(times[key], tick / 64, places=4)

    def test_shots_close_together_do_not_mix(self):
        clips, times, _ = self.run_it(1000, 1196)
        self.assertEqual(times, sorted(times))
        self.assertAlmostEqual(times[clips[1]["cine_keys"][0]], 1196 / 64, places=4)

    def test_shots_at_the_same_moment_are_skipped_with_a_reason(self):
        clips, _, warns = self.run_it(1000, 1050)
        self.assertIn("cine_window", clips[0])
        self.assertNotIn("cine_window", clips[1])
        self.assertTrue(any("same moment" in w for w in warns))

    def test_timing_moves_every_key(self):
        a, b = self.run_it(1000)[1], self.run_it(1000, timing=32)[1]
        for x, y in zip(a, b):
            self.assertAlmostEqual(y - x, 0.032, places=4)


class Clock(unittest.TestCase):
    LOG = "12/26 {m}\n12/26 mirv_campath offset none|current ...\n12/26 Current value: {v}\n12/26 Examples:\n"

    def check(self, value, sync=False):
        out = []
        with unittest.mock.patch.object(recorder, "save_config") as save, unittest.mock.patch.object(recorder, "CONFIG_PATH", Path(__file__)), \
                unittest.mock.patch.object(recorder, "load_config", return_value={}):
            recorder.check_camera_clock(self.LOG.format(m=recorder.CLOCK_MARK, v=value), {"cine_sync": sync}, out.append)
        return out[0], save.called

    def test_good_clock(self):
        text, saved = self.check("0.015625")
        self.assertIn("OK", text)
        self.assertFalse(saved)

    def test_wrong_clock_is_reported_and_fixed_for_next_time(self):
        text, saved = self.check("-37.500000")
        self.assertIn("did NOT play", text)
        self.assertTrue(saved)
        self.assertIn("corrected", self.check("-37.5", True)[0])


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
