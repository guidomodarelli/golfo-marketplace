"""Write a ready-to-render HyperFrames project: the base video under the demo cursor.

The cursor is the reusable component `assets/hyperframes/demo-cursor.html`: this
script copies it unchanged and mounts it with one variable, the track computed by
`cursor_path.cursor_frames`. The root composition follows the HyperFrames contract:
timed clips with `data-start`/`data-duration`, a muted `<video>` and a paused timeline
registered in `window.__timelines`.
"""

import html
import json
import shutil
import subprocess
from pathlib import Path

from constants import (
    ARROW_MINIMUM_PX,
    ARROW_SIZE_RATIO,
    CURSOR_COMPONENT_PATH,
    GSAP_PACKAGE_FILE,
    PRESS_MS,
    PROJECT_CURSOR_PATH,
    PROJECT_GSAP_PATH,
    PROJECT_VIDEO_PATH,
)
from cursor_path import DEFAULT_SEED, cursor_frames

COMPOSITION_ID = "main"
CURSOR_ID = "demo-cursor"
PRESS_SCALE = 0.86
SKILL_ROOT = Path(__file__).resolve().parents[1]


def video_size(video, ffprobe="ffprobe"):
    """Width and height of the first video stream, read with ffprobe."""
    command = [ffprobe, "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height", "-of", "json", str(video)]
    try:
        output = subprocess.run(command, capture_output=True, text=True, check=True).stdout
        stream = json.loads(output)["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except FileNotFoundError as error:
        raise ValueError("ffprobe is not installed: run scripts/ensure_tools.py") from error
    except (subprocess.CalledProcessError, KeyError, IndexError, ValueError) as error:
        raise ValueError(f"Cannot read the video size of {video} with ffprobe") from error


def changed_frames(frames):
    """Keep frame 0 and every frame whose position differs from the previous one."""
    kept = []
    previous = None
    for index, position in enumerate(frames):
        if position != previous:
            kept.append([index, *position])
            previous = position
    return kept


def cursor_variables(timeline, frames, width, height):
    """Values for the component's variables: the track and the arrow size."""
    presses = []
    if timeline.get("cursor", {}).get("click_feedback", False):
        presses = [round(click["at"], 6) for click in timeline["clicks"]]
    track = {
        "fps": timeline["fps"],
        "positions": changed_frames(frames),
        "presses": presses,
        "pressSeconds": PRESS_MS / 1000,
        "pressScale": PRESS_SCALE,
    }
    return {
        "track": json.dumps(track, separators=(",", ":")),
        "size": max(ARROW_MINIMUM_PX, round(min(width, height) * ARROW_SIZE_RATIO)),
    }


def render_html(timeline, frames, width, height):
    duration = f"{timeline['duration']:.6f}"
    variables = html.escape(json.dumps(cursor_variables(timeline, frames, width, height),
                                       separators=(",", ":")), quote=True)
    return f"""<!doctype html>
<html lang="es">
  <head>
    <meta charset="utf-8" />
    <script src="{PROJECT_GSAP_PATH}"></script>
    <style>
      html, body {{ margin: 0; background: #000; }}
      #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
      #base-video {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="{COMPOSITION_ID}" data-start="0" data-duration="{duration}"
         data-width="{width}" data-height="{height}">
      <video id="base-video" class="clip" src="{PROJECT_VIDEO_PATH}" muted playsinline
             data-start="0" data-duration="{duration}" data-track-index="0"></video>
      <div id="{CURSOR_ID}" data-composition-id="{CURSOR_ID}"
           data-composition-src="{PROJECT_CURSOR_PATH}"
           data-start="0" data-duration="{duration}" data-track-index="1"
           data-track-kind="graphics" data-width="{width}" data-height="{height}"
           data-variable-values="{variables}"></div>
    </div>
    <script>
      window.__timelines["{COMPOSITION_ID}"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""


def write_project(timeline, video, project, seed=DEFAULT_SEED, start=None, ffprobe="ffprobe"):
    """Write `index.html` and copy the base video, GSAP and the cursor component.

    GSAP comes from the project's own `node_modules`, installed by
    `ensure_tools.py --project`. Returns the path of the written `index.html`.
    """
    video, project = Path(video), Path(project)
    if not video.is_file():
        raise ValueError(f"Base video not found: {video}")
    gsap_source = project / GSAP_PACKAGE_FILE
    if not gsap_source.is_file():
        raise ValueError(f"GSAP is missing in {project}: run "
                         f"scripts/ensure_tools.py --project {project} --install")
    width, height = video_size(video, ffprobe)
    frames = cursor_frames(timeline, width, height, seed=seed, start=start)
    copies = ((PROJECT_VIDEO_PATH, video), (PROJECT_GSAP_PATH, gsap_source),
              (PROJECT_CURSOR_PATH, SKILL_ROOT / CURSOR_COMPONENT_PATH))
    for relative, source in copies:
        destination = project / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.resolve() != source.resolve():
            shutil.copyfile(source, destination)
    index = project / "index.html"
    index.write_text(render_html(timeline, frames, width, height), encoding="utf-8")
    return index
