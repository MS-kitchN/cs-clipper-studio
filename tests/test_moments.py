"""Effects at one kill (moments.py): the recording script, the X-ray session, and the finished picture and sound.
The last part plays "CS2": it writes test takes at the ticks the script asks for and lets the real FFmpeg step finish them."""
import math, re, shutil, struct, subprocess, sys, tempfile, unittest, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import moments as M, recorder                                                    # noqa: E402

SID = "76561198000000001"


def clip(cid="a", start=1000, end=1640, sid=SID, **more):
    return {"id": cid, "steamid": sid, "player": "p" + cid, "team": 2, "round": 1, "user_id": 3, "label": "kill " + cid, "start_tick": start, "end_tick": end, **more}


def fx(kind, tick=1320, before=1, after=1, **more):
    return {"kind": kind, "tick": tick, "before": before, "after": after, **more}


def plan(clips, **style):
    sel = {"demo": "/nope/x.dem", "map": "de_x", "tickrate": 64, "clips": clips, "sequence": [c["id"] for c in clips]}
    return recorder.plan_job(sel, {**recorder.load_config(create=False), "output_dir": "/tmp/none"}, style)


def lines(text, word):
    return [(int(l.split()[2]), l.split('"', 1)[1].rsplit('"', 1)[0]) for l in text.splitlines() if l.startswith("mirv_cmd addAtTick") and word in l]


class Resolve(unittest.TestCase):
    def test_ticks_stay_inside_the_clip(self):
        r = M.resolve(clip(fx=[fx("xray", before=99, after=1)]))[0]
        self.assertEqual((r["a"], r["b"]), (1000, 1384))
        self.assertEqual(M.resolve(clip(fx=[fx("xray", tick=5000)])), [])

    def test_without_a_kill_it_covers_the_clip(self):
        r = M.resolve(clip(fx=[{"kind": "look", "preset": "warm"}]))[0]
        self.assertEqual((r["a"], r["b"], r["preset"]), (1000, 1640, "warm"))

    def test_nonsense_is_ignored_or_limited(self):
        self.assertEqual(M.resolve(clip(fx=[{"kind": "nope"}, None, "x"])), [])
        self.assertEqual(M.resolve(clip(fx=[fx("slowmo", speed=1)]))[0]["speed"], 25)
        self.assertEqual(M.resolve(clip(fx=[fx("slowmo", speed="abc")]))[0]["speed"], 50)
        self.assertEqual(M.resolve(clip()), [])

    def test_commands_cannot_break_the_script(self):
        self.assertEqual(M.clean_commands('say "hi"; cl_drawhud 0\n// no\n\nmirv_fov 60'), ["say hi", "cl_drawhud 0", "mirv_fov 60"])

    def test_close_xray_parts_become_one(self):
        c = clip(fx=[fx("xray", 1200, .5, .3), fx("xray", 1260, .5, .3), fx("xray", 1500, .5, .3)])
        self.assertEqual(len(M.xray_windows(c, {})), 2)


