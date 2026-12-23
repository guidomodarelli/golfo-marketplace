"""Corre un CLI definido con `define_cli`: ayuda, versión, errores de uso, preguntas de lo que falta, secretos,
comando equivalente, `--json` y códigos de salida. Todo cambio va también en `node/run-cli.mjs`."""

import copy
import json as json_format
import os
import sys
from types import SimpleNamespace

from .command_line import (UsageError, command_parts, cross_problems, equivalent_commands, missing_error, missing_parameters,
                           parse_command_line, usage_document, with_defaults)
from .definition import describe_cli, scope_of, value_problem
from .definition_help import cli_help, progress_report, usage_report
from .interactive_help import can_open_help, open_help
from .parameter_prompts import ask_parameter
from .prompts import PromptSession, PromptUnavailableError, show_help
from .safe_message import sensitive_values, unexpected_message
from .terminal_controls import EquivalentCommand
from .terminal_env import is_agent_session
from .terminal_ui import Notice, Stack, TerminalUI, Text, prompt_ui

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
MAXIMUM_REPORT_COLUMNS = 80


class CliError(Exception):
    """Un fallo esperado del CLI. `code` va en `errors` de la definición y `exit_code`, en `exit_codes`."""

    def __init__(self, code, message, *, exit_code=EXIT_FAILED, done=(), resume_command=None, **details):
        super().__init__(message)
        self.code, self.exit_code, self.done = code, exit_code, list(done)
        self.resume_command, self.details = resume_command, details


class _Cancelled(Exception):
    pass


def _read_secret(item, path, values, remember):
    flag = "--" + item.flag
    try:
        with open(path, encoding="utf-8") as secret_file:
            value = secret_file.read().strip()
    except (OSError, UnicodeError) as error:
        reason = getattr(error, "strerror", None) or "revisá la ruta y los permisos"
        raise UsageError([{"code": "invalid_value", "message": f"no pude leer {flag} ({reason}).", "flag": flag}]) from error
    remember(item, value)
    problem = value_problem(item, value, values)
    if problem:
        raise UsageError([{"code": "invalid_value", "message": f"{flag}: {problem}", "flag": flag}])
    return value


def _resolve_values(session, scope, parsed, secrets):
    """Completa lo que falta en el orden de la definición. Cada valor sensible se suma a `secrets` antes de pasar por código
    del CLI: si una validación falla, el error ya sabe qué tapar."""
    def remember(item, value):
        secrets.extend(sensitive_values([item], {item.key: value}))

    def watched(item):
        def validate(value, others):
            remember(item, value)
            return item.validate(value, others)
        if not item.validate:
            return item
        copied = copy.copy(item)
        copied.validate = validate
        return copied

    scope = copy.copy(scope)
    scope.params = [watched(item) for item in scope.params]
    values = with_defaults(scope, parsed.values)
    for item in scope.params:
        if item.kind != "secret":
            remember(item, values.get(item.key))
    shown = dict(values)
    for item in scope.params:
        if item.kind == "secret" and values.get(item.key) is not None:
            values[item.key] = _read_secret(item, values[item.key], values, remember)
    answered = []
    while True:
        item = next(iter(missing_parameters(scope, values)), None)
        if item is None:
            break
        answer = ask_parameter(session, item, values, destructive=scope.effects == "destroy")
        if item.confirms and answer is not True:
            raise _Cancelled
        remember(item, answer)
        problem = value_problem(item, answer, values)
        if problem:
            # Un control propio puede devolver siempre lo mismo: repetirlo no terminaría.
            if item.ask:
                raise UsageError([{"code": "invalid_value", "message": f"--{item.flag}: {problem}", "flag": "--" + item.flag}])
            session.print(Notice(problem, mark="✖"))
            continue
        answered.append(item.key)
        values = with_defaults(scope, {**values, item.key: answer})
        problems = cross_problems(scope, values, [*parsed.given, *answered], parsed.given)
        if problems:
            raise UsageError(problems)
    shown.update({item.key: values.get(item.key) for item in scope.params if item.kind != "secret"})
    return values, shown, bool(answered)


def _write_document(document, **options):
    separators = None if options else (",", ":")
    sys.stdout.write(json_format.dumps(document, ensure_ascii=False, separators=separators, **options) + "\n")


def _failure(code, message, done=(), resume_command=None, **details):
    return {"ok": False, "error": {"code": code, "message": message, **details}, "done": list(done), "resume_command": resume_command}


