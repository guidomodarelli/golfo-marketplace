"""Seeded, human-looking cursor positions for every output frame of a compiled timeline."""

import math
import random

from constants import DEFAULT_DWELL_MS, DEFAULT_MOVE_MS, PRESS_MS

DEFAULT_SEED = 7
OVERSHOOT_DISTANCE_RATIO = 0.3
OVERSHOOT_TIME_SHARE = 0.82


def ease_in_out_cubic(progress):
    if progress < 0.5:
        return 4 * progress**3
    return 1 - (-2 * progress + 2) ** 3 / 2


def cubic_bezier(start, control_one, control_two, end, progress):
    remaining = 1 - progress
    return tuple(
        remaining**3 * start[axis]
        + 3 * remaining**2 * progress * control_one[axis]
        + 3 * remaining * progress**2 * control_two[axis]
        + progress**3 * end[axis]
        for axis in (0, 1)
    )


def plan_moves(clicks, start_point):
    """Return one move per click: when it starts, when it lands and where it goes.

    A click with `approach_at` (an open menu) starts moving there; any other click lands
    `DEFAULT_DWELL_MS` before it. A move never starts before the previous press ends and
    never lands after its own click, so every click frame shows the exact point.
    """
    moves = []
    origin = start_point
    earliest_start = 0.0
    for click in clicks:
        target = (float(click["x"]), float(click["y"]))
        duration = click.get("move_ms", DEFAULT_MOVE_MS) / 1000
        if "approach_at" in click:
            start = click["approach_at"]
            end = start + duration
        else:
            end = click["at"] - DEFAULT_DWELL_MS / 1000
            start = end - duration
        start = max(start, earliest_start)
        end = min(max(end, start), click["at"])
        moves.append({"start": start, "end": end, "origin": origin, "target": target})
        origin = target
        earliest_start = click["at"] + PRESS_MS / 1000
    return moves


def shape_move(move, rng, width, height):
    """Draw the random shape of one move once, so the path depends only on the seed."""
    origin, target = move["origin"], move["target"]
    delta = (target[0] - origin[0], target[1] - origin[1])
    distance = math.hypot(*delta)
    if distance < 1:
        return {**move, "distance": distance}
    direction = (delta[0] / distance, delta[1] / distance)
    normal = (-direction[1], direction[0])
    bend = rng.uniform(0.06, 0.16) * distance * rng.choice((-1, 1))
    first_share, second_share = rng.uniform(0.25, 0.4), rng.uniform(0.6, 0.75)
    second_bend = bend * rng.uniform(0.3, 0.8)
    overshoot = None
    if distance > OVERSHOOT_DISTANCE_RATIO * min(width, height) and rng.random() < 0.5:
        reach = rng.uniform(4, 9)
        overshoot = (target[0] + direction[0] * reach, target[1] + direction[1] * reach)
    curve_end = overshoot or target
    return {
        **move,
        "distance": distance,
        "control_one": (origin[0] + delta[0] * first_share + normal[0] * bend,
                        origin[1] + delta[1] * first_share + normal[1] * bend),
        "control_two": (origin[0] + delta[0] * second_share + normal[0] * second_bend,
                        origin[1] + delta[1] * second_share + normal[1] * second_bend),
        "curve_end": curve_end,
        "overshoot": overshoot,
        "normal": normal,
        "wobble": rng.uniform(0.004, 0.012) * distance,
        "wobble_cycles": rng.choice((1, 2)),
    }


def position_during(shape, time):
    """Position at `time` inside a shaped move; the last instant is exactly the target."""
    span = shape["end"] - shape["start"]
    if shape["distance"] < 1 or span <= 0 or time >= shape["end"]:
        return shape["target"]
    progress = (time - shape["start"]) / span
    curve_share = OVERSHOOT_TIME_SHARE if shape["overshoot"] else 1.0
    if progress >= curve_share:
        settle = ease_in_out_cubic((progress - curve_share) / (1 - curve_share))
        overshoot, target = shape["overshoot"], shape["target"]
        return tuple(overshoot[axis] + (target[axis] - overshoot[axis]) * settle for axis in (0, 1))
    eased = ease_in_out_cubic(progress / curve_share)
    point = cubic_bezier(shape["origin"], shape["control_one"], shape["control_two"],
                         shape["curve_end"], eased)
    sway = shape["wobble"] * math.sin(math.pi * eased) * math.sin(
        2 * math.pi * shape["wobble_cycles"] * eased)
    return (point[0] + shape["normal"][0] * sway, point[1] + shape["normal"][1] * sway)


def default_start(clicks, width, height):
    """Rest point for the first frames: down and right of the first click, inside the frame."""
    if not clicks:
        return (width * 0.5, height * 0.5)
    first = clicks[0]
    offset_x, offset_y = width * 0.18, height * 0.12
    x = first["x"] + offset_x if first["x"] + offset_x < width else first["x"] - offset_x
    y = first["y"] + offset_y if first["y"] + offset_y < height else first["y"] - offset_y
    return (float(x), float(y))


def cursor_frames(timeline, width, height, seed=DEFAULT_SEED, start=None):
    """Return `[x, y]` for every output frame of a compiled timeline.

    The same timeline, size and seed always give the same list, so two renders of the
    same composition draw the same path.
    """
    rng = random.Random(seed)
    clicks = timeline["clicks"]
    start_point = start or default_start(clicks, width, height)
    shapes = [shape_move(move, rng, width, height) for move in plan_moves(clicks, start_point)]
    frames = []
    position = start_point
    shape_index = 0
    for frame in range(timeline["frames"]):
        time = frame / timeline["fps"]
        while shape_index < len(shapes) and time >= shapes[shape_index]["end"]:
            position = shapes[shape_index]["target"]
            shape_index += 1
        if shape_index < len(shapes) and time >= shapes[shape_index]["start"]:
            position = position_during(shapes[shape_index], time)
        frames.append([
            round(min(max(position[0], 0.0), width - 1), 2),
            round(min(max(position[1], 0.0), height - 1), 2),
        ])
    return frames
