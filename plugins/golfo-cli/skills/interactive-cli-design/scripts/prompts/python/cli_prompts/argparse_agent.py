"""Para un CLI que ya usa `argparse` y no conviene pasar a `define_cli`: el esquema de `--help --json`, los errores del
parser en español y un solo documento JSON por corrida. En un CLI nuevo usá `define_cli` y `run_cli`."""

import argparse
import json
import re
import shutil
import sys
import textwrap

from .definition import EXIT_CODES, SCHEMA_VERSION
from .definition_help import AGENT_SECTION, agent_usage
from .safe_message import unexpected_message
from .terminal_env import is_agent_session
from .text import strip_ansi

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
# Lo que puede llevar `error.code` aunque el CLI no declare ninguno.
PARSER_ERRORS = ("missing_flags", "unknown_flag", "unexpected_argument", "invalid_value", "missing_value", "conflict", "unexpected")
MINIMUM_HELP_COLUMNS, MAXIMUM_HELP_COLUMNS = 24, 80
# Flags que todo CLI tiene y que el auditor prueba por su cuenta.
BUILTIN_FLAGS = {"--help", "--version", "--json", "--no-input"}
REPEATED_ACTIONS = (argparse._AppendAction, argparse._ExtendAction) if hasattr(argparse, "_ExtendAction") else (argparse._AppendAction,)


