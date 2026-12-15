import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "compile_timeline.py"
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("compile_timeline", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

PLAN = {
    "fps": 10,
    "source_frames": 12,
    "segments": [
        {"start": 1, "end": 4, "hold_before": 6, "hold_after": 0},
        {"start": 7, "end": 11},
    ],
    "clicks": [
        {"frame": 2, "x": 4, "y": 5},
        {"frame": 9, "approach_frame": 7, "x": 9, "y": 8, "move_ms": 170},
    ],
}


class CompileTimelineTests(unittest.TestCase):
    def test_shared_video_keeps_option_visible_and_result_readable(self):
        plan = {"fps": 30, "source_frames": 120,
                "segments": [{"start": 0, "end": 3, "reading": "option"},
                             {"start": 3, "end": 6},
                             {"start": 6, "end": 9, "reading": "result"}],
                "clicks": [{"frame": 3, "x": 20, "y": 30}]}
        output = MODULE.compile_timeline(plan)
        self.assertEqual(output["frames"], 54 + 3 + 75)
        self.assertIn("stop=51", output["filter"])
        click = output["clicks"][0]
        move = MODULE.plan_moves([click], (0, 0))[0]
        self.assertAlmostEqual(click["at"] - move["end"], 0.45)
        self.assertAlmostEqual(move["start"], 1.13)
        plan["segments"][0]["hold_after"] = 51
        self.assertEqual(MODULE.compile_timeline(plan), output)
        plan["clicks"] = []
        with self.assertRaisesRegex(ValueError, "click frame"):
            MODULE.compile_timeline(plan)

    def test_long_reading_counts_real_and_padded_frames_but_respects_explicit_limit(self):
        for end in (120, 30):
            click = {"frame": end, "x": 1, "y": 2}
            plan = {"fps": 30, "source_frames": 121, "clicks": [click],
                    "segments": [{"start": 0, "end": end, "reading": "screen",
                                  "hold_after": 120 - end}, {"start": end, "end": end + 1}]}
            self.assertEqual(MODULE.compile_timeline(plan)["clicks"][0]["frame"], 120)
            click["max_idle_ms"] = 2400
            with self.assertRaisesRegex(ValueError, "maximum 2400"):
                MODULE.compile_timeline(plan)

    def test_preserves_long_reading_and_rejects_unknown_profile(self):
        segment = {"start": 0, "end": 100, "reading": "screen"}
        plan = {"fps": 30, "source_frames": 100, "segments": [segment], "clicks": []}
        self.assertEqual(MODULE.compile_timeline(plan)["frames"], 100)
        segment["reading"] = "invalid"
        with self.assertRaisesRegex(ValueError, "reading"):
            MODULE.compile_timeline(plan)

    def test_hold_shifts_later_click_and_menu_anchor(self):
        updated = copy.deepcopy(PLAN)
        before = MODULE.compile_timeline(updated)
        updated["segments"][0]["hold_after"] += 1
        after = MODULE.compile_timeline(updated)
        self.assertEqual(after["frames"], before["frames"] + 1)
        self.assertEqual(after["clicks"][0], before["clicks"][0])
        self.assertEqual(after["clicks"][1], {
            "frame": 12, "at": 1.2, "approach_at": 1.0, "x": 9, "y": 8, "move_ms": 170,
            "idle_before_ms": 180,
        })

    def test_screen_move_ends_at_reading_boundary_even_across_a_cut(self):
        plan = {"fps": 30, "source_frames": 90,
                "segments": [{"start": 0, "end": 3, "reading": "screen"},
                             {"start": 10, "end": 90}],
                "clicks": [{"frame": 10, "x": 5, "y": 8}]}
        click = MODULE.compile_timeline(plan)["clicks"][0]
        self.assertAlmostEqual(click["approach_at"], 0.9)
        self.assertAlmostEqual(MODULE.plan_moves([click], (0, 0))[0]["end"], 1.6)
        plan["clicks"][0]["frame"] = 32
        with self.assertRaisesRegex(ValueError, "maximum 2000 ms.*cut the still frames"):
            MODULE.compile_timeline(plan)

    def test_first_short_reading_keeps_arrow_visible_and_respects_explicit_timing(self):
        plan = {"fps": 30, "source_frames": 25,
                "segments": [{"start": 0, "end": 24, "reading": "selection"},
                             {"start": 24, "end": 25}],
                "clicks": [{"frame": 24, "x": 5, "y": 8}]}
        click = MODULE.compile_timeline(plan)["clicks"][0]
        self.assertEqual(click["idle_before_ms"], 300)
        self.assertEqual(click["move_ms"], 500)
        plan["clicks"][0]["move_ms"] = 240
        click = MODULE.compile_timeline(plan)["clicks"][0]
        self.assertEqual(click["idle_before_ms"], 480)
        plan["clicks"][0]["approach_frame"] = 12
        click = MODULE.compile_timeline(plan)["clicks"][0]
        self.assertEqual(click["idle_before_ms"], 400)

    def test_records_idle_before_each_cursor_move(self):
        clicks = MODULE.compile_timeline(PLAN)["clicks"]
        move = MODULE.plan_moves(clicks, (0, 0))[0]
        self.assertAlmostEqual(move["end"] - move["start"], 0.22)
        self.assertAlmostEqual(clicks[0]["at"] - move["end"], 0.08)
        self.assertEqual([click["idle_before_ms"] for click in clicks], [400, 80])

    def test_rejects_a_long_still_wait_naming_the_click_and_the_seconds(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][0]["hold_before"] = 25
        with self.assertRaisesRegex(
                ValueError, r"clicks\[0\].*still 2[0-9]{3} ms.*start of the video.*between 0\.000 s and 2\.3"):
            MODULE.compile_timeline(updated)
        updated = copy.deepcopy(PLAN)
        updated["segments"][0]["hold_after"] += 10
        with self.assertRaisesRegex(
                ValueError, r"clicks\[1\].*still 1[0-9]{3} ms.*press of clicks\[0\].*between 0\.820 s"):
            MODULE.compile_timeline(updated)

    def test_rejects_a_first_move_before_the_arrow_can_be_seen(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][0]["hold_before"] = 1
        with self.assertRaisesRegex(ValueError, r"clicks\[0\].*0 ms into the video.*hold_before"):
            MODULE.compile_timeline(updated)

    def test_max_idle_ms_lets_one_click_wait_longer(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][0]["hold_before"] = 25
        updated["clicks"][0]["max_idle_ms"] = 3000
        compiled = MODULE.compile_timeline(updated)
        self.assertEqual(compiled["clicks"][0]["max_idle_ms"], 3000)
        self.assertGreater(compiled["clicks"][0]["idle_before_ms"], MODULE.CURSOR_IDLE_MAX_MS)
        updated["clicks"][0]["max_idle_ms"] = 0
        with self.assertRaisesRegex(ValueError, r"clicks\[0\].max_idle_ms"):
            MODULE.compile_timeline(updated)

    def test_menu_click_with_approach_frame_passes_and_measures_from_the_opening(self):
        plan = {
            "fps": 10, "source_frames": 40,
            "segments": [{"start": 0, "end": 40}],
            "clicks": [{"frame": 7, "x": 4, "y": 5},
                       {"frame": 22, "approach_frame": 12, "x": 9, "y": 8, "move_ms": 330}],
        }
        clicks = MODULE.compile_timeline(plan)["clicks"]
        self.assertEqual(clicks[1]["idle_before_ms"], 380)

    def test_rejects_cut_that_removes_click(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][0]["end"] = 2
        with self.assertRaisesRegex(ValueError, r"clicks\[0\]\.frame.*removed"):
            MODULE.compile_timeline(updated)

    def test_rejects_cut_that_removes_menu_anchor(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][1]["start"] = 8
        with self.assertRaisesRegex(ValueError, r"approach_frame.*removed"):
            MODULE.compile_timeline(updated)

    def test_rejects_overlap_and_non_numeric_filters(self):
        updated = copy.deepcopy(PLAN)
        updated["segments"][1]["start"] = 3
        with self.assertRaisesRegex(ValueError, "nonoverlapping"):
            MODULE.compile_timeline(updated)
        updated["segments"][1]["start"] = "7[cut0]"
        with self.assertRaisesRegex(ValueError, "must be an integer"):
            MODULE.compile_timeline(updated)

    def test_field_errors_name_the_missing_and_unsupported_fields(self):
        updated = copy.deepcopy(PLAN)
        del updated["clicks"][0]["x"]
        updated["clicks"][0]["colour"] = "red"
        with self.assertRaisesRegex(ValueError, r"clicks\[0\] has missing x; unsupported colour"):
            MODULE.compile_timeline(updated)
        with self.assertRaisesRegex(ValueError, "Timeline must be a JSON object"):
            MODULE.compile_timeline([])

    def test_cursor_block_defaults_and_validation(self):
        self.assertEqual(MODULE.compile_timeline(PLAN)["cursor"], {"seed": MODULE.DEFAULT_SEED})
        updated = copy.deepcopy(PLAN)
        updated["cursor"] = {"seed": 4, "start_x": 3, "start_y": 6}
        self.assertEqual(MODULE.compile_timeline(updated)["cursor"], {"seed": 4, "start": [3, 6]})
        updated["cursor"] = {"start_x": 3}
        with self.assertRaisesRegex(ValueError, "both start_x and start_y"):
            MODULE.compile_timeline(updated)

    def test_cursor_accepts_boolean_click_feedback(self):
        updated = copy.deepcopy(PLAN)
        for enabled in (True, False):
            updated["cursor"] = {"click_feedback": enabled}
            self.assertIs(MODULE.compile_timeline(updated)["cursor"]["click_feedback"], enabled)
        updated["cursor"]["click_feedback"] = "true"
        with self.assertRaisesRegex(ValueError, "cursor.click_feedback must be a boolean"):
            MODULE.compile_timeline(updated)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg on PATH")
    def test_filter_cuts_and_repeats_exact_source_frames(self):
        plan = MODULE.compile_timeline(PLAN)
        source = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=16x16:r=10:d=1.2"]
        output = ["-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        source_pixels = subprocess.check_output([*source, *output])
        edited_pixels = subprocess.check_output([
            *source, "-filter_complex", plan["filter"], "-map", "[video]",
            "-fps_mode", "passthrough", *output,
        ])
        frame_bytes = 16 * 16 * 3
        expected_frames = (1,) * 7 + (2, 3, 7, 8, 9, 10)
        self.assertEqual(edited_pixels, b"".join(
            source_pixels[frame * frame_bytes:(frame + 1) * frame_bytes]
            for frame in expected_frames
        ))
