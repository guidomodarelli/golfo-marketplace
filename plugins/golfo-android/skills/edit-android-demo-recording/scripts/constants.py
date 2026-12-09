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

# Paths inside a generated HyperFrames project.
PROJECT_VIDEO_PATH = "assets/base.mp4"
PROJECT_GSAP_PATH = "assets/vendor/gsap.min.js"
GSAP_PACKAGE_FILE = "node_modules/gsap/dist/gsap.min.js"
PROJECT_CURSOR_PATH = "compositions/demo-cursor.html"

# Reusable component shipped by the skill, relative to the skill folder.
CURSOR_COMPONENT_PATH = "assets/hyperframes/demo-cursor.html"
