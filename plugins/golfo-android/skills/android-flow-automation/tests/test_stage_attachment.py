import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_attachment import scenario_attachment, stage_attachment


class AttachmentTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / "mi documento.PDF"
        self.source.write_bytes(b"test")
        environment = patch.dict(os.environ, {"ADB": "configured-adb"})
        environment.start()
        self.addCleanup(environment.stop)
        # Solo se simula el transporte ADB externo para CI sin dispositivo.
        transport = patch("stage_attachment.subprocess.run")
        self.transport = transport
        self.adb = transport.start()
        self.addCleanup(transport.stop)
        self.adb.return_value = subprocess.CompletedProcess([], 0, hashlib.sha256(b"test").hexdigest())

    def test_verified_copy(self):
        result = stage_attachment(self.source, "serial")
        self.assertEqual(result["selector"], "adjunto[.]pdf")
        self.assertEqual(self.adb.call_args_list[1].args[0],
                         ["configured-adb", "-s", "serial", "push", str(self.source.resolve()),
                          "/sdcard/Download/maestro-demo/adjunto.pdf"])

    def test_collision_stops_before_push(self):
        self.adb.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaisesRegex(RuntimeError, "mkdir"):
            stage_attachment(self.source, "serial")
        self.adb.assert_called_once()
        self.assertEqual(self.adb.call_args.args[0][3:], ["shell", "mkdir", "/sdcard/Download/maestro-demo"])

    def test_corrupt_copy(self):
        self.adb.return_value = subprocess.CompletedProcess([], 0, "different")
        with self.assertRaisesRegex(RuntimeError, "verificar"):
            stage_attachment(self.source, "serial")

    def test_invalid_input(self):
        self.source.write_bytes(b"")
        with self.assertRaises(ValueError):
            stage_attachment(self.source, "serial")
        self.adb.assert_not_called()

    def test_move_scenario_and_replay_without_original(self):
        directory = self.source.parent / ".maestro" / "alta"
        saved = scenario_attachment(directory, self.source)
        self.assertEqual(saved, directory / "adjunto.pdf")
        self.assertEqual(saved.read_bytes(), self.source.read_bytes())
        self.assertEqual(scenario_attachment(directory, self.source), saved)
        (directory / "flujo.yaml").write_text("appId: example.app\n---\n- launchApp\n")
        self.source.unlink()
        moved = directory.rename(directory.parent / "otro-usuario")
        replay = scenario_attachment(moved)
        self.assertEqual(replay.parent, (moved / "flujo.yaml").parent)
        stage_attachment(replay, "serial")
        self.assertEqual(self.adb.call_args_list[1].args[0][4], str(replay.resolve()))

    def test_git_only_tracks_flow_and_ignore_rule(self):
        self.transport.stop()
        root = self.source.parent
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        directory = root / ".maestro" / "alta"
        scenario_attachment(directory, self.source)
        (directory / "flujo.yaml").touch()
        files = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard",
                                         "--", ".maestro"], cwd=root, text=True).splitlines()
        self.assertEqual(files, [".maestro/alta/.gitignore", ".maestro/alta/flujo.yaml"])

    def test_no_silent_replacement_or_ambiguous_replay(self):
        directory = self.source.parent / "alta"
        with self.assertRaisesRegex(ValueError, "Falta"):
            scenario_attachment(directory)
        saved = scenario_attachment(directory, self.source)
        self.source.write_bytes(b"another")
        with self.assertRaisesRegex(ValueError, "otro adjunto"):
            scenario_attachment(directory, self.source)
        self.assertEqual(saved.read_bytes(), b"test")
        (directory / "adjunto.png").write_bytes(b"photo")
        with self.assertRaisesRegex(ValueError, "un solo"):
            scenario_attachment(directory)
        self.adb.assert_not_called()
