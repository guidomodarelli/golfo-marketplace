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

The commit of the app (`--repo`, the current folder by default; `--no-commit` when the
demo has none) goes on the ribbon, in the provenance mark and in the file name: the
delivery is written as `<output stem>-<commit>` (`-<commit>-dirty` with uncommitted
changes), so the demo says which commit it was verified against.

`--title` renders the title card with HyperFrames (`title_card.py`, in `--title-project`)
and joins it before the demo in this same encode; `--no-title` delivers without one.

The delivery carries a provenance mark in its `comment` tag (skill version, ribbon,
ribbon version, commit and title card) that `verify_demo.py` checks before the demo is
handed over and `demo_provenance.py` reads to tell whether it went stale.

Usage: finish_demo.py <input> <output> --ribbon mock|e2e|none
       (--title "..." [--subtitle "..."] --title-project <folder> | --no-title)
       [--repo <app checkout> | --no-commit] [--finals <directory>] [--keep-size] [--max-mb 10] [--font <file.ttf>]
"""

import argparse
import shutil
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from constants import (
    ARCHIVE_DIR, FINALS_DIR, STAGES_DIR, PROJECTS_DIR, STAGE_FINAL, COMMIT_SHORT_LENGTH, COMMIT_DIRTY_FILE_SUFFIX,
    NO_COMMIT,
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
from demo_commit import commit_label, resolve_commit, stamped_path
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
                    source_size=None, commit=None, title=None):
    """Filter graph from `source` to `output` at `width`x`height`: the `title` pad (a card
    of `source_size`) joined before it, scaled down from `source_size` when it differs,
    then the ribbon (with the `commit` label) or only the pixel format."""
    prefix = ""
    if title:
        name = output.strip("[]")
        prefix = (f"{title}fps={fps},setsar=1,format=yuv420p[title{name}];"
                  f"{source}setsar=1,format=yuv420p[demo{name}];"
                  f"[title{name}][demo{name}]concat=n=2:v=1:a=0[joined{name}];")
        source = f"[joined{name}]"
    if source_size and tuple(source_size) != (width, height):
        scaled = f"[scaled{output.strip('[]')}]"
        prefix += f"{source}scale={width}:{height}:flags=lanczos{scaled};"
        source = scaled
    if ribbon == NO_RIBBON:
        return f"{prefix}{source}format=yuv420p{output}"
    return prefix + ribbon_filter(ribbon, width, height, font_file, fps, source, output, commit)


def input_arguments(videos):
    return [argument for video in videos for argument in ("-i", str(video))]


def encode(source, output, graph, crf, provenance=None, title_card=None):
    """Encode `source` (input 0) and the optional `title_card` (input 1) through `graph`.
    The source's audio is copied on purpose: a demo must reach this step without it,
    and `verify_demo.py` fails the delivery that still has it."""
    inputs = [source, *([title_card] if title_card else [])]
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y", *input_arguments(inputs),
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


def worst_tile_ssim(encoded, source, reference_graph, width, height, title_card=None):
    """Lowest SSIM of any tile in any frame of `encoded` (`width`x`height`) against the
    reference built from `source` (input 1) and `title_card` (input 2), both shrunk to the
    viewing size when they are wider."""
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
        inputs = [encoded, source, *([title_card] if title_card else [])]
        command = ["ffmpeg", "-v", "error", "-nostdin", *input_arguments(inputs),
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


def publish(candidate, requested, output, source, finals):
    """Archive only this case's finals after the new encode passes quality checks."""
    marker = f"-{STAGE_FINAL}"
    case = requested.stem.removesuffix(marker)
    previous = [output] if output.is_file() else []
    if requested.stem.endswith(marker):
        pattern = re.compile(re.escape(requested.stem)
                             + rf"(?:-[0-9a-f]{{{COMMIT_SHORT_LENGTH},}}(?:{COMMIT_DIRTY_FILE_SUFFIX})?)?"
                             + re.escape(output.suffix))
        previous = [path for path in output.parent.iterdir()
                    if pattern.fullmatch(path.name) and path.is_file()]
    folder = output.absolute().parent
    shared = folder.parent / FINALS_DIR
    if (finals is None and requested.stem.endswith(marker) and folder.name == case
            and (folder / STAGES_DIR).is_dir() and (folder / PROJECTS_DIR).is_dir()
            and shared.is_dir() and not shared.is_symlink()):
        finals = shared
    protected = Path(source).resolve()
    if any(path.resolve() == protected for path in previous):
        raise ValueError(f"Cannot archive the source video {source}")
    if finals is not None:
        copy = Path(finals) / f"{case}{output.suffix}"
        if copy.resolve() in (protected, output.resolve()):
            raise ValueError(f"Final copy conflicts with input or output: {copy}")
        copy.parent.mkdir(parents=True, exist_ok=True)
    for path in previous:
        archive = path.parent / ARCHIVE_DIR
        if archive.is_symlink():
            raise ValueError(f"Cannot archive through symbolic link {archive}")
        archive.mkdir(exist_ok=True)
        destination = archive / path.name
        counter = 2
        while destination.exists() or destination.is_symlink():
            destination = archive / f"{path.stem}-{counter}{path.suffix}"
            counter += 1
        path.rename(destination)
    candidate.replace(output)
    if finals is not None:
        with tempfile.TemporaryDirectory(dir=copy.parent) as directory:
            staged = Path(directory) / copy.name
            shutil.copy2(output, staged)
            staged.replace(copy)


