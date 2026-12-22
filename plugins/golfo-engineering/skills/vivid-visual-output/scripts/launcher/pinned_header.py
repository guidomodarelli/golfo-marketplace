"""Encabezado fijo: el lanzador queda arriba, animado durante toda la corrida, y el resto de la salida hace scroll
debajo (región de scroll `ESC [ top ; bottom r`). Ctrl+E abre efectos, Ctrl+P paletas y Ctrl+F fuentes; la elección
queda en la configuración del usuario y la próxima corrida arranca con ella.

Versión de Python de `pinned-header.mjs`, con el mismo contrato, las mismas secuencias y el mismo archivo de
configuración (una corrida de Node y otra de Python de la misma herramienta comparten la elección). Dos diferencias
de plataforma, sin efecto visible: Python no tiene evento `resize`, así que el hilo de la animación mide la ventana
en cada cuadro y llama a `on_resize` si cambió; y como la animación corre en un hilo, toda la salida del script pasa
por `header.write` mientras el encabezado está fijo, para que dos escrituras no se mezclen.

El lector pertenece a la sesión. El encabezado solo consume teclas mientras hay un selector abierto.
"""

import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

if __package__:
    from .effects import DEFAULT_THEME, EFFECTS, ESCAPE, FRAME_MS, LAUNCHER_EFFECTS, create_animation, physical_rows, visible_width
    from .terminal_env import is_continuous_integration
    from .header_colors import BACKGROUND_QUERY, reported_background, terminal_background
    from .header_palette import CUSTOM_PALETTE, PALETTE_NAMES, PaletteEditor, palette_theme, resolve_palette
    from .header_canvas import DEFAULT_FONT, HEADER_FONTS, LARGEST_SIZE, header_canvas
    from .console import is_terminal
    from .launcher_ui import ChoiceNotice, FixedHeader, HeaderControls, HeaderMetadata, SaveWarning, launcher_ui
    from .picker import HEADER_CONTROLS, HEADER_KEYS, Picker, modal
else:
    from effects import DEFAULT_THEME, EFFECTS, ESCAPE, FRAME_MS, LAUNCHER_EFFECTS, create_animation, physical_rows, visible_width
    from terminal_env import is_continuous_integration
    from header_colors import BACKGROUND_QUERY, reported_background, terminal_background
    from header_palette import CUSTOM_PALETTE, PALETTE_NAMES, PaletteEditor, palette_theme, resolve_palette
    from header_canvas import DEFAULT_FONT, HEADER_FONTS, LARGEST_SIZE, header_canvas
    from console import is_terminal
    from launcher_ui import ChoiceNotice, FixedHeader, HeaderControls, HeaderMetadata, SaveWarning, launcher_ui
    from picker import HEADER_CONTROLS, HEADER_KEYS, Picker, modal

# Filas que tienen que quedar libres para los pasos; si no, no se fija el encabezado.
MINIMUM_SCROLL_ROWS = 8
# Cuánto se ve el aviso del efecto elegido debajo de la leyenda.
SWITCH_NOTICE_MS = 1800
# Profundidad de color que pide el degradé del encabezado (color de 24 bits).
REQUIRED_COLOR_DEPTH = 24
ROTATION_MS = 12000
# Ancho de la línea de meta cuando el stream no informa columnas.
MAXIMUM_META_COLUMNS = 120
MINIMUM_CONTROL_COLUMNS = 28
SIDE_THRESHOLD = HEADER_CONTROLS["sideColumns"]
SIDE_WIDTH = 56
SIDE_GAP = 2
# Mientras se arrastra el borde, el encabezado se redibuja entero cada RESIZE_REDRAW_MS como mucho (la terminal ya
# partió o unió las filas viejas y lo que quedó hay que reemplazarlo enseguida), y una vez más cuando el tamaño queda
# quieto RESIZE_SETTLE_MS, por si el último cambio llegó en medio de un redibujo.
RESIZE_REDRAW_MS = 10
RESIZE_SETTLE_MS = 70
# Líneas fijas que se guardan para reescribirlas después de un cambio de tamaño.
TRANSCRIPT_MAXIMUM_LINES = 1000
CONFIG_FILE_NAME = "launcher.json"
PRIVATE_FILE_MODE = 0o600
# El hilo lector guarda el efecto y el principal, las opciones recientes.
_PREFERENCES_LOCK = threading.Lock()

SEQUENCES = {
    "hide_cursor": f"{ESCAPE}?25l",
    "show_cursor": f"{ESCAPE}?25h",
    "clear_line": f"{ESCAPE}2K",
    "home": f"{ESCAPE}H",
    "erase_below": f"{ESCAPE}J",
    # Pantalla alternativa, como vim o htop: la terminal no reacomoda lo viejo al cambiar de tamaño ni lo manda al
    # historial, y al salir vuelve la pantalla de antes.
    "enter_alternate_screen": f"{ESCAPE}?1049h",
    "leave_alternate_screen": f"{ESCAPE}?1049l",
    # Actualización sincronizada: la terminal que la entiende muestra el cuadro entero de una vez; las demás la ignoran.
    "begin_synchronized_update": f"{ESCAPE}?2026h",
    "end_synchronized_update": f"{ESCAPE}?2026l",
    "save_cursor": "\x1b7",
    "restore_cursor": "\x1b8",
    "reset_scroll_region": f"{ESCAPE}r",
}


