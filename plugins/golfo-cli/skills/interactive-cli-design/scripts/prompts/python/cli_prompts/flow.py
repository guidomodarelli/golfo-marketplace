"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .matching import Choice
from .terminal_controls import detail_panel, page_size
from .terminal_ui import prompt_ui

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


def panel(background, title, body, offset, columns, rows, painter):
    """Conserva la API del flujo. El panel recibe el espacio de su leyenda en este uso."""
    return detail_panel(prompt_ui(painter), background, title=title, body=body, offset=offset,
                        columns=columns, rows=rows, footer_gap=1)
