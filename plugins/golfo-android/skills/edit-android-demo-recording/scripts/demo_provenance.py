"""Tell what a delivered demo shows and whether the app moved on since it was recorded.

It reads the provenance mark `finish_demo.py` left in the video (skill, ribbon, title and
the app's commit) and, with `--repo`, compares that commit with the checkout: the
commits and the files that changed since, and whether the checkout has uncommitted
changes. The verdict on whether to re-record stays a judgment: a change in the screens
or the flow the demo shows makes it stale, a change elsewhere does not. That is why the
report lists the changed files and does not decide on its own.

stdout is a JSON report; exit 0 when it could read the mark, 1 when the video has none
(it was not finished by this skill) or the commit is not in the repository, 64 on
invalid arguments.

Usage: demo_provenance.py <video> [--repo <app checkout>] [--max-files 200]
"""

import argparse
import json
import sys
from pathlib import Path

from constants import EXIT_INVALID_DELIVERY, NO_COMMIT
from demo_commit import resolve_commit, run_git
from skill_version import parse_provenance
from terminal_style import UsageParser
from verify_demo import probe

DEFAULT_MAX_FILES = 200


def mark_report(mark):
    """The fields of the mark that describe the demo."""
    try:
        title_seconds = float(mark.get("title_seconds", 0))
    except ValueError:
        title_seconds = 0.0
    commit = mark.get("commit", NO_COMMIT)
    return {
        "skill": mark.get("skill"),
        "ribbon": mark.get("ribbon"),
        "ribbon_version": mark.get("ribbon_version"),
        "commit": None if commit == NO_COMMIT else commit,
        "recorded_dirty": mark.get("dirty") == "true",
        "title": mark.get("title"),
        "title_seconds": title_seconds,
    }


def repository_report(repo, commit, max_files=DEFAULT_MAX_FILES):
    """How the checkout at `repo` moved since `commit`."""
    head = resolve_commit(repo)
    try:
        full = run_git(repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    except ValueError:
        return {"head": head["commit"], "head_dirty": head["dirty"], "commit_found": False}
    ancestor = True
    try:
        run_git(repo, "merge-base", "--is-ancestor", full, "HEAD")
    except ValueError:
        ancestor = False
    commits = run_git(repo, "rev-list", "--count", f"{full}..HEAD")
    files = [line for line in run_git(repo, "diff", "--name-only", full, "HEAD").splitlines() if line]
    return {
        "head": head["commit"],
        "head_dirty": head["dirty"],
        "commit_found": True,
        "commit_is_ancestor_of_head": ancestor,
        "same_commit": head["commit"] == commit or int(commits) == 0 and not files,
        "commits_since": int(commits),
        "changed_files_count": len(files),
        "changed_files": files[:max_files],
        "changed_files_truncated": len(files) > max_files,
    }


def provenance_report(video, repo=None, max_files=DEFAULT_MAX_FILES):
    """`(ok, report)` of a delivered demo, optionally against the app checkout `repo`."""
    info = probe(video)
    mark = parse_provenance(info["comment"])
    report = {"video": str(video), "duration": round(info["duration"], 3)}
    if mark is None:
        report["error"] = ("el video no tiene la marca de finish_demo.py: no se sabe contra qué "
                           "commit se hizo; si hay que usarla, rehacela con la skill")
        return False, report
    report["demo"] = mark_report(mark)
    commit = report["demo"]["commit"]
    if repo is None:
        return True, report
    if commit is None:
        report["error"] = "la demo se terminó sin commit (--no-commit): no hay contra qué comparar"
        return False, report
    report["repository"] = repository_report(repo, commit, max_files)
    if not report["repository"]["commit_found"]:
        report["error"] = (f"el commit {commit} no está en {repo}: hacé git fetch o pasá el "
                           "checkout de la app con --repo")
        return False, report
    return True, report


def main(argv=None):
    parser = UsageParser(description=__doc__,
                         formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="delivery produced by finish_demo.py")
    parser.add_argument("--repo", type=Path,
                        help="git checkout of the app: compares the demo's commit with it")
    parser.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES,
                        help=f"changed files listed at most (default {DEFAULT_MAX_FILES})")
    args = parser.parse_args(argv)
    if not args.video.is_file():
        parser.error(f"{args.video} is not a file")
    if args.max_files < 1:
        parser.error("--max-files must be at least 1")
    try:
        ok, report = provenance_report(args.video, args.repo, args.max_files)
    except ValueError as error:
        ok, report = False, {"video": str(args.video), "error": str(error)}
    print(json.dumps({"ok": ok, **report}, ensure_ascii=False, indent=2))
    return 0 if ok else EXIT_INVALID_DELIVERY


if __name__ == "__main__":
    sys.exit(main())
