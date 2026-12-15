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
DEFAULT_MOVE_MS = 220
DEFAULT_DWELL_MS = 80
PRESS_MS = 120

# Still time of the cursor before each move, checked by compile_timeline.py. A long
# wait before the arrow moves makes the demo look slow: the first move starts once the
# arrow has been seen (MIN), and no move waits longer than MAX after the previous press
# (or the start of the video). A click may raise its own limit with `max_idle_ms` when
# the user wants reading time before the arrow moves.
CURSOR_FIRST_IDLE_MIN_MS = 300
CURSOR_IDLE_MAX_MS = 400
CURSOR_READING_OVERLAP_MS = 700

# Cursor arrow side, as a share of the video's short side (minimum in px).
ARROW_SIZE_RATIO = 0.08
ARROW_MINIMUM_PX = 24

# Paths inside a generated HyperFrames project.
PROJECT_VIDEO_PATH = "assets/base.mp4"
PROJECT_GSAP_PATH = "assets/vendor/gsap.min.js"
GSAP_PACKAGE_FILE = "node_modules/gsap/dist/gsap.min.js"
PROJECT_CURSOR_PATH = "compositions/demo-cursor.html"

# Reusable components shipped by the skill, relative to the skill folder.
CURSOR_COMPONENT_PATH = "assets/hyperframes/demo-cursor.html"
TITLE_COMPONENT_PATH = "assets/hyperframes/demo-title.html"
PROJECT_TITLE_PATH = "compositions/demo-title.html"

# Title card rendered with HyperFrames and joined before the demo by finish_demo.py
# (scripts/title_card.py). It stays on screen long enough to read the title at about
# TITLE_READING_WORDS_PER_SECOND after a short entrance, never shorter than MIN nor
# longer than MAX, so it presents the demo without delaying it.
TITLE_MIN_SECONDS = 2.5
TITLE_MAX_SECONDS = 5.0
TITLE_BASE_SECONDS = 1.2
TITLE_READING_WORDS_PER_SECOND = 4
TITLE_MAX_CHARACTERS = 90
SUBTITLE_MAX_CHARACTERS = 120
TITLE_RENDER_QUALITY = "delivery"

# Commit of the app the demo shows (scripts/demo_commit.py): on the ribbon, in the
# provenance mark, in the title card and in the delivery's file name.
COMMIT_SHORT_LENGTH = 7
COMMIT_DIRTY_LABEL_SUFFIX = "*"
COMMIT_DIRTY_FILE_SUFFIX = "-dirty"
NO_COMMIT = "none"

# Final delivery encode (scripts/finish_demo.py): H.264 tried from the smallest file
# (highest CRF) to the largest, keeping the first one whose worst tile still matches
# the source. Tiles are twice the cursor, so a smeared cursor drags its tile's SSIM
# down instead of vanishing in the full-frame average. GitHub accepts videos up to
# 10 MB on free plans and 100 MB on paid ones.
DELIVERY_CRF_LADDER = (28, 26, 24, 22, 20, 18)
DELIVERY_PRESET = "slow"
# Measured inside DELIVERY_BOX against the scaled, uncompressed frames. 0.95
# accepts a slightly soft cursor edge as long as text and controls stay readable:
# on a real emulator demo scaled to 450x1000 it picks CRF 28 (worst tile 0.956,
# about 120 KB, against 766 KB at full size and CRF 18), the option the user chose.
DELIVERY_MINIMUM_SSIM = 0.95
SSIM_TILE_RATIO = 2 * ARROW_SIZE_RATIO
# GitHub renders an attached video with `style="max-height:640px"`, no wider than
# the comment column (about 880 CSS px on a PR, 1760 device pixels on a retina
# screen). The delivery is scaled down to fit DELIVERY_BOX whatever its orientation,
# and SSIM is measured at that size: grain nobody sees there does not force a
# heavier file, a smeared cursor still shows. Nothing is ever scaled up. The height
# (1000) puts a portrait phone demo at 450 px wide, like the "mobile" size of
# Slingsite, which the user compared and chose; a landscape demo keeps up to 1760.
DELIVERY_BOX = (1760, 1000)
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
STAGES_DIR = "stages"
PROJECTS_DIR = "projects"
FINALS_DIR = "00-FINALS"
ARCHIVE_DIR = "previous"
COMPILED_FILE_NAME = "compilado.json"
TIMELINE_FILE_NAME = "timeline.json"
HYPERFRAMES_PROJECT_DIR_NAME = "cursor-hyperframes"
TITLE_PROJECT_DIR_NAME = "titulo-hyperframes"

