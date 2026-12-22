"""Filtro y ventana de opciones: funciones puras del select y el multiselect, iguales a `matching.mjs`."""

import math
from typing import List, NamedTuple, Optional, Sequence

from .text import normalize_for_match
from .terminal_ui import TerminalUI
from .terminal_controls import IconLabel, Window, visible_window, physical_window

MAXIMUM_VISIBLE_OPTIONS = math.inf
MINIMUM_VISIBLE_OPTIONS = 3
# Con menos opciones, los títulos de grupo ocupan más de lo que ordenan.
MINIMUM_GROUPED_OPTIONS = 6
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
    return TerminalUI().render(IconLabel(icon, choice.shown_label, icon_width=2), 1)[0]


def option_groups(groups, total: int):
    """Títulos que corresponde mostrar, como `(posición, título)`. Una lista corta o un solo grupo van sin títulos."""
    previous = -1
    for position, title in groups:
        if type(position) is not int or position <= previous or position >= total or (previous < 0 and position != 0) or not (title or "").strip():
            raise TypeError("select: groups lleva (posición, título), desde 0 y en orden creciente dentro de las opciones")
        previous = position
    return [] if total < MINIMUM_GROUPED_OPTIONS or len(groups) < 2 else list(groups)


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
