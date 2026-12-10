"""Render the title card that opens a demo: what it shows, its ribbon and its commit.

The card is the reusable component `assets/hyperframes/demo-title.html`: this script
copies it unchanged into a HyperFrames project, mounts it at the size and frame rate of
the demo it presents and renders it to a silent MP4. `finish_demo.py --title` calls it
and joins the card before the demo in the same encode that stamps the ribbon, so the
card costs no extra lossy pass on the demo itself.

The project needs Node.js, `hyperframes`, `gsap` and the render Chrome: run
`ensure_tools.py --install --project <project>` first (the `title_project` path that
`demo_workspace.py` prints).

Usage (a preview of the card alone; finish_demo.py renders it on its own):
  title_card.py --title "..." [--subtitle "..."] --video <demo> --project <folder>
                --output <card.mp4> [--ribbon mock|e2e|none] [--repo <app> | --no-commit]
"""

import argparse
import datetime
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from constants import (
    GSAP_PACKAGE_FILE,
    HYPERFRAMES_PRIVATE_ENVIRONMENT,
    PROJECT_GSAP_PATH,
    PROJECT_TITLE_PATH,
    SUBTITLE_MAX_CHARACTERS,
    TITLE_BASE_SECONDS,
    TITLE_COMPONENT_PATH,
    TITLE_MAX_CHARACTERS,
    TITLE_MAX_SECONDS,
    TITLE_MIN_SECONDS,
    TITLE_READING_WORDS_PER_SECOND,
    TITLE_RENDER_QUALITY,
)
from demo_commit import commit_label, resolve_commit

COMPOSITION_ID = "main"
TITLE_ID = "demo-title"
SKILL_ROOT = Path(__file__).resolve().parents[1]
RIBBON_CHOICES = ("mock", "e2e", "none")


def clean_text(text, limit, field):
    """One line of `text` without extra spaces; ValueError when it is over `limit`."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) > limit:
        raise ValueError(f"The {field} has {len(cleaned)} characters, over {limit}: shorten it "
                         f"so it reads in the card ({cleaned[:40]}...)")
    return cleaned


def title_duration(title, subtitle=""):
    """Seconds the card stays: an entrance plus reading time, within MIN and MAX."""
    words = len(f"{title} {subtitle}".split())
    seconds = TITLE_BASE_SECONDS + words / TITLE_READING_WORDS_PER_SECOND
    return round(min(TITLE_MAX_SECONDS, max(TITLE_MIN_SECONDS, seconds)), 2)


def frame_aligned(seconds, fps):
    """`seconds` rounded to whole frames, so the card ends on a frame boundary."""
    return round(round(seconds * fps) / fps, 6)


def card_variables(title, subtitle, ribbon, commit_info, width, height, duration, date):
    label = commit_label(commit_info)
    return {
        "title": title, "subtitle": subtitle, "ribbon": ribbon,
        "commit": commit_info["commit"] if label else "",
        "dirty": bool(label and commit_info["dirty"]),
        "date": date, "width": width, "height": height, "duration": duration,
    }


def render_html(variables, width, height, duration):
    values = html.escape(json.dumps(variables, separators=(",", ":"), ensure_ascii=False),
                         quote=True)
    seconds = f"{duration:.6f}"
    return f"""<!doctype html>
<html lang="es">
  <head>
    <meta charset="utf-8" />
    <script src="{PROJECT_GSAP_PATH}"></script>
    <style>
      html, body {{ margin: 0; background: #0b1120; }}
      #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="{COMPOSITION_ID}" data-start="0" data-duration="{seconds}"
         data-width="{width}" data-height="{height}">
      <div id="{TITLE_ID}" data-composition-id="{TITLE_ID}"
           data-composition-src="{PROJECT_TITLE_PATH}"
           data-start="0" data-duration="{seconds}" data-track-index="0"
           data-width="{width}" data-height="{height}"
           data-variable-values="{values}"></div>
    </div>
    <script>
      window.__timelines["{COMPOSITION_ID}"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""


def write_project(project, variables, width, height, duration):
    """Write `index.html` and copy GSAP and the title component into `project`."""
    project = Path(project)
    gsap_source = project / GSAP_PACKAGE_FILE
    if not gsap_source.is_file():
        raise ValueError(f"GSAP is missing in {project}: run "
                         f"scripts/ensure_tools.py --project {project} --install")
    for relative, source in ((PROJECT_GSAP_PATH, gsap_source),
                             (PROJECT_TITLE_PATH, SKILL_ROOT / TITLE_COMPONENT_PATH)):
        destination = project / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    index = project / "index.html"
    index.write_text(render_html(variables, width, height, duration), encoding="utf-8")
    return index


def render(project, output, fps):
    """Render the project to `output` with HyperFrames, private and at `fps`."""
    command = ["npx", "--no-install", "hyperframes", "render", "--quiet",
               "--quality", TITLE_RENDER_QUALITY, "--fps", str(fps), "-o", str(Path(output).resolve())]
    try:
        completed = subprocess.run(command, cwd=project, capture_output=True, text=True,
                                   env={**os.environ, **HYPERFRAMES_PRIVATE_ENVIRONMENT})
    except FileNotFoundError as error:
        raise ValueError("npx is not installed: run scripts/ensure_tools.py --install "
                         f"--project {project}") from error
    if completed.returncode != 0 or not Path(output).is_file():
        detail = (completed.stderr or completed.stdout).strip()[-500:]
        raise ValueError(f"HyperFrames could not render the title card in {project} "
                         f"(exit {completed.returncode}): {detail}")


def make_title_card(output, project, title, width, height, fps, subtitle="", ribbon="none",
                    commit_info=None, date=None):
    """Render the card at `width`x`height` and `fps`; return its duration in seconds."""
    title = clean_text(title, TITLE_MAX_CHARACTERS, "title")
    if not title:
        raise ValueError("The title card needs a title: say what the demo shows")
    subtitle = clean_text(subtitle, SUBTITLE_MAX_CHARACTERS, "subtitle")
    duration = frame_aligned(title_duration(title, subtitle), fps)
    date = date or datetime.date.today().isoformat()
    variables = card_variables(title, subtitle, ribbon, commit_info, width, height, duration, date)
    write_project(project, variables, width, height, duration)
    render(project, output, fps)
    return duration


def main():
    from finish_demo import video_stream

    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--title", required=True, help="what the demo shows, one sentence")
    parser.add_argument("--subtitle", default="", help="the case or the PR, one line")
    parser.add_argument("--video", type=Path, required=True,
                        help="the demo the card presents: gives its size and frame rate")
    parser.add_argument("--project", type=Path, required=True,
                        help="HyperFrames project prepared by ensure_tools.py --project")
    parser.add_argument("--output", type=Path, required=True, help="rendered card (MP4)")
    parser.add_argument("--ribbon", choices=RIBBON_CHOICES, default="none")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--repo", type=Path, default=Path.cwd(),
                        help="git checkout of the app the demo shows (default: current folder)")
    source.add_argument("--no-commit", action="store_true", help="the demo has no commit")
    args = parser.parse_args()
    try:
        commit_info = None if args.no_commit else resolve_commit(args.repo)
        width, height, fps = video_stream(args.video)
        duration = make_title_card(args.output, args.project, args.title, width, height, fps,
                                   args.subtitle, args.ribbon, commit_info)
    except ValueError as error:
        print(f"title_card: {error}", file=sys.stderr)
        return 1
    print(f"Title card ready: {args.output} ({width}x{height}, {duration:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
