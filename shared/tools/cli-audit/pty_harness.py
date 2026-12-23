"""Corre un programa en una pseudoconsola real y lo maneja con teclas.

POSIX usa `pty` de la biblioteca estándar; Windows, una ConPTY con `pywinpty` (`pip install pywinpty`). Sin
`pywinpty` en Windows, `PTY_UNAVAILABLE_REASON` dice por qué y los tests de PTY se saltean.
"""

import copy
import os
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

PTY_UNAVAILABLE_REASON = None
if sys.platform == "win32":
    try:
        import winpty  # type: ignore
    except ImportError:  # pragma: no cover - depende de la máquina
        PTY_UNAVAILABLE_REASON = "falta pywinpty (pip install pywinpty) para la ConPTY de Windows"
else:
    import pty  # noqa: F401
    import select

# La ConPTY de Windows junta stdout y stderr en la pantalla.
SEPARATES_STDOUT = sys.platform != "win32"
# Los manda la ConPTY y no el programa: consultas al abrirse, avisos de foco y teclas como eventos de Windows.
HOST_MODES = re.compile(r"\A(?:\x1b\[1t)?(?:\x1b\[c)?|\x1b\[\?(?:1004|9001)[hl]")
DEFAULT_ROWS = 40
DEFAULT_COLUMNS = 100
DEFAULT_TIMEOUT_SECONDS = 10.0
READ_CHUNK_BYTES = 4096
ANSI_PATTERN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[78]|\x1b\][^\x07]*\x07|\x1b[()][0-9A-B]")

KEYS = {
    "shift_left": "\x1b[1;2D", "shift_right": "\x1b[1;2C",
    "left": "\x1b[D", "right": "\x1b[C",
    "up": "\x1b[A",
    "down": "\x1b[B",
    "enter": "\r",
    "escape": "\x1b",
    "backspace": "\x7f",
    "space": " ",
    "home": "\x1b[H", "end": "\x1b[F", "page_up": "\x1b[5~", "page_down": "\x1b[6~",
    "f3": "\x1bOR", "f4": "\x1bOS", "f5": "\x1b[15~",
    "ctrl_f2": "\x1b[1;5Q", "ctrl_f4": "\x1b[1;5S", "shift_f4": "\x1b[1;2S", "shift_f2": "\x1b[1;2Q",
    "f1": "\x1bOP",
    "f2": "\x1bOQ",
    "tab": "\t", "delete": "\x1b[3~",
    "ctrl_a": "\x01", "ctrl_c": "\x03", "ctrl_r": "\x12", "ctrl_s": "\x13", "ctrl_u": "\x15", "ctrl_w": "\x17",
}


def strip_ansi(text: str) -> str:
    return ANSI_PATTERN.sub("", text)


SCREEN_TOKEN = re.compile(r"\x1b\[([0-9;?]*)([ -/]*)([@-~])|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[78=>]|\x1b[()][0-9A-B]|\x1b|[\s\S]")


class ColoredCell(str):
    """El estilo pertenece a la celda y se desplaza o borra junto con su contenido. `style` es (texto, fondo, negrita)."""

    faint = underline = inverse = False
    style = (None, None, False)


UNFINISHED_SEQUENCE = re.compile(r"(?:\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b]*|[()])?)?\Z")


