import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import cursor_path  # noqa: E402

TIMELINE = {
    "fps": 30,
    "frames": 120,
    "clicks": [
        {"frame": 30, "at": 1.0, "x": 100, "y": 150},
        {"frame": 96, "at": 3.2, "x": 700, "y": 1500, "approach_at": 2.7, "move_ms": 330},
    ],
}
WIDTH, HEIGHT = 882, 1762


class CursorPathTests(unittest.TestCase):
    def test_same_seed_draws_the_same_path_and_another_seed_does_not(self):
        first = cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT, seed=3)
        self.assertEqual(first, cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT, seed=3))
        self.assertNotEqual(first, cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT, seed=4))

    def test_every_click_frame_shows_the_exact_point(self):
        for seed in range(10):
            frames = cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT, seed=seed)
            for click in TIMELINE["clicks"]:
                self.assertEqual(frames[click["frame"]], [click["x"], click["y"]], f"seed {seed}")

    def test_menu_click_moves_from_its_anchor_and_rests_before_the_click(self):
        moves = cursor_path.plan_moves(TIMELINE["clicks"], (0.0, 0.0))
        self.assertAlmostEqual(moves[1]["start"], 2.7)
        self.assertAlmostEqual(moves[1]["end"], 3.03)
        frames = cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT)
        resting_frames = frames[math.ceil(3.03 * 30):96 + 1]
        self.assertTrue(all(frame == [700, 1500] for frame in resting_frames))
        self.assertNotEqual(frames[int(2.8 * 30)], [700, 1500])

    def test_a_move_never_starts_before_the_previous_press_ends(self):
        clicks = [{"at": 1.0, "x": 10, "y": 10}, {"at": 1.2, "x": 300, "y": 300}]
        moves = cursor_path.plan_moves(clicks, (0.0, 0.0))
        self.assertGreaterEqual(moves[1]["start"], 1.0 + cursor_path.PRESS_MS / 1000)
        self.assertLessEqual(moves[1]["end"], 1.2)

    def test_long_moves_curve_and_sometimes_overshoot_then_land_exactly(self):
        move = {"start": 0.0, "end": 0.4, "origin": (100.0, 100.0), "target": (700.0, 1500.0)}
        overshoots = 0
        for seed in range(20):
            shape = cursor_path.shape_move(move, random.Random(seed), WIDTH, HEIGHT)
            self.assertEqual(cursor_path.position_during(shape, 0.4), move["target"])
            middle = cursor_path.position_during(shape, 0.2)
            straight_y = 100 + (middle[0] - 100) * 1400 / 600
            self.assertGreater(abs(middle[1] - straight_y), 1, f"seed {seed} is a straight line")
            if shape["overshoot"]:
                overshoots += 1
                past = cursor_path.position_during(shape, 0.4 * 0.82)
                self.assertGreater(past[1], 1500)
        self.assertGreater(overshoots, 0)
        self.assertLess(overshoots, 20)

    def test_positions_stay_inside_the_frame(self):
        clicks = [{"frame": 15, "at": 0.5, "x": 0, "y": 0},
                  {"frame": 60, "at": 2.0, "x": WIDTH - 1, "y": HEIGHT - 1}]
        timeline = {"fps": 30, "frames": 75, "clicks": clicks}
        for seed in range(10):
            for x, y in cursor_path.cursor_frames(timeline, WIDTH, HEIGHT, seed=seed):
                self.assertTrue(0 <= x <= WIDTH - 1 and 0 <= y <= HEIGHT - 1)

    def test_explicit_start_point_is_used_until_the_first_move(self):
        frames = cursor_path.cursor_frames(TIMELINE, WIDTH, HEIGHT, start=(400, 900))
        self.assertEqual(frames[0], [400, 900])


if __name__ == "__main__":
    unittest.main()
