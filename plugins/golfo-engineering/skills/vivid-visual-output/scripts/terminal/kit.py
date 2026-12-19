"""Kit de terminal de vivid-visual-output para Python: color con degradación, ancho visible, tablas, recuadros, cartel
de entorno peligroso, lanzador con brillo, spinner y pasos. Sin dependencias, Python 3.9 o más nuevo.

Es el par de kit.mjs: la misma API (en snake_case) y la misma salida byte a byte, porque los dos miden el ancho con la
tabla compartida width-data.json. tests/terminal-kit-parity.test.mjs lo comprueba. Para usarlo en un proyecto, copiar
kit.py y width-data.json juntos a la carpeta de helpers de consola y cambiar solo THEME.
"""

from __future__ import annotations

import atexit
import bisect
import json
import math
import os
import re
import signal
import sys
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Mapping, NamedTuple, Optional, Sequence, TypeVar

ESCAPE = "\x1b["
RESET = f"{ESCAPE}0m"
HIDE_CURSOR = f"{ESCAPE}?25l"
SHOW_CURSOR = f"{ESCAPE}?25h"
CLEAR_LINE = f"\r{ESCAPE}2K"
COLUMN_GAP = 2
STACKED_ROW_DIVIDER = "─"
"""Separa las filas de una tabla apilada; se repite a lo ancho del layout."""
STACKED_FIELD_INDENT = "  "
MAXIMUM_LAYOUT_COLUMNS = 80
"""Tablas, recuadros y carteles: nunca más anchos que esto."""

# El carácter del proyecto vive acá. Reemplazar estos valores: solo muestran la forma.
THEME: Dict[str, Any] = {
    "colors": {
        "accent": {"rgb": (94, 196, 182), "ansi256": 79, "ansi16": 36},
        "muted": {"rgb": (138, 147, 166), "ansi256": 102, "ansi16": 90},
        "done": {"rgb": (126, 211, 135), "ansi256": 114, "ansi16": 32},
        "skipped": {"rgb": (138, 147, 166), "ansi256": 102, "ansi16": 90},
        "changed": {"rgb": (122, 176, 255), "ansi256": 111, "ansi16": 34},
        "warning": {"rgb": (240, 196, 96), "ansi256": 221, "ansi16": 33},
        "error": {"rgb": (244, 118, 118), "ansi256": 210, "ansi16": 31},
    },
    # Cartel de entorno peligroso: letras blancas en negrita sobre fondo rojo, con cualquier profundidad de color.
    "danger": "1;97;41",
    "gradient": {"from": (94, 196, 182), "to": (122, 176, 255)},
    # Brillo del lanzador: color de la franja, su ancho y su paso en columnas, y el ritmo del ciclo.
    "shimmer": {"highlight": (236, 246, 255), "band_columns": 7, "step_columns": 2, "frame_ms": 40, "rest_frames": 12},
    "statuses": {
        "done": {"glyph": "✔", "word": "hecho"},
        "skipped": {"glyph": "↷", "word": "saltado"},
        "changed": {"glyph": "~", "word": "cambiado"},
        "warning": {"glyph": "!", "word": "aviso"},
        "error": {"glyph": "✖", "word": "error"},
    },
    "spinner_frames": ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"),
    "spinner_interval_ms": 90,
    "heartbeat_interval_ms": 20000,
}

# Modo agente (§1 de terminal.md): renombrar TOOL_AGENT por herramienta. (variable, valor esperado o None si alcanza
# con que no esté vacía)
AGENT_OVERRIDE_VARIABLE = "TOOL_AGENT"
AGENT_ENVIRONMENT_SIGNALS = (
    ("AI_AGENT", None),
    ("CLAUDECODE", "1"),
    ("CODEX_SESSION_ID", None),
    ("CODEX_THREAD_ID", None),
    ("HERMES_AGENT", "true"),
)

Environment = Mapping[str, str]
Result = TypeVar("Result")


def _environment(env: Optional[Environment]) -> Environment:
    return os.environ if env is None else env


def is_agent_session(env: Optional[Environment] = None) -> bool:
    env = _environment(env)
    override = env.get(AGENT_OVERRIDE_VARIABLE, "").strip().lower()
    if override in ("0", "false"):
        return False
    if override in ("1", "true"):
        return True
    for name, expected in AGENT_ENVIRONMENT_SIGNALS:
        value = env.get(name, "").strip().lower()
        if value != "" and (expected is None or value == expected):
            return True
    return False


def is_terminal(stream: Any) -> bool:
    """Si el stream es una terminal, como `isTTY` de Node. Un stream de prueba puede declararlo con `is_tty`. En Windows
    `isatty()` también da True para `NUL` (`> $null`), que no es una consola: ahí se pregunta a la consola, como libuv."""
    declared = getattr(stream, "is_tty", None)
    if declared is not None:
        return bool(declared)
    try:
        if not stream.isatty():
            return False
    except (AttributeError, ValueError, OSError):
        return False
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        import msvcrt

        mode = ctypes.c_uint32()
        handle = msvcrt.get_osfhandle(stream.fileno())
        return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))  # type: ignore[attr-defined]
    except (AttributeError, OSError, ValueError):
        return False


def _terminal_size(stream: Any, attribute: str) -> Optional[int]:
    declared = getattr(stream, attribute, None)
    if declared is not None:
        return int(declared)
    try:
        size = os.get_terminal_size(stream.fileno())
    except (AttributeError, ValueError, OSError):
        return None
    return size.columns if attribute == "columns" else size.lines