class Script(unittest.TestCase):
    def test_xray_under_the_live_hud_gets_its_own_session(self):
        """the bug: spec_show_xray does nothing while mirv_pov is active"""
        p = plan([clip(fx=[fx("xray")])], hud_style="live")
        main, extra = p["passes"]
        self.assertNotIn("spec_show_xray 1", main["cfg_text"])
        self.assertRegex(main["cfg_text"], r"\nmirv_pov (?!-1)")
        self.assertIn("\nmirv_pov -1\n", extra["cfg_text"])
        self.assertIn("spec_show_xray 1", extra["cfg_text"])
        self.assertEqual([t for t, _ in lines(extra["cfg_text"], "record start")], [1256])
        self.assertEqual([t for t, _ in lines(extra["cfg_text"], "record end")], [1384])
        self.assertEqual([t for t, _ in lines(main["cfg_text"], "record start")], [1000])
        self.assertEqual(p["meta"]["recording_order"], ["a", "a@1256"])
        self.assertEqual([c["id"] for c in p["clips"]], ["a"])
        self.assertIn("cl_draw_only_deathnotices 1", extra["cfg_text"])
        self.assertTrue(any("live-player HUD" in w for w in p["warnings"]))

    def test_xray_for_the_whole_video_under_the_live_hud(self):
        p = plan([clip("a"), clip("b", 3000, 3600, "76561198000000002")], hud_style="live", xray={"mode": "outline"})
        self.assertEqual(len(p["passes"]), 1)                                    # recorded once, not twice
        self.assertIn("\nmirv_pov -1\n", p["passes"][0]["cfg_text"])
        self.assertIn("spec_show_xray 1", p["passes"][0]["cfg_text"])
        self.assertEqual(p["meta"]["recording_order"], ["a", "b"])

    def test_other_huds_switch_xray_in_the_same_session(self):
        p = plan([clip(fx=[fx("xray")])], hud_style="spectator")
        self.assertEqual(len(p["passes"]), 1)
        got = lines(p["cfg_text"], "spec_show_xray")
        self.assertIn((1256, "spec_show_xray 1"), got)
        self.assertIn((1384, "spec_show_xray 0"), got)

    def test_experiment_keeps_the_live_hud(self):
        p = plan([clip(fx=[fx("xray")])], hud_style="live", xray={"method": "live"})
        self.assertEqual(len(p["passes"]), 1)
        self.assertEqual([c for _, c in lines(p["cfg_text"], "glow o")], ["cs_clipper_cam glow on", "cs_clipper_cam glow off"])
        self.assertTrue(p["passes"][0]["head_js"])

    def test_two_players_and_one_xray_part(self):
        p = plan([clip("a", fx=[fx("xray"), fx("xray", 1600, .5, .1)]), clip("b", 3000, 3600, "76561198000000002")], hud_style="live")
        self.assertEqual([ps["xray"] for ps in p["passes"]], [False, False, True])
        self.assertEqual(p["meta"]["recording_order"], ["a", "b", "a@1256", "a@1568"])

    def test_nothing_changes_without_effects(self):
        p = plan([clip()], hud_style="live")
        for word in ("xray", "cs_clipper_cam", "mirv_script_load"):
            self.assertNotIn(word, p["cfg_text"])
        self.assertFalse(p["run"]["post"])

    def test_zoom_hud_and_commands(self):
        p = plan([clip(fx=[fx("zoom", amount=200), fx("hud"), fx("cmd", start="mirv_fov 60; echo a", end="mirv_fov default")])], hud_style="spectator")
        t = p["cfg_text"]
        self.assertEqual(lines(t, "cam zoom"), [(1256, "cs_clipper_cam zoom 2.000 2.000 0.18")])
        self.assertEqual(lines(t, "cl_drawhud"), [(1256, "cl_drawhud 0"), (1384, "cl_drawhud 1")])
        self.assertEqual(lines(t, "mirv_fov"), [(1256, "mirv_fov 60"), (1384, "mirv_fov default")])
        self.assertTrue(p["passes"][0]["head_js"])
        self.assertIn("mirv_script_load", t)

    def test_whole_clip_effects_are_on_from_the_first_frame(self):
        t = plan([clip(fx=[{"kind": "hud"}, {"kind": "cmd", "start": "echo x"}])], hud_style="spectator")["cfg_text"]
        self.assertEqual(lines(t, "cl_drawhud"), [(998, "cl_drawhud 0"), (1640, "cl_drawhud 1")])
        self.assertEqual(lines(t, "echo x"), [(998, "echo x")])

    def test_hidden_hud_and_a_shot_do_not_fight(self):
        run = recorder.make_run(recorder.load_config(create=False), {"hud_style": "spectator"})
        for hud, want in ((fx("hud", 1320, 1, 1), [(1256, 0), (1300, 0), (1450, 1)]),      # HUD part ends inside the shot
                          (fx("hud", 1450, 1, 1), [(1300, 0), (1386, 0), (1514, 1)])):     # shot ends inside the HUD part
            c = clip(fx=[hud], cine={"shot": "hero"}, cine_window=(1300, 1450))
            text = recorder.build_cfg({"demo": "x", "tickrate": 64}, run, [c], Path("/tmp/x"))
            got = sorted({(t, int(re.search(r"cl_drawhud (\d)", l)[1])) for t, l in lines(text, "cl_drawhud")})
            self.assertEqual(got, want)

    def test_slow_motion_asks_for_more_frames(self):
        c = plan([clip(fx=[fx("slowmo", speed=25)])], fps=60)["clips"][0]
        self.assertEqual((c["rec_fps"], c["no_blur"]), (240, True))
        c = plan([clip(fx=[fx("slowmo", speed=50)])], fps=240, motion_blur=900)["clips"][0]
        self.assertEqual((c["rec_fps"], c["no_blur"]), (960, False))
        c = plan([clip(fx=[fx("slowmo", speed=25)])], fps=60, motion_blur=300)["clips"][0]
        self.assertEqual(c["rec_fps"], 480)                                      # 300 is no multiple of 240


W, H, SPEED = 320, 180, 40                                                       # a white bar moves 40 pixels per second of demo time


