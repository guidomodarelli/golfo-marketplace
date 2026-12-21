"""Precalcula los patrones de luz para todas las fuentes de título."""

import json
import math
from pathlib import Path

MOTIONS = json.loads(Path(__file__).with_name("header-motion.json").read_text(encoding="utf-8"))
_CYCLE = 1024
_RADIANS = 2 * math.pi


def _phase(turns):
    return math.floor(turns * _CYCLE + 0.5) % _CYCLE


def _offset(shape, column, row, x, y):
    """La geometría de cada patrón depende solo del tamaño, nunca del tiempo."""
    horizontal = x * 2 - 1
    vertical = y * 2 - 1
    radius = math.sqrt(horizontal * horizontal + vertical * vertical)
    angle = math.atan2(vertical, horizontal) / _RADIANS
    if shape == "steady":
        return 0
    if shape == "heart":
        return abs(horizontal) * 0.38 + (0 if abs(horizontal) < 0.22 else 0.16)
    if shape == "rings":
        return radius * 1.4
    if shape == "spiral":
        return radius + angle
    if shape == "angle":
        return angle
    if shape == "fan":
        return angle * 2
    if shape == "silk":
        return 1.5 * x + math.sin(y * 5 + x * 4) * 0.28
    if shape == "curtain":
        return 2 * x + 0.16 * math.sin(y * 4)
    if shape == "rain":
        return y + ((column * 73 + column * column * 19) % 113) / 113
    if shape == "falls":
        return y * 0.65 + math.floor(x * 10) * 0.12
    if shape == "horizon":
        return -y * 0.5
    if shape == "stripes":
        return row * 0.25
    if shape == "lens":
        return math.sqrt((x + 0.35) ** 2 + (vertical * 0.27) ** 2) * 0.8
    if shape == "diagonal":
        return x + y * 0.5
    if shape == "mirror":
        return abs(horizontal) * 0.8
    if shape == "tide":
        return y * 0.6 + math.sin(x * _RADIANS * 2) * 0.25
    if shape == "tiles":
        return (column // 5 + row // 3) * 0.5
    if shape == "scatter":
        return ((column * 137 + row * 71 + row * column * 17) % 191) / 191
    if shape == "bulbs":
        return (column // 2) * 0.25
    if shape == "diamond":
        return abs(horizontal) + abs(vertical) * 0.5
    if shape == "helix":
        return x * 2 + math.sin(y * math.pi) * 0.5
    if shape == "reverse":
        return x * 2 - math.sin(y * math.pi) * 0.5
    raise ValueError(f"Trayectoria desconocida en header-motion.json · {shape}")


def light_pattern(motion, width, height):
    """Cada cuadro desplaza los índices de la curva precalculada, sin repetir la trigonometría."""
    def positions(shape):
        return [[_phase(_offset(shape, column, row, column / max(1, width - 1), row / max(1, height - 1)))
                 for column in range(width)] for row in range(height)]

    forward = positions(motion["shape"])
    reverse = positions(motion["counter"]) if "counter" in motion else None
    curve = []
    for index in range(_CYCLE):
        wave = (1 + math.cos(index / _CYCLE * _RADIANS)) / 2
        curve.append(math.floor(wave ** motion["power"] * 255 + 0.5) / 255)

    def sample(time):
        frame = _phase(time / motion["periodMs"])

        def intensity(x, y):
            first = curve[(forward[y][x] - frame) % _CYCLE]
            return (first + curve[(reverse[y][x] + frame) % _CYCLE]) / 2 if reverse else first
        return intensity
    return sample
