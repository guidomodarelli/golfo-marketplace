"""Tests of the generated HyperFrames cursor project.

The render test runs only when `HYPERFRAMES_TEST_PROJECT` names a folder prepared with
`scripts/ensure_tools.py --project <folder> --install` (CI does it); it renders the real
composition and checks the arrow tip on every click frame.
"""

import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from compile_timeline import compile_timeline  # noqa: E402
from constants import HYPERFRAMES_PRIVATE_ENVIRONMENT  # noqa: E402
import hyperframes_project  # noqa: E402
import finish_demo  # noqa: E402
import verify_demo  # noqa: E402

WIDTH, HEIGHT = 200, 400
PLAN = {
    "fps": 30,
    "source_frames": 60,
    "segments": [{"start": 0, "end": 30, "hold_after": 6}, {"start": 36, "end": 60}],
    "clicks": [
        {"frame": 28, "x": 60, "y": 90},
        {"frame": 50, "approach_frame": 40, "x": 150, "y": 330, "move_ms": 330},
    ],
    "cursor": {"seed": 5},
}
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def make_gray_video(path, frames):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=0x808080:s={WIDTH}x{HEIGHT}:r=30", "-frames:v", str(frames),
                    "-pix_fmt", "yuv420p", str(path)], check=True)


def rgb_frames(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    size = WIDTH * HEIGHT * 3
    return [raw[offset:offset + size] for offset in range(0, len(raw), size)]


def dark_pixels_box(frame):
    """Bounding box of the dark arrow body on the gray background."""
    xs, ys = [], []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            index = (y * WIDTH + x) * 3
            if sum(frame[index:index + 3]) < 150:
                xs.append(x)
                ys.append(y)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class WriteProjectTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.video = self.root / "base.mp4"
        self.timeline = compile_timeline(PLAN)
        make_gray_video(self.video, self.timeline["frames"])

    def tearDown(self):
        self.directory.cleanup()

    def test_missing_gsap_points_to_the_installer(self):
        with self.assertRaisesRegex(ValueError, r"ensure_tools.py --project .* --install"):
            hyperframes_project.write_project(self.timeline, self.video, self.root / "project")

    def test_project_mounts_the_cursor_component_unchanged(self):
        project = self.root / "project"
        gsap = project / "node_modules" / "gsap" / "dist" / "gsap.min.js"
        gsap.parent.mkdir(parents=True)
        gsap.write_text("/* gsap */")
        index = hyperframes_project.write_project(self.timeline, self.video, project, seed=5)
        page = index.read_text(encoding="utf-8")
        duration = f'data-duration="{self.timeline["duration"]:.6f}"'
        self.assertEqual(page.count(duration), 3)
        self.assertIn(f'data-width="{WIDTH}" data-height="{HEIGHT}"', page)
        self.assertIn('window.__timelines["main"] = gsap.timeline({ paused: true });', page)
        self.assertIn('<video id="base-video" class="clip" src="assets/base.mp4" muted', page)
        self.assertIn('data-composition-src="compositions/demo-cursor.html"', page)
        component = SCRIPTS.parent / "assets" / "hyperframes" / "demo-cursor.html"
        self.assertEqual((project / "compositions" / "demo-cursor.html").read_bytes(),
                         component.read_bytes())
        self.assertEqual((project / "assets" / "vendor" / "gsap.min.js").read_text(), "/* gsap */")
        self.assertTrue((project / "assets" / "base.mp4").is_file())
        attribute = page.split('data-variable-values="')[1].split('"')[0]
        variables = json.loads(html.unescape(attribute))
        track = json.loads(variables["track"])
        self.assertEqual(track["presses"], [])
        with_feedback = compile_timeline({**PLAN, "cursor": {"seed": 5, "click_feedback": True}})
        feedback_index = hyperframes_project.write_project(with_feedback, self.video, project, seed=5)
        feedback_page = feedback_index.read_text(encoding="utf-8")
        feedback_attribute = feedback_page.split('data-variable-values="')[1].split('"')[0]
        feedback_track = json.loads(json.loads(html.unescape(feedback_attribute))["track"])
        self.assertEqual(feedback_track["presses"], [round(click["at"], 6) for click in self.timeline["clicks"]])
        self.assertEqual(feedback_track["positions"], track["positions"])
        positions = {frame: [x, y] for frame, x, y in track["positions"]}
        for click in self.timeline["clicks"]:
            last_change = max(frame for frame in positions if frame <= click["frame"])
            self.assertEqual(positions[last_change], [click["x"], click["y"]])
        rewritten = hyperframes_project.write_project(self.timeline, self.video, project, seed=5)
        self.assertEqual(rewritten.read_text(encoding="utf-8"), page)


@unittest.skipUnless(HAS_FFMPEG and os.environ.get("HYPERFRAMES_TEST_PROJECT"),
                     "set HYPERFRAMES_TEST_PROJECT to a folder prepared by ensure_tools.py --install")
class RenderTests(unittest.TestCase):
    def test_rendered_arrow_tip_sits_on_every_click(self):
        installed = Path(os.environ["HYPERFRAMES_TEST_PROJECT"]).resolve()
        timeline = compile_timeline(PLAN)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            project.mkdir()
            (project / "node_modules").symlink_to(installed / "node_modules")
            video = root / "demo-RECORTE.mp4"
            make_gray_video(video, timeline["frames"])
            hyperframes_project.write_project(timeline, video, project, seed=5)
            output = root / "demo-CURSOR.mp4"
            subprocess.run(["npx", "--no-install", "hyperframes", "render", "--quality", "standard",
                            "-o", str(output)], cwd=project, check=True, capture_output=True,
                           env={**os.environ, **HYPERFRAMES_PRIVATE_ENVIRONMENT})
            delivery = root / "demo-FINAL.mp4"
            finish_demo.finish(output, delivery, "none", minimum_ssim=0)
            checks = verify_demo.verify(delivery, "none", source=output, expect_title=False)
            self.assertTrue(all(item["ok"] for item in checks), checks)
            frames = rgb_frames(output)
            self.assertEqual(len(frames), timeline["frames"])
            for click in timeline["clicks"]:
                box = dark_pixels_box(frames[click["frame"]])
                self.assertIsNotNone(box, f"no arrow on frame {click['frame']}")
                self.assertLessEqual(abs(box[0] - click["x"]), 3, box)
                self.assertLessEqual(abs(box[1] - click["y"]), 3, box)
            self.assertIsNotNone(dark_pixels_box(frames[0]), "the arrow is visible from frame 0")


if __name__ == "__main__":
    unittest.main()