# Las tablas de `getColorDepth` de Node (lib/internal/tty.js), en el mismo orden.
_TERM_COLOR_DEPTHS = {
    "eterm": 4, "cons25": 4, "console": 4, "cygwin": 4, "dtterm": 4, "gnome": 4, "hurd": 4, "jfbterm": 4, "konsole": 4,
    "kterm": 4, "mlterm": 4, "mosh": 24, "putty": 4, "st": 4, "rxvt-unicode-24bit": 24, "terminator": 24, "xterm-kitty": 24,
}
_CI_COLOR_DEPTHS = (
    ("APPVEYOR", 8), ("BUILDKITE", 8), ("CIRCLECI", 24), ("DRONE", 8), ("GITEA_ACTIONS", 24), ("GITHUB_ACTIONS", 24),
    ("GITLAB_CI", 8), ("TRAVIS", 8),
)
_TERM_16_COLOR_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"ansi", r"color", r"linux", r"direct", r"^con[0-9]*x[0-9]", r"^rxvt", r"^screen", r"^xterm", r"^vt100", r"^vt220",
))
_WINDOWS_TRUECOLOR_BUILD = 14931
_WINDOWS_256_COLOR_BUILD = 10586


def _windows_version() -> Sequence[int]:
    version = sys.getwindowsversion()  # type: ignore[attr-defined]
    return version.major, version.build


def terminal_color_depth(env: Optional[Environment] = None, platform: str = sys.platform,
                         windows_version: Optional[Sequence[int]] = None) -> int:
    """Lo que `getColorDepth(env)` de Node deduce de una terminal real: el mismo orden de señales (FORCE_COLOR, NO_COLOR,
    Windows por versión, TMUX, CI, TERM_PROGRAM, COLORTERM y TERM), para que los dos kits pinten igual."""
    env = _environment(env)
    force_color = env.get("FORCE_COLOR")
    if force_color is not None:
        return {"": 4, "1": 4, "true": 4, "2": 8, "3": 24}.get(force_color, 1)
    if env.get("NODE_DISABLE_COLORS") or env.get("NO_COLOR") or env.get("TERM") == "dumb":
        return 1
    if platform == "win32":
        major, build = windows_version if windows_version is not None else _windows_version()
        if major >= 10 and build >= _WINDOWS_TRUECOLOR_BUILD:
            return 24
        if major >= 10 and build >= _WINDOWS_256_COLOR_BUILD:
            return 8
        return 4
    if env.get("TMUX"):
        return 24
    if "TF_BUILD" in env and "AGENT_NAME" in env:
        return 4
    if "CI" in env:
        for name, depth in _CI_COLOR_DEPTHS:
            if name in env:
                return depth
        return 8 if env.get("CI_NAME") == "codeship" else 1
    if "TEAMCITY_VERSION" in env:
        return 4 if re.match(r"(9\.(0*[1-9]\d*)\.|\d{2,}\.)", env["TEAMCITY_VERSION"]) else 1
    term_program = env.get("TERM_PROGRAM")
    if term_program == "iTerm.app":
        version = env.get("TERM_PROGRAM_VERSION")
        return 8 if not version or re.match(r"[0-2]\.", version) else 24
    if term_program in ("HyperTerm", "MacTerm"):
        return 24
    if term_program == "Apple_Terminal":
        return 8
    if env.get("COLORTERM") in ("truecolor", "24bit"):
        return 24
    term = env.get("TERM")
    if term:
        if "truecolor" in term:
            return 24
        if term.startswith("xterm-256"):
            return 8
        lowered = term.lower()
        if _TERM_COLOR_DEPTHS.get(lowered):
            return _TERM_COLOR_DEPTHS[lowered]
        if any(pattern.search(lowered) for pattern in _TERM_16_COLOR_PATTERNS):
            return 4
    return 4 if env.get("COLORTERM") else 1


def detect_color_depth(stream: Any, env: Optional[Environment] = None) -> int:
    """Profundidad de color de un stream: 1 (plano), 4, 8 o 24 bits. Bajo un agente, con NO_COLOR, TERM=dumb, en CI o
    sin TTY, 1; FORCE_COLOR gana sobre CI y la falta de TTY, pero no sobre el modo agente."""
    env = _environment(env)
    if is_agent_session(env):
        return 1
    force_color = env.get("FORCE_COLOR", "").lower()
    if env.get("NO_COLOR") or env.get("TERM") == "dumb" or force_color in ("0", "false"):
        return 1
    if force_color:
        return {"1": 4, "2": 8, "3": 24}.get(force_color, 4)
    continuous_integration = env.get("CI", "").lower()
    if (continuous_integration and continuous_integration not in ("0", "false")) or not is_terminal(stream):
        return 1
    # El detector de la terminal comprueba la presencia de CI, incluso si vale 0 o false.
    if "CI" in env:
        env = {name: value for name, value in env.items() if name != "CI"}
    get_color_depth = getattr(stream, "get_color_depth", None)
    return int(get_color_depth(env)) if get_color_depth is not None else terminal_color_depth(env)


class Output:
    """Lo que el kit necesita saber de un stream para dibujar. `width` es el ancho de la terminal (sin TTY, infinito);
    `layout_width`, el de tablas, recuadros y carteles: el de la terminal hasta MAXIMUM_LAYOUT_COLUMNS, o ese tope sin
    TTY. Los dos se leen en cada uso, porque la terminal puede cambiar de tamaño."""

    def __init__(self, stream: Any, depth: int, is_agent: bool = False, *, theme=THEME) -> None:
        self.stream = stream
        self.theme = theme
        self.depth = depth
        self.is_agent = is_agent
        self.can_animate = depth > 1 and is_terminal(stream)
        self._lock = threading.Lock()

    @property
    def width(self) -> float:
        if not is_terminal(self.stream):
            return math.inf
        columns = _terminal_size(self.stream, "columns")
        return MAXIMUM_LAYOUT_COLUMNS if columns is None else columns

    @property
    def layout_width(self) -> int:
        columns = _terminal_size(self.stream, "columns") if is_terminal(self.stream) else None
        return min(MAXIMUM_LAYOUT_COLUMNS if columns is None else columns, MAXIMUM_LAYOUT_COLUMNS)

    @property
    def rows(self) -> int:
        return _terminal_size(self.stream, "rows") or 0

    def write(self, text: str) -> None:
        """Escribe y vacía el buffer, de a un hilo por vez (el spinner y el brillo dibujan desde otro hilo)."""
        with self._lock:
            self.stream.write(text)
            flush = getattr(self.stream, "flush", None)
            if flush is not None:
                flush()


