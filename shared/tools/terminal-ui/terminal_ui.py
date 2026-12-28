"""Componentes declarativos de terminal. Las vistas describen el contenido y el contexto mide y pinta."""

from dataclasses import dataclass, field, replace
from typing import Callable

if __package__:
    from .terminal_text import cell_slice, highlight_characters, highlighted_lines, normalize_line_breaks, truncate_to_width, visible_width, word_lines
else:
    from terminal_text import cell_slice, highlight_characters, highlighted_lines, normalize_line_breaks, truncate_to_width, visible_width, word_lines


@dataclass(frozen=True)
class Component:
    kind: str
    content: object
    props: dict


def plain_key(label):
    return f"[{label}]"


def Text(value, **props):
    return Component("text", value, props)


def Lines(lines, **props):
    """Filas ya medidas como las de una animación o de un bloque vivo."""
    return Component("lines", tuple(lines), props)


def Layout(compose, **props):
    """Componente que elige sus hijos con el tema y el ancho interior de esta instancia."""
    return Component("layout", compose, props)


def Columns(left, right, *, at, **props):
    """Dos bloques independientes. La segunda columna arranca en la celda indicada."""
    return Component("columns", (left, right), dict(props, at=at))


def Fit(*variants, **props):
    """Primera variante que entra completa. La última es el respaldo."""
    return Component("fit", variants, props)


def Wrap(child, *, continuation="plain", **props):
    """Ajusta por celdas sin perder texto y aplica el tono del bloque al partir una línea."""
    return Component("wrap", child, dict(props, continuation=continuation))


def Paragraph(value, *, tone="plain", **props):
    """Ajusta entre palabras sin cortar un nombre de opción o una ruta larga."""
    def compose(ui, columns):
        return Stack(*(Text(line, tone=tone) for sentence in normalize_line_breaks(value).split("\n")
                       for line in word_lines(sentence, columns, measure=ui.measure)))
    return Layout(compose, **props)


def Key(label, **props):
    """Una tecla. Solo el tema conoce sus colores."""
    return Component("key", label, props)


def KeyGroup(keys, **props):
    """Teclas alternativas de una misma acción. Un acorde como Ctrl+K es una sola etiqueta."""
    labels = [keys] if isinstance(keys, str) else keys
    return Component("keys", tuple(Key(label) for label in labels), props)


def Shortcut(keys, action, **props):
    return Component("shortcut", (KeyGroup(keys), action if isinstance(action, Component) else Text(action, tone="muted")), props)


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


def _merge_theme(base, override):
    return {**base, **override,
            "tones": {**base.get("tones", {}), **override.get("tones", {})},
            "renderers": {**base.get("renderers", {}), **override.get("renderers", {})}}


