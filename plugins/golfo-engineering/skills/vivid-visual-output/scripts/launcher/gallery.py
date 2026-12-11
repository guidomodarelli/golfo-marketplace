#!/usr/bin/env python3
"""Galería interactiva del lanzador: la persona recorre los efectos con Enter, vuelve a cualquiera desde el menú,
marca favoritos y elige uno con «e». La elección se escribe en --output como JSON ({"effect": "..."}) para que el
agente la deje como constante del proyecto. El wordmark se adapta al ancho de la terminal (hasta 120).
Versión de Python de `gallery.mjs`, con las mismas teclas, mensajes, archivos y códigos de salida; los favoritos se
comparten con la de Node. Cuándo abrirla: references/launcher.md («Elegir el efecto: la galería»).

Uso: python3 gallery.py --name <nombre> [--version <x.y.z>] [--description <texto>] [--theme <archivo>] [--output <archivo>]
Teclas en la vista: Enter/→ siguiente · ← anterior · e elegir · f favorito · m menú · +/- tamaño · q salir
Teclas en el menú:  ↑/↓ mover · Enter reproducir · e elegir · f favorito · v solo favoritos · Esc volver · q salir
Exit codes: 0 eligió (o salió sin --output), 1 salió sin elegir con --output, 2 uso o terminal inválidos,
130 cortada con Ctrl+C.
"""

import json
import os
import signal
import sys
import threading
import time
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from console import ArgumentError, is_terminal, node_error_message, option_value, parse_arguments, prepare_output  # noqa: E402
from effects import EFFECTS, ESCAPE, FRAME_MS, LARGEST_SIZE, LAUNCHER_EFFECTS, RESET, can_draw_wordmark, create_animation, create_theme, fitting_canvas, foreground  # noqa: E402
from effects import header_width as clamp_header_width  # noqa: E402
from keyboard import create_keyboard  # noqa: E402

# Fuera de la carpeta de la skill, que puede estar instalada en una caché de solo lectura.
FAVORITES_FILE = os.path.join(str(Path.home()), ".cache", "vivid-visual-output", "launcher-favorites.json")
USAGE = """Uso: python3 gallery.py --name <nombre> [--version <x.y.z>] [--description <texto>] [--theme <archivo>] [--output <archivo>]

Muestra los efectos del lanzador animados sobre el nombre del script para elegir uno.
  --name         nombre del script (letras, dígitos, - _ . y espacios)
  --version      versión de la línea de meta (default 1.0.0)
  --description  qué hace el script (default: un texto de ejemplo)
  --theme        JSON con los colores del proyecto (gradient, gradientFrom, gradientTo, highlight, accent, muted,
                 ember); sin gradient ni gradientFrom/gradientTo, el wordmark va en arcoíris
  --output       archivo donde escribir la elección como JSON
  -h, --help     esta ayuda
"""
OPTIONS = {
    "name": {"type": "string"},
    "version": {"type": "string", "default": "1.0.0"},
    "description": {"type": "string", "default": "Qué hace el script, en una línea."},
    "theme": {"type": "string"},
    "output": {"type": "string"},
    "help": {"type": "boolean", "short": "h"},
}
ALTERNATE_SCREEN_ON = f"{ESCAPE}?1049h"
ALTERNATE_SCREEN_OFF = f"{ESCAPE}?1049l"
HIDE_CURSOR = f"{ESCAPE}?25l"
SHOW_CURSOR = f"{ESCAPE}?25h"
CLEAR_SCREEN = f"{ESCAPE}2J{ESCAPE}H"
CLEAR_TO_END = f"{ESCAPE}0J"
HOME = f"{ESCAPE}H"
KEYS = {"enter": "\r", "escape": "\x1b", "up": "\x1b[A", "down": "\x1b[B", "right": "\x1b[C", "left": "\x1b[D"}
SYMBOLS = {"favorite": "★", "not_favorite": "☆", "pointer": "❯"}
FAVORITE_COLOR = (255, 205, 90)
SUCCESS_COLOR = (120, 210, 140)
CHIP_BACKGROUND = (44, 62, 70)
FALLBACK_COLUMNS = 80
EFFECT_NAMES = LAUNCHER_EFFECTS
EXIT_CHOSEN = 0
EXIT_NOT_CHOSEN = 1
EXIT_USAGE = 2
EXIT_FAILURE = 1
EXIT_INTERRUPTED = 130
EXIT_TERMINATED = 143


class ThemeError(ValueError):
    """El archivo de tema no se pudo leer o tiene un color inválido."""


