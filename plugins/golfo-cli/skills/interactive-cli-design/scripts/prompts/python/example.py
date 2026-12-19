#!/usr/bin/env python3
"""Ejemplo completo, igual a `node/example.mjs`: un CLI de publicación que pregunta lo que falta con
`cli_prompts` y que, sin terminal, con `--no-input` o bajo un agente, sale con 2 nombrando los flags que faltan.

Uso: python example.py [--environment ENTORNO] [--services a,b] [--tag ETIQUETA] [--message TEXTO]
                       [--token-file RUTA] [--confirm SERVICIO] [-y] [--no-input]

F2 cambia el color de acento en cualquier momento: durante un paso y dentro de cada pregunta.
`PROMPTS_DEMO_STEP_MS` fija cuánto dura cada paso simulado (los tests lo bajan).
"""

import argparse
import copy
import os
import re
import sys
import shutil
import time

from cli_prompts.terminal_controls import EquivalentCommand, Flag, Help
from cli_prompts.terminal_ui import (Counter, Detail, Notice, Paragraph, Progress, Stack, Step, StepDetails,
                                     TerminalUI, Text, prompt_ui)
from cli_prompts import DEFAULT_THEME, Choice, Other, Painter, PromptSession, PromptUnavailableError, Shortcut, detect_color_depth

TOOL_NAME = "prompts-demo"
VERSION = "1.0.0"
EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
STEP_SECONDS = int(os.environ.get("PROMPTS_DEMO_STEP_MS", "1200")) / 1000
REPLACE_LINE = "\r\x1b[2K"
TOTAL_STEPS = 3
SPINNER_INTERVAL_SECONDS = 0.09
TAG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$", re.IGNORECASE)
PRODUCTION_CONFIRMATION = "PROD!"
ENVIRONMENTS = [
    Choice("desarrollo", "desarrollo", "local, sin datos reales", icon="💻"),
    Choice("staging", "staging", "copia de producción", icon="🧪"),
    Choice("produccion", "producción", "clientes reales", icon="🚨"),
]
SERVICES = [Choice(value, None, description) for value, description in [
    ("api", "API pública"), ("web", "sitio y panel"), ("worker", "colas y jobs"), ("billing", "facturación"),
    ("geolocation", "ubicación de choferes"), ("notifications", "push, mail y SMS"), ("search", "índices de búsqueda"),
    ("reports", "reportes nocturnos"), ("auth", "login y tokens"), ("payments", "cobros con tarjeta"),
    ("media", "imágenes y videos"), ("analytics", "métricas de uso"),
]]
TAGS = [Choice("latest", None, "la de siempre"), Choice("stable", None, "para clientes"), Choice("beta", None, "solo internos")]
ACCENTS = [
    ("turquesa", DEFAULT_THEME["colors"]["accent"]),
    ("violeta", {"rgb": (178, 132, 255), "ansi256": 141, "ansi16": 35}),
    ("naranja", {"rgb": (255, 160, 90), "ansi256": 215, "ansi16": 33}),
]


# ── Validación única: la usan los flags y los prompts ─────────────────────────────────────────────────────────
def validate_environment(value):
    valid = [choice.value for choice in ENVIRONMENTS]
    return None if value in valid else f"Entorno desconocido «{value}». Válidos: {', '.join(valid)}."


def validate_service(value):
    valid = [choice.value for choice in SERVICES]
    return None if value in valid else f"Servicio desconocido «{value}». Válidos: {', '.join(valid)}."


def validate_tag(value):
    return None if TAG_PATTERN.match(value) else "La etiqueta lleva letras, dígitos, punto, guion o guion bajo."


def validate_message(value):
    return None if value.strip() else "Escribí al menos una palabra."


def validate_token(value):
    return None if len(value) >= 4 else "El token tiene al menos 4 caracteres."


def fail(message, code=EXIT_USAGE):
    report = Stack(Notice(f"error: {message}", mark="✗"), Text("Corré python example.py --help", margin={"left": 2}))
    sys.stderr.write(TerminalUI().text(report, 80) + "\n")
    sys.exit(code)


