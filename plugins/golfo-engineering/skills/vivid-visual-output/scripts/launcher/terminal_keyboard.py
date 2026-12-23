"""Lectura única del teclado: modo crudo una sola vez y secuencias completas aunque lleguen partidas entre lecturas.
Cada kit decide qué hace con cada secuencia. Todo cambio va también en `terminal-keyboard.mjs`.

Lee en un hilo, así un atajo anda también mientras el principal trabaja. En Windows usa `msvcrt`, apaga
`ENABLE_PROCESSED_INPUT` mientras dura la sesión (Ctrl+C llega como `\\x03`, aunque un proceso padre la ignore) y pide las
secuencias VT. Una consola que no las tiene manda sus propios códigos, que se traducen acá: el resto del kit ve las mismas
teclas en todos los sistemas."""

import codecs
import os
import re
import signal
import sys
import threading
import time

# Cuánto se espera el resto de una secuencia antes de tomarla como un Esc solo.
ESCAPE_TIMEOUT_MS = 50
READ_MAXIMUM_BYTES = 64
POLL_INTERVAL_SECONDS = 0.02
IDLE_TIMEOUT_SECONDS = 0.1
STOP_TIMEOUT_SECONDS = 0.5
WINDOWS_STANDARD_INPUT_HANDLE = -10
WINDOWS_ENABLE_PROCESSED_INPUT = 0x0001
# Con la entrada por renglones, la consola se queda con Ctrl+S y congela la salida.
WINDOWS_ENABLE_LINE_INPUT, WINDOWS_ENABLE_ECHO_INPUT = 0x0002, 0x0004
WINDOWS_ENABLE_VIRTUAL_TERMINAL_INPUT = 0x0200
# `msvcrt.getwch` entrega las teclas especiales como un prefijo y un código.
WINDOWS_EXTENDED_PREFIXES = ("\x00", "\xe0")
WINDOWS_SEQUENCES = {
    "H": "\x1b[A", "P": "\x1b[B", "M": "\x1b[C", "K": "\x1b[D", "G": "\x1b[H", "O": "\x1b[F",
    "I": "\x1b[5~", "Q": "\x1b[6~", "R": "\x1b[2~", "S": "\x1b[3~",
    ";": "\x1bOP", "<": "\x1bOQ", "=": "\x1bOR", ">": "\x1bOS", "?": "\x1b[15~",
    "U": "\x1b[1;2Q", "W": "\x1b[1;2S", "_": "\x1b[1;5Q", "a": "\x1b[1;5S",
    "w": "\x1b[1;5H", "\x0e": "\x1b\x7f",
}
# La consola clásica de Windows cruza Backspace (`^H`) con Ctrl+Backspace (`DEL`).
WINDOWS_CONSOLE_KEYS = {"\b": "\x7f", "\x7f": "\b", "\x1b\b": "\x1b\x7f"}
# Las teclas que borran. Backspace manda `DEL` y Ctrl+Backspace, `^H`: una terminal configurada para mandar `^H` con
# Backspace borra de a una palabra. ⌘⌫ llega como `^U` y Ctrl+Inicio es su equivalente en Windows.
EDITING_SEQUENCES = {
    "backspace": ("\x7f",),
    "deleteWord": ("\x17", "\x1b\x7f", "\x1b\b", "\b"),
    "clearLine": ("\x15", "\x1b[1;5H", "\x1b[1;5~"),
}


def editing_labels(platform):
    """Las teclas que borran una palabra y la línea, con el nombre que llevan en cada sistema."""
    if platform == "darwin":
        return {"deleteWord": "⌥⌫/Ctrl+W", "clearLine": "⌘⌫/Ctrl+U"}
    return {"deleteWord": "Ctrl+⌫/Alt+⌫/Ctrl+W", "clearLine": "Ctrl+Inicio/Ctrl+U" if platform == "win32" else "Ctrl+U"}


# Respuesta de la terminal (OSC), F de la consola de Linux, CSI, SS3, Alt+tecla, Esc suelto o un carácter.
_SEQUENCE = re.compile(r"\x1b\]\d[^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[\[[A-E]|\x1b\[[0-9;?<]*[@-~]|\x1bO[0-9;]*[A-Za-z]|\x1b[^\x1b\[O]|\x1b|[^\x1b]")
_INCOMPLETE_AT_END = re.compile(r"\x1b(?:\](?:\d[^\x07\x1b]*\x1b?)?|\[\[?|\[[0-9;?<]+|O[0-9;]*)?\Z")


def split_sequences(data, flush=False):
    """Separa un bloque en secuencias. Lo que al final puede estar cortado vuelve como resto. Con `flush` sale entero,
    como una sola tecla: después de esperar, un Esc solo es Esc."""
    incomplete = _INCOMPLETE_AT_END.search(data)
    rest = incomplete.group(0) if incomplete else ""
    sequences = _SEQUENCE.findall(data[:len(data) - len(rest)])
    return ([*sequences, rest], "") if flush and rest else (sequences, rest)


def windows_sequence(prefix, code):
    """La secuencia VT de una tecla especial de `msvcrt`, o `None` si no tiene."""
    return WINDOWS_SEQUENCES.get(code) if prefix in WINDOWS_EXTENDED_PREFIXES else None


def console_sequence(sequence):
    """La secuencia que mandaría una terminal VT por esa tecla de la consola clásica de Windows."""
    return WINDOWS_CONSOLE_KEYS.get(sequence, sequence)


