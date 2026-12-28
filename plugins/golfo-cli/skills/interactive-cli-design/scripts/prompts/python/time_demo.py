#!/usr/bin/env python3
"""Demo ejecutable del selector de tiempo. Ejecutar con python3 time_demo.py."""

import argparse
import json
import shlex
import sys

from cli_prompts import PromptSession, is_agent_session, parse_time, show_help, time_input, time_pattern
from cli_prompts.terminal_controls import EquivalentCommand, Flag, Help
from cli_prompts.terminal_page import print_page
from cli_prompts.terminal_ui import Detail, Feedback, Paragraph, TerminalUI, Text

TOOL = dict(tool_name="tiempo", version="1.0.0", description="Elegí la hora de inicio y la duración de la pausa.")
QUESTIONS = [
    ("start", "Hora de inicio", {"hours": 2, "minutes": 15}),
    ("pause", "Duración de la pausa", {"minutes": 15, "seconds": 30}),
]
COMMAND = ('python "' + sys.argv[0] + '"' if sys.platform == "win32" else "python3 " + shlex.quote(sys.argv[0]))
EXIT_USAGE = 2
UI = TerminalUI()


class TimeParser(argparse.ArgumentParser):
    """La validación de flags y la de la pregunta plana usan el mismo formato."""

    def error(self, message):
        if "--json" in sys.argv[1:]:
            print(json.dumps({"error": {"code": "usage", "message": message}}))
        else:
            print(UI.text(Feedback(message)), file=sys.stderr)
        self.exit(EXIT_USAGE)

    def print_help(self, file=None, *, fixed_header=False):
        options = [(Flag(name, argument=time_pattern(initial)), f"{message} (inicial {time_input(initial)}).")
                   for name, message, initial in QUESTIONS]
        options.extend([
            (Flag("no-input"), "Exige ambos valores sin preguntar."),
            (Flag("json"), "Devuelve JSON sin interacción."),
            (Flag("version"), "Muestra la versión."),
            (Flag("fixed-header"), "Fija el encabezado y habilita sus selectores."),
            (Flag("help", short="h"), "Muestra esta ayuda."),
        ])
        intro = Paragraph(COMMAND + " --start 2:15 --pause 15:30", tone="accent", margin={"bottom": 1})
        footer = Paragraph("Sin flags pregunta ambos valores. Horas de 0 a 23, minutos y segundos de 0 a 59. "
                           "Salida 0 al confirmar, 2 por uso incorrecto y 130 al cancelar.", margin={"top": 1})
        show_help(Help(COMMAND + " [opciones]", options, indent=2, intro=intro, footer=footer),
                  output_stream=file, fixed_header=fixed_header, **TOOL)


def main():
    parser = TimeParser(allow_abbrev=False, add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("--fixed-header", action="store_true")
    for name, _, _ in QUESTIONS:
        parser.add_argument("--" + name)
    parser.add_argument("--no-input", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--version", action="version", version=TOOL["version"])
    flags = parser.parse_args()
    if flags.help:
        return parser.print_help(fixed_header=flags.fixed_header)
    values = {}
    missing = []
    for name, message, initial in QUESTIONS:
        typed = getattr(flags, name)
        if typed is None:
            missing.append((name, message, initial))
            continue
        try:
            values[name] = parse_time(typed, initial)
        except ValueError as error:
            parser.error(f"--{name} · {error}")

    if missing:
        with PromptSession(**TOOL, fixed_header=flags.fixed_header, no_input=flags.no_input or flags.json) as session:
            if not session.can_prompt:
                parser.error("Pasá " + " y ".join("--" + name for name, _, _ in missing) + " o usá --help.")

            def ask(previous):
                if len(previous) < len(missing):
                    name, message, initial = missing[len(previous)]
                    return session.time(message, initial=initial, flag="--" + name)

            answers = session.capture(ask)
            values.update({name: answer for (name, _, _), answer in zip(missing, answers)})
            parts = [f"--{name} {time_input(values[name])}" for name, _, _ in QUESTIONS]
            session.print(EquivalentCommand([COMMAND, *parts], indent=2, margin={"top": 1}))

    result = Detail(Text("Inicio " + time_input(values["start"])), Text("Pausa " + time_input(values["pause"])))
    if not missing and not flags.json and sys.stdout.isatty() and not is_agent_session(TOOL["tool_name"]):
        return print_page(result, name=TOOL["tool_name"], version=TOOL["version"], description=TOOL["description"])
    print(json.dumps(values, separators=(",", ":")) if flags.json else UI.text(result))


if __name__ == "__main__":
    main()
