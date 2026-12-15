import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from constants import STAGES, WORKSPACE_DIR_ENVIRONMENT  # noqa: E402
import demo_workspace  # noqa: E402


class DocumentsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.home = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_linux_follows_xdg_user_dirs(self):
        config = self.home / ".config"
        config.mkdir()
        (config / "user-dirs.dirs").write_text('XDG_DOCUMENTS_DIR="$HOME/Documentos"\n')
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config)}):
            self.assertEqual(demo_workspace.documents_dir("linux", self.home), self.home / "Documentos")

    def test_linux_without_user_dirs_and_macos_use_home_documents(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home / "missing")}):
            self.assertEqual(demo_workspace.documents_dir("linux", self.home), self.home / "Documents")
        self.assertEqual(demo_workspace.documents_dir("darwin", self.home), self.home / "Documents")

    def test_windows_falls_back_when_the_known_folder_is_unavailable(self):
        with mock.patch.object(demo_workspace, "windows_documents", side_effect=OSError("no shell32")):
            self.assertEqual(demo_workspace.documents_dir("win32", self.home), self.home / "Documents")


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.parent = self.root / "Demos Android"
        self.video = self.root / "checkout: pago?.MP4"
        self.video.write_bytes(b"first recording")

    def tearDown(self):
        self.directory.cleanup()

    def test_reopening_original_keeps_all_paths_even_after_collision(self):
        first = demo_workspace.create_workspace(self.video, self.parent)
        self.video.write_bytes(b"second recording")
        second = demo_workspace.create_workspace(self.video, self.parent)
        for workspace in (first, second):
            original = workspace["stages"]["ORIGINAL"]
            self.assertEqual(demo_workspace.create_workspace(original, self.parent), workspace)
        self.assertEqual(len(list(self.parent.iterdir())), 2)

    def test_project_reserves_the_shared_finals_directory(self):
        video = self.root / "00-FINALS.mp4"
        video.write_bytes(b"recording")
        with self.assertRaisesRegex(ValueError, "Reserved case name"):
            demo_workspace.create_workspace(video, self.parent, project="APP 384")

    def test_project_layout_and_reopening(self):
        workspace = demo_workspace.create_workspace(self.video, self.parent, project="APP 384")
        folder = self.parent / "APP-384" / "checkout-pago"
        self.assertEqual(Path(workspace["folder"]), folder)
        self.assertEqual(Path(workspace["finals"]), folder.parent / "00-FINALS")
        self.assertTrue(Path(workspace["finals"]).is_dir())
        for stage, path in workspace["stages"].items():
            self.assertEqual(Path(path).parent, folder if stage == "FINAL" else folder / "stages")
        for key in ("timeline", "compiled"):
            self.assertEqual(Path(workspace[key]).parent, folder / "stages")
        for key in ("hyperframes_project", "title_project"):
            self.assertEqual(Path(workspace[key]).parent, folder / "projects")
        self.assertTrue((folder / "projects").is_dir())
        original = workspace["stages"]["ORIGINAL"]
        self.assertEqual(demo_workspace.create_workspace(original, self.parent, project="APP 384"),
                         workspace)

    def test_migration_preflights_conflicts_and_is_repeatable(self):
        legacy = demo_workspace.create_workspace(self.video, self.parent)
        folder = Path(legacy["folder"])
        original = Path(legacy["stages"]["ORIGINAL"])
        Path(legacy["timeline"]).write_text("legacy")
        Path(legacy["title_project"]).mkdir()
        (folder / "stages").mkdir()
        conflict = folder / "stages" / "timeline.json"
        conflict.write_text("existing")
        with self.assertRaisesRegex(ValueError, "already exists"):
            demo_workspace.create_workspace(original, self.parent, migrate=True)
        self.assertTrue(original.exists())
        self.assertEqual(conflict.read_text(), "existing")
        conflict.unlink()
        migrated = demo_workspace.create_workspace(original, self.parent, migrate=True)
        self.assertFalse(original.exists())
        self.assertEqual(Path(migrated["timeline"]).read_text(), "legacy")
        self.assertTrue(Path(migrated["title_project"]).is_dir())
        self.assertEqual(demo_workspace.create_workspace(self.video, self.parent), migrated)

    def test_external_original_is_still_imported(self):
        external = self.root / "take-ORIGINAL.mp4"
        external.write_bytes(b"external")
        workspace = demo_workspace.create_workspace(external, self.parent)
        self.assertEqual(Path(workspace["folder"]).parent, self.parent)

    def test_creates_the_folder_copies_the_original_and_names_every_stage(self):
        workspace = demo_workspace.create_workspace(self.video, self.parent)
        folder = self.parent / "checkout- pago"
        self.assertEqual(Path(workspace["folder"]), folder)
        self.assertEqual(list(workspace["stages"]), list(STAGES))
        for stage, path in workspace["stages"].items():
            self.assertEqual(Path(path), folder / f"checkout- pago-{stage}.mp4")
        self.assertEqual(Path(workspace["stages"]["ORIGINAL"]).read_bytes(), b"first recording")
        self.assertEqual(Path(workspace["timeline"]).parent, folder)

    def test_reuses_the_folder_of_the_same_video_and_never_overwrites_another(self):
        first = demo_workspace.create_workspace(self.video, self.parent)
        self.assertEqual(demo_workspace.create_workspace(self.video, self.parent), first)
        self.video.write_bytes(b"another recording with the same name")
        second = demo_workspace.create_workspace(self.video, self.parent)
        self.assertEqual(Path(second["folder"]).name, "checkout- pago-2")
        self.assertTrue(second["stages"]["ORIGINAL"].endswith("checkout- pago-2-ORIGINAL.mp4"))
        self.assertEqual(Path(first["stages"]["ORIGINAL"]).read_bytes(), b"first recording")

    def test_cli_honors_the_parent_override_and_reports_a_missing_video(self):
        environment = {**os.environ, WORKSPACE_DIR_ENVIRONMENT: str(self.parent)}
        completed = subprocess.run([sys.executable, str(SCRIPTS / "demo_workspace.py"), str(self.video)],
                                   capture_output=True, text=True, env=environment)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn(str(self.parent), completed.stdout)
        missing = subprocess.run([sys.executable, str(SCRIPTS / "demo_workspace.py"),
                                  str(self.root / "missing.mp4")],
                                 capture_output=True, text=True, env=environment)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("does not exist", missing.stderr)


if __name__ == "__main__":
    unittest.main()
