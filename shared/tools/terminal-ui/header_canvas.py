"""Rasteriza la fuente de título al tamaño disponible. No accede a la sesión ni al teclado."""

import json
import math
from pathlib import Path

if __package__:
    from .effects import Canvas, create_canvas, fitting_canvas
else:
    from effects import Canvas, create_canvas, fitting_canvas

DISPLAY_FONT = json.loads(Path(__file__).with_name("display-font.json").read_text(encoding="utf-8"))
HEADER_FONTS = tuple(DISPLAY_FONT["fonts"])
DEFAULT_FONT = HEADER_FONTS[0]
# Filas de terminal, escala horizontal mínima y máxima.
DISPLAY_SIZES = ((4, 1, 3), (7, 1.5, 6), (10, 3, 9))
LARGEST_SIZE = len(DISPLAY_SIZES) + 1
DISPLAY_LIMIT = 180
MINIMUM_STYLED_PIXELS = 8
DISPLAY_MARGIN = 2


def _sextant(bits: int) -> str:
    """Los patrones vacío, izquierdo, derecho y lleno ya existían antes de los sextantes."""
    if bits in (0, 21, 42, 63):
        return {0: " ", 21: "▌", 42: "▐", 63: "█"}[bits]
    return chr(0x1FB00 + bits - 1 - (bits > 21) - (bits > 42))


def _stencil(source, width, height, style):
    """Resuelve las variantes sobre la cuadrícula final de 2×3 puntos por celda."""
    mask = []
    for y in range(height):
        # Al bajar a dos filas, conservar la barra central de E, H y el guion.
        center = style and height < len(source) and y == height / 2
        row = source[len(source) // 2 if center else int((y + 0.5) * len(source) / height)]
        if style and width < len(row):
            reduced = [False] * width
            for x, value in enumerate(row):
                if value == "1":
                    reduced[int((x + 0.5) * width / len(row))] = True
            mask.append(reduced)
        else:
            mask.append([row[int((x + 0.5) * len(row) / width)] == "1" for x in range(width)])
    thickness = max(1, height // 12)

    def lit(x, y):
        line = mask[y]
        ink = line[x]
        if style == "bold":
            return ink or (x >= thickness and line[x - thickness])
        if style == "inverse":
            return not ink
        if style == "dots":
            return ink and (x + y) % 2 == 0
        if style == "lines":
            return ink and y % 3 != 1
        if style == "cut":
            return ink and y not in (height // 3, 2 * height // 3)
        if style == "shadow":
            return ink or (y >= thickness and x >= thickness * 2 and mask[y - thickness][x - thickness * 2])
        if style == "outline":
            if height < 7:
                return ink or (y in (0, height - 1) and x > 0 and line[x - 1])
            return ink and not (0 < x < width - 1 and 0 < y < height - 1 and
                                line[x - 1] and line[x + 1] and mask[y - 1][x] and mask[y + 1][x])
        return ink
    return lit


def _rasterize(source, columns, rows, size, margin, style=None):
    lit = _stencil(source, columns * 2, rows * 3, style)
    glyphs = []
    for row in range(rows):
        line = []
        for column in range(columns):
            bits = 0
            for i in range(6):
                if lit(column * 2 + i % 2, row * 3 + i // 2):
                    bits |= 1 << i
            line.append(_sextant(bits))
        glyphs.append("".join(line))
    pixels = tuple(tuple(cell != " " for cell in line) for line in glyphs for _ in range(2))
    return Canvas(pixels, 0, margin, size, tuple(glyphs))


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
        return _rasterize(source, columns, rows, size, DISPLAY_MARGIN)
    return None


def _original_canvas(name, effect, stream, requested_size):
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


def header_canvas(name, effect, stream, requested_size, font=DEFAULT_FONT):
    """Mide una sola caja para todas las fuentes. La vista previa conserva la posición de la pregunta."""
    canvas = _original_canvas(name, effect, stream, requested_size)
    if not canvas or font == DEFAULT_FONT or font not in HEADER_FONTS:
        return canvas
    face = DISPLAY_FONT["fonts"][font]
    alphabet = DISPLAY_FONT[face["alphabet"]]
    letters = [alphabet[letter] for letter in name.lower()]
    source = ["0".join(values) for values in zip(*letters)]
    style = face.get("style", "plain")
    # Una trama, un corte o una sombra necesitan más puntos de los que hay en dos filas: ahí queda la letra lisa.
    if canvas.pixel_height < MINIMUM_STYLED_PIXELS:
        style = face.get("smallStyle", style)
    if style == "inverse":
        border = "0" * (len(source[0]) + 2)
        source = [border, *("0" + line + "0" for line in source), border]
    return _rasterize(source, canvas.pixel_width, canvas.pixel_height // 2, canvas.size, canvas.margin_columns, style)
