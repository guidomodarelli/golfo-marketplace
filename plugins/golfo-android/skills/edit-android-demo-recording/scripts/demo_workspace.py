"""Create the work folder of a demo and name the file of every editing stage.

Documents is the real one on each system: the Known Folder on Windows (also when
OneDrive moves it), XDG_DOCUMENTS_DIR on Linux, ~/Documents on macOS. The
DEMO_RECORDINGS_DIR environment variable replaces the whole parent folder.

Usage: demo_workspace.py [--project NAME] [--migrate] <video>   (prints the paths as JSON)
"""

import argparse
import filecmp
import json
import os
import re
import shutil
import sys
from pathlib import Path

from constants import (
    HYPERFRAMES_PROJECT_DIR_NAME,
    TITLE_PROJECT_DIR_NAME,
    STAGE_ORIGINAL,
    FINALS_DIR, STAGES, STAGE_FINAL, STAGES_DIR, PROJECTS_DIR, COMPILED_FILE_NAME,
    TIMELINE_FILE_NAME,
    WORKSPACE_DIR_ENVIRONMENT,
    WORKSPACE_PARENT_NAME,
)

XDG_DOCUMENTS_PATTERN = re.compile(r'^XDG_DOCUMENTS_DIR="?([^"\n]+)"?', re.MULTILINE)
UNSAFE_NAME_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
# FOLDERID_Documents, {FDD39AD0-238F-46AF-ADB4-6C85480369C7}.
WINDOWS_DOCUMENTS_FOLDER_ID = (0xFDD39AD0, 0x238F, 0x46AF,
                               (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))


def windows_documents():
    import ctypes
    from ctypes import wintypes

    class Guid(ctypes.Structure):
        _fields_ = [("data1", wintypes.DWORD), ("data2", wintypes.WORD),
                    ("data3", wintypes.WORD), ("data4", wintypes.BYTE * 8)]

    data1, data2, data3, data4 = WINDOWS_DOCUMENTS_FOLDER_ID
    folder_id = Guid(data1, data2, data3, (wintypes.BYTE * 8)(*data4))
    path_pointer = ctypes.c_wchar_p()
    result = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None,
                                                        ctypes.byref(path_pointer))
    try:
        return Path(path_pointer.value) if result == 0 and path_pointer.value else None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path_pointer)


def linux_documents(home):
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    user_dirs = config_home / "user-dirs.dirs"
    if not user_dirs.is_file():
        return None
    match = XDG_DOCUMENTS_PATTERN.search(user_dirs.read_text(encoding="utf-8", errors="replace"))
    if not match:
        return None
    folder = Path(match.group(1).replace("$HOME", str(home)))
    # xdg-user-dirs points a missing Documents at $HOME itself: keep the usual folder then.
    return folder if folder != home else None


def documents_dir(platform=sys.platform, home=None):
    """The user's Documents folder on Windows, Linux or macOS."""
    home = Path(home or Path.home())
    found = None
    if platform == "win32":
        try:
            found = windows_documents()
        except (AttributeError, OSError):
            found = None
    elif platform.startswith("linux"):
        found = linux_documents(home)
    return found or home / "Documents"


def workspace_parent():
    override = os.environ.get(WORKSPACE_DIR_ENVIRONMENT)
    return Path(override).expanduser() if override else documents_dir() / WORKSPACE_PARENT_NAME


def safe_name(stem):
    name = UNSAFE_NAME_CHARACTERS.sub("-", stem).strip(" .-")
    return name or "demo"


def project_name(stem):
    """Keep the legacy naming convention outside projects."""
    return re.sub(r"[-\s]+", "-", safe_name(stem))


def stage_paths(folder, name, extension):
    return {stage: folder / f"{name}-{stage}{extension}" for stage in STAGES}


def workspace_paths(folder, name, extension, flat=False):
    stages = folder if flat else folder / STAGES_DIR
    projects = folder if flat else folder / PROJECTS_DIR
    paths = stage_paths(stages, name, extension)
    paths[STAGE_FINAL] = folder / paths[STAGE_FINAL].name
    return {
        "stages": paths,
        "timeline": stages / TIMELINE_FILE_NAME,
        "compiled": stages / COMPILED_FILE_NAME,
        "hyperframes_project": projects / HYPERFRAMES_PROJECT_DIR_NAME,
        "title_project": projects / TITLE_PROJECT_DIR_NAME,
    }


