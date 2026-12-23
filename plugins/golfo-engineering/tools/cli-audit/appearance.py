"""La misma corrida con otros anchos y otras variables de color. La orden se ejecuta varias veces: usá una consulta."""

from dataclasses import dataclass
import re

from pty_harness import PtyProcess, strip_ansi
from rules import visible_width

SGR = re.compile(r"\x1b\[([\d;]*)m")
WIDE, NARROW, VERY_WIDE = 120, 40, 160
TABLE_WIDTH = 80
FRAME = re.compile(r"[─━═]{8,}|^\s*[│┃║].*[│┃║]\s*$")
# Duraciones y horas cambian de una corrida a otra. Los demás números son datos.
VOLATILE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?\s?(?:ms|s|m|h)\b|(?<![\d.:])\d{1,2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?![\d:])")
WORD = re.compile(r"[\w@][\w@./:%+-]*\w|\w")
INDICATOR = "[\U0001f1e6-\U0001f1ff]"
SPLIT_GRAPHEME = re.compile(rf"\u200d\x1b\[|\x1b\[[\d;]*m\u200d|{INDICATOR}\x1b\[[\d;]*m{INDICATOR}")
ANIMATION = re.compile(r"\r(?!\n)|\x1b\[\d*[ABFJKH]")
COLORLESS = ({"NO_COLOR": "1"}, {"NO_COLOR": "0"}, {"NO_COLOR": "1", "FORCE_COLOR": "3"}, {"FORCE_COLOR": "0"})
# Qué estilo abre cada código SGR y con cuál se cierra, además de `0`.
STYLES = {**dict.fromkeys((1, 2), 22), 3: 23, **dict.fromkeys((4, 21), 24), **dict.fromkeys((5, 6), 25), 7: 27, 8: 28, 9: 29,
          **dict.fromkeys((*range(30, 39), *range(90, 98)), 39), **dict.fromkeys((*range(40, 49), *range(100, 108)), 49), 53: 55, 58: 59}
COLOR_VARIABLES = ("NO_COLOR", "FORCE_COLOR", "CLICOLOR", "CLICOLOR_FORCE", "CI", "COLORTERM")


@dataclass(frozen=True)
class Colors:
    has_any: bool
    has_256: bool
    has_true: bool


def sgr_codes(raw):
    """Cada código de estilo con el modo de su color: 5 para 256 colores, 2 para 24 bits y `None` en los demás."""
    for match in SGR.finditer(raw):
        codes = iter([int(part or 0) for part in match[1].split(";")])
        for code in codes:
            mode = next(codes, None) if code in (38, 48, 58) else None
            for _ in range({2: 3, 5: 1}.get(mode, 0)):
                next(codes, None)
            yield code, mode


def colors_in(raw):
    """Qué profundidad de color usa. Negrita, atenuado e inverso no son color."""
    basic = indexed = direct = False
    for code, mode in sgr_codes(raw):
        indexed, direct = indexed or mode == 5, direct or mode == 2
        basic = basic or 30 <= code <= 37 or 40 <= code <= 47 or 90 <= code <= 97 or 100 <= code <= 107
    return Colors(basic or indexed or direct, indexed, direct)


def open_at_line_end(raw):
    """El primer renglón que termina con un estilo abierto, o `None`."""
    closing = set()
    for row, line in enumerate(raw.replace("\r\n", "\n").split("\n")[:-1], 1):
        for code, _ in sgr_codes(line):
            if code == 0:
                closing.clear()
            elif code in STYLES:
                closing.add(STYLES[code])
            else:
                closing.discard(code)
        if closing:
            return row
    return None


def words(raw):
    return {word.casefold() for word in WORD.findall(VOLATILE.sub(" ", strip_ansi(raw)))}


def label(variables):
    return " ".join(f"{name}={value}" for name, value in variables.items())


def inspect_appearance(report, options, env):
    clean = {name: value for name, value in env.items() if name not in COLOR_VARIABLES}

    def capture(columns=WIDE, **variables):
        process = PtyProcess(options.command, env={**clean, "TERM": "xterm-256color", "COLUMNS": str(columns), **variables}, rows=options.rows, columns=columns)
        try:
            status = process.wait(options.timeout)
            report.check("CLI010", status == options.exit, label(variables) or f"{columns} columnas", actual=status)
            return process.raw
        finally:
            process.close()

    full = capture(COLORTERM="truecolor")
    row = open_at_line_end(full)
    report.check("VIS067", row is None and SPLIT_GRAPHEME.search(full) is None, "color", row)
    if colors_in(full).has_any:
        for variables in COLORLESS:
            report.check("VIS057", not colors_in(capture(COLORTERM="truecolor", **variables)).has_any, label(variables))
        # `CI=false` es una persona que apagó la variable, no una integración continua.
        report.check("VIS057", colors_in(capture(COLORTERM="truecolor", CI="false")).has_any, "CI=false")
        indexed, basic = colors_in(capture()), colors_in(capture(TERM="xterm"))
        report.check("VIS058", not indexed.has_true, "256 colores")
        report.check("VIS058", not basic.has_true and not basic.has_256, "16 colores")
    if ANIMATION.search(full):
        return  # el flujo de una animación no son renglones: las medidas de abajo la leerían mal
    very_wide = capture(VERY_WIDE, COLORTERM="truecolor")
    # Lo que no se repite en dos corridas anchas, como un contador, no es un dato perdido.
    lost = words(full) & words(very_wide) - words(capture(NARROW, COLORTERM="truecolor"))
    report.check("VIS066", not lost, f"{NARROW} columnas", actual=f"{len(lost)} palabras cortadas o ausentes" if lost else None)
    wide_lines = strip_ansi(very_wide).replace("\r\n", "\n").split("\n")
    for number, line in enumerate(wide_lines, 1):
        if FRAME.search(line):
            report.check("VIS065", visible_width(line.rstrip()) <= TABLE_WIDTH, f"{VERY_WIDE} columnas", number, visible_width(line.rstrip()))
    inner = "\n".join(line.rstrip() for line in wide_lines).strip("\n")
    report.check("VIS070", "\n\n\n" not in inner, "renglones en blanco")
