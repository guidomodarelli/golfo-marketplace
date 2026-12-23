"""Mide un texto en la terminal donde corre el auditor: lo escribe y pregunta dónde quedó el cursor.

La pseudoconsola de `pty_harness.py` no sirve para esto: su emulador usa las tablas que se quieren comprobar."""

from contextlib import contextmanager
import os
import re
import sys
import time
import unicodedata

from cells import glyph_width, glyphs, width
from pty_harness import CURSOR_POSITION_REQUEST, strip_ansi

CURSOR_POSITION = re.compile(r"\x1b\[\d+;(\d+)R")
CLEAR_LINE = "\r\x1b[2K"
ANSWER_TIMEOUT = 1.0
# Ningún tramo llega al borde, donde el cursor no avanza: ahí un glifo de más no se notaría.
CHUNK_CELLS, EDGE_CELLS, WIDEST_GLYPH = 20, 2, 2


class PosixTerminal:
    """`/dev/tty`: funciona aunque stdin, stdout y stderr vayan a un archivo."""

    def __enter__(self):
        import termios

        self.descriptor = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
        try:
            # En segundo plano, cambiar el modo de la terminal detendría el proceso.
            if os.tcgetpgrp(self.descriptor) != os.getpgrp():
                raise OSError("el auditor corre en segundo plano")
            self.modes = termios.tcgetattr(self.descriptor)
            quiet = termios.tcgetattr(self.descriptor)
            quiet[3] &= ~(termios.ICANON | termios.ECHO)
            termios.tcsetattr(self.descriptor, termios.TCSANOW, quiet)
        except (OSError, termios.error) as error:
            os.close(self.descriptor)
            raise OSError(str(error)) from error
        return self

    def __exit__(self, *_):
        import termios

        # Descarta una respuesta que llegó tarde: el shell la leería como si se hubiera tecleado.
        termios.tcsetattr(self.descriptor, termios.TCSAFLUSH, self.modes)
        os.close(self.descriptor)

    def columns(self):
        return os.get_terminal_size(self.descriptor).columns

    def write(self, text):
        data = text.encode("utf-8")
        while data:
            data = data[os.write(self.descriptor, data):]

    def read(self, timeout):
        import select

        ready, _, _ = select.select([self.descriptor], [], [], timeout)
        return os.read(self.descriptor, 1024).decode("utf-8", "ignore") if ready else ""


