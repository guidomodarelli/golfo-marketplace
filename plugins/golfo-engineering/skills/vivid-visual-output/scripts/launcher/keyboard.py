"""Una sola sesión de teclado para toda la corrida: modo crudo una vez, un solo lector que arma teclas completas
aunque lleguen partidas entre lecturas, y un despachador que manda Ctrl+C al corte, los atajos globales (F2) a su
acción y el resto a la pregunta abierta. Versión de Python de `keyboard.mjs`, con el mismo contrato: las teclas son
las mismas cadenas (`"\\x1bOQ"` para F2, `"\\x1b[A"` para ↑) en los dos lenguajes y en los tres sistemas.

El modo crudo es el de `setRawMode` de Node (libuv): sin eco, sin modo canónico y sin señales, así Ctrl+C llega como
la tecla `\\x03` y no como SIGINT; la salida sigue traduciendo `\\n` a `\\r\\n`. En Windows lee con `msvcrt`, apaga
`ENABLE_PROCESSED_INPUT` mientras dura la sesión y traduce las teclas especiales a sus secuencias VT. El lector
corre en un hilo: un atajo anda también mientras el hilo principal trabaja.

Patrón: interactive-cli-design (plugin golfo-cli), `references/native-prompts.md` → «Teclas globales: una sola
sesión de teclado».
"""

import codecs
import os
import re
import sys
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Tuple

# El mismo mapa determina el chip y el byte de Control en modo crudo.
MAC_CONTROLS = {
    "F2": "N", "F3": "T", "F4": "F", "F5": "R",
    "Shift+F2": "P", "Ctrl+F2": "E", "Shift+F4": "B", "Ctrl+F4": "G",
}


def header_label(key: str) -> str:
    """Etiqueta visible del atajo del encabezado en la plataforma actual."""
    return "⌃" + MAC_CONTROLS[key] if sys.platform == "darwin" else key


def _header_keys(key, *sequences):
    if sys.platform == "darwin":
        return (*sequences, chr(ord(MAC_CONTROLS[key]) & 31))
    return sequences


# F2 según la terminal: xterm y Windows Terminal, VT220, consola de Linux.
F2_KEYS: Tuple[str, ...] = _header_keys("F2", "\x1bOQ", "\x1b[12~", "\x1b[[B")
F3_KEYS: Tuple[str, ...] = _header_keys("F3", "\x1bOR", "\x1b[13~", "\x1b[[C")
F5_KEYS: Tuple[str, ...] = _header_keys("F5", "\x1b[15~", "\x1b[[E")
F4_KEYS: Tuple[str, ...] = _header_keys("F4", "\x1bOS", "\x1b[14~", "\x1b[[D")
# Shift+F2 según la terminal.
SHIFT_F2_KEYS: Tuple[str, ...] = _header_keys("Shift+F2", "\x1b[1;2Q", "\x1b[12;2~", "\x1bO2Q")
SHIFT_F4_KEYS: Tuple[str, ...] = _header_keys("Shift+F4", "\x1b[1;2S", "\x1b[14;2~", "\x1bO2S")
CTRL_F2_KEYS: Tuple[str, ...] = _header_keys("Ctrl+F2", "\x1b[1;5Q", "\x1b[12;5~", "\x1bO5Q")
CTRL_F4_KEYS: Tuple[str, ...] = _header_keys("Ctrl+F4", "\x1b[1;5S", "\x1b[14;5~", "\x1bO5S")
INTERRUPT_KEY = "\x03"
ENTER_KEYS: Tuple[str, ...] = ("\r", "\n")
# Cuánto se espera el resto de una secuencia antes de tomarla como un Esc solo.
ESCAPE_TIMEOUT_MS = 50
KEY_READ_MAXIMUM_BYTES = 64
POLL_INTERVAL_SECONDS = 0.02
STOP_TIMEOUT_SECONDS = 0.5
WINDOWS_STANDARD_INPUT_HANDLE = -10
WINDOWS_ENABLE_PROCESSED_INPUT = 0x0001
# `msvcrt.getwch` entrega las teclas especiales como un prefijo y un código; acá, la secuencia VT de cada una.
WINDOWS_EXTENDED_PREFIXES = ("\x00", "\xe0")
WINDOWS_KEY_SEQUENCES: Dict[str, str] = {
    "H": "\x1b[A", "P": "\x1b[B", "M": "\x1b[C", "K": "\x1b[D", "G": "\x1b[H", "O": "\x1b[F",
    "I": "\x1b[5~", "Q": "\x1b[6~", "R": "\x1b[2~", "S": "\x1b[3~",
    "W": "\x1b[1;2S", "_": "\x1b[1;5Q", "a": "\x1b[1;5S",
    ";": "\x1bOP", "<": "\x1bOQ", "=": "\x1bOR", ">": "\x1bOS", "?": "\x1b[15~", "U": "\x1b[1;2Q",
}

