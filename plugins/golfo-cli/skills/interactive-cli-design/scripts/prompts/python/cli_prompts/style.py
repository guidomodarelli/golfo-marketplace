"""Capacidades y pintura del stream de los prompts (stderr), con el contrato de `vivid-visual-output`
(`references/terminal.md`, «Capacidades» y «Modo agente») y el mismo formato de tema que `style.mjs`."""

import os
import re
import sys
from typing import Dict, Mapping, NamedTuple, Optional

ESCAPE = "\x1b["
RESET = f"{ESCAPE}0m"
KEY_STYLE = f"{ESCAPE}48;2;44;62;70m{ESCAPE}1m{ESCAPE}38;2;236;246;255m"
BOLD = f"{ESCAPE}1m"

DEFAULT_THEME = {
    "colors": {
        "accent": {"rgb": (94, 196, 182), "ansi256": 79, "ansi16": 36},
        "muted": {"rgb": (138, 147, 166), "ansi256": 102, "ansi16": 90},
        "done": {"rgb": (126, 211, 135), "ansi256": 114, "ansi16": 32},
        "warning": {"rgb": (240, 196, 96), "ansi256": 221, "ansi16": 33},
        "error": {"rgb": (244, 118, 118), "ansi256": 210, "ansi16": 31},
    },
    "glyphs": {
        "question": "?", "answered": "✓", "pointer": "❯", "checked": "◉", "unchecked": "◯",
        "error": "✗", "other": "✎", "secret": "•", "caret": "▏",
    },
}
PLAIN_GLYPHS = {"answered": "+", "error": "x", "checked": "[x]", "unchecked": "[ ]"}

AGENT_ENVIRONMENT_SIGNALS = (
    ("AI_AGENT", None),
    ("CLAUDECODE", "1"),
    ("CODEX_SESSION_ID", None),
    ("CODEX_THREAD_ID", None),
    ("HERMES_AGENT", "true"),
)
TRUTHY_FLAGS = ("1", "true")
FALSY_FLAGS = ("0", "false")


class Availability(NamedTuple):
    allowed: bool
    reason: Optional[str]  # no-input, not-a-terminal, ci, dumb-terminal o agent


def agent_override_variable(tool_name: str) -> str:
    """`release-status` → `RELEASE_STATUS_AGENT`."""
    return re.sub(r"[^A-Z0-9]+", "_", tool_name.upper()) + "_AGENT"


def is_agent_session(tool_name: str, environment: Mapping[str, str] = os.environ) -> bool:
    """Si corre bajo un agente (Claude Code, Codex, Hermes), aunque haya pseudoconsola. `<TOOL>_AGENT` manda."""
    override = environment.get(agent_override_variable(tool_name), "").strip().lower()
    if override in FALSY_FLAGS:
        return False
    if override in TRUTHY_FLAGS:
        return True
    for name, expected in AGENT_ENVIRONMENT_SIGNALS:
        value = environment.get(name, "").strip().lower()
        if value and (expected is None or value == expected):
            return True
    return False


def is_continuous_integration(environment: Mapping[str, str]) -> bool:
    value = environment.get("CI", "").strip().lower()
    return bool(value) and value not in FALSY_FLAGS


def prompt_availability(tool_name: str, no_input: bool = False, input_stream=None, output_stream=None,
                        environment: Mapping[str, str] = os.environ) -> Availability:
    """Se puede preguntar si stdin y stderr son terminales, sin `--no-input`, sin CI, sin `TERM=dumb` ni agente."""
    input_stream = input_stream or sys.stdin
    output_stream = output_stream or sys.stderr
    if no_input:
        return Availability(False, "no-input")
    if not (_is_tty(input_stream) and _is_tty(output_stream)):
        return Availability(False, "not-a-terminal")
    if is_continuous_integration(environment):
        return Availability(False, "ci")
    if environment.get("TERM") == "dumb":
        return Availability(False, "dumb-terminal")
    if is_agent_session(tool_name, environment):
        return Availability(False, "agent")
    return Availability(True, None)


def _is_tty(stream) -> bool:
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def detect_color_depth(stream, tool_name: str, environment: Mapping[str, str] = os.environ) -> int:
    """Profundidad de color del stream: 1 (plano), 4, 8 o 24 bits, en el orden de «Capacidades»."""
    if is_agent_session(tool_name, environment):
        return 1
    force_color = environment.get("FORCE_COLOR", "").strip().lower()
    if environment.get("NO_COLOR") or environment.get("TERM") == "dumb" or force_color in FALSY_FLAGS:
        return 1
    if force_color:
        return {"1": 4, "2": 8, "3": 24}.get(force_color, 4)
    if is_continuous_integration(environment) or not _is_tty(stream):
        return 1
    if environment.get("COLORTERM", "").lower() in ("truecolor", "24bit") or sys.platform == "win32":
        return 24  # Windows 10+ (conhost con VT, Windows Terminal y ConPTY) dibuja truecolor
    return 8 if "256" in environment.get("TERM", "") else 4


def enable_windows_virtual_terminal(stream) -> bool:
    """Activa las secuencias VT en la consola de Windows (conhost viejo las muestra crudas si no)."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        import msvcrt

        kernel32 = ctypes.windll.kernel32
        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        enable_virtual_terminal_processing = 0x0004
        return bool(kernel32.SetConsoleMode(handle, mode.value | enable_virtual_terminal_processing))
    except (AttributeError, OSError, ValueError):
        return False


def _color_code(color: Mapping, depth: int) -> str:
    if depth == 24:
        return "38;2;" + ";".join(str(channel) for channel in color["rgb"])
    if depth == 8:
        return f"38;5;{color['ansi256']}"
    return str(color["ansi16"])


class Painter:
    """Pinta con los colores del tema; en profundidad 1 (`plain`) devuelve el texto tal cual."""

    def __init__(self, depth: int, theme: Optional[Mapping] = None):
        self.depth = depth
        self.theme = theme or DEFAULT_THEME
        self.plain = depth <= 1
        glyphs: Dict[str, str] = dict(DEFAULT_THEME["glyphs"])
        glyphs.update(self.theme.get("glyphs", {}))
        if self.plain:
            glyphs.update(PLAIN_GLYPHS)
        self.glyphs = glyphs

    def paint(self, name: str, text: str, bold: bool = False) -> str:
        if self.plain:
            return str(text)
        color = self.theme["colors"].get(name, DEFAULT_THEME["colors"].get(name))
        return f"{BOLD if bold else ''}{ESCAPE}{_color_code(color, self.depth)}m{text}{RESET}"

    def accent(self, text: str, bold: bool = False) -> str:
        return self.paint("accent", text, bold)

    def muted(self, text: str) -> str:
        return self.paint("muted", text)

    def bold(self, text: str) -> str:
        return str(text) if self.plain else f"{BOLD}{text}{RESET}"

    def key(self, key: str) -> str:
        """Chip de una tecla de la leyenda (`vivid-visual-output`, «Leyenda de teclas»)."""
        if self.depth == 24:
            return f"{KEY_STYLE} {key} {RESET}"
        return f"[{key}]" if self.plain else self.paint("accent", f" {key} ", bold=True)
