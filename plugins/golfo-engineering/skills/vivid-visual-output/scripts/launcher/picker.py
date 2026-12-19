"""Selector temporal del encabezado. Usa el mismo lector que la pregunta abierta."""

from effects import visible_width
from terminal_controls import menu_page
from terminal_ui import (Button, Counter, Detail, EmptyState, Inline, Legend, Overlay, Panel,
                         TerminalUI, Text, overlay_width)

NAVIGATION = {
    "\x1b[A": "up", "\x1bOA": "up", "\x1b[B": "down", "\x1bOB": "down",
    "\x1b[5~": "pageUp", "\x1b[6~": "pageDown", "\x1b[H": "home", "\x1b[F": "end",
    "\x1b": "escape", "\r": "enter", "\n": "enter", "\x7f": "backspace", "\b": "backspace",
}
HEADER_KEYS = [['Ctrl+E', 'efectos'], ['Ctrl+G', 'paletas']]
PICKER_KEYS = (("↑/↓", "mover"), ("Enter", "elegir"), ("Esc", "volver"))


def key_rows(pairs, columns, chip, muted, *, margin=None):
    """Reparte los pares completos sin cortar una tecla de su acción."""
    ui = TerminalUI(visible_width, chip, muted)
    return ui.render(Legend(pairs, layout="row", gap=1, margin=margin or {}), max(1, columns))


class Picker:
    """Conserva su filtro y foco separados de la pregunta de fondo."""

    def __init__(self, title, options, selected):
        self.title = title
        self.options = self.matches = options
        self.index = options.index(selected)
        self.page = 1
        self.query = ""

    @property
    def selected(self):
        return self.matches[self.index] if self.matches else None

    def input(self, sequence):
        key = NAVIGATION.get(sequence, sequence)
        if key == "escape":
            return "cancel"
        if key == "enter":
            return "confirm" if self.matches else "ignore"
        if key == "backspace" or (len(key) == 1 and key.isascii() and (key.isalnum() or key in "_-")):
            self.query = self.query[:-1] if key == "backspace" else (self.query + key.lower())[:32]
            self.matches = [name for name in self.options if self.query in name.lower()]
            self.index = 0
        elif self.matches:
            if key == "home":
                self.index = 0
            elif key == "end":
                self.index = len(self.matches) - 1
            elif key == "pageUp":
                self.index = max(0, self.index - self.page)
            elif key == "pageDown":
                self.index = min(len(self.matches) - 1, self.index + self.page)
            elif key in ("up", "down"):
                self.index = (self.index + (-1 if key == "up" else 1)) % len(self.matches)
            else:
                return "ignore"
        return "preview"

    def content(self, ui, columns, available):
        position = Counter(self.index + 1 if self.matches else 0, len(self.matches), tone="accent")
        title = Inline(Text(self.title, tone="accent"), position, gap=1)
        heading = Detail(title, Text(self.query, tone="accent") if self.query else None, clip=True)
        page = menu_page(ui, max(1, columns - 1), available, heading=heading, cursor=self.index,
                         items=[Button(name, index == self.index) for index, name in enumerate(self.matches)],
                         empty=EmptyState("Sin resultados"), reserve=len(self.options),
                         legend=Legend(PICKER_KEYS, layout="row", gap=1, margin={"top": 1}))
        self.page = page.size
        return page.content

    def lines(self, columns, available, chip, muted, accent):
        ui = TerminalUI(visible_width, chip, muted, accent)
        return ui.render(self.content(ui, columns, available), columns)


def modal(menu, columns, rows, header_rows, chip, muted, accent, visible_width, move_to):
    """Superpone la caja centrada en la zona de scroll sin desplazar la pregunta."""
    width = overlay_width(columns)
    available = rows - header_rows
    if not menu or width < 24 or available < 8:
        return ""
    ui = TerminalUI(visible_width, chip, muted, accent)
    content = menu.content(ui, width - 4, max(6, available * 3 // 4 - 2))
    return Overlay(Panel(content), columns, available).draw(ui, move_to, header_rows)
