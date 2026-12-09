"""Stamp a diagonal ribbon on the top-right corner of a finished demo: MOCK or E2E REAL.

The mock ribbon is striped and the real one is solid, so they tell apart without
color too. Only FFmpeg is needed, so it works on any delivery, with or without cursor.

Usage: demo_ribbon.py <input> <output> --mode mock|e2e [--font <file.ttf>]
"""

import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

RIBBON_STYLES = {
    "mock": {"label": "MOCK", "band": (245, 158, 11), "stripe": (252, 211, 77),
             "text": "0x1C1917", "box": "0xF59E0B"},
    "e2e": {"label": "E2E REAL", "band": (29, 78, 216), "stripe": None,
            "text": "0xFFFFFF", "box": None},
}
BAND_THICKNESS_RATIO = 0.05
BAND_MINIMUM_THICKNESS = 18
TEXT_SIZE_RATIO = 0.56
CORNER_DISTANCE_RATIO = 0.17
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
        "font_size": max(10, round(thickness * TEXT_SIZE_RATIO)),
    }


def ribbon_filter(mode, width, height, font_file, fps=30):
    """Filter graph that overlays the ribbon on `[0:v]` and outputs `[video]`."""
    style = RIBBON_STYLES[mode]
    geometry = ribbon_geometry(width, height)
    red, green, blue = style["band"]
    band = (f"color=c=0x{red:02X}{green:02X}{blue:02X}:s={geometry['length']}x"
            f"{geometry['thickness']}:r={fps}")
    if style["stripe"]:
        period = max(6, round(geometry["thickness"] * STRIPE_PERIOD_RATIO))
        stripe = style["stripe"]
        condition = f"lt(mod(X+Y\\,{period})\\,{period / 2})"
        band += (",format=rgb24,geq="
                 + ":".join(f"{channel}='if({condition}\\,{value}\\,{light})'"
                            for channel, value, light in zip("rgb", style["band"], stripe)))
    text = (f"drawtext=fontfile='{escape_filter_value(font_file)}':text='{style['label']}'"
            f":fontsize={geometry['font_size']}:fontcolor={style['text']}"
            f":x=(w-text_w)/2:y=(h-text_h)/2")
    if style["box"]:
        text += f":box=1:boxcolor={style['box']}:boxborderw={max(2, geometry['thickness'] // 6)}"
    rotate = (f"format=rgba,rotate=a=PI/4:c=none:ow={geometry['rotated']}"
              f":oh={geometry['rotated']}")
    return (f"{band},{text},{rotate}[ribbon];"
            f"[0:v][ribbon]overlay=x={geometry['x']}:y={geometry['y']}:shortest=1"
            f":format=auto,format=yuv420p[video]")


def video_stream(video):
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(video)]
    try:
        width, height, rate = subprocess.run(command, capture_output=True, text=True,
                                             check=True).stdout.strip().split(",")
    except FileNotFoundError as error:
        raise ValueError("ffprobe is not installed: run scripts/ensure_tools.py") from error
    except (subprocess.CalledProcessError, ValueError) as error:
        raise ValueError(f"Cannot read the video stream of {video} with ffprobe") from error
    numerator, _, denominator = rate.partition("/")
    return int(width), int(height), round(int(numerator) / int(denominator or 1))


def stamp(source, output, mode, font_file=None):
    width, height, fps = video_stream(source)
    graph = ribbon_filter(mode, width, height, font_file or find_bold_font(), fps)
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(source),
               "-filter_complex", graph, "-map", "[video]", "-map", "0:a?", "-c:a", "copy",
               "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-movflags", "+faststart",
               str(output)]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise ValueError(f"FFmpeg could not stamp the ribbon on {source}: "
                         f"{completed.stderr.strip()[-400:]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help="finished demo video")
    parser.add_argument("output", type=Path, help="video with the ribbon")
    parser.add_argument("--mode", choices=sorted(RIBBON_STYLES), required=True,
                        help="mock: the demo uses mocks; e2e: the real end-to-end flow")
    parser.add_argument("--font", help="bold font file for the label")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("write the ribbon to a new file; the input stays as it is")
    try:
        stamp(args.input, args.output, args.mode, args.font)
    except ValueError as error:
        parser.error(str(error))
    print(f"Ribbon {RIBBON_STYLES[args.mode]['label']} stamped: {args.output}")


if __name__ == "__main__":
    sys.exit(main())
