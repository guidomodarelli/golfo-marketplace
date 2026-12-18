"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .matching import Choice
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


PANEL_COLUMNS = 56


def page_size(rows):
    return max(1, rows * 3 // 4 - 4)


def panel(background, title, body, offset, columns, rows, painter):
    """Superpone el detalle centrado y conserva el menú visible en los cuatro márgenes."""
    width = min(PANEL_COLUMNS, columns - 4, max(24, columns * 2 // 3))
    inner = max(1, width - 4)
    lines = physical_lines(body, inner)
    size = page_size(rows)
    start = min(max(0, offset), max(0, len(lines) - size))

    def row(text):
        return painter.accent("│") + " " + text + " " * (inner - visible_width(text) + 1) + painter.accent("│")

    border = "─" * (inner + 2)
    counter = f" {start + 1}/{len(lines)}" if len(lines) > size else ""
    heading = cell_slice(title, 0, max(0, inner - len(counter))) + counter
    close = painter.key("Enter") + " " + painter.key("Esc") + " " + painter.muted("cerrar")
    if inner < visible_width(close):
        close = painter.key("Enter") + " " + painter.key("Esc")
    if counter and inner >= visible_width(close) + 8:
        close = painter.key("↑/↓") + "   " + close
    box = [painter.accent("╭" + border + "╮"), row(painter.accent(heading, bold=True)),
           *[row(line) for line in lines[start:start + size]],
           row(close), painter.accent("╰" + border + "╯")]
    left = max(0, (columns - width) // 2)
    height = max(len(background), len(box) + 2)
    frame = background + [""] * (height - len(background))
    top = (height - len(box)) // 2
    for index, line in enumerate(box, top):
        before = cell_slice(frame[index], 0, max(0, left - 1))
        after = cell_slice(frame[index], left + width + 1, columns - 1)
        frame[index] = painter.muted(before) + " " * (left - visible_width(before)) + line + (" " + painter.muted(after) if after else "")
    return frame, start