# Una tecla completa: F2 de la consola Linux, CSI (`ESC [ 12 ~`), SS3 (`ESC O Q`), Alt+tecla o un carácter.
_COMPLETE_KEY = re.compile(r"\x1b\[\[[A-E]|\x1b\[[0-9;]*[A-Za-z~]|\x1bO[0-9;]*[A-Za-z]|\x1b[^\[O]|[^\x1b]")


def split_keys(text: str) -> Tuple[List[str], str]:
    """Separa las teclas completas del principio de `text`. Devuelve `(teclas, resto)`: el resto es el principio de
    una secuencia que todavía no llegó entera (o vacío)."""
    keys = []
    rest = text
    while rest:
        match = _COMPLETE_KEY.match(rest)
        if not match:
            break
        keys.append(match.group(0))
        rest = rest[match.end():]
    return keys, rest


def is_printable_key(key: str) -> bool:
    """True si la tecla es texto que se puede escribir (no una secuencia ni un control)."""
    return len(key) >= 1 and not key.startswith("\x1b") and key >= " " and key != "\x7f"


def windows_key(prefix: str, code: str) -> Optional[str]:
    """La secuencia VT de una tecla especial de `msvcrt` (prefijo `\\x00` o `\\xe0` y su código), o None."""
    return WINDOWS_KEY_SEQUENCES.get(code) if prefix in WINDOWS_EXTENDED_PREFIXES else None


