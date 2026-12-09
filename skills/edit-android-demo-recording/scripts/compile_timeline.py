"""Map source-frame edits to an FFmpeg filter and cursor timing."""

import argparse
import json
from pathlib import Path


def require_fields(value, required, optional, label):
    if not isinstance(value, dict) or required - value.keys() or value.keys() - required - optional:
        raise ValueError(f"{label} has missing or unsupported fields")


def integer(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} must be an integer greater than or equal to {minimum}")
    return value


def compile_timeline(plan):
    """Compile a timeline using zero-based source frames and exclusive segment ends."""
    require_fields(plan, {"fps", "source_frames", "segments", "clicks"}, set(), "Timeline")
    fps = integer(plan["fps"], "fps", 1)
    source_frames = integer(plan["source_frames"], "source_frames", 1)
    segments = plan["segments"]
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a nonempty list")
    if not isinstance(plan["clicks"], list):
        raise ValueError("clicks must be a list")

    segment_count = len(segments)
    inputs = "".join(f"[source{index}]" for index in range(segment_count))
    normalization = f"[0:v]setpts=PTS-STARTPTS,fps={fps}"
    filters = [f"{normalization},split={segment_count}{inputs}"] if segment_count > 1 else [
        f"{normalization}[source0]"
    ]
    frame_ranges = []
    output_frames = 0
    previous_end = 0
    for index, segment in enumerate(segments):
        label = f"segments[{index}]"
        require_fields(segment, {"start", "end"}, {"hold_before", "hold_after"}, label)
        start = integer(segment["start"], f"{label}.start")
        end = integer(segment["end"], f"{label}.end")
        hold_before = integer(segment.get("hold_before", 0), f"{label}.hold_before")
        hold_after = integer(segment.get("hold_after", 0), f"{label}.hold_after")
        if not previous_end <= start < end <= source_frames:
            raise ValueError(f"{label} must be an ordered, nonoverlapping range within the source")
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
        require_fields(click, {"frame", "x", "y"}, {"approach_frame", "move_ms"}, label)
        frame = integer(click["frame"], f"{label}.frame")
        if frame <= previous_frame:
            raise ValueError(f"{label}.frame must be later than the previous click")
        output_frame = project_frame(frame_ranges, frame, f"{label}.frame")
        mapped = {
            "frame": output_frame,
            "at": output_frame / fps,
            "x": integer(click["x"], f"{label}.x"),
            "y": integer(click["y"], f"{label}.y"),
        }
        if "approach_frame" in click:
            approach = integer(click["approach_frame"], f"{label}.approach_frame")
            if not previous_frame < approach < frame:
                raise ValueError(f"{label}.approach_frame must come between clicks")
            mapped["approach_at"] = project_frame(frame_ranges, approach, f"{label}.approach_frame") / fps
        if "move_ms" in click:
            mapped["move_ms"] = integer(click["move_ms"], f"{label}.move_ms", 1)
        clicks.append(mapped)
        previous_frame = frame

    return {
        "fps": fps,
        "frames": output_frames,
        "duration": output_frames / fps,
        "filter": ";".join(filters),
        "clicks": clicks,
    }


def project_frame(ranges, frame, label):
    for start, end, offset in ranges:
        if start <= frame < end:
            return offset + frame - start
    raise ValueError(f"{label} references a frame removed by the cuts")


def render_template(template, timeline):
    """Fill the duration and cursor inputs of a local HyperFrames template."""
    replacements = {
        "__TIMELINE_DURATION__": f"{timeline['duration']:.9f}",
        "__TIMELINE_CLICKS__": json.dumps(timeline["clicks"]),
    }
    for marker, value in replacements.items():
        if marker not in template:
            raise ValueError(f"HyperFrames template is missing {marker}")
        template = template.replace(marker, value)
    return template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path, help="JSON timeline for a local recording")
    parser.add_argument("--hyperframes-template", type=Path, help="emit composition HTML instead of JSON")
    args = parser.parse_args()
    try:
        plan = json.loads(args.timeline.read_text(encoding="utf-8"))
        result = compile_timeline(plan)
        output = (
            render_template(args.hyperframes_template.read_text(encoding="utf-8"), result)
            if args.hyperframes_template else json.dumps(result, indent=2)
        )
    except json.JSONDecodeError as error:
        parser.error(f"Invalid timeline JSON on line {error.lineno}, column {error.colno}")
    except OSError as error:
        parser.error(f"Cannot read timeline or template: {error.strerror}")
    except ValueError as error:
        parser.error(str(error))
    else:
        print(output)


if __name__ == "__main__":
    main()
