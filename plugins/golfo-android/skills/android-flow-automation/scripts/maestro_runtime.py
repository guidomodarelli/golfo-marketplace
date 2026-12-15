"""Resolve the CLI for this process, including fresh installs outside PATH."""

import os
from pathlib import Path
import shutil
import sys

WINDOWS_LAUNCHER = Path("bin/maestro.bat")
BREW_PREFIXES = (Path("/opt/homebrew"), Path("/usr/local"), Path("/home/linuxbrew/.linuxbrew"))


def windows_root():
    return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Maestro"


def find_brew():
    found = shutil.which("brew")
    if found:
        return Path(found)
    for prefix in (*BREW_PREFIXES, Path.home() / "brew"):
        candidate = prefix / "bin/brew"
        if candidate.is_file():
            return candidate
    return None


def brew_launcher(prefix, platform):
    """Use the JDK installed with the formula without changing the user's shell."""
    java = prefix / "opt/openjdk"
    if platform == "darwin":
        java /= "libexec/openjdk.jdk/Contents/Home"
    if (java / "bin/java").is_file():
        os.environ.setdefault("JAVA_HOME", str(java))
    return str(prefix / "bin/maestro")


def resolve_maestro():
    """Find Maestro even before the terminal picks up the installation."""
    found = shutil.which("maestro")
    if sys.platform == "win32":
        launcher = windows_root() / WINDOWS_LAUNCHER
        if launcher.is_file():
            return str(launcher)
    else:
        brew = find_brew()
        if brew:
            prefix = brew.parent.parent
            launcher = prefix / "bin/maestro"
            if launcher.is_file() and (not found or launcher.samefile(found)):
                return brew_launcher(prefix, sys.platform)
    return found or "maestro"