# Takes recorded by the agent itself with ADB (scripts/record_demo.py). The take is
# written on the device, pulled into the work folder of the demo and then deleted from
# the device. Recent `screenrecord` builds accept `--time-limit 0` (no limit; Android 15
# says so in its --help); older ones stop on their own at 180 s, their maximum, so a
# longer demo goes there in one take per case.
ADB_ENVIRONMENT = "ADB"
# Official Android SDK Platform-Tools (adb), installed by ensure_tools.py --record.
PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-{system}.zip"
RECORDING_TIME_LIMIT_SECONDS = 180
RECORDING_NO_LIMIT_HELP_MARK = "Set to 0"
RECORDING_BIT_RATE = 8_000_000
RECORDING_REMOTE_DIR = "/sdcard"
RECORDING_REMOTE_PREFIX = "golfo-demo-"
RECORDING_STATE_DIR_NAME = ".grabando"
RECORDING_START_TIMEOUT_SECONDS = 10
RECORDING_STOP_TIMEOUT_SECONDS = 20

# Provenance mark that finish_demo.py writes in the delivery and verify_demo.py reads.
# `comment` is a standard MP4 tag: it survives the container without extra flags and any
# tool shows it (ffprobe, mediainfo, exiftool). The value is
# `golfo-demo skill=<metadata.version> ribbon=<mock|e2e|none> ribbon_version=<RIBBON_VERSION>
# commit=<short hash|none> dirty=<true|false> title_seconds=<seconds, 0 without a title card>
# title=<percent-encoded title>`.
PROVENANCE_METADATA_KEY = "comment"
PROVENANCE_PREFIX = "golfo-demo"
SKILL_NAME = "edit-android-demo-recording"

# Latest published version of this skill, to warn about an outdated install
# (ensure_tools.py). The environment variable swaps the URL, for tests and mirrors.
SKILL_REMOTE_URL = ("https://raw.githubusercontent.com/guidomodarelli/golfo-marketplace/main/"
                    "plugins/golfo-android/skills/edit-android-demo-recording/SKILL.md")
SKILL_REMOTE_URL_ENVIRONMENT = "GOLFO_SKILL_REMOTE_URL"
SKILL_REMOTE_TIMEOUT_SECONDS = 4
# Any non-empty value skips the comparison with the published version (and the network):
# repository CI, which runs from a checkout, must not depend on the moving remote version.
SKILL_VERSION_CHECK_SKIP_ENVIRONMENT = "GOLFO_SKILL_SKIP_VERSION_CHECK"

# Checks of verify_demo.py. Sample points sit on the ribbon band, beside its label, as
# fractions of the video's short side: along the band's axis and across it, far enough
# from the axis to miss the label and the commit line, inside the half thickness (0.05).
VERIFY_SAMPLE_FRAMES = (0.15, 0.5, 0.85)
VERIFY_ALONG_RATIOS = (-0.08, -0.04, 0.0, 0.04, 0.08)
# The label sits away from the corner and the commit line toward it, together within
# about +-0.03 across the axis, so the samples sit at +-0.04 (half thickness 0.05).
VERIFY_ACROSS_RATIOS = (-0.04, 0.04)
# Reference points on the screen beside the band, just outside its half thickness (0.05):
# without the pre-finish video they show whether the band is told apart from the screen.
VERIFY_OUTSIDE_ACROSS_RATIOS = (-0.075, 0.075)
VERIFY_MINIMUM_SAMPLES = 10
# yuv420p shares chroma between 2x2 pixels and H.264 adds noise: colors come back a few
# levels off. Same tolerance as the ribbon tests.
VERIFY_COLOR_TOLERANCE = 14
# A translucent band over a screen is this far (in the worst channel) from its pure
# color; an opaque band is within the tolerance of it.
VERIFY_OPAQUE_DEVIATION = 18
VERIFY_BLEND_MATCH_SHARE = 0.75
# A delivery with a title card lasts the source plus the card: one frame of slack.
VERIFY_DURATION_TOLERANCE_SECONDS = 0.1
EXIT_INVALID_DELIVERY = 1

# Minimum exposure of stable content in the shared technical/product video.
READING_MS = {"screen": 1600, "option": 1800, "selection": 800, "result": 2500}
OPTION_DWELL_MS = 450