class WindowsTerminal:
    """La consola del proceso (`CONIN$` y `CONOUT$`), aunque los streams estén redirigidos."""

    READ_WRITE, SHARE_READ_WRITE, OPEN_EXISTING = 0xC0000000, 3, 3
    # Ctrl+C sigue cortando; sin eco ni espera de Enter, y con las respuestas de la terminal como texto.
    INPUT_MODE, OUTPUT_MODE = 0x0001 | 0x0200, 0x0001 | 0x0002 | 0x0004
    KEY_EVENT = 1

    def __enter__(self):
        import ctypes
        from ctypes import wintypes

        class KeyEvent(ctypes.Structure):
            _fields_ = [("down", wintypes.BOOL), ("repeat", wintypes.WORD), ("key", wintypes.WORD), ("scan", wintypes.WORD),
                        ("character", wintypes.WCHAR), ("modifiers", wintypes.DWORD)]

        class InputRecord(ctypes.Structure):
            _fields_ = [("type", wintypes.WORD), ("event", KeyEvent)]

        self.record, self.count, self.reference = InputRecord, wintypes.DWORD, ctypes.byref
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateFileW.restype = wintypes.HANDLE
        self.kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        for name in ("GetConsoleMode", "SetConsoleMode", "WaitForSingleObject", "WriteConsoleW", "ReadConsoleInputW", "FlushConsoleInputBuffer", "CloseHandle"):
            getattr(self.kernel, name).argtypes = {
                "GetConsoleMode": [wintypes.HANDLE, wintypes.LPVOID], "SetConsoleMode": [wintypes.HANDLE, wintypes.DWORD],
                "WaitForSingleObject": [wintypes.HANDLE, wintypes.DWORD],
                "WriteConsoleW": [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID],
                "ReadConsoleInputW": [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID],
            }.get(name, [wintypes.HANDLE])
        self.handles, self.modes = [], []
        for name, mode in (("CONIN$", self.INPUT_MODE), ("CONOUT$", self.OUTPUT_MODE)):
            handle = self.kernel.CreateFileW(name, self.READ_WRITE, self.SHARE_READ_WRITE, None, self.OPEN_EXISTING, 0, None)
            previous = wintypes.DWORD()
            if not self.kernel.GetConsoleMode(handle, ctypes.byref(previous)):
                self.__exit__()
                raise OSError("el proceso no tiene una consola")
            self.handles.append(handle)
            self.modes.append(previous.value)
            self.kernel.SetConsoleMode(handle, mode)
        return self

    def __exit__(self, *_):
        if self.handles:
            self.kernel.FlushConsoleInputBuffer(self.handles[0])
        for handle, mode in zip(self.handles, self.modes):
            self.kernel.SetConsoleMode(handle, mode)
            self.kernel.CloseHandle(handle)

    def columns(self):
        descriptor = os.open("CONOUT$", os.O_RDWR)
        try:
            return os.get_terminal_size(descriptor).columns
        finally:
            os.close(descriptor)

    def write(self, text):
        self.kernel.WriteConsoleW(self.handles[1], text, len(text.encode("utf-16-le")) // 2, self.reference(self.count()), None)

    def read(self, timeout):
        if self.kernel.WaitForSingleObject(self.handles[0], int(timeout * 1000)):
            return ""
        record, count = self.record(), self.count()
        self.kernel.ReadConsoleInputW(self.handles[0], self.reference(record), 1, self.reference(count))
        is_text = record.type == self.KEY_EVENT and record.event.down
        return record.event.character.replace("\0", "") if is_text else ""


@contextmanager
def real_terminal():
    """La terminal del auditor, o `None` si corre sin una (un agente, la CI)."""
    try:
        terminal = (WindowsTerminal if sys.platform == "win32" else PosixTerminal)().__enter__()
    except OSError:
        yield None
        return
    try:
        yield terminal
    finally:
        try:
            terminal.write(CLEAR_LINE)
        finally:
            terminal.__exit__(None, None, None)


def measure(terminal, text):
    """Las celdas que avanzó el cursor al escribir `text`, o `None` si la terminal no contesta."""
    terminal.write(CLEAR_LINE + text + CURSOR_POSITION_REQUEST)
    answer, deadline = "", time.monotonic() + ANSWER_TIMEOUT
    while (left := deadline - time.monotonic()) > 0:
        answer += terminal.read(left)
        if match := CURSOR_POSITION.search(answer):
            return int(match[1]) - 1
    return None


def chunks(line, limit):
    """El renglón en tramos de hasta `limit` celdas, sin partir un glifo. Solo los que tienen algo más que ASCII."""
    found, current = [], []
    for glyph in glyphs(line):
        if sum(map(glyph_width, current)) + glyph_width(glyph) > limit:
            found.append(current)
            current = []
        current.append(glyph)
    return ["".join(part) for part in (*found, current) if not "".join(part).isascii()]


def describe(text, real):
    """Los puntos de código y no el dibujo: el informe se lee en la misma terminal que lo muestra mal."""
    return f"{' '.join(f'U+{ord(character):04X}' for character in text)} ocupa {real} y se calcularon {width(text)}"


def difference(terminal, chunk, real):
    """El primer glifo que mide distinto solo. Si cada uno mide bien, el problema es la combinación."""
    for glyph in dict.fromkeys(glyphs(chunk)):
        if not glyph.isascii():
            alone = measure(terminal, glyph)
            if alone is not None and alone != glyph_width(glyph):
                return describe(glyph, alone)
    return f"un tramo ocupa {real} y se calcularon {width(chunk)}"


def inspect_width(report, text):
    """`text` es lo que imprimió el CLI. Sin algo ancho o sin una terminal que conteste no hay nada que aprobar."""
    # Un control suelto movería el cursor. Las uniones y selectores de los emojis no son controles.
    lines = ["".join(character for character in line if unicodedata.category(character) != "Cc") for line in strip_ansi(text).split("\n")]
    if all(line.isascii() for line in lines):
        return
    with real_terminal() as terminal:
        if terminal is None:
            return
        # Una terminal que no informa su ancho contesta 0.
        limit = min(CHUNK_CELLS, (terminal.columns() or CHUNK_CELLS + EDGE_CELLS) - EDGE_CELLS)
        if limit < WIDEST_GLYPH:
            return
        for row, chunk in ((row, chunk) for row, line in enumerate(lines, 1) for chunk in chunks(line, limit)):
            real = measure(terminal, chunk)
            if real is None:
                return
            is_equal = real == width(chunk)
            if is_equal and not any(glyph_width(glyph) == 2 for glyph in glyphs(chunk)):
                continue  # una tilde o un ✓ bien medidos no prueban los anchos
            report.check("VIS068", is_equal, "terminal real", row, None if is_equal else difference(terminal, chunk, real))
