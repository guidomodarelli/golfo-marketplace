"""Exercise the installer without mutating the host package manager or registry."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from install_maestro import unpack_release


class InstallTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.destination = self.root / "Programs with spaces"
        self.archive = self.root / "maestro.zip"

    def release(self, launcher):
        with ZipFile(self.archive, "w") as output:
            output.writestr(launcher, "launcher")
            output.writestr("maestro/lib/cli.jar", "library")
        return hashlib.sha256(self.archive.read_bytes()).hexdigest() + "  maestro.zip"

    def test_windows_release_preserves_launcher_and_libraries(self):
        checksums = self.release("maestro/bin/maestro.bat")
        unpack_release(self.archive, checksums, self.destination)
        self.assertEqual((self.destination / "bin/maestro.bat").read_text(), "launcher")
        self.assertEqual((self.destination / "lib/cli.jar").read_text(), "library")

    def test_windows_rejects_tampering_and_missing_launcher_before_publication(self):
        checksums = self.release("maestro/bin/maestro")
        for value, reason in (("invalid", "SHA-256"), (checksums, "no contiene")):
            with self.assertRaisesRegex(ValueError, reason):
                unpack_release(self.archive, value, self.destination)
            self.assertFalse(self.destination.exists())

    def test_brew_jdk_resolution_in_both_prefix_layouts(self):
        for platform, relative in (("darwin", "libexec/openjdk.jdk/Contents/Home"), ("linux", "")):
            prefix = self.root / platform
            java = prefix / "opt/openjdk" / relative
            (java / "bin").mkdir(parents=True)
            (java / "bin/java").touch()
            environment = dict(os.environ)
            environment.pop("JAVA_HOME", None)
            command = ("import os, sys; from pathlib import Path; "
                       "from maestro_runtime import brew_launcher; "
                       "print(brew_launcher(Path(sys.argv[1]), sys.argv[2])); "
                       "print(os.environ['JAVA_HOME'])")
            output = subprocess.check_output([sys.executable, "-c", command, str(prefix), platform],
                                             cwd=SCRIPTS, env=environment, text=True)
            self.assertEqual(output.splitlines(), [str(prefix / "bin/maestro"), str(java)])

    @unittest.skipIf(os.name == "nt", "Homebrew executable boundary requires POSIX")
    def test_official_homebrew_commands_and_version_check(self):
        binaries = self.root / "bin"
        binaries.mkdir()
        for name, body in (
            ("brew", 'echo "$@" >> calls\nif [ "$1" = "--prefix" ]; then pwd; fi'),
            ("maestro", 'echo "$@" >> calls\nexit "$VERIFY_STATUS"'),
        ):
            executable = binaries / name
            executable.write_text("#!/bin/sh\n" + body + "\n")
            executable.chmod(0o755)
        for status in ("0", "1"):
            result = subprocess.run([sys.executable, str(SCRIPTS / "install_maestro.py")],
                                    cwd=self.root, capture_output=True, text=True,
                                    env={**os.environ, "PATH": str(binaries), "VERIFY_STATUS": status})
            self.assertEqual(result.returncode, int(status), result.stderr)
            calls = self.root / "calls"
            self.assertEqual(calls.read_text().splitlines(), [
                "tap mobile-dev-inc/tap", "trust --formula mobile-dev-inc/tap/maestro",
                "install mobile-dev-inc/tap/maestro", "--prefix", "--version"])
            calls.unlink()
            self.assertNotIn("\033", result.stderr)