@unittest.skipUnless(shutil.which("ffmpeg"), "needs FFmpeg")
class Finished(unittest.TestCase):
    """red take = normal recording, green take = X-ray session"""
    def record(self, p, out):
        import numpy as np
        rates = {}
        for ps in p["passes"]:
            t, folder, n = ps["cfg_text"], out if ps["no"] == 1 else out / f"p{ps['no']}", 0
            starts, ends = lines(t, "record start"), lines(t, "record end")
            fps_at = lines(t, "record fps")
            for (a, _), (b, _) in zip(starts, ends):
                fps = int([c for tk, c in fps_at if tk <= a][-1].split()[-1]) if fps_at else p["run"]["record_fps"]
                take = folder / f"take{n:04d}"
                take.mkdir(parents=True)
                n += 1
                zero = p["clips"][0]["start_tick"]
                ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                                       "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-pix_fmt", "yuv420p", str(take / "video.mp4")], stdin=subprocess.PIPE)
                for i in range(round((b - a) / 64 * fps)):
                    im = np.zeros((H, W, 3), "uint8")
                    im[:, :, 1 if ps["xray"] else 0] = 110
                    x = int(((a - zero) / 64 + i / fps) * SPEED)
                    im[:, x:x + 6] = 255
                    ff.stdin.write(im.tobytes())
                ff.stdin.close(); ff.wait()
                with wave.open(str(take / "audio.wav"), "wb") as w:
                    w.setparams((1, 2, 48000, 0, "NONE", ""))
                    w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 48000 * 2 * math.pi * 440))) for i in range(int((b - a) / 64 * 48000))))
                rates[take] = fps

    def make(self, effects, seconds=6, **style):
        import json
        import numpy as np
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        out = Path(d)
        p = plan([clip(end=1000 + seconds * 64, fx=effects)], **{"width": W, "height": H, "fps": 30, "quality": 8, **style})
        (out / "settings.json").write_text(json.dumps(p["run"]))
        (out / "selection.json").write_text(json.dumps(p["meta"]))
        self.record(p, out)
        done = recorder.finalize(out, p["run"], lambda s: self.log.append(s))
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(done), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        self.sound = recorder.probe_duration("ffmpeg", done)
        im = np.frombuffer(raw, "uint8").reshape(-1, H, W, 3)
        row = im[:, H // 2].astype(int)
        return im, [float((np.clip(r.min(1) - 120, 0, None) * np.arange(W)).sum() / max(1, np.clip(r.min(1) - 120, 0, None).sum())) / SPEED for r in row]

    def setUp(self):
        self.log = []

    def side(self, im, t, fps=30):
        """which take is on screen: average red and green, away from the bar"""
        px = im[min(len(im) - 1, round(t * fps))][:, -40:].reshape(-1, 3).mean(0)
        return "xray" if px[1] > px[0] else "normal"

    def test_xray_part_replaces_the_picture_at_the_right_time(self):
        im, bar = self.make([fx("xray", 1192, 1, 1)], hud_style="live")          # seconds 2 to 4
        self.assertEqual([self.side(im, t) for t in (0.5, 1.9, 2.3, 3, 3.7, 4.2, 5.5)], ["normal", "normal", "xray", "xray", "xray", "normal", "normal"])
        self.assertAlmostEqual(len(im) / 30, 6, delta=0.07)
        for i in range(5, len(bar) - 5):                                         # the bar never jumps: both takes are in step
            self.assertAlmostEqual(bar[i], i / 30 + 0.07, delta=0.06, msg=i)

    def test_xray_with_motion_blur(self):
        im, bar = self.make([fx("xray", 1192, 1, 1)], hud_style="live", motion_blur=120)
        self.assertEqual([self.side(im, t) for t in (1.9, 2.3, 3.7, 4.2)], ["normal", "xray", "xray", "normal"])
        self.assertTrue(all(b >= a - 0.03 for a, b in zip(bar[4:-4], bar[5:-4])))

    def test_a_missing_xray_take_is_no_disaster(self):
        old = self.record

        def without(p, out):
            old(p, out)
            shutil.rmtree(out / "p2")
        self.record = without
        im, _ = self.make([fx("xray", 1192, 1, 1)], hud_style="live")
        self.assertEqual(self.side(im, 3), "normal")
        self.assertTrue(any("X-ray part" in x for x in self.log))

    def test_slow_motion(self):
        im, bar = self.make([fx("slowmo", 1192, 1, 1, speed=50)], hud_style="spectator")      # seconds 2 to 4 take 4 seconds
        self.assertAlmostEqual(len(im) / 30, 8, delta=0.1)
        self.assertAlmostEqual(self.sound, 8, delta=0.12)
        for t, demo in ((1, 1), (2, 2), (3, 2.5), (4, 3), (6, 4), (7, 5)):
            self.assertAlmostEqual(bar[round(t * 30)], demo + 0.07, delta=0.07, msg=t)
        slow = bar[65:175]
        self.assertGreater(len({round(b, 3) for b in slow}), 65)                 # 55 would be every frame shown twice

    def test_slow_motion_and_xray_together(self):
        im, bar = self.make([fx("xray", 1192, 1, 1), fx("slowmo", 1192, 0.5, 0.5, speed=25)], hud_style="live")
        self.assertAlmostEqual(len(im) / 30, 9, delta=0.1)
        self.assertEqual([self.side(im, t) for t in (1.8, 2.4, 4.5, 6.8, 7.3)], ["normal", "xray", "xray", "xray", "normal"])

    def test_color_look_only_for_its_part(self):
        im, _ = self.make([fx("look", 1192, 1, 1, preset="mono", strength=100)], hud_style="spectator")
        red = lambda t: (lambda p: p[0] - p[1])(im[round(t * 30)][:, -40:].reshape(-1, 3).mean(0))
        self.assertGreater(red(1), 80)
        self.assertLess(red(3), 40)
        self.assertGreater(red(5), 80)


if __name__ == "__main__":
    unittest.main()
