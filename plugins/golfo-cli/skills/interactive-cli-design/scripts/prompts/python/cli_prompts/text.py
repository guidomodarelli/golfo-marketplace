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


def _graphemes(text: str):
    """Agrupa cada carácter con sus marcas, el selector de emoji y las uniones ZWJ (aproximación sin dependencias)."""
    current = ""
    join_next = False
    for character in text:
        attaches = bool(current) and (
            unicodedata.combining(character)
            or character in (EMOJI_PRESENTATION_SELECTOR, ZERO_WIDTH_JOINER)
            or join_next
        )
        if attaches:
            current += character
        else:
            if current:
                yield current
            current = character
        join_next = character == ZERO_WIDTH_JOINER
    if current:
        yield current


def grapheme_width(grapheme: str) -> int:
    """2 para anchos (CJK, emojis anchos o con selector de emoji), 0 para marcas sueltas, 1 para el resto."""
    if not grapheme or all(unicodedata.combining(character) for character in grapheme):
        return 0
    if EMOJI_PRESENTATION_SELECTOR in grapheme:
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
