"""Commit of the app a demo shows: read from its git checkout, stamped on the delivery.

The short hash goes on the ribbon, in the provenance mark, in the title card and in the
delivery's file name, so anyone (or any agent) can tell which commit the demo was
verified against and whether it went stale. A checkout with uncommitted changes to
tracked files is `dirty`: the commit alone does not describe what was recorded, so the
mark says so and the visible label ends in `DIRTY_LABEL_SUFFIX`.
"""

import subprocess
from pathlib import Path

from constants import (
    COMMIT_DIRTY_FILE_SUFFIX,
    COMMIT_DIRTY_LABEL_SUFFIX,
    COMMIT_SHORT_LENGTH,
    NO_COMMIT,
)


def run_git(repo, *arguments):
    """stdout of `git -C <repo> <arguments>`; ValueError with the reason when it fails."""
    command = ["git", "-C", str(repo), *arguments]
    try:
        completed = subprocess.run(command, capture_output=True, text=True)
    except FileNotFoundError as error:
        raise ValueError("git is not installed: pass --no-commit or install git") from error
    if completed.returncode != 0:
        raise ValueError(f"git {' '.join(arguments)} failed in {repo}: "
                         f"{completed.stderr.strip()[-300:] or 'no output'}")
    return completed.stdout.strip()


def resolve_commit(repo):
    """`{"commit": <short hash>, "dirty": bool}` of the checkout at `repo`."""
    repo = Path(repo)
    if not repo.is_dir():
        raise ValueError(f"The app repository does not exist: {repo}")
    try:
        commit = run_git(repo, "rev-parse", f"--short={COMMIT_SHORT_LENGTH}", "HEAD")
    except ValueError as error:
        raise ValueError(f"{repo} is not a git checkout with commits: pass --repo with the "
                         f"app's checkout, or --no-commit if the demo has none") from error
    status = run_git(repo, "status", "--porcelain", "--untracked-files=no")
    return {"commit": commit, "dirty": bool(status)}


def commit_label(info):
    """Visible label: the short hash, `*` when dirty; None without a commit."""
    if not info or info["commit"] == NO_COMMIT:
        return None
    return info["commit"] + (COMMIT_DIRTY_LABEL_SUFFIX if info["dirty"] else "")


def commit_file_tag(info):
    """Part of the file name, `a1b2c3d` or `a1b2c3d-dirty`; None without a commit."""
    if not info or info["commit"] == NO_COMMIT:
        return None
    return info["commit"] + (COMMIT_DIRTY_FILE_SUFFIX if info["dirty"] else "")


def stamped_path(output, info):
    """`<stem>-<commit><suffix>` next to `output`, unless the stem already ends with it."""
    output = Path(output)
    tag = commit_file_tag(info)
    if tag is None or output.stem.endswith(f"-{tag}"):
        return output
    return output.with_name(f"{output.stem}-{tag}{output.suffix or '.mp4'}")
