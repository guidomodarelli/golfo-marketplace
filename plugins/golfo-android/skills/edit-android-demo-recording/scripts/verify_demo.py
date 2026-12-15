"""Check a delivered demo before handing it over: the verifier of `finish_demo.py`.

It fails (exit 1) when the video was not finished by `finish_demo.py` or does not match
what the delivery promises:

- provenance: the `comment` tag names the skill, the ribbon and a ribbon version no
  older than the current one (`RIBBON_VERSION`), and the ribbon matches `--ribbon`;
- commit: the mark carries the commit of the app checkout (`--repo`, the current folder
  by default), dirty or not, and the file name ends with it; `--no-commit` expects none;
- title card: the mark says how long the card lasts (`--no-title` expects none) and,
  with `--source`, the delivery lasts the source plus the card. The ribbon is sampled
  on the demo after the card;
- ribbon (`mock` or `e2e`): sampled with real pixels on the top-right corner, the band
  blends its color with the screen under it according to `BAND_OPACITY`; a pure color is
  an opaque band, a color that is not in the blend range is another ribbon or none;
- ribbon `none`: no ribbon on the corner;
- `--source <video before finish_demo.py>` makes the ribbon verdict definitive: each
  sample is compared with `BAND_OPACITY * band + (1 - BAND_OPACITY) * source pixel`
  (for `none`, with the source pixel itself).
- cursor: the source must match the -CURSOR stage fingerprint and differ visibly
  from the sibling -RECORTE.mp4 on the first frame;
- no audio track, size inside `DELIVERY_BOX` (unless `--keep-size`) and under `--max-mb`.

stdout is a JSON report with every check; progress goes to stderr. If it fails, redo
the finishing with `finish_demo.py`: never patch the video by hand.

Usage: verify_demo.py <final> --ribbon mock|e2e|none --source <video> [--keep-size]
                      [--max-mb 10] [--repo <app checkout> | --no-commit] [--no-title]
Exit codes: 0 valid, 1 invalid delivery, 64 invalid arguments.
"""

import argparse
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path

from compile_timeline import compile_timeline
from constants import (
    DELIVERY_BOX,
    EXIT_INVALID_DELIVERY,
    GITHUB_VIDEO_LIMIT_MB,
    PROVENANCE_METADATA_KEY,
    VERIFY_ACROSS_RATIOS,
    VERIFY_ALONG_RATIOS,
    VERIFY_BLEND_MATCH_SHARE,
    VERIFY_COLOR_TOLERANCE,
    VERIFY_DURATION_TOLERANCE_SECONDS,
    VERIFY_MINIMUM_SAMPLES,
    VERIFY_OUTSIDE_ACROSS_RATIOS,
    VERIFY_OPAQUE_DEVIATION,
    VERIFY_SAMPLE_FRAMES,
)
from demo_ribbon import BAND_OPACITY, RIBBON_STYLES, RIBBON_VERSION, ribbon_geometry
from constants import NO_COMMIT, STAGE_CURSOR, STAGE_CUT
from demo_commit import commit_file_tag, resolve_commit
from finish_demo import BYTES_PER_MB, NO_RIBBON, fit_box
from skill_version import cursor_digest, installed_skill_version, parse_provenance
from terminal_style import StepPrinter, UsageParser


def probe(video):
    """Size, duration, audio streams and `comment` tag of a video, read with ffprobe."""
    command = ["ffprobe", "-v", "error", "-show_entries",
               f"stream=codec_type,width,height,duration:format=duration:format_tags={PROVENANCE_METADATA_KEY}",
               "-of", "json", str(video)]
    try:
        report = json.loads(subprocess.run(command, capture_output=True, text=True,
                                           check=True).stdout)
    except FileNotFoundError as error:
        raise ValueError("ffprobe is not installed: run scripts/ensure_tools.py --install") from error
    except (subprocess.CalledProcessError, ValueError) as error:
        raise ValueError(f"ffprobe cannot read {video}: it is not a valid video") from error
    streams = report.get("streams", [])
    videos = [stream for stream in streams if stream.get("codec_type") == "video"]
    if not videos:
        raise ValueError(f"{video} has no video stream")
    format_report = report.get("format", {})
    return {
        "width": videos[0]["width"], "height": videos[0]["height"],
        # The video stream's own length: audio can outlast it and the container with it.
        "duration": float(videos[0].get("duration") or format_report.get("duration") or 0),
        "audio_streams": sum(1 for stream in streams if stream.get("codec_type") == "audio"),
        "comment": (format_report.get("tags") or {}).get(PROVENANCE_METADATA_KEY),
    }