def _scroll_region(top: int, bottom: int) -> str:
    return f"{ESCAPE}{top};{bottom}r"


def _move_to(row: int, column: int = 1) -> str:
    return f"{ESCAPE}{row};{column}H"


# ── Profundidad de color: `getColorDepth` de Node (lib/internal/tty.js), línea por línea ───────────────────────
COLORS_2, COLORS_16, COLORS_256, COLORS_16M = 1, 4, 8, 24
TERM_ENVS: Mapping[str, int] = {
    "eterm": COLORS_16, "cons25": COLORS_16, "console": COLORS_16, "cygwin": COLORS_16, "dtterm": COLORS_16,
    "gnome": COLORS_16, "hurd": COLORS_16, "jfbterm": COLORS_16, "konsole": COLORS_16, "kterm": COLORS_16,
    "mlterm": COLORS_16, "mosh": COLORS_16M, "putty": COLORS_16, "st": COLORS_16, "rxvt-unicode-24bit": COLORS_16M,
    "terminator": COLORS_16M, "xterm-kitty": COLORS_16M,
}
CI_ENVS: Tuple[Tuple[str, int], ...] = (
    ("APPVEYOR", COLORS_256), ("BUILDKITE", COLORS_256), ("CIRCLECI", COLORS_16M), ("DRONE", COLORS_256),
    ("GITEA_ACTIONS", COLORS_16M), ("GITHUB_ACTIONS", COLORS_16M), ("GITLAB_CI", COLORS_256), ("TRAVIS", COLORS_256),
)
TERM_ENV_PATTERNS: Tuple[str, ...] = ("ansi", "color", "linux", "direct", r"^con[0-9]*x[0-9]", "^rxvt", "^screen", "^xterm", "^vt100", "^vt220")


def _windows_build() -> Tuple[int, int]:
    version = sys.getwindowsversion()  # type: ignore[attr-defined]
    return version.major, version.build


def get_color_depth(env: Mapping[str, str] = os.environ, platform: str = sys.platform,
                    windows_build: Optional[Callable[[], Tuple[int, int]]] = None) -> int:
    """Bits de color de la terminal (1, 4, 8 o 24), con las mismas reglas que `stream.getColorDepth()` de Node."""
    import re

    force_color = env.get("FORCE_COLOR")
    if force_color is not None:
        if force_color in ("", "1", "true"):
            return COLORS_16
        if force_color == "2":
            return COLORS_256
        if force_color == "3":
            return COLORS_16M
        return COLORS_2
    if env.get("NODE_DISABLE_COLORS", "") != "" or env.get("NO_COLOR", "") != "" or env.get("TERM") == "dumb":
        return COLORS_2
    if platform == "win32":
        major, build = (windows_build or _windows_build)()
        if major >= 10:
            if build >= 14931:
                return COLORS_16M
            if build >= 10586:
                return COLORS_256
        return COLORS_16
    if env.get("TMUX"):
        return COLORS_16M
    if "TF_BUILD" in env and "AGENT_NAME" in env:
        return COLORS_16
    if "CI" in env:
        for name, colors in CI_ENVS:
            if name in env:
                return colors
        if env.get("CI_NAME") == "codeship":
            return COLORS_256
        return COLORS_2
    if "TEAMCITY_VERSION" in env:
        return COLORS_16 if re.search(r"^(9\.(0*[1-9]\d*)\.|\d{2,}\.)", env["TEAMCITY_VERSION"]) else COLORS_2
    term_program = env.get("TERM_PROGRAM")
    if term_program == "iTerm.app":
        version = env.get("TERM_PROGRAM_VERSION")
        if not version or re.search(r"^[0-2]\.", version):
            return COLORS_256
        return COLORS_16M
    if term_program in ("HyperTerm", "MacTerm"):
        return COLORS_16M
    if term_program == "Apple_Terminal":
        return COLORS_256
    if env.get("COLORTERM") in ("truecolor", "24bit"):
        return COLORS_16M
    term = env.get("TERM")
    if term:
        if re.search("truecolor", term):
            return COLORS_16M
        if re.search("^xterm-256", term):
            return COLORS_256
        lowered = term.lower()
        if TERM_ENVS.get(lowered):
            return TERM_ENVS[lowered]
        if any(re.search(pattern, lowered) for pattern in TERM_ENV_PATTERNS):
            return COLORS_16
    if env.get("COLORTERM"):
        return COLORS_16
    return COLORS_2


class TerminalStream:
    """El stream donde se dibuja, con lo que el encabezado necesita: si es una terminal, sus columnas y filas, su
    profundidad de color y `write`. Los tests pasan uno falso con los mismos atributos."""

    def __init__(self, stream=None):
        self.stream = stream if stream is not None else sys.stdout

    @property
    def is_tty(self) -> bool:
        return is_terminal(self.stream)

    def _size(self) -> Optional[os.terminal_size]:
        try:
            return os.get_terminal_size(self.stream.fileno())
        except (AttributeError, OSError, ValueError):
            return None

    @property
    def columns(self) -> Optional[int]:
        size = self._size()
        return size.columns if size and size.columns > 0 else None

    @property
    def rows(self) -> Optional[int]:
        size = self._size()
        return size.lines if size and size.lines > 0 else None

    def get_color_depth(self, env: Mapping[str, str]) -> int:
        return get_color_depth(env)

    def write(self, text: str) -> None:
        self.stream.write(text)
        self.stream.flush()


