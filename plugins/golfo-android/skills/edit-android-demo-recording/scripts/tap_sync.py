"""Locate visible presses in normalized source frames before retiming the cuts."""

import subprocess
import sys
from copy import deepcopy

from hyperframes_project import video_size

LOOK_BACK = 45
LOOK_AHEAD = 15
PATCH_WIDTH = 240
PATCH_HEIGHT = 160
DEFAULT_THRESHOLD = 5
PRESS_FRAMES = 4


def brightness_delta(before, after):
    return sum(abs(left - right) for left, right in zip(before, after))


def detect(original, fps, size, click, first, last, label, resting_patch):
    """Compare consecutive grayscale patches, including the frame before the window."""
    width, height = size
    x, y = click["x"], click["y"]
    if x >= width or y >= height:
        raise ValueError(f"{label}: point outside {width}x{height}")
    threshold = click.get("threshold", DEFAULT_THRESHOLD)
    if type(threshold) not in (float, int) or not 0 < threshold <= 255:
        raise ValueError(f"{label}.threshold must be in (0, 255]")
    left, top = max(0, x - PATCH_WIDTH // 2), max(0, y - PATCH_HEIGHT // 2)
    right, bottom = min(width, x + PATCH_WIDTH // 2), min(height, y + PATCH_HEIGHT // 2)
    area = (right - left) * (bottom - top)
    filters = (f"setpts=PTS-STARTPTS,fps={fps},trim=start_frame={first-1}:end_frame={last+1},"
               f"crop={right-left}:{bottom-top}:{left}:{top}:exact=1,format=gray")
    command = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(original), "-an",
               "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        raise ValueError(f"{label}: FFmpeg failed: {result.stderr.decode(errors='replace').strip()}")
    pixels = memoryview(result.stdout)
    for offset in range(area, len(pixels), area):
        before = pixels[offset-area:offset]
        after = pixels[offset:offset+area]
        if brightness_delta(before, after) <= threshold * area:
            continue
        # A long press can end inside the next window. Returning to the
        # pre-press appearance at the same point is a release, not a new tap.
        if resting_patch is not None and brightness_delta(resting_patch, after) <= threshold * area:
            continue
        return first + offset // area - 1, bytes(before)
    raise ValueError(f"{label}: no visible change in frames {first}..{last}, check point and threshold")


def synchronize(plan, original):
    """Keep cuts ordered and move an option's reading boundary with its press."""
    plan = deepcopy(plan)
    size = video_size(original)
    segments = plan["segments"]
    previous = -1
    previous_point = resting_patch = None
    estimates = [click["frame"] for click in plan["clicks"]]
    for index, click in enumerate(plan["clicks"]):
        label = f"clicks[{index}]"
        estimate = click["frame"]
        position = next((number for number, segment in enumerate(segments)
                         if segment["start"] <= estimate < segment["end"]), None)
        if position is None:
            raise ValueError(f"{label}: estimate outside retained segments")
        segment = segments[position]
        prior = segments[position - 1] if position else None
        option = prior and prior.get("reading") == "option" and prior["end"] == segment["start"] == estimate
        lower = prior["start"] + 1 if option else segment["start"]
        upper = segments[position+1]["start"] if position+1 < len(segments) else plan["source_frames"]
        first = max(1, lower, previous + 1, estimate - LOOK_BACK, click.get("approach_frame", 0))
        last = min(upper - 1, estimate + LOOK_AHEAD)
        # Keep adjacent searches disjoint.
        if index:
            if estimates[index - 1] >= estimate:
                raise ValueError(f"{label}.frame must be later than the previous click")
            first = max(first, (estimates[index - 1] + estimate) // 2 + 1)
        if index + 1 < len(estimates):
            last = min(last, (estimate + estimates[index + 1]) // 2)
        if first > last:
            raise ValueError(f"{label}: no frames available to detect press")
        point = (click["x"], click["y"])
        frame, resting_patch = detect(original, plan["fps"], size, click, first, last, label,
                                      resting_patch if point == previous_point else None)
        previous_point = point
        if option:
            prior["end"] = segment["start"] = frame
        segment["end"] = max(segment["end"], min(upper, frame + PRESS_FRAMES))
        click["frame"] = previous = frame
        print(f"{label}: {estimate} → {frame} ({frame-estimate:+d} fotogramas)", file=sys.stderr)
    return plan