def read_frame(video, seconds, width, height, scale=False):
    """RGB24 bytes of the frame at `seconds`, scaled to `width`x`height` when `scale`."""
    command = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{seconds:.3f}", "-i", str(video),
               *(["-vf", f"scale={width}:{height}:flags=bicubic"] if scale else []),
               "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    raw = subprocess.run(command, capture_output=True).stdout
    if len(raw) != width * height * 3:
        raise ValueError(f"FFmpeg could not read the frame at {seconds:.2f}s of {video}")
    return raw


def sample_points(width, height, across_ratios=VERIFY_ACROSS_RATIOS):
    """Pixels on the ribbon band beside its label, from the geometry `finish_demo.py` uses.

    The band's axis runs down and to the right through its center, `corner` px from the
    top and right edges; the points sit along that axis and across it, off the label.
    With `VERIFY_OUTSIDE_ACROSS_RATIOS` they sit on the screen beside the band instead.
    """
    geometry = ribbon_geometry(width, height)
    center_x = geometry["x"] + geometry["rotated"] // 2
    center_y = geometry["y"] + geometry["rotated"] // 2
    short_side = min(width, height)
    points = []
    for along in VERIFY_ALONG_RATIOS:
        for across in across_ratios:
            along_px, across_px = along * short_side, across * short_side
            x = round(center_x + (along_px + across_px) / math.sqrt(2))
            y = round(center_y + (along_px - across_px) / math.sqrt(2))
            if 1 <= x <= width - 2 and 1 <= y <= height - 2:
                points.append((x, y))
    return points