def output_for(stream: Any, depth: int, is_agent: bool = False, *, theme=THEME) -> Output:
    return Output(stream, depth, is_agent, theme=theme)


def _theme(output):
    """Los adaptadores de salida de versiones anteriores pueden no definir una paleta propia."""
    return getattr(output, "theme", THEME)


def _prepare_stream(stream: Any) -> None:
    """UTF-8 para los glifos y, en la consola de Windows, colores y movimientos de cursor (libuv lo hace para Node)."""
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        try:
            # Saltos como Node: sin newline, Windows convierte cada salto en CR LF al escribir a un archivo o un pipe.
            reconfigure(encoding="utf-8", newline="\n")
        except (ValueError, OSError):
            pass  # un stream cerrado o sin buffer de texto sigue con su codificación
    if sys.platform != "win32":
        return
    try:
        import ctypes
        import msvcrt

        enable_virtual_terminal_processing = 0x0004
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | enable_virtual_terminal_processing)
    except (AttributeError, OSError, ValueError):
        pass  # sin consola de Windows (un pipe): no hay modo que prender


def create_output(stream: Any, env: Optional[Environment] = None, *, theme=THEME) -> Output:
    _prepare_stream(stream)
    return output_for(stream, detect_color_depth(stream, env), is_agent_session(env), theme=theme)


# --- Ancho visible -------------------------------------------------------------------------------------------------

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "width-data.json"), encoding="utf-8") as _width_file:
    _WIDTH_DATA = json.load(_width_file)
_COMBINING_STARTS = [start for start, _ in _WIDTH_DATA["combining"]]
_SPACING_STARTS = [start for start, _ in _WIDTH_DATA["spacing"]]
_WIDE_STARTS = [start for start, _ in _WIDTH_DATA["wide"]]
ZERO_WIDTH_JOINER = "‍"
TEXT_PRESENTATION = "︎"
EMOJI_PRESENTATION = "️"
KEYCAP = "⃣"
# Escapes CSI (color, cursor) y OSC (un hipervínculo OSC 8, terminado en BEL o ST): miden 0 y se copian enteros al cortar.
_ANSI_ESCAPE_SOURCE = r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
_ANSI_ESCAPE_SPLIT = re.compile(f"({_ANSI_ESCAPE_SOURCE})")
_ANSI_ESCAPE = re.compile(_ANSI_ESCAPE_SOURCE)
_OSC_PREFIX = "\x1b]"
# Lo que `trimEnd` de JavaScript considera espacio: `str.rstrip()` de Python suma \x1c-\x1f y \x85, y no saca ﻿.
_JAVASCRIPT_WHITESPACE = "\t\n\v\f\r                  　﻿"


def _in_ranges(starts: Sequence[int], ranges: Sequence[Sequence[int]], code_point: int) -> bool:
    index = bisect.bisect_right(starts, code_point) - 1
    return index >= 0 and code_point <= ranges[index][1]


def _is_combining(code_point: int) -> bool:
    return _in_ranges(_COMBINING_STARTS, _WIDTH_DATA["combining"], code_point)


def _is_spacing_mark(code_point: int) -> bool:
    return _in_ranges(_SPACING_STARTS, _WIDTH_DATA["spacing"], code_point)


def _is_wide(code_point: int) -> bool:
    return _in_ranges(_WIDE_STARTS, _WIDTH_DATA["wide"], code_point)


def _is_skin_tone(code_point: int) -> bool:
    return 0x1F3FB <= code_point <= 0x1F3FF


def _is_regional_indicator(code_point: int) -> bool:
    return 0x1F1E6 <= code_point <= 0x1F1FF


_HANGUL_SYLLABLE_FIRST, _HANGUL_SYLLABLE_LAST, _HANGUL_TRAILING_COUNT = 0xAC00, 0xD7A3, 28


def _hangul_type(code_point: int) -> Optional[str]:
    """Tipo de jamo para pegar una sílaba coreana descompuesta (ᄒ + ᅡ + ᆫ = 한): L, V, T, LV, LVT o None."""
    if 0x1100 <= code_point <= 0x115F or 0xA960 <= code_point <= 0xA97C:
        return "L"
    if 0x1160 <= code_point <= 0x11A7 or 0xD7B0 <= code_point <= 0xD7C6:
        return "V"
    if 0x11A8 <= code_point <= 0x11FF or 0xD7CB <= code_point <= 0xD7FB:
        return "T"
    if _HANGUL_SYLLABLE_FIRST <= code_point <= _HANGUL_SYLLABLE_LAST:
        return "LV" if (code_point - _HANGUL_SYLLABLE_FIRST) % _HANGUL_TRAILING_COUNT == 0 else "LVT"
    return None


def _joins_hangul(previous_code_point: int, code_point: int) -> bool:
    """Las reglas GB6-GB8 de Unicode: L sigue con L, V, LV o LVT; V o LV con V o T; T o LVT con T."""
    previous_type, current_type = _hangul_type(previous_code_point), _hangul_type(code_point)
    if previous_type == "L":
        return current_type in ("L", "V", "LV", "LVT")
    if previous_type in ("V", "LV"):
        return current_type in ("V", "T")
    if previous_type in ("T", "LVT"):
        return current_type == "T"
    return False


def strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE.sub("", text)


def graphemes(text: str) -> List[str]:
    """Lo que una terminal dibuja como un solo carácter: marcas combinantes (también las que ocupan espacio, como la i
    de कि), selectores de variación, ZWJ, tonos de piel, keycaps, pares de indicadores regionales y los jamo de una sílaba coreana se pegan al anterior. No es la segmentación completa de Unicode:
    alcanza para medir y cortar, igual en Node y en Python."""
    clusters: List[str] = []
    for character in text:
        code_point = ord(character)
        previous = clusters[-1] if clusters else None
        joins = previous is not None and (
            _is_combining(code_point)
            or _is_spacing_mark(code_point)
            or character in (TEXT_PRESENTATION, EMOJI_PRESENTATION, ZERO_WIDTH_JOINER)
            or _is_skin_tone(code_point)
            or previous.endswith(ZERO_WIDTH_JOINER)
            or (_is_regional_indicator(code_point) and len(previous) == 1 and _is_regional_indicator(ord(previous)))
            or _joins_hangul(ord(previous[-1]), code_point)
        )
        if joins:
            clusters[-1] += character
        else:
            clusters.append(character)
    return clusters


def cluster_width(cluster: str) -> int:
    first = ord(cluster[0])
    if _is_regional_indicator(first):
        return 2  # una bandera son dos indicadores y ocupa 2 celdas, no 4
    if EMOJI_PRESENTATION in cluster or ZERO_WIDTH_JOINER in cluster or KEYCAP in cluster:
        return 2
    if _is_combining(first):
        return 0
    return 2 if _is_wide(first) else 1


def visible_width(text: str) -> int:
    """Columnas que ocupa un texto en la terminal, sin contar los escapes de color."""
    return sum(cluster_width(cluster) for cluster in graphemes(strip_ansi(text)))


def pad_visible(text: str, width: int, align_right: bool = False) -> str:
    padding = " " * max(width - visible_width(text), 0)
    return f"{padding}{text}" if align_right else f"{text}{padding}"


def slice_visible(text: str, maximum_width: float) -> str:
    """Prefijo que entra en `maximum_width` celdas. Siempre lleva un grapheme, para que el ajuste avance. Los escapes
    de color miden 0 y se copian enteros; si se cortó un texto pintado, cierra el color."""
    used_width = 0
    prefix = ""
    has_escapes = False
    was_cut = False
    for part in _ANSI_ESCAPE_SPLIT.split(text):
        if _ANSI_ESCAPE.fullmatch(part):
            # Después del corte se siguen copiando los OSC: así un hipervínculo abierto recibe su cierre.
            if not was_cut or part.startswith(_OSC_PREFIX):
                prefix += part
            has_escapes = True
            continue
        for cluster in graphemes(part):
            if was_cut:
                break
            width = cluster_width(cluster)
            if used_width > 0 and used_width + width > maximum_width:
                was_cut = True
                break
            used_width += width
            prefix += cluster
    return f"{prefix}{RESET}" if was_cut and has_escapes else prefix


def truncate_visible(text: str, maximum_width: float) -> str:
    if visible_width(text) <= maximum_width:
        return text
    return f"{slice_visible(text, max(maximum_width - 1, 1))}…"


def wrap_text(text: str, width: float) -> List[str]:
    """Parte en palabras. Una palabra más ancha que la línea (una URL, un mail, un ID) va sola en su renglón, entera
    aunque se pase: partirla rompe el clic y el copiado."""
    lines: List[str] = []
    line = ""
    for word in text.split(" "):
        candidate = f"{line} {word}" if line else word
        if visible_width(candidate) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = word
        if visible_width(word) > width:
            lines.append(word)
            line = ""
    if line or not lines:
        lines.append(line)
    return lines


def _trim_end(text: str) -> str:
    return text.rstrip(_JAVASCRIPT_WHITESPACE)


# --- Color ---------------------------------------------------------------------------------------------------------


def _js_round(value: float) -> int:
    """`Math.round` de JavaScript: la mitad sube siempre (el `round` de Python redondea al par)."""
    return math.floor(value + 0.5)


def _mix_rgb(source: Sequence[float], target: Sequence[float], ratio: float) -> List[int]:
    return [_js_round(channel + (target[index] - channel) * ratio) for index, channel in enumerate(source)]


def _rgb_code(rgb: Sequence[int]) -> str:
    return ";".join(str(channel) for channel in rgb)


def _color_code(color: Mapping[str, Any], depth: int) -> str:
    if depth == 24:
        return f"38;2;{_rgb_code(color['rgb'])}"
    if depth == 8:
        return f"38;5;{color['ansi256']}"
    return str(color["ansi16"])


def paint(output: Output, color_name: str, text: str, bold: bool = False) -> str:
    if output.depth == 1:
        return text
    weight = "1;" if bold else ""
    return f"{ESCAPE}{weight}{_color_code(_theme(output)['colors'][color_name], output.depth)}m{text}{RESET}"


def paint_bold(output: Output, text: str) -> str:
    return text if output.depth == 1 else f"{ESCAPE}1m{text}{RESET}"


def paint_gradient(output: Output, text: str) -> str:
    """Degradé del acento por grapheme (un escape entre los dos indicadores de 🇧🇷 rompe la bandera); sin 24 bits,
    acento en negrita."""
    if output.depth < 24:
        return paint(output, "accent", text, bold=True)
    clusters = graphemes(text)
    gradient = _theme(output)["gradient"]
    painted = [
        f"{ESCAPE}1;38;2;{_rgb_code(_mix_rgb(gradient['from'], gradient['to'], index / max(len(clusters) - 1, 1)))}m{cluster}"
        for index, cluster in enumerate(clusters)
    ]
    return f"{''.join(painted)}{RESET}"