@dataclass(frozen=True)
class TerminalUI:
    """El tema se comparte. Los márgenes de cada instancia se consumen antes de renderizar sus hijos."""
    measure: Callable = visible_width
    key: Callable = plain_key
    muted: Callable = str
    accent: Callable = str
    tones: dict = field(default_factory=dict)
    truncate: Callable = truncate_to_width
    renderers: dict = field(default_factory=dict)
    _overrides: dict = field(default_factory=dict, repr=False, compare=False)

    def with_theme(self, theme):
        """Conserva por separado las propiedades explícitas para poder cambiar la paleta de base."""
        if not theme:
            return self
        defaults = {"tones": self.tones, "renderers": self.renderers}
        return replace(self, **_merge_theme(defaults, theme), _overrides=_merge_theme(self._overrides, theme))

    def with_defaults(self, defaults):
        """Aplica las propiedades del subárbol sobre un renderizador con otra paleta."""
        return defaults.with_theme(self._overrides)

    @property
    def strong(self):
        return self._tone("strong")

    def _tone(self, name):
        if callable(name):
            return name
        if name == "accent":
            return self.accent
        if name == "muted":
            return self.muted
        return self.tones.get(name, self.accent if name == "strong" else str)

    def render(self, component, columns):
        if component is None:
            return []
        renderer = self.with_theme(component.props.get("theme"))
        top, right, bottom, left = _margins(component.props)
        available = _size(columns) - left - right
        if available < 1:
            raise ValueError("El margen no deja columnas disponibles")
        lines = renderer._content(component, available)
        if component.props.get("clip"):
            lines = [renderer.truncate(line, available) for line in lines]
        if component.props.get("trim"):
            lines = [line.rstrip(" ") for line in lines]
        return [""] * top + [" " * left + line + " " * right for line in lines] + [""] * bottom

    def text(self, component, columns=80):
        """Serializa un bloque sin escribir ni agregar un salto al final."""
        return "\n".join(self.render(component, columns))

    def _shortcut(self, component, columns):
        keys, action = component.content
        label = self.render(action, columns)[0]
        available = max(1, columns - self.measure(label) - 1)
        return self.render(keys, available)[0], label

    def _content(self, component, columns):
        kind, content, props = component.kind, component.content, component.props
        gap = _size(props.get("gap", 0))
        if kind in self.renderers:
            return self.renderers[kind](self, columns, content, props)
        if kind == "lines":
            return list(content)
        if kind == "layout":
            return self.render(content(self, columns), columns)
        if kind == "fit":
            block = []
            for variant in content:
                block = self.render(variant, columns)
                if all(self.measure(line) <= columns for line in block):
                    break
            return block
        if kind == "wrap":
            block = []
            for line in self.render(content, columns):
                if self.measure(line) <= columns:
                    block.append(line)
                else:
                    block.extend(map(self._tone(props["continuation"]), highlighted_lines(line, columns)))
            return block
        if kind == "columns":
            at = _size(props["at"])
            left = self.render(content[0], max(1, at))
            right = self.render(content[1], max(1, columns - at))
            lines = left + [""] * max(0, len(right) - len(left))
            for index, line in enumerate(right):
                lines[index] += " " * max(0, at - self.measure(lines[index])) + line
            return lines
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
            paint = self._tone(props.get("tone", "plain"))
            minimum = _size(props.get("minimum", 0))
            lines = normalize_line_breaks(content).split("\n")
            if minimum:
                lines = [line + " " * (minimum - self.measure(line)) for line in lines]
            return [paint(line) for line in lines]
        if kind == "shortcut":
            return [" ".join(self._shortcut(component, columns))]
        if kind == "legend":
            if any(child.kind != "shortcut" for child in content):
                raise TypeError("Legend requiere atajos")
            if (props.get("layout") == "row" or "shortcut" in self.renderers or
                    any(child.props.get("theme") or any(_margins(child.props)) for child in content)):
                return self.render(Row(*content, gap=gap), columns)
            entries = [self._shortcut(child, columns) for child in content]
            return _legend(entries, columns, gap, self.measure) if entries else []
        if kind == "row":
            lines = []
            inline = False
            wrap = props.get("wrap", True)
            for child in content:
                available = columns
                if child is None:
                    continue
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
            title = self.truncate(props["title"], max(0, inner - 2))
            top = self.accent("╭─ ") + title + self.accent(" " + "─" * (inner - self.measure(title) - 1) + "╮")
        body = []
        for line in lines:
            if self.measure(line) > inner:
                if props.get("overflow") == "unframed":
                    body.append(line)
                    continue
                line = self.truncate(line, inner)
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
    if not isinstance(foreground, str):
        foreground = "\x1b[38;2;" + ";".join(map(str, foreground)) + "m"
    return f"\x1b[48;2;44;62;70m\x1b[1m{foreground} {label} \x1b[0m"


def themed_key(label, depth, accent, foreground=None):
    """Una sola política de teclas para texto plano, color indexado y RGB."""
    if depth <= 1:
        return plain_key(label)
    if depth == 24:
        return keycap(label) if foreground is None else keycap(label, foreground)
    return accent(f" {label} ")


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
    return Row(*children, **{**props, "wrap": False})


def prompt_ui(painter):
    """Adapta el pintor vigente sin acoplar los componentes al teclado ni a la sesión."""
    return TerminalUI(key=painter.key, muted=painter.muted, accent=painter.accent, tones={
        "strong": lambda text: painter.accent(text, bold=True),
        "bold": painter.bold,
        "done": lambda text: painter.paint("done", text),
        "error": lambda text: painter.paint("error", text),
        "warning": lambda text: painter.paint("warning", text),
    })