def prepare_layout(folder, layout, migrate):
    """Check all moves before modifying a legacy workspace."""
    moves = []
    destinations = layout.copy()
    destinations.update(destinations.pop("stages"))
    for destination in destinations.values():
        source = folder / destination.name
        if destination.parent == folder or not migrate or not source.exists():
            continue
        if os.path.lexists(destination):
            raise ValueError(f"Cannot migrate {source}: {destination} already exists")
        moves.append((source, destination))
    for directory in (STAGES_DIR, PROJECTS_DIR):
        target = folder / directory
        if target.is_symlink():
            raise ValueError(f"Cannot prepare workspace through symbolic link {target}")
        target.mkdir(parents=True, exist_ok=True)
    for source, destination in moves:
        source.rename(destination)


def create_workspace(video, parent=None, migrate=False, project=None):
    """Create (or reuse) the folder of `video`, copy the original in and return the paths.

    The folder of a re-edited video is reused when its ORIGINAL is the same file; a
    different video with the same name gets `<name>-2`, `<name>-3`... so nothing is
    overwritten.
    """
    video = Path(video)
    if not video.is_file():
        raise ValueError(f"The video to edit does not exist: {video}")
    parent = Path(parent) if parent else workspace_parent()
    base_name = safe_name(video.stem)
    if project is not None:
        parent /= project_name(project)
        base_name = project_name(base_name)
        if parent.is_symlink() or (parent / FINALS_DIR).is_symlink():
            raise ValueError(f"Cannot use symbolic link in project {parent}")
        (parent / FINALS_DIR).mkdir(parents=True, exist_ok=True)
    extension = video.suffix.lower() or ".mp4"
    # A recording from record_demo already occupies its canonical stage path.
    for candidate in (video.parent, video.parent.parent):
        if (candidate.parent.resolve() == parent.resolve() and not candidate.is_symlink()
                and candidate.name == safe_name(candidate.name)
                and video.parent in (candidate, candidate / STAGES_DIR)
                and video == stage_paths(video.parent, candidate.name, extension)[STAGE_ORIGINAL]):
            base_name = candidate.name
            break
    if project is not None and base_name.casefold() == FINALS_DIR.casefold():
        raise ValueError(f"Reserved case name: {base_name}")
    counter = 1
    while True:
        name = base_name if counter == 1 else f"{base_name}-{counter}"
        folder = parent / name
        legacy = stage_paths(folder, name, extension)[STAGE_ORIGINAL]
        if folder.is_symlink():
            raise ValueError(f"Cannot use symbolic link as workspace: {folder}")
        organized = folder / STAGES_DIR / legacy.name
        if legacy.is_symlink() or organized.is_symlink():
            raise ValueError(f"Cannot use symbolic link as original in {folder}")
        flat = not migrate and (legacy.is_file() or (project is None and not organized.exists()))
        layout = workspace_paths(folder, name, extension, flat)
        original = layout["stages"][STAGE_ORIGINAL]
        existing = legacy if legacy.is_file() else original
        if not existing.exists() or filecmp.cmp(existing, video, shallow=False):
            break
        counter += 1
    folder.mkdir(parents=True, exist_ok=True)
    if not flat:
        prepare_layout(folder, layout, migrate)
    if not original.exists():
        shutil.copy2(video, original)
    paths = layout.pop("stages")
    return {
        "folder": str(folder),
        **({"finals": str(parent / FINALS_DIR)} if project is not None else {}),
        "stages": {stage: str(path) for stage, path in paths.items()},
        **{key: str(path) for key, path in layout.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="recording to edit")
    parser.add_argument("--migrate", action="store_true", help="move known legacy stages and projects")
    parser.add_argument("--project", help="project or ticket name")
    args = parser.parse_args()
    try:
        workspace = create_workspace(args.video, migrate=args.migrate, project=args.project)
    except (ValueError, OSError) as error:
        print(f"demo_workspace: cannot prepare the folder of {args.video}: {error}", file=sys.stderr)
        return 1
    print(json.dumps(workspace, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
