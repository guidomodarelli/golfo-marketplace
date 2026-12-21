"""Despachador del teclado del lanzador, igual que `keyboard.mjs`: manda Ctrl+C al corte, los atajos globales (Ctrl+E,
Ctrl+P y Ctrl+F) a su acción y el resto a la pregunta abierta. La lectura vive en `terminal_keyboard.py`."""

import threading
from typing import Callable, Dict, Iterable, Optional, Tuple

from terminal_keyboard import ESCAPE_TIMEOUT_MS, SequenceReader, split_sequences as split_keys, windows_sequence as windows_key

INTERRUPT_KEY = "\x03"
ENTER_KEYS: Tuple[str, ...] = ("\r", "\n")


def is_printable_key(key: str) -> bool:
    """True si la tecla es texto que se puede escribir (no una secuencia ni un control)."""
    return len(key) >= 1 and not key.startswith("\x1b") and key >= " " and key != "\x7f"


class Keyboard(SequenceReader):
    """La sesión de teclado. `on_interrupt` corre con Ctrl+C (en modo crudo no llega SIGINT). Los atajos se
    registran con `add_shortcuts(keys, action)` y la pregunta abierta con `set_active_prompt(prompt)`, un objeto con
    `on_key(key)` (o None)."""

    def __init__(self, input_stream=None, on_interrupt: Optional[Callable[[], None]] = None,
                 escape_timeout_ms: float = ESCAPE_TIMEOUT_MS, is_tty: Optional[bool] = None):
        super().__init__(self._dispatch_key, input_stream=input_stream, escape_timeout_ms=escape_timeout_ms)
        self.on_interrupt = on_interrupt
        self._is_tty = is_tty
        self._shortcuts: Dict[str, Callable[[str], None]] = {}
        self._active_prompt = None
        self.intercept_key = None
        self._dispatch_lock = threading.RLock()

    @property
    def listening(self) -> bool:
        return self.active

    def add_shortcuts(self, keys: Iterable[str], action: Callable[[str], None]) -> None:
        with self._dispatch_lock:
            for key in keys:
                self._shortcuts[key] = action

    def set_active_prompt(self, prompt) -> None:
        with self._dispatch_lock:
            self._active_prompt = prompt

    def _dispatch_key(self, key: str) -> None:
        with self._dispatch_lock:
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

    def _input_is_tty(self) -> bool:
        if self._is_tty is not None:
            return self._is_tty
        from console import is_terminal

        return is_terminal(self.input_stream)

    def start(self) -> bool:
        """Modo crudo una sola vez. Sin TTY no hace nada y devuelve False."""
        if self.active:
            return True
        if not self._input_is_tty():
            return False
        super().start()
        return True


def create_keyboard(input_stream=None, on_interrupt: Optional[Callable[[], None]] = None,
                    escape_timeout_ms: float = ESCAPE_TIMEOUT_MS, is_tty: Optional[bool] = None) -> Keyboard:
    """Crea la sesión de teclado, como `createKeyboard` de Node."""
    return Keyboard(input_stream, on_interrupt, escape_timeout_ms, is_tty)
