"""Selector temporal del encabezado. Usa el mismo lector que la pregunta abierta."""

import json
from pathlib import Path

if __package__:
    from .header_palette import CUSTOM_PALETTE
    from .effects import visible_width
    from .terminal_controls import menu_page, navigation_key
    from .terminal_text import edited_text
    from .terminal_ui import (Button, Counter, Detail, EmptyState, Inline, Legend, Overlay, Panel,
                             TerminalUI, Text, overlay_width)
else:
    from header_palette import CUSTOM_PALETTE
    from effects import visible_width
    from terminal_controls import menu_page, navigation_key
    from terminal_text import edited_text
    from terminal_ui import (Button, Counter, Detail, EmptyState, Inline, Legend, Overlay, Panel,
                             TerminalUI, Text, overlay_width)

HEADER_CONTROLS = json.loads(Path(__file__).with_name("header-controls.json").read_text(encoding="utf-8"))
HEADER_KEYS = [(action["key"], action["title"].lower()) for action in HEADER_CONTROLS["actions"]]
PICKER_KEYS = (("↑/↓", "mover"), ("Enter", "elegir"), ("Esc", "volver"))


def key_rows(pairs, columns, chip, muted, *, margin=None):
    """Reparte los pares completos sin cortar una tecla de su acción."""
    ui = TerminalUI(visible_width, chip, muted)
    return ui.render(Legend(pairs, layout="row", gap=1, margin=margin or {}), max(1, columns))


class Picker:
    """Conserva su filtro y foco separados de la pregunta de fondo."""

    def __init__(self, title, options, selected, editor=None):
        self.editor = editor
        self.keys = (*PICKER_KEYS, ("Tab", "personalizar")) if editor else PICKER_KEYS
        self.title = title
        self.options = self.matches = options
        self.index = options.index(selected)
        self.page = 1
        self.query = ""

    @property
    def colors(self):
        return (self.editor.colors_in_draft or self.editor.custom) if self.editor else None

    @property
    def selected(self):
        if self.editor and self.editor.draft is not None:
            return CUSTOM_PALETTE
        return self.matches[self.index] if self.matches else None

    def input(self, sequence):
        if self.editor:
            action = self.editor.input(sequence, self.selected)
            if action:
                return action
        key = navigation_key(sequence)
        if key == "escape":
            return "cancel"
        if key == "enter":
            return "confirm" if self.matches else "ignore"
        erases = key in ("backspace", "deleteWord", "clearLine")
        if erases or (len(key) == 1 and key.isascii() and (key.isalnum() or key in "_-")):
            self.query = edited_text(self.query, key) if erases else (self.query + key.lower())[:32]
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
        if self.editor and self.editor.draft is not None:
            return self.editor.content(columns - 1)
        position = Counter(self.index + 1 if self.matches else 0, len(self.matches), tone="accent")
        title = Inline(Text(self.title, tone="accent"), position, gap=1)
        heading = Detail(title, Text(self.query, tone="accent") if self.query else None, clip=True)
        page = menu_page(ui, max(1, columns - 1), available, heading=heading, cursor=self.index,
                         items=[self.editor.option(name, index == self.index, columns - 1) if self.editor
                                else Button(name, index == self.index) for index, name in enumerate(self.matches)],
                         empty=EmptyState("Sin resultados"), reserve=len(self.options),
                         legend=Legend(self.keys, layout="row", gap=1, margin={"top": int(available >= len(self.keys) + 3)}))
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
