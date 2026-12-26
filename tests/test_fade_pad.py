"""Crossfade must not hide kills: every clip is recorded `transition_seconds` longer on both sides."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recorder


class FadePad(unittest.TestCase):
    clips = [{"start_tick": 1000, "end_tick": 1640, "player": "a", "round": 1},
             {"start_tick": 3000, "end_tick": 3640, "player": "a", "round": 2}]

    def test_pad_applied_for_fade(self):
        run = {"transition": "fade", "transition_seconds": 0.5, "concat": True}
        pad = recorder.fade_pad_seconds(run)
        self.assertEqual(pad, 0.5)
        out, _ = recorder.prepare_clips(self.clips, 64, 2.0, pad)
        self.assertEqual(out[0]["start_tick"], 1000 - 32)
        self.assertEqual(out[0]["end_tick"], 1640 + 32)

    def test_no_pad_for_cut_or_separate_files(self):
        self.assertEqual(recorder.fade_pad_seconds({"transition": "cut", "transition_seconds": 0.5}), 0.0)
        self.assertEqual(recorder.fade_pad_seconds({"transition": "fade", "transition_seconds": 0.5, "concat": False}), 0.0)
        out, _ = recorder.prepare_clips(self.clips, 64, 2.0, 0.0)
        self.assertEqual(out[0]["start_tick"], 1000)

    def test_input_not_modified(self):
        recorder.prepare_clips(self.clips, 64, 2.0, 0.5)
        self.assertEqual(self.clips[0]["start_tick"], 1000)


if __name__ == "__main__":
    unittest.main()
