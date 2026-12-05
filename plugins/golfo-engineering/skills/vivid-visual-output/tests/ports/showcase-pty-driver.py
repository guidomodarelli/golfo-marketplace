"""Recorre la vidriera (scripts/terminal/showcase.*) en una pseudoconsola real, con teclas de verdad: responde cada
pregunta, pasa por los errores de validación (nombre sin apellido, mail sin @, filtro sin resultados, checklist vacía)
y confirma. Escribe en stdout un JSON con el estado de salida, el texto visible (sin escapes) y el resultado final
(desde el recuadro). Lo usa tests/showcase.test.mjs para la versión de Node y la de Python.

Uso: showcase-pty-driver.py <comando> [argumentos...]

Solo POSIX (usa pty y termios). Python 3.9 o más nuevo.
"""

import fcntl
import json
import os
import pty
import re
import select
import struct
import subprocess
import sys
import termios
import time

COLUMNS, ROWS = 100, 40
FIRST_DRAW_SECONDS = 1.5
KEY_PAUSE_SECONDS = 0.3
FINAL_SECONDS = 2
EXIT_TIMEOUT_SECONDS = 15
ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# Cada tecla o grupo de teclas, en orden: nombre sin apellido y Enter (error), apellido; mail sin @ (error), dominio;
# rol: flecha abajo (lector); país: «xyz» sin resultados, borrar, «ur» (Uruguay); checklist: bajar a SMS, marcarlo,
# «a» dos veces (todos y ninguno), Enter vacío (error), marcar SMS y confirmar; confirmación con «s».
KEYS = [
    "Lucía", "\r", " Fernández", "\r",
    "lucia", "\r", "@ejemplo.com", "\r",
    "\x1b[B", "\r",
    "xyz", "\x7f\x7f\x7f", "ur", "\r",
    "\x1b[B\x1b[B", " ", "a", "a", "\r", " ", "\r",
    "s",
]


def read_for(leader, seconds):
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
    command = sys.argv[1:]
    leader, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
    environment = {key: value for key, value in os.environ.items() if key not in ("NO_COLOR", "CI", "FORCE_COLOR")}
    environment.update({"COLORTERM": "truecolor", "TERM": "xterm-256color", "TOOL_AGENT": "0"})
    for name in ("CLAUDECODE", "AI_AGENT", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "HERMES_AGENT"):
        environment.pop(name, None)
    process = subprocess.Popen(command, stdin=follower, stdout=follower, stderr=follower, env=environment,
                               start_new_session=True)
    output = read_for(leader, FIRST_DRAW_SECONDS)
    for keys in KEYS:
        os.write(leader, keys.encode("utf-8"))
        output += read_for(leader, KEY_PAUSE_SECONDS)
    output += read_for(leader, FINAL_SECONDS)
    try:
        status = process.wait(timeout=EXIT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        status = process.wait()
    output += read_for(leader, 0.3)
    os.close(follower)
    os.close(leader)
    visible = ANSI_ESCAPE.sub("", output.decode("utf-8", "replace"))
    print(json.dumps({"status": status, "visible": visible, "result": visible[visible.rfind("╭"):]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
