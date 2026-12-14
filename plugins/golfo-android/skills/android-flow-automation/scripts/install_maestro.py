"""Install the official Maestro CLI for the current user and verify the executable."""

import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from zipfile import BadZipFile, ZipFile

from flow_output import Progress
from maestro_runtime import WINDOWS_LAUNCHER, brew_launcher, find_brew, windows_root

TAP = "mobile-dev-inc/tap"
FORMULA = f"{TAP}/maestro"
RELEASE = "https://github.com/mobile-dev-inc/Maestro/releases/latest/download"
ARCHIVE = "maestro.zip"
CHECKSUMS = "checksums_sha256.txt"
DOWNLOAD_TIMEOUT = 120


def install_brew():
    brew = find_brew()
    if not brew:
        raise ValueError("instalá Homebrew desde https://brew.sh y repetí la instalación")
    for args in (["tap", TAP], ["trust", "--formula", FORMULA], ["install", FORMULA]):
        subprocess.run([str(brew), *args], check=True, stdout=sys.stderr)
    prefix = Path(subprocess.check_output([str(brew), "--prefix"], text=True).strip())
    return brew_launcher(prefix, sys.platform)


def unpack_release(archive, checksums, destination):
    """Verify the exact ZIP before extracting and publishing the directory."""
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if [digest.hexdigest(), ARCHIVE] not in [line.split() for line in checksums.splitlines()]:
        raise ValueError(f"SHA-256 de {ARCHIVE} distinto del publicado por Maestro")
    with tempfile.TemporaryDirectory(dir=destination.parent) as workspace:
        with ZipFile(archive) as release:
            release.extractall(workspace)
        extracted = Path(workspace) / "maestro"
        if not (extracted / WINDOWS_LAUNCHER).is_file():
            raise ValueError(f"{ARCHIVE} no contiene {WINDOWS_LAUNCHER}")
        extracted.rename(destination)


def add_windows_path(directory):
    """Prepend the CLI directory to the user's PATH without copying the machine PATH."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        if str(directory).casefold() not in [part.casefold() for part in current.split(";")]:
            winreg.SetValueEx(key, "Path", 0, kind, f"{directory};{current}")


def install_windows():
    destination = windows_root()
    if not (destination / WINDOWS_LAUNCHER).is_file():
        if destination.exists():
            raise ValueError(f"revisá la instalación incompleta en {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as workspace:
            archive = Path(workspace) / ARCHIVE
            with urllib.request.urlopen(f"{RELEASE}/{CHECKSUMS}", timeout=DOWNLOAD_TIMEOUT) as response:
                checksums = response.read().decode("utf-8")
            with urllib.request.urlopen(f"{RELEASE}/{ARCHIVE}", timeout=DOWNLOAD_TIMEOUT) as response:
                with archive.open("wb") as stream:
                    shutil.copyfileobj(response, stream)
            unpack_release(archive, checksums, destination)
    add_windows_path((destination / WINDOWS_LAUNCHER).parent)
    return str(destination / WINDOWS_LAUNCHER)


def main():
    if sys.platform == "win32":
        sys.stderr.reconfigure(encoding="utf-8")
    progress = Progress()
    progress.write("📱 Maestro CLI", "1;35")
    try:
        with progress.running("[1/2]", "Preparar Maestro"):
            if sys.platform == "win32":
                launcher = install_windows()
            elif sys.platform in ("darwin", "linux"):
                launcher = install_brew()
            else:
                raise ValueError(f"sistema no compatible: {sys.platform}")
        with progress.running("[2/2]", "Comprobar la versión"):
            subprocess.run([launcher, "--version"], check=True)
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        progress.status("failed", f"Instalación de Maestro: {error}", "revisá Java 17+ y JAVA_HOME")
        return 1
    progress.status("passed", f"Maestro disponible en {launcher}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
