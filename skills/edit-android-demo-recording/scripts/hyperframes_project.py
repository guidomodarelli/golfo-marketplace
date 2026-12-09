"""Write a ready-to-render HyperFrames project: the base video under one persistent cursor.

The composition follows the HyperFrames contract: one paused GSAP timeline registered in
`window.__timelines`, timed clips with `data-start`/`data-duration`, a muted `<video>`
and every position a function of timeline time. The cursor positions come from
`cursor_path.cursor_frames`, so the path is seeded and every click lands exactly.
"""

import json
import shutil
import subprocess
from pathlib import Path

from constants import GSAP_PACKAGE_FILE, PRESS_MS, PROJECT_GSAP_PATH, PROJECT_VIDEO_PATH
from cursor_path import DEFAULT_SEED, cursor_frames

COMPOSITION_ID = "main"
# Arrow drawn in a 24-unit box with its tip at (2, 2).
ARROW_PATH = "M2 2 L2 19.5 L6.6 15.3 L9.6 22 L12.4 20.8 L9.5 14.3 L15.8 14.3 Z"
ARROW_TIP_UNITS = 2
ARROW_BOX_UNITS = 24
ARROW_SIZE_RATIO = 0.036
ARROW_MINIMUM_PX = 24
PRESS_SCALE = 0.86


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


def render_html(timeline, frames, width, height):
    duration = f"{timeline['duration']:.6f}"
    arrow_size = max(ARROW_MINIMUM_PX, round(min(width, height) * ARROW_SIZE_RATIO))
    tip_offset = arrow_size * ARROW_TIP_UNITS / ARROW_BOX_UNITS
    presses = [round(click["at"], 6) for click in timeline["clicks"]]
    data = json.dumps({
        "fps": timeline["fps"],
        "positions": changed_frames(frames),
        "presses": presses,
        "pressSeconds": PRESS_MS / 1000,
        "pressScale": PRESS_SCALE,
    }, separators=(",", ":"))
    return f"""<!doctype html>
<html lang="es">
  <head>
    <meta charset="utf-8" />
    <script src="{PROJECT_GSAP_PATH}"></script>
    <style>
      html, body {{ margin: 0; background: #000; }}
      #root {{ position: relative; width: {width}px; height: {height}px; overflow: hidden; }}
      #base-video {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }}
      #cursor-arrow {{
        position: absolute;
        left: {-tip_offset:.3f}px;
        top: {-tip_offset:.3f}px;
        width: {arrow_size}px;
        height: {arrow_size}px;
        transform-origin: {tip_offset:.3f}px {tip_offset:.3f}px;
        pointer-events: none;
        z-index: 10;
        filter: drop-shadow(0 2px 3px rgba(0, 0, 0, 0.35));
        will-change: transform;
      }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="{COMPOSITION_ID}" data-start="0" data-duration="{duration}"
         data-width="{width}" data-height="{height}">
      <video id="base-video" class="clip" src="{PROJECT_VIDEO_PATH}" muted playsinline
             data-start="0" data-duration="{duration}" data-track-index="0"></video>
      <svg id="cursor-arrow" class="clip" viewBox="0 0 {ARROW_BOX_UNITS} {ARROW_BOX_UNITS}"
           data-start="0" data-duration="{duration}" data-track-index="1"
           data-layout-allow-overflow aria-hidden="true">
        <path d="{ARROW_PATH}" fill="#1c1c1c" stroke="#ffffff" stroke-width="1.4"
              stroke-linejoin="round" />
      </svg>
    </div>
    <script id="cursor-data" type="application/json">{data}</script>
    <script>
      (function () {{
        const cursor = JSON.parse(document.getElementById("cursor-data").textContent);
        const arrow = document.getElementById("cursor-arrow");
        const tl = gsap.timeline({{ paused: true }});
        for (const [frame, x, y] of cursor.positions) {{
          tl.set(arrow, {{ x, y }}, frame / cursor.fps);
        }}
        for (const at of cursor.presses) {{
          tl.set(arrow, {{ scale: cursor.pressScale }}, at);
          tl.set(arrow, {{ scale: 1 }}, at + cursor.pressSeconds);
        }}
        window.__timelines["{COMPOSITION_ID}"] = tl;
      }})();
    </script>
  </body>
</html>
"""


def write_project(timeline, video, project, seed=DEFAULT_SEED, start=None, ffprobe="ffprobe"):
    """Write `index.html` and copy the base video and GSAP into `project`.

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
    for relative, source in ((PROJECT_VIDEO_PATH, video), (PROJECT_GSAP_PATH, gsap_source)):
        destination = project / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.resolve() != source.resolve():
            shutil.copyfile(source, destination)
    index = project / "index.html"
    index.write_text(render_html(timeline, frames, width, height), encoding="utf-8")
    return index
