"""Find adb and, when it is missing, install it from the official Android SDK.

adb is looked for in `$ADB`, then on the PATH, then in `platform-tools/` of the Android
SDK (`$ANDROID_HOME`, `$ANDROID_SDK_ROOT` or the folder Android Studio uses on each
system). ensure_tools.py installs adb with the system package manager when there is one
(so it updates with the system); only without one it runs this installer, which downloads
Google's `platform-tools-latest-<system>.zip` into that SDK folder, where record_demo.py
finds it even when the PATH does not have it.

Usage: android_sdk.py install [<sdk folder>]   (ensure_tools.py runs it with --install)
"""

import io
import os
import shutil
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

from constants import ADB_ENVIRONMENT, PLATFORM_TOOLS_URL

SYSTEM_DOWNLOAD_NAMES = {"win32": "windows", "darwin": "darwin"}


def default_sdk_root(environment=None, home=None, platform=sys.platform):
    """The SDK folder to install into: the configured one, else Android Studio's default."""
    environment = os.environ if environment is None else environment
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if environment.get(variable):
            return Path(environment[variable])
    home = Path(home or Path.home())
    if platform == "win32" and environment.get("LOCALAPPDATA"):
        return Path(environment["LOCALAPPDATA"]) / "Android" / "Sdk"
    if platform == "darwin":
        return home / "Library" / "Android" / "sdk"
    return home / "Android" / "Sdk"


def sdk_adb_candidates(environment=None, home=None, platform=sys.platform):
    environment = os.environ if environment is None else environment
    home = Path(home or Path.home())
    roots = [environment.get("ANDROID_HOME"), environment.get("ANDROID_SDK_ROOT"),
             home / "Android" / "Sdk", home / "Library" / "Android" / "sdk"]
    if environment.get("LOCALAPPDATA"):
        roots.append(Path(environment["LOCALAPPDATA"]) / "Android" / "Sdk")
    name = "adb.exe" if platform == "win32" else "adb"
    return [Path(root) / "platform-tools" / name for root in roots if root]


def find_adb(environment=None, home=None, which=shutil.which):
    """The adb to use, or None: `$ADB`, then the PATH, then the Android SDK folders."""
    environment = os.environ if environment is None else environment
    if environment.get(ADB_ENVIRONMENT):
        return environment[ADB_ENVIRONMENT]
    found = which("adb")
    if found:
        return found
    return next((str(candidate) for candidate in sdk_adb_candidates(environment, home)
                 if candidate.is_file()), None)


def platform_tools_url(platform=sys.platform):
    return PLATFORM_TOOLS_URL.format(system=SYSTEM_DOWNLOAD_NAMES.get(platform, "linux"))


def extract_platform_tools(archive_bytes, sdk_root):
    """Unpack the platform-tools zip into `sdk_root` and mark its programs executable."""
    sdk_root = Path(sdk_root)
    sdk_root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        for member in archive.infolist():
            target = (sdk_root / member.filename).resolve()
            if sdk_root.resolve() not in target.parents and target != sdk_root.resolve():
                raise ValueError(f"unsafe path in the platform-tools archive: {member.filename}")
        archive.extractall(sdk_root)
        for member in archive.infolist():
            mode = member.external_attr >> 16
            if mode & stat.S_IXUSR:
                path = sdk_root / member.filename
                path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return sdk_root / "platform-tools"


def install_platform_tools(sdk_root=None, download=None):
    sdk_root = Path(sdk_root) if sdk_root else default_sdk_root()
    url = platform_tools_url()
    if download is None:
        def download(address):
            with urllib.request.urlopen(address, timeout=120) as response:
                return response.read()
    return extract_platform_tools(download(url), sdk_root)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] != "install" or len(argv) > 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 64
    try:
        folder = install_platform_tools(argv[1] if len(argv) == 2 else None)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"android_sdk: cannot install platform-tools from {platform_tools_url()}: {error}",
              file=sys.stderr)
        return 2
    print(folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
