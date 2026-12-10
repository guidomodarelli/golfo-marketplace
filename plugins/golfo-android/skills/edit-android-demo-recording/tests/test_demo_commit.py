from pathlib import Path
import shutil
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "scripts"))
sys.path.insert(0, str(TESTS))

import demo_commit  # noqa: E402
from git_fixture import GitCheckout  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "requires git on PATH")
class ResolveCommitTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.checkout = GitCheckout(Path(self.directory.name) / "app")

    def test_reads_the_short_head_and_the_dirty_state_of_tracked_files(self):
        commit = self.checkout.commit("app/Main.kt", "fun main() {}\n")
        self.assertEqual(demo_commit.resolve_commit(self.checkout.folder),
                         {"commit": commit, "dirty": False})
        (self.checkout.folder / "notes.txt").write_text("untracked\n")
        self.assertFalse(demo_commit.resolve_commit(self.checkout.folder)["dirty"])
        (self.checkout.folder / "app/Main.kt").write_text("fun main() { println() }\n")
        self.assertEqual(demo_commit.resolve_commit(self.checkout.folder),
                         {"commit": commit, "dirty": True})

    def test_a_folder_without_commits_asks_for_the_app_checkout(self):
        with self.assertRaisesRegex(ValueError, "--no-commit"):
            demo_commit.resolve_commit(self.checkout.folder)
        with self.assertRaisesRegex(ValueError, "does not exist"):
            demo_commit.resolve_commit(Path(self.directory.name) / "missing")


class NamingTests(unittest.TestCase):
    def test_labels_and_file_names(self):
        clean, dirty = {"commit": "abc1234", "dirty": False}, {"commit": "abc1234", "dirty": True}
        self.assertEqual(demo_commit.commit_label(clean), "abc1234")
        self.assertEqual(demo_commit.commit_label(dirty), "abc1234*")
        self.assertIsNone(demo_commit.commit_label(None))
        self.assertEqual(demo_commit.stamped_path(Path("/d/login-FINAL.mp4"), clean),
                         Path("/d/login-FINAL-abc1234.mp4"))
        self.assertEqual(demo_commit.stamped_path(Path("/d/login-FINAL.mp4"), dirty),
                         Path("/d/login-FINAL-abc1234-dirty.mp4"))
        self.assertEqual(demo_commit.stamped_path(Path("/d/login-FINAL-abc1234.mp4"), clean),
                         Path("/d/login-FINAL-abc1234.mp4"))
        self.assertEqual(demo_commit.stamped_path(Path("/d/login-FINAL.mp4"), None),
                         Path("/d/login-FINAL.mp4"))


if __name__ == "__main__":
    unittest.main()
