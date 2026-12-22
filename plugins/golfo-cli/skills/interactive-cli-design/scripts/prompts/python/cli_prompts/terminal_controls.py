"""Controles compuestos. El llamador conserva el foco, el filtro, las marcas y el desplazamiento."""

from itertools import accumulate
from typing import NamedTuple

if __package__:
    from .terminal_keyboard import EDITING_SEQUENCES
    from .terminal_text import cell_slice, physical_lines, strip_ansi
    from .terminal_ui import (Button, Columns, Command, Counter, Detail, Feedback, Field, Fit, Inline, Key,
                              KeyGroup, Layout, Legend, Lines, Option, Overlay, Panel, Paragraph, Question, Row, Search,
                              Shortcut, Stack, Text, Wrap, overlay_width)
else:
    from terminal_keyboard import EDITING_SEQUENCES
    from terminal_text import cell_slice, physical_lines, strip_ansi
    from terminal_ui import (Button, Columns, Command, Counter, Detail, Feedback, Field, Fit, Inline, Key,
                             KeyGroup, Layout, Legend, Lines, Option, Overlay, Panel, Paragraph, Question, Row, Search,
                             Shortcut, Stack, Text, Wrap, overlay_width)


NAVIGATION = {
    "\x1b[A": "up", "\x1bOA": "up", "\x1b[B": "down", "\x1bOB": "down",
    "\x1b[C": "right", "\x1bOC": "right", "\x1b[D": "left", "\x1bOD": "left",
    "\x1b[5~": "pageUp", "\x1b[6~": "pageDown", "\x1b[H": "home", "\x1b[F": "end",
    "\x1b": "escape", "\r": "enter", "\n": "enter",
    **{sequence: name for name, sequences in EDITING_SEQUENCES.items() for sequence in sequences},
}
# Con menos opciones a la vista, la lista le pide lugar al encabezado.
MINIMUM_VISIBLE_OPTIONS = 3


def navigation_key(sequence):
    """Tanto las teclas ya normalizadas como las secuencias crudas del lanzador."""
    return NAVIGATION.get(sequence, sequence)


def Flag(name, *, short=None, argument=None, tone="accent", argument_tone="muted", gap=1, **props):
    """El nombre y el valor de la opción conservan sus roles en la tabla y en los ejemplos."""
    prefix = f"-{short}, " if short else ""
    value = Text(f"<{argument}>", tone=argument_tone) if argument else None
    return Inline(Text(f"{prefix}--{name}", tone=tone), value, gap=gap, **props)


def HelpOption(label, description, *, at=None, **props):
    """Una opción y su explicación en dos columnas o apiladas."""
    name = label if hasattr(label, "kind") else Text(label, tone="strong")
    detail = Paragraph(description)
    if at is None:
        return Stack(name, detail, **props)
    return Columns(name, detail, at=at, **props)


def HelpOptions(options, *, gap=2, stack_at=40, description_minimum=24, **props):
    def compose(ui, columns):
        labels = (ui.text(label, columns) if hasattr(label, "kind") else label for label, _ in options)
        minimum = max(map(ui.measure, labels), default=0) + gap
        at = minimum if columns > max(minimum, stack_at) and columns - minimum >= description_minimum else None
        return Stack(*(HelpOption(label, description, at=at) for label, description in options),
                     gap=1 if at is None else 0)
    return Layout(compose, **props)


def Help(command, options, *, intro=None, footer=None, indent=0, **props):
    """El llamador elige el contexto del bloque y la sangría de la lista."""
    return Stack(Paragraph("Uso: " + command), intro, HelpOptions(options, margin={"left": indent}),
                 footer, **props)


def IconLabel(icon, label, *, icon_width=0, gap=1, **props):
    return Inline(Text(icon, minimum=icon_width) if icon else None, Text(label), gap=gap, **props)


def EquivalentCommand(parts, *, title="Para repetirlo sin preguntas:", nerd_font=False, indent=0, multiline=False, **props):
    """Mantiene el icono fuera del comando copiable. El consumidor cita los argumentos para su shell."""
    heading = IconLabel("\uf120" if nerd_font else "$", title)
    command = Command(parts, multiline=multiline, margin={"left": indent})
    return Stack(heading, command, **props)


