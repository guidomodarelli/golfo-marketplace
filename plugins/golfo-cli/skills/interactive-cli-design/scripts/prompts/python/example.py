#!/usr/bin/env python3
"""Ejemplo completo, igual a `node/example.mjs`: un CLI de publicación con una sola definición. De ella salen los
flags, la ayuda, las preguntas, el comando equivalente y el JSON. Sin terminal, con `--no-input` o bajo un agente, sale
con 2 y nombra lo que falta.

F2 cambia el color de acento en cualquier momento: durante un paso y dentro de cada pregunta.
`PROMPTS_DEMO_STEP_MS` fija cuánto dura cada paso simulado (los tests lo bajan).
"""

import copy
import os
import sys
import time

from cli_prompts import DEFAULT_THEME, Choice, Shortcut, choice, define_cli, many, run_cli, secret, text, toggle
from cli_prompts.terminal_ui import Counter, Detail, Notice, Progress, Stack, Step, StepDetails, TerminalUI, Text, prompt_ui

STEP_SECONDS = int(os.environ.get("PROMPTS_DEMO_STEP_MS", "1200")) / 1000
TOTAL_STEPS = 3
SPINNER_INTERVAL_SECONDS = 0.09
MINIMUM_TOKEN_LENGTH = 4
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


def ask_environment(session, _values):
    """En producción el entorno elegido a mano se confirma antes de seguir."""
    environment = session.select("¿A qué entorno publico?", ENVIRONMENTS, flag="--environment")
    if environment == "produccion":
        session.print(Text("🚨 PRODUCCIÓN · los cambios llegan a clientes reales", tone=session.painter.danger, margin={"top": 1, "bottom": 1}))
        # cli-lint: permitir LINT006 sin terminal, producción se confirma con --confirm
        session.secret("🚨 Producción · Confirmación obligatoria",
                       validate=lambda value: None if value == PRODUCTION_CONFIRMATION else "La confirmación no coincide.")
    return environment


def ask_service_name(session, values):
    expected = values["services"][0]
    session.typed_confirmation("Nombre del primer servicio", expected, flag=f"--confirm {expected}")
    return expected


def ask_to_publish(session, values):
    environment, services = values["environment"], values["services"]
    label = next(candidate.shown_label for candidate in ENVIRONMENTS if candidate.value == environment)
    return session.confirm(f"¿Publico {len(services)} servicios en {label} con la etiqueta {values['tag']}?",
                           default=environment != "produccion", flag="--yes")


def validate_token(value, _values):
    return f"Es demasiado corto: lleva al menos {MINIMUM_TOKEN_LENGTH} caracteres." if len(value) < MINIMUM_TOKEN_LENGTH else None


def validate_service_name(value, values):
    services = values.get("services")
    return f"Escribí el primer servicio, {services[0]}." if services and value != services[0] else None


CLI = define_cli(
    name="prompts-demo", version="1.2.0", description="Publica servicios en el entorno elegido.", command="python example.py",
    effects="write", json=True,
    examples=['python example.py --environment staging --services api,web --tag beta --message "Corrige el login" --token-file token.txt --yes'],
    params={
        "environment": choice(ENVIRONMENTS, icon="🌎", argument="entorno", description="Entorno de destino", required=True, ask=ask_environment),
        "services": many(SERVICES, icon="📦", description="Servicios a publicar", question="¿Qué servicios publico?", minimum=1, required=True),
        "tag": choice(TAGS, icon="🏷️", argument="etiqueta", description="Etiqueta de las imágenes", question="¿Con qué etiqueta?", open=True,
                      pattern="[A-Za-z0-9][A-Za-z0-9._-]*", hint="La etiqueta lleva letras, dígitos, punto, guion o guion bajo.",
                      placeholder="por ejemplo, 2.3.0-rc1", required=True),
        # cli-lint: permitir LINT001 la publicación es simulada y no usa el mensaje
        "message": text(icon="💬", description="Mensaje del release", placeholder="qué cambia, en una línea", required=True),
        # cli-lint: permitir LINT001 la publicación es simulada y no usa la credencial
        "token": secret(icon="🔑", description="Archivo con el token de despliegue", question="Token de despliegue", required=True, validate=validate_token),
        "confirm": text(icon="🔒", argument="servicio", description="Primer servicio, para confirmar producción sin preguntar", required=True,
                        when={"environment": "produccion"}, ask=ask_service_name, validate=validate_service_name),
        "yes": toggle(icon="✅", short="y", description="Publica sin la confirmación final", confirms=True, ask=ask_to_publish),
    })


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
                        margin={"top": before})
        session.live(spinning)
        frame += 1
        time.sleep(SPINNER_INTERVAL_SECONDS)
    result = Stack(Step(index, TOTAL_STEPS, title, mark="✓", elapsed=elapsed()),
                   StepDetails(details, margin={"left": 4}), margin={"top": before, "bottom": after})
    session.live(None)
    session.print(result)


def main():
    accent = {"index": 0}

    def next_accent(session):
        accent["index"] = (accent["index"] + 1) % len(ACCENTS)
        theme = copy.deepcopy(DEFAULT_THEME)
        theme["colors"]["accent"] = ACCENTS[accent["index"]][1]
        session.set_theme(theme)

    def prepare(session):
        run_step(session, 1, "Leer manifiestos", ["apps/web/package.json", "apps/api/package.json"], after=1)

    def publish(context):
        environment, services, tag = (context.values[key] for key in ("environment", "services", "tag"))
        run_step(context.session, 2, "Subir imágenes", [f"registry.local/{service}:{tag}" for service in services], before=1)
        run_step(context.session, 3, "Publicar servicios", [f"{service} → réplicas sanas" for service in services])
        name = ACCENTS[accent["index"]][0]
        return {"text": f"environment={environment} services={','.join(services)} tag={tag} accent={name}",
                "data": {"environment": environment, "services": services, "tag": tag, "accent": name}}

    return run_cli(CLI, publish, prepare=prepare,
                   session={"short_name": "demo", "shortcuts": [Shortcut(("f2",), next_accent, ("F2", "acento"))]})


if __name__ == "__main__":
    sys.exit(main())
