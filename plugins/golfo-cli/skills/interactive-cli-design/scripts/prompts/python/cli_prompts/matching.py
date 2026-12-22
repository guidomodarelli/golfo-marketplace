"""Opciones, emojis y grupos del select y el multiselect: funciones puras, iguales a `matching.mjs`."""

import math
from typing import NamedTuple, Optional, Sequence

from .text import strip_ansi
from .terminal_ui import TerminalUI
from .terminal_controls import MINIMUM_VISIBLE_OPTIONS, IconLabel, Window, physical_window, visible_window, window_size

MAXIMUM_VISIBLE_OPTIONS = math.inf
# Con menos opciones, los títulos de grupo ocupan más de lo que ordenan.
MINIMUM_GROUPED_OPTIONS = 6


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


def option_subgroups(subgroups, total: int):
    """Títulos de segundo nivel, como `(posición, título)`. Un subgrupo termina donde empieza otro o cambia el grupo, y
    puede haber opciones sueltas antes del primero."""
    previous = -1
    for position, title in subgroups:
        if type(position) is not int or not previous < position < total or not (title or "").strip():
            raise TypeError("select: subgroups lleva (posición, título), en orden creciente dentro de las opciones")
        previous = position
    return [] if total < MINIMUM_GROUPED_OPTIONS else list(subgroups)


def shown_characters(display: str, choice: Choice, characters):
    """Las posiciones que coinciden en la etiqueta, corridas por el emoji que va delante al dibujarla."""
    offset = len(strip_ansi(display)) - len(strip_ansi(choice.shown_label))
    return frozenset(position + offset for position in characters)
