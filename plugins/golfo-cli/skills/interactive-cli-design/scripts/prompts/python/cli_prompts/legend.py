"""Leyenda de teclas: qué pares lleva según el widget y su estado, y cómo se parte sin cortar un par."""

from typing import Callable, List, Sequence, Tuple

from .terminal_ui import Legend, TerminalUI
from .text import visible_width

Pair = Tuple[str, str]

LEGEND_PAIRS = {
    "move": ("↑/↓", "mover"),
    "mark": ("Espacio", "marcar"),
    "choose": ("Enter", "elegir"),
    "confirm": ("Enter", "confirmar"),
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
            pairs += [LEGEND_PAIRS["erase"], LEGEND_PAIRS["clear"]] if query else []
    return pairs + list(shortcuts)


def layout_legend(pairs: Sequence[Pair], columns: int, paint_key: Callable[[str], str] = lambda key: f"[{key}]",
                  paint_muted: Callable[[str], str] = lambda text: text) -> List[str]:
    """Renglones de `columns - 1` celdas como máximo; un par nunca se corta ni un renglón empieza con separador."""
    return shortcut_columns(pairs, columns, paint_key, paint_muted)


def shortcut_columns(pairs, columns, paint_key, paint_muted):
    """Conserva la API de los kits anteriores."""
    return TerminalUI(visible_width, paint_key, paint_muted).render(Legend(pairs, gap=3), max(1, columns - 1))
