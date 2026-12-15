"""Map source-frame edits to an FFmpeg filter and cursor timing."""

import argparse
import json
from pathlib import Path

from constants import (
    CURSOR_FIRST_IDLE_MIN_MS, CURSOR_IDLE_MAX_MS, CURSOR_READING_OVERLAP_MS,
    DEFAULT_MOVE_MS, OPTION_DWELL_MS, PRESS_MS, READING_MS,
)
from cursor_path import DEFAULT_SEED, plan_moves
from hyperframes_project import write_project
from tap_sync import synchronize


def require_fields(value, required, optional, label):
    """Reject a non-object or an object with missing or unknown fields, naming them."""
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    problems = []
    missing = sorted(required - value.keys())
    unsupported = sorted(value.keys() - required - optional)
    if missing:
        problems.append(f"missing {', '.join(missing)}")
    if unsupported:
        problems.append(f"unsupported {', '.join(unsupported)}")
    if problems:
        raise ValueError(f"{label} has {'; '.join(problems)}")


def integer(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} must be an integer greater than or equal to {minimum}")
    return value


def compile_timeline(plan, original=None):
    """Compile a timeline using zero-based source frames and exclusive segment ends."""
    require_fields(plan, {"fps", "source_frames", "segments", "clicks"}, {"cursor"}, "Timeline")
    fps = integer(plan["fps"], "fps", 1)
    source_frames = integer(plan["source_frames"], "source_frames", 1)
    segments = plan["segments"]
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a nonempty list")
    if not isinstance(plan["clicks"], list):
        raise ValueError("clicks must be a list")

    for index, segment in enumerate(segments):
        label = f"segments[{index}]"
        require_fields(segment, {"start", "end"}, {"hold_before", "hold_after", "reading"}, label)
        for field in ("start", "end"):
            integer(segment[field], f"{label}.{field}")
    optional = {"approach_frame", "move_ms", "max_idle_ms"}
    if original is not None:
        optional.add("threshold")
    for index, click in enumerate(plan["clicks"]):
        label = f"clicks[{index}]"
        require_fields(click, {"frame", "x", "y"}, optional, label)
        for field in ("frame", "x", "y", "approach_frame"):
            if field in click:
                integer(click[field], f"{label}.{field}")
    if original is not None and plan["clicks"]:
        plan = synchronize(plan, original)
        segments = plan["segments"]

    segment_count = len(segments)
    inputs = "".join(f"[source{index}]" for index in range(segment_count))
    normalization = f"[0:v]setpts=PTS-STARTPTS,fps={fps}"
    filters = [f"{normalization},split={segment_count}{inputs}"] if segment_count > 1 else [
        f"{normalization}[source0]"
    ]
    frame_ranges = []
    output_frames = 0
    previous_end = 0
    reading_starts_by_output_end = {}
    option_targets = {}
    reading_ranges = []
    for index, segment in enumerate(segments):
        label = f"segments[{index}]"
        start, end = segment["start"], segment["end"]
        hold_before = integer(segment.get("hold_before", 0), f"{label}.hold_before")
        hold_after = integer(segment.get("hold_after", 0), f"{label}.hold_after")
        if not previous_end <= start < end <= source_frames:
            raise ValueError(f"{label} must be an ordered, nonoverlapping range within the source")
        if "reading" in segment:
            reading = segment["reading"]
            if not isinstance(reading, str) or reading not in READING_MS:
                raise ValueError(f"{label}.reading must be one of {sorted(READING_MS)}")
            minimum = (READING_MS[reading] * fps + 999) // 1000
            hold_after = max(hold_after, minimum - (end - start) - hold_before)
            visible_frames = end - start + hold_before + hold_after
            reading_ranges.append((start, end, (visible_frames * 1000 + fps - 1) // fps))
            reading_starts_by_output_end[output_frames + visible_frames] = (start, output_frames)
            if reading == "option":
                option_targets[end] = (start, output_frames)
        frame_ranges.append((start, end, output_frames + hold_before))
        filters.append(
            f"[source{index}]trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS,"
            f"tpad=start_mode=clone:start={hold_before}:stop_mode=clone:stop={hold_after}[cut{index}]"
        )
        output_frames += end - start + hold_before + hold_after
        previous_end = end

    cuts = "".join(f"[cut{index}]" for index in range(segment_count))
    filters.append(f"{cuts}concat=n={segment_count}:v=1:a=0,settb=1/{fps},setpts=N[video]")
    clicks = []
    previous_frame = -1
    for index, click in enumerate(plan["clicks"]):
        label = f"clicks[{index}]"
        frame = click["frame"]
        if frame <= previous_frame:
            raise ValueError(f"{label}.frame must be later than the previous click")
        output_frame = project_frame(frame_ranges, frame, f"{label}.frame")
        mapped = {
            "frame": output_frame,
            "at": output_frame / fps,
            "x": click["x"],
            "y": click["y"],
        }
        if frame in option_targets:
            start, visible_from = option_targets.pop(frame)
            if previous_frame >= start or "approach_frame" in click:
                raise ValueError(f"{label}: isolate the open option after the previous tap and omit approach_frame")
            move_ms = integer(click.get("move_ms", DEFAULT_MOVE_MS), f"{label}.move_ms", 1)
            approach = mapped["at"] - (move_ms + OPTION_DWELL_MS) / 1000
            if approach < visible_from / fps:
                raise ValueError(f"{label}: shorten move_ms or extend the option segment")
            mapped["approach_at"] = approach
        elif "approach_frame" in click:
            approach = click["approach_frame"]
            if not previous_frame < approach < frame:
                raise ValueError(f"{label}.approach_frame must come between clicks")
            mapped["approach_at"] = project_frame(frame_ranges, approach, f"{label}.approach_frame") / fps
        elif "move_ms" not in click and output_frame in reading_starts_by_output_end:
            # Only a directly preceding, uninterrupted reading can anchor the move.
            start, visible_from = reading_starts_by_output_end[output_frame]
            if previous_frame < start:
                earliest = visible_from / fps
                if not clicks:
                    earliest = max(earliest, CURSOR_FIRST_IDLE_MIN_MS / 1000)
                overlap_ms = min(CURSOR_READING_OVERLAP_MS, round((mapped["at"] - earliest) * 1000))
                mapped["move_ms"] = overlap_ms
                mapped["approach_at"] = mapped["at"] - overlap_ms / 1000
        if "move_ms" in click:
            mapped["move_ms"] = integer(click["move_ms"], f"{label}.move_ms", 1)
        if "max_idle_ms" in click:
            mapped["max_idle_ms"] = integer(click["max_idle_ms"], f"{label}.max_idle_ms", 1)
        allowance = sum(milliseconds for start, end, milliseconds in reading_ranges
                        if previous_frame < start and end <= frame)
        if allowance and "max_idle_ms" not in click:
            mapped["max_idle_ms"] = CURSOR_IDLE_MAX_MS + allowance
        clicks.append(mapped)
        previous_frame = frame

    if option_targets:
        raise ValueError(f"option segment must end at a click frame: {sorted(option_targets)}")
    check_idle(clicks)
    return {
        "fps": fps,
        "frames": output_frames,
        "duration": output_frames / fps,
        "filter": ";".join(filters),
        "clicks": clicks,
        "cursor": compile_cursor(plan.get("cursor", {})),
    }


def check_idle(clicks):
    """Record how long the cursor stays still before each move and reject a slow wait.

    The arrow is visible from the first frame: before the first move it must be seen for
    at least CURSOR_FIRST_IDLE_MIN_MS, and no move may wait longer than CURSOR_IDLE_MAX_MS
    (or the click's own `max_idle_ms`) after the previous press, or the video looks slow.
    """
    moves = plan_moves(clicks, (0.0, 0.0))
    previous_end = 0.0
    for index, (click, move) in enumerate(zip(clicks, moves)):
        idle_ms = round((move["start"] - previous_end) * 1000)
        click["idle_before_ms"] = idle_ms
        limit = click.get("max_idle_ms", CURSOR_IDLE_MAX_MS)
        since = "the start of the video" if index == 0 else f"the press of clicks[{index - 1}]"
        if index == 0 and idle_ms < CURSOR_FIRST_IDLE_MIN_MS:
            raise ValueError(f"clicks[0]: the cursor starts moving {idle_ms} ms into the video, "
                             f"before it can be seen (minimum {CURSOR_FIRST_IDLE_MIN_MS} ms): add "
                             f"hold_before to the first segment")
        if idle_ms > limit:
            raise ValueError(f"clicks[{index}]: the cursor stays still {idle_ms} ms after {since} "
                             f"before moving (maximum {limit} ms), so the demo looks slow: cut "
                             f"the still frames between {previous_end:.3f} s and {move['start']:.3f} s "
                             f"of the output, or set max_idle_ms on this click only if the user "
                             f"wants that time to read")
        previous_end = click["at"] + PRESS_MS / 1000


def compile_cursor(cursor):
    """Validate cursor settings for trajectory, start point and click feedback."""
    require_fields(cursor, set(), {"seed", "start_x", "start_y", "click_feedback"}, "cursor")
    compiled = {"seed": integer(cursor.get("seed", DEFAULT_SEED), "cursor.seed")}
    if "click_feedback" in cursor:
        if not isinstance(cursor["click_feedback"], bool):
            raise ValueError("cursor.click_feedback must be a boolean")
        compiled["click_feedback"] = cursor["click_feedback"]
    if ("start_x" in cursor) != ("start_y" in cursor):
        raise ValueError("cursor needs both start_x and start_y, or neither")
    if "start_x" in cursor:
        compiled["start"] = [integer(cursor["start_x"], "cursor.start_x"),
                             integer(cursor["start_y"], "cursor.start_y")]
    return compiled


def project_frame(ranges, frame, label):
    for start, end, offset in ranges:
        if start <= frame < end:
            return offset + frame - start
    raise ValueError(f"{label} references a frame removed by the cuts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="JSON timeline for a local recording")
    parser.add_argument("--hyperframes-project", type=Path,
                        help="write a ready-to-render HyperFrames cursor project in this folder")
    parser.add_argument("--original", type=Path, help="detect presses in the uncut recording")
    parser.add_argument("--video", type=Path,
                        help="base video without cursor, already rendered with the filter")
    args = parser.parse_args()
    if bool(args.hyperframes_project) != bool(args.video):
        parser.error("--hyperframes-project and --video go together")
    try:
        plan = json.loads(args.timeline.read_text(encoding="utf-8"))
        result = compile_timeline(plan, args.original)
        if args.hyperframes_project:
            index = write_project(result, args.video, args.hyperframes_project,
                                  seed=result["cursor"]["seed"],
                                  start=result["cursor"].get("start"))
            output = f"HyperFrames project written: {index}"
        else:
            output = json.dumps(result, indent=2)
    except json.JSONDecodeError as error:
        parser.error(f"Invalid timeline JSON on line {error.lineno}, column {error.colno}")
    except OSError as error:
        parser.error(f"Cannot read or write {error.filename}: {error.strerror}")
    except ValueError as error:
        parser.error(str(error))
    else:
        print(output)


if __name__ == "__main__":
    main()
