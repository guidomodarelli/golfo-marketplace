"""Lee una lista en pantalla: qué se escribió, qué opciones hay, cuál tiene el foco y qué celdas están marcadas.

Lo usan los perfiles que mandan teclas y comparan la pantalla de antes con la de después."""
from dataclasses import dataclass, field
import re
import unicodedata

from choices import ANSWERED, COUNTER, NAVIGATION_LABELS, POINTER, ROW, SCROLL, is_option, is_subtitle, is_title, option_name
from controls import is_muted
from pty_harness import ScreenEmulator
from rules import BOX

SUGGESTIONS = re.compile(r"quisiste decir", re.IGNORECASE)
MARKED = re.compile(r"\b(\d+)\s+marcadas?\b", re.IGNORECASE)
TYPED = re.compile(r"› ?(?P<typed>.*?)(?: +(?:· +)?\d+/\d+.*)?$")
OTHER = "Otro"


def normalized(text):
    """Sin mayúsculas ni acentos, para comparar como tiene que comparar el filtro."""
    return "".join(character for character in unicodedata.normalize("NFD", text) if not unicodedata.combining(character)).casefold()


def is_scattered(text, letters):
    """Si las letras están en el texto en ese orden, juntas o separadas."""
    remaining = iter(normalized(text))
    return all(letter in remaining for letter in normalized(letters))


@dataclass
class Item:
    row: int
    name: str
    text: str
    is_focused: bool
    is_marked: bool
    is_suggestion: bool

    def contains(self, text):
        return normalized(text) in normalized(self.name)


@dataclass
class ListView:
    """Una pregunta con lista. `items` son las opciones a la vista, sin «Volver»."""

    screen: ScreenEmulator
    lines: list
    heading: int
    items: list = field(default_factory=list)
    navigation: list = field(default_factory=list)
    titles: list = field(default_factory=list)
    scrolls: list = field(default_factory=list)
    is_empty: bool = False

    @property
    def is_open(self):
        return self.heading is not None

    @property
    def heading_text(self):
        return self.lines[self.heading] if self.is_open else ""

    @property
    def typed(self):
        """Lo escrito en el renglón de la pregunta, o "" si no hay nada."""
        match = TYPED.search(self.heading_text)
        return match["typed"].strip() if match else ""

    @property
    def matches(self):
        return [item for item in self.items if not item.is_suggestion]

    @property
    def names(self):
        return [item.name for item in self.items]

    @property
    def focused(self):
        return next((item for item in self.items if item.is_focused), None)

    @property
    def marks(self):
        return {item.name for item in self.items if item.is_marked}

    @property
    def marked_count(self):
        match = MARKED.search(self.heading_text)
        return int(match[1]) if match else None

    @property
    def position(self):
        match = COUNTER.search(re.sub(r"\[\d+/\d+\]", "", self.heading_text))
        return (int(match[1]), int(match[2])) if match else None

    @property
    def total(self):
        """Cuántas opciones quedan, contando las que la ventana no muestra."""
        return len(self.matches) + sum(count for _, _, count in self.scrolls)

    def find(self, text):
        return next((item for item in self.items if item.contains(text)), None)

    def cells(self, item):
        """Las celdas de la etiqueta de una opción, sin la descripción."""
        start = self.lines[item.row].index(item.name)
        return self.screen.screen[item.row][start:start + len(item.name)]

    @property
    def counts_right(self):
        """El contador dice la posición del foco y el total, también las opciones que la ventana no muestra."""
        if not self.position or not self.focused:
            return False
        above = sum(count for _, arrow, count in self.scrolls if arrow == "↑")
        return self.position == (above + self.matches.index(self.focused) + 1, self.total)

    @property
    def is_at_end(self):
        """El foco está en la última opción, que puede ser «Volver», y no queda ninguna oculta debajo."""
        last = max([*self.items, *self.navigation], key=lambda item: item.row, default=None)
        return last is not None and last.is_focused and not any(arrow == "↓" for _, arrow, _ in self.scrolls)

    def highlighted(self, item):
        """Las letras marcadas como corresponde: inverso en la fila enfocada y subrayado en las demás. `None` si alguna usa el otro estilo."""
        marks = [(cell, getattr(cell, "inverse", False), getattr(cell, "underline", False)) for cell in self.cells(item) if cell != " "]
        if any(underline if item.is_focused else inverse for _, inverse, underline in marks):
            return None
        return "".join(cell for cell, inverse, underline in marks if inverse or underline)


def read_list(process, question):
    screen = process.snapshot()
    lines = screen.viewport().splitlines()
    heading = max((row for row, line in enumerate(lines) if question in line and not ANSWERED.match(line)), default=None)
    view = ListView(screen, lines, heading)
    if heading is None:
        return view
    is_suggestion = False
    for row in range(heading + 1, len(lines)):
        line = lines[row]
        scroll = SCROLL.match(line)
        if scroll:
            view.scrolls.append((row, scroll[1], int(scroll[2])))
        elif is_title(lines, row) or is_subtitle(lines, row):
            view.titles.append(row)
            is_suggestion = bool(SUGGESTIONS.search(line))
        elif is_option(lines, row):
            is_focused = line.startswith(POINTER)
            cells = [cell for cell in screen.screen[row] if cell != " "]
            if not is_focused and cells and all(map(is_muted, cells)):
                view.is_empty = True
                continue
            box = BOX.match(line)
            item = Item(row, option_name(line), ROW.match(line)[1], is_focused, bool(box) and box[1] == "◉", is_suggestion)
            (view.navigation if item.name in NAVIGATION_LABELS else view.items).append(item)
        elif line.strip():
            break  # la leyenda
    return view


def has_answer(lines, question):
    """Los renglones que resumen la respuesta de esa pregunta."""
    return [line for line in lines if question in line and ANSWERED.match(line)]
