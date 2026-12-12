#!/usr/bin/env python3
"""Ejemplo completo para copiar: encabezado fijo animado, F2 / Shift+F2 para cambiar el efecto en cualquier momento
(también mientras se responde una pregunta) y pasos con spinner que hacen scroll debajo. Las preguntas se dibujan con
la misma sesión de teclado, sin `input()`. Versión de Python de `demo.mjs`, con el mismo recorrido y la misma salida.

Uso: python3 demo.py [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast]
  --fast   pasos de 150 ms (para probarlo en una pseudoconsola)
Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guarda el efecto elegido con F2.
"""

import os
import signal
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from console import ArgumentError, is_terminal, option_value, parse_arguments, prepare_output  # noqa: E402
from effects import ESCAPE, LAUNCHER_EFFECTS, RESET, can_draw_wordmark, create_theme, foreground  # noqa: E402
from keyboard import ENTER_KEYS, create_keyboard  # noqa: E402
from pinned_header import create_launcher, launcher_config_file  # noqa: E402

# ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────────
TOOL_NAME = "release-status"
TOOL_VERSION = "2.3.0"
TOOL_DESCRIPTION = "Publica los servicios del monorepo."
PROJECT_LAUNCHER_EFFECT = "brillo"
THEME = create_theme()  # reemplazar por los colores del proyecto
PRODUCTION_CONFIRMATION = "PROD!"
ENVIRONMENTS = [
    {"value": "test", "label": "🧪 test", "detail": "entorno de pruebas"},
    {"value": "release", "label": "📦 release", "detail": "candidato a publicar"},
    {"value": "prod", "label": "🚨 prod", "detail": "clientes reales"},
]
ARROW_UP = "\x1b[A"
ARROW_DOWN = "\x1b[B"
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
SPINNER_INTERVAL_MS = 80
COLORS = {"success": (120, 210, 140), "chip": (44, 62, 70)}
OPTIONS = {"name": {"type": "string", "default": TOOL_NAME}, "launcher-effect": {"type": "string"}, "auto": {"type": "boolean"}, "manual": {"type": "boolean"}, "fast": {"type": "boolean"},
           "help": {"type": "boolean", "short": "h"}}
USAGE = (
    "Uso: python3 demo.py [--name <nombre>] [--launcher-effect <efecto>] [--auto | --manual] [--fast]\n"
    f"  --name <nombre>             nombre del wordmark (default: {TOOL_NAME})\n"
    f"  --launcher-effect <efecto>  efecto del encabezado: {', '.join(LAUNCHER_EFFECTS)}\n"
    "  --auto                      rota efectos y paletas (F3 modo, F2 efecto, F4 paleta, F5 pausa)\n"
    "  --manual                    arranca sin rotación (predeterminado)\n"
    "  --fast                      pasos de 150 ms (para probarlo en una pseudoconsola)\n"
    "  -h, --help                  muestra esta ayuda\n"
    "Variable: VIVID_LAUNCHER_CONFIG_DIR reemplaza la carpeta donde se guarda el efecto elegido con F2.\n"
)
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


def paint(rgb, text, bold=False):
    return f"{ESCAPE + '1m' if bold else ''}{foreground(rgb)}{text}{RESET}"


def muted(text):
    return paint(THEME["muted"], text)


def accent(text):
    return paint(THEME["accent"], text, bold=True)


def chip(key):
    background = ";".join(str(channel) for channel in COLORS["chip"])
    return f"{ESCAPE}48;2;{background}m{ESCAPE}1m{foreground(THEME['highlight'])} {key} {RESET}"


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
            sys.stdout.write(USAGE)
            sys.exit(0)
        if values.get("manual") and values.get("auto"):
            raise ArgumentError("Elegí --auto o --manual.")
        if not can_draw_wordmark(values["name"]):
            raise ArgumentError(f"--name «{values['name']}» tiene caracteres que la fuente no dibuja.")
        return values
    except ArgumentError as parse_error:
        sys.stderr.write(f"✖ {parse_error}\n")
        sys.exit(EXIT_USAGE)


