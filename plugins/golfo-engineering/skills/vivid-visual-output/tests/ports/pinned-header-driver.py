"""Driver de paridad del encabezado fijo de Python (tests/launcher-parity.test.mjs). Lee de stdin un JSON con los pasos
de un escenario, los aplica sobre una terminal falsa con reloj falso y escribe en stdout, en UTF-8, todo lo que el
encabezado le escribió a la terminal. Los mismos pasos corren en Node, y las dos salidas tienen que coincidir byte a
byte.

Pasos: ["pin"], ["advance", ms], ["print", texto], ["live", [líneas]], ["resize", columnas, filas], ["switch", ±1],
["unpin"].

Python 3.9 o más nuevo.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts", "launcher"))

from effects import seeded_random  # noqa: E402
from pinned_header import MINIMUM_SCROLL_ROWS, create_pinned_header  # noqa: E402


class FakeTerminal:
    """Lo mínimo que el encabezado le pide a la terminal: tamaño, TTY de 24 bits y write."""

    is_tty = True

    def __init__(self, columns, rows):
        self.columns, self.rows, self.output = columns, rows, ""

    def get_color_depth(self, env=None):
        return 24

    def isatty(self):
        return True

    def write(self, text):
        self.output += text

    def flush(self):
        pass


def run(scenario):
    """Aplica los pasos y devuelve lo escrito. Sin hilo de animación: los cuadros solo salen de los pasos."""
    stream = FakeTerminal(scenario["columns"], scenario["rows"])
    stream.get_color_depth = lambda env: scenario.get("depth", 24)
    clock = [float(scenario.get("start", 1000))]
    header = create_pinned_header(scenario["name"], scenario.get("version", "1.0.0"), scenario.get("description", "Prueba."), scenario.get("effect", "brillo"),
                                  short_name=scenario.get("shortName"), font=scenario.get("font"), palette=scenario.get("palette"),
                                  stream=stream, env=scenario.get("env", {}), now=lambda: clock[0],
                                  minimum_scroll_rows=scenario.get("minimumScrollRows", MINIMUM_SCROLL_ROWS),
                                  random=seeded_random(scenario.get("seed", 7)))
    header._animate = lambda: None
    for step in scenario["steps"]:
        command = step[0]
        if command == "pin":
            header.pin()
        elif command == "advance":
            clock[0] += step[1]
        elif command == "print":
            header.print(step[1])
        elif command == "live":
            header.live(step[1])
        elif command == "resize":
            stream.columns, stream.rows = step[1], step[2]
            header.on_resize()
        elif command == "tick":
            header.tick()
        elif command == "key":
            if not header.handle_picker_key(step[1]):
                next(shortcut for shortcut in header.shortcuts if step[1] in shortcut["keys"])["action"]()
        elif command == "switch":
            header.switch_effect(step[1])
        elif command == "unpin":
            header.unpin()
        else:
            raise ValueError(f"pinned-header-driver: paso desconocido {command!r}")
    return stream.output


if __name__ == "__main__":
    sys.stdout.buffer.write(run(json.loads(sys.stdin.buffer.read().decode("utf-8"))).encode("utf-8"))
