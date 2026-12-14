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


def cursor_fixture(directory, name):
    """Render a contrasting pointer over the first frame of the fixture."""
    cut = directory / f"{name}-RECORTE.mp4"
    source = directory / f"{name}-CURSOR.mp4"
    make_source(cut, 360, 720)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(cut), "-vf",
                    "drawbox=x=50:y=90:w=10:h=15:color=white:t=fill", str(source)], check=True)
    return source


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
            checks = verify_demo.verify_media(self.delivery[ribbon], ribbon, expect_title=False)
            self.assertEqual(failed_ids(checks), set(), (ribbon, checks))

    def test_a_translucent_ribbon_passes_over_a_busy_screen(self):
        busy_source, busy = self.root / "busy-source.mp4", self.root / "busy.mp4"
        make_source(busy_source, 1080, 2400, pattern="testsrc2=s={size}:r=30")
        finish_demo.finish(busy_source, busy, "mock", font_file=self.font, minimum_ssim=0)
        self.assertEqual(failed_ids(verify_demo.verify_media(busy, "mock", expect_title=False)), set())

    def test_an_opaque_ribbon_fails_the_translucency_check(self):
        opaque = self.root / "opaque.mp4"
        translucent_opacity = demo_ribbon.BAND_OPACITY
        demo_ribbon.BAND_OPACITY = 1.0
        try:
            for ribbon in ("mock", "e2e"):
                finish_demo.finish(self.source, opaque, ribbon, font_file=self.font)
                checks = verify_demo.verify_media(opaque, ribbon, expect_title=False)
                self.assertEqual(failed_ids(checks), {"ribbon_translucent"}, (ribbon, checks))
        finally:
            demo_ribbon.BAND_OPACITY = translucent_opacity

    def test_a_ribbon_drawn_by_hand_has_no_mark_and_is_not_translucent(self):
        by_hand = self.root / "by-hand.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.source), "-vf",
                        "drawbox=x=290:y=0:w=70:h=60:color=0xF59E0B:t=fill",
                        "-pix_fmt", "yuv420p", str(by_hand)], check=True)
        checks = verify_demo.verify_media(by_hand, "mock", expect_title=False)
        self.assertEqual(failed_ids(checks), {"provenance", "ribbon_translucent"})

    def test_a_video_whose_mark_was_stripped_fails_the_provenance_check(self):
        stripped = self.root / "stripped.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.delivery["mock"]), "-c", "copy",
                        "-map_metadata", "-1", str(stripped)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify_media(stripped, "mock", expect_title=False)), {"provenance"})

    def test_a_ribbon_older_than_the_current_version_fails(self):
        old = self.root / "old.mp4"
        mark = f"golfo-demo skill=1.0.0 ribbon=mock ribbon_version={demo_ribbon.RIBBON_VERSION - 1}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.delivery["mock"]), "-c", "copy",
                        "-metadata", f"comment={mark}", str(old)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify_media(old, "mock", expect_title=False)), {"ribbon_version"})

    def test_the_wrong_ribbon_fails_in_both_directions(self):
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "e2e", expect_title=False)),
                         {"ribbon_mark", "ribbon_corner"})
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["e2e"], "mock", expect_title=False)),
                         {"ribbon_mark", "ribbon_corner"})
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["none"], "mock", expect_title=False)),
                         {"ribbon_mark", "ribbon_corner"})

    def test_none_fails_when_the_delivery_has_a_ribbon(self):
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "none", expect_title=False)),
                         {"ribbon_mark", "no_ribbon"})

    def test_audio_fails(self):
        with_audio, delivery = self.root / "audio-source.mp4", self.root / "audio.mp4"
        make_source(with_audio, 360, 720, audio=True)
        finish_demo.finish(with_audio, delivery, "mock", font_file=self.font)
        self.assertEqual(failed_ids(verify_demo.verify_media(delivery, "mock", expect_title=False)), {"no_audio"})

    def test_a_video_over_the_delivery_box_fails_unless_keep_size(self):
        large_source, large = self.root / "large-source.mp4", self.root / "large.mp4"
        make_source(large_source, 1080, 2400)
        finish_demo.finish(large_source, large, "mock", font_file=self.font, box=None,
                           minimum_ssim=0)
        self.assertEqual(failed_ids(verify_demo.verify_media(large, "mock", expect_title=False)), {"size_box"})
        self.assertEqual(failed_ids(verify_demo.verify_media(large, "mock", keep_size=True, expect_title=False)), set())

    def test_a_video_over_the_size_limit_fails(self):
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "mock", max_mb=0.00001, expect_title=False)),
                         {"size_mb"})


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class CommitAndTitleTests(unittest.TestCase):
    """Deliveries stamped with the app's commit and opened by a title card."""

    COMMIT = {"commit": "abc1234", "dirty": False}

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        cls.font = demo_ribbon.find_bold_font()
        cls.source = cls.root / "source.mp4"
        make_source(cls.source, 1080, 2400, pattern="testsrc2=s={size}:r=30")
        cls.card = cls.root / "card.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=0x0B1120:s=1080x2400:r=30", "-frames:v", "15",
                        "-pix_fmt", "yuv420p", str(cls.card)], check=True)
        cls.delivery = {}
        for ribbon in ("mock", "e2e"):
            output = cls.root / f"{ribbon}-FINAL-abc1234.mp4"
            provenance = finish_demo.provenance_mark(ribbon, demo_ribbon.RIBBON_VERSION, "1.6.0",
                                                     cls.COMMIT, 0.5, "Probar el pago")
            finish_demo.encode_delivery(cls.source, output, ribbon, 450, 1000, 30, cls.font,
                                        (1080, 2400), 10, (24,), 0, "abc1234", provenance,
                                        cls.card)
            cls.delivery[ribbon] = output

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_a_delivery_with_commit_and_title_card_passes_over_a_busy_screen(self):
        for ribbon in ("mock", "e2e"):
            for source in (None, self.source):
                checks = verify_demo.verify_media(self.delivery[ribbon], ribbon, source=source,
                                            commit_info=self.COMMIT)
                self.assertEqual(failed_ids(checks), set(), (ribbon, source, checks))
        ids = {item["id"] for item in verify_demo.verify_media(self.delivery["mock"], "mock",
                                                         source=self.source,
                                                         commit_info=self.COMMIT)}
        self.assertTrue({"commit_mark", "commit_file_name", "title_card", "title_duration"} <= ids)

    def test_another_commit_a_dirty_checkout_or_none_fail_the_commit_mark(self):
        other = {"commit": "def5678", "dirty": False}
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "mock",
                                                       commit_info=other)), {"commit_mark"})
        dirty = {**self.COMMIT, "dirty": True}
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "mock",
                                                       commit_info=dirty)), {"commit_mark"})
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "mock")),
                         {"commit_mark"})

    def test_a_renamed_delivery_fails_the_file_name_check(self):
        renamed = self.root / "renamed.mp4"
        shutil.copyfile(self.delivery["e2e"], renamed)
        self.assertEqual(failed_ids(verify_demo.verify_media(renamed, "e2e", commit_info=self.COMMIT)),
                         {"commit_file_name"})

    def test_title_card_expectations(self):
        self.assertEqual(failed_ids(verify_demo.verify_media(self.delivery["mock"], "mock",
                                                       commit_info=self.COMMIT,
                                                       expect_title=False)), {"title_card"})
        shorter = self.root / "short-source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.source), "-frames:v", "6",
                        "-pix_fmt", "yuv420p", str(shorter)], check=True)
        self.assertIn("title_duration", failed_ids(verify_demo.verify_media(
            self.delivery["mock"], "mock", source=shorter, commit_info=self.COMMIT)))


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
        self.assertEqual(failed_ids(verify_demo.verify_media(delivery, "none", source=source, expect_title=False)), set())
        checks = verify_demo.verify_media(delivery, "none", expect_title=False)
        self.assertEqual(failed_ids(checks), set(), checks)
        self.assertTrue(next(item for item in checks if item["id"] == "no_ribbon")["inconclusive"])

    def test_a_translucent_ribbon_over_a_similar_header_passes_with_the_source(self):
        source, delivery = self.finished("header-e2e", "0x1E50C8", "e2e")
        self.assertEqual(failed_ids(verify_demo.verify_media(delivery, "e2e", source=source, expect_title=False)), set())

    def test_the_same_ribbon_is_inconclusive_without_the_source(self):
        _, delivery = self.finished("header-e2e-alone", "0x1E50C8", "e2e")
        checks = verify_demo.verify_media(delivery, "e2e", expect_title=False)
        self.assertEqual(failed_ids(checks), set(), checks)
        self.assertEqual({item["id"] for item in checks if item.get("inconclusive")},
                         {"ribbon_corner", "ribbon_translucent"})

    def test_the_source_still_catches_an_opaque_ribbon_and_a_ribbon_on_none(self):
        source, opaque = self.finished("gray-opaque", "0x808080", "mock", opacity=1.0)
        self.assertEqual(failed_ids(verify_demo.verify_media(opaque, "mock", source=source, expect_title=False)),
                         {"ribbon_translucent"})
        _, translucent = self.finished("gray-mock", "0x808080", "mock")
        self.assertEqual(failed_ids(verify_demo.verify_media(translucent, "none", source=source, expect_title=False)),
                         {"ribbon_mark", "no_ribbon"})

    def test_a_ribbon_drawn_by_hand_over_a_distinct_screen_fails_with_the_source(self):
        source, _ = self.finished("by-hand-base", "0x808080", "none")
        by_hand = self.root / "by-hand.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf",
                        "drawbox=x=290:y=0:w=70:h=60:color=0x1D4ED8:t=fill",
                        "-pix_fmt", "yuv420p", str(by_hand)], check=True)
        self.assertEqual(failed_ids(verify_demo.verify_media(by_hand, "e2e", source=source, expect_title=False)),
                         {"provenance", "ribbon_translucent"})

    def test_the_source_option_reaches_the_command_line(self):
        source = cursor_fixture(self.root, "cli")
        delivery = self.root / "cli.mp4"
        finish_demo.finish(source, delivery, "none", font_file=self.font)
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "verify_demo.py"), str(delivery), "--ribbon", "none",
             "--source", str(source), "--no-commit", "--no-title"], capture_output=True, text=True,
            env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(json.loads(completed.stdout)["ok"])


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class CommandLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = Path(cls.directory.name)
        cls.source = source = cursor_fixture(cls.root, "valid")
        cls.valid = cls.root / "valid.mp4"
        finish_demo.finish(source, cls.valid, "mock", font_file=demo_ribbon.find_bold_font())

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_script(self, *arguments):
        environment = {**os.environ, "NO_COLOR": "1"}
        return subprocess.run([sys.executable, str(SCRIPTS / "verify_demo.py"), *map(str, arguments),
                               "--no-commit", "--no-title"],
                              capture_output=True, text=True, env=environment)

    def test_valid_delivery_exits_zero_with_json_on_stdout_and_plain_progress_on_stderr(self):
        completed = self.run_script(self.valid, "--ribbon", "mock", "--source", self.source)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertTrue(report["ok"])
        self.assertIn("ribbon_translucent", {item["id"] for item in report["checks"]})
        self.assertNotIn("\033[", completed.stderr)
        self.assertIn("[2/2]", completed.stderr)

    def test_no_cursor_or_unchanged_cut_fails_delivery(self):
        self.assertEqual(self.run_script(self.valid, "--ribbon", "mock").returncode, 1)
        source = self.root / "unchanged-CURSOR.mp4"
        source.write_bytes((self.root / "valid-RECORTE.mp4").read_bytes())
        (self.root / "unchanged-RECORTE.mp4").write_bytes(source.read_bytes())
        video = self.root / "unchanged.mp4"
        finish_demo.finish(source, video, "none")
        self.assertEqual(failed_ids(verify_demo.verify(video, "none", source=source,
                                                       expect_title=False)), {"cursor"})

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
