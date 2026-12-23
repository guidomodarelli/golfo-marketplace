"""Ejercita la definición y la línea de comandos con los mismos casos que definition-parity.test.mjs."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import cli_prompts
from cli_prompts import command_line, definition as kit, definition_help, terminal_ui

VALIDATORS = {"firstService": lambda value, values: None if value in (values.get("services") or [])[:1] else "Escribí el primer servicio.",
              "atLeastMinimum": lambda value, values: "Es menor que el mínimo." if value < values["minimum"] else None}
RENAMED = {"exitCodes": "exit_codes"}


def build_parameters(params):
    result = {}
    for key, (kind, *arguments) in params.items():
        props = dict(arguments.pop())
        if "validate" in props:
            props["validate"] = VALIDATORS[props["validate"]]
        result[key] = getattr(cli_prompts, kind)(*arguments, **props)
    return result


def build(source):
    source = {RENAMED.get(key, key): value for key, value in source.items()}
    commands = {name: {**entry, "params": build_parameters(entry.get("params", {}))} for name, entry in source.pop("commands", {}).items()}
    return kit.define_cli(**{**source, "params": build_parameters(source["params"]), "commands": commands})


def run(request, definitions):
    if "distance" in request:
        return [command_line.edit_distance(*request["distance"][:2]), command_line.suggest(request["distance"][0], request["distance"][1:])]
    if "help" in request:
        definition = definitions[request["cli"]]
        return terminal_ui.TerminalUI().text(definition_help.cli_help(definition, request["help"]), request["columns"])
    if "quote" in request:
        result = []
        for shell in command_line.SHELLS:
            argument = command_line.quote_argument(request["quote"], shell)
            result += [argument, *command_line.equivalent_commands(["tool", "--name", argument], shell)]
        return result
    if "wait" in request:
        return kit.wait_note(definitions[request["cli"]], *request["wait"])
    definition = definitions[request["cli"]]
    if "argv" not in request:
        return kit.describe_cli(definition)
    parsed = command_line.parse_command_line(definition, request["argv"])
    scope = kit.scope_of(definition, parsed.command)
    values = command_line.with_defaults(scope, parsed.values)
    missing = command_line.missing_error(definition, values, parsed.command, "Sin terminal.")
    report = missing or (command_line.UsageError(parsed.problems) if parsed.problems else None)
    return {
        "report": terminal_ui.TerminalUI().text(definition_help.usage_report(definition, report, parsed.command), 80) if report else None,
        "command": parsed.command, "values": parsed.values, "given": parsed.given, "help": parsed.help, "version": parsed.version,
        "noInput": parsed.no_input, "json": parsed.json, "problems": parsed.problems, "complete": values,
        "missing": command_line.usage_document(missing) if missing else None,
        "usage": command_line.usage_document(command_line.UsageError(parsed.problems)) if parsed.problems else None,
        "parts": [command_line.command_parts(definition, values, command=parsed.command, shell=shell) for shell in command_line.SHELLS],
    }


def main():
    payload = json.load(sys.stdin)
    definitions, results = {}, []
    for name, source in payload["definitions"].items():
        try:
            definitions[name] = build(source)
        except kit.DefinitionError as error:
            results.append({"problems": error.problems, "message": str(error)})
    results += [run(request, definitions) for request in payload["cases"]]
    lines = [json.dumps(result, ensure_ascii=False, separators=(",", ":")) for result in results]
    sys.stdout.buffer.write("\n".join(lines).encode("utf-8", "surrogatepass"))


if __name__ == "__main__":
    main()
