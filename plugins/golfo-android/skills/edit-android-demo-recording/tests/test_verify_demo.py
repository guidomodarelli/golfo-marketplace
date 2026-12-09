import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import demo_ribbon  # noqa: E402
import finish_demo  # noqa: E402
import verify_demo  # noqa: E402

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def make_source(path, width, height, audio=False, pattern="color=c=0x808080:s={size}:r=30"):
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
               pattern.format(size=f"{width}x{height}")]
    if audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-c:a", "aac"]
    command += ["-frames:v", "12", "-shortest", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, check=True)


def failed_ids(checks):
    return {item["id"] for item in checks if not item["ok"]}


class SamplePointTests(unittest.TestCase):
    def test_points_fall_on_the_band_inside_the_frame_for_every_size(self):
        for width, height in ((360, 720), (450, 1000), (1760, 990), (96, 64)):
            points = verify_demo.sample_points(width, height)
            self.assertGreaterEqual(len(points), 8, (width, height))
            for x, y in points:
                self.assertTrue(1 <= x <= width - 2 and 1 <= y <= height - 2)
                # Top-right quarter: the ribbon never reaches further than that.
                self.assertTrue(x > width / 2 and y < height / 2 or width > height)

    def test_blend_range_accepts_a_blend_and_rejects_foreign_colors(self):
        amber = demo_ribbon.RIBBON_STYLES["mock"]["band"]
        over_gray = tuple(demo_ribbon.BAND_OPACITY * channel + (1 - demo_ribbon.BAND_OPACITY) * 128
                          for channel in amber)
        self.assertTrue(verify_demo.in_blend_range(over_gray, amber))
        self.assertFalse(verify_demo.in_blend_range((128, 128, 128), amber))
        self.assertFalse(verify_demo.in_blend_range((255, 255, 255), amber))


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class VerifyDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        cls.font = demo_ribbon.find_bold_font()
        cls.source = cls.root / "source.mp4"
        make_source(cls.source, 360, 720)
        cls.delivery = {}
        for ribbon in ("mock", "e2e", "none"):
            cls.delivery[ribbon] = cls.root / f"{ribbon}.mp4"
            finish_demo.finish(cls.source, cls.delivery[ribbon], ribbon, font_file=cls.font)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_a_delivery_finished_by_finish_demo_passes_for_each_ribbon(self):
        for ribbon in ("mock", "e2e", "none"):
            checks = verify_demo.verify(self.delivery[ribbon], ribbon)
            self.assertEqual(failed_ids(checks), set(), (ribbon, checks))

    def test_a_translucent_ribbon_passes_over_a_busy_screen(self):
        busy_source, busy = self.root / "busy-source.mp4", self.root / "busy.mp4"
        make_source(busy_source, 1080, 2400, pattern="testsrc2=s={size}:r=30")
        finish_demo.finish(busy_source, busy, "mock", font_file=self.font, minimum_ssim=0)
        self.assertEqual(failed_ids(verify_demo.verify(busy, "mock")), set())

    def test_an_opaque_ribbon_fails_the_translucency_check(self):
        opaque = self.root / "opaque.mp4"
        translucent_opacity = demo_ribbon.BAND_OPACITY
        demo_ribbon.BAND_OPACITY = 1.0
        try:
            for ribbon in ("mock", "e2e"):
                finish_demo.finish(self.source, opaque, ribbon, font_file=self.font)
                checks = verify_demo.verify(opaque, ribbon)
                self.assertEqual(failed_ids(checks), {"ribbon_translucent"}, (ribbon, checks))
        finally:
            demo_ribbon.BAND_OPACITY = translucent_opacity

    def test_a_ribbon_drawn_by_hand_has_no_mark_and_is_not_translucent(self):
        by_hand = self.root / "by-hand.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.source), "-vf",
                        "drawbox=x=290:y=0:w=70:h=60:color=0xF59E0B:t=fill",
                        "-pix_fmt", "yuv420p", str(by_hand)], check=True)
        checks = verify_demo.verify(by_hand, "mock")
        self.assertEqual(failed_ids(checks), {"provenance", "ribbon_translucent"})

    def test_a_video_whose_mark_was_stripped_fails_the_provenance_check(self):
        stripped = self.root / "stripped.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.delivery["mock"]), "-c", "copy",
                        "-map_metadata", "-1", str(stripped)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify(stripped, "mock")), {"provenance"})

    def test_a_ribbon_older_than_the_current_version_fails(self):
        old = self.root / "old.mp4"
        mark = f"golfo-demo skill=1.0.0 ribbon=mock ribbon_version={demo_ribbon.RIBBON_VERSION - 1}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.delivery["mock"]), "-c", "copy",
                        "-metadata", f"comment={mark}", str(old)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify(old, "mock")), {"ribbon_version"})

    def test_the_wrong_ribbon_fails_in_both_directions(self):
        self.assertEqual(failed_ids(verify_demo.verify(self.delivery["mock"], "e2e")),
                         {"ribbon_mark", "ribbon_corner"})
        self.assertEqual(failed_ids(verify_demo.verify(self.delivery["e2e"], "mock")),
                         {"ribbon_mark", "ribbon_corner"})
        self.assertEqual(failed_ids(verify_demo.verify(self.delivery["none"], "mock")),
                         {"ribbon_mark", "ribbon_corner"})

    def test_none_fails_when_the_delivery_has_a_ribbon(self):
        self.assertEqual(failed_ids(verify_demo.verify(self.delivery["mock"], "none")),
                         {"ribbon_mark", "no_ribbon"})

    def test_audio_fails(self):
        with_audio, delivery = self.root / "audio-source.mp4", self.root / "audio.mp4"
        make_source(with_audio, 360, 720, audio=True)
        finish_demo.finish(with_audio, delivery, "mock", font_file=self.font)
        self.assertEqual(failed_ids(verify_demo.verify(delivery, "mock")), {"no_audio"})

    def test_a_video_over_the_delivery_box_fails_unless_keep_size(self):
        large_source, large = self.root / "large-source.mp4", self.root / "large.mp4"
        make_source(large_source, 1080, 2400)
        finish_demo.finish(large_source, large, "mock", font_file=self.font, box=None,
                           minimum_ssim=0)
        self.assertEqual(failed_ids(verify_demo.verify(large, "mock")), {"size_box"})
        self.assertEqual(failed_ids(verify_demo.verify(large, "mock", keep_size=True)), set())

    def test_a_video_over_the_size_limit_fails(self):
        self.assertEqual(failed_ids(verify_demo.verify(self.delivery["mock"], "mock", max_mb=0.00001)),
                         {"size_mb"})


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class ScreenOfTheRibbonColorTests(unittest.TestCase):
    """Apps whose header is the ribbon's own color: the pixels alone cannot tell them apart."""

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        cls.font = demo_ribbon.find_bold_font()

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def finished(self, name, color, ribbon, opacity=None):
        source, delivery = self.root / f"{name}-source.mp4", self.root / f"{name}.mp4"
        make_source(source, 360, 720, pattern=f"color=c={color}:s={{size}}:r=30")
        original = demo_ribbon.BAND_OPACITY
        if opacity is not None:
            demo_ribbon.BAND_OPACITY = opacity
        try:
            finish_demo.finish(source, delivery, ribbon, font_file=self.font)
        finally:
            demo_ribbon.BAND_OPACITY = original
        return source, delivery

    def test_no_ribbon_over_a_blue_screen_passes_with_and_without_the_source(self):
        source, delivery = self.finished("blue-none", "0x2196F3", "none")
        self.assertEqual(failed_ids(verify_demo.verify(delivery, "none", source=source)), set())
        checks = verify_demo.verify(delivery, "none")
        self.assertEqual(failed_ids(checks), set(), checks)
        self.assertTrue(next(item for item in checks if item["id"] == "no_ribbon")["inconclusive"])

    def test_a_translucent_ribbon_over_a_similar_header_passes_with_the_source(self):
        source, delivery = self.finished("header-e2e", "0x1E50C8", "e2e")
        self.assertEqual(failed_ids(verify_demo.verify(delivery, "e2e", source=source)), set())

    def test_the_same_ribbon_is_inconclusive_without_the_source(self):
        _, delivery = self.finished("header-e2e-alone", "0x1E50C8", "e2e")
        checks = verify_demo.verify(delivery, "e2e")
        self.assertEqual(failed_ids(checks), set(), checks)
        self.assertEqual({item["id"] for item in checks if item.get("inconclusive")},
                         {"ribbon_corner", "ribbon_translucent"})

    def test_the_source_still_catches_an_opaque_ribbon_and_a_ribbon_on_none(self):
        source, opaque = self.finished("gray-opaque", "0x808080", "mock", opacity=1.0)
        self.assertEqual(failed_ids(verify_demo.verify(opaque, "mock", source=source)),
                         {"ribbon_translucent"})
        _, translucent = self.finished("gray-mock", "0x808080", "mock")
        self.assertEqual(failed_ids(verify_demo.verify(translucent, "none", source=source)),
                         {"ribbon_mark", "no_ribbon"})

    def test_a_ribbon_drawn_by_hand_over_a_distinct_screen_fails_with_the_source(self):
        source, _ = self.finished("by-hand-base", "0x808080", "none")
        by_hand = self.root / "by-hand.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf",
                        "drawbox=x=290:y=0:w=70:h=60:color=0x1D4ED8:t=fill",
                        "-pix_fmt", "yuv420p", str(by_hand)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify(by_hand, "e2e", source=source)),
                         {"provenance", "ribbon_translucent"})

    def test_the_source_option_reaches_the_command_line(self):
        source, delivery = self.finished("cli", "0x2196F3", "none")
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "verify_demo.py"), str(delivery), "--ribbon", "none",
             "--source", str(source)], capture_output=True, text=True,
            env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(json.loads(completed.stdout)["ok"])


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class CommandLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        source = cls.root / "source.mp4"
        make_source(source, 360, 720)
        cls.valid = cls.root / "valid.mp4"
        finish_demo.finish(source, cls.valid, "mock", font_file=demo_ribbon.find_bold_font())

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_script(self, *arguments):
        environment = {**os.environ, "NO_COLOR": "1"}
        return subprocess.run([sys.executable, str(SCRIPTS / "verify_demo.py"), *map(str, arguments)],
                              capture_output=True, text=True, env=environment)

    def test_valid_delivery_exits_zero_with_json_on_stdout_and_plain_progress_on_stderr(self):
        completed = self.run_script(self.valid, "--ribbon", "mock")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["ok"])
        self.assertIn("ribbon_translucent", {item["id"] for item in report["checks"]})
        self.assertNotIn("\033[", completed.stderr)
        self.assertIn("[2/2]", completed.stderr)

    def test_invalid_delivery_exits_one_with_an_actionable_message(self):
        completed = self.run_script(self.valid, "--ribbon", "e2e")
        self.assertEqual(completed.returncode, 1)
        self.assertFalse(json.loads(completed.stdout)["ok"])
        self.assertIn("finish_demo.py", completed.stderr)

    def test_unreadable_video_exits_one(self):
        garbage = self.root / "garbage.mp4"
        garbage.write_bytes(b"not a video")
        completed = self.run_script(garbage, "--ribbon", "none")
        self.assertEqual(completed.returncode, 1)
        self.assertFalse(json.loads(completed.stdout)["ok"])

    def test_invalid_arguments_exit_64(self):
        self.assertEqual(self.run_script(self.valid).returncode, 64)
        self.assertEqual(self.run_script(self.valid, "--ribbon", "red").returncode, 64)
        self.assertEqual(self.run_script(self.root / "missing.mp4", "--ribbon", "mock").returncode, 64)
        self.assertEqual(self.run_script(self.valid, "--ribbon", "mock", "--max-mb", "0").returncode, 64)


if __name__ == "__main__":
    unittest.main()