def _is_rgb(value) -> bool:
    return isinstance(value, list) and len(value) == 3 and all(isinstance(channel, int) and not isinstance(channel, bool) and 0 <= channel <= 255 for channel in value)


def read_theme(theme_file):
    """Lee el tema del proyecto: un objeto con colores [r, g, b] (ember: tres colores; gradient: dos o más)."""
    if not theme_file:
        return create_theme()
    try:
        with open(theme_file, encoding="utf-8") as theme:
            text = theme.read()
    except OSError as read_error:
        raise ThemeError(f"No pude leer el tema {theme_file}: {node_error_message(read_error, 'open', theme_file)}") from read_error
    try:
        parsed = json.loads(text)
    except ValueError as parse_error:
        raise ThemeError(f"No pude leer el tema {theme_file}: {parse_error}") from parse_error
    for key, value in parsed.items():
        def is_rgb_list(minimum, maximum):
            return isinstance(value, list) and minimum <= len(value) <= maximum and all(_is_rgb(color) for color in value)

        valid = is_rgb_list(3, 3) if key == "ember" else is_rgb_list(2, float("inf")) if key == "gradient" else _is_rgb(value)
        if not valid:
            expected = "una lista de 2 o más [r, g, b]" if key == "gradient" else "una lista de 3 [r, g, b]" if key == "ember" else "[r, g, b]"
            raise ThemeError(f"El tema {theme_file} tiene un color inválido en «{key}»: se espera {expected} con enteros de 0 a 255.")
    return create_theme(parsed)


def parse_options(argv):
    try:
        values = parse_arguments(argv, OPTIONS)
        if values.get("help"):
            sys.stdout.write(USAGE)
            sys.stdout.flush()
            sys.exit(0)
        name = option_value(values, "name")
        if not name:
            raise ArgumentError("Falta --name: el nombre del script que va a mostrar el lanzador.")
        if not can_draw_wordmark(name):
            raise ArgumentError(f"--name «{name}» tiene caracteres que la fuente no dibuja: usá letras, dígitos, - _ . y espacios.")
        return {**values, "palette": read_theme(option_value(values, "theme"))}
    except (ArgumentError, ThemeError) as parse_error:
        sys.stderr.write(f"✖ {parse_error}\n\n{USAGE}")
        sys.exit(EXIT_USAGE)