class ScreenEmulator:
    """Lo que una terminal de `rows` x `columns` muestra al final, con el scrollback arriba. Entiende lo que
    mandan los prompts y lo que agrega una ConPTY: movimientos de cursor, borrados, scroll y OSC (se ignoran)."""

    def __init__(self, rows: int = DEFAULT_ROWS, columns: int = DEFAULT_COLUMNS):
        self.rows, self.columns = rows, columns
        self.scrollback = []
        self.screen = [[" "] * columns for _ in range(rows)]
        self.row = self.column = 0
        self.saved = (0, 0)
        self.foreground = self.background = None
        self.bold = self.faint = self.underline = self.inverse = False

    def _line_feed(self) -> None:
        if self.row == self.rows - 1:
            self.scrollback.append("".join(self.screen.pop(0)).rstrip())
            self.screen.append([" "] * self.columns)
        else:
            self.row += 1

    def _put(self, character: str) -> None:
        if self.column >= self.columns:
            self.column = 0
            self._line_feed()
        if self.foreground or self.background or self.bold or self.faint or self.underline or self.inverse:
            character = ColoredCell(character)
            character.faint, character.underline, character.inverse = self.faint, self.underline, self.inverse
            character.style = (self.foreground, self.background, self.bold)
        self.screen[self.row][self.column] = character
        self.column += 1

    def _clear(self, row: int, start: int, end: int) -> None:
        for column in range(max(0, start), min(self.columns, end)):
            self.screen[row][column] = " "

    def feed(self, data: str) -> "ScreenEmulator":
        for match in SCREEN_TOKEN.finditer(data):
            token = match.group(0)
            if match.group(3):
                self._csi(match.group(1), match.group(3))
            elif token == "\x1b7":
                self.saved = (self.row, self.column)
            elif token == "\x1b8":
                self.row, self.column = self.saved
            elif token.startswith("\x1b"):
                continue
            elif token == "\r":
                self.column = 0
            elif token == "\n":
                self._line_feed()
            elif token == "\b":
                self.column = max(0, self.column - 1)
            elif token in ("\x07", "\x00"):
                continue
            else:
                self._put(token)
        return self

    def _csi(self, parameters: str, final: str) -> None:
        if parameters.startswith("?"):
            return
        numbers = [int(part) if part else 0 for part in parameters.split(";")] if parameters else []
        first = numbers[0] if numbers else 0
        count = max(1, first)
        if final == "m":
            codes = iter(numbers or [0])
            for code in codes:
                if code == 0:
                    self.foreground = self.background = None
                    self.bold = self.faint = self.underline = self.inverse = False
                elif code == 2:
                    self.faint = True
                elif code in (1, 22):
                    self.bold = code == 1
                    self.faint = self.faint and code == 1
                elif code in (4, 24):
                    self.underline = code == 4
                elif code in (7, 27):
                    self.inverse = code == 7
                elif code == 39 or 30 <= code <= 37 or 90 <= code <= 97:
                    self.foreground = None if code == 39 else code
                elif code == 49 or 40 <= code <= 47 or 100 <= code <= 107:
                    self.background = None if code == 49 else code
                elif code in (38, 48, 58):
                    # Los canales RGB, incluido el cero, son datos y no instrucciones SGR.
                    mode = next(codes, None)
                    color = tuple(next(codes, None) for _ in range({2: 3, 5: 1}.get(mode, 0)))
                    if code == 38:
                        self.foreground = color
                    elif code == 48:
                        self.background = color
        elif final == "A":
            self.row = max(0, self.row - count)
        elif final == "B":
            self.row = min(self.rows - 1, self.row + count)
        elif final == "C":
            self.column = min(self.columns - 1, self.column + count)
        elif final == "D":
            self.column = max(0, self.column - count)
        elif final == "E":
            self.row, self.column = min(self.rows - 1, self.row + count), 0
        elif final == "F":
            self.row, self.column = max(0, self.row - count), 0
        elif final == "G":
            self.column = min(self.columns - 1, count - 1)
        elif final in ("H", "f"):
            row = numbers[0] if numbers else 1
            column = numbers[1] if len(numbers) > 1 else 1
            self.row, self.column = min(self.rows - 1, max(1, row) - 1), min(self.columns - 1, max(1, column) - 1)
        elif final == "J":
            if first == 0:
                self._clear(self.row, self.column, self.columns)
                for row in range(self.row + 1, self.rows):
                    self._clear(row, 0, self.columns)
            elif first == 1:
                for row in range(0, self.row):
                    self._clear(row, 0, self.columns)
                self._clear(self.row, 0, self.column + 1)
            else:
                for row in range(self.rows):
                    self._clear(row, 0, self.columns)
        elif final == "K":
            if first == 0:
                self._clear(self.row, self.column, self.columns)
            elif first == 1:
                self._clear(self.row, 0, self.column + 1)
            else:
                self._clear(self.row, 0, self.columns)
        elif final == "X":
            self._clear(self.row, self.column, self.column + count)
        elif final == "P":
            line = self.screen[self.row]
            del line[self.column:self.column + count]
            line.extend([" "] * (self.columns - len(line)))
        elif final == "@":
            line = self.screen[self.row]
            for _ in range(count):
                line.insert(self.column, " ")
            del line[self.columns:]
        elif final == "L":
            for _ in range(count):
                self.screen.insert(self.row, [" "] * self.columns)
                self.screen.pop()
        elif final == "M":
            for _ in range(count):
                self.screen.pop(self.row)
                self.screen.append([" "] * self.columns)
        elif final == "S":
            for _ in range(count):
                self.scrollback.append("".join(self.screen.pop(0)).rstrip())
                self.screen.append([" "] * self.columns)

    def viewport(self):
        """Pantalla vigente, sin filas anteriores a la ventana."""
        return "\n".join("".join(row).rstrip() for row in self.screen)

    def colored(self, row, column):
        """Si la celda se distingue por color, atenuación o inverso. La negrita y el subrayado solos no son color."""
        cell = self.screen[row][column]
        return isinstance(cell, ColoredCell) and bool(cell.style[0] or cell.style[1] or cell.faint or cell.inverse)

    def lines(self):
        visible = self.scrollback + ["".join(row).rstrip() for row in self.screen]
        while visible and not visible[-1]:
            visible.pop()
        return visible

    def text(self) -> str:
        return "\n".join(self.lines())


