"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .matching import Choice
from .terminal_ui import Key, Overlay, Panel, Row, Shortcut, TerminalUI, Text, overlay_width
from .text import cell_slice, physical_lines, visible_width

NAVIGATION = {"ctrl+k": (":atras", "Volver atrás", "↩️"), "ctrl+l": (":menu", "Volver al menú principal", "🏠")}
COMMANDS = [Choice(command, label, icon=icon) for command, label, icon in NAVIGATION.values()]


class Navigate(Exception):
    """Interrupción local de la pregunta activa."""


def capture(session, next_step):
    """Cada paso recibe solo las respuestas vigentes. None termina la captura."""
    answers = []
    session.history = []
    try:
        while True:
            session.navigable = bool(answers)
            session.pending_summary = ""
            try:
                answer = next_step(tuple(answers))
                if answer is None:
                    for summary in session.history:
                        if summary:
                            (session._surface.print if session._surface else session.write)(summary + "\n")
                    return answers
                answers.append(answer)
                session.history.append(session.pending_summary)
            except Navigate as navigation:
                del answers[0 if navigation.args[0] == ":menu" else -1:]
                del session.history[len(answers):]
    finally:
        session.navigable = False
        session.history = None
        session.pending_summary = ""


def page_size(rows):
    return max(1, rows * 3 // 4 - 4)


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
    close = Shortcut(("Enter", "Esc"), "cerrar")
    if visible_width(ui.render(close, inner)[0]) > inner:
        close = Row(Key("Enter"), Key("Esc"), gap=1)
    if counter and inner >= visible_width(ui.render(close, inner)[0]) + 8:
        close = Row(Key("↑/↓"), close, gap=3)
    dialog = Panel(Text(painter.accent(heading, bold=True)), *map(Text, lines[start:start + size]), close)
    height = min(rows, max(len(background), len(ui.render(dialog, width)) + 2)) if width >= 5 else rows
    return Overlay(dialog, columns, height).compose(ui, background, cell_slice), start