class Gallery:
    def __init__(self, options, stream=None):
        self.options = options
        self.theme = options["palette"]
        self.stream = stream or sys.stdout
        self.lock = threading.RLock()
        self.finished = threading.Event()
        self.exit_code = 0
        self.keyboard = None
        self.name = options["name"]
        self.chosen = None
        self.view = "player"  # "player" | "menu"
        self.effect_index = 0
        self.requested_size = LARGEST_SIZE
        self.favorites = self.load_favorites()
        self.menu_cursor = 0
        self.only_favorites = False
        self.search = None
        self.animation = None
        self.canvas = None
        self.used_size = 1
        self.started_at = 0.0
        self.measured_size = None
        # Una falla en el hilo del teclado: el hilo principal la muestra después de restaurar la terminal.
        self.failure = None

    # ── Presentación ──────────────────────────────────────────────────────────────────────────────────────────
    def paint(self, rgb, text, bold=False):
        return f"{ESCAPE + '1m' if bold else ''}{foreground(rgb)}{text}{RESET}"

    def muted(self, text):
        return self.paint(self.theme["muted"], text)

    def accent(self, text, bold=False):
        return self.paint(self.theme["accent"], text, bold)

    def favorite_mark(self, is_favorite):
        return self.paint(FAVORITE_COLOR, SYMBOLS["favorite"]) if is_favorite else self.muted(SYMBOLS["not_favorite"])

    def key_hint(self, key, label):
        """Una tecla de la leyenda como «chip»: la tecla en negrita sobre un fondo tenue y la acción atenuada al lado."""
        background = ";".join(str(channel) for channel in CHIP_BACKGROUND)
        return {
            "text": f"{ESCAPE}48;2;{background}m{ESCAPE}1m{foreground(self.theme['highlight'])} {key} {RESET} {self.muted(label)}",
            "width": len(key) + 3 + len(label),
        }

    def columns(self):
        try:
            columns = os.get_terminal_size(self.stream.fileno()).columns
            return columns if columns > 0 else None
        except (OSError, ValueError, AttributeError):
            return None

    def legend_lines(self, hints):
        """Arma la leyenda en renglones del ancho de la terminal, partiendo entre pares tecla+acción, nunca en medio."""
        maximum_width = max(20, (self.columns() or FALLBACK_COLUMNS) - 2)
        separator = "   "
        lines, line, line_width = [], [], 0
        for hint in hints:
            added_width = (len(separator) if line else 0) + hint["width"]
            if line and line_width + added_width > maximum_width:
                lines.append(separator.join(item["text"] for item in line))
                line, line_width = [], 0
            line_width += (len(separator) if line else 0) + hint["width"]
            line.append(hint)
        if line:
            lines.append(separator.join(item["text"] for item in line))
        return lines

    def header_width(self):
        return clamp_header_width(self.columns())

    def write(self, text):
        self.stream.write(text)
        self.stream.flush()

    # ── Favoritos ─────────────────────────────────────────────────────────────────────────────────────────────
    def load_favorites(self):
        if not os.path.exists(FAVORITES_FILE):
            return []
        try:
            with open(FAVORITES_FILE, encoding="utf-8") as favorites_file:
                saved = json.load(favorites_file)
            return [effect_name for effect_name in (saved.get("favorites") or []) if effect_name in EFFECTS]
        except (OSError, ValueError, AttributeError) as read_error:
            sys.stderr.write(f"⚠ No pude leer {FAVORITES_FILE} ({read_error}); arranco sin favoritos.\n")
            return []

    def save_favorites(self):
        os.makedirs(os.path.dirname(FAVORITES_FILE), exist_ok=True)
        with open(FAVORITES_FILE, "w", encoding="utf-8", newline="\n") as favorites_file:
            favorites_file.write(json.dumps({"favorites": self.favorites}, indent=2, ensure_ascii=False) + "\n")

    # ── Estado ────────────────────────────────────────────────────────────────────────────────────────────────
    def current_effect_name(self):
        return EFFECT_NAMES[self.effect_index]

    def menu_entries(self):
        return [name for name in EFFECT_NAMES if (not self.only_favorites or name in self.favorites)
                and (self.search or "") in name]

    def start_effect(self):
        canvas = fitting_canvas(self.name, self.current_effect_name(), terminal_columns=self.columns(), requested_size=self.requested_size, uniform_size=True)
        self.canvas = canvas
        self.used_size = canvas.size if canvas else 0
        self.animation = create_animation(self.current_effect_name(), canvas, self.theme) if canvas else None
        self.started_at = time.time() * 1000
        self.write(CLEAR_SCREEN)

    def player_header_lines(self):
        effect_name = self.current_effect_name()
        position = self.muted(f"[{self.effect_index + 1}/{len(EFFECT_NAMES)}]")
        size_note = self.muted(f" (pediste {self.requested_size}; con {self.header_width()} columnas no entra)") if self.used_size < self.requested_size else ""
        return [
            "",
            f"{position} {self.favorite_mark(effect_name in self.favorites)} {self.accent(effect_name, bold=True)} {self.muted('·')} {EFFECTS[effect_name].description}",
            f"{self.muted(f'tamaño {self.used_size} · {self.header_width()} columnas de encabezado')}{size_note}",
            "",
        ]

    def player_footer_lines(self):
        hints = [("Enter", "siguiente"), ("←", "anterior"), ("e", "elegir"), ("f", "favorito"), ("m", "menú"), ("+/-", "tamaño"), ("q", "salir")]
        return ["", *self.legend_lines([self.key_hint(key, label) for key, label in hints])]

    def draw_player(self):
        version = self.options["version"]
        description = self.options["description"]
        meta_line = f"{self.accent(f'v{version}', bold=True)} {self.muted(f'· {description}')}"
        if self.animation:
            frame = self.animation.frame(time.time() * 1000 - self.started_at)
        else:
            frame = [self.muted(f"«{self.name}» no entra en {self.columns()} columnas: agrandá la ventana.")]
        lines = [*self.player_header_lines(), *frame, meta_line, *self.player_footer_lines()]
        self.write(f"{HOME}{chr(10).join(f'{line}{ESCAPE}K' for line in lines)}{CLEAR_TO_END}")

    def draw_menu(self):
        entries = self.menu_entries()
        summary = "· solo favoritos" if self.only_favorites else f"· {len(self.favorites)} favoritos"
        lines = ["", f"{self.accent('Efectos del lanzador', bold=True)} {self.muted(summary)}", ""]
        if self.search is not None:
            lines[2] = f"{self.accent('Buscar')} / {self.search}▏ · {len(entries)} resultados"
        if not entries:
            lines.append(self.muted("  Sin resultados. Esc limpia la búsqueda." if self.search is not None
                                    else "  Todavía no marcaste favoritos. Apretá v para ver todos."))
        try:
            rows = os.get_terminal_size(self.stream.fileno()).lines or 24
        except (OSError, ValueError, AttributeError):
            rows = 24
        capacity = max(1, rows - 9)
        start = max(0, min(self.menu_cursor - capacity // 2, len(entries) - capacity))
        for index, effect_name in enumerate(entries[start:start + capacity], start):
            selected = index == self.menu_cursor
            pointer = self.accent(SYMBOLS["pointer"], bold=True) if selected else " "
            label = self.accent(effect_name.ljust(10), bold=True) if selected else effect_name.ljust(10)
            lines.append(f"{pointer} {self.favorite_mark(effect_name in self.favorites)} {label} {self.muted(EFFECTS[effect_name].description)}")
        hints = [("/", "buscar"), ("↑/↓", "mover"), ("Enter", "reproducir"), ("e", "elegir"), ("f", "favorito"), ("v", "ver todos" if self.only_favorites else "solo favoritos"), ("Esc", "volver"), ("q", "salir")]
        if self.search is not None:
            hints = [("↑/↓", "mover"), ("Enter", "reproducir"), ("Esc", "limpiar")]
        lines.extend(["", *self.legend_lines([self.key_hint(key, label) for key, label in hints])])
        self.write(f"{HOME}{chr(10).join(f'{line}{ESCAPE}K' for line in lines)}{CLEAR_TO_END}")

    def render(self):
        if self.view == "player":
            self.draw_player()
        else:
            self.draw_menu()

    # ── Acciones ──────────────────────────────────────────────────────────────────────────────────────────────
    def toggle_favorite(self, effect_name):
        if effect_name in self.favorites:
            self.favorites.remove(effect_name)
        else:
            self.favorites.append(effect_name)
        self.save_favorites()

    def move_effect(self, step):
        self.effect_index = (self.effect_index + step + len(EFFECT_NAMES)) % len(EFFECT_NAMES)
        self.start_effect()

    def open_menu(self):
        self.view = "menu"
        self.search = None
        entries = self.menu_entries()
        self.menu_cursor = entries.index(self.current_effect_name()) if self.current_effect_name() in entries else 0
        self.draw_menu()

    def choose_effect(self, effect_name):
        """Guarda la elección (si hay --output) y sale mostrando qué se eligió."""
        self.chosen = effect_name
        output = self.options.get("output")
        if output:
            os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
            with open(output, "w", encoding="utf-8", newline="\n") as output_file:
                output_file.write(json.dumps({"effect": effect_name}, indent=2) + "\n")
        self.quit(EXIT_CHOSEN)

    def handle_player_key(self, key):
        if key == "e":
            self.choose_effect(self.current_effect_name())
        elif key in (KEYS["enter"], KEYS["right"], " "):
            self.move_effect(1)
        elif key == KEYS["left"]:
            self.move_effect(-1)
        elif key == "f":
            self.toggle_favorite(self.current_effect_name())
        elif key == "m":
            self.open_menu()
        elif key in ("+", "="):
            self.requested_size = min(LARGEST_SIZE, self.used_size + 1)
            self.start_effect()
        elif key == "-":
            self.requested_size = max(1, self.used_size - 1)
            self.start_effect()

    def handle_menu_key(self, key):
        entries = self.menu_entries()
        if key == "/" and self.search is None:
            self.search = ""
            self.menu_cursor = 0
        elif self.search is not None and (key in (KEYS["escape"], "\x7f", "\b", "-") or
                                          (len(key) == 1 and key.isascii() and key.isalnum())):
            if key == KEYS["escape"]:
                self.search = None
            elif key in ("\x7f", "\b"):
                self.search = self.search[:-1]
            elif len(self.search) < 32:
                self.search += key.lower()
            self.menu_cursor = 0
        elif key == KEYS["up"] and entries:
            self.menu_cursor = (self.menu_cursor - 1 + len(entries)) % len(entries)
        elif key == KEYS["down"] and entries:
            self.menu_cursor = (self.menu_cursor + 1) % len(entries)
        elif key == "e" and entries:
            self.choose_effect(entries[self.menu_cursor])
            return
        elif key == "f" and entries:
            self.toggle_favorite(entries[self.menu_cursor])
        elif key == "v":
            self.only_favorites = not self.only_favorites
            self.menu_cursor = 0
        elif key == KEYS["enter"] and entries:
            self.effect_index = EFFECT_NAMES.index(entries[self.menu_cursor])
            self.view = "player"
            self.start_effect()
            return
        elif key == KEYS["escape"]:
            self.view = "player"
            self.start_effect()
            return
        self.menu_cursor = min(self.menu_cursor, max(0, len(self.menu_entries()) - 1))
        self.draw_menu()

    def on_key(self, key):
        with self.lock:
            if self.finished.is_set():
                return
            try:
                if key == "q" and (self.view != "menu" or self.search is None):
                    self.quit(0)
                elif self.view == "player":
                    self.handle_player_key(key)
                else:
                    self.handle_menu_key(key)
            except Exception:  # noqa: BLE001 — como `uncaughtException` en Node: se informa y se sale con 1
                self.failure = traceback.format_exc()
                self.quit(EXIT_FAILURE)

    # ── Terminal ──────────────────────────────────────────────────────────────────────────────────────────────
    def restore_terminal(self):
        if self.keyboard is not None:
            self.keyboard.stop()
        self.write(f"{RESET}{SHOW_CURSOR}{ALTERNATE_SCREEN_OFF}")

    def quit(self, exit_code=0):
        """Marca el final: el hilo principal restaura la terminal, muestra el resumen y sale con `exit_code`."""
        if not self.finished.is_set():
            self.exit_code = exit_code
            self.finished.set()

    def summary(self):
        if self.chosen:
            self.write(f"\n{self.paint(SUCCESS_COLOR, '✔')} {self.accent('Elegiste', bold=True)} {self.chosen} {self.muted(f'· {EFFECTS[self.chosen].description}')}\n")
            output = self.options.get("output")
            if output:
                self.write(f"\n💾 Elección en {output.replace(str(Path.home()), '~', 1)}\n")
        if self.favorites:
            favorites = "\n".join(f"  {self.favorite_mark(True)} {effect_name} {self.muted(f'· {EFFECTS[effect_name].description}')}" for effect_name in self.favorites)
            self.write(f"\n{self.accent('★ Tus favoritos', bold=True)}\n{favorites}\n{self.muted(f'Guardados en {FAVORITES_FILE}')}\n\n")
        else:
            self.write(f"\n{self.muted('No marcaste favoritos.')}\n\n")
        if self.exit_code == 0 and self.options.get("output") and not self.chosen:
            return EXIT_NOT_CHOSEN
        return self.exit_code

    def run(self):
        self.write(f"{ALTERNATE_SCREEN_ON}{HIDE_CURSOR}")
        # Un solo lector: arma las flechas aunque lleguen partidas entre lecturas y entrega Ctrl+C al corte.
        self.keyboard = create_keyboard(on_interrupt=lambda: self.quit(EXIT_INTERRUPTED))

        class Prompt:
            on_key = staticmethod(self.on_key)

        self.keyboard.set_active_prompt(Prompt)
        self.keyboard.start()
        with self.lock:
            self.start_effect()
            self.measured_size = self.columns()
        # El hilo principal anima y mide la ventana: Python no tiene evento de resize.
        while not self.finished.wait(FRAME_MS / 1000):
            with self.lock:
                if self.finished.is_set():
                    break
                columns = self.columns()
                if columns != self.measured_size:
                    self.measured_size = columns
                    if self.view == "player":
                        self.start_effect()
                    else:
                        self.draw_menu()
                if self.view == "player":
                    self.render()
        with self.lock:
            self.restore_terminal()
            if self.failure:
                sys.stderr.write(f"✖ La galería falló: {self.failure}\n")
                return EXIT_FAILURE
            return self.summary()


def main(argv):
    prepare_output()
    options = parse_options(argv)
    if not is_terminal(sys.stdout) or not is_terminal(sys.stdin):
        sys.stderr.write("✖ La galería necesita una terminal interactiva: abrila directo en una consola, no en un pipe, en CI ni bajo un agente.\n")
        return EXIT_USAGE
    gallery = Gallery(options)
    # Sin esto, la shell quedaría en la pantalla alternativa y sin cursor.
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda signal_number, frame: gallery.quit(EXIT_TERMINATED))
    signal.signal(signal.SIGINT, lambda signal_number, frame: gallery.quit(EXIT_INTERRUPTED))
    try:
        return gallery.run()
    except Exception:  # noqa: BLE001 — cualquier falla deja la terminal como estaba antes de salir
        gallery.restore_terminal()
        sys.stderr.write(f"✖ La galería falló: {traceback.format_exc()}\n")
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
