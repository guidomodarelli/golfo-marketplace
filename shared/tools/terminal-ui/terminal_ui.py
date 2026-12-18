"""Componentes declarativos de terminal. Las vistas describen el contenido y el contexto mide y pinta."""

from dataclasses import dataclass
from typing import Callable

if __package__:
    from .terminal_text import truncate_to_width, visible_width, cell_slice
else:
    from terminal_text import truncate_to_width, visible_width, cell_slice


@dataclass(frozen=True)
class Component:
    kind: str
    content: object
    props: dict


def Text(value, **props):
    return Component("text", value, props)


def Key(label, **props):
    """Una tecla. Solo el tema conoce sus colores."""
    return Component("key", label, props)


def KeyGroup(keys, **props):
    """Teclas alternativas de una misma acción. Un acorde como Ctrl+K es una sola etiqueta."""
    labels = [keys] if isinstance(keys, str) else keys
    return Component("keys", tuple(Key(label) for label in labels), props)


def Shortcut(keys, action, **props):
    return Component("shortcut", (KeyGroup(keys), Text(action, tone="muted")), props)


def Legend(actions, **props):
    """Admite atajos ya construidos o pares (teclas, descripción)."""
    return Component("legend", [entry if isinstance(entry, Component) else Shortcut(*entry) for entry in actions], props)


def Stack(*children, **props):
    return Component("stack", children, props)


def Row(*children, **props):
    return Component("row", children, props)


def Panel(*children, **props):
    return Component("panel", children, props)