def status_label(status_name: str, *, theme=THEME) -> str:
    status = theme["statuses"][status_name]
    return f"{status['glyph']} {status['word']}"


def option_label(output: Output, emoji: str, word: str) -> str:
    """Sin color (NO_COLOR, TERM=dumb, pipe) o bajo un agente, la palabra sola: `🚨 PROD` pasa a `PROD`."""
    return f"{emoji} {word}" if output.depth > 1 and not output.is_agent else word


# --- Tablas y recuadros --------------------------------------------------------------------------------------------


def fit_column_widths(natural_widths: Sequence[int], minimum_widths: Sequence[int], available_width: int) -> List[int]:
    """Achica primero las columnas más anchas, sin bajar del mínimo de cada una (su palabra más larga)."""
    widths = list(natural_widths)
    excess = sum(widths) - available_width
    widest_first = sorted(range(len(widths)), key=lambda index: (-widths[index], index))
    for column in widest_first:
        if excess <= 0:
            break
        reduction = min(excess, widths[column] - minimum_widths[column])
        widths[column] -= reduction
        excess -= reduction
    return widths  # si todavía suman más que available_width, la tabla se apila


def _table_rows(columns, rows):
    """Lee cada celda una sola vez y conserva sus saltos aun si la tabla acaba apilada."""
    return [(row, [re.split(r"\r\n?|\n", column["read"](row)) for column in columns]) for row in rows]


def _wrap_cell(lines, width):
    return [part for line in lines for part in ([line] if visible_width(line) <= width else wrap_text(line, width))]


def render_table(output: Output, columns: Sequence[Mapping[str, Any]], rows: Sequence[Any]) -> str:
    """Cada columna admite title, read, color_of y align_right. El ancho natural corresponde a la línea
    más ancha. Si la palabra más larga de cada columna impide el ajuste, se apilan las filas."""
    records = _table_rows(columns, rows)
    natural_widths = [visible_width(column["title"]) for column in columns]
    minimum_widths = natural_widths.copy()
    for _, cells in records:
        for index, lines in enumerate(cells):
            for line in lines:
                natural_widths[index] = max(natural_widths[index], visible_width(line))
                for word in line.split(" "):
                    minimum_widths[index] = max(minimum_widths[index], visible_width(word))
    gaps_width = COLUMN_GAP * (len(columns) - 1)
    fitted = fit_column_widths(natural_widths, minimum_widths, output.layout_width - gaps_width)
    if sum(fitted) + gaps_width > output.layout_width:
        return _stacked_records(output, columns, records)
    cell_lines = [[_wrap_cell(lines, fitted[index]) for index, lines in enumerate(cells)] for _, cells in records]
    # Después de partir, cada columna mide lo que ocupa su línea más ancha, sin espacio de sobra.
    column_widths = [
        max([visible_width(column["title"])] + [visible_width(line) for lines in cell_lines for line in lines[index]])
        for index, column in enumerate(columns)
    ]
    gap = " " * COLUMN_GAP
    header = gap.join(
        paint_bold(output, pad_visible(column["title"], column_widths[index], align_right=bool(column.get("align_right"))))
        for index, column in enumerate(columns)
    )
    body: List[str] = []
    for row_index, (row, _) in enumerate(records):
        line_count = max(len(lines) for lines in cell_lines[row_index])
        for line_index in range(line_count):
            cells = []
            for index, column in enumerate(columns):
                lines = cell_lines[row_index][index]
                cell = pad_visible(lines[line_index] if line_index < len(lines) else "", column_widths[index],
                                   align_right=bool(column.get("align_right")))
                color_of = column.get("color_of")
                cells.append(paint(output, color_of(row), cell) if color_of else cell)
            body.append(_trim_end(gap.join(cells)))
    return "\n".join([_trim_end(header)] + body)


def render_stacked_rows(output: Output, columns: Sequence[Mapping[str, Any]], rows: Sequence[Any]) -> str:
    """Cada fila es un bloque (el nombre y, debajo, un campo por línea) y una línea divisoria la separa de la
    siguiente."""
    return _stacked_records(output, columns, _table_rows(columns, rows))


def _stacked_records(output, columns, records):
    divider = paint(output, "muted", STACKED_ROW_DIVIDER * output.layout_width)
    field_width = max(output.layout_width - len(STACKED_FIELD_INDENT), 1)
    blocks = []
    for row, cells in records:
        lines = [paint_bold(output, line) for line in _wrap_cell(cells[0], output.layout_width)]
        for column, cell in zip(columns[1:], cells[1:]):
            # La etiqueta pertenece a la primera línea. Una URL demasiado larga se conserva sin sangría.
            field = [f"{column['title']}: {cell[0]}", *cell[1:]]
            for line in _wrap_cell(field, field_width):
                indented = line if visible_width(line) > field_width else f"{STACKED_FIELD_INDENT}{line}"
                color_of = column.get("color_of")
                lines.append(paint(output, color_of(row), indented) if color_of else indented)
        blocks.append("\n".join(lines))
    return f"\n{divider}\n".join(blocks)