OPTIONS = [
    ("environment", "entorno", "desarrollo, staging o produccion", None),
    ("services", "a,b", "servicios a publicar, separados por coma (al menos uno)", None),
    ("tag", "etiqueta", "latest, stable, beta u otra", None),
    ("message", "texto", "mensaje del release", None),
    ("token-file", "ruta", "archivo con el token de despliegue", None),
    ("confirm", "servicio", "en producción, el primer servicio para confirmar sin preguntar", None),
    ("yes", None, "publica sin la confirmación final", "y"),
    ("no-input", None, "nunca pregunta. Sale con código 2 si falta algo", None),
    ("help", None, "muestra esta ayuda", "h"),
    ("version", None, "muestra la versión", None),
]


class ExampleParser(argparse.ArgumentParser):
    """El mismo catálogo alimenta el parser y las filas de ayuda."""

    def format_help(self):
        ui = prompt_ui(Painter(detect_color_depth(sys.stdout, TOOL_NAME)))
        options = [(Flag(name, argument=argument, short=short), description)
                   for name, argument, description, short in OPTIONS]
        heading = Stack(Text(f"{TOOL_NAME} {VERSION}", tone="strong"),
                        Paragraph("Publica servicios (ejemplo de los prompts de interactive-cli-design)."))
        footer = Stack(Paragraph("Sin flags pregunta todo. F2 cambia el acento en cualquier momento."),
                       Paragraph("Salida: 0 bien, 1 falló o se canceló, 2 uso incorrecto o faltan datos, 130 Ctrl+C."), margin={"top": 1})
        usage = Help("python3 example.py [opciones]", options, indent=2,
                     intro=Text("Opciones:", tone="strong", margin={"top": 1}), footer=footer)
        return ui.text(Stack(heading, usage, gap=1), min(80, max(3, shutil.get_terminal_size().columns))) + "\n"


def parse_flags(argv):
    parser = ExampleParser(prog="example.py", allow_abbrev=False)
    for name, argument, description, short in OPTIONS:
        if name == "help":
            continue
        flags = (["-" + short] if short else []) + ["--" + name]
        if name == "version":
            parser.add_argument(*flags, action="version", version=VERSION)
        else:
            parser.add_argument(*flags, action="store" if argument else "store_true", help=description)
    args = parser.parse_args(argv)
    args.services = [service.strip() for service in args.services.split(",") if service.strip()] if args.services is not None else None
    problems = []
    if args.environment is not None:
        problems.append(validate_environment(args.environment))
    if args.services is not None:
        problems += [validate_service(service) for service in args.services]
        problems.append(None if args.services else "--services necesita al menos uno.")
    if args.tag is not None:
        problems.append(validate_tag(args.tag))
    if args.message is not None:
        problems.append(validate_message(args.message))
    first_problem = next((problem for problem in problems if problem), None)
    if first_problem:
        fail(first_problem)
    return args


def read_token(path):
    try:
        with open(path, encoding="utf-8") as token_file:
            return token_file.read().strip()
    except OSError as read_error:
        fail(f"no pude leer --token-file {path} ({read_error.strerror}).")


def equivalent_command(environment, services, tag, message):
    """Comando para repetir la corrida sin preguntas: comillas simples en POSIX, dobles en Windows; sin secreto."""
    def quote(value):
        if sys.platform == "win32":
            return '"' + value.replace('"', '\\"') + '"'
        return "'" + value.replace("'", "'\\''") + "'"
    parts = ["python example.py", f"--environment {environment}", f"--services {','.join(services)}",
             f"--tag {quote(tag)}", f"--message {quote(message)}", "--token-file <ruta>"]
    if environment == "produccion":
        parts.append(f"--confirm {services[0]}")
    parts.append("--yes")
    return EquivalentCommand(parts, nerd_font=sys.stderr.isatty() and os.environ.get("NERD_FONT") != "0",
                             multiline=sys.platform != "win32" and sys.stderr.isatty(), indent=2, margin={"top": 1})


def run_step(session, index, title, details, *, before=0, after=0):
    started_at = time.monotonic()

    def draw(component):
        ui = prompt_ui(session.painter) if session.mode == "rich" else TerminalUI()
        return ui.text(component, max(5, session.columns - 1))

    def elapsed():
        return f"{time.monotonic() - started_at:.1f}s"

    if session.mode != "rich":
        session.write(draw(Progress(title, counter=Counter(index, TOTAL_STEPS, brackets=True))) + "\n")
        time.sleep(STEP_SECONDS)
        session.write(draw(Detail(Notice("hecho", mark="+"), Text(elapsed()), margin={"left": 2})) + "\n")
        return
    frame = 0
    while time.monotonic() - started_at < STEP_SECONDS:
        spinning = Step(index, TOTAL_STEPS, title, frame=frame, elapsed=elapsed(), clip=True,
                        margin={"top": before if not frame else 0})
        session.write(REPLACE_LINE + draw(spinning))
        frame += 1
        time.sleep(SPINNER_INTERVAL_SECONDS)
    result = Stack(Step(index, TOTAL_STEPS, title, mark="✓", elapsed=elapsed()),
                   StepDetails(details, margin={"left": 4}), margin={"top": before if not frame else 0, "bottom": after})
    session.write(REPLACE_LINE + draw(result) + "\n")


