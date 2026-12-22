"""Definición única de un CLI. De acá salen el parser, la ayuda, las preguntas, el comando equivalente y el JSON
que leen los agentes y `cli-audit`. Todo cambio va también en `node/definition.mjs`, con su caso en
`tests/definition-parity.test.mjs`."""

import re
from types import SimpleNamespace

from .terminal_time import parse_time, time_input, time_pattern

SCHEMA_VERSION = 1
NONE_VALUE = "none"
EFFECTS = ("read", "write", "destroy")
EXIT_CODES = {"0": "bien", "1": "falló o se canceló", "2": "uso incorrecto o faltan datos", "130": "cancelado con Ctrl+C", "143": "cortado con SIGTERM"}
# Códigos de uso que produce el parser. El CLI suma los suyos en `errors`.
USAGE_ERRORS = ("unknown_flag", "missing_command", "unknown_command", "unexpected_argument", "missing_value", "invalid_value",
                "repeated_flag", "conflict", "not_applicable", "missing_flags", "confirmation_required", "secret_missing")
# Códigos que pone `run_cli` por su cuenta: una cancelación y un fallo sin prever.
RUN_ERRORS = ("cancelled", "unexpected")

FLAG_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
SHORT_NAME = re.compile(r"[A-Za-z]")
SECRET_NAME = re.compile(r"(?:^|-)(?:token|password|passwd|secret|secreto|clave|contrasena|api-key|apikey|credential|credencial)\Z")
INTEGER = re.compile(r"-?[0-9]+")
MAXIMUM_INTEGER = 9007199254740991
SHOWN_VALUE_LENGTH = 60
OPTIONAL_FIELDS = ("short", "default", "options", "minimum", "maximum", "pattern", "hint", "validate", "when", "initial",
                   "open", "sensitive", "confirms", "positional", "question", "placeholder", "ask", "icon")


class DefinitionError(TypeError):
    """Las constantes del CLI fallan al definirse, antes de ejecutar nada. Cada problema lleva un código estable."""

    def __init__(self, name, problems):
        plural = " problema" if len(problems) == 1 else " problemas"
        super().__init__(f"defineCli: {name} tiene {len(problems)}{plural}\n"
                         + "\n".join(f"  {problem['rule']} {problem['message']}" for problem in problems))
        self.problems = problems


def _as_choice(option):
    if isinstance(option, str):
        return {"value": option}
    return dict(option) if isinstance(option, dict) else {
        "value": option.value, "label": option.shown_label, "description": option.description, "icon": option.icon}


def _parameter(kind, props):
    return {"kind": kind, **props}


def choice(options, **props):
    """Una opción exclusiva. Con `open` acepta también un valor propio, validado con `pattern` o `validate`."""
    return _parameter("choice", {**props, "options": [_as_choice(option) for option in options]})


def many(options, **props):
    """Varias opciones: `--x a,b`, repetible, con `none` para la lista vacía."""
    return _parameter("many", {**props, "options": [_as_choice(option) for option in options]})


def text(**props):
    return _parameter("text", props)


def path(**props):
    return _parameter("path", props)


def number(**props):
    """Entero con `minimum` y `maximum` opcionales."""
    return _parameter("number", props)


def time(initial, **props):
    """Las unidades de `initial` fijan el formato, como en `session.time`."""
    return _parameter("time", {**props, "initial": initial})


def toggle(**props):
    return _parameter("toggle", props)


def secret(**props):
    """Un secreto entra por `--<nombre>-file` o se pregunta. Su valor nunca es un argumento."""
    return _parameter("secret", props)


def _flag_name(key):
    return re.sub(r"[A-Z]", lambda letter: "-" + letter.group().lower(), key.replace("_", "-"))


ARGUMENTS = {"choice": "valor", "many": "a,b", "text": "texto", "path": "ruta", "number": "n", "secret": "ruta"}


def _complete_parameter(key, source):
    kind = source["kind"]
    name = _flag_name(key)
    argument = None if kind == "toggle" else source.get("argument") or (
        time_pattern(source["initial"]) if kind == "time" else ARGUMENTS[kind])
    unknown = set(source) - set(OPTIONAL_FIELDS) - {"kind", "description", "required", "argument"}
    if unknown:
        raise TypeError(f"defineCli: --{name} no admite {', '.join(sorted(unknown))}")
    return SimpleNamespace(**{**dict.fromkeys(OPTIONAL_FIELDS), "required": False, "description": "", **source, "key": key,
                              "argument": argument, "flag": name + "-file" if kind == "secret" else name})


