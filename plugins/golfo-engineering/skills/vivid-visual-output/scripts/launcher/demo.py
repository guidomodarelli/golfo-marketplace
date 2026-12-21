#!/usr/bin/env python3
"""Ejemplo completo para copiar: encabezado fijo animado, selectores de efectos, paletas y fuentes en cualquier momento
(también mientras se responde una pregunta) y pasos con spinner que hacen scroll debajo. Las preguntas se dibujan con
la misma sesión de teclado, sin `input()`. Versión de Python de `demo.mjs`, con el mismo recorrido y la misma salida.

Uso: python3 demo.py [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast] [--time]
  --fast   pasos de 150 ms (para probarlo en una pseudoconsola)
Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guardan las preferencias del encabezado.
"""

import os
import signal
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from console import ArgumentError, is_terminal, option_value, parse_arguments, prepare_output  # noqa: E402
from launcher_ui import launcher_ui
from terminal_env import is_agent_session, is_continuous_integration
from live_session import LiveSession, print_page
from terminal_ui import Answer, AppTitle, Detail, Feedback, Legend, Notice, Paragraph, ResultTitle, Stack, TerminalUI, Text
from terminal_controls import Flag, Help, TextPrompt
from effects import ESCAPE, LAUNCHER_EFFECTS, RESET, can_draw_wordmark, create_theme  # noqa: E402
from keyboard import ENTER_KEYS, create_keyboard  # noqa: E402
from pinned_header import create_launcher, launcher_config_file  # noqa: E402

# ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────────
TOOL_NAME = "release-status"
TOOL_VERSION = "2.4.0"
TOOL_DESCRIPTION = "Publica los servicios del monorepo."
PROJECT_LAUNCHER_EFFECT = "brillo"
THEME = create_theme()  # reemplazar por los colores del proyecto
PRODUCTION_CONFIRMATION = "PROD!"
ENVIRONMENTS = [
    {"value": "test", "icon": "🧪", "label": "test", "description": "entorno de pruebas"},
    {"value": "release", "icon": "📦", "label": "release", "description": "candidato a publicar"},
    {"value": "prod", "icon": "🚨", "label": "prod", "description": "clientes reales"},
]
SPINNER_INTERVAL_MS = 80
ANSWER_PROPS = {"mark": "✓", "margin": {"bottom": 1}}
PLAIN = TerminalUI()
OPTIONS = {"name": {"type": "string", "default": TOOL_NAME}, "launcher-effect": {"type": "string"}, "auto": {"type": "boolean"}, "manual": {"type": "boolean"}, "fast": {"type": "boolean"},
           "time": {"type": "boolean"}, "help": {"type": "boolean", "short": "h"}}
USAGE = Help("python3 demo.py [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast] [--time]", [
    (Flag("name", argument="nombre"), f"nombre del encabezado (por defecto {TOOL_NAME})"),
    (Flag("launcher-effect", argument="efecto"), "efecto del encabezado: " + ", ".join(LAUNCHER_EFFECTS)),
    (Flag("auto"), "rota efectos y paletas"),
    (Flag("manual"), "arranca sin rotación (predeterminado)"),
    (Flag("time"), "prueba los selectores de hora y pausa"),
    (Flag("fast"), "pasos de 150 ms (para probarlo en una pseudoconsola)"),
    (Flag("help", short="h"), "muestra esta ayuda"),
], indent=2, footer=Paragraph("VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guardan las preferencias del encabezado."))
CONFIG_DIRECTORY_VARIABLE = "VIVID_LAUNCHER_CONFIG_DIR"
STEP_MS = 2000
FAST_STEP_MS = 150
EXIT_SUCCESS = 0
EXIT_CANCELLED = 1
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130
EXIT_TERMINATED = 143

stream = sys.stdout


def report(problem, *, warning=False):
    component = Notice(problem, mark="⚠") if warning else Feedback(problem)
    sys.stderr.write(PLAIN.text(component) + "\n")


def terminal_columns():
    try:
        columns = os.get_terminal_size(stream.fileno()).columns
        return columns if columns > 0 else None
    except (OSError, ValueError):
        return None


def terminal_rows():
    try:
        return os.get_terminal_size(stream.fileno()).lines
    except (OSError, ValueError):
        return None


def parse_options(argv):
    try:
        values = parse_arguments(argv, OPTIONS)
        if values.get("help"):
            print_page(USAGE, name=TOOL_NAME, version=TOOL_VERSION, description=TOOL_DESCRIPTION, theme=THEME, fixed_header=True)
            sys.exit(0)
        if values.get("manual") and values.get("auto"):
            raise ArgumentError("Elegí --auto o --manual.")
        if not can_draw_wordmark(values["name"]):
            raise ArgumentError(f"--name «{values['name']}» tiene caracteres que la fuente no dibuja.")
        return values
    except ArgumentError as parse_error:
        report(str(parse_error))
        sys.exit(EXIT_USAGE)