@dataclass(frozen=True)
class InputMode:
    """Si Ctrl+S congela la salida, y todo lo que un programa puede dejar cambiado para el siguiente."""

    has_flow_control: bool
    settings: tuple


CURSOR_POSITION_REQUEST = "\x1b[6n"
RESIZE_REQUEST_SECONDS = 1.0
# Ctrl+Break no tiene un byte: la ConPTY lo recibe como evento de teclado (tecla; escaneo; carácter; apretada; Ctrl; veces).
CTRL_BREAK = "\x1b[3;70;3;1;8;1_"
# Una pausa más corta es a propósito (teclas pegadas o partidas) y no se alarga.
SETTLED_PAUSE_SECONDS = 0.1
# Con la máquina cargada, el programa puede no haber tenido turno en toda la pausa.
IDLE_LIMIT_SECONDS = 1.5
IDLE_POLL_SECONDS = 0.02
# Si estaba ocupado, cuántas muestras quietas alcanzan: juntan más que los 50 ms con los que se resuelve un Esc suelto.
# No tienen que ser seguidas, porque un encabezado animado nunca descansa tanto entre dos cuadros.
IDLE_SAMPLES = 4


def busy_processes(pid):
    """Si `pid` o un descendiente está usando o esperando el procesador. Sin `/proc` (macOS, Windows) no se sabe: `False`."""
    pending = [pid]
    while pending:
        tasks = Path("/proc", str(pending.pop()), "task")
        try:
            for task in list(tasks.iterdir()):
                if (task / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[0] in ("R", "D"):
                    return True
                pending += [int(child) for child in (task / "children").read_text(encoding="utf-8").split()]
        except (OSError, ValueError):
            continue  # terminó mientras se leía
    return False


class PtyProcess:
    """Proceso en una pseudoconsola: `send` manda teclas, `expect` espera texto visible y `wait` el exit code."""

    def __init__(self, command, env=None, cwd=None, rows=DEFAULT_ROWS, columns=DEFAULT_COLUMNS, stdout=None, ignores_interrupt=False):
        """`stdout` es un archivo abierto para `tool > archivo`; solo POSIX, porque la ConPTY no separa los streams.
        `ignores_interrupt` lanza el proceso con SIGINT ignorado, como lo hereda de un padre que lo ignora."""
        self.command = list(command)
        self.rows, self.columns = rows, columns
        self.output = ""
        self._emulated = None
        self._lock = threading.Lock()
        self._finished = threading.Event()
        self.exit_code = None
        self.initial_mode = None
        self._hanging_up = threading.Event()
        merged_env = dict(env if env is not None else os.environ)
        if sys.platform == "win32":
            import ctypes

            # Lanzado en segundo plano, el auditor hereda Ctrl+C ignorado y se lo pasaría al CLI.
            ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
            self._process = winpty.PtyProcess.spawn(
                [str(part) for part in self.command], dimensions=(rows, columns), env=merged_env, cwd=cwd
            )
            threading.Thread(target=self._drain_windows, daemon=True).start()
        else:
            import fcntl
            import struct
            import termios

            def prepare_child():
                # La pty tiene que ser la terminal de control, o `\x03` no se convierte en SIGINT.
                fcntl.ioctl(0, termios.TIOCSCTTY, 0)
                # Lanzado en segundo plano (`&`), el auditor hereda SIGINT ignorado y el CLI no podría recibir Ctrl+C.
                signal.signal(signal.SIGINT, signal.SIG_IGN if ignores_interrupt else signal.SIG_DFL)

            master, slave = os.openpty()
            # Al recibir Ctrl+C, la terminal descarta lo que todavía no se leyó: se perdería un aviso que el programa sí escribió.
            modes = termios.tcgetattr(slave)
            modes[3] |= termios.NOFLSH
            termios.tcsetattr(slave, termios.TCSANOW, modes)
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            self._master = master
            self.initial_mode = self.input_mode()
            self._process = subprocess.Popen(
                self.command, stdin=slave, stdout=slave if stdout is None else stdout, stderr=slave, env=merged_env, cwd=cwd,
                start_new_session=True, close_fds=True,
                preexec_fn=prepare_child,
            )
            os.close(slave)
            threading.Thread(target=self._drain_posix, daemon=True).start()

    def _append(self, text: str) -> None:
        with self._lock:
            self.output += text

    def _drain_windows(self) -> None:
        while True:
            try:
                chunk = self._process.read(READ_CHUNK_BYTES)
            except EOFError:
                break
            except Exception:  # pywinpty lanza al cerrarse la ConPTY
                break
            if chunk:
                self._append(chunk)
            elif not self._process.isalive():
                break
        self._finished.set()

    def _drain_posix(self) -> None:
        decoder_buffer = b""
        while True:
            try:
                ready, _, _ = select.select([self._master], [], [], 0.1)
                if self._hanging_up.is_set():
                    break
                if not ready:
                    if self._process.poll() is not None:
                        # Lo último que quedó en el buffer
                        ready, _, _ = select.select([self._master], [], [], 0.05)
                        if not ready:
                            break
                    continue
                chunk = os.read(self._master, READ_CHUNK_BYTES)
            except OSError:
                break
            if not chunk:
                break
            decoder_buffer += chunk
            try:
                text = decoder_buffer.decode("utf-8")
                decoder_buffer = b""
            except UnicodeDecodeError:
                continue
            self._append(text)
        self._finished.set()

    @property
    def session(self) -> int:
        """Identificador de la sesión POSIX: el proceso la abre, y sus hijos la heredan."""
        return self._process.pid

    @property
    def is_running(self) -> bool:
        return self._process.isalive() if sys.platform == "win32" else self._process.poll() is None

    @property
    def visible(self) -> str:
        return strip_ansi(self.raw)

    @property
    def raw(self) -> str:
        with self._lock:
            return HOST_MODES.sub("", self.output) if sys.platform == "win32" else self.output

    def snapshot(self) -> ScreenEmulator:
        """La pantalla de este momento. Interpreta solo la salida nueva: con muchas teclas, releer todo cada vez es lento."""
        raw, size = self.raw, (self.rows, self.columns)
        if self._emulated is None or self._emulated[0] != size:
            self._emulated = (size, ScreenEmulator(*size), 0)
        _, emulator, start = self._emulated
        # Una lectura puede cortar una secuencia por la mitad. Ese resto se interpreta en la próxima.
        end = len(raw) - len(UNFINISHED_SEQUENCE.search(raw, start)[0])
        emulator.feed(raw[start:end])
        self._emulated = (size, emulator, end)
        current = copy.copy(emulator)
        current.screen, current.scrollback = [row[:] for row in emulator.screen], emulator.scrollback[:]
        return current

    def screen(self) -> str:
        """Lo que la terminal muestra ahora, scrollback incluido."""
        return ScreenEmulator(self.rows, self.columns).feed(self.raw).text()

    def resize(self, *, rows: int, columns: int) -> None:
        """Cambia la ventana real de la pseudoconsola, incluido el aviso de resize al proceso."""
        requests = self.raw.count(CURSOR_POSITION_REQUEST)
        if sys.platform == "win32":
            self._process.setwinsize(rows, columns)
        else:
            import fcntl
            import struct
            import termios

            fcntl.ioctl(self._master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
        self.rows, self.columns = rows, columns
        # La ConPTY pide la posición y, si nadie le contesta, el programa se entera del cambio medio segundo después.
        if sys.platform == "win32" and self._wait_for_position_request(requests, RESIZE_REQUEST_SECONDS):
            self._answer_position()

    def _wait_for_position_request(self, previous: int, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while self.raw.count(CURSOR_POSITION_REQUEST) == previous:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.02)
        return True

    def _answer_position(self) -> None:
        """La terminal contesta por donde está el cursor al leer el pedido, no por lo que llegue después."""
        raw = self.raw
        screen = ScreenEmulator(self.rows, self.columns).feed(raw[:raw.rindex(CURSOR_POSITION_REQUEST)])
        self.send(f"\x1b[{screen.row + 1};{screen.column + 1}R")

    def input_mode(self):
        """El modo de entrada de la terminal, o `None` si el sistema no deja leerlo."""
        if sys.platform == "win32":
            return None
        import termios

        try:
            input_flags, output_flags, _, local_flags, _, _, characters = termios.tcgetattr(self._master)
        except termios.error:
            return None
        # `stty sane` cambia estas opciones sin que se note al escribir, y `NOFLSH` la pone este módulo.
        unnoticed_input = termios.BRKINT | termios.IMAXBEL
        unnoticed_local = termios.NOFLSH | getattr(termios, "PENDIN", 0)
        # `VMIN` y `VTIME` solo cuentan en modo crudo.
        control = tuple(character for index, character in enumerate(characters) if index not in (termios.VMIN, termios.VTIME))
        return InputMode(bool(input_flags & termios.IXON), (input_flags & ~unnoticed_input, output_flags, local_flags & ~unnoticed_local, control))

    def hang_up(self) -> None:
        """Cierra la terminal con el proceso vivo, como quien cierra la ventana (solo POSIX)."""
        self._hanging_up.set()
        self._finished.wait(2)
        os.close(self._master)
        self._master = None

    def terminate(self) -> None:
        """Manda SIGTERM (solo POSIX: en Windows no hay una señal equivalente que mandarle a la ConPTY)."""
        import signal as signal_module

        self._process.send_signal(signal_module.SIGTERM)

    def click(self, text: str, timeout: float = 5) -> None:
        """Clic izquierdo sobre la última aparición de `text`. Contesta la posición del cursor, como una terminal real."""
        screen = ScreenEmulator(self.rows, self.columns).feed(self.raw)
        row, line = next((row, line) for row, line in reversed(list(enumerate(screen.viewport().split("\n")))) if text in line)
        position = f"{line.index(text) + 1};{row + 1}"
        requests = self.raw.count(CURSOR_POSITION_REQUEST)
        self.send(f"\x1b[<0;{position}M", f"\x1b[<0;{position}m", pause=0.02)
        if not self._wait_for_position_request(requests, timeout):
            raise AssertionError(f"El clic sobre «{text}» no pidió la posición del cursor: el mouse no está activo.")
        self._answer_position()

    def send(self, *keys: str, pause: float = 0.12) -> None:
        """Manda cada tecla (nombre de `KEYS` o texto literal) con una pausa entre una y otra."""
        for key in keys:
            self._write(KEYS.get(key, key))
            self.settle(pause)

    def send_text(self, text: str, pause: float = 0.12) -> None:
        """Manda el texto tal cual en una sola escritura. `send` leería «end» o «space» como el nombre de una tecla."""
        self._write(text)
        self.settle(pause)

    def settle(self, pause: float) -> None:
        """Espera `pause` y, si el programa sigue ocupado, a que termine. Un tope corta con los que nunca descansan."""
        time.sleep(pause)
        if pause < SETTLED_PAUSE_SECONDS or sys.platform == "win32" or not self._is_busy():
            return
        deadline = time.monotonic() + IDLE_LIMIT_SECONDS
        idle_samples = 0
        while idle_samples < IDLE_SAMPLES and time.monotonic() < deadline:
            time.sleep(IDLE_POLL_SECONDS)
            idle_samples += not self._is_busy()

    def _is_busy(self) -> bool:
        """También cuenta como ocupado si queda salida sin leer: el programa puede estar esperando que se vacíe."""
        try:
            has_unread_output = bool(self._master is not None and select.select([self._master], [], [], 0)[0])
        except (OSError, ValueError):
            return False
        return self._process.poll() is None and (has_unread_output or busy_processes(self._process.pid))

    def _write(self, data: str) -> None:
        if sys.platform == "win32":
            self._process.write(data)
        else:
            os.write(self._master, data.encode("utf-8"))

    def send_break(self, pause: float = 0.12) -> None:
        """Ctrl+Break, que solo existe en Windows."""
        if sys.platform != "win32":
            raise OSError("Ctrl+Break solo existe en Windows")
        self.send_text(CTRL_BREAK, pause)

    def type_text(self, text: str, pause: float = 0.05) -> None:
        for character in text:
            self.send(character, pause=pause)

    def expect(self, needle: str, timeout: float = DEFAULT_TIMEOUT_SECONDS, after: int = 0) -> int:
        """Espera `needle` en el texto visible desde la posición `after`; devuelve dónde termina."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            visible = self.visible
            position = visible.find(needle, after)
            if position >= 0:
                return position + len(needle)
            time.sleep(0.05)
        raise AssertionError(f"No apareció {needle!r} en {timeout}s. Salida visible:\n{self.visible[-3000:]}")

    def wait(self, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> int:
        deadline = time.monotonic() + timeout
        if sys.platform == "win32":
            while self._process.isalive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if self._process.isalive():
                self._process.terminate(force=True)
                raise AssertionError(f"{self.command} no terminó en {timeout}s. Salida:\n{self.visible[-3000:]}")
            self._finished.wait(2)
            self.exit_code = self._process.exitstatus
        else:
            try:
                self.exit_code = self._process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self._process.kill()
                raise AssertionError(f"{self.command} no terminó en {timeout}s. Salida:\n{self.visible[-3000:]}")
            self._finished.wait(2)
        return self.exit_code

    def close(self) -> None:
        try:
            if sys.platform == "win32":
                if self._process.isalive():
                    self._process.terminate(force=True)
            else:
                if self._process.poll() is None:
                    self._process.kill()
                # Evitar que el lector que seguía en select consuma datos de otro descriptor reutilizado.
                self._process.wait()
                self._finished.wait(2)
                if self._master is not None:
                    os.close(self._master)
        except OSError:
            pass