def _parse_integer(typed):
    """Enteros sin perder precisión, igual en Node y en Python."""
    if not INTEGER.fullmatch(typed) or len(typed.lstrip("-").lstrip("0")) > 16:
        return None
    value = int(typed)
    return value if abs(value) <= MAXIMUM_INTEGER else None


def listed(values):
    values = list(values)
    return "".join(values) if len(values) < 2 else ", ".join(values[:-1]) + " o " + values[-1]


def shown_value(value):
    """Texto del usuario apto para un mensaje: una línea, sin controles y acotado."""
    clean = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(value))
    return clean[:SHOWN_VALUE_LENGTH] + "…" if len(clean) > SHOWN_VALUE_LENGTH else clean


def _not_integer(value):
    return f"«{shown_value(value)}» no es un número entero."


def value_problem(source, value, values=None, *, custom=True):
    """Única validación de un valor ya convertido. La usan el flag, la pregunta y el builder."""
    kind, minimum, maximum = source.kind, source.minimum, source.maximum
    valid = [option["value"] for option in source.options or []]

    def rejected(item):
        return "El valor no es válido." if source.sensitive else f"«{shown_value(item)}» no es válido."

    if kind == "choice" and value not in valid and not source.open:
        return f"{rejected(value)} Usá {listed(valid)}."
    if kind == "many":
        unknown = next((item for item in value if item not in valid), None)
        if unknown is not None:
            return f"{rejected(unknown)} Usá {listed(valid)}."
        if len(value) < (minimum or 0):
            return f"Elegí al menos {minimum}."
    if kind == "number":
        if type(value) is not int or abs(value) > MAXIMUM_INTEGER:
            return _not_integer(value)
        if minimum is not None and value < minimum:
            return f"El mínimo es {minimum}."
        if maximum is not None and value > maximum:
            return f"El máximo es {maximum}."
    if kind in ("text", "path", "secret") and not str(value).strip():
        return "No puede estar vacío."
    is_listed = kind == "choice" and value in valid
    if source.pattern and not is_listed and not re.fullmatch(source.pattern, str(value), re.ASCII):
        return source.hint or rejected(value)
    return (source.validate(value, values or {}) or None) if source.validate and custom else None


def read_value(source, typed, values=None, *, custom=True):
    """Convierte lo escrito en un flag o en el builder. Devuelve `(valor, problema)`."""
    value = typed
    if source.kind == "number":
        value = _parse_integer(typed)
        if value is None:
            return None, _not_integer(typed)
    elif source.kind == "time":
        try:
            value = parse_time(typed, source.initial)
        except ValueError as error:
            return None, str(error)
    elif source.kind == "many":
        items = [item.strip() for item in typed.split(",") if item.strip()]
        value = [] if items == [NONE_VALUE] else list(dict.fromkeys(items))
    if source.kind == "secret":
        problem = None if typed.strip() else "Falta la ruta del archivo."
    else:
        problem = value_problem(source, value, values, custom=custom)
    return (None, problem) if problem else (value, None)


def write_value(source, value):
    """El valor como se escribe en la línea de comandos."""
    if source.kind == "many":
        return ",".join(value) if value else NONE_VALUE
    return time_input(value) if source.kind == "time" else str(value)


def _as_list(expected):
    return list(expected) if isinstance(expected, (list, tuple)) else [expected]


def matches(when, values):
    for key, expected in (when or {}).items():
        actual, accepted = values.get(key), _as_list(expected)
        if not (any(item in actual for item in accepted) if isinstance(actual, list) else actual in accepted):
            return False
    return True


def applies(source, values):
    """Si el parámetro corresponde con los valores elegidos hasta ahora."""
    return matches(source.when, values)