def field_label(message):
    """La pregunta de un campo termina en dos puntos, salvo que ya cierre con un signo."""
    return message if message.endswith(("?", ":")) else message + ":"


def InputLabel(message, **props):
    """Pregunta de un campo sin redibujo. La pista va antes, con `InputGuide`: nunca al lado de lo que se escribe."""
    return Text(field_label(message) + " ", **props)


def InputGuide(*parts, **props):
    """Pista, valor por defecto y comandos en un renglón propio, para cuando no se puede dibujar debajo."""
    return Text(" · ".join(part for part in parts if part), **props)


def Confirmation(default_yes, **props):
    return Text("[S/n]" if default_yes else "[s/N]", **props)


def ConfirmButtons(focused, yes="sí", no="no", *, gap=3, **props):
    return Row(Button("✅ " + yes, focused), Button("❌ " + no, not focused), gap=gap, **props)


# Lo que ocupa `❯ ` delante del ícono de un botón.
BUTTON_POINTER_COLUMNS = 2


def confirm_button_at(ui, columns, buttons, line, column):
    """Qué botón hay en una celda: `True` para sí, `False` para no y `None` fuera de los dos. `buttons` es el mismo
    `ConfirmButtons` que se dibujó, y `line` y `column` son relativos a su primer renglón."""
    rows = ui.render(buttons, columns)
    row = strip_ansi(rows[line]).rstrip() if 0 <= line < len(rows) else ""
    if not 0 <= column < ui.measure(row):
        return None
    no_icon = row.find("❌")
    if no_icon < 0:
        return True
    return "✅" in row and column < ui.measure(row[:no_icon]) - BUTTON_POINTER_COLUMNS


def ConfirmLegend(focused, *, yes="sí", no="no", extra=(), **props):
    """Enter confirma el botón enfocado y comparte su descripción con la tecla directa."""
    return Legend([Shortcut(("s", "Enter") if focused else "s", yes),
                   Shortcut("n" if focused else ("n", "Enter"), no), *extra], **props)


def Prompt(heading, body, footer, *, error=None, **props):
    return Stack(heading, body, error, footer, **props)


def TextPrompt(message, value, footer, *, painter=None, masked=False, problem="", hint="", value_tone="accent", **props):
    """La pregunta y lo escrito van solos en su renglón, que sigue en el de abajo si no entran. Después, la pista o el aviso
    que la reemplaza, y la leyenda."""
    field = Field(value, painter, masked=masked, pointer=False, value_tone=value_tone)
    below = {"top": 1, "left": 2}
    note = Feedback(problem, painter, margin=below) if problem else Paragraph(hint, tone="muted", margin=below) if hint else None
    return Prompt(Wrap(Inline(Question(field_label(message), painter), field, gap=1)), note, Stack(footer, margin={"top": 1}), **props)


def GroupTitle(title, *, tone="muted", **props):
    """Título que separa opciones sin ser una de ellas. Va en la columna 0 para distinguirlo de una fila elegible."""
    return Text(f"── {title}", tone=tone, clip=True, **props)


def NumberedList(items, *, indent=0, **props):
    """Etiqueta, descripción, marca y separación opcionales. La numeración sigue al cambiar de grupo."""
    def compose(ui, _columns):
        width = max((ui.measure(item["label"]) for item in items), default=0)
        digits = len(str(len(items)))
        return Stack(*(row for index, item in enumerate(items, 1) for row in (
            GroupTitle(item["group"], margin={"top": int(index > 1)}) if item.get("group") else None,
            GroupTitle(item["subgroup"], margin={"left": indent}) if item.get("subgroup") else None, Inline(
            Text(f"{index:>{digits}})"), Text(item["label"], minimum=width if item.get("description") else 0),
            Text(item["description"], margin={"left": 1}) if item.get("description") else None,
            Text(item["mark"]) if item.get("mark") else None, gap=1,
            margin={"top": item.get("before", 0), "left": indent}))))
    return Layout(compose, **props)


