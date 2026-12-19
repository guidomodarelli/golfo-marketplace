"""Rasteriza la fuente de título al tamaño disponible. No accede a la sesión ni al teclado."""

import json
import math
from pathlib import Path

from effects import Canvas, create_canvas, fitting_canvas

DISPLAY_FONT = json.loads(Path(__file__).with_name("display-font.json").read_text(encoding="utf-8"))
# Filas de terminal, escala horizontal mínima y máxima.
DISPLAY_SIZES = ((4, 1, 3), (7, 1.5, 6), (10, 3, 9))
LARGEST_SIZE = len(DISPLAY_SIZES) + 1
DISPLAY_LIMIT = 180
DISPLAY_MARGIN = 2


def _sextant(bits: int) -> str:
    """Los patrones vacío, izquierdo, derecho y lleno ya existían antes de los sextantes."""
    if bits in (0, 21, 42, 63):
        return {0: " ", 21: "▌", 42: "▐", 63: "█"}[bits]
    return chr(0x1FB00 + bits - 1 - (bits > 21) - (bits > 42))


def _mosaic_canvas(name, stream, requested_size):
    """Cada celda del mosaico reúne 2×3 puntos y conserva su color durante la animación."""
    letters = [DISPLAY_FONT["mosaic"].get(letter) for letter in name.lower()]
    if not letters or not all(letters):
        return None
    source = ["00".join(row) for row in zip(*letters)]
    width = min(stream.columns or 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN
    for size in range(requested_size, 1, -1):
        rows = DISPLAY_SIZES[size - 2][0]
        if rows * 3 > (stream.rows or 0) or width < rows * len(letters) * 0.9:
            continue
        columns = min(width, math.ceil(len(source[0]) * rows / 14))
        glyphs = []
        for row in range(rows):
            line = []
            for column in range(columns):
                bits = 0
                for i in range(6):
                    y = int((row * 3 + i // 2 + 0.5) * len(source) / (rows * 3))
                    x = int((column * 2 + i % 2 + 0.5) * len(source[0]) / (columns * 2))
                    if source[y][x] == "1":
                        bits |= 1 << i
                line.append(_sextant(bits))
            glyphs.append("".join(line))
        pixels = tuple(tuple(cell != " " for cell in line) for line in glyphs for _ in range(2))
        return Canvas(pixels, 0, DISPLAY_MARGIN, size, tuple(glyphs))
    return None


def header_canvas(name, effect, stream, requested_size):
    """Escala la misma máscara para los efectos propios y los de ttfx, también al redimensionar."""
    width = min(stream.columns or 80, DISPLAY_LIMIT) - 2 * DISPLAY_MARGIN
    mosaic = _mosaic_canvas(name, stream, requested_size)
    if mosaic:
        return mosaic
    glyphs = [DISPLAY_FONT["compact"].get(letter) for letter in name.lower()]
    if not glyphs or not all(glyphs):
        return None
    units = (len(glyphs[0][0]) + 1) * len(glyphs) - 1
    for size in range(requested_size, 1, -1):
        rows, minimum, maximum = DISPLAY_SIZES[size - 2]
        pixel_width = min(maximum * units, width)
        if pixel_width < minimum * units or rows * 3 > (stream.rows or 0):
            continue
        pixels = []
        for index in range(rows * 2):
            source = index * len(glyphs[0]) // (rows * 2)
            bits = "0".join(glyph[source] for glyph in glyphs)
            pixels.append([bits[column * units // pixel_width] == "1" for column in range(pixel_width)])
        return create_canvas(pixels, 0, DISPLAY_MARGIN, size)
    return fitting_canvas(name, effect, terminal_columns=stream.columns, uniform_size=True, compact=True, requested_size=1)
