import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(TESTS))

import demo_provenance  # noqa: E402
from git_fixture import GitCheckout  # noqa: E402
from skill_version import provenance_mark  # noqa: E402

HAS_TOOLS = bool(shutil.which("ffmpeg") and shutil.which("ffprobe") and shutil.which("git"))


def tagged_video(path, comment=None):
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=64x64:r=30",
               "-frames:v", "3", "-pix_fmt", "yuv420p"]
    if comment:
        command += ["-metadata", f"comment={comment}"]
    subprocess.run([*command, str(path)], check=True)
    return path


@unittest.skipUnless(HAS_TOOLS, "requires FFmpeg, FFprobe and git on PATH")
class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.checkout = GitCheckout(self.root / "app")
        self.recorded = self.checkout.commit("app/Login.kt", "login v1\n")
        self.video = tagged_video(self.root / "demo.mp4", provenance_mark(
            "e2e", 3, "1.6.0", {"commit": self.recorded, "dirty": False}, 3.2, "Probar el login"))

    def test_reads_what_the_demo_shows_without_a_repository(self):
        ok, report = demo_provenance.provenance_report(self.video)
        self.assertTrue(ok)
        self.assertEqual(report["demo"]["commit"], self.recorded)
        self.assertEqual(report["demo"]["title"], "Probar el login")
        self.assertEqual(report["demo"]["title_seconds"], 3.2)
        self.assertNotIn("repository", report)

    def test_up_to_date_and_stale_against_the_checkout(self):
        ok, report = demo_provenance.provenance_report(self.video, self.checkout.folder)
        self.assertTrue(ok)
        self.assertTrue(report["repository"]["same_commit"])
        self.assertEqual(report["repository"]["changed_files"], [])
        self.checkout.commit("app/Login.kt", "login v2\n")
        self.checkout.commit("docs/README.md", "docs\n")
        _, report = demo_provenance.provenance_report(self.video, self.checkout.folder, max_files=1)
        repository = report["repository"]
        self.assertFalse(repository["same_commit"])
        self.assertTrue(repository["commit_is_ancestor_of_head"])
        self.assertEqual(repository["commits_since"], 2)
        self.assertEqual(repository["changed_files_count"], 2)
        self.assertEqual(len(repository["changed_files"]), 1)
        self.assertTrue(repository["changed_files_truncated"])

    def test_a_video_without_the_mark_or_with_an_unknown_commit_fails(self):
        ok, report = demo_provenance.provenance_report(tagged_video(self.root / "plain.mp4"))
        self.assertFalse(ok)
        self.assertIn("finish_demo.py", report["error"])
        foreign = tagged_video(self.root / "foreign.mp4", provenance_mark(
            "mock", 3, "1.6.0", {"commit": "0000000", "dirty": False}))
        ok, report = demo_provenance.provenance_report(foreign, self.checkout.folder)
        self.assertFalse(ok)
        self.assertIn("git fetch", report["error"])

    def test_command_line_prints_json_and_exits_by_result(self):
        environment = {**os.environ, "NO_COLOR": "1"}
        completed = subprocess.run([sys.executable, str(SCRIPTS / "demo_provenance.py"),
                                    str(self.video), "--repo", str(self.checkout.folder)],
                                   capture_output=True, text=True, env=environment)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(json.loads(completed.stdout)["repository"]["same_commit"])
        plain = subprocess.run([sys.executable, str(SCRIPTS / "demo_provenance.py"),
                                str(tagged_video(self.root / "plain2.mp4"))],
                               capture_output=True, text=True, env=environment)
        self.assertEqual(plain.returncode, 1)
        usage = subprocess.run([sys.executable, str(SCRIPTS / "demo_provenance.py")],
                               capture_output=True, text=True, env=environment)
        self.assertEqual(usage.returncode, 64)


if __name__ == "__main__":
    unittest.main()
