"""Filtro y ventana de opciones: funciones puras del select y el multiselect, iguales a `matching.mjs`."""

import math
from typing import List, NamedTuple, Optional, Sequence

from .text import normalize_for_match

MAXIMUM_VISIBLE_OPTIONS = 8
MINIMUM_VISIBLE_OPTIONS = 3
NAME_PREFIX_RANK, NAME_RANK, DESCRIPTION_RANK = 0, 1, 2


VARIATION_SELECTOR = "️"


class Choice(NamedTuple):
    """`value` vuelve del prompt y va al comando equivalente; `label` se ve (por defecto, `value`).

    `icon` es un emoji opcional delante de la etiqueta cuando el valor tiene uno obvio (una bandera para un país,
    `🧪` para test, `🚨` para producción). Se muestra solo si todas las opciones del grupo traen uno y hay color;
    si no, queda la palabra sola. No entra al filtro.
    """

    value: str
    label: Optional[str] = None
    description: str = ""
    icon: str = ""

    @property
    def shown_label(self) -> str:
        return self.label if self.label is not None else self.value


def choices_show_icons(choices: Sequence[Choice], colorful: bool) -> bool:
    """Si el grupo muestra emojis: todas las opciones traen `icon` (todo o nada, así las etiquetas quedan
    alineadas) y la salida tiene color (sin color, o con `NO_COLOR`, queda la palabra sola)."""
    return colorful and len(choices) > 0 and all((choice.icon or "").strip() for choice in choices)


def display_label(choice: Choice, show_icons: bool) -> str:
    """La etiqueta que se dibuja: `🚨 producción` si el grupo muestra emojis. El emoji va junto a la palabra,
    nunca en su lugar, y sin U+FE0F (algunas terminales le dan otro ancho y desalinean la fila)."""
    if not show_icons or not choice.icon:
        return choice.shown_label
    return f"{choice.icon.replace(VARIATION_SELECTOR, '').strip()} {choice.shown_label}"


class Window(NamedTuple):
    start: int
    end: int
    hidden_above: int
    hidden_below: int


def rank_choices(choices: Sequence[Choice], query: str) -> List[int]:
    """Posiciones que coinciden, sin mayúsculas ni acentos: primero las que empiezan con lo escrito (etiqueta o
    valor), después las que lo contienen y al final las que solo lo tienen en la descripción."""
    needle = normalize_for_match(query)
    if not needle:
        return list(range(len(choices)))
    ranked = []
    for index, choice in enumerate(choices):
        names = [normalize_for_match(choice.shown_label), normalize_for_match(choice.value)]
        if any(name.startswith(needle) for name in names):
            ranked.append((NAME_PREFIX_RANK, index))
        elif any(needle in name for name in names):
            ranked.append((NAME_RANK, index))
        elif needle in normalize_for_match(choice.description or ""):
            ranked.append((DESCRIPTION_RANK, index))
    return [index for _rank, index in sorted(ranked)]


def visible_window(cursor: int, total: int, size: int) -> Window:
    """`size` filas con el resaltado en el medio, pegadas al principio o al final en los bordes."""
    rows = max(0, min(size, total))
    start = max(0, min(cursor - rows // 2, total - rows))
    return Window(start, start + rows, start, total - start - rows)


def window_size(terminal_rows: float, fixed_rows: int, maximum: int = MAXIMUM_VISIBLE_OPTIONS,
                minimum: int = MINIMUM_VISIBLE_OPTIONS, total: float = math.inf) -> int:
    """Opciones que entran: filas de la terminal menos las fijas del prompt, como mucho `maximum`.

    Devuelve 0 si no entran ni `minimum` opciones (o la lista entera, si es más corta): ahí la pregunta va como
    menú numerado, que no se redibuja y no lo rompe el scroll.
    """
    available = maximum if math.isinf(terminal_rows) else terminal_rows - fixed_rows
    if available < min(minimum, total):
        return 0
    return int(min(maximum, available))
