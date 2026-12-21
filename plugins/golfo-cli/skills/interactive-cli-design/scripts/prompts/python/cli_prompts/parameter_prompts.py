"""El control que corresponde a cada tipo de parámetro. Lo usan la corrida y el armador de comandos.
Todo cambio va también en `node/parameter-prompts.mjs`."""

import os

from .definition import read_value, value_problem, write_value
from .matching import Choice
from .prompts import Other


def ask_with_control(session, item, values, *, destructive=False, current=None):
    """Pregunta un dato con el control de su tipo y la misma validación que el flag. `current` es el valor a editar."""
    flag, placeholder = "--" + item.flag, item.placeholder or ""
    message = (item.question(values) if callable(item.question) else item.question) or item.description

    def validate(typed):
        return read_value(item, typed, values)[1]

    choices = [Choice(option["value"], option.get("label"), option.get("description") or "", option.get("icon") or "")
               for option in item.options or []]
    if item.kind == "choice":
        is_custom = item.open and current is not None and all(option.value != current for option in choices)
        return session.select(message, choices, current, Other(validate, placeholder) if item.open else None, flag,
                              initial_text=current if is_custom else None)
    if item.kind == "many":
        return session.multiselect(message, choices, minimum=item.minimum or 0, flag=flag, default=current or ())
    if item.kind == "time":
        return session.time(message, initial=current or item.initial, flag=flag)
    if item.kind == "secret":
        return session.secret(message, validate=lambda typed: value_problem(item, typed, values), flag=flag)
    if item.kind == "toggle":
        return session.confirm(message, destructive=destructive, flag=flag)
    typed = session.text(message, placeholder=placeholder, validate=validate, flag=flag,
                         initial_value="" if current is None else write_value(item, current))
    return None if typed is None else read_value(item, typed, values)[0]


def ask_parameter(session, item, values, **options):
    """Pregunta un dato de la corrida. Respeta el control propio de la definición, si lo hay."""
    return item.ask(session, values) if item.ask else ask_with_control(session, item, values, **options)


def edit_parameter(session, item, values, current):
    """Edita un flag en el armador. De un secreto se pide la ruta, porque su valor no va en un comando."""
    if item.kind != "secret":
        return ask_with_control(session, item, values, current=current)
    return session.text(item.description + " · ruta del archivo", flag="--" + item.flag, initial_value=current or "",
                        validate=lambda typed: None if os.path.exists(typed) else "No encuentro ese archivo. Acá va la ruta, no el secreto.")
