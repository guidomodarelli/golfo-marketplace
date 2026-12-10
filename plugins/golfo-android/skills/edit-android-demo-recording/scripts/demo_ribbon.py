"""Diagonal ribbon for the top-right corner of a finished demo: MOCK or E2E REAL.

Under the label, toward the corner, a smaller line carries the short commit of the app
the demo shows (`demo_commit.py`), so the video itself says what it was verified against.

The mock ribbon is striped and the real one is solid, so they tell apart without
color too. The band is translucent so the screen under the corner stays visible; the
label stays opaque and carries a thin outline, so it reads over any background. This module only builds the FFmpeg filter; `finish_demo.py` stamps it in
the same encode that compresses the delivery.
"""

import math
import shutil
import subprocess
from pathlib import Path

# Raise it by one every time the ribbon's look changes (colors, opacity, thickness,
# label). finish_demo.py writes it in the delivery and verify_demo.py rejects a delivery
# stamped by an older one. 1: opaque band; 2: translucent band (BAND_OPACITY);
# 3: commit line beside the label.
RIBBON_VERSION = 3

RIBBON_STYLES = {
    "mock": {"label": "MOCK", "band": (245, 158, 11), "stripe": (252, 211, 77),
             "text": "0x1C1917", "outline": "0xFFFFFF@0.85"},
    "e2e": {"label": "E2E REAL", "band": (29, 78, 216), "stripe": None,
            "text": "0xFFFFFF", "outline": "0x0B1B4A@0.9"},
}
BAND_THICKNESS_RATIO = 0.10
BAND_MINIMUM_THICKNESS = 18
BAND_OPACITY = 0.65
# The label keeps the size it had on the old 7 % band (0.07 * 0.56 of the short side):
# the thicker band only adds room around it.
TEXT_SIZE_RATIO = 0.0392
TEXT_MINIMUM_SIZE = 10
# The commit line is smaller than the label and sits toward the corner, where the band
# is shorter: a 7-character hash fits there. The gap separates both lines.
COMMIT_TEXT_SIZE_RATIO = 0.025
COMMIT_TEXT_MINIMUM_SIZE = 8
LINE_GAP_RATIO = 0.006
# Share of the font size that capitals and digits take, to center the two lines.
CAP_HEIGHT_RATIO = 0.74
TEXT_OUTLINE_WIDTH = 2
CORNER_DISTANCE_RATIO = 0.1
STRIPE_PERIOD_RATIO = 0.5

BOLD_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)


def find_bold_font():
    """A bold sans-serif font file: fontconfig's match first, then known system paths."""
    if shutil.which("fc-match"):
        completed = subprocess.run(["fc-match", "-f", "%{file}", "Sans:style=Bold"],
                                   capture_output=True, text=True)
        if completed.returncode == 0 and Path(completed.stdout.strip()).is_file():
            return completed.stdout.strip()
    for candidate in BOLD_FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    raise ValueError("No bold font found for the ribbon text: pass --font <file.ttf>")


def escape_filter_value(value):
    """Escape a value for an FFmpeg filter option inside single quotes."""
    return value.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def ribbon_geometry(width, height):
    short_side = min(width, height)
    thickness = max(BAND_MINIMUM_THICKNESS, round(short_side * BAND_THICKNESS_RATIO))
    thickness += thickness % 2
    corner = round(short_side * CORNER_DISTANCE_RATIO)
    # The band's center sits `corner` px from the top and right edges; each half reaches
    # past both edges by a thickness, so the frame cuts both ends.
    length = math.ceil(2 * (corner * math.sqrt(2) + thickness))
    length += length % 2
    rotated = math.ceil((length + thickness) / math.sqrt(2))
    rotated += rotated % 2
    return {
        "length": length,
        "thickness": thickness,
        "rotated": rotated,
        "x": width - corner - rotated // 2,
        "y": corner - rotated // 2,
        "font_size": max(TEXT_MINIMUM_SIZE, round(short_side * TEXT_SIZE_RATIO)),
        "commit_font_size": max(COMMIT_TEXT_MINIMUM_SIZE, round(short_side * COMMIT_TEXT_SIZE_RATIO)),
        "line_gap": max(1, round(short_side * LINE_GAP_RATIO)),
    }


def line_offsets(geometry):
    """Vertical shift, in band pixels, of the label and the commit line from the band's
    center when both are drawn: the pair stays centered, commit on top (the band's top
    edge faces the corner once rotated)."""
    label = geometry["font_size"] * CAP_HEIGHT_RATIO
    commit = geometry["commit_font_size"] * CAP_HEIGHT_RATIO
    gap = geometry["line_gap"]
    return {"label": round((commit + gap) / 2), "commit": -round((label + gap) / 2)}


def drawtext(font_file, text, size, color, outline, shift):
    return (f"drawtext=fontfile='{escape_filter_value(font_file)}':text='{escape_filter_value(text)}'"
            f":fontsize={size}:fontcolor={color}"
            f":borderw={TEXT_OUTLINE_WIDTH}:bordercolor={outline}"
            f":x=(w-text_w)/2:y=(h-text_h)/2{shift:+d}")


def ribbon_filter(mode, width, height, font_file, fps=30, source="[0:v]", output="[video]",
                  commit=None):
    """Filter graph that overlays the ribbon on the `source` pad and outputs `output`.
    `commit` (the visible commit label) adds its line beside the mode's label."""
    style = RIBBON_STYLES[mode]
    geometry = ribbon_geometry(width, height)
    red, green, blue = style["band"]
    band = (f"color=c=0x{red:02X}{green:02X}{blue:02X}:s={geometry['length']}x"
            f"{geometry['thickness']}:r={fps},format=rgba")
    alpha = round(BAND_OPACITY * 255)
    if style["stripe"]:
        period = max(6, round(geometry["thickness"] * STRIPE_PERIOD_RATIO))
        stripe = style["stripe"]
        condition = f"lt(mod(X+Y\\,{period})\\,{period / 2})"
        band += (",geq="
                 + ":".join(f"{channel}='if({condition}\\,{value}\\,{light})'"
                            for channel, value, light in zip("rgb", style["band"], stripe))
                 + f":a={alpha}")
    else:
        band += f",colorchannelmixer=aa={BAND_OPACITY}"
    # drawtext paints the label opaque over the translucent band.
    offsets = line_offsets(geometry) if commit else {"label": 0}
    text = drawtext(font_file, style["label"], geometry["font_size"], style["text"],
                    style["outline"], offsets["label"])
    if commit:
        text += "," + drawtext(font_file, commit, geometry["commit_font_size"], style["text"],
                               style["outline"], offsets["commit"])
    rotate = (f"rotate=a=PI/4:c=none:ow={geometry['rotated']}"
              f":oh={geometry['rotated']}")
    return (f"{band},{text},{rotate}[ribbon];"
            f"{source}[ribbon]overlay=x={geometry['x']}:y={geometry['y']}:shortest=1"
            f":format=auto,format=yuv420p{output}")
