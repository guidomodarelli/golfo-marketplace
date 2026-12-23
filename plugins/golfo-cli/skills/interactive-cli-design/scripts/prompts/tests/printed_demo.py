"""Lo que un CLI imprime y lo que espera: ayuda, informe, lote y tareas. `PRINTED_DEMO_FAULT` rompe una sola regla.

El primer argumento elige qué corre. Con `--version` y `--help` responde como cualquier CLI."""
import json
import os
import shutil
import sys
import textwrap
import time

FAULT = os.environ.get("PRINTED_DEMO_FAULT", "")
ACCENT, YELLOW, GREEN, RED, MUTED, BOLD, RESET = ("\x1b[38;2;94;196;182m", "\x1b[38;2;230;190;90m", "\x1b[38;2;110;200;120m",
                                                  "\x1b[38;2;230;100;100m", "\x1b[2m", "\x1b[1m", "\x1b[0m")
FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
FRAME_SECONDS = 0.5 if FAULT == "lento" else 0.1
SPINNER_SECONDS, STILL_SECONDS, HEARTBEAT_SECONDS = 2.8, 2.4, 0.8
EXIT_FAILED = 1
MAXIMUM_COLUMNS = 80
PRESENTATION = "envios 1.0.0 · Informa los envíos del día"
OPTIONS = [("--zone <valor>", "Zona que se informa. Sin ella, todas las que tienen envíos pendientes en el día."),
           ("--json", "Un documento JSON en stdout."), ("--quiet", "Solo los datos.")]
kind, *arguments = sys.argv[1:]
is_agent, is_person = bool(os.environ.get("AI_AGENT")), sys.stdout.isatty()


def paint(style, text):
    return f"{style}{text}{RESET}" if is_person and not is_agent else text


def show_help():
    columns = min(shutil.get_terminal_size().columns, 1000 if FAULT == "ayuda-ancha" else MAXIMUM_COLUMNS)
    print(paint(BOLD, "Opciones") + paint(BOLD, ":"))
    for flag, description in OPTIONS:
        shown = description * (2 if FAULT == "ayuda-ancha" else 1)
        width = columns - 21
        if columns <= 40:
            lines = textwrap.wrap(shown, columns - 5) if FAULT != "ayuda-recorta" else [shown[:columns - 5]]
            print("  " + paint(YELLOW, flag) + "\n" + "\n".join("    " + line for line in lines))
            continue
        first, *rest = textwrap.wrap(shown, width)
        style = {"ayuda-papeles": "", "ayuda-tenida": ACCENT}.get(FAULT)
        name = flag if style == "" else paint(YELLOW, flag)
        lines = [first, *rest] if FAULT != "ayuda-tenida" else [paint(ACCENT, line) for line in (first, *rest)]
        print("  " + name + " " * (18 - len(flag)) + ("\n" + " " * 20).join(lines))


def report():
    if FAULT != "sin-presentacion" and is_person and (not is_agent or FAULT == "presenta-al-agente") and not {"--json", "--quiet"} & set(arguments):
        print(("\x1b[?1049h" if FAULT == "pantalla" else "") + PRESENTATION + "\n")
    if FAULT == "pantalla":
        sys.stdout.write("\x1b[?1049l")
    print("── Entregas " + "─" * (70 if FAULT == "seccion" else 30))
    common = "Las entregas de hoy salieron todas de un mismo depósito"
    print(paint(ACCENT, common) if FAULT == "comun-tenido" else common)
    print("  " + paint(GREEN, "✔") + (" norte entregado" if FAULT != "sin-palabra" else " 3"))
    print("  " + paint(GREEN if FAULT == "mismo-color" else RED, "✖") + " sur rechazado")
    return EXIT_FAILED if "--strict" in arguments else 0


def batch():
    failed = ["── Errores · 1 ──", "  • envío 7: la dirección no existe"]
    skipped = ["── Omitidos · 2 ──", "  Ya estaban entregados.", "  • envío 3", "  • envío 4"]
    if FAULT == "motivo-repetido":
        skipped = ["── Omitidos · 2 ──", "  • envío 3 — ya estaba entregado", "  • envío 4 — ya estaba entregado"]
    if FAULT == "cuenta":
        skipped[0] = "── Omitidos · 5 ──"
    blocks = [skipped, failed] if FAULT == "errores-al-final" else [failed, skipped]
    if FAULT == "seccion-vacia":
        blocks.append(["── Pendientes · 0 ──"])
    print("\n".join("\n".join(block) for block in blocks) if FAULT != "sin-secciones" else "Listo: 1 error y 2 omitidos.")


def wait():
    """Un paso que tarda. Sin terminal, un latido cada tanto dice que sigue vivo."""
    started = time.monotonic()
    is_still = os.environ.get("REDUCED_MOTION") == "1" and FAULT != "no-se-detiene"
    if not sys.stderr.isatty() and FAULT != "spinner-en-pipe":
        while time.monotonic() - started < STILL_SECONDS:
            if FAULT != "callado":
                print("Consultando envíos…", file=sys.stderr, flush=True)
            time.sleep(HEARTBEAT_SECONDS)
        return
    if is_still:
        print("Consultando envíos…", file=sys.stderr, flush=True)
        time.sleep(SPINNER_SECONDS)
        return
    index = 0
    while time.monotonic() - started < SPINNER_SECONDS:
        elapsed = "" if FAULT == "sin-tiempo" else f" {time.monotonic() - started:.1f}s"
        sys.stderr.write(f"\r\x1b[2K{FRAMES[index % len(FRAMES)]} Consultando envíos…{elapsed}")
        sys.stderr.flush()
        index += 1
        time.sleep(FRAME_SECONDS)
    sys.stderr.write("\n" if FAULT == "queda-cuadro" else "\r\x1b[2K✔ Consultar envíos\n")


def deadline():
    limit = float(arguments[arguments.index("--timeout") + 1])
    if FAULT == "sin-tope":
        limit = 60
    time.sleep(limit)
    if "--json" in arguments:
        document = {"ok": False, "error": {"code": "unexpected" if FAULT == "otro-codigo" else "timeout", "message": "Se acabó el tiempo."},
                    "done": ["1"], "resume_command": None if FAULT == "sin-comando" else "envios seguir 2"}
        print(json.dumps(document))
    elif FAULT != "sin-mensaje":
        print("Se acabó el tiempo. Seguí con: envios seguir 2", file=sys.stderr)
    return EXIT_FAILED


def speed():
    time.sleep(0.6 if FAULT == "pausa" else 0)


if "--version" in sys.argv:
    print(PRESENTATION if FAULT == "version-larga" else "1.0.0")
elif "--help" in sys.argv:
    show_help()
else:
    sys.exit({"informe": report, "lote": batch, "espera": wait, "tope": deadline, "rapido": speed}[kind]())
