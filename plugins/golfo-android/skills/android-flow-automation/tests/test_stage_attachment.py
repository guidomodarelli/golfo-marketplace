import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_attachment import stage_attachment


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
