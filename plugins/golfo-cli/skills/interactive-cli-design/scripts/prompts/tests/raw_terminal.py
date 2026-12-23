"""La terminal sin eco ni renglones para las demos que no usan el kit, en POSIX y en Windows."""

from contextlib import contextmanager
import os
import sys

READ_BYTES = 1024
# Windows: teclas como secuencias VT en la entrada; escapes procesados y sin salto automático en la salida.
VT_INPUT, VT_OUTPUT = 0x0200, 0x0001 | 0x0004 | 0x0008
STANDARD_INPUT, STANDARD_ERROR = -10, -12


def _console(number):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    handle = wintypes.HANDLE(kernel32.GetStdHandle(number))
    mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        raise ctypes.WinError(ctypes.get_last_error())
    return kernel32, handle, mode.value


@contextmanager
def raw_terminal():
    """Deja la terminal en modo crudo y la devuelve como estaba."""
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8")
        consoles = [(*_console(STANDARD_INPUT), VT_INPUT), (*_console(STANDARD_ERROR), VT_OUTPUT)]
        try:
            for kernel32, handle, _, mode in consoles:
                kernel32.SetConsoleMode(handle, mode)
            yield
        finally:
            for kernel32, handle, previous, _ in consoles:
                kernel32.SetConsoleMode(handle, previous)
        return
    import termios
    import tty

    previous = termios.tcgetattr(sys.stdin)
    try:
        tty.setraw(sys.stdin)
        yield
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSANOW, previous)


def read_input():
    """Lo que se escribió, en bytes UTF-8. Puede traer varias teclas."""
    if sys.platform != "win32":
        return os.read(sys.stdin.fileno(), READ_BYTES)
    import ctypes
    from ctypes import wintypes

    kernel32, handle, _ = _console(STANDARD_INPUT)
    text, count = ctypes.create_unicode_buffer(READ_BYTES), wintypes.DWORD()
    if not kernel32.ReadConsoleW(handle, text, READ_BYTES, ctypes.byref(count), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return text[:count.value].encode("utf-8", "surrogatepass")
