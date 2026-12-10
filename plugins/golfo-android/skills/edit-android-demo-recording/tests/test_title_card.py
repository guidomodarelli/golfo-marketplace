import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

from constants import (  # noqa: E402
    GSAP_PACKAGE_FILE,
    PROJECT_TITLE_PATH,
    TITLE_COMPONENT_PATH,
    TITLE_MAX_CHARACTERS,
    TITLE_MAX_SECONDS,
    TITLE_MIN_SECONDS,
)
import title_card  # noqa: E402

COMMIT = {"commit": "abc1234", "dirty": True}


def mounted_variables(page):
    attribute = page.split('data-variable-values="')[1].split('"')[0]
    return json.loads(html.unescape(attribute))


class DurationTests(unittest.TestCase):
    def test_reading_time_grows_with_the_words_within_bounds(self):
        self.assertEqual(title_card.title_duration("Login"), TITLE_MIN_SECONDS)
        medium = title_card.title_duration("Marcar un número desde el teclado del teléfono")
        self.assertGreater(medium, TITLE_MIN_SECONDS)
        self.assertLess(medium, TITLE_MAX_SECONDS)
        self.assertEqual(title_card.title_duration("palabra " * 60), TITLE_MAX_SECONDS)
        self.assertEqual(title_card.frame_aligned(3.21, 30), round(96 / 30, 6))

    def test_texts_are_one_line_and_bounded(self):
        self.assertEqual(title_card.clean_text("  Pagar\n con   tarjeta ", 90, "title"),
                         "Pagar con tarjeta")
        with self.assertRaisesRegex(ValueError, "shorten"):
            title_card.clean_text("x" * (TITLE_MAX_CHARACTERS + 1), TITLE_MAX_CHARACTERS, "title")


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.project = Path(self.directory.name) / "project"

    def test_missing_gsap_points_to_the_installer(self):
        with self.assertRaisesRegex(ValueError, "ensure_tools.py --project"):
            title_card.write_project(self.project, {}, 1080, 2400, 3)

    def test_project_mounts_the_component_unchanged_with_its_variables(self):
        gsap = self.project / GSAP_PACKAGE_FILE
        gsap.parent.mkdir(parents=True)
        gsap.write_text("/* gsap */")
        variables = title_card.card_variables("Probar <el> \"login\"", "Caso 1", "mock", COMMIT,
                                              1080, 2400, 3.2, "2026-12-10")
        index = title_card.write_project(self.project, variables, 1080, 2400, 3.2)
        self.assertEqual((self.project / PROJECT_TITLE_PATH).read_bytes(),
                         (SKILL / TITLE_COMPONENT_PATH).read_bytes())
        page = index.read_text(encoding="utf-8")
        self.assertIn('data-duration="3.200000"', page)
        self.assertIn('data-composition-src="compositions/demo-title.html"', page)
        self.assertEqual(mounted_variables(page), {
            "title": "Probar <el> \"login\"", "subtitle": "Caso 1", "ribbon": "mock",
            "commit": "abc1234", "dirty": True, "date": "2026-12-10", "width": 1080,
            "height": 2400, "duration": 3.2})
        without = title_card.card_variables("Login", "", "none", None, 1080, 2400, 3, "2026-12-10")
        self.assertEqual((without["commit"], without["dirty"]), ("", False))

    def test_component_declares_every_variable_the_script_mounts(self):
        component = (SKILL / TITLE_COMPONENT_PATH).read_text(encoding="utf-8")
        declared = component.split("data-composition-variables='")[1].split("'")[0]
        ids = {variable["id"] for variable in json.loads(declared)}
        mounted = title_card.card_variables("t", "", "none", COMMIT, 10, 10, 3, "d")
        self.assertEqual(ids, set(mounted))


@unittest.skipUnless(shutil.which("ffprobe") and os.environ.get("HYPERFRAMES_TEST_PROJECT"),
                     "set HYPERFRAMES_TEST_PROJECT to a folder prepared by ensure_tools.py --install")
class RenderTests(unittest.TestCase):
    def test_renders_the_card_at_the_demo_size_and_frame_rate(self):
        installed = Path(os.environ["HYPERFRAMES_TEST_PROJECT"]).resolve()
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "project"
            project.mkdir()
            (project / "node_modules").symlink_to(installed / "node_modules")
            output = Path(directory) / "card.mp4"
            duration = title_card.make_title_card(output, project, "Probar el login", 360, 640, 30,
                                                  ribbon="e2e", commit_info=COMMIT)
            stream = subprocess.check_output(
                ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames", "-of",
                 "csv=p=0", str(output)], text=True).strip()
            self.assertEqual(stream, f"360,640,30/1,{round(duration * 30)}")
            middle = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-ss", f"{duration / 2:.2f}", "-i", str(output),
                 "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
            # The card writes light text on a dark background.
            self.assertGreater(max(middle), 200)
            self.assertLess(sorted(middle)[len(middle) // 2], 60)


if __name__ == "__main__":
    unittest.main()
