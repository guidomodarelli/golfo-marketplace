"""Lo que un comando imprime y queda en pantalla: ayuda, informes y cierres de lote.

Los perfiles leen las celdas de una pseudoconsola con color. La orden se ejecuta más de una vez: usá una consulta."""

from collections import Counter
import re

from appearance import COLOR_VARIABLES, colors_in, words
from controls import is_muted
from header_style import PRESENTATION
from pty_harness import PtyProcess, ScreenEmulator, strip_ansi
from rules import has_unbreakable_overflow, visible_width

HELP_WIDTH, WIDE, NARROW = 80, 160, 40
# Con menos de 16 filas la ayuda es la tabla y no el armador.
TABLE_ROWS = 12
PAPER_ROWS = 400
OPTION = re.compile(r"^\s+(?:-\w, )?(?P<flag>--[\w-]+)(?:[ =][<\[].*?[>\]])?\s{2,}(?P<text>\S.*)$")
TITLE = re.compile(r"^(?P<title>[A-ZÁÉÍÓÚ][^:]*):$")
SECTION_RULE = re.compile(r"^\s*─{2,} \S.* ─{2,}\s*$")
SECTION_WIDTH = 44
# Los glifos de `vivid-visual-output` (`references/terminal.md`, «Estados»).
STATE_GLYPHS = {"hecho": "✔✓", "saltado": "↷", "cambiado": "~", "aviso": "!▲⚠", "error": "✖✗"}
STATE = re.compile(r"^\s*(?P<glyph>[✔✓↷~!▲⚠✖✗])(?P<text>\s.*)?$")
COMMON_TEXT = re.compile(r"^\s{0,2}[A-ZÁÉÍÓÚ¿][^│─]*$")
COMMON_WORDS = 6
BATCH_SECTION = re.compile(r"^\s*(?:─{2,} )?(?:[✔✓↷~!▲⚠✖✗] )?(?P<title>[A-ZÁÉÍÓÚ][^\d·:()]*?)\s*(?:[·:]\s*|\()(?P<count>\d+)\)?(?: ─+)?\s*$")
BATCH_ITEM = re.compile(r"^\s+[•·*-] (?P<item>\S.*)$")
FAILED_TITLE = re.compile(r"error|fall|failed", re.I)
REASON = re.compile(r"\s(?:·|—|–|-)\s+(?P<reason>\S.{5,})$|:\s+(?P<after>\S.{5,})$")
QUIET_FLAGS = ("--json", "--quiet")


def paper(raw, columns):
    """La corrida entera, sin que la altura de la ventana la recorte."""
    return ScreenEmulator(PAPER_ROWS, columns).feed(raw)


def cell_styles(screen, row, start, end):
    return Counter((*getattr(cell, "style", (None, None, False)), is_muted(cell)) for cell in screen.screen[row][start:end] if cell != " ")


def main_style(screen, row, start, end):
    """`(texto, fondo, negrita, atenuado)` de la mayoría de las celdas."""
    found = cell_styles(screen, row, start, end).most_common(1)
    return found[0][0] if found else (None, None, False, False)


