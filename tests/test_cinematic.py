"""Cinematic shots: geometry, windows, camera path file, and the recording script."""
import json, math, shutil, subprocess, sys, tempfile, unittest, unittest.mock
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
                keys = C.keyframes(shot, track, camera="follow")[1:-1]
                for angle in ("yaw", "pitch"):
                    self.assertLess(max(k[angle] for k in keys) - min(k[angle] for k in keys), 0.01, (shot, angle))

    def test_he_stays_in_one_spot_of_the_picture(self):
        for shot, dist in (("frontsway", 64), ("headfollow", 52)):
            track = [dict(s, duck=0.0) for s in self.spinning()]
            offs = [(k["x"] - s["x"], k["y"] - s["y"], k["z"]) for k, s in zip(C.keyframes(shot, track, camera="follow")[1:-1], track)]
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
            self.assertLess(k["z"], 50)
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
        self.assertLess(keys[2]["z"], 50)
        self.assertGreater(keys[-3]["z"], 50)

    def test_sway_strength(self):
        roll = lambda sway: [k["roll"] for k in C.keyframes("frontsway", self.moving(), 1.0, {"sway": sway})]
        for a, b, z in zip(roll(100), roll(200), roll(0)):
            self.assertAlmostEqual(b - z, 2 * (a - z), places=6)
            self.assertAlmostEqual(z, -18, places=6)                            # the constant tilt stays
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


def q_mul(a, b):
    return (a[0]*b[0]-a[1]*b[1]-a[2]*b[2]-a[3]*b[3], a[0]*b[1]+a[1]*b[0]+a[2]*b[3]-a[3]*b[2],
            a[0]*b[2]-a[1]*b[3]+a[2]*b[0]+a[3]*b[1], a[0]*b[3]+a[1]*b[2]-a[2]*b[1]+a[3]*b[0])


def q_of(pitch, yaw, roll):
    p, y, r = (math.radians(v) / 2 for v in (pitch, yaw, roll))
    return q_mul(q_mul((math.cos(y), 0, 0, math.sin(y)), (math.cos(p), 0, math.sin(p), 0)), (math.cos(r), math.sin(r), 0, 0))


def seen_from(q, v):
    """vector v in the axes of q"""
    c = (q[0], -q[1], -q[2], -q[3])
    return q_mul(q_mul(c, (0, *v)), q)[1:]