def _as_terminal(stream) -> "TerminalStream":
    return stream if hasattr(stream, "get_color_depth") else TerminalStream(stream)


def can_pin_header(stream=None, env: Mapping[str, str] = os.environ) -> bool:
    """Si la terminal admite el encabezado fijo animado: TTY, color de 24 bits y animación permitida. Sin TTY, con
    `NO_COLOR`, `TERM=dumb`, en CI o con menos de 24 bits de color, False: va el lanzador de siempre."""
    terminal = _as_terminal(stream)
    if not terminal.is_tty or env.get("NO_COLOR") or env.get("TERM") == "dumb" or is_continuous_integration(env):
        return False
    return terminal.get_color_depth({key: value for key, value in env.items() if key != "CI"}) >= REQUIRED_COLOR_DEPTH


def launcher_config_file(tool_name: str, override_directory: Optional[str] = None, platform: str = sys.platform,
                         env: Mapping[str, str] = os.environ) -> str:
    """Archivo de configuración del usuario para el efecto elegido con Ctrl+E: `%APPDATA%` en Windows,
    `~/Library/Application Support` en macOS y `$XDG_CONFIG_HOME` (o `~/.config`) en Linux. `override_directory`
    (por ejemplo, de una variable de entorno del CLI) la reemplaza, y la usan los tests."""
    if override_directory:
        return os.path.join(override_directory, CONFIG_FILE_NAME)
    home = str(Path.home())
    if platform == "win32":
        base = env.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    elif platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    else:
        base = env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(base, tool_name, CONFIG_FILE_NAME)


def _error_code(error: OSError) -> str:
    """El código del error como lo nombra Node (`EACCES`, `ENOENT`...), o su mensaje si no tiene."""
    import errno

    return errno.errorcode.get(error.errno, str(error)) if error.errno else str(error)


def read_preferences(config_file, on_warning=lambda message: None):
    """Acepta también archivos anteriores que solo tienen el efecto."""
    if not config_file:
        return {}
    try:
        with open(config_file, encoding="utf-8") as config:
            saved = json.load(config)
        if isinstance(saved, dict):
            return saved
        on_warning(f"{config_file} no contiene preferencias válidas.")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        on_warning(f"No pude leer {config_file} ({error}).")
    return {}


def read_saved_effect(config_file: str, effects: Sequence[str] = LAUNCHER_EFFECTS,
                      on_warning: Callable[[str], None] = lambda message: None) -> Optional[str]:
    """Devuelve solo efectos disponibles en la terminal actual."""
    saved = read_preferences(config_file, on_warning).get("effect")
    if saved in effects:
        return saved
    if saved is not None:
        on_warning(f"{config_file} guarda un efecto que no existe («{saved}»).")
    return None


def save_effect(config_file: str, effect_name: str, **settings) -> None:
    """Guarda el efecto y lo demás que se eligió con él."""
    save_preferences(config_file, **settings, effect=effect_name)


def save_preferences(config_file: str, **settings) -> None:
    """Cambia solo `settings` y conserva lo demás. Escritura atómica (temporal + rename): una corrida cortada no deja un
    JSON roto."""
    with _PREFERENCES_LOCK:
        _write_preferences(config_file, settings)


