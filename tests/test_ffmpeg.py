"""FFmpeg discovery and the clear message when it is missing."""
import sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recorder


class Find(unittest.TestCase):
    def test_typed_path_wins(self):
        self.assertEqual(recorder.find_ffmpeg({"hlae_path": "x", "ffmpeg_path": "C:/me/ffmpeg.exe"}), "C:/me/ffmpeg.exe")
        self.assertFalse(recorder.ffmpeg_ok({"hlae_path": "x", "ffmpeg_path": "C:/me/missing/ffmpeg.exe"}))

    def test_hlae_folder_is_searched(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("shutil.which", return_value=None):
            exe = Path(d) / "ffmpeg" / "bin" / "ffmpeg.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            cfg = {"hlae_path": str(Path(d) / "HLAE.exe"), "ffmpeg_path": ""}
            self.assertEqual(recorder.find_ffmpeg(cfg), str(exe))
            self.assertTrue(recorder.ffmpeg_ok(cfg))

    def test_missing_is_reported_not_crashing(self):
        with mock.patch("shutil.which", return_value=None), mock.patch.object(recorder, "ffmpeg_candidates", return_value=[]):
            cfg = {"hlae_path": "C:/nope/HLAE.exe", "ffmpeg_path": ""}
            self.assertFalse(recorder.ffmpeg_ok(cfg))
        self.assertIn("winget install Gyan.FFmpeg", recorder.FFMPEG_HELP)


if __name__ == "__main__":
    unittest.main()