@unittest.skipUnless(shutil.which("node"), "needs Node.js to run head_camera.js")
class HeadCamera(unittest.TestCase):
    """head_camera.js against a stand-in for HLAE: a player who runs, turns, crouches, leans and shoots."""
    def play(self, shot="frontsway", camera=None, seconds=3, points=("facemask",), axes=(0, 0, 0), yaw0=170.0, turn=45.0, lean=-18.0, prep=True,
             dies=0, loose=0.0, distance=1.0, rows=None, extra=None, **options):
        here = Path(__file__).resolve().parent
        clip = {"cine_window": (1, 2), "cine_rig": {"steamid": "76561198000000001", "name": "\u0416 \"x\"", "yaw": yaw0, "seconds": seconds, "loose": loose,
                                                    "rows": rows or C.rig(shot, distance, options, camera)}}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "cam.js"
            f.write_text(recorder.head_js_text([clip]), encoding="ascii")
            scene = {"steamid": "76561198000000001", "seconds": seconds, "points": list(points), "axes": axes, "yaw0": yaw0, "turn": turn, "lean": lean, "prep": prep, "dies": dies, **(extra or {})}
            r = subprocess.run(["node", str(here / "head_camera_mock.js"), str(f), json.dumps(scene)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def in_picture(self, out):
        """per frame: where the head is in the camera's picture (degrees left, degrees up, distance) and how it is rolled there"""
        res = []
        for f, s in zip(out["frames"], out["truth"]):
            cam = q_of(f["rX"], f["rY"], f["rZ"])
            v = seen_from(cam, [s["at"][0] - f["x"], s["at"][1] - f["y"], s["at"][2] - f["z"]])
            up = seen_from(cam, q_mul(q_mul(q_of(*s["head"]), (0, 0, 0, 1)), tuple(x * y for x, y in zip(q_of(*s["head"]), (1, -1, -1, -1))))[1:])
            res.append((math.degrees(math.atan2(v[1], v[0])), math.degrees(math.atan2(v[2], v[0])), math.dist(v, (0, 0, 0)), math.degrees(math.atan2(up[1], up[2]))))
        return res

    def spread(self, values):
        return max(values) - min(values)

    def test_the_face_is_nailed_to_the_picture_and_the_world_moves(self):
        out = self.play()
        for column in zip(*self.in_picture(out)):
            self.assertLess(self.spread(column), 0.01)
        rolls = [f["rZ"] for f in out["frames"]]
        self.assertGreater(self.spread(rolls), 5)                                # lean and recoil tilt the world
        self.assertGreater(abs(sum(rolls) / len(rolls)), 12)                     # his lean is the slanted horizon
        self.assertGreater(self.spread([(f["rY"] + 360) % 360 for f in out["frames"]]), 40)
        self.assertEqual({f["fov"] for f in out["frames"]}, {90})
        self.assertIn("shot 0 OK", out["log"])
        self.assertIsNone(out["after"])                                          # off means off

    def test_he_is_seen_from_the_front_and_upright(self):
        for left, up, dist, roll in self.in_picture(self.play()):
            self.assertLess(abs(left) + abs(up), 1)
            self.assertAlmostEqual(dist, 64, places=1)
            self.assertLess(abs(roll), 0.5)

    def test_the_axes_of_the_head_point_do_not_matter(self):
        want = self.play()["frames"]
        for axes in ((90, 0, 0), (0, 90, 90), (-90, 180, 0), (0, 180, 90)):
            for a, b in zip(want, self.play(axes=axes)["frames"]):
                self.assertLess(math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])), 0.05, axes)
                self.assertLess(abs((a["rZ"] - b["rZ"] + 180) % 360 - 180), 0.05, axes)

    def test_odd_axes_fall_back_to_the_average(self):
        out = self.play(axes=(45, 45, 0))
        self.assertIn("averaged", out["log"])
        for left, up, dist, _roll in self.in_picture(out):
            self.assertLess(abs(left) + abs(up), 12)
            self.assertAlmostEqual(dist, 64, places=1)

    def test_works_without_the_warm_up(self):
        for a, b in zip(self.play()["frames"], self.play(prep=False)["frames"]):
            self.assertLess(math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])), 0.05)

    def test_floating_camera_hardly_turns_and_the_head_bobs(self):
        out = self.play("headfollow")
        self.assertLess(self.spread([(f["rY"] + 360) % 360 for f in out["frames"]]), 16)
        self.assertLess(self.spread([f["rZ"] for f in out["frames"]]), 6)
        pic = self.in_picture(out)
        self.assertGreater(self.spread([p[1] for p in pic]), 1.5)
        self.assertLess(self.spread([p[1] for p in pic]), 20)
        self.assertTrue(all(40 < p[2] < 66 for p in pic))
        self.assertTrue(all(2 < p[0] < 26 for p in pic))                         # left of the middle, like the reference

    def test_no_jumps_between_frames(self):
        for shot, camera in (("frontsway", None), ("headfollow", None), ("orbit", "head")):
            fs = self.play(shot, camera, turn=170.0)["frames"]                           # turns through 180 degrees
            for a, b in zip(fs, fs[1:]):
                self.assertLess(math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])), 26, shot)
                self.assertLess(abs((a["rY"] - b["rY"] + 180) % 360 - 180), 12, shot)

    def test_head_motion_and_turn_tweaks(self):
        roll = lambda **o: self.spread([f["rZ"] for f in self.play(**o)["frames"]])
        self.assertLess(roll(sway=0), 0.01)
        self.assertGreater(roll(sway=200), 1.5 * roll())
        rows = C.rig("frontsway", 1.0, {"turn": 0, "sway": 0}, None)
        self.assertLess(self.spread([(f["rY"] + 360) % 360 for f in self.play(rows=rows)["frames"]]), 0.01)

    def test_cut_is_one_frame(self):
        fs = self.play("frontcut", seconds=4, turn=5.0)["frames"]
        jumps = [i for i, (a, b) in enumerate(zip(fs, fs[1:])) if abs((a["rY"] - b["rY"] + 180) % 360 - 180) > 6]
        self.assertEqual(len(jumps), 1)
        self.assertAlmostEqual(jumps[0], 240, delta=2)

    def test_no_head_point_leaves_the_camera_path_in_charge(self):
        out = self.play(points=())
        self.assertEqual(set(map(str, out["frames"])), {"None"})
        self.assertIn("FAILED, no head point", out["log"])
        self.assertIn("weapon_hand_r", out["log"])                               # says what the model does have

    def test_the_point_found_on_cs2_agents(self):
        """3.18 on a SWAT agent: no "facemask", but "clip_limit" at eye height; chest, back and hand points must not be taken"""
        out = self.play(points=("primary", "clip_limit"))
        self.assertIn("point clip_limit", out["log"])
        self.assertIn("shot 0 OK", out["log"])
        self.assertIn("FAILED", self.play(points=("primary",))["log"])

    def test_report_says_how_the_point_moved(self):
        log = self.play()["log"]
        line = next(l for l in log.splitlines() if "moved against his aim" in l)
        for word in ("pitch", "yaw", "lean", "hand"):
            self.assertIn(word, line)
        self.assertIn("[cs-clipper] camera clock\n", log)                        # "say" works for the marks

    def test_long_messages_arrive_whole(self):
        names = ("primary", "primary_rifle", "primary_smg", "c4", "defusekit", "axis_of_intent", "weapon_hand_l")
        out, got = self.play(points=names), []
        recorder.check_head_camera(out["log"], 1, got.append)
        self.assertTrue(all(len(l) < 250 for l in out["log"].splitlines()))
        self.assertIn("weapon_hand_l", got[0])

    def test_camera_stays_when_he_dies(self):
        fs = self.play(dies=2.0)["frames"]
        self.assertEqual({k: round(v, 6) for k, v in fs[250].items()}, {k: round(v, 6) for k, v in fs[-1].items()})

    def test_loose_camera_trails_behind(self):
        tight, loose = self.in_picture(self.play()), self.in_picture(self.play(loose=0.2))
        self.assertGreater(self.spread([p[0] for p in loose]), self.spread([p[0] for p in tight]) + 2)

    def test_zoom_goes_in_and_out_and_keeps_the_shot(self):
        want, got = self.play(), self.play(extra={"zoom": ["2", "1", "0.2"]})
        fov = [f["fov"] for f in got["frames"]]
        self.assertEqual((fov[60], fov[300]), (90, 90))
        self.assertAlmostEqual(fov[180], 2 * math.degrees(math.atan(0.5)), places=3)      # 2x closer = half the tangent
        self.assertLess(max(abs(a - b) for a, b in zip(fov, fov[1:])), 4)                 # smooth
        self.assertEqual([f["x"] for f in want["frames"]], [f["x"] for f in got["frames"]])

    def test_zoom_without_a_shot(self):
        out = self.play(points=(), extra={"zoom": ["2", "1", "0.2"]})                     # nothing else moves the camera
        self.assertIsNone(out["frames"][60])
        self.assertEqual(list(out["frames"][180]), ["fov"])
        self.assertIsNone(out["frames"][300])

    def test_forced_outline_is_taken_back(self):
        log = self.play(extra={"glow": True})["log"]
        self.assertIn("EXEC mirv_glow entities set 80 1", log)
        self.assertIn("EXEC mirv_glow entities remove 80", log)

    def test_every_shot_plays(self):
        for shot in C.SHOTS:
            for camera in C.ON_MODEL:
                if C.on_model(shot, camera):
                    fs = self.play(shot, camera, seconds=1)["frames"]
                    self.assertTrue(all(f and all(math.isfinite(v) for v in f.values()) for f in fs), (shot, camera))


