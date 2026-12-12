"""Leyenda de teclas: qué pares lleva según el widget y su estado, y cómo se parte sin cortar un par."""

from typing import Callable, List, Sequence, Tuple

from .text import visible_width

Pair = Tuple[str, str]

LEGEND_PAIRS = {
    "move": ("↑/↓", "mover"),
    "mark": ("Espacio", "marcar"),
    "choose": ("Enter", "elegir"),
    "confirm": ("Enter", "confirmar"),
    "type": ("escribí", "filtrar"),
    "erase": ("Backspace", "borrar"),
    "clear": ("Esc", "limpiar"),
    "empty": ("Esc", "vaciar"),
    "back": ("Esc", "volver a la lista"),
    "yes": ("s", "sí"),
    "no": ("n", "no"),
}
LEGEND_SEPARATOR = " · "


def legend_pairs(kind: str, filterable: bool = True, query: str = "", value: str = "", default_yes: bool = False,
                 shortcuts: Sequence[Pair] = ()) -> List[Pair]:
    """Pares que valen ahora (`kind`: select, multiselect, text, other o confirm) y al final los atajos globales."""
    pairs: List[Pair] = []
    if kind == "confirm":
        pairs += [LEGEND_PAIRS["yes"], LEGEND_PAIRS["no"], ("Enter", "sí" if default_yes else "no")]
    elif kind in ("text", "other"):
        pairs.append(LEGEND_PAIRS["confirm"])
        if value:
            pairs += [LEGEND_PAIRS["erase"], LEGEND_PAIRS["empty"]]
        elif kind == "other":
            pairs.append(LEGEND_PAIRS["back"])
    else:
        pairs.append(LEGEND_PAIRS["move"])
        if kind == "multiselect":
            pairs.append(LEGEND_PAIRS["mark"])
        pairs.append(LEGEND_PAIRS["confirm" if kind == "multiselect" else "choose"])
        if filterable:
            pairs += [LEGEND_PAIRS["erase"], LEGEND_PAIRS["clear"]] if query else [LEGEND_PAIRS["type"]]
    return pairs + list(shortcuts)


def layout_legend(pairs: Sequence[Pair], columns: int, paint_key: Callable[[str], str] = lambda key: f"[{key}]",
                  paint_muted: Callable[[str], str] = lambda text: text) -> List[str]:
    """Renglones de `columns - 1` celdas como máximo; un par nunca se corta ni un renglón empieza con separador."""
    if len(pairs) >= 6:
        return shortcut_columns(pairs, columns, paint_key, paint_muted)
    maximum_width = max(1, columns - 1)
    separator_width = visible_width(LEGEND_SEPARATOR)
    lines: List[str] = []
    current, current_width = "", 0
    for key, action in pairs:
        piece = f"{paint_key(key)} {paint_muted(action)}"
        piece_width = visible_width(piece)
        if current and current_width + separator_width + piece_width > maximum_width:
            lines.append(current)
            current, current_width = "", 0
        if current:
            current += paint_muted(LEGEND_SEPARATOR)
            current_width += separator_width
        current += piece
        current_width += piece_width
    if current:
        lines.append(current)
    return lines


SHORTCUT_GAP = 3
MAX_SHORTCUT_COLUMNS = 4


def shortcut_columns(pairs, columns, paint_key, paint_muted):
    """Distribuye los pares de arriba abajo. Alinea teclas y acciones en cada columna por ancho visible."""
    if not pairs:
        return []
    entries = [(paint_key(key), paint_muted(label)) for key, label in pairs]
    for count in range(min(MAX_SHORTCUT_COLUMNS, len(entries)), 0, -1):
        height, extra = divmod(len(entries), count)
        blocks = []
        start = 0
        for index in range(count):
            end = start + height + int(index < extra)
            group = entries[start:end]
            key_width = max(visible_width(key) for key, _ in group)
            lines = [" " * (key_width - visible_width(key)) + key + " " + label for key, label in group]
            blocks.append((lines, max(map(visible_width, lines))))
            start = end
        if sum(width for _, width in blocks) + SHORTCUT_GAP * (count - 1) < columns or count == 1:
            output = []
            for row in range(height + int(extra > 0)):
                parts = []
                for lines, width in blocks:
                    if row < len(lines):
                        line = lines[row]
                        parts.append(line + " " * (width - visible_width(line)))
                output.append((" " * SHORTCUT_GAP).join(parts).rstrip())
            return output