def _windows_console_mode(new_mode=None):
    """Lee el modo de la consola de entrada y, si se pasa `new_mode`, lo cambia. Devuelve el modo anterior o `None`."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(WINDOWS_STANDARD_INPUT_HANDLE)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        if new_mode is not None:
            if not kernel32.SetConsoleMode(handle, new_mode):
                return None
        return mode.value
    except (AttributeError, OSError):
        return None


def _enter_raw_mode(descriptor, keep_signals):
    """El modo crudo de libuv, que usa Node. Devuelve el anterior para restaurarlo."""
    import termios

    previous = termios.tcgetattr(descriptor)
    mode = termios.tcgetattr(descriptor)
    mode[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
    mode[1] |= termios.ONLCR
    mode[2] |= termios.CS8
    mode[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN)
    # Con las señales, Ctrl+C corta también un subproceso o una espera del hilo principal. Si el proceso heredó SIGINT
    # ignorada (lo lanzó un script en segundo plano), la señal no llegaría nunca: se lee como tecla.
    if keep_signals and signal.getsignal(signal.SIGINT) is not signal.SIG_IGN:
        mode[3] |= termios.ISIG
        # SIGINT puede vaciar la cola en medio de una escritura DEC 2026.
        mode[3] |= getattr(termios, "NOFLSH", 0)
    else:
        mode[3] &= ~termios.ISIG
    mode[6][termios.VMIN] = 1
    mode[6][termios.VTIME] = 0
    # TCSANOW conserva lo que ya se tecleó.
    termios.tcsetattr(descriptor, termios.TCSANOW, mode)
    return previous


class SequenceReader:
    """`start()` toma el teclado y cada secuencia llega a `on_sequence` desde el hilo lector."""

    def __init__(self, on_sequence, on_end=lambda: None, input_stream=None, escape_timeout_ms=ESCAPE_TIMEOUT_MS, keep_signals=False):
        self.on_start = lambda: None  # consultas a la terminal: sin el modo crudo, la respuesta se vería en pantalla
        self.on_sequence, self.on_end = on_sequence, on_end
        self.input_stream = input_stream or sys.stdin
        self.escape_timeout_ms, self.keep_signals = escape_timeout_ms, keep_signals
        self._pending = ""
        self._timer = None
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._previous_mode = None
        self._previous_windows_mode = None
        self._sends_vt = False

    @property
    def active(self):
        return self._thread is not None

    def _receive(self, chunk, flush=False):
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            sequences, self._pending = split_sequences(self._pending + chunk, flush)
        for sequence in sequences:
            if self._stop.is_set():
                return
            self.on_sequence(sequence)

    def feed(self, chunk):
        """Entrega un bloque ya leído. Para las pruebas y para quien lee stdin por su cuenta."""
        self._receive(str(chunk))
        with self._lock:
            if self._pending:
                self._timer = threading.Timer(self.escape_timeout_ms / 1000, self._receive, ("", True))
                self._timer.daemon = True
                self._timer.start()

    def start(self):
        if self._thread is not None:
            return
        if sys.platform == "win32":
            current = _windows_console_mode()
            if current is not None:
                raw = current & ~(WINDOWS_ENABLE_PROCESSED_INPUT | WINDOWS_ENABLE_LINE_INPUT | WINDOWS_ENABLE_ECHO_INPUT)
                self._previous_windows_mode = _windows_console_mode(raw | WINDOWS_ENABLE_VIRTUAL_TERMINAL_INPUT)
                self._sends_vt = self._previous_windows_mode is not None
                if not self._sends_vt:
                    self._previous_windows_mode = _windows_console_mode(raw)
        else:
            self._previous_mode = _enter_raw_mode(self.input_stream.fileno(), self.keep_signals)
        self._stop.clear()
        self._thread = threading.Thread(target=self._read_windows if sys.platform == "win32" else self._read_posix, name="terminal-keyboard", daemon=True)
        self._thread.start()
        self.on_start()

    def stop(self):
        """Restaura el modo anterior. Se puede llamar varias veces y desde una tecla."""
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._pending = ""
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

    def _read_posix(self):
        import select

        descriptor = self.input_stream.fileno()
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([descriptor], [], [], self.escape_timeout_ms / 1000 if self._pending else IDLE_TIMEOUT_SECONDS)
                chunk = os.read(descriptor, READ_MAXIMUM_BYTES) if ready else None
            except (OSError, ValueError):
                return
            if chunk == b"":
                self.on_end()
                return
            if chunk is not None:
                self._receive(decoder.decode(chunk))
            elif self._pending:
                self._receive("", flush=True)

    def _read_windows(self):
        import msvcrt

        waited = 0.0
        while not self._stop.is_set():
            if not msvcrt.kbhit():
                time.sleep(POLL_INTERVAL_SECONDS)
                waited += POLL_INTERVAL_SECONDS
                if self._pending and waited * 1000 >= self.escape_timeout_ms:
                    self._receive("", flush=True)
                continue
            waited = 0.0
            character = msvcrt.getwch()
            if self._sends_vt:
                self._receive(character)
                continue
            is_extended = character in WINDOWS_EXTENDED_PREFIXES
            sequence = windows_sequence(character, msvcrt.getwch()) if is_extended else console_sequence(character)
            if sequence and not self._stop.is_set():
                self.on_sequence(sequence)