class Demo:
    def __init__(self, options):
        self.options = options
        self.config_file = launcher_config_file(options["name"], override_directory=os.environ.get(CONFIG_DIRECTORY_VARIABLE))
        self.keyboard = create_keyboard(on_interrupt=self.interrupt)
        try:
            self.header = create_launcher(self.keyboard, options["name"], TOOL_VERSION, TOOL_DESCRIPTION, PROJECT_LAUNCHER_EFFECT,
                                    config_file=self.config_file, theme=THEME, automatic=False if options.get("manual") else options.get("auto"), stream=stream,
                                    requested=option_value(options, "launcher-effect"),
                                    on_warning=lambda message: sys.stderr.write(f"⚠ {message}\n"))
        except ValueError as effect_error:
            sys.stderr.write(f"✖ {effect_error}\n")
            sys.exit(EXIT_USAGE)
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
        self.write(f"\n{muted('Interrumpido.')}\n")
        stream.flush()
        os._exit(EXIT_INTERRUPTED)

    # ── Preguntas con la misma sesión de teclado ────────────────────────────────────────────────────────────
    def legend(self, pairs):
        # F2 se anuncia en la leyenda superior, debajo de la animación.
        return "   ".join(f"{chip(key)} {muted(label)}" for key, label in pairs)

    def answered(self, question, answer):
        return f"{paint(COLORS['success'], '✓')} {question} {muted('›')} {accent(answer)}"

    def ask(self, render, on_key):
        """`render()` da las líneas de la pregunta y `on_key(key, finish)` la actualiza; `finish` deja una línea
        resumida. Bloquea hasta la respuesta: las teclas llegan por el hilo del teclado."""
        state = {"value": None}
        done = threading.Event()
        lock = threading.Lock()

        def draw(lines):
            # La pregunta es el bloque vivo del encabezado: se redibuja en su lugar y, si la ventana cambia de tamaño,
            # el encabezado la vuelve a dibujar entera.
            self.header.live(lines)

        def finish(value, summary):
            self.keyboard.set_active_prompt(None)
            self.header.live([])
            self.header.print(f"{summary}\n\n")
            state["value"] = value
            done.set()

        class Prompt:
            @staticmethod
            def on_key(key):
                with lock:
                    if done.is_set():
                        return
                    on_key(key, finish)
                    if not done.is_set():
                        draw(render())

        with lock:
            self.keyboard.set_active_prompt(Prompt)
            draw(render())
        done.wait()
        return state["value"]

    def select(self, question, choices):
        width = max(len(choice["label"]) for choice in choices)
        cursor = [0]

        def render():
            lines = [f"{accent('?')} {question}"]
            for index, choice in enumerate(choices):
                if index == cursor[0]:
                    lines.append(f"{accent('❯')} {accent(choice['label'].ljust(width))}  {muted(choice['detail'])}")
                else:
                    lines.append(f"  {choice['label'].ljust(width)}  {muted(choice['detail'])}")
            return [*lines, "", self.legend([("↑/↓", "mover"), ("Enter", "elegir")])]

        def on_key(key, finish):
            if key == ARROW_UP:
                cursor[0] = (cursor[0] - 1 + len(choices)) % len(choices)
            elif key == ARROW_DOWN:
                cursor[0] = (cursor[0] + 1) % len(choices)
            elif key in ENTER_KEYS:
                finish(choices[cursor[0]]["value"], self.answered(question, choices[cursor[0]]["label"]))

        return self.ask(render, on_key)

    def confirm_production(self):
        question = "🚨 Producción · Confirmación obligatoria"
        value = ""
        error = ""

        def render():
            return [accent(question), "  " + "•" * len(value), muted(error),
                    self.legend([("Enter", "confirmar"), ("Esc", "vaciar")])]

        def on_key(key, finish):
            nonlocal value, error
            error = ""
            if key in ENTER_KEYS:
                if value == PRODUCTION_CONFIRMATION:
                    return finish(True, self.answered(question, "••••••"))
                value = ""
                error = "La confirmación no coincide."
            elif key == "\x1b":
                value = ""
            elif key in ("\x7f", "\b"):
                value = value[:-1]
            elif len(key) == 1:
                value += key

        return self.ask(render, on_key)

    def confirm(self, question):
        def render():
            return [f"{accent('?')} {question} {muted('[S/n]')}", "", self.legend([("s", "sí"), ("n", "no")])]

        def on_key(key, finish):
            if key.lower() == "s" or key in ENTER_KEYS:
                finish(True, self.answered(question, "sí"))
            elif key.lower() == "n":
                finish(False, self.answered(question, "no"))

        return self.ask(render, on_key)

    # ── Pasos ────────────────────────────────────────────────────────────────────────────────────────────────
    def run_step(self, index, total, title, duration_ms):
        counter = accent(f"[{index}/{total}]")
        started_at = time.monotonic()
        frame = 0
        def elapsed():
            return muted(f"{time.monotonic() - started_at:.1f} s")

        # El spinner es el bloque vivo; al terminar, el paso queda como línea fija.
        while (time.monotonic() - started_at) * 1000 < duration_ms:
            self.header.live([f"{accent(SPINNER_FRAMES[frame % len(SPINNER_FRAMES)])} {counter} {title} {elapsed()}"])
            frame += 1
            time.sleep(min(SPINNER_INTERVAL_MS / 1000, max(0, duration_ms / 1000 - (time.monotonic() - started_at))))
        self.header.live([])
        self.header.print(f"{paint(COLORS['success'], '✔')} {counter} {title} {elapsed()}\n")

    def main(self):
        if not is_terminal(stream) or not is_terminal(sys.stdin) or os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
            sys.stderr.write(f"{self.options['name']} v{TOOL_VERSION}\n{TOOL_DESCRIPTION}\n")
            sys.stderr.write("Sin terminal interactiva con color: el encabezado no se fija, no se anima ni escucha F2.\n")
            return EXIT_SUCCESS
        if not self.header.pin():
            self.header.print(f"\n{muted(f'(ventana de {terminal_rows()} filas: el encabezado no se fija)')}\n\n")
        self.keyboard.start()
        step_ms = FAST_STEP_MS if self.options.get("fast") else STEP_MS
        environment = self.select("¿En qué entorno publico?", ENVIRONMENTS)
        if environment == "prod":
            self.confirm_production()
        self.run_step(1, 3, "Compilar paquetes", step_ms)
        self.run_step(2, 3, "Correr tests", step_ms)
        if not self.confirm(f"¿Publico en {environment}?"):
            self.restore_terminal()
            self.write(f"{muted('↷ Cancelado antes de publicar.')}\n")
            return EXIT_CANCELLED
        self.run_step(3, 3, f"Publicar en {environment}", step_ms)
        self.restore_terminal()
        summary = f"· encabezado «{self.header.effect_name}» · efectos: {', '.join(LAUNCHER_EFFECTS)}"
        self.write(f"\n{paint(COLORS['success'], '✔')} {accent('Listo')} {muted(summary)}\n")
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
        sys.stderr.write(f"✖ demo.py falló: {traceback.format_exc()}\n")
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