def average_pixel(frame, width, x, y):
    """Mean color of the 3x3 block around (x, y): it absorbs the noise of H.264."""
    block = [frame[((y + dy) * width + x + dx) * 3:((y + dy) * width + x + dx) * 3 + 3]
             for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    return tuple(sum(pixel[channel] for pixel in block) / 9 for channel in range(3))


def pure_colors(mode):
    style = RIBBON_STYLES[mode]
    return [style["band"], *([style["stripe"]] if style["stripe"] else [])]


def in_blend_range(pixel, color, opacity=BAND_OPACITY, tolerance=VERIFY_COLOR_TOLERANCE):
    """True when `pixel` can be `color` at `opacity` over some background: each channel
    between the blend over black and the blend over white."""
    return all(opacity * channel - tolerance <= value <= opacity * channel + (1 - opacity) * 255 + tolerance
               for value, channel in zip(pixel, color))


def deviation(pixel, colors):
    """How far the pixel is from the nearest pure color, in its worst channel."""
    return min(max(abs(value - channel) for value, channel in zip(pixel, color)) for color in colors)


def judge_corner(samples, mode):
    """`{share, deviation}` of the samples against the ribbon `mode`: the share of pixels
    that are a blend of its colors and the median distance to its pure colors."""
    colors = pure_colors(mode)
    blended = sum(1 for pixel in samples if any(in_blend_range(pixel, color) for color in colors))
    return {"share": blended / len(samples),
            "deviation": statistics.median(deviation(pixel, colors) for pixel in samples)}


def corner_samples(video, info, across_ratios=VERIFY_ACROSS_RATIOS, scale=False, start=0.0):
    """Pixels of the sample points on a few frames spread over the video after `start`
    (the title card). `info` gives the size to read at (`scale` resizes `video` to it) and
    the duration the frames spread over."""
    points = sample_points(info["width"], info["height"], across_ratios)
    samples = []
    for fraction in VERIFY_SAMPLE_FRAMES:
        seconds = max(0.0, start + (info["duration"] - start) * fraction - 0.02)
        frame = read_frame(video, seconds, info["width"], info["height"], scale)
        samples += [average_pixel(frame, info["width"], x, y) for x, y in points]
    return samples


def close_to(pixel, expected, tolerance=VERIFY_COLOR_TOLERANCE):
    """True when every channel of `pixel` is within `tolerance` of `expected`."""
    return all(abs(value - target) <= tolerance for value, target in zip(pixel, expected))


def blend_over(color, background, opacity=BAND_OPACITY):
    """What `color` at `opacity` leaves over `background`."""
    return tuple(opacity * channel + (1 - opacity) * under
                 for channel, under in zip(color, background))


def blend_share(samples, source_samples, mode):
    """Share of samples equal to a pure color of `mode` blended over the source pixel."""
    colors = pure_colors(mode)
    return sum(1 for pixel, under in zip(samples, source_samples)
               if any(close_to(pixel, blend_over(color, under)) for color in colors)) / len(samples)


def clean_share(samples, source_samples):
    """Share of samples equal to the source pixel: the screen with no ribbon over it."""
    return sum(1 for pixel, under in zip(samples, source_samples)
               if close_to(pixel, under)) / len(samples)


def screen_matches_band(samples, screen_samples):
    """True when the screen beside the band is the same color as the band's pixels, so
    they cannot tell a ribbon from that screen."""
    reference = tuple(statistics.median(pixel[channel] for pixel in samples)
                      for channel in range(3))
    return (sum(1 for pixel in screen_samples if close_to(pixel, reference)) / len(screen_samples)
            >= VERIFY_BLEND_MATCH_SHARE)


def check(identifier, ok, detail, inconclusive=False):
    result = {"id": identifier, "ok": bool(ok), "detail": detail}
    if inconclusive:
        result["inconclusive"] = True
    return result


def provenance_checks(info, ribbon):
    mark = parse_provenance(info["comment"])
    redo = "rehacé el paso 4 con finish_demo.py"
    if mark is None:
        return [check("provenance", False,
                      f"el video no tiene la marca de finish_demo.py en el tag "
                      f"`{PROVENANCE_METADATA_KEY}`: {redo} (no pegues la cinta con FFmpeg a mano)")]
    results = [check("provenance", True, info["comment"])]
    try:
        ribbon_version = int(mark.get("ribbon_version", ""))
    except ValueError:
        ribbon_version = None
    results.append(check(
        "ribbon_version", ribbon_version is not None and ribbon_version >= RIBBON_VERSION,
        f"cinta v{ribbon_version} del video, v{RIBBON_VERSION} la actual"
        + ("" if ribbon_version is not None and ribbon_version >= RIBBON_VERSION else
           f": la cinta quedó vieja, actualizá la skill (ensure_tools.py) y {redo}")))
    results.append(check(
        "ribbon_mark", mark.get("ribbon") == ribbon,
        f"la marca dice ribbon={mark.get('ribbon')}, se pidió {ribbon}"
        + ("" if mark.get("ribbon") == ribbon else f": {redo} con --ribbon {ribbon}")))
    return results


def title_seconds_of(info):
    """Seconds of the title card the mark declares (0 without one or without a mark)."""
    try:
        return max(0.0, float((parse_provenance(info["comment"]) or {}).get("title_seconds", 0)))
    except ValueError:
        return 0.0


def ribbon_checks(video, info, ribbon, source=None):
    redo = "rehacé el paso 4 con finish_demo.py"
    start = title_seconds_of(info)
    samples = corner_samples(video, info, start=start)
    if len(samples) < VERIFY_MINIMUM_SAMPLES:
        return [check("ribbon_corner", False,
                      f"el video de {info['width']}x{info['height']} es muy chico para medir la cinta")]
    under = None
    if source is not None:
        source_info = {**info, "duration": probe(source)["duration"]}
        under = corner_samples(source, source_info, scale=True)
    inconclusive_detail = ("inconclusivo: la pantalla junto a la banda es del color de la cinta "
                           "y los píxeles no distinguen una cinta de esa pantalla; pasá --source "
                           "con el video anterior a finish_demo.py (etapa -CURSOR)")
    if ribbon == NO_RIBBON:
        found = [mode for mode in sorted(RIBBON_STYLES)
                 if judge_corner(samples, mode)["share"] >= VERIFY_BLEND_MATCH_SHARE]
        if under is not None:
            clean = clean_share(samples, under) >= VERIFY_BLEND_MATCH_SHARE
            return [check("no_ribbon", clean,
                          "la esquina es la del video de origen, sin cinta" if clean else
                          f"la esquina superior derecha no es la del video de origen y se pidió "
                          f"none: {redo}")]
        if found and screen_matches_band(samples, corner_samples(
                video, info, VERIFY_OUTSIDE_ACROSS_RATIOS, start=start)):
            return [check("no_ribbon", True, inconclusive_detail, inconclusive=True)]
        return [check("no_ribbon", not found,
                      "sin cinta en la esquina" if not found else
                      f"la esquina superior derecha tiene una cinta {found[0]} y se pidió none: {redo}")]
    verdict = judge_corner(samples, ribbon)
    blended = under is not None and blend_share(samples, under, ribbon) >= VERIFY_BLEND_MATCH_SHARE
    present = blended or verdict["share"] >= VERIFY_BLEND_MATCH_SHARE
    others = [mode for mode in sorted(RIBBON_STYLES) if mode != ribbon
              and judge_corner(samples, mode)["share"] >= VERIFY_BLEND_MATCH_SHARE]
    if not present:
        detail = (f"la esquina tiene una cinta {others[0]} y se pidió {ribbon}" if others else
                  f"no hay cinta {ribbon} en la esquina superior derecha "
                  f"({verdict['share']:.0%} de los puntos medidos son de su color)")
        return [check("ribbon_corner", False, f"{detail}: {redo}")]
    if under is not None:
        return [check("ribbon_corner", True, f"cinta {ribbon} en la esquina superior derecha"),
                check("ribbon_translucent", blended,
                      f"la banda es su color al {BAND_OPACITY:.0%} sobre el video de origen" if blended
                      else f"la banda no es su color al {BAND_OPACITY:.0%} sobre el video de origen "
                           f"(opaca u otra opacidad): {redo}")]
    if screen_matches_band(samples, corner_samples(video, info, VERIFY_OUTSIDE_ACROSS_RATIOS,
                                                            start=start)):
        return [check("ribbon_corner", True, inconclusive_detail, inconclusive=True),
                check("ribbon_translucent", True, inconclusive_detail, inconclusive=True)]
    translucent = verdict["deviation"] > VERIFY_OPAQUE_DEVIATION
    return [check("ribbon_corner", True, f"cinta {ribbon} en la esquina superior derecha"),
            check("ribbon_translucent", translucent,
                  f"la banda mezcla su color con la pantalla (desvío {verdict['deviation']:.0f} "
                  f"del color puro, opacidad {BAND_OPACITY})" if translucent else
                  f"la banda es opaca (desvío {verdict['deviation']:.0f} del color puro, "
                  f"se espera translúcida al {BAND_OPACITY:.0%}): {redo}")]


def commit_checks(video, info, expected):
    """The mark's commit against `expected` (`resolve_commit` of the app, None for
    --no-commit), and the file name against the mark."""
    mark = parse_provenance(info["comment"])
    if mark is None:
        return []
    redo = "rehacé el paso 4 con finish_demo.py"
    found = {"commit": mark.get("commit", NO_COMMIT), "dirty": mark.get("dirty") == "true"}
    if expected is None:
        ok = found["commit"] == NO_COMMIT
        return [check("commit_mark", ok, "sin commit, como se pidió (--no-commit)" if ok else
                      f"la marca dice commit={found['commit']} y se pidió --no-commit: {redo}")]
    want = commit_file_tag(expected)
    got = commit_file_tag(found) if found["commit"] != NO_COMMIT else None
    results = [check("commit_mark", got == want,
                     f"commit {got} en la marca" + ("" if got == want else
                     f", el repo de la app está en {want}: {redo} desde ese checkout "
                     "(--repo <checkout de la app>)"))]
    named = got is not None and video.stem.endswith(f"-{got}")
    results.append(check("commit_file_name", named,
                         f"{video.name} lleva el commit" if named else
                         f"{video.name} no termina en -{got}: entregá el archivo que nombró "
                         f"finish_demo.py, sin renombrarlo"))
    return results


def title_checks(info, expect_title, source_duration=None):
    """The title card the mark declares, and the length it adds to the source."""
    if parse_provenance(info["comment"]) is None:
        return []
    seconds = title_seconds_of(info)
    redo = "rehacé el paso 4 con finish_demo.py"
    if not expect_title:
        return [check("title_card", seconds == 0,
                      "sin placa de título (--no-title)" if seconds == 0 else
                      f"tiene una placa de {seconds:.2f} s y se pidió --no-title")]
    results = [check("title_card", seconds > 0,
                     f"placa de título de {seconds:.2f} s" if seconds > 0 else
                     f"sin placa de título: {redo} con --title \"<qué muestra la demo>\"")]
    if seconds > 0 and source_duration is not None:
        expected = source_duration + seconds
        ok = abs(info["duration"] - expected) <= VERIFY_DURATION_TOLERANCE_SECONDS
        results.append(check("title_duration", ok,
                             f"{info['duration']:.2f} s = demo {source_duration:.2f} s + placa "
                             f"{seconds:.2f} s" + ("" if ok else
                             f": se esperaban {expected:.2f} s, el video no es el de --source "
                             f"con la placa adelante; {redo}")))
    return results


def delivery_checks(video, info, keep_size, max_mb):
    results = [check("no_audio", info["audio_streams"] == 0,
                     "sin pista de audio" if info["audio_streams"] == 0 else
                     f"tiene {info['audio_streams']} pista(s) de audio: quitalo en el paso 2 "
                     "(references/local-editing.md) y rehacé el paso 4")]
    width, height = info["width"], info["height"]
    fits = keep_size or fit_box(width, height, DELIVERY_BOX) == (width, height)
    results.append(check("size_box", fits,
                         f"{width}x{height}" + ("" if fits else
                         f" excede {DELIVERY_BOX[0]}x{DELIVERY_BOX[1]}: rehacé el paso 4 con "
                         "finish_demo.py (achica solo) o pasá --keep-size si el usuario lo pidió")))
    megabytes = video.stat().st_size / BYTES_PER_MB
    results.append(check("size_mb", megabytes <= max_mb,
                         f"{megabytes:.2f} MB de {max_mb:g}" + ("" if megabytes <= max_mb else
                         ": acortá la demo o subí --max-mb (100 en planes pagos)")))
    return results


CURSOR_CHANNEL_DELTA = 64
MIN_CURSOR_CHANNELS = 24


TIP_RADIUS = 12


def cut_path(source):
    return source.with_name(source.stem[:-len(STAGE_CURSOR)] + STAGE_CUT + ".mp4")


def tap_checks(source, timeline, original):
    """Check actual pixels near the tip at each source-derived output frame."""
    try:
        plan = json.loads(timeline.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"Cannot read {timeline}: {error}") from error
    compiled = compile_timeline(plan, original)
    cut = cut_path(source)
    info = probe(source)
    width, height = info["width"], info["height"]
    results = []
    for index, click in enumerate(compiled["clicks"]):
        x, y = click["x"], click["y"]
        # Seek just before the timestamp to avoid rounding up to the next frame.
        seconds = max(0, click["at"] - 0.001)
        rendered = read_frame(source, seconds, width, height)
        base = read_frame(cut, seconds, width, height)
        changed = 0
        for row in range(max(0, y - TIP_RADIUS), min(height, y + TIP_RADIUS)):
            start = (row * width + max(0, x - TIP_RADIUS)) * 3
            end = (row * width + min(width, x + TIP_RADIUS)) * 3
            changed += sum(abs(left - right) >= CURSOR_CHANNEL_DELTA
                           for left, right in zip(rendered[start:end], base[start:end]))
        results.append(check(f"clicks[{index}]", changed >= MIN_CURSOR_CHANNELS,
                             f"{changed} canales con contraste en ({x}, {y}) al pulsar "
                             f"en el fotograma {click['frame']}. Revisá la llegada del cursor."))
    return results


def cursor_check(video, source):
    """Check the rendered input and visible changes relative to the unadorned cut."""
    mark = parse_provenance(probe(video)["comment"]) or {}
    fingerprint = cursor_digest(source)
    if not fingerprint or mark.get("cursor_sha256") != fingerprint:
        return check("cursor", False, "usá el mismo -CURSOR.mp4 en finish_demo.py y --source")
    source = Path(source)
    cut = cut_path(source)
    if not cut.is_file():
        return check("cursor", False, f"falta la base sin cursor: {cut.name}")
    info = probe(source)
    width, height = info["width"], info["height"]
    # The pointer must be visible from the first frame. Ignore small encoding differences.
    rendered = read_frame(source, 0, width, height)
    base = read_frame(cut, 0, width, height, scale=True)
    changed = sum(abs(left - right) >= CURSOR_CHANNEL_DELTA for left, right in zip(rendered, base))
    return check("cursor", changed >= MIN_CURSOR_CHANNELS,
                 f"{changed} canales con contraste frente al recorte; revisá la flecha del paso 3")


def verify(video, ribbon, keep_size=False, max_mb=GITHUB_VIDEO_LIMIT_MB, source=None,
           commit_info=None, expect_title=True):
    """Validate the complete delivery including the mandatory cursor stage."""
    return verify_media(video, ribbon, keep_size, max_mb, source, commit_info, expect_title) + [
        cursor_check(video, source)]


def verify_media(video, ribbon, keep_size=False, max_mb=GITHUB_VIDEO_LIMIT_MB, source=None,
           commit_info=None, expect_title=True):
    """List of checks of a delivery; every one must be ok. `source` is the video before
    `finish_demo.py`: with it the ribbon checks compare against its pixels.
    `commit_info` is the app's commit (`resolve_commit`), None for a demo without one;
    `expect_title` False expects no title card."""
    info = probe(video)
    source_duration = probe(source)["duration"] if source is not None else None
    return (provenance_checks(info, ribbon) + commit_checks(video, info, commit_info)
            + title_checks(info, expect_title, source_duration)
            + ribbon_checks(video, info, ribbon, source)
            + delivery_checks(video, info, keep_size, max_mb))


def main(argv=None):
    parser = UsageParser(description=__doc__,
                         formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="delivery produced by finish_demo.py")
    parser.add_argument("--ribbon", choices=[*sorted(RIBBON_STYLES), NO_RIBBON], required=True,
                        help="the ribbon the delivery must carry")
    parser.add_argument("--original", type=Path, help="uncut recording for tap detection")
    parser.add_argument("--timeline", type=Path, help="source-frame timeline JSON")
    parser.add_argument("--source", type=Path,
                        help="the video before finish_demo.py (-CURSOR stage): "
                             "compares the ribbon with its pixels, a definitive verdict even "
                             "over a screen of the ribbon's color")
    parser.add_argument("--keep-size", action="store_true",
                        help="accept a video larger than the delivery box")
    parser.add_argument("--max-mb", type=float, default=GITHUB_VIDEO_LIMIT_MB,
                        help=f"size limit in MB (default {GITHUB_VIDEO_LIMIT_MB})")
    commit_source = parser.add_mutually_exclusive_group()
    commit_source.add_argument("--repo", type=Path, default=Path.cwd(),
                               help="git checkout of the app (the same as finish_demo.py; "
                                    "default: the current folder)")
    commit_source.add_argument("--no-commit", action="store_true",
                               help="the delivery was finished with --no-commit")
    parser.add_argument("--no-title", action="store_true",
                        help="the delivery was finished with --no-title")
    args = parser.parse_args(argv)
    if (args.timeline or args.original) and not (args.timeline and args.original and args.source):
        parser.error("tap verification requires --timeline, --original and --source")
    if not args.video.is_file():
        parser.error(f"{args.video} is not a file")
    if args.source is not None and not args.source.is_file():
        parser.error(f"{args.source} is not a file")
    if args.max_mb <= 0:
        parser.error("--max-mb must be greater than zero")

    printer = StepPrinter(total_steps=2, stream=sys.stderr)
    printer.banner(f"Verificar la entrega de la demo (skill {installed_skill_version()}, "
                   f"cinta v{RIBBON_VERSION})")
    printer.step(1, f"Leer {args.video.name}")
    try:
        commit_info = None if args.no_commit else resolve_commit(args.repo)
        checks = verify(args.video, args.ribbon, args.keep_size, args.max_mb, args.source,
                        commit_info, not args.no_title)
        if args.timeline:
            checks.extend(tap_checks(args.source, args.timeline, args.original))
    except ValueError as error:
        printer.status("error", str(error))
        printer.summary(False, "No se pudo leer el video")
        print(json.dumps({"ok": False, "video": str(args.video), "ribbon": args.ribbon,
                          "checks": [check("readable", False, str(error))]}, ensure_ascii=False,
                         indent=2))
        return EXIT_INVALID_DELIVERY
    printer.step(2, "Comprobar marca, cinta y entrega")
    for result in checks:
        kind = ("warning" if result.get("inconclusive") else "done") if result["ok"] else "error"
        printer.status(kind, f"{result['id']}: {result['detail']}")
    ok = all(result["ok"] for result in checks)
    printer.summary(ok, "Entrega válida" if ok else
                    "Entrega inválida: rehacé el paso 4 con finish_demo.py, no la parches a mano")
    print(json.dumps({"ok": ok, "video": str(args.video), "ribbon": args.ribbon,
                      "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if ok else EXIT_INVALID_DELIVERY


if __name__ == "__main__":
    sys.exit(main())
