"""The recording scripts stay out of the CS2 folder (cs2_folder.py), with a fallback if CS2 can't read them."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cs2_folder, recorder

OLD = ("cs_clipper_run.cfg", "cs_clipper_cine.cfg")


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.cs2 = self.tmp / "Steam" / "steamapps" / "common" / "Counter-Strike Global Offensive"
        self.game = self.cs2 / "game" / "csgo" / "cfg"
        self.game.mkdir(parents=True)
        self.mine = self.tmp / "Steam" / "userdata" / "123" / "730" / "local" / "cfg"
        self.mine.mkdir(parents=True)
        (self.mine / "cs2_video.txt").write_text("my video")
        (self.mine / "cs2_user_convars_0_slot0.vcfg").write_text("my crosshair")
        p = mock.patch.object(cs2_folder, "FOLDER", self.tmp / "app" / "cs2_config")
        p.start(); self.addCleanup(p.stop)
        self.own = cs2_folder.FOLDER / "cfg"


class Settings(Base):
    def test_settings_are_copied_fresh_and_originals_untouched(self):
        cs2_folder.prepare(self.cs2, lambda *_: None)
        (self.own / "cs2_video.txt").write_text("changed by a recording")
        cs2_folder.prepare(self.cs2, lambda *_: None)
        self.assertEqual((self.own / "cs2_video.txt").read_text(), "my video")
        self.assertEqual((self.own / "cs2_user_convars_0_slot0.vcfg").read_text(), "my crosshair")
        self.assertEqual((self.mine / "cs2_video.txt").read_text(), "my video")

    def test_logged_in_account_wins_over_the_newest(self):
        other = self.tmp / "Steam" / "userdata" / "999" / "730" / "local" / "cfg"
        other.mkdir(parents=True)
        (other / "cs2_video.txt").write_text("x")
        os.utime(self.mine / "cs2_video.txt", (1, 1))
        self.assertEqual(cs2_folder.find_settings(self.cs2), other)
        with mock.patch.object(cs2_folder, "_steam_registry", return_value=(str(self.tmp / "Steam"), 123)):
            self.assertEqual(cs2_folder.find_settings(self.cs2), self.mine)

    def test_missing_settings_warn(self):
        log = []
        cs2_folder.prepare(self.tmp / "a" / "b" / "c" / "d", log.append)
        self.assertIn("default graphics", log[0])

    def test_remove_only_touches_our_two_files(self):
        for n in (*OLD, "autoexec.cfg"):
            (self.game / n).write_text("x")
        self.assertEqual(cs2_folder.remove_scripts(self.cs2), [])
        self.assertEqual([f.name for f in self.game.iterdir()], ["autoexec.cfg"])


class Recording(Base):
    """execute_job with a pretend HLAE/CS2."""
    def record(self, reads_own=True, xml="<campath/>", **cfg):
        hlae = self.tmp / "HLAE" / "HLAE.exe"
        exe = self.cs2 / "game" / "bin" / "win64" / "cs2.exe"
        demo = self.tmp / "a.dem"
        for f in (hlae, exe, demo):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"")
        run_cfg = {**recorder.DEFAULT_CONFIG, **recorder.DEFAULT_STYLE, "style": dict(recorder.DEFAULT_STYLE), "hlae_path": str(hlae),
                   "cs2_path": str(self.cs2), "output_dir": str(self.tmp / "out"), **cfg}
        plan = {"run": run_cfg, "meta": {"demo": str(demo)}, "cfg_text": "all", "out_name": "job", "clips": [{"player": "p"}],
                "passes": [{"no": 1, "clips": [{"player": "p"}], "cfg_text": "script", "campath_xml": xml}]}
        self.starts, self.log, self.seen = [], [], []
        console = self.cs2 / "game" / "csgo" / "console.log"

        def start(cmd, log):
            self.starts.append(cmd)
            self.seen.append({"own": sorted(f.name for f in self.own.glob("cs_clipper*")) if self.own.exists() else [],
                              "game": sorted(f.name for f in self.game.glob("cs_clipper*"))})
            uses_own = any("USRLOCALCSGO=" in c for c in cmd)
            console.write_text(recorder.SCRIPT_LOADED if reads_own or not uses_own else
                               "[InputService] exec: couldn't exec '{*}cfg/cs_clipper_run.cfg', unable to read file")

        def wait(log, stop, on_poll):
            on_poll()
            return True
        with mock.patch.object(recorder, "start_hlae", start), mock.patch.object(recorder, "wait_for_cs2", wait), \
                mock.patch.object(recorder, "finalize"), mock.patch.object(recorder, "ffmpeg_ok", return_value=True), \
                mock.patch.object(recorder, "verify_insecure"), mock.patch.object(recorder, "file_version", return_value=None):
            recorder.execute_job(plan, self.log.append)
        self.left = sorted(f.name for f in self.game.iterdir())
        self.console = console

    def test_nothing_goes_into_the_game_folder(self):
        (self.game / OLD[0]).write_text("left by 3.11")
        self.record()
        self.assertEqual(len(self.starts), 1)
        self.assertIn(f"USRLOCALCSGO={cs2_folder.FOLDER}", self.starts[0])
        self.assertEqual(self.seen[0], {"own": sorted(OLD), "game": []})
        self.assertEqual(self.left, [])
        self.assertFalse(self.console.exists())
        self.assertTrue((self.tmp / "out" / "job" / "console.log").is_file())
        self.assertIn("CS2 read the recording script from the app's own folder.", self.log)

    def test_falls_back_to_the_game_folder_and_cleans_up(self):
        self.record(reads_own=False)
        self.assertEqual(len(self.starts), 2)
        self.assertNotIn("USRLOCALCSGO", " ".join(self.starts[1]))
        self.assertEqual(self.seen[1]["game"], sorted(OLD))
        self.assertEqual(self.left, [])

    def test_switched_off_uses_the_game_folder_and_resets_hlae(self):
        self.record(own_cfg_folder=False)
        self.assertEqual(self.seen[0], {"own": [], "game": sorted(OLD)})
        self.assertIn("CS_CLIPPER=1", self.starts[0])       # HLAE remembers the last -addEnv, so it must be replaced
        self.assertEqual(self.left, [])

    def test_every_launch_is_still_insecure(self):
        self.record(reads_own=False)
        for cmd in self.starts:
            recorder.check_launch(cmd)                      # raises if not
            self.assertIn("-insecure", cmd[cmd.index("-cmdLine") + 1])


if __name__ == "__main__":
    unittest.main()