def _write_preferences(config_file, settings):
    os.makedirs(os.path.dirname(config_file) or ".", exist_ok=True)
    temporary_file = f"{config_file}.{os.getpid()}.tmp"
    descriptor = os.open(temporary_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as temporary:
        temporary.write(json.dumps({**read_preferences(config_file), **settings}, indent=2) + "\n")
    os.replace(temporary_file, config_file)


def resolve_effect(config_file: str, project_effect: str, requested: Optional[str] = None,
                   effects: Sequence[str] = LAUNCHER_EFFECTS, on_warning: Callable[[str], None] = lambda message: None) -> str:
    """Elige el efecto de la corrida: el del flag (`--launcher-effect`), si no el que guardó el usuario con Ctrl+E, y si
    no el del proyecto (el que se eligió en la galería)."""
    if requested:
        if requested not in effects:
            raise ValueError(f"Efecto desconocido «{requested}» en --launcher-effect. Efectos: {', '.join(effects)}.")
        return requested
    return read_saved_effect(config_file, effects, on_warning) or project_effect


class PinnedHeader:
    """El encabezado fijo. No toca el teclado: quien llama registra `header.shortcuts` en su única sesión de teclado
    (`keyboard.py`) y llama a `pin()` al arrancar y a `unpin()` al terminar o en el corte."""

    def __init__(self, name: str, version: str, description: str, effect: Optional[str] = None, config_file: Optional[str] = None,
                 theme: Optional[Mapping[str, object]] = None, effects: Sequence[str] = LAUNCHER_EFFECTS, stream=None,
                 env: Mapping[str, str] = os.environ, now: Callable[[], float] = lambda: time.time() * 1000,
                 random: Optional[Callable[[], float]] = None, automatic: Optional[bool] = None, short_name: Optional[str] = None,
                 project_effect: str = "brillo", on_warning: Callable[[str], None] = lambda message: None,
                 minimum_scroll_rows: int = MINIMUM_SCROLL_ROWS, font: Optional[str] = None, palette=None):
        self.name = name
        self.short_name = short_name
        self._minimum_scroll_rows = max(MINIMUM_SCROLL_ROWS, minimum_scroll_rows)
        self._reserved_free_rows = 0
        self.version = version
        self.description = description
        self.config_file = config_file
        self.theme = theme if theme is not None else DEFAULT_THEME
        self._background = terminal_background(env)
        self.effects = tuple(effects)
        self.stream = _as_terminal(stream)
        self.env = env
        self.now = now
        # Reemplaza a random.random en los efectos con partículas: con seeded_random los cuadros se repiten (test de paridad).
        self.random = random
        self._paused = False
        saved = read_preferences(config_file, on_warning)
        if "effect" in saved and saved["effect"] not in self.effects:
            on_warning(f"Efecto no disponible en {config_file}: {saved['effect']}")
        self._automatic = saved.get("mode") == "auto" if automatic is None else automatic
        self._palette, self._custom = resolve_palette(palette, saved, on_warning)
        self._apply_palette()
        self._font = font if font is not None else saved.get("font", DEFAULT_FONT)
        if self._font not in HEADER_FONTS:
            on_warning("Fuente no disponible. Se usa la original.")
            self._font = DEFAULT_FONT
        self._next_rotation = 0.0
        self._remaining = ROTATION_MS
        self._metadata: List[str] = []
        self._previous: List[str] = []
        preferred = saved["effect"] if saved.get("effect") in self.effects else project_effect
        self._effect_name = effect if effect is not None else preferred
        if self._effect_name not in self.effects:
            self._effect_name = project_effect if project_effect in self.effects else self.effects[0]
            on_warning(f"Efecto no disponible. Se usa {self._effect_name}.")
        self._pinned = False
        self._animation = None
        self._settled = None
        self._rows = 0
        self._size: Optional[int] = None
        self._loaded_size: Optional[int] = None
        self._started_at = 0.0
        self._notice: Optional[Dict[str, object]] = None
        self._measured: Tuple[Optional[int], Optional[int]] = (None, None)
        self._wanted = False
        self._last_relayout_at = float("-inf")
        self._settle_pending = False
        self._resized_at = 0.0
        self._transcript: List[str] = []
        self._partial_line = ""
        self._live_lines: List[str] = []
        self._render_live = None
        self._live_rows = 0
        self._alternate = False
        self._printed_lines = 0
        self._lines_before_alternate = 0
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._picker = None
        self.shortcuts = [
            {"keys": (action["sequence"],), "action": lambda key=None, action=action: self._open_picker(action)}
            for action in HEADER_CONTROLS["actions"]
        ]

    # ── Pintura ───────────────────────────────────────────────────────────────────────────────────────────────
    @property
    def pinned(self) -> bool:
        return self._pinned

    @property
    def effect_name(self) -> str:
        return self._effect_name

    @property
    def palette_name(self):
        return self._palette

    @property
    def font_name(self) -> str:
        return self._font

    @property
    def rows(self) -> int:
        return self._rows

    def _metadata_lines(self, columns: int) -> List[str]:
        if columns < MINIMUM_CONTROL_COLUMNS or not self.description:
            return []
        return self._ui.render(HeaderMetadata(self.version, self.description), columns)

    def _header_lines(self, frame: List[str]) -> List[str]:
        columns = self.stream.columns or MAXIMUM_META_COLUMNS
        detailed = HEADER_CONTROLS["detailColumns"] <= columns < SIDE_THRESHOLD
        mode = "auto" if self._automatic else "manual"
        controls = HeaderControls(HEADER_KEYS, (self._effect_name, self._palette, self._font),
                                  mode=mode if detailed else None, vertical=columns < HEADER_CONTROLS["horizontalColumns"], gap=3)
        notice = self._notice if self._notice and self.now() < self._notice["until"] else None
        header = FixedHeader(frame, controls, self._metadata, notice=notice["component"] if notice else None,
                             side=self._legend_column if columns >= SIDE_THRESHOLD else None, gap=1,
                             margin={"top": 1, "bottom": 1})
        return self._ui.render(header, columns)

    def _paint_row(self, index: int, line: str) -> str:
        tail = f"{ESCAPE}K" if visible_width(line) < (self.stream.columns or MAXIMUM_META_COLUMNS) else ""
        return f"{_move_to(index + 1)}{line}{tail}"

    def _draw(self, frame: List[str], prefix: str = "", setup: str = "") -> None:
        """Sobrescribe solo las filas cambiadas y borra el sobrante después de pintar."""
        lines = self._header_lines(frame)
        body = ""
        for index, line in enumerate(lines):
            if index < len(self._previous) and self._previous[index] == line:
                continue
            body += self._paint_row(index, line)
        if not body:
            return
        self._previous = lines
        self.stream.write(f"{prefix}{SEQUENCES['begin_synchronized_update']}{setup}{SEQUENCES['save_cursor']}"
                          f"{body}{SEQUENCES['restore_cursor']}{SEQUENCES['end_synchronized_update']}")

    def write(self, text: str) -> None:
        """Escribe tal cual, sin mezclarse con un cuadro del encabezado, pero sin guardarlo: no se reescribe después de
        un cambio de tamaño. Para la salida del script, `print` y `live`."""
        with self._lock:
            self.stream.write(text)

    # ── Lo que se ve debajo: líneas fijas y el bloque vivo ────────────────────────────────────────────────────
    def _erase_live(self) -> str:
        return f"\r{ESCAPE}{self._live_rows - 1}A{ESCAPE}0J" if self._live_rows > 1 else f"\r{ESCAPE}0J"

    def _restore_picker(self) -> None:
        self._picker = None
        self._palette, self._custom, self._font, self._effect_name, self._automatic, self._paused, self._remaining = self._original
        self._next_rotation = self.now() + self._remaining

    def _open_picker(self, action) -> None:
        with self._lock:
            if not self._pinned or self._picker:
                return
            self._picker_kind = action["kind"]
            editor = PaletteEditor(self.theme, self._custom) if self._picker_kind == "palette" else None
            choices = (*PALETTE_NAMES, CUSTOM_PALETTE) if editor else (self.effects if self._picker_kind == "effect" else HEADER_FONTS)
            selected = {"effect": self._effect_name, "palette": self._palette, "font": self._font}
            self._picker = Picker(action["title"], choices, selected[self._picker_kind], editor)
            remaining = self._remaining if self._paused else max(0, self._next_rotation - self.now())
            self._original = (self._palette, self._custom, self._font, self._effect_name, self._automatic, self._paused, remaining)
            self._automatic = self._paused = False
            self._notice = None
            self._draw(self._animation.frame(self.now() - self._started_at))
            self._write_live("")

    def handle_picker_key(self, sequence: str) -> bool:
        """Mientras se elige, la pregunta conserva su filtro y su foco. Solo Enter guarda la elección."""
        with self._lock:
            reported = reported_background(sequence)
            if reported:
                self._use_background(reported)
                return True
            if not self._picker:
                return False
            action = self._picker.input(sequence)
            if action == "ignore":
                return True
            if action == "preview" and self._picker.selected:
                if self._picker_kind == "palette" and (self._picker.selected != CUSTOM_PALETTE or self._picker.colors):
                    self._palette = self._picker.selected
                    self._custom = self._picker.colors
                if self._picker_kind == "font":
                    self._font = self._picker.selected
                self._load(self._picker.selected if self._picker_kind == "effect" else self._effect_name)
            elif action == "cancel":
                self._restore_picker()
                self._started_at = self.now()
                self._load(self._effect_name)
            elif action == "confirm":
                self._picker = None
                self._remember_choice(self._picker_kind)
            self._draw(self._settled.frame(0) if self._paused else self._animation.frame(self.now() - self._started_at))
            if self._picker:
                self._write_live("")
            else:
                self._relayout(measure=self._reserved_free_rows > 0)
            return True

    def _overlay(self) -> str:
        if not self._picker or not self._pinned:
            return ""
        box = modal(self._picker, self.stream.columns or MAXIMUM_META_COLUMNS, self.stream.rows, self._rows,
                    self._ui.key, self._ui.muted, self._ui.strong, visible_width, _move_to)
        return SEQUENCES["save_cursor"] + box + SEQUENCES["restore_cursor"]

    def _draw_live(self) -> str:
        lines = self._live_lines
        self._live_rows = physical_rows(lines, self.stream.columns) if lines else 0
        return "\n".join(lines)

    def _write_live(self, text: str) -> None:
        if not self._alternate and (not self.stream.is_tty or self.env.get("NO_COLOR") or self.env.get("TERM") == "dumb"):
            if text:
                self.stream.write(text)
            return
        body = f"{self._erase_live()}{text}{self._draw_live()}{self._overlay()}"
        if self._alternate:
            body = f"{SEQUENCES['begin_synchronized_update']}{body}{SEQUENCES['end_synchronized_update']}"
        self.stream.write(body)

    def _remember(self, text: str) -> None:
        pieces = f"{self._partial_line}{text}".split("\n")
        self._partial_line = pieces.pop()
        self._transcript.extend(pieces)
        self._printed_lines += len(pieces)
        if len(self._transcript) > TRANSCRIPT_MAXIMUM_LINES:
            del self._transcript[:len(self._transcript) - TRANSCRIPT_MAXIMUM_LINES]

    def print(self, text: str) -> None:
        """Deja texto fijo debajo del encabezado (líneas completas, terminadas en `\\n`) y vuelve a dibujar el bloque
        vivo debajo. Es lo que se reescribe si la ventana cambia de tamaño."""
        with self._lock:
            self._remember(text)
            self._write_live(text)

    def live(self, lines: Sequence[str], render=None) -> None:
        """Reemplaza el bloque que se redibuja en su lugar (un spinner, una pregunta); `live([])` lo borra."""
        with self._lock:
            self._render_live = render
            self._live_lines = list(lines)
            self._write_live("")

    def _transcript_tail(self, available_rows: int) -> List[str]:
        """Las últimas líneas fijas que entran en `available_rows` filas, para reescribirlas en una pantalla limpia."""
        tail: List[str] = []
        used_rows = physical_rows([self._partial_line], self.stream.columns) if self._partial_line else 0
        for line in reversed(self._transcript):
            line_rows = physical_rows([line], self.stream.columns)
            if used_rows + line_rows > available_rows:
                break
            used_rows += line_rows
            tail.insert(0, line)
        return tail

    # ── Efectos ───────────────────────────────────────────────────────────────────────────────────────────────
    def query_background(self):
        """Le pregunta a la terminal su color de fondo. Llamarlo con el teclado en modo crudo: la respuesta llega a
        `handle_picker_key`. Con `VIVID_BACKGROUND` no hace falta."""
        if self._pinned and not self.env.get("VIVID_BACKGROUND"):
            self.stream.write(BACKGROUND_QUERY)

    def _use_background(self, background):
        if background == self._background:
            return
        self._background = background
        if self._pinned and self._load(self._effect_name):
            self._relayout(measure=False)

    def _apply_palette(self):
        """Los textos y las teclas del encabezado usan la misma paleta que el nombre."""
        active_theme = palette_theme(self._palette, self._custom, self.theme, self._background)
        self._ui = launcher_ui(active_theme, measure=visible_width)
        return active_theme

    def _load(self, effect_name: str, requested_size: Optional[int] = None) -> bool:
        """Carga el efecto en el tamaño pedido, o en el más grande que entre a lo ancho. False si el nombre no entra
        ni en tamaño 1. Cambiar de efecto conserva el tamaño; solo `_relayout`, con la pantalla limpia, lo vuelve a
        elegir."""
        if requested_size is None:
            requested_size = self._size if self._size is not None else LARGEST_SIZE
        area = self.stream
        if (area.columns or 0) >= SIDE_THRESHOLD:
            area = SimpleNamespace(columns=area.columns - SIDE_WIDTH, rows=area.rows)
        canvas = header_canvas(self.name, effect_name, area, requested_size, self._font)
        if canvas is None and self.short_name:
            canvas = header_canvas(self.short_name, effect_name, area, requested_size, self._font)
        if canvas is None:
            return False
        # El borde del nombre no depende de los huecos de cada cuadro ni del ancho libre a la derecha.
        self._legend_column = max(canvas.cell_columns, canvas.margin_columns + canvas.pixel_width + SIDE_GAP)
        self._loaded_size = canvas.size
        if self._pinned:
            self._size = canvas.size
        # Otro tamaño del mismo efecto sigue en su momento (un redibujo por cambio de tamaño no reinicia la aparición);
        # otro efecto arranca de cero.
        if effect_name != self._effect_name or self._animation is None:
            self._started_at = self.now()
        self._effect_name = effect_name
        active_theme = self._apply_palette()
        self._settled = create_animation("quieto", canvas, active_theme, self.random)
        # Al arrastrar, el degradado quieto evita iniciar ttfx para cada ancho intermedio.
        self._animation = self._settled if self._settle_pending else create_animation(effect_name, canvas, active_theme, self.random)
        self._metadata = self._metadata_lines(self.stream.columns or MAXIMUM_META_COLUMNS)
        if not self._metadata:
            return False
        self._rows = len(self._header_lines([""] * canvas.cell_rows))
        return True

    def _set_scroll_region(self) -> None:
        self.stream.write(f"{SEQUENCES['save_cursor']}{_scroll_region(self._rows + 1, self.stream.rows)}{SEQUENCES['restore_cursor']}")

    def tick(self) -> None:
        """Avanza la animación y la rotación con un único reloj, sin guardar cambios automáticos."""
        with self._lock:
            if not self._pinned or self._paused:
                return
            if self._automatic and self.now() >= self._next_rotation:
                self._change_variant(1, True, True)
            else:
                self._draw(self._animation.frame(self.now() - self._started_at))

    def toggle_pause(self) -> None:
        """Deja el nombre legible y quieto sin interrumpir el teclado ni la operación."""
        with self._lock:
            if not self._pinned:
                return
            self._paused = not self._paused
            self._notice = None
            self._started_at = self.now()
            if self._paused:
                self._remaining = max(0, self._next_rotation - self.now())
            else:
                self._next_rotation = self.now() + self._remaining
            self._draw(self._settled.frame(0) if self._paused else self._animation.frame(0))

    def toggle_mode(self) -> None:
        with self._lock:
            if not self._pinned:
                return
            self._paused = False
            self._automatic = not self._automatic
            self._next_rotation = self.now() + ROTATION_MS
            self._remember_choice("mode")
            self._draw(self._animation.frame(self.now() - self._started_at))

    def switch_effect(self, step: int) -> None:
        self._change_variant(step, False, False)

    def _remember_choice(self, kind: str) -> None:
        """Persiste el conjunto elegido al confirmar, nunca al recorrer una vista previa."""
        palette = self._palette
        mode = "auto" if self._automatic else "manual"
        next_name = {"effect": self._effect_name, "palette": palette, "font": self._font, "mode": mode}[kind]
        until = self.now() + SWITCH_NOTICE_MS
        try:
            writable = self.config_file and self.env.get("GOLFO_LAUNCHER_READ_ONLY") != "1"
            if writable:
                colors = {"customPalette": self._custom} if self._custom else {}
                save_effect(self.config_file, self._effect_name, palette=palette, font=self._font, mode=mode, **colors)
            description = EFFECTS[next_name].description if kind == "effect" else ""
            component = ChoiceNotice(next_name, description=description, saved=writable)
        except OSError as write_error:
            component = SaveWarning(_error_code(write_error))
        self._notice = {"component": component, "until": until}

    def _change_variant(self, step: int, advance_palette: bool, rotating: bool, direction: int = 1) -> None:
        """El efecto siguiente (1) o el anterior (-1), en círculo; lo guarda y avisa debajo de la leyenda."""
        with self._lock:
            if not self._pinned:
                return
            index = self.effects.index(self._effect_name)
            next_name = self.effects[(index + step + len(self.effects)) % len(self.effects)]
            previous_rows = self._rows
            previous_palette = self._palette
            if advance_palette:
                position = PALETTE_NAMES.index(previous_palette) if previous_palette in PALETTE_NAMES else -1
                self._palette = PALETTE_NAMES[(position + direction) % len(PALETTE_NAMES)]
            if not self._load(next_name):
                self._palette = previous_palette
                return
            self._next_rotation = self.now() + ROTATION_MS
            self._paused = False
            self._automatic = rotating
            self._notice = None
            if not rotating:
                self._remember_choice("palette" if advance_palette else "effect")
            if self._rows != previous_rows:
                self._set_scroll_region()
            self._draw(self._animation.frame(self.now() - self._started_at))

    def reserve_free_rows(self, rows: int) -> None:
        """Una pregunta que no entra pide `rows` filas libres: el encabezado se achica al tamaño más grande que las deja, o se
        oculta entero. Con 0 las devuelve y vuelve a su tamaño."""
        with self._lock:
            if rows == self._reserved_free_rows:
                return
            self._reserved_free_rows = rows
            if self._wanted:
                self._relayout()

    def _load_largest_fitting(self) -> bool:
        """El tamaño más grande que entra a lo ancho y deja libres las filas mínimas y las reservadas; False si ninguno."""
        free_rows = max(self._minimum_scroll_rows, self._reserved_free_rows)
        size = LARGEST_SIZE
        while size >= 1:
            if not self._load(self._effect_name, size):
                return False
            if (self.stream.rows or 0) - self._rows >= free_rows:
                self._size = self._loaded_size
                return True
            size = min(size, self._loaded_size or size) - 1
        return False

    def _enter_alternate_screen(self) -> str:
        if self._alternate:
            return ""
        self._alternate = True
        self._lines_before_alternate = self._printed_lines
        return SEQUENCES["enter_alternate_screen"]

    def _leave_alternate_screen(self) -> str:
        """Vuelve a la pantalla normal y deja ahí lo que se escribió mientras estaba la alternativa: el encabezado
        quieto, las líneas fijas y la línea a medias, para que el historial de la terminal conserve la corrida."""
        if not self._alternate:
            return ""
        self._alternate = False
        pending = min(self._printed_lines - self._lines_before_alternate, len(self._transcript))
        # El encabezado va solo si entra a lo ancho de la ventana de ahora: si no, solo las líneas.
        header = self._header_lines(self._settled.frame(0)) if self._load(self._effect_name) else []
        lines = [*header, *self._transcript[len(self._transcript) - pending:]]
        return f"{SEQUENCES['leave_alternate_screen']}{''.join(f'{line}' + chr(10) for line in lines)}{self._partial_line}"

    def _relayout(self, measure: bool = True) -> None:
        """Redibuja todo en una sola escritura: el encabezado al tamaño más grande que entra, debajo las últimas líneas
        fijas y el bloque vivo. No borra la pantalla entera (en Windows, `ESC[2J` pasa por ConPTY y se ve en blanco en
        medio del arrastre): las filas del encabezado se sobrescriben y al final se borra lo que sobra. Si el
        encabezado no entra, queda en pausa (solo lo de debajo, sin región de scroll) y vuelve en el próximo cambio de
        tamaño que le deje lugar."""
        self._last_relayout_at = self.now()
        self._previous = []
        fits = self._load_largest_fitting() if measure else self._pinned
        # Si el encabezado nunca apareció y sigue sin entrar, la pantalla normal queda como está: el script escribe ahí
        # sin redibujo, y `unpin()` no tiene nada que devolver (ni el cursor).
        if not fits and not self._alternate:
            return
        if fits and not self._pinned:
            self._next_rotation = self.now() + ROTATION_MS
            self._pinned = True
        if not fits and self._picker:
            self._restore_picker()
        if not fits and self._pinned:
            self._pinned = False
            self._notice = None
        clear_line = SEQUENCES["clear_line"]
        output = SEQUENCES["begin_synchronized_update"] + (self._enter_alternate_screen() if fits else "")
        output += f"{SEQUENCES['reset_scroll_region']}{SEQUENCES['hide_cursor']}{SEQUENCES['home']}"
        if fits:
            frame = self._settled.frame(0) if self._paused else self._animation.frame(self.now() - self._started_at)
            self._previous = self._header_lines(frame)
            output += "".join(self._paint_row(index, line) for index, line in enumerate(self._previous))
            output += f"{_scroll_region(self._rows + 1, self.stream.rows)}{_move_to(self._rows + 1)}"
        if self._render_live is not None:
            refreshed = self._render_live()
            if refreshed is not None:
                self._live_lines = list(refreshed)
        visible = self._live_lines
        live_rows = physical_rows(visible, self.stream.columns) if visible else 0
        tail = self._transcript_tail(max(0, (self.stream.rows or 0) - (self._rows if fits else 0) - live_rows - 1))
        output += "".join(f"{clear_line}{line}\n" for line in tail) + f"{clear_line}{self._partial_line}"
        live = self._draw_live()
        if visible:
            live = clear_line + live.replace("\n", f"\n{clear_line}")
        self.stream.write(f"{output}{live}{SEQUENCES['erase_below']}{self._overlay()}{SEQUENCES['end_synchronized_update']}")

    def on_resize(self) -> None:
        """Se llama cuando cambia el tamaño de la ventana (el hilo de la animación lo detecta solo). La terminal ya
        reacomodó lo dibujado al nuevo ancho (parte o une filas): se reemplaza enseguida, sin esperar a que termine el
        arrastre, y una vez más cuando el tamaño queda quieto RESIZE_SETTLE_MS."""
        with self._lock:
            if not self._wanted:
                return
            self._resized_at = self.now()
            self._settle_pending = True
            if self._resized_at - self._last_relayout_at >= RESIZE_REDRAW_MS:
                self._relayout()

    def _animate(self) -> None:
        """Hilo del encabezado: anima mientras está fijo y, mientras se lo quiere fijo (hasta `unpin`), mira el
        tamaño de la ventana, también en pausa: Python no recibe el evento de cambio de tamaño que tiene Node."""
        next_frame = self.now() + FRAME_MS
        while not self._stop.wait(RESIZE_REDRAW_MS / 1000):
            with self._lock:
                if not self._wanted:
                    return
                measured = (self.stream.columns, self.stream.rows)
                if measured != self._measured:
                    self._measured = measured
                    self.on_resize()
                if self._settle_pending and self.now() - self._resized_at >= RESIZE_SETTLE_MS:
                    self._settle_pending = False
                    self._relayout()
                    continue
                if not self._settle_pending and self.now() >= next_frame:
                    self.tick()
                    next_frame = self.now() + FRAME_MS

    def pin(self) -> bool:
        """Limpia la pantalla, fija el encabezado y empieza a animarlo. Devuelve False (sin tocar la terminal) si la
        terminal no lo admite (`can_pin_header`) o si ahora no hay lugar: un nombre que no entra o menos de
        MINIMUM_SCROLL_ROWS filas libres debajo. Sin lugar sigue atento al tamaño de la ventana y aparece solo cuando
        entra; hasta `unpin()`."""
        with self._lock:
            if self._pinned:
                return True
            if not can_pin_header(self.stream, self.env):
                return False
            if not self._wanted:
                self._wanted = True
                self._measured = (self.stream.columns, self.stream.rows)
                self._stop.clear()
                self._thread = threading.Thread(target=self._animate, name="vivid-pinned-header", daemon=True)
                self._thread.start()
            if not self._load_largest_fitting():
                return False
            self._previous = []
            self._next_rotation = self.now() + ROTATION_MS
            self._pinned = True
            self._size = self._loaded_size
            setup = f"{SEQUENCES['hide_cursor']}{_scroll_region(self._rows + 1, self.stream.rows)}{_move_to(self._rows + 1)}"
            self._draw(self._animation.frame(0), self._enter_alternate_screen(), setup)
            return True

    def unpin(self, redraw: bool = True) -> None:
        """Suelta el encabezado para siempre: deja el degradé quieto, devuelve el scroll normal y el cursor, y deja de
        mirar el tamaño de la ventana. Se puede llamar varias veces."""
        with self._lock:
            if self._picker:
                self._restore_picker()
            was_pinned = self._pinned
            self._wanted = False
            self._settle_pending = False
            self._stop.set()
            if was_pinned:
                self._pinned = False
                self._notice = None
                if redraw and not self._alternate:
                    self._draw(self._settled.frame(0))
            if was_pinned or self._alternate:
                reset = f"{SEQUENCES['save_cursor']}{SEQUENCES['reset_scroll_region']}{SEQUENCES['restore_cursor']}"
                reset = SEQUENCES["reset_scroll_region"] if self._alternate else reset
                self.stream.write(f"{reset}{self._leave_alternate_screen()}{SEQUENCES['show_cursor']}")
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(FRAME_MS * 5 / 1000)

def create_pinned_header(name: str, version: str, description: str, effect: Optional[str] = None, **options) -> PinnedHeader:
    """Crea el encabezado fijo, como `createPinnedHeader` de Node."""
    return PinnedHeader(name, version, description, effect, **options)


def create_launcher(keyboard, name: str, version: str, description: str, project_effect: str = "brillo",
                    requested: Optional[str] = None, on_warning: Callable[[str], None] = lambda message: None,
                    **options) -> PinnedHeader:
    """Resuelve el efecto y conecta el lector existente sin iniciarlo. Usar pin y unpin en try/finally."""
    effect = options.pop("effect", None)
    if requested:
        effect = resolve_effect("", project_effect, requested, options.get("effects", LAUNCHER_EFFECTS), on_warning)
    header = create_pinned_header(name, version, description, effect, project_effect=project_effect, on_warning=on_warning, **options)
    keyboard.intercept_key = header.handle_picker_key
    keyboard.on_start = header.query_background
    for shortcut in header.shortcuts:
        keyboard.add_shortcuts(shortcut["keys"], shortcut["action"])
    return header
