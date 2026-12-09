"""Last stage of a demo: stamp the ribbon and compress for GitHub in a single encode.

Every encode loses a little quality, so the ribbon and the compression share one. The
script searches H.264 qualities (`DELIVERY_CRF_LADDER`) and keeps the smallest encode that fits under `--max-mb` and whose worst tile, measured with
SSIM against the source with the same ribbon, reaches `DELIVERY_MINIMUM_SSIM`. SSIM
runs on every tile of every frame, each tile twice the cursor: compression smears
small fast things first (the moving cursor, scrolling text), and a full-frame score
would hide them behind the still parts of the screen.

The delivery is first scaled down to fit `DELIVERY_BOX` (450 px wide for a portrait
phone demo, up to 1760 for a landscape one), whatever its orientation (never scaled up;
`--keep-size` skips it), and the ribbon is drawn at that size. SSIM is measured inside
the same box, so grain nobody sees there does not force a heavier file.

The delivery carries a provenance mark in its `comment` tag (skill version, ribbon and
ribbon version) that `verify_demo.py` checks before the demo is handed over.

Usage: finish_demo.py <input> <output> --ribbon mock|e2e|none [--keep-size]
       [--max-mb 10] [--font <file.ttf>]
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from constants import (
    DELIVERY_CRF_LADDER,
    DELIVERY_MINIMUM_SSIM,
    DELIVERY_PRESET,
    GITHUB_VIDEO_LIMIT_MB,
    PROVENANCE_METADATA_KEY,
    SSIM_TILE_MINIMUM_PX,
    DELIVERY_BOX,
    SSIM_TILE_RATIO,
)
from demo_ribbon import (
    RIBBON_STYLES,
    RIBBON_VERSION,
    escape_filter_value,
    find_bold_font,
    ribbon_filter,
)
from skill_version import installed_skill_version, provenance_mark

NO_RIBBON = "none"
BYTES_PER_MB = 1024 * 1024
FRAME_SSIM_PATTERN = re.compile(r"All:([0-9.]+|inf)")


def video_stream(video):
    """Width, height and rounded frame rate of the first video stream."""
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


def fit_box(width, height, box=DELIVERY_BOX):
    """Even frame size scaled down to fit `box` (max width, max height), keeping the
    aspect ratio; a frame that already fits (or `box` None) keeps its size."""
    if box is None:
        return width, height
    scale = min(1, box[0] / width, box[1] / height)
    if scale == 1:
        return width, height
    return max(2, round(width * scale) & ~1), max(2, round(height * scale) & ~1)


def delivery_filter(ribbon, width, height, font_file, fps, source="[0:v]", output="[video]",
                    source_size=None):
    """Filter graph from `source` to `output` at `width`x`height`: scaled down from
    `source_size` when it differs, then the ribbon or only the pixel format."""
    prefix = ""
    if source_size and tuple(source_size) != (width, height):
        scaled = f"[scaled{output.strip('[]')}]"
        prefix = f"{source}scale={width}:{height}:flags=lanczos{scaled};"
        source = scaled
    if ribbon == NO_RIBBON:
        return f"{prefix}{source}format=yuv420p{output}"
    return prefix + ribbon_filter(ribbon, width, height, font_file, fps, source, output)


def encode(source, output, graph, crf, provenance=None):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(source),
               "-filter_complex", graph, "-map", "[video]", "-map", "0:a?", "-c:a", "copy",
               "-c:v", "libx264", "-crf", str(crf), "-preset", DELIVERY_PRESET,
               "-movflags", "+faststart"]
    if provenance:
        command += ["-metadata", f"{PROVENANCE_METADATA_KEY}={provenance}"]
    command.append(str(output))
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise ValueError(f"FFmpeg could not encode {source} at CRF {crf}: "
                         f"{completed.stderr.strip()[-400:]}")


def tile_boxes(width, height):
    """Even-sized tiles covering the frame; the last row and column sit on the edges."""
    side = max(SSIM_TILE_MINIMUM_PX, round(min(width, height) * SSIM_TILE_RATIO))
    tile_width, tile_height = min(side, width) & ~1, min(side, height) & ~1

    def starts(total, size):
        positions = list(range(0, total - size + 1, size))
        if positions[-1] + size < total:
            positions.append((total - size) & ~1)
        return positions

    return [(x, y, tile_width, tile_height)
            for y in starts(height, tile_height) for x in starts(width, tile_width)]


def view_size(width, height):
    """Frame size the SSIM check measures: no larger than the delivery box."""
    return fit_box(width, height, DELIVERY_BOX)


def worst_tile_ssim(encoded, source, reference_graph, width, height):
    """Lowest SSIM of any tile in any frame of `encoded` (`width`x`height`) against the
    reference, both shrunk to the viewing size when they are wider."""
    view_width, view_height = view_size(width, height)
    shrink = ("null" if (view_width, view_height) == (width, height)
              else f"scale={view_width}:{view_height}:flags=area")
    boxes = tile_boxes(view_width, view_height)
    count = len(boxes)
    with tempfile.TemporaryDirectory() as directory:
        stats = [Path(directory) / f"tile-{index}.log" for index in range(count)]
        graph = [reference_graph,
                 f"[0:v]format=yuv420p,{shrink},split={count}" + "".join(f"[e{i}]" for i in range(count)),
                 f"[reference]{shrink},split={count}" + "".join(f"[r{i}]" for i in range(count))]
        for index, (x, y, tile_width, tile_height) in enumerate(boxes):
            crop = f"crop={tile_width}:{tile_height}:{x}:{y}"
            graph.append(f"[e{index}]{crop}[ce{index}];[r{index}]{crop}[cr{index}];"
                         f"[ce{index}][cr{index}]ssim=stats_file='{escape_filter_value(stats[index].as_posix())}'")
        command = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(encoded), "-i", str(source),
                   "-filter_complex", ";".join(graph), "-f", "null", "-"]
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            raise ValueError(f"FFmpeg could not measure SSIM of {encoded}: "
                             f"{completed.stderr.strip()[-400:]}")
        values = [1.0 if value == "inf" else float(value)
                  for log in stats for value in FRAME_SSIM_PATTERN.findall(log.read_text())]
    if not values:
        raise ValueError(f"FFmpeg reported no SSIM frames for {encoded}")
    return min(values)


def finish(source, output, ribbon, max_mb=GITHUB_VIDEO_LIMIT_MB, font_file=None,
           crf_ladder=DELIVERY_CRF_LADDER, minimum_ssim=DELIVERY_MINIMUM_SSIM,
           box=DELIVERY_BOX):
    """Encode the delivery and return `{crf, ssim, megabytes, width, height}` of the
    encode kept. `box` None keeps the source size."""
    source_width, source_height, fps = video_stream(source)
    width, height = fit_box(source_width, source_height, box)
    font = None if ribbon == NO_RIBBON else (font_file or find_bold_font())
    source_size = (source_width, source_height)
    graph = delivery_filter(ribbon, width, height, font, fps, source_size=source_size)
    reference_graph = delivery_filter(ribbon, width, height, font, fps, "[1:v]", "[reference]",
                                      source_size=source_size)
    provenance = provenance_mark(ribbon, RIBBON_VERSION, installed_skill_version())
    limit = max_mb * BYTES_PER_MB
    ladder = sorted(crf_ladder, reverse=True)  # smallest file first
    attempts = {}
    with tempfile.TemporaryDirectory() as directory:

        def measure(crf):
            candidate = Path(directory) / f"crf-{crf}{output.suffix or '.mp4'}"
            encode(source, candidate, graph, crf, provenance)
            ssim = worst_tile_ssim(candidate, source, reference_graph, width, height)
            attempts[crf] = (candidate, ssim, candidate.stat().st_size)
            return ssim >= minimum_ssim

        # SSIM rises as CRF falls, so a binary search finds the highest CRF that passes
        # with about log2(len(ladder)) encodes instead of one per step.
        low, high = 0, len(ladder) - 1
        passing = None
        while low <= high:
            middle = (low + high) // 2
            if measure(ladder[middle]):
                passing, high = middle, middle - 1
            else:
                low = middle + 1
        if passing is not None:
            candidate, ssim, size = attempts[ladder[passing]]
            if size <= limit:
                output.write_bytes(candidate.read_bytes())
                return {"crf": ladder[passing], "ssim": ssim, "megabytes": size / BYTES_PER_MB,
                        "width": width, "height": height}
    tried = "; ".join(f"CRF {crf}: SSIM {ssim:.4f}, {size / BYTES_PER_MB:.1f} MB"
                      for crf, (_, ssim, size) in sorted(attempts.items(), reverse=True))
    raise ValueError(f"No encode of {source} keeps the worst tile at SSIM >= {minimum_ssim} "
                     f"under {max_mb} MB ({tried}). Shorten the demo "
                     f"or raise --max-mb (100 on paid GitHub plans).")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help="edited demo video")
    parser.add_argument("output", type=Path, help="compressed delivery")
    parser.add_argument("--ribbon", choices=[*sorted(RIBBON_STYLES), NO_RIBBON], required=True,
                        help="mock: the demo uses mocks; e2e: the real end-to-end flow; "
                             "none: no ribbon")
    parser.add_argument("--max-mb", type=float, default=GITHUB_VIDEO_LIMIT_MB,
                        help=f"size limit in MB (default {GITHUB_VIDEO_LIMIT_MB}, GitHub free plans)")
    parser.add_argument("--keep-size", action="store_true",
                        help="keep the source size instead of fitting it to the "
                             f"{DELIVERY_BOX[0]}x{DELIVERY_BOX[1]} px delivery box")
    parser.add_argument("--font", help="bold font file for the ribbon label")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("write the delivery to a new file; the input stays as it is")
    if args.max_mb <= 0:
        parser.error("--max-mb must be greater than zero")
    try:
        result = finish(args.input, args.output, args.ribbon, args.max_mb, args.font,
                        box=None if args.keep_size else DELIVERY_BOX)
    except ValueError as error:
        print(f"finish_demo: {error}", file=sys.stderr)
        return 1
    print(f"Delivery ready: {args.output} ({result['width']}x{result['height']}, "
          f"ribbon {args.ribbon}, CRF {result['crf']}, "
          f"worst-tile SSIM {result['ssim']:.4f}, {result['megabytes']:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