def _joined(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " y " + names[-1]


# Mensaje de argparse → (código, texto). Cambian poco entre versiones, y lo que no coincide sale con su texto original.
def _missing(match):
    names = [name.split("/")[-1].strip() for name in match[1].split(", ")]
    return "missing_flags", f"Falta{'n' if len(names) > 1 else ''} {_joined(names)}.", {"missing": [{"flag": name} for name in names]}


def _unknown(match):
    # Un valor suelto puede ser un secreto mal pasado: se nombra solo el flag.
    names = [word.split("=")[0] for word in match[1].split() if word.startswith("-")]
    if not names:
        return "unexpected_argument", "Sobra un valor sin flag.", {}
    return "unknown_flag", f"No existe{'n' if len(names) > 1 else ''} {_joined(names)}.", {"flag": names[0]}


def _choice(match):
    values = re.findall(r"[^\s,'\"]+", match[3])
    return "invalid_value", f"{match[1]}: «{match[2]}» no es válido. Usá {', '.join(values)}.", {"flag": match[1], "values": values}


def _count(match):
    wanted = {"one argument": "un valor", "at least one argument": "al menos un valor", "at most one argument": "como mucho un valor"}.get(match[2])
    if wanted is None:
        wanted = f"{match[2].split()[0]} valores"
    return "missing_value", f"{match[1]} necesita {wanted}.", {"flag": match[1]}


ARGUMENT = r"argument (?:[^\s:]*/)?([^\s:/]+): "
TRANSLATIONS = (
    (re.compile(r"the following arguments are required: (.+)"), _missing),
    (re.compile(r"unrecognized arguments: (.+)", re.DOTALL), _unknown),
    (re.compile(ARGUMENT + r"invalid choice: '?(.*?)'? \(.*?choose from (.+)\)", re.DOTALL), _choice),
    (re.compile(ARGUMENT + r"expected (.+)"), _count),
    (re.compile(ARGUMENT + r"invalid (\w+) value: .*", re.DOTALL),
     lambda match: ("invalid_value", f"{match[1]}: el valor no es del tipo esperado ({match[2]}).", {"flag": match[1]})),
    (re.compile(ARGUMENT + r"not allowed with argument (?:\S*/)?(\S+)"),
     lambda match: ("conflict", f"{match[1]} no va junto con {match[2]}.", {"flag": match[1]})),
    (re.compile(r"one of the arguments (.+) is required"),
     lambda match: ("missing_flags", f"Falta uno de estos: {match[1].replace(' ', ', ')}.", {})),
    (re.compile(ARGUMENT + r"(.+)", re.DOTALL), lambda match: ("invalid_value", f"{match[1]}: {match[2]}", {"flag": match[1]})),
)

# Cuántos valores puede tomar un flag según su `nargs`. Un número se toma como está.
MAXIMUM_VALUES = {None: 1, "?": 1, "*": float("inf"), "+": float("inf"), argparse.REMAINDER: float("inf")}


def translated_error(message):
    """Código estable, mensaje en español y campos extra de un error de `argparse`."""
    for pattern, translate in TRANSLATIONS:
        match = pattern.fullmatch(message)
        if match:
            return translate(match)
    return "invalid_value", message, {}


def _subcommands(parser):
    return {name: child for action in parser._actions if isinstance(action, argparse._SubParsersAction) for name, child in action.choices.items()}


def _split_short_options(parser, word):
    """Separa `-vv` o `-vtVALOR` en los flags cortos y el valor pegado al último."""
    if not re.match(r"-[^-]", word):
        return "", "", ""
    for index, letter in enumerate(word[1:], 1):
        action = parser._option_string_actions.get(f"-{letter}")
        if not action:
            return "", "", ""
        if action.nargs != 0:
            value = word[index + 1:]
            return word[:index + 1], "=" if value else "", value[1:] if value.startswith("=") else value
    return word, "", ""


class ParserExit(SystemExit):
    """Lo que lanza el parser ante un error de uso. Es un `SystemExit`, así que quien no lo atrapa sale con 2."""

    def __init__(self, error_code, message, details, usage):
        super().__init__(EXIT_USAGE)
        self.error_code, self.message, self.details, self.usage = error_code, message, details, usage


class AgentArgumentParser(argparse.ArgumentParser):
    """`argparse` que no escribe ni sale por su cuenta: `error()` lanza `ParserExit` con el mensaje concreto. No acepta
    abreviaturas. Los subparsers heredan la clase."""

    def __init__(self, *arguments, **options):
        options.setdefault("allow_abbrev", False)
        super().__init__(*arguments, **options)
        if hasattr(self, "color") and "color" not in options:  # Python 3.14 pinta la ayuda en toda terminal
            self.color = not is_agent_session(self.prog)

    # La completa `run_argparse` en el parser principal: un subcomando no repite la sección.
    agent_errors = None

    def format_help(self):
        shown = super().format_help()
        if self.agent_errors is None:
            return shown
        usage = agent_usage(self.prog, self.agent_errors if "--json" in self._option_string_actions else None)
        width = max(MINIMUM_HELP_COLUMNS, min(shutil.get_terminal_size().columns, MAXIMUM_HELP_COLUMNS)) - 2
        lines = [line for text in usage for line in textwrap.wrap(text, width - 2, break_long_words=False, break_on_hyphens=False)]
        return f"{shown}\n{AGENT_SECTION}\n" + "".join(f"  {line}\n" for line in lines)

    def _all_actions(self):
        for action in self._actions:
            yield action
            if isinstance(action, argparse._SubParsersAction):
                for child in action.choices.values():
                    yield from AgentArgumentParser._all_actions(child)

    def _retry_command(self, arguments, missing):
        """Lo recibido más lo que falta, para completar. Un valor sin lista cerrada puede ser un secreto: va su lugar."""
        choices = {name: [str(choice) for choice in action.choices or ()] for action in self._all_actions()
                   for name in (*action.option_strings, _shown_name(action))}
        parser, parts, flag, pending = self, [self.prog], None, 0
        for word in arguments:
            name, separator, value = word.partition("=")
            action = parser._option_string_actions.get(name)
            if not action and pending <= 0:
                name, separator, value = _split_short_options(parser, word)
                action = parser._option_string_actions.get(f"-{name[-1:]}")
            if action:
                flag, pending = name if name in choices else f"-{name[-1]}", MAXIMUM_VALUES.get(action.nargs, action.nargs)
                parts.append(name)
                if not separator:
                    continue
                word = value
            is_value = action is not None or pending > 0
            subcommands = {} if is_value else _subcommands(parser)
            parts.append(word if word in subcommands or is_value and word in choices.get(flag, ()) else "<valor>")
            parser = subcommands.get(word, parser)
            pending = 0 if separator and action else pending - 1
        for name in missing:
            options = "|".join(choices.get(name, ()))
            parts.append(f"{name} <{options or name.lstrip('-')}>" if name.startswith("-") else f"<{options or name}>")
        return " ".join(parts)

    def parse_args(self, args=None, namespace=None):
        """`argparse` avisa lo que falta antes que lo que no existe. Un flag mal escrito explica mejor los dos."""
        arguments = list(sys.argv[1:] if args is None else args)
        try:
            return super().parse_args(arguments, namespace)
        except ParserExit as error:
            known = {name for action in self._all_actions() for name in action.option_strings}
            written = arguments[:arguments.index("--")] if "--" in arguments else arguments
            unknown = [word for word in written if re.match(r"--[A-Za-z]", word) and word.split("=")[0] not in known]
            if error.error_code == "missing_flags" and unknown:
                self.error("unrecognized arguments: " + " ".join(unknown))
            if "missing" in error.details:
                error.details["retry_command"] = self._retry_command(arguments, [entry["flag"] for entry in error.details["missing"]])
            raise

    def error(self, message):
        code, text, details = translated_error(message)
        raise ParserExit(code, text, details, strip_ansi(self.format_usage()).strip())


class CommandResult:
    """Lo que pasó en una acción. Creá uno por acción: el último error mostrado no debe pasar a la siguiente."""

    def __init__(self):
        self.data, self.warnings, self.done = None, [], []
        self.resume_command = None
        self.error = None

    def show_error(self, message, code="unexpected", **details):
        """Muestra el error a la persona y lo guarda: así el JSON lleva la misma causa. `details` admite `info_command`,
        con el comando que muestra qué campos acepta la operación."""
        self.error = {"code": code, "message": message, **details}
        print(f"error: {message}", file=sys.stderr)

    def document(self, exit_code):
        if exit_code == EXIT_OK:
            return {"ok": True, "data": self.data, "warnings": self.warnings}
        error = self.error or {"code": "unexpected", "message": f"La acción terminó con código {exit_code} sin informar la causa."}
        return {"ok": False, "error": error, "done": self.done, "resume_command": self.resume_command}


def run_argparse(parser, run, *, argv=None, schema=None):
    """Corre `run(arguments, result)` y devuelve el código de salida, para pasarlo a `sys.exit`.

    El parser tiene que ser `AgentArgumentParser` y declarar `--json`. `schema` es el documento de `argparse_schema`, que
    sale con `--help --json`. `run` devuelve el código (o nada si salió bien) y anota el resultado en `result`."""
    argv = list(sys.argv[1:] if argv is None else argv)
    parser.agent_errors = list(dict.fromkeys([*PARSER_ERRORS, *(schema or {}).get("error_codes", ())]))
    options = argv[:argv.index("--")] if "--" in argv else argv
    as_json = "--json" in options
    if as_json and schema is not None and {"-h", "--help"} & set(options):
        print(json.dumps(schema, ensure_ascii=False, indent=2))
        return EXIT_OK
    result = CommandResult()

    def finish(exit_code):
        if as_json:
            print(json.dumps(result.document(exit_code), ensure_ascii=False))
        return exit_code

    try:
        arguments = parser.parse_args(argv)
    except ParserExit as error:
        if not as_json:
            print(error.usage, file=sys.stderr)
        result.show_error(error.message, error.error_code, **error.details)
        if not as_json and "retry_command" in error.details:
            print(f"Reintentá: {error.details['retry_command']}", file=sys.stderr)
        return finish(EXIT_USAGE)
    try:
        return finish(run(arguments, result) or EXIT_OK)
    except Exception as error:
        result.error = {"code": "unexpected", "message": unexpected_message(error)}
        finish(EXIT_FAILED)
        raise


def _shown_name(action):
    """El nombre que muestra la ayuda: el flag largo o, en un posicional, el suyo sin guiones."""
    if action.option_strings:
        return next((option for option in action.option_strings if option.startswith("--")), action.option_strings[0])
    return action.metavar if isinstance(action.metavar, str) else action.dest


def _flag_type(action):
    if isinstance(action, REPEATED_ACTIONS) or action.nargs in ("*", "+", argparse.REMAINDER) or isinstance(action.nargs, int) and action.nargs > 1:
        return "many" if action.choices else "text"
    if action.nargs == 0:
        return "toggle"
    if action.choices:
        return "choice"
    return "number" if action.type is int else "path" if isinstance(action.type, argparse.FileType) else "text"


def _describe_action(action, required, values, exclusive):
    name = _shown_name(action)
    kind = _flag_type(action)
    result = {"flag": name, "type": kind}
    short = next((option for option in action.option_strings if re.fullmatch(r"-[A-Za-z]", option)), None)
    if short and short != name:
        result["short"] = short
    result["description"] = (action.help or "") % {**vars(action), "prog": ""} if action.help else ""
    wanted = required.get(name)
    result["required"] = bool(action.required and action.nargs != "?") if wanted is None else bool(wanted)
    if isinstance(wanted, dict):
        result["when"] = {flag: [expected] if isinstance(expected, str) else list(expected) for flag, expected in wanted.items()}
    if not action.option_strings:
        result["positional"] = True
    # `values` nombra lo que se valida fuera del parser. Sin `choices` la lista solo sugiere, salvo que se declare acá.
    options = values.get(name, action.choices if not isinstance(action.choices, dict) else None)
    if options is not None:
        result["values"] = [{"value": str(option)} for option in options]
        if kind == "text":
            result["type"] = "many" if isinstance(action, REPEATED_ACTIONS) or action.nargs in ("*", "+") else "choice"
    if action.default not in (None, argparse.SUPPRESS, [], ()):
        # En un interruptor, `default` dice si ese flag arranca puesto. Uno inverso, como `--no-cache` con `store_false`,
        # arranca sin poner aunque su destino valga `True`. Solo puede arrancar puesto el que también tiene su `--no-`.
        starts_on = action.default is True and f"--no-{name[2:]}" in action.option_strings
        result["default"] = starts_on if kind == "toggle" else ",".join(map(str, action.default)) if isinstance(action.default, (list, tuple)) else str(action.default)
    others = [_shown_name(other) for group in exclusive if action in group for other in group if other is not action]
    if others:
        result["conflicts"] = others
    return result


def _describe_parser(parser, required, values):
    exclusive = [group._group_actions for group in parser._mutually_exclusive_groups]
    return [_describe_action(action, required, values, exclusive) for action in parser._actions
            if action.help != argparse.SUPPRESS and not isinstance(action, argparse._SubParsersAction) and _shown_name(action) not in BUILTIN_FLAGS]


def argparse_schema(parser, *, version, name=None, required=None, values=None, errors=()):
    """El documento de `--help --json` que lee `cli-audit --all`, armado desde el parser para que no se desactualice.

    `required` corrige lo que el parser no sabe: `{"--site": True}` si se exige a mano, o `{"--reason": {"--action":
    "borrar"}}` si depende de otro flag. `values` da los valores que se validan fuera del parser:
    `{"--site": ["BR", "AR"]}`. Lo oculto con `help=argparse.SUPPRESS` queda afuera. Falla si nombran un flag que no existe."""
    required, values = dict(required or {}), dict(values or {})
    subparsers = next((action for action in parser._actions if isinstance(action, argparse._SubParsersAction)), None)
    # Un alias apunta al mismo parser: se describe una vez, con su primer nombre.
    commands = {} if subparsers is None else {id(child): (command, child) for command, child in reversed(list(subparsers.choices.items()))}
    help_by_command = {} if subparsers is None else {choice.dest: choice.help for choice in subparsers._choices_actions}
    visible = [(command, child) for command, child in reversed(list(commands.values())) if help_by_command.get(command) != argparse.SUPPRESS]
    known = {_shown_name(action) for current in [parser, *(child for _, child in visible)] for action in current._actions}
    unknown = sorted({*required, *values} - known)
    if unknown:
        raise ValueError(f"argparse_schema: el parser no tiene {_joined(unknown)}")
    return {
        "schema_version": SCHEMA_VERSION, "name": name or parser.prog, "version": version, "description": parser.description or "",
        "flags": _describe_parser(parser, required, values),
        "commands": [{"name": command, "description": help_by_command.get(command) or child.description or "", "flags": _describe_parser(child, required, values)}
                     for command, child in visible],
        "json": any("--json" in action.option_strings for action in parser._actions),
        "exit_codes": EXIT_CODES, "error_codes": list(dict.fromkeys([*PARSER_ERRORS, *errors])),
    }