class Rig(unittest.TestCase):
    def test_kill_cam_is_never_attached(self):
        self.assertFalse(C.on_model("killcam", "head"))
        self.assertTrue(C.on_model("frontsway", None))
        self.assertFalse(C.on_model("frontsway", "follow"))
        self.assertTrue(C.on_model("hero", "float"))

    def test_mirror_and_angle(self):
        a, b = C.rig("headfollow", 1.0, {}, None)[0], C.rig("headfollow", 1.0, {"mirror": True}, None)[0]
        self.assertAlmostEqual(a[2], -b[2], places=4)
        self.assertAlmostEqual(a[6], -b[6], places=4)
        c = C.rig("frontsway", 1.0, {"angle": 90}, None)[0]
        self.assertAlmostEqual(c[1], 0, places=3)
        self.assertAlmostEqual(c[2], 64, places=3)

    def test_script_file_and_commands(self):
        clip = {"id": "a", "steamid": "76561198000000001", "player": "a", "team": 2, "start_tick": 1000, "end_tick": 1600, "round": 1, "user_id": 3,
                "cine": {"shot": "frontsway"}, "cine_window": (1200, 1400), "cine_keys": (1, 5),
                "cine_rig": {"steamid": "76561198000000001", "name": "a", "yaw": 0, "seconds": 3, "loose": 0, "rows": C.rig("frontsway", 1, None, None)}}
        self.assertIn('"76561198000000001"', recorder.head_js_text([clip]))
        text = recorder.build_cfg({"demo": "x.dem", "map": "m", "tickrate": 64}, recorder.make_run(recorder.load_config(create=False), {}), [clip], Path("/tmp/out"))
        at_tick = {l.split()[2]: l for l in text.splitlines() if "cs_clipper_cam" in l and "cam say" not in l}
        self.assertIn("prep 0", at_tick["1136"])
        self.assertIn("on 0", at_tick["1200"])
        self.assertIn("cs_clipper_cam off", at_tick["1400"])
        self.assertLess(text.index("mirv_script_load"), text.index("playdemo"))
        plain = {k: v for k, v in clip.items() if k not in ("cine_rig", "cine_rig_no")}
        self.assertIn("SHOTS = [];", recorder.head_js_text([plain]))              # loaded for its log marks only
        self.assertEqual(recorder.head_js_text([{"id": "x"}]), "")
        self.assertNotIn("cs_clipper_cam on", recorder.build_cfg({"demo": "x.dem", "map": "m", "tickrate": 64}, recorder.make_run(recorder.load_config(create=False), {}), [plain], Path("/tmp/out")))

    def test_console_check(self):
        def check(text, n=1):
            out = []
            recorder.check_head_camera(text, n, out.append)
            return out[0] if out else ""
        m = recorder.HEAD_MARK
        self.assertIn("OK, 1 shot(s)", check(f"12/27 {m} shot 0 point facemask, axes 0, head\n12/27 {m} shot 0 OK, 400 frames\n"))
        self.assertIn("facemask", check(f"{m} shot 0 point facemask, axes 0\n{m} shot 0 OK, 4 frames"))
        self.assertIn("did not start", check("nothing"))
        self.assertIn("no head point", check(f"{m} ready\n{m} shot 0 FAILED, no head point; points on this model: x"))
        self.assertEqual(check("", 0), "")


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
