import io
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import android_sdk  # noqa: E402
import ensure_tools  # noqa: E402


def platform_tools_zip(extra_member=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        adb = zipfile.ZipInfo("platform-tools/adb")
        adb.external_attr = (stat.S_IFREG | 0o755) << 16
        archive.writestr(adb, "#!/bin/sh\necho 'Android Debug Bridge version 1.0.41'\n")
        archive.writestr("platform-tools/NOTICE.txt", "license")
        if extra_member:
            archive.writestr(extra_member, "outside")
    return buffer.getvalue()


class FindAdbTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.home = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_prefers_the_variable_then_the_path_then_the_sdk_folder(self):
        no_path = lambda name: None  # noqa: E731
        self.assertEqual(android_sdk.find_adb({"ADB": "/opt/adb"}, self.home, no_path), "/opt/adb")
        self.assertEqual(android_sdk.find_adb({}, self.home, lambda name: "/usr/bin/adb"), "/usr/bin/adb")
        self.assertIsNone(android_sdk.find_adb({}, self.home, no_path))
        sdk_adb = self.home / "Android" / "Sdk" / "platform-tools" / "adb"
        sdk_adb.parent.mkdir(parents=True)
        sdk_adb.write_text("")
        if sys.platform != "win32":
            self.assertEqual(android_sdk.find_adb({}, self.home, no_path), str(sdk_adb))

    def test_default_sdk_root_follows_the_variables_and_each_system(self):
        self.assertEqual(android_sdk.default_sdk_root({"ANDROID_HOME": "/sdk"}, self.home), Path("/sdk"))
        self.assertEqual(android_sdk.default_sdk_root({}, self.home, "linux"), self.home / "Android" / "Sdk")
        self.assertEqual(android_sdk.default_sdk_root({}, self.home, "darwin"),
                         self.home / "Library" / "Android" / "sdk")
        self.assertEqual(android_sdk.default_sdk_root({"LOCALAPPDATA": "C:/Local"}, self.home, "win32"),
                         Path("C:/Local") / "Android" / "Sdk")

    def test_download_url_is_the_official_platform_tools_of_each_system(self):
        self.assertEqual(android_sdk.platform_tools_url("linux"),
                         "https://dl.google.com/android/repository/platform-tools-latest-linux.zip")
        self.assertTrue(android_sdk.platform_tools_url("darwin").endswith("-darwin.zip"))
        self.assertTrue(android_sdk.platform_tools_url("win32").endswith("-windows.zip"))


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.sdk = Path(self.directory.name) / "Sdk"

    def tearDown(self):
        self.directory.cleanup()

    @unittest.skipIf(sys.platform == "win32", "the packaged adb is a POSIX script")
    def test_installs_an_executable_adb_that_runs(self):
        requested = []
        folder = android_sdk.install_platform_tools(
            self.sdk, download=lambda url: requested.append(url) or platform_tools_zip())
        self.assertEqual(requested, [android_sdk.platform_tools_url()])
        version = subprocess.run([str(folder / "adb"), "version"], capture_output=True, text=True)
        self.assertIn("Android Debug Bridge", version.stdout)

    def test_rejects_an_archive_that_writes_outside_the_sdk(self):
        with self.assertRaises(ValueError):
            android_sdk.extract_platform_tools(platform_tools_zip("../outside.txt"), self.sdk)
        self.assertFalse((self.sdk.parent / "outside.txt").exists())


class EnsureToolsAdbTests(unittest.TestCase):
    def test_record_adds_adb_with_the_sdk_installer_command(self):
        environment = {key: value for key, value in os.environ.items() if key != "ADB"}
        with unittest.mock.patch.dict(os.environ, environment, clear=True), \
                tempfile.TemporaryDirectory() as home, \
                unittest.mock.patch.object(Path, "home", return_value=Path(home)):
            os.environ.pop("ANDROID_HOME", None)
            os.environ.pop("ANDROID_SDK_ROOT", None)
            which = lambda name: "/usr/bin/ffmpeg" if name in ("ffmpeg", "ffprobe") else None  # noqa: E731
            requirements = ensure_tools.collect_requirements(None, which, None, False, "Linux", record=True)
            adb = requirements[0]
            self.assertEqual(adb["id"], "adb")
            self.assertFalse(adb["ok"])
            # Without a package manager it falls back to the official SDK download.
            self.assertEqual(adb["command"][1:3], [str(SCRIPTS / "android_sdk.py"), "install"])
            with_brew = lambda name: "/opt/homebrew/bin/brew" if name == "brew" else which(name)  # noqa: E731
            mac = ensure_tools.collect_requirements(None, with_brew, None, False, "Darwin", record=True)[0]
            self.assertEqual(mac["command"], ["brew", "install", "--cask", "android-platform-tools"])
            with_pacman = lambda name: "/usr/bin/pacman" if name == "pacman" else which(name)  # noqa: E731
            arch = ensure_tools.collect_requirements(None, with_pacman, None, False, "Linux", record=True)[0]
            self.assertEqual(arch["command"], ["sudo", "pacman", "-S", "--needed", "--noconfirm",
                                               "android-tools"])
            with_winget = lambda name: "winget" if name == "winget" else which(name)  # noqa: E731
            windows = ensure_tools.collect_requirements(None, with_winget, None, False, "Windows", record=True)[0]
            self.assertIn("Google.PlatformTools", windows["command"])
            without = ensure_tools.collect_requirements(None, which, None, False, "Linux")
            self.assertNotIn("adb", [requirement["id"] for requirement in without])


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