def run_cli(definition, run, *, prepare=None, argv=None, session=None):
    """Devuelve el código de salida, para pasarlo a `sys.exit`.

    `run(context)` hace el trabajo con `context.session`, `context.values` y `context.command`. Devuelve un dict con `text`
    para stdout, y `data` y `warnings` para `--json`. Lo que anota en `context.progress` (`done` y `resume_command`) se informa
    si la corrida se cancela o falla. `prepare(session)` hace lecturas previas a las preguntas, sin efectos.
    `session` son opciones de `PromptSession`, como `shortcuts` u `on_interrupt`."""
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty() and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # por pipe, Windows usaría la página de códigos local
    parsed = parse_command_line(definition, sys.argv[1:] if argv is None else argv)
    command, as_json, options = parsed.command, parsed.json, dict(session or {})
    tool = {"tool_name": definition.name, "version": definition.version, "description": definition.description,
            **{name: options[name] for name in ("short_name", "effect", "font", "palette") if name in options}}

    def report(component):
        sys.stderr.write(TerminalUI().text(component, MAXIMUM_REPORT_COLUMNS) + "\n")

    def fail_usage(error):
        if as_json:
            _write_document(usage_document(error))
        else:
            report(usage_report(definition, error, command))
        return EXIT_USAGE

    if parsed.help:
        if as_json:
            _write_document(describe_cli(definition), indent=2)
        elif can_open_help(definition, no_input=parsed.no_input):
            open_help(definition, command=command, tool=tool)
        else:
            show_help(cli_help(definition, command), **tool)
        return EXIT_OK
    if parsed.version:
        sys.stdout.write(TerminalUI().text(Text(definition.version)) + "\n")
        return EXIT_OK
    if parsed.problems:
        return fail_usage(UsageError(parsed.problems))
    if definition.commands and not command:
        names = [entry.name for entry in definition.commands]
        return fail_usage(UsageError([{"code": "missing_command", "message": f"Falta el subcomando. Usá {', '.join(names)}.", "values": names}]))

    scope = scope_of(definition, command)
    # El encabezado se fija si va a preguntar. Con todo resuelto por flags alcanza con un renglón.
    fixed_header = bool(missing_parameters(scope, with_defaults(scope, parsed.values)))
    progress = SimpleNamespace(done=[], resume_command=None)
    secrets = []
    cancellation = SimpleNamespace(happened=False, notice=None)

    def on_interrupt():
        custom = options["on_interrupt"]() if options.get("on_interrupt") else None
        cancellation.happened = True
        cancellation.notice = custom or ("Cancelado: lo que ya se hizo queda hecho." if progress.done else None)
        return cancellation.notice

    def report_progress():
        pending = progress_report(progress.done, progress.resume_command)
        if pending:
            report(pending)

    prompt_session = PromptSession(no_input=parsed.no_input, **{"fixed_header": fixed_header, **tool, **options, "on_interrupt": on_interrupt})
    if not prompt_session.can_prompt:
        missing = missing_error(definition, with_defaults(scope, parsed.values), command,
                                f"No puedo preguntar: {prompt_session.blocker_description}.")
        if missing:
            return fail_usage(missing)
    try:
        with prompt_session:
            if prepare:
                prepare(prompt_session)
            values, shown, asked = _resolve_values(prompt_session, scope, parsed, secrets)
            result = run(SimpleNamespace(session=prompt_session, values=values, command=command, progress=progress)) or {}
    except SystemExit:
        # La sesión ya restauró la terminal y avisó: falta el documento.
        if cancellation.happened and as_json:
            _write_document(_failure("cancelled", cancellation.notice or "Cancelado: no se cambió nada.", progress.done, progress.resume_command))
        elif cancellation.happened:
            report_progress()
        raise
    except UsageError as error:
        return fail_usage(error)
    except PromptUnavailableError as error:
        return fail_usage(UsageError([{"code": "missing_flags", "message": str(error)}]))
    except _Cancelled:
        if as_json:
            _write_document(_failure("cancelled", "Cancelado: no se cambió nada."))
        else:
            notice = Notice("Cancelado: no se cambió nada.", mark="↷")
            sys.stderr.write(prompt_ui(prompt_session.painter).text(notice, prompt_session.columns) + "\n")
        return EXIT_FAILED
    except CliError as error:
        done, resume_command = error.done or progress.done, error.resume_command or progress.resume_command
        if as_json:
            _write_document(_failure(error.code, str(error), done, resume_command, **error.details))
        else:
            report(Stack(Notice(f"error: {error}", mark="✗"), progress_report(done, resume_command)))
        return error.exit_code
    except Exception as error:
        if as_json:
            _write_document(_failure("unexpected", unexpected_message(error, secrets), progress.done, progress.resume_command))
        else:
            report_progress()
        raise
    parts = command_parts(definition, shown, command=command)
    if as_json:
        _write_document({"ok": True, "data": result.get("data"), "warnings": result.get("warnings", []), "equivalent_command": " ".join(parts)})
        return EXIT_OK
    if asked and not is_agent_session(definition.name):
        is_terminal = sys.stderr.isatty()
        for title, shown_parts in equivalent_commands(parts):
            repeat = EquivalentCommand(shown_parts, title=title, nerd_font=is_terminal and os.environ.get("NERD_FONT") != "0",
                                       multiline=is_terminal and sys.platform != "win32", indent=2, margin={"top": 1})
            sys.stderr.write(TerminalUI().text(repeat, max(5, prompt_session.columns)) + "\n")
    if result.get("text"):
        sys.stdout.write(result["text"] + "\n")
    return EXIT_OK
