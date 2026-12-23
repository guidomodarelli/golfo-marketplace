"""Cuántas celdas calcula cli-audit para un texto, con la misma tabla (`width-data.json`) que el kit de terminal.

`VIS068` compara este cálculo con el de una terminal real (`real_terminal.py`)."""

import bisect
import json
from pathlib import Path

ZERO_WIDTH_JOINER, TEXT_PRESENTATION, EMOJI_PRESENTATION, KEYCAP = "\u200d", "\ufe0e", "\ufe0f", "\u20e3"
RANGES = json.loads(Path(__file__).with_name("width-data.json").read_text(encoding="utf-8"))
STARTS = {name: [start for start, _ in RANGES[name]] for name in ("combining", "spacing", "wide")}


def is_in(name, character):
    index = bisect.bisect_right(STARTS[name], ord(character)) - 1
    return index >= 0 and ord(character) <= RANGES[name][index][1]


def is_regional(character):
    return "\U0001f1e6" <= character <= "\U0001f1ff"


def joins(previous, character):
    """Si `character` se dibuja en el mismo glifo que lo anterior: marcas, tonos de piel, uniones y banderas."""
    return (is_in("combining", character) or is_in("spacing", character)
            or character in (TEXT_PRESENTATION, EMOJI_PRESENTATION, ZERO_WIDTH_JOINER)
            or "\U0001f3fb" <= character <= "\U0001f3ff"
            or previous.endswith(ZERO_WIDTH_JOINER)
            or is_regional(character) and len(previous) == 1 and is_regional(previous))


def glyphs(text):
    """Los glifos de un texto sin escapes, en orden."""
    found = []
    for character in text:
        if found and joins(found[-1], character):
            found[-1] += character
        else:
            found.append(character)
    return found


def glyph_width(glyph):
    if is_regional(glyph[0]) or any(mark in glyph for mark in (EMOJI_PRESENTATION, ZERO_WIDTH_JOINER, KEYCAP)):
        return 2
    return 0 if is_in("combining", glyph[0]) else 2 if is_in("wide", glyph[0]) else 1


def width(text):
    """Celdas de un texto sin escapes."""
    return sum(map(glyph_width, glyphs(text)))
