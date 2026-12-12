"""Una sola sesión de teclado para toda la corrida, con un hilo lector que reparte las teclas.

En POSIX entra en cbreak una vez (con `TCSANOW`, para no tirar lo ya tecleado) y sale una vez: volver al modo
normal entre preguntas deja que la terminal haga eco de lo que se tipea mientras se redibuja. En Windows lee con
`msvcrt` y apaga `ENABLE_PROCESSED_INPUT` mientras dura la sesión (lo mismo que hace `setRawMode` en Node): así
Ctrl+C llega como la tecla `` y no depende de que la consola entregue la señal, que un proceso padre que
ignora Ctrl+C deja ignorada para todos sus hijos. El hilo lector permite que un atajo global ande también durante un paso, cuando
el hilo principal está ocupado trabajando.
"""

import codecs
import os
import sys
import threading
import time
from typing import Callable

from .keys import WINDOWS_EXTENDED_KEY_PREFIXES, Key, describe_key, split_keys, windows_key

KEY_READ_MAX_BYTES = 64
POLL_INTERVAL_SECONDS = 0.02
ESCAPE_SEQUENCE_TIMEOUT_SECONDS = 0.03
STOP_TIMEOUT_SECONDS = 0.5
WINDOWS_STANDARD_INPUT_HANDLE = -10
WINDOWS_ENABLE_PROCESSED_INPUT = 0x0001


def _windows_console_mode(new_mode=None):
    """Lee el modo de la consola de entrada y, si se pasa `new_mode`, lo cambia. Devuelve el modo anterior o None."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(WINDOWS_STANDARD_INPUT_HANDLE)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        if new_mode is not None:
            kernel32.SetConsoleMode(handle, new_mode)
        return mode.value
    except (AttributeError, OSError):
        return None


class Keyboard:
    """`start()` toma el teclado y lanza el lector; cada tecla llega a `on_key` desde el hilo lector."""

    def __init__(self, on_key: Callable[[Key], None], on_end: Callable[[], None] = lambda: None, input_stream=None):
        self.on_key = on_key
        self.on_end = on_end
        self.input_stream = input_stream or sys.stdin
        self._stop = threading.Event()
        self._thread = None
        self._previous_mode = None
        self._previous_windows_mode = None

    @property
    def active(self) -> bool:
        return self._thread is not None

    def start(self) -> None:
        if self._thread:
            return
        if sys.platform != "win32":
            import termios
            import tty

            descriptor = self.input_stream.fileno()
            self._previous_mode = termios.tcgetattr(descriptor)
            tty.setcbreak(descriptor, termios.TCSANOW)
            # SIGINT puede vaciar la cola en medio de una escritura DEC 2026. Restauramos el modo al salir.
            if hasattr(termios, "NOFLSH"):
                mode = termios.tcgetattr(descriptor)
                mode[3] |= termios.NOFLSH
                termios.tcsetattr(descriptor, termios.TCSANOW, mode)
        else:
            current = _windows_console_mode()
            if current is not None:
                self._previous_windows_mode = _windows_console_mode(current & ~WINDOWS_ENABLE_PROCESSED_INPUT)
        self._stop.clear()
        target = self._read_windows if sys.platform == "win32" else self._read_posix
        self._thread = threading.Thread(target=target, name="cli-prompts-keyboard", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._thread:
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

    def _deliver(self, keys) -> None:
        for key in keys:
            if self._stop.is_set():
                return
            self.on_key(key)

    def _read_posix(self) -> None:
        import select

        descriptor = self.input_stream.fileno()
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        pending = ""
        while not self._stop.is_set():
            timeout = ESCAPE_SEQUENCE_TIMEOUT_SECONDS if pending else POLL_INTERVAL_SECONDS * 5
            try:
                ready, _, _ = select.select([descriptor], [], [], timeout)
            except (OSError, ValueError):
                return
            if not ready:
                if pending:  # un Esc solo no trae nada detrás: se entrega después de esperar un instante
                    keys, _rest = split_keys(pending, flush=True)
                    pending = ""
                    self._deliver(keys)
                continue
            try:
                chunk = os.read(descriptor, KEY_READ_MAX_BYTES)
            except OSError:
                return
            if not chunk:
                self.on_end()
                return
            keys, pending = split_keys(pending + decoder.decode(chunk))
            self._deliver(keys)

    def _read_windows(self) -> None:
        import msvcrt

        while not self._stop.is_set():
            if not msvcrt.kbhit():
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            character = msvcrt.getwch()
            if character in WINDOWS_EXTENDED_KEY_PREFIXES:
                self._deliver([windows_key(character, msvcrt.getwch())])
            else:
                self._deliver([describe_key(character)])