def Options(items, cursor, *, highlight=True, **props):
    """La etiqueta de cada opción se alinea con la más ancha de la lista."""
    def compose(ui, _columns):
        width = max((ui.measure(item["label"]) for item in items), default=0)
        return Stack(*(Option(item["label"], index == cursor, checked=item.get("checked"),
                              description=item.get("description"), label_width=width if item.get("description") else 0,
                              highlight=highlight) for index, item in enumerate(items)))
    return Layout(compose, **props)


def Filter(query, *, gap=1, **props):
    return Inline(Text("›", tone="muted"), Text(query, tone="strong"), gap=gap, **props)


def ListHeading(message, *, painter=None, marked=None, query="", **props):
    title = Detail(Question(message, painter), Counter(marked) if marked is not None else None)
    return Wrap(Inline(title, Filter(query) if query else None, gap=1), **props)


def More(count, *, above=False, tone="muted", **props):
    arrow = "↑" if above else "↓"
    return Text(f"{arrow} {count} más", tone=tone, **props)


def Pagination(position, total, **props):
    """El indicador de página usa la misma tecla que la leyenda."""
    return Inline(Counter(position, total), Text(" ·", tone="muted"), Key("PgUp/PgDn"), **props)


def History(answers, live, rows, **props):
    """Solo las últimas respuestas vigentes que caben por encima del bloque activo."""
    def compose(ui, columns):
        active = ui.render(live, columns)
        room = max(0, rows - len(active))
        previous = ui.render(Wrap(Lines(answer for answer in answers if answer)), columns)
        return Stack(Lines(previous[-room:]) if room else None, Lines(active))
    return Layout(compose, **props)


class Window(NamedTuple):
    start: int
    end: int
    hidden_above: int
    hidden_below: int