def _windows_console_mode(new_mode: Optional[int] = None) -> Optional[int]:
    """Lee el modo de la consola de entrada y, si se pasa `new_mode`, lo cambia. Devuelve el modo anterior o None."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(WINDOWS_STANDARD_INPUT_HANDLE)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        if new_mode is not None:
            kernel32.SetConsoleMode(handle, new_mode)
        return mode.value
    except (AttributeError, OSError):
        return None


def _enter_raw_mode(descriptor: int):
    """El modo crudo de libuv (`uv_tty_set_mode` con UV_TTY_MODE_RAW). Devuelve el modo anterior para restaurarlo."""
    import termios

    previous = termios.tcgetattr(descriptor)
    mode = termios.tcgetattr(descriptor)
    mode[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
    mode[1] |= termios.ONLCR
    mode[2] |= termios.CS8
    mode[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)
    mode[6][termios.VMIN] = 1
    mode[6][termios.VTIME] = 0
    termios.tcsetattr(descriptor, termios.TCSADRAIN, mode)
    return previous


class Keyboard:
    """La sesión de teclado. `on_interrupt` corre con Ctrl+C (en modo crudo no llega SIGINT). Los atajos se
    registran con `add_shortcuts(keys, action)` y la pregunta abierta con `set_active_prompt(prompt)`, un objeto con
    `on_key(key)` (o None)."""

    def __init__(self, input_stream=None, on_interrupt: Optional[Callable[[], None]] = None,
                 escape_timeout_ms: float = ESCAPE_TIMEOUT_MS, is_tty: Optional[bool] = None):
        self.input_stream = input_stream if input_stream is not None else sys.stdin
        self.on_interrupt = on_interrupt
        self.escape_timeout_ms = escape_timeout_ms
        self._is_tty = is_tty
        self._shortcuts: Dict[str, Callable[[str], None]] = {}
        self._active_prompt = None
        self.intercept_key = None
        self._pending_input = ""
        self._escape_timer: Optional[threading.Timer] = None
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._previous_mode = None
        self._previous_windows_mode: Optional[int] = None

    @property
    def listening(self) -> bool:
        return self._thread is not None

    def add_shortcuts(self, keys: Iterable[str], action: Callable[[str], None]) -> None:
        with self._lock:
            for key in keys:
                self._shortcuts[key] = action

    def set_active_prompt(self, prompt) -> None:
        with self._lock:
            self._active_prompt = prompt

    def _dispatch_key(self, key: str) -> None:
        with self._lock:
            if key == INTERRUPT_KEY:
                if self.on_interrupt:
                    self.on_interrupt()
                return
            if self.intercept_key and self.intercept_key(key):
                return
            shortcut = self._shortcuts.get(key)
            if shortcut:
                shortcut(key)
                return
            prompt = self._active_prompt
        if prompt is not None:
            prompt.on_key(key)

    def _cancel_escape_timer(self) -> None:
        if self._escape_timer is not None:
            self._escape_timer.cancel()
            self._escape_timer = None

    def _flush_pending_input(self) -> None:
        with self._lock:
            rest = self._pending_input
            self._pending_input = ""
            self._escape_timer = None
        if rest:  # Esc solo, o una secuencia que nunca se completó
            self._dispatch_key(rest)

    def feed(self, chunk: str) -> None:
        """Entrega un bloque leído de la terminal. Público para los tests y para quien ya lee stdin por su cuenta."""
        with self._lock:
            self._cancel_escape_timer()
            keys, self._pending_input = split_keys(self._pending_input + str(chunk))
        for key in keys:
            self._dispatch_key(key)
        with self._lock:
            if self._pending_input:
                self._escape_timer = threading.Timer(self.escape_timeout_ms / 1000, self._flush_pending_input)
                self._escape_timer.daemon = True
                self._escape_timer.start()

    def _input_is_tty(self) -> bool:
        if self._is_tty is not None:
            return self._is_tty
        from console import is_terminal

        return is_terminal(self.input_stream)

    def start(self) -> bool:
        """Modo crudo una sola vez. Sin TTY no hace nada y devuelve False."""
        if self._thread is not None:
            return True
        if not self._input_is_tty():
            return False
        if sys.platform == "win32":
            current = _windows_console_mode()
            if current is not None:
                self._previous_windows_mode = _windows_console_mode(current & ~WINDOWS_ENABLE_PROCESSED_INPUT)
            target = self._read_windows
        else:
            self._previous_mode = _enter_raw_mode(self.input_stream.fileno())
            target = self._read_posix
        self._stop.clear()
        self._thread = threading.Thread(target=target, name="vivid-launcher-keyboard", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        """Sale del modo crudo: al terminar o en el corte. Se puede llamar varias veces y desde una tecla."""
        with self._lock:
            self._cancel_escape_timer()
        if self._thread is None:
            return
        self._stop.set()
        if threading.current_thread() is not self._thread:
            self._thread.join(STOP_TIMEOUT_SECONDS)
        self._thread = None
        if self._previous_windows_mode is not None:
            _windows_console_mode(self._previous_windows_mode)
            self._previous_windows_mode = None
        if self._previous_mode is not None:
            import termios

            try:
                termios.tcsetattr(self.input_stream.fileno(), termios.TCSADRAIN, self._previous_mode)
            except (termios.error, OSError, ValueError):
                pass  # la terminal ya se cerró: no queda modo que restaurar
            self._previous_mode = None

    def _read_posix(self) -> None:
        import select

        descriptor = self.input_stream.fileno()
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([descriptor], [], [], POLL_INTERVAL_SECONDS * 5)
            except (OSError, ValueError):
                return
            if not ready:
                continue
            try:
                chunk = os.read(descriptor, KEY_READ_MAXIMUM_BYTES)
            except OSError:
                return
            if not chunk:
                return
            if not self._stop.is_set():
                self.feed(decoder.decode(chunk))

    def _read_windows(self) -> None:
        import msvcrt

        while not self._stop.is_set():
            if not msvcrt.kbhit():
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            character = msvcrt.getwch()
            if character in WINDOWS_EXTENDED_PREFIXES:
                sequence = windows_key(character, msvcrt.getwch())
                if sequence and not self._stop.is_set():
                    self.feed(sequence)
            elif not self._stop.is_set():
                self.feed(character)


def create_keyboard(input_stream=None, on_interrupt: Optional[Callable[[], None]] = None,
                    escape_timeout_ms: float = ESCAPE_TIMEOUT_MS, is_tty: Optional[bool] = None) -> Keyboard:
    """Crea la sesión de teclado, como `createKeyboard` de Node."""
    return Keyboard(input_stream, on_interrupt, escape_timeout_ms, is_tty)
