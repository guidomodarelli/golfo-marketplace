"""Estado de captura. El llamador ejecuta recién cuando capture devuelve el borrador."""

from .keys import control_sequence, describe_key
from .matching import Choice
from .terminal_controls import detail_panel, page_size
from .terminal_ui import prompt_ui

# Los dos comandos de la captura, en el orden en que se ofrecen. El ícono lo pone `navigation_commands`.
COMMAND_BY_NAME = {"back": Choice(":atras", "Volver atrás"),
                   "menu": Choice(":menu", "Volver al menú principal")}
# Nerd Fonts (nf-fa-arrow_left y nf-fa-home) y su respaldo. Son roles fijos de la interfaz, no valores: sin emoji.
NAVIGATION_ICONS = {"back": ("\uf060", "←"), "menu": ("\uf015", "⌂")}
DEFAULT_NAVIGATION_KEYS = {"back": "ctrl+a", "menu": "ctrl+s"}
# Como la búsqueda en el historial de la shell. Solo se activa con `PromptSession.menu`.
DEFAULT_SEARCH_KEY = "ctrl+r"
SEARCH_COMMAND = ":buscar"


def navigation_commands(environment):
    """Las opciones de navegación, con el ícono de la fuente o, con `NERD_FONT=0`, el respaldo."""
    variant = 1 if environment.get("NERD_FONT") == "0" else 0
    return [command._replace(icon=NAVIGATION_ICONS[name][variant]) for name, command in COMMAND_BY_NAME.items()]


def navigation_by_key(keys=None, shortcuts=()):
    """Asocia cada secuencia de navegación con `(etiqueta de la tecla, comando)`. Falla al abrir la sesión si una tecla no
    se puede usar o ya tiene dueño."""
    keys = keys or {}
    unknown = next((name for name in keys if name not in COMMAND_BY_NAME and name != "search"), None)
    if unknown is not None:
        raise TypeError(f"navigation_keys: «{unknown}» no existe. Usá back, menu o search")
    taken = _taken_keys(shortcuts)
    navigation = {}
    for name, command in COMMAND_BY_NAME.items():
        key = keys.get(name, DEFAULT_NAVIGATION_KEYS[name])
        sequence = control_sequence(key)
        if sequence in navigation or sequence in taken or describe_key(sequence).name in taken:
            raise TypeError(f"navigation_keys: {key} ya tiene otra acción. Elegí otra tecla para «{command.label}»")
        navigation[sequence] = ("Ctrl+" + key[-1].upper(), command)
    return navigation


def _taken_keys(shortcuts):
    return {key for shortcut in shortcuts for key in shortcut.keys}


def search_key(keys, shortcuts, navigation):
    """La secuencia y el nombre de la tecla que busca en todas las acciones. Falla si ya tiene dueño."""
    key = (keys or {}).get("search", DEFAULT_SEARCH_KEY)
    sequence = control_sequence(key)
    if sequence in navigation or not {sequence, describe_key(sequence).name}.isdisjoint(_taken_keys(shortcuts)):
        raise TypeError(f"navigation_keys: {key} ya tiene otra acción. Elegí otra tecla para buscar en todo (search)")
    return sequence, "Ctrl+" + key[-1].upper()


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
                state.search_requested = navigation.args[0] == SEARCH_COMMAND
                del answers[-1 if navigation.args[0] == ":atras" else 0:]
                del state.history[len(answers):]
    finally:
        state.navigable = state.search_requested = False
        state.search_shortcut = None
        state.history = None
        state.pending_summary = ""


def panel(background, title, body, offset, columns, rows, painter):
    """Conserva la API del flujo. El panel recibe el espacio de su leyenda en este uso."""
    return detail_panel(prompt_ui(painter), background, title=title, body=body, offset=offset,
                        columns=columns, rows=rows, footer_gap=1)