def render_box(output: Output, title: str, lines: Sequence[str]) -> str:
    """Recuadro con título, para el resumen y los avisos largos."""
    maximum_inner_width = max(output.layout_width - 4, 1)
    inner_width = min(max([visible_width(title)] + [visible_width(line) for line in lines]), maximum_inner_width)

    def border(text: str) -> str:
        return paint(output, "accent", text)

    def to_row(content: str) -> str:
        return f"{border('│')} {content} {border('│')}"

    horizontal = "─" * (inner_width + 2)
    rendered = [border(f"╭{horizontal}╮")]
    # El título no es un dato que se copia: una palabra más ancha que el recuadro se recorta.
    rendered += [to_row(paint_gradient(output, pad_visible(truncate_visible(line, inner_width), inner_width))) for line in wrap_text(title, inner_width)]
    # Un dato más ancho que el recuadro (una URL) va entero y sin borde: con borde se partiría o se cortaría.
    for line in (wrapped for line in lines for wrapped in wrap_text(line, inner_width)):
        rendered.append(line if visible_width(line) > inner_width else to_row(pad_visible(line, inner_width)))
    rendered.append(border(f"╰{horizontal}╯"))
    return "\n".join(rendered)


# --- Cartel de entorno peligroso -----------------------------------------------------------------------------------

BIG_LETTERS: Dict[str, Sequence[str]] = {
    "P": ("████ ", "█   █", "████ ", "█    ", "█    "),
    "R": ("████ ", "█   █", "████ ", "█  █ ", "█   █"),
    "O": (" ███ ", "█   █", "█   █", "█   █", " ███ "),
    "D": ("████ ", "█   █", "█   █", "█   █", "████ "),
}
"""Letras grandes de los entornos peligrosos del proyecto: 5 filas del mismo ancho por letra."""
_BIG_LETTER_GAP = " "


def big_text(word: str) -> Optional[List[str]]:
    """Las 5 filas del nombre en letras grandes, o None si falta alguna letra."""
    letters = list(word)
    if not letters or any(letter not in BIG_LETTERS for letter in letters):
        return None
    return [_BIG_LETTER_GAP.join(BIG_LETTERS[letter][row] for letter in letters) for row in range(5)]