def Button(label, selected, highlight=None, pointer="❯", **props):
    props.setdefault("tone", (highlight or "strong") if selected else "plain")
    return Text(pointer + " " + label if selected else "  " + label, **props)


def Checkbox(checked, painter=None, **props):
    glyphs = painter.glyphs if painter else {"checked": "◉", "unchecked": "◯"}
    if checked:
        props.setdefault("tone", (lambda text: painter.paint("done", text)) if painter else "done")
    else:
        props.setdefault("tone", painter.muted if painter else "muted")
    return Text(glyphs["checked" if checked else "unchecked"], **props)


def Option(label, focused, painter=None, checked=None, description="", alignment=0, *,
           leading=None, label_width=0, highlight=True, matched=(), gap=1, **props):
    """El mismo renglón admite casilla o favorito y alinea la descripción por celdas. `matched` son las posiciones de la
    etiqueta que coinciden con la búsqueda: con fondo invertido en la opción enfocada, subrayadas en las demás, sin marca
    si no hay color."""
    if matched and not (painter and painter.plain):
        label = highlight_characters(label, matched, "inverse" if focused else "underline")
    strong = (lambda text: painter.accent(text, bold=True)) if painter else "strong"
    pointer = painter.glyphs["pointer"] if painter else "❯"
    marker = Text(pointer if focused else " ", tone=strong if focused else "plain")
    checkbox = Checkbox(checked, painter) if checked is not None else None
    title = Text(label, tone=strong if focused and highlight else "plain", minimum=label_width)
    detail = Text(description, tone="muted", margin={"left": alignment + 1}) if description else None
    return Inline(marker, leading, checkbox, title, detail, gap=gap, **props)


def Question(message, painter=None, suffix="", *, gap=1, **props):
    mark = painter.glyphs["question"] if painter else "?"
    strong = (lambda text: painter.accent(text, bold=True)) if painter else "strong"
    title = Text(message, tone=painter.bold if painter else "plain")
    return Inline(Text(mark, tone=strong), Inline(title, Text(suffix) if suffix else None), gap=gap, **props)


def Answer(message, answer, painter=None, *, mark="✔", gap=1, **props):
    glyph = painter.glyphs["answered"] if painter else mark
    if painter and painter.plain:
        return Text(f"{glyph} {message}: {answer}", **props)
    done = (lambda text: painter.paint("done", text)) if painter else "done"
    return Inline(Text(glyph, tone=done), Text(message), Text("›", tone="muted"),
                  Text(answer, tone="accent" if painter else "strong"), gap=gap, **props)


def Field(value, painter=None, placeholder="", masked=False, *, pointer=True, caret=True,
          value_tone="accent", **props):
    """El nodo no conserva el valor real de un secreto."""
    glyphs = painter.glyphs if painter else {"secret": "•", "caret": "▏", "pointer": "❯"}
    shown = glyphs["secret"] * len(value) if masked else value
    return Inline(Text(glyphs["pointer"], tone="accent") if pointer else None,
                  Text(shown or placeholder or "", tone=value_tone if shown else "muted",
                       margin={"left": int(pointer)}),
                  Text(glyphs["caret"], tone="accent") if caret else None, **props)


def Feedback(problem, painter=None, *, mark="✖", gap=1, **props):
    if painter:
        props.setdefault("tone", lambda text: painter.paint("error", text))
        return Text(f"{painter.glyphs['error']} {problem}", **props)
    return Inline(Text(mark, tone="error"), Text(problem, tone="error"), gap=gap, **props)


def Counter(current, total=None, *, separator="/", brackets=False, tone="muted", **props):
    label = str(current) if total is None else f"{current}{separator}{total}"
    return Text(f"[{label}]" if brackets else label, tone=tone, **props)


def Detail(*children, gap=1, **props):
    """Separa datos relacionados con un punto que pertenece al tema."""
    parts = []
    for child in children:
        if child is not None:
            if parts:
                parts.append(Text("·", tone="muted"))
            parts.append(child)
    return Inline(*parts, gap=gap, **props)


