"""Ayuda y errores de uso armados desde la definición. Todo cambio va también en `node/definition-help.mjs`."""

import json
import re

from .definition import NONE_VALUE, _as_list, error_codes, listed, scope_of, write_value
from .terminal_controls import Flag, Help, HelpOptions
from .terminal_env import agent_override_variable
from .terminal_reports import Definitions
from .terminal_ui import Notice, Paragraph, Stack, Text


def _sentence(text):
    return re.sub(r"\.\Z", "", text) + "."


def _word(value):
    return ("true" if value else "false") if isinstance(value, bool) else str(value)


def builtin_options(definition):
    """Flags que agrega el ejecutor: nombre, corto y descripción."""
    json_option = [("json", None, "Escribe un solo documento JSON en stdout.")] if definition.json else []
    extra = " Con --json, la definición completa." if definition.json else ""
    return [("no-input", None, "Nunca pregunta. Si falta algo, sale con código 2."), *json_option,
            ("help", "h", "Muestra esta ayuda." + extra), ("version", "V", "Muestra la versión.")]


def parameter_note(scope, item):
    """Explica valores, límites y relaciones con los mismos datos que usa el parser."""
    def flag_of(key):
        return "--" + next(candidate.flag for candidate in scope.params if candidate.key == key)

    parts = [_sentence(item.description)]
    if item.options is not None and not item.sensitive:
        parts.append(f"Valores: {listed(option['value'] for option in item.options)}" + (", u otro." if item.open else "."))
    if item.kind == "many":
        parts.append("Se separan con coma" + ("." if item.minimum else f" y {NONE_VALUE} los quita todos."))
    if item.kind == "number" and item.minimum is not None:
        parts.append(f"Mínimo {item.minimum}.")
    if item.kind == "number" and item.maximum is not None:
        parts.append(f"Máximo {item.maximum}.")
    if item.default is not None and item.kind != "toggle" and not item.sensitive:
        parts.append(f"Por defecto: {write_value(item, item.default)}.")
    for key, expected in (item.when or {}).items():
        parts.append(f"Solo con {flag_of(key)} {listed(map(_word, _as_list(expected)))}.")
    excluded = dict.fromkeys(key for group in scope.conflicts if item.key in group for key in group if key != item.key)
    if excluded:
        parts.append(f"No va con {listed(map(flag_of, excluded))}.")
    if item.required:
        parts.append("Obligatorio.")
    return " ".join(parts)


def shown_flag(item):
    """Un interruptor activo por defecto se muestra con el nombre que lo apaga."""
    return "no-" + item.flag if item.kind == "toggle" and item.default is True else item.flag


AGENT_SECTION = "Uso desde agentes y scripts:"


def agent_usage(name, codes=None):
    """Cómo usar el CLI sin una persona delante: la variable que fuerza el modo y, con `--json`, su forma y sus códigos."""
    usage = [f"{agent_override_variable(name)}=1 evita las preguntas y deja la salida en texto plano. Con 0, vuelve a preguntar."]
    if codes:
        usage.append('--json escribe { "ok": true, "data" } o { "ok": false, "error": { "code", "message" } }. error.code es uno de: '
                     + ", ".join(codes) + ".")
    return usage


def cli_help(definition, command=None):
    """Página declarativa, sin encabezado, del CLI o de un subcomando."""
    scope = scope_of(definition, command)
    operands = [f"[{item.argument}]" for item in scope.params if item.positional]
    choosing = bool(definition.commands) and not command
    usage = " ".join(part for part in (definition.command, command or ("<subcomando>" if choosing else ""), *operands, "[opciones]") if part)

    def section(title):
        return Text(title, tone="strong", margin={"top": 1})

    commands = Stack(section("Subcomandos:"), HelpOptions(
        [(entry.name, entry.description) for entry in definition.commands], margin={"left": 2})) if choosing else None
    options = [(Flag(shown_flag(item), short=item.short if shown_flag(item) == item.flag else None, argument=item.argument),
                parameter_note(scope, item)) for item in scope.params]
    options += [(Flag(flag, short=short), description) for flag, short, description in builtin_options(definition)]
    examples = [section("Ejemplos:"), *(Paragraph(example, margin={"left": 2}) for example in scope.examples)] if scope.examples else []
    exits = ", ".join(f"{code} {meaning}" for code, meaning in definition.exit_codes.items())
    agents = [] if command else [section(AGENT_SECTION), *(
        Paragraph(text, margin={"left": 2}) for text in agent_usage(definition.name, error_codes(definition) if definition.json else None))]
    footer = Stack(*examples, *agents, Paragraph(f"La ayuda de cada uno: {definition.command} <subcomando> --help", margin={"top": 1}) if choosing else None,
                   Paragraph(f"Salida: {exits}.", margin={"top": 1}))
    intro = Stack(Paragraph(_sentence(scope.description), margin={"top": 1}) if command else None, commands, section("Opciones:"))
    return Help(usage, options, intro=intro, footer=footer, indent=2)


def progress_report(done, resume_command):
    """Lo que quedó hecho antes de un fallo o una cancelación y cómo seguir, o `None` si no hay nada que contar."""
    if not done and not resume_command:
        return None
    shown = ", ".join(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in done)
    return Stack(Notice(shown, mark="Ya quedó hecho:", margin={"left": 2}) if done else None,
                 Notice(resume_command, mark="Para seguir:", margin={"left": 2}) if resume_command else None)


def usage_report(definition, error, command=None):
    """Todos los problemas de una corrida, con lo que hace falta para corregirlos en un intento."""
    missing = [(item["flag"], " | ".join(item["values"]) if "values" in item else item["description"]) for item in error.missing or []]
    return Stack(
        *(Notice(f"error: {message}", mark="✗") for message in str(error).split("\n")),
        Definitions(missing, gap=2, margin={"left": 2}) if missing else None,
        Notice(error.retry_command, mark="Reintentá:", margin={"left": 2}) if error.retry_command else None,
        Paragraph("Corré " + " ".join(part for part in (definition.command, command, "--help") if part), margin={"left": 2}))