def _parameter_problems(source, by_key, label):
    problems = []

    def report(rule, message):
        problems.append({"rule": rule, "message": label + message})

    kind = source.kind
    if not FLAG_NAME.fullmatch(source.flag):
        report("DEF001", "necesita un nombre en kebab-case.")
    if source.short is not None and not SHORT_NAME.fullmatch(source.short):
        report("DEF002", "el corto tiene que ser una sola letra.")
    if not source.description.strip():
        report("DEF004", "necesita una descripción para la ayuda.")
    if kind in ("choice", "many"):
        options = [option["value"] for option in source.options]
        if not options:
            report("DEF005", "necesita al menos una opción.")
        if len(set(options)) != len(options):
            report("DEF005", "repite una opción.")
        if kind == "many" and any("," in option or option == NONE_VALUE for option in options):
            report("DEF005", "una opción no puede llevar coma ni llamarse none.")
    if kind != "secret" and SECRET_NAME.search(source.flag):
        report("DEF006", "parece un secreto. Declaralo con secret.")
    if kind == "secret" and source.default is not None:
        report("DEF006", "un secreto no lleva valor por defecto.")
    if source.default is not None and kind != "secret":
        if kind == "toggle":
            problem = None if isinstance(source.default, bool) else "tiene que ser booleano."
        else:
            problem = value_problem(source, source.default)
        if problem:
            report("DEF007", "el valor por defecto no es válido. " + problem)
    if source.required and source.default is not None:
        report("DEF008", "es obligatorio y tiene valor por defecto.")
    if kind == "toggle" and source.required:
        report("DEF008", "un interruptor no puede ser obligatorio. Usá confirms.")
    if source.confirms and kind != "toggle":
        report("DEF008", "confirms solo va en un interruptor.")
    if source.positional and kind in ("toggle", "many", "secret"):
        report("DEF008", "no puede ser posicional.")
    for key in source.when or {}:
        if key not in by_key or key == source.key:
            report("DEF009", f"when nombra {key}, que no es otro parámetro.")
    return problems


def _is_positive_integer(limit):
    return isinstance(limit, int) and not isinstance(limit, bool) and limit >= 1


def _scope_problems(scope, inherited, label):
    everything = [*inherited, *scope.params]
    by_key = {item.key: item for item in everything}
    problems = [problem for item in scope.params for problem in _parameter_problems(item, by_key, f"{label}--{item.flag}: ")]
    names = {"help", "version", "no-input", "json"}
    shorts = {"h": "help", "V": "version"}
    for item in everything:
        if item.flag in names:
            problems.append({"rule": "DEF001", "message": f"{label}--{item.flag}: nombre repetido o reservado."})
        names.add(item.flag)
        if not item.short:
            continue
        if item.short in shorts:
            problems.append({"rule": "DEF003", "message": f"{label}-{item.short}: lo usan --{shorts[item.short]} y --{item.flag}."})
        shorts[item.short] = item.flag
    for item in everything:
        if item.kind == "toggle" and "no-" + item.flag in names:
            problems.append({"rule": "DEF001", "message": f"{label}--{item.flag}: se apaga con --no-{item.flag}, que ya está en uso."})
    for group in scope.conflicts:
        unknown = [key for key in group if key not in by_key]
        if unknown or len(group) < 2:
            names_text = ": " + ", ".join(unknown) if unknown else ""
            problems.append({"rule": "DEF010", "message": f"{label}conflicts necesita dos parámetros existentes{names_text}."})
        elif sum(by_key[key].required and not by_key[key].when for key in group) > 1:
            problems.append({"rule": "DEF010", "message": f"{label}conflicts excluye dos parámetros obligatorios: {', '.join(group)}."})
    if scope.effects not in EFFECTS:
        problems.append({"rule": "DEF011", "message": f"{label}effects tiene que ser {listed(EFFECTS)}."})
    if scope.effects == "destroy" and not any(item.kind == "toggle" and item.confirms for item in everything):
        problems.append({"rule": "DEF012", "message": label + "una acción que borra necesita un interruptor con confirms, como --force."})
    for name, wait in scope.waits.items():
        limits = [wait[key] for key in ("attempts", "seconds") if wait.get(key) is not None]
        if not all(_is_positive_integer(limit) for limit in limits):
            problems.append({"rule": "DEF013", "message": f"{label}la espera {name} necesita enteros positivos."})
    return problems


def _complete_scope(*, params=None, conflicts=(), examples=(), effects="read", waits=None, **rest):
    return dict(rest, params=[_complete_parameter(key, source) for key, source in (params or {}).items()],
                conflicts=[list(group) for group in conflicts], examples=list(examples), effects=effects, waits=waits or {})


