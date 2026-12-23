"""Corre un comando en una pseudoconsola que tarda en leer y escribe en stdout un JSON con el estado y toda la salida.
Lo usa tests/launcher.test.mjs junto con slow-terminal.mjs.

Uso: slow-reader-pty-driver.py <comando> [argumentos...]

Solo POSIX. Python 3.9 o más nuevo.
"""

import fcntl
import json
import os
import struct
import subprocess
import sys
import termios
import time

COLUMNS, ROWS = 100, 40
# Alcanza para que el comando llene la terminal y es menos que el tope con el que se rinde.
READ_DELAY_SECONDS = 0.6
CLEARED_VARIABLES = ("NO_COLOR", "CI", "FORCE_COLOR", "CLAUDECODE", "AI_AGENT", "CODEX_SESSION_ID", "CODEX_THREAD_ID", "HERMES_AGENT")


def main():
    leader, follower = os.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLUMNS, 0, 0))
    environment = {key: value for key, value in os.environ.items() if key not in CLEARED_VARIABLES}
    environment.update(COLORTERM="truecolor", TERM="xterm-256color", TOOL_AGENT="0", GALLERY_AGENT="0")
    process = subprocess.Popen(sys.argv[1:], stdin=follower, stdout=follower, stderr=follower, env=environment,
                               start_new_session=True)
    os.close(follower)
    time.sleep(READ_DELAY_SECONDS)
    output = b""
    while True:
        try:
            chunk = os.read(leader, 65536)
        except OSError:  # EIO en Linux: el hijo cerró la pseudoconsola
            break
        if not chunk:
            break
        output += chunk
    os.close(leader)
    print(json.dumps({"status": process.wait(), "output": output.decode("utf-8", "replace")}))


if __name__ == "__main__":
    main()
