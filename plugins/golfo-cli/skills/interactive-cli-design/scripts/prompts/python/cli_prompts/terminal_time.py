"""Selector de tiempo compartido. Mantener paridad con terminal-time.mjs en time-parity.test.mjs."""

import json
import re
from pathlib import Path

if __package__:
    from .terminal_controls import Prompt, navigation_key
    from .terminal_text import edited_text
    from .terminal_ui import Feedback, Field, Inline, Legend, Question, Row, Stack, Text, Wrap
else:
    from terminal_controls import Prompt, navigation_key
    from terminal_text import edited_text
    from terminal_ui import Feedback, Field, Inline, Legend, Question, Row, Stack, Text, Wrap

_UNITS = json.loads(Path(__file__).with_name("time-units.json").read_text(encoding="utf-8"))
_ORDER = tuple(_UNITS)


def _range_message(unit):
    return f"Ingresá {_UNITS[unit]['label']} de 0 a {_UNITS[unit]['maximum']}."


def _fields(value):
    """Conserva el orden del reloj incluso si el diccionario tiene otro orden."""
    names = [unit for unit in _ORDER if isinstance(value, dict) and unit in value]
    if (not names or len(names) != len(value)
            or _ORDER.index(names[-1]) - _ORDER.index(names[0]) + 1 != len(names)):
        raise ValueError("TimePicker necesita unidades consecutivas de hours, minutes y seconds.")
    for unit in names:
        if type(value[unit]) is not int or not 0 <= value[unit] <= _UNITS[unit]["maximum"]:
            raise ValueError(_range_message(unit))
    return names


def _digits(unit):
    return len(str(_UNITS[unit]['maximum']))


def _part_error(unit, text):
    if text and not re.fullmatch("[0-9]+", text):
        return "Solo números del 0 al 9."
    if not text or len(text) > _digits(unit) or int(text) > _UNITS[unit]["maximum"]:
        return _range_message(unit)
    return ""


def parse_time(text, initial):
    """Valida la misma entrada de un flag o una pregunta en modo plano. Cada clave declara una unidad."""
    names = _fields(initial)
    parts = text.split(":") if isinstance(text, str) else []
    if len(parts) != len(names):
        raise ValueError(f"Usá el formato {time_pattern(initial)}.")
    result = {}
    for unit, part in zip(names, parts):
        error = _part_error(unit, part)
        if error:
            raise ValueError(error)
        result[unit] = int(part)
    return result


def time_input(value):
    """Valor para el comando equivalente o el valor inicial en modo plano."""
    return ":".join(str(value[unit]).zfill(_digits(unit) if index else 1)
                    for index, unit in enumerate(_fields(value)))


def time_pattern(value):
    return ":".join(_UNITS[unit]["symbol"] for unit in _fields(value))


def time_label(value):
    return " ".join(f"{value[unit]} {_UNITS[unit]['symbol']}" for unit in _fields(value))


class TimeSelection:
    """Conserva el borrador separado de los valores confirmados. El teclado pertenece a la sesión."""

    def __init__(self, initial):
        self.names = _fields(initial)
        self.value = {unit: initial[unit] for unit in self.names}
        self.focus = self.names[0]
        self.draft = None
        self.error = ""

    def input(self, sequence):
        """Recibe una tecla normalizada o una secuencia del lanzador. Devuelve una copia al confirmar todo."""
        key = navigation_key(sequence)
        if self.draft is not None:
            self._edit(key)
        elif key == "enter":
            return self.value.copy()
        elif key in ("e", "E"):
            self.draft = ""
        elif key in ("left", "right"):
            index = self.names.index(self.focus) + (-1 if key == "left" else 1)
            self.focus = self.names[index % len(self.names)]
        elif key in ("up", "down"):
            count = _UNITS[self.focus]["maximum"] + 1
            self.value[self.focus] = (self.value[self.focus] + (1 if key == "up" else -1)) % count

    def _edit(self, key):
        if key == "escape":
            self.draft = None
        elif key == "enter":
            self.error = _part_error(self.focus, self.draft)
            if self.error:
                return
            self.value[self.focus] = int(self.draft)
            self.draft = None
        elif key in ("backspace", "deleteWord", "clearLine"):
            self.draft = edited_text(self.draft, key)
        elif len(key) == 1 and not re.search(r"[\x00-\x1f\x7f-\x9f]", key):
            # Conservar la entrada inválida y un carácter extra evita aceptar -5 como 5 o 123 como 12.
            if len(self.draft) <= _digits(self.focus):
                self.draft += key if " " <= key <= "~" else "?"
        else:
            return
        self.error = _part_error(self.focus, self.draft) if self.draft else ""


def TimeField(unit, value, *, focused=False, draft=None, painter=None, gap=1, **props):
    """Una unidad entre corchetes, con el cursor dentro del campo durante la edición."""
    _fields({unit: value})
    tone = "strong" if focused else "plain"
    number = Text(value, tone=tone) if draft is None else Field(draft, painter, pointer=False)
    return Inline(Text("[", tone=tone), number, Text(_UNITS[unit]["symbol"] + " ]", tone=tone), gap=gap, **props)


def TimePicker(value, *, focus=None, draft=None, painter=None, gap=1, **props):
    """Solo las unidades declaradas. Al achicar, el salto se hace entre campos completos."""
    return Row(*(TimeField(unit, value[unit], focused=unit == focus, draft=draft if unit == focus else None,
                           painter=painter) for unit in _fields(value)), gap=gap, **props)


def TimePrompt(message, selection, *, painter=None, extra=(), navigation=None, **props):
    """Pregunta, campos, error y acciones disponibles según el modo actual."""
    if selection.draft is None:
        actions = [("↑/↓", _UNITS[selection.focus]["label"])]
        if len(selection.names) > 1:
            actions.append(("←/→", "unidad"))
        actions.extend([("E", "editar"), ("Enter", "confirmar")])
    else:
        actions = [("Enter", "aplicar")]
        if selection.draft:
            actions.append(("Backspace", "borrar"))
        actions.append(("Esc", "cancelar"))
    legend = Legend([*actions, *extra], gap=3, margin={"top": 1})
    body = TimePicker(selection.value, focus=selection.focus, draft=selection.draft, painter=painter, margin={"top": 1})
    error = Wrap(Feedback(selection.error, painter)) if selection.error else None
    return Prompt(Wrap(Question(message, painter)), body, Stack(legend, navigation), error=error, **props)