class Demo:
    def __init__(self, options):
        self.options = options
        self.description = "Elegí la hora de inicio y la duración de la pausa." if options.get("time") else TOOL_DESCRIPTION
        self.config_file = launcher_config_file(options["name"], override_directory=os.environ.get(CONFIG_DIRECTORY_VARIABLE))
        self.keyboard = create_keyboard(on_interrupt=self.interrupt)
        try:
            self.header = create_launcher(self.keyboard, options["name"], TOOL_VERSION, self.description, PROJECT_LAUNCHER_EFFECT,
                                    config_file=self.config_file, theme=THEME, automatic=False if options.get("manual") else options.get("auto"), stream=stream,
                                    requested=option_value(options, "launcher-effect"),
                                    on_warning=lambda message: report(message, warning=True))
        except ValueError as effect_error:
            report(str(effect_error))
            sys.exit(EXIT_USAGE)
        self.ui = launcher_ui(THEME)
        self.session = LiveSession(self.header, self.keyboard, self.ui, lambda: terminal_columns() or 80)
        self.restored = False

    def write(self, text):
        # Con el encabezado fijo, toda la salida pasa por él: el hilo de la animación no se mezcla con la del script.
        self.header.write(text)

    def restore_terminal(self):
        if self.restored:
            return
        self.restored = True
        self.keyboard.stop()
        self.header.unpin()
        self.write(f"{RESET}{ESCAPE}?25h")

    def interrupt(self):
        """Ctrl+C llega como tecla (modo crudo): deja la terminal como estaba y sale con 130, desde cualquier hilo."""
        self.restore_terminal()
        self.write(self.ui.text(Notice("Interrumpido.", margin={"top": 1})) + "\n")
        stream.flush()
        os._exit(EXIT_INTERRUPTED)

    # ── Preguntas con la misma sesión de teclado ────────────────────────────────────────────────────────────
    def confirm_production(self):
        question = "🚨 Producción · Confirmación obligatoria"
        value = ""
        error = ""

        def render():
            legend = Legend([("Enter", "confirmar"), ("Esc", "vaciar")], layout="row", gap=3)
            return TextPrompt(question, value, legend, masked=True, problem=error, indent=2)

        def on_key(key, finish):
            nonlocal value, error
            error = ""
            if key in ENTER_KEYS:
                if value == PRODUCTION_CONFIRMATION:
                    return finish(True, Answer(question, "••••••", **ANSWER_PROPS))
                value = ""
                error = "La confirmación no coincide."
            elif key == "\x1b":
                value = ""
            elif key in ("\x7f", "\b"):
                value = value[:-1]
            elif len(key) == 1:
                value += key

        return self.session.ask(render, on_key)

    def main(self):
        agent = is_agent_session(TOOL_NAME)
        if (agent or is_continuous_integration(os.environ) or not is_terminal(stream)
                or not is_terminal(sys.stdin) or os.environ.get("NO_COLOR")
                or os.environ.get("TERM") == "dumb" or os.environ.get("FORCE_COLOR", "").lower() in ("0", "false")):
            fallback = Stack(None if agent else AppTitle(self.options["name"], TOOL_VERSION), Text(self.description),
                             Notice("El encabezado queda en texto plano. Los atajos requieren una terminal interactiva con color."))
            sys.stderr.write(PLAIN.text(fallback) + "\n")
            return EXIT_SUCCESS
        if not self.header.pin():
            self.session.print(Notice(f"(ventana de {terminal_rows()} filas: el encabezado no se fija)",
                                      margin={"top": 1, "bottom": 1}))
        self.keyboard.start()
        if self.options.get("time"):
            self.session.time("Hora de inicio", initial={"hours": 2, "minutes": 15}, answer_props=ANSWER_PROPS)
            self.session.time("Duración de la pausa", initial={"minutes": 15, "seconds": 30}, answer_props=ANSWER_PROPS)
            self.restore_terminal()
            return EXIT_SUCCESS
        step_ms = FAST_STEP_MS if self.options.get("fast") else STEP_MS
        environment = self.session.select("¿En qué entorno publico?", ENVIRONMENTS, answer_props=ANSWER_PROPS)
        if environment == "prod":
            self.confirm_production()
        self.session.step(1, 3, "Compilar paquetes", step_ms, interval_ms=SPINNER_INTERVAL_MS)
        self.session.step(2, 3, "Correr tests", step_ms, interval_ms=SPINNER_INTERVAL_MS)
        if not self.session.confirm(f"¿Publico en {environment}?", answer_props=ANSWER_PROPS):
            self.restore_terminal()
            self.write(self.ui.text(Notice("Cancelado antes de publicar.", mark="↷")) + "\n")
            return EXIT_CANCELLED
        self.session.step(3, 3, f"Publicar en {environment}", step_ms, interval_ms=SPINNER_INTERVAL_MS)
        self.restore_terminal()
        result = ResultTitle("Listo")
        summary = Detail(result, Notice(f"encabezado «{self.header.effect_name}»"),
                         Notice(f"efectos: {', '.join(LAUNCHER_EFFECTS)}"), margin={"top": 1})
        self.write(self.ui.text(summary) + "\n")
        return EXIT_SUCCESS


def main(argv):
    prepare_output()
    demo = Demo(parse_options(argv))

    # Un SIGTERM o un SIGINT de verdad (del proceso padre o de `kill`; el Ctrl+C del teclado llega como tecla) no pasan
    # por el teclado: sin esto, la shell quedaría en modo crudo, con la región de scroll fija y el cursor oculto.
    def terminate(exit_code):
        def handle(signal_number, frame):
            demo.restore_terminal()
            stream.flush()
            os._exit(exit_code)

        return handle

    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, terminate(EXIT_TERMINATED))
    signal.signal(signal.SIGINT, terminate(EXIT_INTERRUPTED))
    try:
        return demo.main()
    except Exception:  # noqa: BLE001 — cualquier falla deja la terminal como estaba antes de salir
        demo.restore_terminal()
        report(f"demo.py falló: {traceback.format_exc()}")
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
