import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "compile_timeline.py"
SPEC = importlib.util.spec_from_file_location("compile_timeline", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

PLAN = {
    "fps": 10,
    "source_frames": 12,
    "segments": [
        {"start": 1, "end": 4, "hold_before": 1, "hold_after": 2},
        {"start": 7, "end": 11},
    ],
    "clicks": [
        {"frame": 2, "x": 4, "y": 5},
        {"frame": 9, "approach_frame": 7, "x": 9, "y": 8, "move_ms": 170},
    ],
}


class CompileTimelineTests(unittest.TestCase):
    def test_hold_shifts_later_click_and_menu_anchor(self):
        updated = copy.deepcopy(PLAN)
        before = MODULE.compile_timeline(updated)
        updated["segments"][0]["hold_after"] += 3
        after = MODULE.compile_timeline(updated)
        self.assertEqual(after["frames"], before["frames"] + 3)
        self.assertEqual(after["clicks"][0], before["clicks"][0])
        self.assertEqual(after["clicks"][1], {
            "frame": 11, "at": 1.1, "approach_at": 0.9, "x": 9, "y": 8, "move_ms": 170,
        })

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

    def test_template_uses_the_compiled_duration_and_clicks(self):
        compiled = MODULE.compile_timeline(PLAN)
        rendered = MODULE.render_template("__TIMELINE_DURATION__\n__TIMELINE_CLICKS__", compiled)
        duration, clicks = rendered.splitlines()
        self.assertEqual(float(duration), compiled["duration"])
        self.assertEqual(json.loads(clicks), compiled["clicks"])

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
        expected_frames = (1, 1, 2, 3, 3, 3, 7, 8, 9, 10)
        self.assertEqual(edited_pixels, b"".join(
            source_pixels[frame * frame_bytes:(frame + 1) * frame_bytes]
            for frame in expected_frames
        ))
