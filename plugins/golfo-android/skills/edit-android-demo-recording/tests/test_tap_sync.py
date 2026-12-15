import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compile_timeline import compile_timeline
import verify_demo
import finish_demo


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class TapSyncTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.original = Path(workspace.name) / "demo.mp4"
        self.plan = dict(fps=30, source_frames=60, segments=[dict(start=10, end=47)],
                         clicks=[dict(frame=46, x=160, y=120)])
        self.render(self.original, "drawbox=80:60:160:120:white:t=fill:enable='gte(n,30)',"
                    "drawbox=0:0:320:240:blue:t=fill:enable='gte(n,46)'")

    def render(self, path, filters):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "color=black:s=320x240:r=30:d=2", "-vf", filters, str(path)], check=True)

    def test_pressed_before_navigation(self):
        result = compile_timeline(self.plan, self.original)
        self.assertEqual(result["clicks"][0]["frame"], 20)
        self.assertEqual(self.plan["clicks"][0]["frame"], 46)

    def test_static_control(self):
        self.render(self.original, "null")
        with self.assertRaisesRegex(ValueError, r"clicks\[0\]"):
            compile_timeline(self.plan, self.original)

    def test_extend_cut_after_later_press(self):
        self.plan["clicks"][0]["frame"] = 26
        self.plan["segments"][0]["end"] = 27
        result = compile_timeline(self.plan, self.original)
        self.assertEqual(result["frames"], 24)

    def test_rendered_cursor_must_arrive_on_press(self):
        timeline = self.original.with_suffix(".json")
        timeline.write_text(json.dumps(self.plan), encoding="utf-8")
        cursor = self.original.with_name("demo-CURSOR.mp4")
        self.render(verify_demo.cut_path(cursor), "null")
        for arrival, expected in [(21, False), (20, True)]:
            with self.subTest(arrival=arrival):
                self.render(cursor, f"drawbox=10:10:20:20:white:t=fill,drawbox=160:120:20:20:white:t=fill:enable='gte(n,{arrival})'")
                checks = verify_demo.tap_checks(cursor, timeline, self.original)
                self.assertEqual(checks[0]["ok"], expected)
                if not expected:
                    final = self.original.with_name("demo-final.mp4")
                    finish_demo.finish(cursor, final, "none")
                    completed = subprocess.run([
                        sys.executable, verify_demo.__file__, str(final), "--ribbon", "none",
                        "--source", str(cursor), "--timeline", str(timeline),
                        "--original", str(self.original), "--no-title", "--no-commit",
                    ], capture_output=True, text=True)
                    self.assertEqual(completed.returncode, 1, completed.stderr)
                    failures = [item["id"] for item in json.loads(completed.stdout)["checks"]
                                if not item["ok"]]
                    self.assertEqual(failures, ["clicks[0]"])

    def test_release_between_presses_is_not_another_tap(self):
        self.plan["clicks"].insert(0, dict(frame=30, x=160, y=120))
        for release, second in [(34, 46), (38, 42)]:
            with self.subTest(release=release):
                self.render(self.original, "drawbox=80:60:160:120:white:t=fill:"
                            f"enable='between(n,30,{release-1})+gte(n,{second})'")
                self.plan["clicks"][1]["frame"] = second
                result = compile_timeline(self.plan, self.original)
                self.assertEqual([click["frame"] for click in result["clicks"]], [20, second-10])

    def test_option_reading_moves_with_press(self):
        self.plan["segments"] = [dict(start=10, end=46, reading="option"),
                                 dict(start=46, end=50)]
        result = compile_timeline(self.plan, self.original)
        self.assertEqual(result["frames"] - result["clicks"][0]["frame"], 20)
