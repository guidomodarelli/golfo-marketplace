"""Filtro y ventana de opciones: funciones puras del select y el multiselect, iguales a `matching.mjs`."""

import math
from typing import List, NamedTuple, Optional, Sequence

from .text import normalize_for_match, visible_width

MAXIMUM_VISIBLE_OPTIONS = math.inf
MINIMUM_VISIBLE_OPTIONS = 3
NAME_PREFIX_RANK, NAME_RANK, DESCRIPTION_RANK = 0, 1, 2


DEFAULT_CHOICE_ICON = "🔹"


class Choice(NamedTuple):
    """`value` vuelve del prompt y va al comando equivalente; `label` se ve (por defecto, `value`).

    `icon` es un emoji opcional delante de la etiqueta cuando el valor tiene uno obvio (una bandera para un país,
    `🧪` para test, `🚨` para producción). Si falta, se usa el emoji común. Sin color queda la palabra sola. No entra al filtro.
    """

    value: str
    label: Optional[str] = None
    description: str = ""
    icon: str = ""

    @property
    def shown_label(self) -> str:
        return self.label if self.label is not None else self.value


def choices_show_icons(choices: Sequence[Choice], colorful: bool) -> bool:
    """Las listas con color siempre muestran un emoji por opción."""
    return colorful and bool(choices)


def display_label(choice: Choice, show_icons: bool) -> str:
    """La etiqueta que se dibuja: `🚨 producción` si el grupo muestra emojis. El emoji va junto a la palabra,
    nunca en su lugar, con su ancho visible."""
    if not show_icons:
        return choice.shown_label
    icon = (choice.icon or '').strip() or DEFAULT_CHOICE_ICON
    return f"{icon}{' ' * max(1, 3 - visible_width(icon))}{choice.shown_label}"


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
    return min(maximum, available)


def physical_window(heights, cursor, capacity):
    """Centrar por filas físicas. Los indicadores solo ocupan lugar si hay desborde."""
    if sum(heights) <= capacity:
        return visible_window(cursor, len(heights), len(heights))
    start, end = cursor, cursor + 1
    remaining = capacity - 2 - heights[cursor]
    while remaining > 0:
        if start and heights[start - 1] <= remaining:
            start -= 1
            remaining -= heights[start]
        elif end >= len(heights) or heights[end] > remaining:
            break
        if end < len(heights) and heights[end] <= remaining:
            remaining -= heights[end]
            end += 1
    return Window(start, end, start, len(heights) - end)
