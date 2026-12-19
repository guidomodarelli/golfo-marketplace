"""Texto visible en una terminal: quitar escapes, medir celdas, cortar y normalizar para filtrar."""

import re
import unicodedata

ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[78]")
RESET = "\x1b[0m"
ELLIPSIS = "…"
EMOJI_PRESENTATION_SELECTOR = "️"
ZERO_WIDTH_JOINER = "‍"


def strip_ansi(text: str) -> str:
    """Quita las secuencias de color y de cursor."""
    return ANSI_ESCAPE_PATTERN.sub("", str(text))


def normalize_for_match(text: str) -> str:
    """Texto para comparar al filtrar: sin escapes, sin acentos y en minúsculas (`México` → `mexico`)."""
    decomposed = unicodedata.normalize("NFD", strip_ansi(text).casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _regional(character):
    return "\U0001f1e6" <= character <= "\U0001f1ff"


def _mark(character):
    return unicodedata.category(character).startswith("M") or "\u200b" <= character <= "\u200f"


def _graphemes(text: str):
    """Aproxima Intl.Segmenter sin dependencias. Conserva marcas, tonos, ZWJ y banderas completas."""
    current = ""
    for character in text:
        attaches = current and (
            _mark(character)
            or "\U0001f3fb" <= character <= "\U0001f3ff"
            or current.endswith(ZERO_WIDTH_JOINER)
            or (len(current) == 1 and _regional(current) and _regional(character))
        )
        if attaches:
            current += character
        else:
            if current:
                yield current
            current = character
    if current:
        yield current


def grapheme_width(grapheme: str) -> int:
    """Dos celdas para anchos, banderas y emojis, cero para marcas sueltas y una para el resto."""
    if not grapheme or all(map(_mark, grapheme)):
        return 0
    if _regional(grapheme[0]) or EMOJI_PRESENTATION_SELECTOR in grapheme:
        return 2
    return 2 if unicodedata.east_asian_width(grapheme[0]) in ("W", "F") else 1


def visible_width(text: str) -> int:
    """Celdas visibles de un texto, sin contar los escapes."""
    return sum(grapheme_width(grapheme) for grapheme in _graphemes(strip_ansi(text)))


def truncate_to_width(text: str, width: int) -> str:
    """Corta un texto, con o sin color, para que entre en `width` celdas; los escapes se copian enteros."""
    if visible_width(text) <= width:
        return text
    limit = max(0, width - 1)
    result, used, painted, position = "", 0, False, 0
    for match in ANSI_ESCAPE_PATTERN.finditer(text + "\x1b[m"):
        for grapheme in _graphemes(text[position:match.start()]):
            grapheme_cells = grapheme_width(grapheme)
            if used + grapheme_cells > limit:
                return result + (RESET if painted else "") + (ELLIPSIS if width > 0 else "")
            result += grapheme
            used += grapheme_cells
        if match.end() <= len(text):
            result += match.group(0)
            painted = True
        position = match.end()
    return result


def normalize_line_breaks(text):
    """Convierte los finales CRLF, CR y LF antes de contar las filas o medir los grafemas."""
    return str(text).replace("\r\n", "\n").replace("\r", "\n")


def physical_lines(text, width):
    """Ajusta por grafemas y conserva todos los datos y los saltos explícitos."""
    lines = [""]
    used = 0
    for glyph in _graphemes(normalize_line_breaks(strip_ansi(text))):
        cells = grapheme_width(glyph)
        if glyph == "\n" or (used and used + cells > width):
            lines.append("")
            used = 0
        if glyph != "\n":
            lines[-1] += glyph
            used += cells
    return lines


def word_lines(text, width, *, measure=visible_width, split_long=False):
    """Ajusta por palabras sin contar escapes. Los encabezados pueden partir palabras largas por grafema."""
    lines = []
    current = ""
    used = 0
    for word in strip_ansi(text).split():
        cells = measure(word)
        if current and used + 1 + cells <= width:
            current += " " + word
            used += 1 + cells
            continue
        if current:
            lines.append(current)
        if split_long and cells > width:
            parts = physical_lines(word, width)
            current = parts.pop()
            lines.extend(parts)
            used = measure(current)
        else:
            current, used = word, cells
    lines.append(current)
    return lines


def cell_slice(text, start, end):
    """Recorta el fondo del panel sin partir glifos que cruzan sus bordes."""
    result = ""
    column = 0
    for glyph in _graphemes(strip_ansi(text)):
        following = column + grapheme_width(glyph)
        overlap = min(end, following) - max(start, column)
        if overlap > 0:
            result += glyph if start <= column and following <= end else " " * overlap
        column = following
    return result
