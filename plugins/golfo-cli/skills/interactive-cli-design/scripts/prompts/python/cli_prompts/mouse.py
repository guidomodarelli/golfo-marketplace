"""Mouse de los prompts: clic para elegir y rueda para mover el foco. Todo cambio va también en `node/mouse.mjs`.

La terminal informa el clic en coordenadas de la pantalla y la pregunta se dibuja desde donde haya quedado el cursor.
Por eso, ante un clic se le pide la posición del cursor, que está siempre en el último renglón de la pregunta."""

import os
import re
import sys

ENABLE = "\x1b[?1006h\x1b[?1000h"
DISABLE = "\x1b[?1000l\x1b[?1006l"
REQUEST_CURSOR_POSITION = "\x1b[6n"
# Formato SGR: botón, columna, fila y `M` al apretar o `m` al soltar.
MOUSE_EVENT = re.compile(r"\x1b\[<([0-9]+);([0-9]+);([0-9]+)([Mm])")
CURSOR_POSITION = re.compile(r"\x1b\[([0-9]+);[0-9]+R")
LEFT_BUTTON = 0
KEY_BY_WHEEL_BUTTON = {64: "\x1b[A", 65: "\x1b[B"}


def wheel_key(sequence):
    """La rueda equivale a ↑ y ↓: así también recorre la ayuda, el plan y los selectores del encabezado."""
    event = MOUSE_EVENT.fullmatch(sequence)
    return KEY_BY_WHEEL_BUTTON.get(int(event.group(1))) if event else None


def mouse_available(env=None, platform=sys.platform):
    """En Windows la consola no entrega los eventos por el lector del kit. `PROMPT_MOUSE=0` lo apaga en el resto."""
    return platform != "win32" and (os.environ if env is None else env).get("PROMPT_MOUSE") not in ("0", "false")


class Mouse:
    def __init__(self, enabled, write):
        self._enabled, self._write = enabled, write
        self._tracking = False
        self._clicks = []

    def track(self, wanted):
        """Mientras informa eventos, la terminal no selecciona texto: se prende solo en preguntas con algo para clickear."""
        following = bool(self._enabled and wanted)
        if following == self._tracking:
            return
        self._tracking = following
        self._clicks = []
        self._write(ENABLE if following else DISABLE)

    def read(self, sequence, line_count):
        """Consume los eventos del mouse. Devuelve `None` si es otra tecla, `()` si no hay nada que hacer todavía y
        `(renglón, columna)`, desde 0 y relativos a la pregunta, cuando se sabe dónde cayó el clic."""
        event = MOUSE_EVENT.fullmatch(sequence)
        if event:
            button, column, row = map(int, event.groups()[:3])
            if self._tracking and button == LEFT_BUTTON and event.group(4) == "M":
                self._clicks.append((row, column - 1))
                self._write(REQUEST_CURSOR_POSITION)
            return ()
        position = CURSOR_POSITION.fullmatch(sequence) if self._clicks else None
        if not position:
            return None
        row, column = self._clicks.pop(0)
        line = line_count - 1 - (int(position.group(1)) - row)
        return (line, column) if 0 <= line < line_count else ()