def Notice(message, *, mark=None, tone="muted", gap=1, **props):
    return Inline(Text(mark, tone=tone) if mark else None, Text(message, tone=tone), gap=gap, **props)


def ResultTitle(title, *, mark="✔", status="done", gap=1, **props):
    return Inline(Text(mark, tone=status), Text(title, tone="strong"), gap=gap, **props)


def AppTitle(name, version, *, gap=1, **props):
    return Inline(Text(name, tone="strong"), Text(f"v{version}", tone="muted"), gap=gap, **props)


def BriefTitle(name, version, description, **props):
    """Nombre, versión y descripción en un renglón, con ajuste al ancho disponible."""
    title = AppTitle(name, version) if version else Text(name, tone="strong")
    return Wrap(Detail(title, Text(description, tone="muted") if description else None, **props))


def CountLabel(count, singular, plural, **props):
    return Counter(f"{count} {singular if count == 1 else plural}", **props)


def EmptyState(message, **props):
    return Notice(message, **props)


def Favorite(active, **props):
    props.setdefault("tone", "favorite" if active else "muted")
    return Text("★" if active else "☆", **props)


def Search(query, *, label=None, placeholder="", count=None, **props):
    field = Field(query, placeholder=placeholder, pointer=False, value_tone="plain")
    if label:
        field = Inline(Text(label, tone="accent"), Text("/"), field, gap=1)
    return Detail(field, count, **props)


def Metadata(version, description, *, wrap=None, **props):
    """Alinea las continuaciones con el inicio de la descripción, incluso con CJK."""
    def compose(ui, columns):
        prefix = f"v{version}"
        indent = ui.measure(prefix) + 3
        width = columns - indent
        if width < 1:
            return None
        lines = wrap(description, width) if wrap else word_lines(description, width, measure=ui.measure, split_long=True)
        return Stack(*(Detail(Text(prefix, tone="strong"), Text(line, tone="muted")) if index == 0
                       else Text(line, tone="muted", margin={"left": indent}) for index, line in enumerate(lines)))
    return Layout(compose, **props)


SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def Spinner(frame, *, frames=SPINNER_FRAMES, tone="accent", **props):
    """El reloj pertenece al consumidor. Dibujar dos veces el mismo cuadro es determinista."""
    return Text(frames[frame % len(frames)], tone=tone, **props)


def Progress(title, *, counter=None, indicator=None, elapsed=None, note=None, gap=1, **props):
    return Inline(indicator, counter, Text(title), Text(elapsed, tone="muted") if elapsed else None,
                  Inline(Text("·", tone="muted"), Text(note, tone="muted"), gap=1) if note else None, gap=gap, **props)


def Step(index, total, title, *, frame=None, elapsed=None, mark="✔", status="done",
         plain=False, frames=SPINNER_FRAMES, gap=1, **props):
    """Paso numerado, animado mientras hay un cuadro y con estado explícito al cerrar."""
    counter = Counter(index, total, brackets=True, tone="plain" if plain else "strong")
    if plain:
        return Inline(counter, Text(title + ("… error" if status == "error" else "… ok")), gap=gap, **props)
    indicator = Spinner(frame, frames=frames) if frame is not None else Text(mark, tone=status)
    props.setdefault("counter", counter)
    props.setdefault("indicator", indicator)
    return Progress(title, gap=gap, elapsed=elapsed, **props)


def StepDetails(details, **props):
    return Stack(*(Inline(Text("│", tone="muted"), Text(detail), gap=1) for detail in details), **props)


def Command(parts, *, multiline=True, continuation=2, **props):
    """Comando ya escapado. Solo se puede partir entre argumentos completos."""
    def compose(ui, columns):
        line = " ".join(parts)
        if not multiline or ui.measure(line) < columns:
            return Text(line)
        return Stack(*(Text(part + (" \\" if index + 1 < len(parts) else ""),
                            margin={"left": min(continuation, columns - 1) if index else 0})
                       for index, part in enumerate(parts)))
    return Layout(compose, **props)