class PrintedAudit:
    def __init__(self, report, options, env, program):
        self.report, self.options, self.program = report, options, program
        self.clean = {name: value for name, value in env.items() if name not in COLOR_VARIABLES}

    def capture(self, command=None, columns=WIDE, rows=None, expected=None, **variables):
        """`expected` es el código de salida. Sin él vale `--exit`, que es el de la orden auditada."""
        expected = self.options.exit if expected is None else expected
        rows = rows or self.options.rows
        environment = {**self.clean, "TERM": "xterm-256color", "COLORTERM": "truecolor", "COLUMNS": str(columns), "LINES": str(rows), **variables}
        process = PtyProcess(command or self.options.command, env=environment, rows=rows, columns=columns)
        try:
            self.report.check("CLI010", process.wait(self.options.timeout) == expected, f"{columns} columnas", actual=process.exit_code)
            return process.raw
        finally:
            process.close()

    # Perfil `help`
    def help(self):
        wide = self.capture(rows=TABLE_ROWS)
        lines = strip_ansi(wide).replace("\r\n", "\n").split("\n")
        widest = max((line for line in lines if not has_unbreakable_overflow(line, HELP_WIDTH)), key=visible_width, default="")
        self.report.check("VIS050", visible_width(widest) <= HELP_WIDTH, f"{WIDE} columnas", actual=visible_width(widest))
        lost = words(wide) - words(self.capture(columns=NARROW, rows=TABLE_ROWS))
        self.report.check("VIS050", not lost, f"{NARROW} columnas", actual=" ".join(sorted(lost)[:4]) or None)
        screen = paper(wide, WIDE)
        shown = screen.viewport().splitlines()
        option = next(((row, match) for row, line in enumerate(shown) if (match := OPTION.match(line))), None)
        title = next(((row, match) for row, line in enumerate(shown) if (match := TITLE.match(line))), None)
        if option is None:
            self.report.check("VIS051", False, "opciones", actual="no hay una tabla de dos columnas")
            return
        row, match = option
        text = main_style(screen, row, *match.span("text"))
        same = [name for name, style in (("los flags", main_style(screen, row, *match.span("flag"))),
                                         ("los títulos", main_style(screen, title[0], *title[1].span("title")) if title else None)) if style == text]
        self.report.check("VIS051", not same, "papeles", row + 1, f"{' y '.join(same)} se ven como la descripción" if same else None)
        self.report.check("VIS069", text[0] is None, "descripción", row + 1)

    # Perfil `report`
    def printed(self):
        raw = self.capture()
        self.report.check("VIS061", "\x1b[?1049h" not in raw, "informe", actual="toma la pantalla completa")
        screen = paper(raw, WIDE)
        lines = screen.viewport().splitlines()
        first = next((line for line in lines if line.strip()), "")
        self.report.check("VIS061", PRESENTATION.search(first) is not None, "presentación", actual="no dice nombre, versión y descripción")
        self.presentation_is_quiet()
        for row, line in enumerate(lines):
            if SECTION_RULE.match(line):
                self.report.check("VIS071", visible_width(line.strip()) <= SECTION_WIDTH, "sección", row + 1, visible_width(line.strip()))
        self.states(screen, lines)
        if colors_in(raw).has_any:
            for row, line in enumerate(lines):
                if COMMON_TEXT.match(line) and len(line.split()) >= COMMON_WORDS and not PRESENTATION.search(line) and not STATE.match(line):
                    color, _, _, muted = main_style(screen, row, 0, len(line))
                    self.report.check("VIS069", color is None or muted, "texto común", row + 1)

    def presentation_is_quiet(self):
        """Un script lee la versión y el JSON, y a un agente la presentación le cuesta tokens."""
        version = strip_ansi(self.capture([*self.program, "--version"], expected=0)).strip()
        self.report.check("VIS061", len(version.splitlines()) == 1 and not PRESENTATION.search(version), "--version")
        self.report.check("VIS061", not PRESENTATION.search(strip_ansi(self.capture(AI_AGENT="1"))), "modo agente")
        help_text = strip_ansi(self.capture([*self.program, "--help"], expected=0, AI_AGENT="1"))
        for flag in QUIET_FLAGS:
            if re.search(re.escape(flag) + r"(?![\w-])", help_text) and flag not in self.options.command:
                self.report.check("VIS061", not PRESENTATION.search(strip_ansi(self.capture([*self.options.command, flag]))), flag)

    def states(self, screen, lines):
        """Cada estado lleva glifo y palabra, y dos estados distintos no comparten color."""
        colors = {}
        for row, line in enumerate(lines):
            match = STATE.match(line)
            if not match:
                continue
            name = next(name for name, glyphs in STATE_GLYPHS.items() if match["glyph"] in glyphs)
            self.report.check("VIS076", re.search(r"[^\W\d_]{2,}", match["text"] or "") is not None, name, row + 1, "sin palabra")
            color = main_style(screen, row, match.start("glyph"), match.end("glyph"))
            colors.setdefault(name, (row, (color[0], color[3])))
        seen = {}
        for name, (row, color) in colors.items():
            self.report.check("VIS076", color not in seen, name, row + 1, f"mismo color que {seen.get(color)}")
            seen.setdefault(color, name)

    # Perfil `batch`
    def batch(self):
        lines = paper(self.capture(), WIDE).viewport().splitlines()
        sections, current = [], None
        for row, line in enumerate(lines):
            if heading := BATCH_SECTION.match(line):
                current = (row, heading["title"], int(heading["count"]), [])
                sections.append(current)
            elif current and (item := BATCH_ITEM.match(line)):
                current[3].append(item["item"])
        self.report.check("VIS072", bool(sections), "cierre", actual="sin secciones con contador")
        if not sections:
            return
        failed = [index for index, (_, title, _, _) in enumerate(sections) if FAILED_TITLE.search(title)]
        self.report.check("VIS072", failed in ([], [0]), "orden", actual="los errores no van primero")
        for row, title, count, items in sections:
            self.report.check("VIS072", count > 0, title, row + 1, "sección vacía")
            if items:
                self.report.check("VIS072", count == len(items), title, row + 1, f"dice {count} y lista {len(items)}")
            reasons = Counter(match["reason"] or match["after"] for item in items if (match := REASON.search(item)))
            repeated = next((reason for reason, times in reasons.items() if times > 1), None)
            self.report.check("VIS072", repeated is None, title, row + 1, "motivo repetido")