def finish(source, output, ribbon, max_mb=GITHUB_VIDEO_LIMIT_MB, font_file=None,
           crf_ladder=DELIVERY_CRF_LADDER, minimum_ssim=DELIVERY_MINIMUM_SSIM,
           box=DELIVERY_BOX, commit_info=None, title=None, subtitle="", title_project=None, finals=None):
    """Encode the delivery and return `{output, crf, ssim, megabytes, width, height,
    commit, title_seconds}` of the encode kept. `box` None keeps the source size;
    `commit_info` (from `demo_commit.resolve_commit`) stamps the commit and renames the
    output; `title` renders the title card in `title_project` and joins it first."""
    source_width, source_height, fps = video_stream(source)
    width, height = fit_box(source_width, source_height, box)
    font = None if ribbon == NO_RIBBON else (font_file or find_bold_font())
    source_size = (source_width, source_height)
    commit = commit_label(commit_info)
    requested = Path(output)
    output = stamped_path(requested, commit_info)
    if Path(output).resolve() == Path(source).resolve():
        raise ValueError(f"The delivery would overwrite its input {source} once named after "
                         f"the commit: write it to another file")
    title = " ".join(title.split()) if title else None
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        title_card, title_seconds = None, 0.0
        if title:
            if title_project is None:
                raise ValueError("--title needs --title-project: the HyperFrames project "
                                 "prepared by ensure_tools.py --project")
            from title_card import make_title_card

            title_card = Path(directory) / "title.mp4"
            title_seconds = make_title_card(title_card, title_project, title, source_width,
                                            source_height, fps, subtitle, ribbon, commit_info)
        candidate = Path(directory) / ("encoded" + output.suffix)
        result = encode_delivery(source, candidate, ribbon, width, height, fps, font, source_size,
                                 max_mb, crf_ladder, minimum_ssim, commit,
                                 provenance_mark(ribbon, RIBBON_VERSION, installed_skill_version(),
                                                 commit_info, title_seconds, title, source),
                                 title_card)
        publish(candidate, requested, output, source, finals)
    return {**result, "output": output, "commit": commit, "title_seconds": title_seconds}


def encode_delivery(source, output, ribbon, width, height, fps, font, source_size, max_mb,
                    crf_ladder, minimum_ssim, commit, provenance, title_card):
    """The CRF search of `finish`: the smallest encode that keeps the worst tile."""
    title_pad = "[1:v]" if title_card else None
    graph = delivery_filter(ribbon, width, height, font, fps, source_size=source_size,
                            commit=commit, title=title_pad)
    reference_graph = delivery_filter(ribbon, width, height, font, fps, "[1:v]", "[reference]",
                                      source_size=source_size, commit=commit,
                                      title="[2:v]" if title_card else None)
    limit = max_mb * BYTES_PER_MB
    ladder = sorted(crf_ladder, reverse=True)  # smallest file first
    attempts = {}
    with tempfile.TemporaryDirectory() as directory:

        def measure(crf):
            candidate = Path(directory) / f"crf-{crf}{output.suffix or '.mp4'}"
            encode(source, candidate, graph, crf, provenance, title_card)
            ssim = worst_tile_ssim(candidate, source, reference_graph, width, height, title_card)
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
    parser.add_argument("--finals", type=Path, help=f"override the project copy directory ({FINALS_DIR})")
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
    commit_source = parser.add_mutually_exclusive_group()
    commit_source.add_argument("--repo", type=Path, default=Path.cwd(),
                               help="git checkout of the app the demo shows; its short commit "
                                    "goes on the ribbon, the mark and the file name "
                                    "(default: the current folder)")
    commit_source.add_argument("--no-commit", action="store_true",
                               help="the demo comes from no git checkout")
    title_choice = parser.add_mutually_exclusive_group(required=True)
    title_choice.add_argument("--title", help="what the demo shows: rendered as the opening "
                                              "title card with HyperFrames")
    title_choice.add_argument("--no-title", action="store_true",
                              help="deliver without a title card (only if the user asks)")
    parser.add_argument("--subtitle", default="", help="second line of the title card")
    parser.add_argument("--title-project", type=Path,
                        help="HyperFrames project of the title card, prepared by "
                             "ensure_tools.py --install --project <folder>")
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("write the delivery to a new file; the input stays as it is")
    if args.max_mb <= 0:
        parser.error("--max-mb must be greater than zero")
    if args.title and args.title_project is None:
        parser.error("--title needs --title-project <folder> (the title_project path of "
                     "demo_workspace.py, prepared by ensure_tools.py --install --project)")
    if args.no_title and args.subtitle:
        parser.error("--subtitle goes with --title")
    try:
        commit_info = None if args.no_commit else resolve_commit(args.repo)
        result = finish(args.input, args.output, args.ribbon, args.max_mb, args.font,
                        box=None if args.keep_size else DELIVERY_BOX, commit_info=commit_info,
                        title=args.title, subtitle=args.subtitle,
                        title_project=args.title_project, finals=args.finals)
    except (ValueError, OSError) as error:
        print(f"finish_demo: {error}", file=sys.stderr)
        return 1
    print(f"Delivery ready: {result['output']} ({result['width']}x{result['height']}, "
          f"ribbon {args.ribbon}, commit {result['commit'] or NO_COMMIT}, "
          f"title card {result['title_seconds']:.2f} s, CRF {result['crf']}, "
          f"worst-tile SSIM {result['ssim']:.4f}, {result['megabytes']:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
