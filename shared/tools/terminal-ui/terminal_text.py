"""Texto visible en una terminal: quitar escapes, medir celdas, cortar y normalizar para filtrar."""

import re
import unicodedata

ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[78]")
RESET = "\x1b[0m"
# Marcas de la búsqueda. 27 y 24 apagan solo su marca: el color y la negrita siguen.
MATCH_MARKS = {"inverse": ("\x1b[7m", "\x1b[27m"), "underline": ("\x1b[4m", "\x1b[24m")}
ELLIPSIS = "…"
EMOJI_PRESENTATION_SELECTOR = "️"
ZERO_WIDTH_JOINER = "‍"


def strip_ansi(text: str) -> str:
    """Quita las secuencias de color y de cursor."""
    return ANSI_ESCAPE_PATTERN.sub("", str(text))


def normalize_for_match(text: str) -> str:
    """Texto para comparar al filtrar: sin escapes, sin acentos y en minúsculas (`México` → `mexico`)."""
    decomposed = unicodedata.normalize("NFD", strip_ansi(text))
    return "".join(character for character in decomposed if not unicodedata.category(character).startswith("M")).lower()


def edited_text(text: str, key: str) -> str:
    """Lo escrito después de una tecla de borrado: `backspace` (la letra), `deleteWord` (la palabra) o `clearLine`."""
    if key == "backspace":
        return text[:-1]
    if key == "deleteWord":
        return re.sub(r"\S*\Z", "", text.rstrip())
    return "" if key == "clearLine" else text


def _visible_tokens(text):
    """Cada escape y cada carácter visible, en orden: `(texto, es_escape)`."""
    position = 0
    for match in ANSI_ESCAPE_PATTERN.finditer(text):
        yield from ((character, False) for character in text[position:match.start()])
        yield match.group(0), True
        position = match.end()
    yield from ((character, False) for character in text[position:])


def _resets_style(escape):
    return escape in ("\x1b[m", RESET) or escape.startswith("\x1b[0;")


def highlight_characters(text: str, positions, mark="inverse") -> str:
    """Marca los caracteres visibles de `positions` (`inverse` o `underline`) y conserva los colores propios del texto. Si
    un reinicio interno apaga la marca, la próxima letra marcada la vuelve a encender, sin pares vacíos."""
    on, off = MATCH_MARKS[mark]
    result, lit, index = "", False, 0
    for token, is_escape in _visible_tokens(text):
        if is_escape:
            lit = lit and not _resets_style(token)
        else:
            if (index in positions) != lit:
                lit = not lit
                result += on if lit else off
            index += 1
        result += token
    return result + (off if lit else "")

def highlighted_characters(text: str, mark="inverse"):
    """Las posiciones que marcó `highlight_characters`, para volver a marcarlas al partir una línea."""
    on, off = MATCH_MARKS[mark]
    positions, lit, index = set(), False, 0
    for token, is_escape in _visible_tokens(text):
        if is_escape:
            lit = token == on or (lit and token != off and not _resets_style(token))
        else:
            if lit:
                positions.add(index)
            index += 1
    return positions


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


def highlighted_lines(text, width):
    """`physical_lines` de una sola línea, con el resaltado de la búsqueda en cada parte."""
    marked = {mark: highlighted_characters(text, mark) for mark in MATCH_MARKS}
    lines, start = [], 0
    for line in physical_lines(text, width):
        length = len(line)
        for mark, positions in marked.items():
            line = highlight_characters(line, {position - start for position in positions}, mark)
        lines.append(line)
        start += length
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
