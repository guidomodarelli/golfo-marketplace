"""Fixed values shared by the skill scripts."""

# npm packages of a cursor project. They always install the latest release, by the
# user's decision; ensure_tools.py reports the version it got.
PROJECT_PACKAGES = ("hyperframes", "gsap")
PACKAGE_TAG = "latest"

# HyperFrames declares `engines.node >= 22.19.0`.
NODE_MINIMUM_VERSION = (22, 19, 0)
NODE_INSTALL_MAJOR = "24"

# Keep every HyperFrames call local: no usage beacons, no update checks.
HYPERFRAMES_PRIVATE_ENVIRONMENT = {
    "DO_NOT_TRACK": "1",
    "HYPERFRAMES_NO_TELEMETRY": "1",
    "HYPERFRAMES_NO_UPDATE_CHECK": "1",
}

# Cursor timing, in milliseconds (see references/hyperframes-cursor.md).
DEFAULT_MOVE_MS = 300
DEFAULT_DWELL_MS = 150
PRESS_MS = 120

# Cursor arrow side, as a share of the video's short side (minimum in px).
ARROW_SIZE_RATIO = 0.08
ARROW_MINIMUM_PX = 24

# Paths inside a generated HyperFrames project.
PROJECT_VIDEO_PATH = "assets/base.mp4"
PROJECT_GSAP_PATH = "assets/vendor/gsap.min.js"
GSAP_PACKAGE_FILE = "node_modules/gsap/dist/gsap.min.js"
PROJECT_CURSOR_PATH = "compositions/demo-cursor.html"

# Reusable component shipped by the skill, relative to the skill folder.
CURSOR_COMPONENT_PATH = "assets/hyperframes/demo-cursor.html"

# Final delivery encode (scripts/finish_demo.py): H.264 tried from the smallest file
# (highest CRF) to the largest, keeping the first one whose worst tile still matches
# the source. Tiles are twice the cursor, so a smeared cursor drags its tile's SSIM
# down instead of vanishing in the full-frame average. GitHub accepts videos up to
# 10 MB on free plans and 100 MB on paid ones.
DELIVERY_CRF_LADDER = (28, 26, 24, 22, 20, 18)
DELIVERY_PRESET = "slow"
# 0.975 accepts a slightly soft cursor edge as long as text and controls stay
# readable: on a real emulator demo it picks CRF 28 (-56% against CRF 18).
DELIVERY_MINIMUM_SSIM = 0.975
SSIM_TILE_RATIO = 2 * ARROW_SIZE_RATIO
# SSIM is measured on frames shrunk to about the size GitHub shows them (a phone
# demo plays some 400-540 px wide in a PR). At that size compression grain nobody
# sees stops failing the check, while a smeared cursor still shows.
SSIM_VIEW_SCALE = 0.5
SSIM_TILE_MINIMUM_PX = 64
GITHUB_VIDEO_LIMIT_MB = 10

# Work folder of each edited demo (scripts/demo_workspace.py): one folder per source
# video under the user's Documents, and one file per stage named `<name>-<STAGE>.<ext>`.
WORKSPACE_PARENT_NAME = "Demos Android"
WORKSPACE_DIR_ENVIRONMENT = "DEMO_RECORDINGS_DIR"
STAGE_ORIGINAL = "ORIGINAL"
STAGE_CUT = "RECORTE"
STAGE_CURSOR = "CURSOR"
STAGE_FINAL = "FINAL"
STAGES = (STAGE_ORIGINAL, STAGE_CUT, STAGE_CURSOR, STAGE_FINAL)
TIMELINE_FILE_NAME = "timeline.json"
HYPERFRAMES_PROJECT_DIR_NAME = "cursor-hyperframes"
