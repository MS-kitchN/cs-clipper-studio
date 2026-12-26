"""Clip ends near the end of a round, the classic scope and tracer commands."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import effects, input_overlay, recorder
from parse_demo import TICKRATE, build_clips

T = TICKRATE
ROUNDS = [
    {"round": 1, "start_tick": 0, "live_tick": 10 * T, "end_tick": 60 * T},
    {"round": 2, "start_tick": 67 * T, "live_tick": 77 * T, "end_tick": 120 * T},
]


def kill(tick, rnd=1):
    return {"tick": tick, "round": rnd, "attacker": "a", "attacker_steamid": "1", "attacker_team": 2, "weapon": "ak47", "flags": []}


def end_of(ticks, rnd=1, **kw):
    return build_clips([kill(t, rnd) for t in ticks], ROUNDS, **kw)[0]["end_tick"]


class RoundEndTail(unittest.TestCase):
    def test_kill_in_the_middle_gets_normal_pad(self):
        self.assertEqual(end_of([30 * T]), 33 * T)

    def test_last_kill_at_round_end_is_not_cut_off(self):
        # round_end fires on the last kill: the clip used to stop right there
        self.assertEqual(end_of([60 * T]), 63 * T)

    def test_short_pad_still_gets_a_tail_after_the_round_ended(self):
        self.assertEqual(end_of([60 * T], pad_seconds=0.5), 62 * T)
        self.assertEqual(end_of([59 * T], pad_seconds=1.0), 62 * T)

    def test_tail_setting(self):
        self.assertEqual(end_of([60 * T], pad_seconds=0, end_tail_seconds=1.0), 61 * T)

    def test_never_runs_into_the_next_round(self):
        self.assertEqual(end_of([60 * T], pad_seconds=30, end_tail_seconds=30), 66 * T)

    def test_last_round_is_capped(self):
        self.assertEqual(end_of([120 * T], rnd=2, pad_seconds=30), 124 * T)

    def test_start_is_still_after_live(self):
        c = build_clips([kill(11 * T)], ROUNDS)[0]
        self.assertEqual(c["start_tick"], 10 * T)


class Commands(unittest.TestCase):
    def cmds(self, **cam):
        return effects.console_commands({"camera": cam})

    def test_defaults_add_nothing(self):
        self.assertEqual(self.cmds(), [])

    def test_classic_scope(self):
        self.assertIn("cl_sniper_show_inaccuracy 0", self.cmds(classic_scope=True))

    def test_tracers(self):
        self.assertIn("r_drawtracers_firstperson 0", self.cmds(tracers="off"))
        self.assertIn("r_drawtracers_firstperson 1", self.cmds(tracers="on"))
        self.assertFalse([c for c in self.cmds(tracers="default") if "tracers" in c])


class OverlayPosition(unittest.TestCase):
    V, O = (1920, 1080), (300, 200)

    def test_old_corner_setting_still_works(self):
        self.assertEqual(input_overlay.position("bottom-left", self.O, self.V), (30, 850))
        self.assertEqual(input_overlay.position({"corner": "top-right"}, self.O, self.V), (1590, 30))

    def test_free_position_wins_over_corner(self):
        o = {"corner": "top-left", "pos_x": 50, "pos_y": 100}
        self.assertEqual(input_overlay.position(o, self.O, self.V), (810, 850))
        self.assertIn("0.5000*", input_overlay.overlay_xy_expr(o))

    def test_values_are_clamped_and_bad_values_fall_back(self):
        self.assertEqual(input_overlay.anchor({"pos_x": 500, "pos_y": -5}), (1.0, 0.0))
        self.assertEqual(input_overlay.anchor({"pos_x": "x", "pos_y": 3, "corner": "top-right"}), (1.0, 0.0))


class VoiceMasks(unittest.TestCase):
    A = {"user_id": 0, "slots_mine": [0, 2, 3, 5, 6], "slots_enemy": [1, 4, 7, 8, 9]}
    B = {"user_id": 1, "slots_mine": [1, 4, 7, 8, 9], "slots_enemy": [0, 2, 3, 5, 6]}

    def test_everyone(self):
        self.assertEqual(recorder.voice_masks([self.A], "all"), (-1, -1, None))

    def test_my_team_and_enemy_are_bit_sums_of_the_slots(self):
        self.assertEqual(recorder.voice_masks([self.A], "team"), (1 + 4 + 8 + 32 + 64, 0, None))
        self.assertEqual(recorder.voice_masks([self.A], "enemy"), (2 + 16 + 128 + 256 + 512, 0, None))

    def test_only_the_watched_player(self):
        self.assertEqual(recorder.voice_masks([self.A, self.B], "player")[:2], (3, 0))

    def test_same_team_twice_is_fine(self):
        self.assertEqual(recorder.voice_masks([self.A, dict(self.A)], "team")[:2], (109, 0))

    def test_both_teams_in_one_session_falls_back_to_everyone(self):
        lo, hi, warn = recorder.voice_masks([self.A, self.B], "team")
        self.assertEqual((lo, hi), (-1, -1)); self.assertTrue(warn)

    def test_unknown_slots_fall_back(self):
        self.assertEqual(recorder.voice_masks([{"user_id": None}], "player")[:2], (-1, -1))

    def test_high_slots_use_the_h_number(self):
        lo, hi, _ = recorder.voice_masks([{"user_id": 33, "slots_mine": [33], "slots_enemy": []}], "team")
        self.assertEqual((lo, hi), (0, 2))
        lo, _, _ = recorder.voice_masks([{"user_id": 31, "slots_mine": [31], "slots_enemy": []}], "team")
        self.assertEqual(lo, -(1 << 31))


if __name__ == "__main__":
    unittest.main()
