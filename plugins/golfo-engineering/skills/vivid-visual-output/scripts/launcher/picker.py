"""Selector temporal del encabezado. Usa el mismo lector que la pregunta abierta."""

PAGE_SIZE = 8
MODAL_WIDTH = 56
NAVIGATION = {
    "\x1b[A": "up", "\x1bOA": "up", "\x1b[B": "down", "\x1bOB": "down",
    "\x1b[5~": "pageUp", "\x1b[6~": "pageDown", "\x1b[H": "home", "\x1b[F": "end",
    "\x1b": "escape", "\r": "enter", "\n": "enter", "\x7f": "backspace", "\b": "backspace",
}
HEADER_KEYS = (("Shift+F2", "anterior"), ("Ctrl+F2", "efectos"), ("Shift+F4", "anterior"), ("Ctrl+F4", "paletas"))
PICKER_KEYS = (("↑/↓", "mover"), ("escribí", "filtrar"), ("Enter", "elegir"), ("Esc", "volver"))


def key_rows(pairs, columns, chip, muted):
    """Reparte los pares completos sin cortar una tecla de su acción."""
    rows = []
    width = 0
    for key, action in pairs:
        length = len(key) + len(action) + 3
        if not width or width + length + 1 > columns:
            rows.append("")
            width = 0
        rows[-1] += (" " if width else "") + chip(key) + " " + muted(action)
        width += length + (1 if width else 0)
    return rows


class Picker:
    """Conserva su filtro y foco separados de la pregunta de fondo."""

    def __init__(self, title, options, selected):
        self.title = title
        self.options = self.matches = options
        self.index = options.index(selected)
        self.page = PAGE_SIZE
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

    def lines(self, columns, available, chip, muted, accent):
        legend = key_rows(PICKER_KEYS, columns - 1, chip, muted)
        self.page = max(1, min(PAGE_SIZE, available - len(legend) - 3))
        first = max(0, min(self.index - self.page // 2, len(self.matches) - self.page))
        label = f"{self.title} {self.index + 1 if self.matches else 0}/{len(self.matches)}"
        if self.query:
            label += " · " + self.query
        items = [accent(f"❯ {name}") if index == self.index else f"  {name}"
                 for index, name in enumerate(self.matches[first:first + self.page], first)]
        if not items:
            items.append("Sin resultados")
        items.extend([""] * (self.page - len(items)))
        return [accent(label[:columns - 1]), *items, "", *legend]


def modal(menu, columns, rows, header_rows, chip, muted, accent, visible_width, move_to):
    """Superpone la caja centrada en la zona de scroll sin desplazar la pregunta."""
    width = min(MODAL_WIDTH, columns - 2)
    available = rows - header_rows
    if not menu or width < 24 or available < 8:
        return ""
    inner = width - 4
    lines = menu.lines(inner, available - 2, chip, muted, accent)
    border = "─" * (width - 2)
    side = accent("│")
    body = [f"{side} {line}{' ' * max(0, inner - visible_width(line))} {side}" for line in lines]
    box = [accent(f"╭{border}╮"), *body, accent(f"╰{border}╯")]
    top = header_rows + 1 + (available - len(box)) // 2
    left = 1 + (columns - width) // 2
    return "".join(move_to(top + offset, left) + line for offset, line in enumerate(box))