def render_danger_banner(output: Output, environment_name: str, subtitle: str) -> List[str]:
    """Cartel de entorno peligroso: fondo rojo y letras blancas; sin color, bordes │ y sin fondo. Devuelve las
    líneas."""
    inner_width = max(output.layout_width - 4, 1)
    name = environment_name.upper()
    art = big_text(name)
    rows = [""]
    if art and visible_width(art[0]) <= inner_width:  # más angosta que el arte: sin letras grandes
        rows += art + [""]
    rows += wrap_text(f"{option_label(output, '🚨', name)} · {subtitle}", inner_width) + [""]
    centered = [pad_visible(" " * max((inner_width - visible_width(row)) // 2, 0) + row, inner_width) for row in rows]
    if output.depth > 1:
        return [f"{ESCAPE}{_theme(output)['danger']}m  {row}  {RESET}" for row in centered]
    return [f"│ {row} │" for row in centered]


# --- Lanzador ------------------------------------------------------------------------------------------------------

WORDMARK_FONT: Dict[str, Sequence[str]] = {
    "a": ("▄▀█", "█▀█"), "b": ("█▄▄", "█▄█"), "c": ("█▀▀", "█▄▄"), "d": ("█▀▄", "█▄▀"), "e": ("█▀▀", "██▄"),
    "f": ("█▀▀", "█▀ "), "g": ("█▀▀", "█▄█"), "h": ("█ █", "█▀█"), "i": ("█", "█"), "j": ("  █", "█▄█"),
    "k": ("█▄▀", "█ █"), "l": ("█  ", "█▄▄"), "m": ("█▀▄▀█", "█ ▀ █"), "n": ("█▄ █", "█ ▀█"), "o": ("█▀█", "█▄█"),
    "p": ("█▀█", "█▀▀"), "q": ("█▀█", "▀▀█"), "r": ("█▀█", "█▀▄"), "s": ("█▀", "▄█"), "t": ("▀█▀", " █ "),
    "u": ("█ █", "█▄█"), "v": ("█ █", "▀▄▀"), "w": ("█ █ █", "▀▄▀▄▀"), "x": ("▀▄▀", "█ █"), "y": ("█▄█", " █ "),
    "z": ("▀█", "█▄"), "0": ("█▀█", "█▄█"), "1": ("▄█", " █"), "2": ("▀█", "█▄"), "3": ("▀▀█", "▄██"),
    "4": ("█ █", "▀▀█"), "5": ("█▀", "▄█"), "6": ("█▄▄", "█▄█"), "7": ("▀▀█", "  █"), "8": ("███", "█▄█"),
    "9": ("█▀█", "▀▀█"), "-": ("▄▄", "  "), "_": ("  ", "▄▄"), ".": (" ", "▄"), " ": ("  ", "  "),
}
"""Letras de bloque del lanzador: 2 filas del mismo ancho por carácter, sin distinguir mayúsculas."""


class Launcher(NamedTuple):
    """Las líneas del lanzador y las filas del wordmark, que el brillo necesita para redibujarlo (None si bajó a una
    línea o no hay color)."""

    wordmark: Optional[List[str]]
    lines: List[str]


def _javascript_lower(text: str) -> str:
    # `toLowerCase` de JavaScript no pliega como `casefold`; para la fuente (ASCII) alcanza con `lower`.
    return text.lower()


def wordmark_rows(name: str) -> Optional[List[str]]:
    """Las 2 filas del wordmark, o None si algún carácter no está en la fuente."""
    glyphs = [WORDMARK_FONT.get(character) for character in _javascript_lower(name)]
    if not glyphs or any(glyph is None for glyph in glyphs):
        return None
    return [" ".join(glyph[row_index] for glyph in glyphs) for row_index in range(2)]  # type: ignore[index]


def paint_wordmark(output: Output, rows: Sequence[str], band_center: Optional[float] = None) -> List[str]:
    """Degradé en diagonal; con `band_center`, la franja del brillo aclara las celdas cercanas a esa diagonal."""
    if output.depth < 24:
        return [paint(output, "accent", row, bold=True) for row in rows]
    shimmer, gradient = _theme(output)["shimmer"], _theme(output)["gradient"]
    last_diagonal = max(len(rows[0]) - 1 + 2 * (len(rows) - 1), 1)
    painted = []
    for row_index, row in enumerate(rows):
        cells = []
        for column, cell in enumerate(row):
            if cell == " ":
                cells.append(cell)
                continue
            diagonal = column + 2 * row_index  # la fila de abajo va corrida: el degradé y el brillo caen en diagonal
            base = _mix_rgb(gradient["from"], gradient["to"], diagonal / last_diagonal)
            closeness = 0.0 if band_center is None else max(0.0, 1 - abs(diagonal - band_center) / shimmer["band_columns"])
            cells.append(f"{ESCAPE}38;2;{_rgb_code(_mix_rgb(base, shimmer['highlight'], closeness ** 2))}m{cell}")
        painted.append(f"{''.join(cells)}{RESET}")
    return painted


def render_launcher(output: Output, name: str, version: str, description: str) -> Launcher:
    """Lanzador: el nombre como wordmark de 2 filas y, debajo, la versión y qué hace."""
    version_label = f"v{version}"
    if output.depth == 1:
        return Launcher(None, [f"{name} {version_label}"] + wrap_text(description, output.layout_width))
    rows = wordmark_rows(name)
    if not rows or visible_width(rows[0]) > output.layout_width:
        title_line = f"{paint_gradient(output, name)} {paint(output, 'muted', version_label)}"
        description_lines = [paint(output, "muted", line) for line in wrap_text(description, output.layout_width)]
        return Launcher(None, [title_line] + description_lines)
    # La descripción sigue a la versión; si se parte, sus renglones quedan alineados debajo de su primera palabra.
    meta_prefix_width = visible_width(version_label) + 3
    meta_lines = []
    for index, line in enumerate(wrap_text(description, max(output.layout_width - meta_prefix_width, 1))):
        prefix = (f"{paint(output, 'accent', version_label, bold=True)} {paint(output, 'muted', '·')} " if index == 0
                  else " " * meta_prefix_width)
        meta_lines.append(f"{prefix}{paint(output, 'muted', line)}")
    return Launcher(rows, paint_wordmark(output, rows) + meta_lines)


def shimmer_cycle(output: Output, rows: Sequence[str]) -> List[List[str]]:
    """Los cuadros de un ciclo del brillo: un barrido en diagonal y un descanso en el degradé."""
    shimmer = _theme(output)["shimmer"]
    last_diagonal = len(rows[0]) - 1 + 2 * (len(rows) - 1)
    frames = []
    band_center = -shimmer["band_columns"]
    while band_center <= last_diagonal + shimmer["band_columns"]:
        frames.append(paint_wordmark(output, rows, band_center))
        band_center += shimmer["step_columns"]
    return frames + [paint_wordmark(output, rows)] * shimmer["rest_frames"]


@contextmanager
def launcher_shimmer(output: Output, launcher: Launcher) -> Iterator[None]:
    """Mientras dura el bloque, el brillo recorre el lanzador recién escrito, que tiene que ser lo último en la
    terminal; nada más escribe, porque el brillo sube el cursor para redibujar el wordmark. Sin 24 bits, sin animación
    o en una terminal más baja o angosta que el lanzador, solo corre el bloque."""
    wordmark = launcher.wordmark
    if not wordmark or not output.can_animate or output.depth < 24:
        yield
        return
    frames = shimmer_cycle(output, wordmark)
    lines_above = len(launcher.lines)  # el cursor está en el renglón siguiente a la última línea
    lines_below_wordmark = lines_above - len(wordmark) + 1
    widest_line = max(visible_width(line) for line in launcher.lines)

    def fits_on_screen() -> bool:
        # Con menos filas, el wordmark ya salió por arriba: ESC[nA se frena en el borde y redibujaría un renglón más
        # abajo, pisando la línea de meta. Una línea más ancha que la terminal ocupa dos renglones y corre el redibujo
        # igual. Se mide en cada cuadro, porque la terminal puede achicarse en medio.
        return output.rows > lines_above and (_terminal_size(output.stream, "columns") or 0) >= widest_line

    def draw(painted_rows: Sequence[str]) -> None:
        body = "\n".join(f"{ESCAPE}2K{row}" for row in painted_rows)
        output.write(f"{ESCAPE}{lines_above}A\r{body}\r{ESCAPE}{lines_below_wordmark}B")

    if not fits_on_screen():
        yield
        return
    stopped = threading.Event()
    drawn_frames = [0]

    def animate() -> None:
        while not stopped.wait(_theme(output)["shimmer"]["frame_ms"] / 1000):
            if fits_on_screen():
                draw(frames[drawn_frames[0] % len(frames)])
                drawn_frames[0] += 1

    output.write(HIDE_CURSOR)
    painter = threading.Thread(target=animate, name="launcher-shimmer", daemon=True)
    painter.start()
    try:
        yield
    finally:
        stopped.set()
        painter.join()
        if drawn_frames[0] > 0 and fits_on_screen():
            draw(paint_wordmark(output, wordmark))  # se asienta en el degradé
        output.write(SHOW_CURSOR)


# --- Esperas -------------------------------------------------------------------------------------------------------


def format_elapsed(elapsed_ms: float) -> str:
    total_seconds = math.floor(elapsed_ms / 1000)
    return f"{total_seconds // 60:02d}:{total_seconds % 60:02d}"


def _milliseconds() -> float:
    return time.time() * 1000


class Task:
    """Estado declarativo de un paso del kit. También se puede ubicar en un árbol de TerminalUI."""
    kind = "task"

    def __init__(self, label, *, state="pending", elapsed="", frame=None, note="", **props):
        self.content = label
        self.props = dict(props, state=state, elapsed=elapsed, frame=frame, note=note)


def render_task(output: Output, task: Task, *, indent: int = 0) -> str:
    """Dibujo puro. No lee el reloj, no escribe al stream y no altera el estado de la tarea."""
    label, props = task.content, task.props
    state, elapsed, frame = props["state"], props["elapsed"], props["frame"]
    if state == "note":
        return " " * indent + label
    if state in ("done", "error"):
        if output.is_agent:
            return label + ("… ok" if state == "done" else "… error")
        mark = paint(output, state, _theme(output)["statuses"][state]["glyph"])
        time_label = " " + paint(output, "muted", "· " + elapsed) if elapsed else ""
        return " " * indent + f"{mark} {label}{time_label}"
    if frame is None:
        return "... " + label + (f" ({elapsed})" if elapsed else "")
    frames = _theme(output)["spinner_frames"]
    mark = paint(output, "accent", frames[frame % len(frames)])
    note = " · " + props["note"] if props["note"] else ""
    duration = " " + elapsed if elapsed else ""
    text = truncate_visible(f"{label}{duration}{note}", output.width - 3)
    return f"{mark} {text}"


class Spinner:
    """Spinner Braille con el tiempo transcurrido. Sin animación, una línea al arrancar y otra cada
    `heartbeat_interval_ms`. `set_note` agrega un estado («reintentando, 2/3»); sin animación, una línea solo cuando
    cambia. `stop` es idempotente: lo llama quien necesita la terminal (un prompt) y lo llama el final."""

    def __init__(self, output: Output, label: str, now: Callable[[], float] = _milliseconds) -> None:
        self._output = output
        self._label = label
        self._now = now
        self._started_at = now()
        self._note = ""
        self._stopped = threading.Event()
        self._frame_index = 0
        if not output.can_animate:
            output.write(render_task(output, Task(label)) + "\n")
            self._worker = self._start_worker(_theme(output)["heartbeat_interval_ms"], self._beat)
            return
        output.write(HIDE_CURSOR)
        self._draw_frame()
        self._worker = self._start_worker(_theme(output)["spinner_interval_ms"], self._draw_frame)

    def _start_worker(self, interval_ms: float, tick: Callable[[], None]) -> threading.Thread:
        def run() -> None:
            while not self._stopped.wait(interval_ms / 1000):
                tick()

        worker = threading.Thread(target=run, name="spinner", daemon=True)
        worker.start()
        return worker

    def elapsed_text(self) -> str:
        return format_elapsed(self._now() - self._started_at)

    def _beat(self) -> None:
        beat = Task(self._label, elapsed=self.elapsed_text())
        self._output.write(render_task(self._output, beat) + "\n")

    def _draw_frame(self) -> None:
        task = Task(self._label, elapsed=self.elapsed_text(), frame=self._frame_index, note=self._note)
        self._frame_index += 1
        self._output.write(CLEAR_LINE + render_task(self._output, task))

    def set_note(self, text: str) -> None:
        if not self._output.can_animate and text != self._note and text:
            self._output.write(render_task(self._output, Task(text, state="note"), indent=4) + "\n")
        self._note = text

    def stop(self) -> None:
        if self._stopped.is_set():
            return
        self._stopped.set()
        if threading.current_thread() is not self._worker:
            self._worker.join()
        if self._output.can_animate:
            self._output.write(f"{CLEAR_LINE}{SHOW_CURSOR}")


def start_spinner(output: Output, label: str, now: Callable[[], float] = _milliseconds) -> Spinner:
    return Spinner(output, label, now)


class _AgentSpinner:
    """Bajo un agente no hay spinner: solo el tiempo, para que el paso se escriba en una línea."""

    def __init__(self, now: Callable[[], float], started_at: float) -> None:
        self._now, self._started_at = now, started_at

    def elapsed_text(self) -> str:
        return format_elapsed(self._now() - self._started_at)

    def set_note(self, text: str) -> None:
        pass

    def stop(self) -> None:
        pass


def run_step(output: Output, label: str, work: Callable[[Any], Result], now: Callable[[], float] = _milliseconds) -> Result:
    """Un paso con spinner: corre `work(spinner)` y deja `  ✔ etiqueta · 00:03`, o `  ✖ etiqueta` y relanza el error.
    Bajo un agente, una sola línea por paso y sin glifos: `Compilar… ok` o `Compilar… error`."""
    started_at = now()
    spinner: Any = _AgentSpinner(now, started_at) if output.is_agent else start_spinner(output, label, now)
    try:
        result = work(spinner)
    except BaseException:
        spinner.stop()
        output.write(render_task(output, Task(label, state="error"), indent=2) + "\n")
        raise
    spinner.stop()
    done = Task(label, state="done", elapsed="" if output.is_agent else spinner.elapsed_text())
    output.write(render_task(output, done, indent=2) + "\n")
    return result


def install_terminal_restore(output: Output) -> None:
    """Deja la terminal como estaba al salir, también con Ctrl+C o SIGTERM: borra la línea del spinner y devuelve el
    cursor. Llamarla una vez, desde el hilo principal, con la salida de la interfaz (stderr)."""

    def restore() -> None:
        if not output.can_animate:
            return
        try:
            os.write(output.stream.fileno(), f"{CLEAR_LINE}{SHOW_CURSOR}".encode("utf-8"))
        except (AttributeError, OSError, ValueError):
            pass  # la terminal ya no está: no queda nada que restaurar

    atexit.register(restore)
    signal.signal(signal.SIGINT, lambda signal_number, frame: sys.exit(130))
    signal.signal(signal.SIGTERM, lambda signal_number, frame: sys.exit(143))