def overlay_width(columns, maximum=56, minimum=24, inset=2):
    """Política de los paneles flotantes. No se aplica a los paneles integrados."""
    return max(0, min(maximum, columns - inset * 2, max(minimum, columns * 2 // 3)))


def _size(value):
    if type(value) is not int or value < 0:
        raise ValueError("El espacio debe ser un entero no negativo")
    return value


def _margins(props):
    margin = props.get("margin")
    if not margin:
        return (0, 0, 0, 0)
    return tuple(_size(margin.get(side, 0)) for side in ("top", "right", "bottom", "left"))


@dataclass(frozen=True)
class TerminalUI:
    """El tema se comparte. Los márgenes de cada instancia se consumen antes de renderizar sus hijos."""
    measure: Callable = visible_width
    key: Callable = lambda key: f"[{key}]"
    muted: Callable = str
    accent: Callable = str

    def render(self, component, columns):
        top, right, bottom, left = _margins(component.props)
        available = _size(columns) - left - right
        if available < 1:
            raise ValueError("El margen no deja columnas disponibles")
        lines = self._content(component, available)
        return [""] * top + [" " * left + line + " " * right for line in lines] + [""] * bottom

    def _shortcut(self, component, columns):
        keys, action = component.content
        label = self.render(action, columns)[0]
        available = max(1, columns - self.measure(label) - 1)
        return self.render(keys, available)[0], label

    def _content(self, component, columns):
        kind, content, props = component.kind, component.content, component.props
        gap = _size(props.get("gap", 0))
        if kind == "key":
            return [self.key(content)]
        if kind == "keys":
            keys = [self.render(child, columns)[0] for child in content]
            if len(keys) < 2:
                return keys or [""]
            slash = self.muted("/")
            spaced = f" {slash} ".join(keys)
            if self.measure(spaced) <= columns:
                return [spaced]
            compact = slash.join(keys)
            if not props.get("wrap") or self.measure(compact) <= columns:
                return [compact]
            parts = [Text(keys[0])]
            for label in keys[1:]:
                parts.extend((Text(slash), Text(label)))
            return self.render(Row(*parts), columns)
        if kind == "text":
            paint = {"muted": self.muted, "accent": self.accent, "plain": str}[props.get("tone", "plain")]
            return [paint(line) for line in content.split("\n")]
        if kind == "shortcut":
            return [" ".join(self._shortcut(component, columns))]
        if kind == "legend":
            if any(child.kind != "shortcut" for child in content):
                raise TypeError("Legend requiere atajos")
            if props.get("layout") == "row" or any(space for child in content for space in _margins(child.props)):
                return self.render(Row(*content, gap=gap), columns)
            entries = [self._shortcut(child, columns) for child in content]
            return _legend(entries, columns, gap, self.measure) if entries else []
        if kind == "row":
            lines = []
            inline = False
            wrap = props.get("wrap", True)
            for child in content:
                available = columns
                if not wrap and child.props.get("margin"):
                    _, right, _, left = _margins(child.props)
                    available = max(columns, 1 + left + right)
                block = self.render(child, available)
                if not block:
                    continue
                if inline and len(block) == 1 and (not wrap or
                                                   self.measure(lines[-1]) + gap + self.measure(block[0]) <= columns):
                    lines[-1] += " " * gap + block[0]
                else:
                    lines.extend(block)
                inline = len(block) == 1
            return lines
        if kind not in ("panel", "stack"):
            raise ValueError(f"Componente desconocido: {kind}")
        inner = columns - 4 if kind == "panel" else columns
        if inner < 1:
            raise ValueError("El panel necesita al menos cinco columnas")
        lines = []
        for child in content:
            block = self.render(child, inner)
            if lines and block:
                lines.extend([""] * gap)
            lines.extend(block)
        if kind == "stack":
            return lines
        border = "─" * (inner + 2)
        side = self.accent("│")
        top = self.accent("╭" + border + "╮")
        if props.get("title") and inner >= 3:
            title = truncate_to_width(props["title"], max(0, inner - 2))
            top = self.accent("╭─ ") + title + self.accent(" " + "─" * (inner - self.measure(title) - 1) + "╮")
        body = []
        for line in lines:
            if self.measure(line) > inner:
                if props.get("overflow") == "unframed":
                    body.append(line)
                    continue
                line = truncate_to_width(line, inner)
            body.append(side + " " + line + " " * (inner - self.measure(line) + 1) + side)
        return [top, *body, self.accent("╰" + border + "╯")]


def _legend(entries, columns, gap, measure):
    """Alinea acciones por ancho visible. Solo divide entre pares."""
    for count in range(min(4, len(entries)), 0, -1):
        height, extra = divmod(len(entries), count)
        blocks = []
        start = 0
        for index in range(count):
            end = start + height + int(index < extra)
            group = entries[start:end]
            key_width = max(measure(key) for key, _ in group)
            lines = [" " * (key_width - measure(key)) + key + " " + label for key, label in group]
            blocks.append((lines, max(map(measure, lines))))
            start = end
        if sum(width for _, width in blocks) + gap * (count - 1) <= columns or count == 1:
            output = []
            for row in range(height + int(extra > 0)):
                parts = []
                for lines, width in blocks:
                    if row < len(lines):
                        line = lines[row]
                        parts.append(line + " " * (width - measure(line)))
                output.append((" " * gap).join(parts).rstrip())
            return output


def keycap(label, foreground="\x1b[38;2;236;246;255m"):
    """Estilo de tecla para terminales RGB. El tema puede cambiar el primer plano."""
    return f"\x1b[48;2;44;62;70m\x1b[1m{foreground} {label} \x1b[0m"


@dataclass(frozen=True)
class Overlay:
    """Compone sobre el fondo vigente sin mutarlo. Sin panel devuelve la vista original."""
    panel: object
    columns: int
    rows: int

    def _position(self, ui):
        width = overlay_width(self.columns)
        if self.panel is None or width < 5:
            return [], 0, 0, 0
        box = ui.render(self.panel, width)
        return box, width, (self.columns - width) // 2, max(0, (self.rows - len(box)) // 2)

    def compose(self, ui, background, slice_cells=cell_slice):
        box, width, left, top = self._position(ui)
        if not box:
            return list(background)
        frame = list(background) + [""] * (self.rows - len(background))
        for index, line in enumerate(box[:max(0, self.rows)], top):
            before = slice_cells(frame[index], 0, max(0, left - 1))
            after = slice_cells(frame[index], left + width + 1, self.columns - 1)
            frame[index] = ui.muted(before) + " " * (left - ui.measure(before)) + line + (" " + ui.muted(after) if after else "")
        return frame

    def draw(self, ui, move_to, reserved=0):
        """Para superficies que ya repintan el fondo y conservan el cursor."""
        box, _, left, top = self._position(ui)
        return "".join(move_to(reserved + top + index + 1, left + 1) + line
                       for index, line in enumerate(box[:max(0, self.rows)]))


def Inline(*children, **props):
    """Fragmentos de una misma línea lógica. El contenedor decide dónde partirla."""
    return Row(*children, wrap=False, **props)


def Button(label, selected, highlight, pointer="❯", **props):
    return Text(highlight(pointer + " " + label) if selected else "  " + label, **props)


def Checkbox(checked, painter, **props):
    glyphs = painter.glyphs
    return Text(painter.paint("done", glyphs["checked"]) if checked else painter.muted(glyphs["unchecked"]), **props)


def Option(label, focused, painter, checked=None, description="", alignment=0, **props):
    highlight = lambda text: painter.accent(text, bold=True)
    marker = highlight(painter.glyphs["pointer"]) if focused else " "
    parts = [Text(marker)]
    if checked is not None:
        parts.append(Checkbox(checked, painter))
    parts.append(Text(highlight(label) if focused else label))
    if description:
        parts.append(Text(description, tone="muted", margin={"left": alignment + 1}))
    return Inline(*parts, gap=1, **props)


def Question(message, painter, suffix="", **props):
    return Inline(Text(painter.accent(painter.glyphs["question"], bold=True)), Text(painter.bold(message) + suffix), gap=1, **props)


def Answer(message, answer, painter, **props):
    if painter.plain:
        return Text(f"{painter.glyphs['answered']} {message}: {answer}", **props)
    return Inline(Text(painter.paint("done", painter.glyphs["answered"])), Text(message),
                  Text("›", tone="muted"), Text(answer, tone="accent"), gap=1, **props)


def Field(value, painter, placeholder="", masked=False, **props):
    glyphs = painter.glyphs
    shown = glyphs["secret"] * len(value) if masked else value
    return Inline(Text(glyphs["pointer"], tone="accent"), Text(shown or placeholder or "", tone="accent" if shown else "muted",
                  margin={"left": 1}), Text(glyphs["caret"], tone="accent"), **props)


def Feedback(problem, painter, **props):
    return Text(painter.paint("error", f"{painter.glyphs['error']} {problem}"), **props)
