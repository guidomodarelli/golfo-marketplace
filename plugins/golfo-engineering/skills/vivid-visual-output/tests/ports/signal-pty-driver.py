"""Corre un comando en una pseudoconsola real, espera a que dibuje su primera pregunta, le manda una señal de verdad
(no la tecla Ctrl+C) y escribe en stdout un JSON con lo que quedó: el estado de salida, si la terminal volvió al modo
con eco y por líneas, y si el cursor quedó visible. Lo usa tests/launcher.test.mjs para las demos de Node y Python.

Uso: signal-pty-driver.py <SIGINT|SIGTERM> <texto que espera> <comando> [argumentos...]

Solo POSIX (usa pty y termios). Python 3.9 o más nuevo.
"""

import fcntl
import json
import os
import pty
import select
import signal
import struct
import subprocess
import sys
import termios
import time

COLUMNS, ROWS = 100, 30
WAIT_SECONDS = 15
SHOW_CURSOR = b"\x1b[?25h"
HIDE_CURSOR = b"\x1b[?25l"


def read_available(leader, seconds):
    """Lo que el hijo escribió durante `seconds` segundos, o hasta que cerró la pseudoconsola. Con tope de tiempo y no
    hasta que se calle: el encabezado animado escribe sin parar."""
    chunks = []
    deadline = time.monotonic() + seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([leader], [], [], remaining)[0]:
            break
        try:
            chunk = os.read(leader, 65536)
        except OSError:  # EIO en Linux: el hijo cerró la pseudoconsola
            break
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


def main():
    signal_name, expected_text, command = sys.argv[1], sys.argv[2].encode("utf-8"), sys.argv[3:]
    leader, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
    environment = {key: value for key, value in os.environ.items() if key not in ("NO_COLOR", "CI", "FORCE_COLOR")}
    environment.update({"COLORTERM": "truecolor", "TERM": "xterm-256color", "TOOL_AGENT": "0"})
    for name in ("CLAUDECODE", "AI_AGENT", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "HERMES_AGENT"):
        environment.pop(name, None)
    process = subprocess.Popen(command, stdin=follower, stdout=follower, stderr=follower, env=environment,
                               start_new_session=True)
    output = b""
    deadline = time.monotonic() + WAIT_SECONDS
    while expected_text not in output and time.monotonic() < deadline and process.poll() is None:
        output += read_available(leader, 0.2)
    reached = expected_text in output
    process.send_signal(getattr(signal, signal_name))
    # El último cuadro puede superar la capacidad de la PTY. Leer hasta que termine el hijo.
    deadline = time.monotonic() + WAIT_SECONDS
    while process.poll() is None and time.monotonic() < deadline:
        output += read_available(leader, 0.05)
    try:
        status = process.wait(timeout=0)
    except subprocess.TimeoutExpired:
        process.kill()
        status = process.wait()
    output += read_available(leader, 0.3)
    attributes = termios.tcgetattr(follower)
    local_flags = attributes[3]
    os.close(follower)
    os.close(leader)
    print(json.dumps({
        "reached": reached,
        "status": status,
        "echo": bool(local_flags & termios.ECHO),
        "canonical": bool(local_flags & termios.ICANON),
        "cursorVisible": output.rfind(SHOW_CURSOR) > output.rfind(HIDE_CURSOR),
    }))


if __name__ == "__main__":
    main()