def visible_window(cursor: int, total: int, size: int) -> Window:
    """`size` filas con el resaltado en el medio, pegadas al principio o al final en los bordes."""
    rows = max(0, min(size, total))
    start = max(0, min(cursor - rows // 2, total - rows))
    return Window(start, start + rows, start, total - start - rows)


class _Headings:
    """Los títulos de una lista: grupos y, dentro de cada uno, subgrupos. Arriba de la ventana van los vigentes, uno por
    renglón. Adentro, un grupo ocupa dos (el renglón en blanco y el título) y un subgrupo, uno."""

    def __init__(self, count, title_starts, subtitle_starts):
        groups, subgroups = set(title_starts), set(subtitle_starts)
        self.context = []
        self.inner_rows = []
        group = subgroup = None
        for index in range(count):
            if index in groups:
                group, subgroup = index, None
            if index in subgroups:
                subgroup = index
            self.context.append((group, subgroup))
            self.inner_rows.append(2 * (index in groups) + (index in subgroups))

    def at(self, index, is_first):
        """Los comienzos de grupo y de subgrupo cuyo título va encima de esa opción, o `None`."""
        group, subgroup = self.context[index]
        return (group, subgroup) if is_first else (group if group == index else None, subgroup if subgroup == index else None)


def _rows_counter(heights, title_starts, subtitle_starts):
    """Cuenta las filas de cualquier tramo de la lista, con sus títulos."""
    headings = _Headings(len(heights), title_starts, subtitle_starts)
    options = [0, *accumulate(heights)]
    titles = [0, *accumulate(headings.inner_rows)]

    def rows_between(start, end):
        if start >= end:
            return 0
        sticky = sum(1 for position in headings.context[start] if position is not None)
        return options[end] - options[start] + titles[end] - titles[start + 1] + sticky

    return rows_between


def window_size(row_counts, list_rows, title_starts=(), minimum=MINIMUM_VISIBLE_OPTIONS, subtitle_starts=()):
    """Opciones que entran a la vez en `list_rows` filas físicas. `row_counts` es el alto de cada opción, y `title_starts` y
    `subtitle_starts`, dónde empieza cada grupo y cada subgrupo. Si la lista no entra entera, reserva «↑ N más» y «↓ N más»
    y devuelve la ventana más grande que entra en cualquier posición, o 0 si no entran ni `minimum` opciones."""
    count = len(row_counts)
    rows_between = _rows_counter(row_counts, title_starts, subtitle_starts)
    if rows_between(0, count) <= list_rows:
        return count
    budget = list_rows - 2
    for size in range(min(count - 1, max(0, int(budget))), max(1, min(minimum, count)) - 1, -1):
        if all(rows_between(start, start + size) <= budget for start in range(count - size + 1)):
            return size
    return 0


def physical_window(heights, cursor, capacity, title_starts=(), subtitle_starts=()):
    """La ventana de `window_size` con el foco en el medio, más las opciones que todavía entran: primero abajo y después arriba."""
    count = len(heights)
    size = window_size(heights, capacity, title_starts, 1, subtitle_starts)
    window = visible_window(cursor, count, max(1, size))
    if size in (0, count):
        return window
    rows_between = _rows_counter(heights, title_starts, subtitle_starts)
    start, end = window.start, window.end

    def fits(first, last):
        return rows_between(first, last) + (first > 0) + (last < count) <= capacity

    while end < count and fits(start, end + 1):
        end += 1
    while start > 0 and fits(start - 1, end):
        start -= 1
    return Window(start, end, start, count - end)


class Page(NamedTuple):
    """`size` son las opciones que entran en cualquier posición: cuánto avanzan las teclas de página. En pantalla puede haber más."""
    content: object
    size: int
    fits: bool
    targets: list = []  # qué opción ocupa cada renglón, para el mouse


def selection_page(ui, columns, rows, *, heading, items, cursor, legend, navigation=None, error=None,
                   empty=None, minimum=MINIMUM_VISIBLE_OPTIONS, indent=0, groups=(), subgroups=(), commands=()):
    """Calcula el espacio con los propios controles, tanto para abrir como para redibujar. `groups` y `subgroups` son pares
    de posición y título: con la lista desplazada, los vigentes para la primera opción a la vista quedan arriba. `commands` son opciones fijas debajo de
    la lista: `cursor` y `targets` las cuentan después de `items`. `empty` se ve sin opciones o sin foco (`cursor` en -1)."""
    columns = max(columns, indent + 1)
    title = ui.render(heading, columns)
    fixed = [ui.render(Wrap(item), columns) for item in commands]
    bottom = ui.render(Stack(Stack(*map(Lines, fixed), margin={"top": 1}) if fixed else None, navigation, error, legend), columns)
    blocks = [ui.render(Wrap(item, continuation="strong" if index == cursor else "plain"), columns)
              for index, item in enumerate(items)]
    placeholder = ui.render(empty, columns) if empty is not None and (not blocks or cursor < 0) else []
    capacity = rows - len(title) - len(bottom) - len(placeholder)
    focus = max(0, min(cursor, len(blocks) - 1))
    heights = [len(block) for block in blocks]
    titles, subtitles = dict(groups), dict(subgroups)
    fits = window_size(heights, capacity, titles, minimum, subtitles) > 0
    visible = physical_window(heights, focus, capacity, titles, subtitles)
    room = window_size(heights, capacity, titles, 1, subtitles)
    if visible.end - visible.start < len(blocks) and len(title) == 1 and 0 <= cursor < len(items):
        full = Detail(Lines(title), Pagination(cursor + 1, len(items)))
        compact = Detail(Lines(title), Counter(cursor + 1, len(items)))
        title = ui.render(Fit(full, compact, Lines(title)), columns)
    # Si no entra ni una opción con sus indicadores, queda solo la enfocada.
    above = ui.render(More(visible.hidden_above, above=True, margin={"left": indent}), columns) if visible.hidden_above and room else []
    headings = _Headings(len(blocks), titles, subtitles)
    body = []
    for index, block in enumerate(blocks[visible.start:visible.end], visible.start):
        group, subgroup = headings.at(index, index == visible.start)
        names = Stack(GroupTitle(titles[group], margin={"top": int(index > visible.start)}) if group is not None else None,
                      GroupTitle(subtitles[subgroup], margin={"left": indent}) if subgroup is not None else None)
        body.append((ui.render(names, columns), block))
    below = ui.render(More(visible.hidden_below, margin={"left": indent}), columns) if visible.hidden_below and room else []
    # Qué opción ocupa cada renglón, para el mouse. Las fijas van después de un renglón vacío.
    targets = [None] * (len(title) + len(placeholder) + len(above))
    for index, (group, block) in enumerate(body, visible.start):
        targets += [None] * len(group) + [index] * len(block)
    targets += [None] * (len(below) + bool(fixed))
    for index, block in enumerate(fixed, len(items)):
        targets += [index] * len(block)
    display = Stack(Lines(title), Lines(placeholder), Lines(above), *(Lines(rows) for pair in body for rows in pair),
                    Lines(below), Lines(bottom))
    return Page(display, max(1, room), capacity >= 0 and (fits or not blocks), targets)


def menu_page(ui, columns, rows, *, heading, items, cursor, legend, empty, reserve=0):
    """Ventana centrada de filas simples. Reserva opcional para que un panel no salte al filtrar."""
    header = ui.render(heading, columns)
    footer = ui.render(legend, columns)
    count = max(1, min(max(reserve, len(items)), rows - len(header) - len(footer)))
    window = visible_window(cursor, len(items), count)
    body = items[window.start:window.end] or [empty]
    content = Stack(Lines(header), Stack(*body, margin={"bottom": count - len(body) if reserve else 0}),
                    Lines(footer))
    return Page(content, count, len(header) + len(footer) + 1 <= rows)


def CloseLegend(*, paged=False, keys=("Enter", "Esc"), action="cerrar", **props):
    """En paneles angostos prioriza las teclas enteras sobre la descripción."""
    close = Legend([Shortcut(keys, action)])
    choices = [Inline(Key("↑/↓"), close, gap=3)] if paged else []
    return Fit(*choices, close, KeyGroup(keys, wrap=True), **props)


def page_size(rows):
    """Dos bordes, título, espacio antes de la leyenda y una fila de atajos."""
    return max(1, rows * 3 // 4 - 5)


def detail_panel(ui, background, *, title, body, offset, columns, rows, footer_gap=1):
    """Compone el panel y devuelve el primer renglón visible para la próxima pulsación."""
    width = overlay_width(columns)
    inner = max(1, width - 4)
    lines = physical_lines(body, inner)
    size = min(page_size(rows), max(1, rows - 4 - footer_gap))
    footer = CloseLegend(paged=len(lines) > size, margin={"top": footer_gap})
    size = min(size, max(1, rows - 3 - len(ui.render(footer, inner))))
    start = min(max(0, offset), max(0, len(lines) - size))
    counter = Counter(start + 1, len(lines)) if len(lines) > size else None
    available = inner - (ui.measure(ui.render(counter, inner)[0]) + 1 if counter else 0)
    heading = Inline(Text(cell_slice(title, 0, max(0, available)), tone="strong"), counter, gap=1)
    dialog = Panel(heading, Lines(lines[start:start + size]), footer)
    height = min(rows, max(len(background), len(ui.render(dialog, width)) + 2)) if width >= 5 else rows
    return Overlay(dialog, columns, height).compose(ui, background), start


def PromptFooter(actions, *, problem="", gap=0, **props):
    """Una validación junto al campo se sustituye por los atajos al volver a editar."""
    return Stack(Feedback(problem) if problem else Legend(actions, layout="row", gap=gap), **props)


def InlineQuestion(message, value, footer, *, placeholder="", **props):
    """`TextPrompt` con el valor sin color, para el lanzador."""
    return TextPrompt(message, value, footer, hint=placeholder, value_tone="plain", **props)


def FilterSelect(message, items, cursor, footer, *, query, total, limit, placeholder, empty, **props):
    """La lista conserva su límite visual aunque el filtro reduzca los resultados."""
    first = max(0, min(cursor - limit + 1, len(items) - limit))
    count = Counter(len(items), total, separator=" de ", margin={"left": 1})
    title = Inline(Question(message), Search(query, placeholder=placeholder), count, gap=1)
    options = Options(items[first:first + limit], cursor - first) if items else empty
    return Prompt(title, options, footer, **props)


def Checklist(message, items, cursor, footer, **props):
    count = Counter(sum(bool(item.get("checked")) for item in items), len(items), separator=" de ")
    return Prompt(Inline(Question(message), count, gap=1), Options(items, cursor, highlight=False),
                  footer, **props)