def main(argv):
    if not sys.stderr.isatty() and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")  # por pipe, Windows usaría la página de códigos local
    flags = parse_flags(argv)
    accent = {"index": 0}

    def next_accent(session):
        accent["index"] = (accent["index"] + 1) % len(ACCENTS)
        theme = copy.deepcopy(DEFAULT_THEME)
        theme["colors"]["accent"] = ACCENTS[accent["index"]][1]
        session.set_theme(theme)

    session = PromptSession(tool_name=TOOL_NAME, no_input=flags.no_input,
                            shortcuts=[Shortcut(("f2",), next_accent, ("F2", "acento"))])
    missing = [flag for flag, value in [("--environment", flags.environment), ("--services", flags.services),
                                        ("--tag", flags.tag), ("--message", flags.message),
                                        ("--token-file", flags.token_file)] if not value]
    if not session.can_prompt and missing:
        fail(f"faltan {', '.join(missing)} y no puedo preguntar ({session.blocker_description}).")

    asked = []
    with session:
        try:
            run_step(session, 1, "Leer manifiestos", ["apps/web/package.json", "apps/api/package.json"], after=1)

            def ask(prompt):
                asked.append(True)
                return prompt()

            environment = flags.environment or ask(lambda: session.select(
                "¿A qué entorno publico?", ENVIRONMENTS, flag="--environment"))
            if not flags.environment and environment == "produccion":
                session.secret("🚨 Producción · Confirmación obligatoria",
                               validate=lambda value: None if value == PRODUCTION_CONFIRMATION else "La confirmación no coincide.")
            services = flags.services or ask(lambda: session.multiselect(
                "¿Qué servicios publico?", SERVICES, minimum=1, flag="--services"))
            tag = flags.tag or ask(lambda: session.select(
                "¿Con qué etiqueta?", TAGS, other=Other(validate_tag, "por ejemplo, 2.3.0-rc1"), flag="--tag"))
            message = flags.message or ask(lambda: session.text(
                "Mensaje del release", placeholder="qué cambia, en una línea", validate=validate_message, flag="--message"))
            token = read_token(flags.token_file) if flags.token_file else ask(lambda: session.secret(
                "Token de despliegue", validate=validate_token, flag="--token-file"))
            if validate_token(token):
                fail(f"el token de --token-file {flags.token_file} es demasiado corto.")
            if environment == "produccion" and flags.confirm != services[0]:
                ask(lambda: session.typed_confirmation(
                    f"Escribí «{services[0]}» para publicar en producción", services[0], flag=f"--confirm {services[0]}"))
            if not flags.yes:
                label = next(choice.shown_label for choice in ENVIRONMENTS if choice.value == environment)
                accepted = ask(lambda: session.confirm(
                    f"¿Publico {len(services)} servicios en {label} con la etiqueta {tag}?",
                    default=environment != "produccion", flag="--yes"))
                if not accepted:
                    session.close()
                    notice = Notice("Cancelado antes de publicar: no se cambió nada.", mark="↷")
                    session.write(prompt_ui(session.painter).text(notice, session.columns) + "\n")
                    return EXIT_FAILED
            run_step(session, 2, "Subir imágenes", [f"registry.local/{service}:{tag}" for service in services], before=1)
            run_step(session, 3, "Publicar servicios", [f"{service} → réplicas sanas" for service in services])
        except PromptUnavailableError as unavailable:
            session.close()
            fail(str(unavailable))
    if asked:
        repeat = equivalent_command(environment, services, tag, message)
        session.write(TerminalUI().text(repeat, max(5, session.columns)) + "\n")
    sys.stdout.write(f"environment={environment} services={','.join(services)} tag={tag} accent={ACCENTS[accent['index']][0]}\n")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