def define_cli(*, name, version, description, command=None, commands=None, exit_codes=None, errors=(), json=False, **source):
    """Devuelve la definición completa. Lanza `DefinitionError` con todos los problemas juntos."""
    root = _complete_scope(**source)
    definition = SimpleNamespace(
        **root, name=name, version=version, description=description, command=command or name, errors=list(errors), json=json,
        exit_codes={**EXIT_CODES, **{str(code): meaning for code, meaning in (exit_codes or {}).items()}},
        commands=[SimpleNamespace(name=key, **_complete_scope(**{"description": "", **entry})) for key, entry in (commands or {}).items()])
    # Los códigos numéricos salen en orden, como los ordena JavaScript.
    definition.exit_codes = dict(sorted(definition.exit_codes.items(), key=lambda item: int(item[0])))
    problems = [{"rule": "DEF004", "message": f"falta {field}."} for field in ("name", "version", "description")
                if not getattr(definition, field)]
    problems += _scope_problems(definition, [], "")
    for entry in definition.commands:
        if not FLAG_NAME.fullmatch(entry.name):
            problems.append({"rule": "DEF001", "message": f"{entry.name}: necesita un nombre en kebab-case."})
        if not entry.description:
            problems.append({"rule": "DEF004", "message": f"{entry.name}: necesita una descripción."})
        problems += _scope_problems(entry, definition.params, entry.name + " ")
    if problems:
        raise DefinitionError(name or "el CLI", problems)
    return definition


def scope_of(definition, command_name=None):
    """Parámetros y reglas que valen para un subcomando, o para el CLI si no tiene."""
    entry = next((item for item in definition.commands if item.name == command_name), None)
    if entry is None:
        return definition
    return SimpleNamespace(**{**vars(entry), "params": [*definition.params, *entry.params],
                              "conflicts": [*definition.conflicts, *entry.conflicts], "waits": {**definition.waits, **entry.waits}})


def wait_note(definition, name, attempt, command_name=None):
    """El texto de una espera sale de los mismos límites que usa el reintento."""
    wait = scope_of(definition, command_name).waits.get(name)
    if wait is None:
        raise ValueError(f"waitNote: {name} no está en waits")
    attempts, seconds = wait.get("attempts"), wait.get("seconds")
    parts = [f"reintentando, {attempt}" + (f"/{attempts}" if attempts else "") if attempt > 1 else "",
             f"hasta {seconds} s" if seconds else ""]
    return " · ".join(part for part in parts if part)


def _describe_parameter(source, flag_of, conflicts):
    result = {"flag": "--" + source.flag}
    if source.short:
        result["short"] = "-" + source.short
    result["type"] = source.kind
    if source.argument:
        result["argument"] = source.argument
    result["description"] = source.description
    result["required"] = source.required
    if source.positional:
        result["positional"] = True
    if source.confirms:
        result["confirms"] = True
    if source.kind == "secret" or source.sensitive:
        result["secret"] = True
    if source.options is not None:
        result["values"] = [{key: option[key] for key in ("value", "description") if option.get(key)} for option in source.options]
    if source.open:
        result["open"] = True
    if source.default is not None:
        result["default"] = source.default if source.kind == "toggle" else write_value(source, source.default)
    for limit in ("minimum", "maximum", "pattern"):
        if getattr(source, limit) is not None:
            result[limit] = getattr(source, limit)
    if source.when:
        result["when"] = {flag_of(key): _as_list(expected) for key, expected in source.when.items()}
    excluded = dict.fromkeys(key for group in conflicts if source.key in group for key in group if key != source.key)
    if excluded:
        result["conflicts"] = [flag_of(key) for key in excluded]
    return result


def _describe_scope(scope, everything):
    def flag_of(key):
        return "--" + next(item.flag for item in everything if item.key == key)

    result = {"effects": scope.effects, "flags": [_describe_parameter(item, flag_of, scope.conflicts) for item in scope.params]}
    if scope.waits:
        result["waits"] = scope.waits
    return {**result, "examples": scope.examples}


def error_codes(definition):
    """Todos los valores que puede tener `error.code`."""
    return list(dict.fromkeys([*USAGE_ERRORS, *RUN_ERRORS, *definition.errors]))


def describe_cli(definition):
    """Datos de `--help --json`. Otro lenguaje puede emitir la misma forma y usar el mismo verificador."""
    return {
        "schema_version": SCHEMA_VERSION, "name": definition.name, "command": definition.command,
        "version": definition.version, "description": definition.description,
        **_describe_scope(definition, definition.params),
        "commands": [{"name": entry.name, "description": entry.description,
                      **_describe_scope(entry, [*definition.params, *entry.params])} for entry in definition.commands],
        "json": definition.json, "exit_codes": definition.exit_codes, "error_codes": error_codes(definition),
    }
