"""Version and provenance of this skill: one source of truth, the `SKILL.md` frontmatter.

The delivered video carries a provenance mark (skill version, ribbon version, the app's
commit and the title card) that `verify_demo.py` and `demo_provenance.py` read back; `ensure_tools.py` compares the installed version with the
published one and knows which agent the skill was installed by.
"""

import hashlib
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from constants import (
    NO_COMMIT,
    STAGE_CURSOR,
    PROVENANCE_PREFIX,
    SKILL_REMOTE_TIMEOUT_SECONDS,
    SKILL_REMOTE_URL,
    SKILL_REMOTE_URL_ENVIRONMENT,
)

SKILL_DIRECTORY = Path(__file__).resolve().parents[1]
FRONTMATTER_PATTERN = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.DOTALL)
VERSION_PATTERN = re.compile(r"^[ \t]+version:[ \t]*[\"']?([0-9][0-9A-Za-z.+-]*)[\"']?[ \t]*$",
                             re.MULTILINE)
PROVENANCE_FIELD_PATTERN = re.compile(r"(\w+)=(\S+)")

# Update command of each agent, as argument lists run one after another, and the folder
# under the user's home where that agent keeps the plugins it installs.
AGENT_UPDATES = {
    "claude": {
        "label": "Claude Code",
        "folder": (".claude", "plugins"),
        "commands": (["claude", "plugin", "marketplace", "update", "golfo-marketplace"],
                     ["claude", "plugin", "update", "golfo-android@golfo-marketplace"]),
    },
    "codex": {
        "label": "Codex",
        "folder": (".codex", "plugins"),
        "commands": (["codex", "plugin", "marketplace", "upgrade", "golfo-marketplace"],),
    },
    "hermes": {
        "label": "Hermes",
        "folder": (".hermes", "plugins"),
        "commands": (["hermes", "plugins", "update", "golfo-android"],),
    },
}


def parse_version(text):
    """`(1, 5, 0)` from `v1.5.0` or `1.5.0-rc1`; None when it is not a number."""
    digits = text.strip().lstrip("v").split("-")[0].split(".")
    try:
        return tuple(int(part) for part in digits[:3])
    except ValueError:
        return None


def frontmatter_version(skill_text):
    """The `metadata.version` of a `SKILL.md` text, or None."""
    frontmatter = FRONTMATTER_PATTERN.match(skill_text)
    found = VERSION_PATTERN.search(frontmatter.group(1)) if frontmatter else None
    return found.group(1) if found else None


def installed_skill_version(skill_directory=SKILL_DIRECTORY):
    """`metadata.version` of the `SKILL.md` that ships next to these scripts."""
    manifest = Path(skill_directory) / "SKILL.md"
    try:
        version = frontmatter_version(manifest.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"Cannot read {manifest} to get the skill version: {error}") from error
    if version is None:
        raise ValueError(f"{manifest} has no metadata.version in its frontmatter")
    return version


def cursor_digest(source):
    """Bind the delivered MP4 to the exact cursor stage, without loading it into memory."""
    if source is None or not Path(source).stem.endswith(f"-{STAGE_CURSOR}"):
        return None
    digest = hashlib.sha256()
    with Path(source).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def provenance_mark(ribbon, ribbon_version, skill_version, commit_info=None, title_seconds=0.0,
                    title=None, source=None):
    """Value of the provenance tag a delivery carries: skill, ribbon, the app's commit
    (`none` without one) and the title card (its seconds and its percent-encoded title)."""
    commit = commit_info["commit"] if commit_info else NO_COMMIT
    dirty = "true" if commit_info and commit_info["dirty"] else "false"
    mark = (f"{PROVENANCE_PREFIX} skill={skill_version} ribbon={ribbon} "
            f"ribbon_version={ribbon_version} commit={commit} dirty={dirty} "
            f"title_seconds={title_seconds:.3f}")
    if title:
        mark += f" title={urllib.parse.quote(title, safe='')}"
    fingerprint = cursor_digest(source)
    if fingerprint:
        mark += f" cursor_sha256={fingerprint}"
    return mark


def parse_provenance(comment):
    """Fields of a provenance mark as a dict (the title decoded), or None when `comment`
    is not one."""
    if not comment or not comment.strip().startswith(PROVENANCE_PREFIX + " "):
        return None
    fields = dict(PROVENANCE_FIELD_PATTERN.findall(comment))
    if "title" in fields:
        fields["title"] = urllib.parse.unquote(fields["title"])
    return fields


def remote_skill_url(environment=None):
    environment = os.environ if environment is None else environment
    return environment.get(SKILL_REMOTE_URL_ENVIRONMENT) or SKILL_REMOTE_URL


def fetch_remote_version(url=None, timeout=SKILL_REMOTE_TIMEOUT_SECONDS):
    """`(version, None)` of the published `SKILL.md`, or `(None, reason)` when it cannot be
    read: no network, a slow answer or an unexpected page never raise."""
    url = url or remote_skill_url()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            text = response.read(200_000).decode("utf-8", errors="replace")
    except (OSError, ValueError) as error:
        return None, f"{type(error).__name__}: {error}"
    version = frontmatter_version(text)
    if version is None:
        return None, f"{url} has no metadata.version in its frontmatter"
    return version, None


def detect_agent(skill_directory=SKILL_DIRECTORY, home=None):
    """The agent that installed this copy of the skill, or None when it is not certain.

    Only a copy that sits inside an agent's own plugin folder counts. A symlinked
    development checkout resolves outside it, so no command could update it.
    """
    home = (Path(home) if home else Path.home()).resolve()
    location = Path(skill_directory).resolve()
    for agent, update in AGENT_UPDATES.items():
        if location.is_relative_to(home.joinpath(*update["folder"])):
            return agent
    return None
