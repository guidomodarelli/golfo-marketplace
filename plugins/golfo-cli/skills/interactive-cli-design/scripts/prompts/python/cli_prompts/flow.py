"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .matching import Choice
from .terminal_ui import Key, KeyGroup, Overlay, Panel, Row, Shortcut, Stack, TerminalUI, Text, overlay_width
from .text import cell_slice, physical_lines, visible_width

NAVIGATION = {"ctrl+k": (":atras", "Volver atrás", "↩️"), "ctrl+l": (":menu", "Volver al menú principal", "🏠")}
COMMANDS = [Choice(command, label, icon=icon) for command, label, icon in NAVIGATION.values()]


class Navigate(Exception):
    """Interrupción local de la pregunta activa."""


def capture(state, next_step, *, write):
    """Al recibir None, entrega al destino del llamador solo los resúmenes vigentes."""
    answers = []
    state.history = []
    try:
        while True:
            state.navigable = bool(answers)
            state.pending_summary = ""
            try:
                answer = next_step(tuple(answers))
                if answer is None:
                    summaries = "".join(summary + "\n" for summary in state.history if summary)
                    if summaries:
                        write(summaries)
                    return answers
                answers.append(answer)
                state.history.append(state.pending_summary)
            except Navigate as navigation:
                del answers[0 if navigation.args[0] == ":menu" else -1:]
                del state.history[len(answers):]
    finally:
        state.navigable = False
        state.history = None
        state.pending_summary = ""


def page_size(rows):
    # Dos bordes, título, separación y leyenda.
    return max(1, rows * 3 // 4 - 5)


def panel(background, title, body, offset, columns, rows, painter):
    """Superpone el detalle centrado y conserva el menú visible en los cuatro márgenes."""
    width = overlay_width(columns)
    inner = max(1, width - 4)
    lines = physical_lines(body, inner)
    size = page_size(rows)
    start = min(max(0, offset), max(0, len(lines) - size))

    counter = f" {start + 1}/{len(lines)}" if len(lines) > size else ""
    heading = cell_slice(title, 0, max(0, inner - len(counter))) + counter
    ui = TerminalUI(visible_width, painter.key, painter.muted, painter.accent)
    keys = ("Enter", "Esc")
    close = Shortcut(keys, "cerrar")
    if visible_width(ui.render(close, inner)[0]) > inner:
        close = KeyGroup(keys, wrap=True)
    if counter and inner >= visible_width(ui.render(close, inner)[0]) + 8:
        close = Row(Key("↑/↓"), close, gap=3)
    footer = Stack(close, margin={"top": 1})
    dialog = Panel(Text(painter.accent(heading, bold=True)), *map(Text, lines[start:start + size]), footer)
    height = min(rows, max(len(background), len(ui.render(dialog, width)) + 2)) if width >= 5 else rows
    return Overlay(dialog, columns, height).compose(ui, background, cell_slice), start
