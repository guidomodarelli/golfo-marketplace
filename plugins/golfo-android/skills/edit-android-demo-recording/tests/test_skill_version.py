from functools import partial
import http.server
from pathlib import Path
import sys
import tempfile
import threading
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_version  # noqa: E402

SKILL_TEXT = '---\nname: x\nmetadata:\n  version: "{version}"\n  author: "A"\n---\n\n# X\n'


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *arguments):
        pass


class PublishedSkill:
    """A real local HTTP server that serves a SKILL.md, as GitHub serves the published one."""

    def __init__(self, text):
        self.directory = tempfile.TemporaryDirectory()
        (Path(self.directory.name) / "SKILL.md").write_text(text, encoding="utf-8")
        self.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=self.directory.name))
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/SKILL.md"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.directory.cleanup()


class VersionTests(unittest.TestCase):
    def test_reads_the_metadata_version_of_the_installed_skill(self):
        self.assertEqual(skill_version.installed_skill_version(),
                         skill_version.frontmatter_version(
                             (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")))
        self.assertRegex(skill_version.installed_skill_version(), r"^\d+\.\d+\.\d+$")

    def test_frontmatter_version_ignores_a_version_outside_the_frontmatter(self):
        self.assertEqual(skill_version.frontmatter_version(SKILL_TEXT.format(version="2.0.1")), "2.0.1")
        self.assertIsNone(skill_version.frontmatter_version("# no frontmatter\n  version: \"9.9.9\"\n"))
        self.assertIsNone(skill_version.frontmatter_version("---\nname: x\n---\n  version: \"9.9.9\"\n"))

    def test_a_skill_without_version_is_reported_with_its_path(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no metadata.version"):
                skill_version.installed_skill_version(directory)
            with self.assertRaisesRegex(ValueError, "Cannot read"):
                skill_version.installed_skill_version(Path(directory) / "missing")

    def test_provenance_mark_round_trips(self):
        mark = skill_version.provenance_mark("mock", 2, "1.5.0")
        self.assertEqual(skill_version.parse_provenance(mark),
                         {"skill": "1.5.0", "ribbon": "mock", "ribbon_version": "2",
                          "commit": "none", "dirty": "false", "title_seconds": "0.000"})
        full = skill_version.provenance_mark("e2e", 3, "1.6.0", {"commit": "abc1234", "dirty": True},
                                             3.2, "Pagar: con tarjeta & 50% off")
        self.assertEqual(skill_version.parse_provenance(full),
                         {"skill": "1.6.0", "ribbon": "e2e", "ribbon_version": "3",
                          "commit": "abc1234", "dirty": "true", "title_seconds": "3.200",
                          "title": "Pagar: con tarjeta & 50% off"})
        self.assertIsNone(skill_version.parse_provenance("Lavf61.1.100"))
        self.assertIsNone(skill_version.parse_provenance(None))


class RemoteVersionTests(unittest.TestCase):
    def test_reads_the_published_version_from_a_server(self):
        published = PublishedSkill(SKILL_TEXT.format(version="3.2.1"))
        self.addCleanup(published.close)
        self.assertEqual(skill_version.fetch_remote_version(published.url), ("3.2.1", None))

    def test_url_can_be_swapped_through_the_environment(self):
        self.assertEqual(skill_version.remote_skill_url({skill_version.SKILL_REMOTE_URL_ENVIRONMENT: "http://x/y"}),
                         "http://x/y")
        self.assertTrue(skill_version.remote_skill_url({}).startswith("https://raw.githubusercontent.com/"))

    def test_no_server_and_a_page_without_version_give_a_reason_instead_of_raising(self):
        published = PublishedSkill("no frontmatter here")
        self.addCleanup(published.close)
        version, reason = skill_version.fetch_remote_version(published.url)
        self.assertIsNone(version)
        self.assertIn("no metadata.version", reason)
        unused = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        url = f"http://127.0.0.1:{unused.server_address[1]}/SKILL.md"
        unused.server_close()
        version, reason = skill_version.fetch_remote_version(url, timeout=1)
        self.assertIsNone(version)
        self.assertTrue(reason)


class AgentDetectionTests(unittest.TestCase):
    def test_detects_the_agent_only_when_the_copy_lives_in_its_plugin_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for agent, update in skill_version.AGENT_UPDATES.items():
                skill = home.joinpath(*update["folder"], "cache", "golfo-android", "1.0.0")
                skill.mkdir(parents=True)
                self.assertEqual(skill_version.detect_agent(skill, home), agent)
            checkout = home / "ghq" / "golfo-marketplace" / "skill"
            checkout.mkdir(parents=True)
            self.assertIsNone(skill_version.detect_agent(checkout, home))

    def test_a_symlinked_development_checkout_is_not_certain(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            checkout = home / "ghq" / "skill"
            checkout.mkdir(parents=True)
            link = home / ".claude" / "plugins" / "linked"
            link.parent.mkdir(parents=True)
            link.symlink_to(checkout)
            self.assertIsNone(skill_version.detect_agent(link, home))


if __name__ == "__main__":
    unittest.main()
