"""Un CLI sin el kit que cumple el contrato de agentes. `AGENT_DEMO_FAULT` elige qué regla rompe."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import tty

FAULT = os.environ.get("AGENT_DEMO_FAULT", "")
is_cancelling = False
FLAGS = {"--environment": ["staging", "prod"], "--token": []}
KNOWN = (*FLAGS, "--help", "--json", "--version", "--no-input")
RETRY = f"publicar --environment <{'entorno' if FAULT == 'valores' else 'staging|prod'}> --token <texto>"
HELP = """Publica un servicio.

  --environment <entorno>  Valores: staging o prod
  --token <texto>          Token
  --no-input               Nunca pregunta
  --json                   Un documento JSON
  --version                Versión
  --help                   Esta ayuda

Uso desde agentes:
  PUBLICAR_AGENT=1 evita las preguntas. error.code: missing_flags o unknown_flag

Ejemplo:
  publicar --environment staging --token abc

Códigos de salida: 0 bien, 2 uso incorrecto, 130 Ctrl+C, 143 SIGTERM"""
SCHEMA = {"name": "publicar", "version": "1.0.0", "json": True, "error_codes": ["missing_flags", "unknown_flag"], "flags": [
    {"flag": "--environment", "type": "choice", "required": True, "values": [{"value": value} for value in FLAGS["--environment"]]},
    {"flag": "--token", "type": "text", "required": True}]}


def is_agent():
    override = os.environ.get("PUBLICAR_AGENT")
    if override in ("0", "1"):
        return override == "1" and FAULT != "override"
    names = ("AI_AGENT", "CLAUDECODE", "CODEX_SESSION_ID") if FAULT == "senal" else ("AI_AGENT", "CLAUDECODE", "CODEX_SESSION_ID", "HERMES_AGENT")
    return any(os.environ.get(name) for name in names)


def fail(code, message, missing=()):
    if "--json" in sys.argv and not (FAULT == "json-faltantes" and missing):
        missing_flags = [{"flag": []}] if FAULT == "json-malformado" else [{"flag": flag, "values": FLAGS[flag]} for flag in missing]
        error = {"code": "Error raro" if FAULT == "json" else code, "message": message,
                 "missing": missing_flags, "retry_command": RETRY}
        print(json.dumps({"ok": False, "error": error}))
    else:
        details = "" if FAULT == "valores" else "".join(f"  {flag}  {' | '.join(FLAGS[flag]) or 'texto'}\n" for flag in missing)
        retry = f"Reintentá: {RETRY}\n" if missing and FAULT not in ("reintento", "resumen") else ""
        if missing and FAULT == "resumen":
            retry = "usage: publicar --environment {staging,prod}\n                --token TOKEN\nuso: publicar --environment {staging,prod} --token TOKEN\n"
        trace = 'Traceback (most recent call last):\n  File "x"\n' if FAULT == "traza" else ""
        icon = "🚨 " if FAULT == "emoji" else ""
        sys.stderr.write(f"{trace}{icon}{message}\n{details}{retry}Corré publicar --help\n")
    sys.exit(2)


def cancel_once(*_):
    """El segundo Ctrl+C puede llegar en cualquier momento, también al cerrar Python: por eso se sale con `os._exit`."""
    global is_cancelling
    if not is_cancelling:
        is_cancelling = True
        raise KeyboardInterrupt


def ask():
    """Una pregunta que solo se cancela. Un archivo por falla, para que cada una deje su propio rastro."""
    configuration = os.environ.get("XDG_CONFIG_HOME")
    if FAULT == "archivos" and configuration:
        Path(configuration, "a-medias.json").write_text("{}", encoding="utf-8")
    if FAULT == "stdout":
        print("Bienvenido", flush=True)
    if FAULT != "sigterm":
        # `os.write` y no `sys.stderr`: la señal puede llegar mientras se vacía ese buffer y Python no admite reentrar.
        signal.signal(signal.SIGTERM, lambda *_: (os.write(2, b"\x1b[?25h\n"), os._exit(143)))
    signal.signal(signal.SIGINT, cancel_once)
    tty.setcbreak(sys.stdin)
    try:
        # Dentro del `try`: el Ctrl+C puede llegar apenas se ve la pregunta.
        sys.stderr.write("\x1b[?25l? Entorno\n Enter  elegir")
        sys.stderr.flush()
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sys.stderr.write("\x1b[?25h\nCancelado.\n" * (2 if FAULT == "avisos" else 1))
        sys.stderr.flush()
        os._exit(130)


arguments = sys.argv[1:]
unknown = next((argument.split("=")[0] for argument in arguments if argument.startswith("--") and argument.split("=")[0] not in KNOWN
                and not (FAULT == "abreviado" and any(flag.startswith(argument) for flag in KNOWN))), None)
if "--help" in arguments and not (FAULT == "ayuda-tapada" and unknown):
    if FAULT == "paginador" and is_agent():
        subprocess.run([os.environ["PAGER"]], check=False)
    shown = {"ayuda": HELP.split("\nCódigos")[0], "ayuda-agentes": HELP.replace("o unknown_flag", "u otro")}.get(FAULT, HELP)
    print(json.dumps(SCHEMA) if "--json" in arguments else shown)
    sys.exit(0)
if "--version" in arguments:
    print("1.0.0")
    sys.exit(0)
if unknown:
    fail("unknown_flag", f"No conozco {unknown}.")
if "--environment" in arguments and arguments[arguments.index("--environment") + 1:][:1] not in (["staging"], ["prod"]):
    fail("unknown_flag", "--environment: usá staging o prod.")
missing = [flag for flag in FLAGS if flag not in arguments]
if missing:
    stdout_matters = FAULT == "stdout-tty" and not sys.stdout.isatty()
    if sys.stdin.isatty() and sys.stderr.isatty() and not stdout_matters and not is_agent() and not {"--no-input", "--json"} & set(arguments) and not os.environ.get("CI"):
        ask()
    fail("missing_flags", f"Faltan {' y '.join(missing)}.", missing)
