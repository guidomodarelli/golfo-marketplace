"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .keys import control_sequence, describe_key
from .matching import Choice
from .terminal_controls import detail_panel, page_size
from .terminal_ui import prompt_ui

# Los dos comandos de la captura, en el orden en que se ofrecen.
COMMAND_BY_NAME = {"back": Choice(":atras", "Volver atrás", icon="🔙"),
                   "menu": Choice(":menu", "Volver al menú principal", icon="🏠")}
COMMANDS = list(COMMAND_BY_NAME.values())
DEFAULT_NAVIGATION_KEYS = {"back": "ctrl+k", "menu": "ctrl+l"}


def navigation_by_key(keys=None, shortcuts=()):
    """Asocia cada secuencia de navegación con `(etiqueta de la tecla, comando)`. Falla al abrir la sesión si una tecla no
    se puede usar o ya tiene dueño."""
    keys = keys or {}
    unknown = next((name for name in keys if name not in COMMAND_BY_NAME), None)
    if unknown is not None:
        raise TypeError(f"navigation_keys: «{unknown}» no existe. Usá back o menu")
    taken = {key for shortcut in shortcuts for key in shortcut.keys}
    navigation = {}
    for name, command in COMMAND_BY_NAME.items():
        key = keys.get(name, DEFAULT_NAVIGATION_KEYS[name])
        sequence = control_sequence(key)
        if sequence in navigation or sequence in taken or describe_key(sequence).name in taken:
            raise TypeError(f"navigation_keys: {key} ya tiene otra acción. Elegí otra tecla para «{command.label}»")
        navigation[sequence] = ("Ctrl+" + key[-1].upper(), command)
    return navigation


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
