"""Campos y confirmaciones: lo que se ve debajo, qué acepta cada uno y cómo queda la respuesta.

Se suma a `controls.py`, que ya dejó el campo con el estado que describe cada método."""

import re
import subprocess
import time

from controls import EMPTY, ERROR_GLYPH, TEST_SECRET, confirmation_choice
from listing import OTHER, has_answer, normalized, read_list

FIELD_PROFILES = ("placeholder", "validation", "secret", "phrase", "confirm", "other", "production")
DEFAULT_HINT = re.compile(r"Enter usa\b")
# Solo el verbo que abre la pregunta: «¿Reemplazo los vehículos? (quita 2 y carga 3)» no es un borrado.
DESTRUCTIVE = re.compile(r"¿\s*(?:borr|elimin|quit|venc|destru|delete|remove)", re.I)
CONSTRUCTIVE = re.compile(r"¿\s*(?:agreg|cre|reemplaz|modific|actualiz|guard|add|create|update|save)", re.I)
QUOTED = re.compile(r"«([^»]+)»|\"([^\"]+)\"")
MASK = re.compile(r"[•*]+")
MASK_LENGTH = 6
PASTE_ON, PASTE_OFF = "\x1b[?2004h", "\x1b[?2004l"
PASTED = ("uno", "dos")
UNKNOWN = "zzzzq"
RED_BASIC = (41, 101)
BANNER_WIDTH = 80
USAGE = 2


def is_red(color):
    """Un fondo rojo de 16, 256 o 24 bits."""
    if color in RED_BASIC:
        return True
    if not isinstance(color, tuple) or None in color:
        return False
    if len(color) == 1:
        return color[0] in (1, 9, 52, 88, 124, 160, 196)
    red, green, blue = color
    return red >= 110 and red > 2 * max(green, blue)


def text_below(process, question):
    return "\n".join(process.snapshot().viewport().rpartition(question)[2].splitlines()[1:])


class FieldAudit:
    def __init__(self, report, process, options, settle, instructions=""):
        """`instructions` es lo que había debajo del campo antes de contestar."""
        self.report, self.process, self.options, self.settle = report, process, options, settle
        self.instructions, self.initial = instructions, self.below()
        self.heading = self.question_line()

    # Lectura
    def viewport(self):
        return self.process.snapshot().viewport()

    def question_line(self):
        return next((line for line in reversed(self.viewport().splitlines()) if self.options.at in line), "")

    def below(self):
        return text_below(self.process, self.options.at)

    def has_hint(self, text):
        """La pista en su propio renglón: el mensaje de error puede llevar las mismas palabras."""
        return any(self.options.hint in line and not ERROR_GLYPH.search(line) for line in text.splitlines())

    def press(self, *keys):
        for key in keys:
            self.process.send(key, pause=self.settle)
        return self.below()

    def write(self, text):
        self.process.send_text(text, self.settle)
        return self.below()

    def answer_line(self):
        """El renglón que resume la respuesta. Un CLI puede guardar antes de terminar de dibujar."""
        deadline = time.monotonic() + self.options.timeout
        while time.monotonic() < deadline:
            answered = has_answer(self.viewport().splitlines(), self.options.at)
            if answered:
                return answered[-1]
            time.sleep(0.05)
        return None

    # Reglas
    def inspect(self):
        getattr(self, self.options.profile)()
        if self.options.profile in ("placeholder", "validation"):
            self.paste()

    def placeholder(self):
        if DEFAULT_HINT.search(self.initial):
            typed = self.write("x")
            cleared = self.press("backspace")
            self.report.check("CLI103", not DEFAULT_HINT.search(typed) and bool(DEFAULT_HINT.search(cleared)), "valor por defecto")

    def validation(self):
        """El campo tiene un valor correcto. Con uno incompleto, el error ocupa el lugar de la pista."""
        if not self.options.hint or self.options.hint not in self.initial:
            return
        self.press("escape")
        self.write("12")
        rejected = self.press("enter")
        self.report.check("CLI103", ERROR_GLYPH.search(rejected) is not None and not self.has_hint(rejected), "error")
        self.press("escape")

    def secret(self):
        """El largo de la máscara no puede contar cuántos caracteres tiene el secreto."""
        if not self.options.answer:
            return
        self.press("enter")
        line = self.answer_line()
        mask = MASK.search(line.rpartition("›")[2]) if line else None
        self.report.check("CLI104", mask is not None and len(mask[0]) == MASK_LENGTH and len(mask[0]) != len(TEST_SECRET)
                          and TEST_SECRET not in self.process.visible, "respuesta", actual=len(mask[0]) if mask else None)

    def phrase(self):
        """El error de una frase incorrecta, que es lo que se ve ahora, repite la que pedía la instrucción."""
        expected = {first or second for first, second in QUOTED.findall(self.instructions)}
        repeated = {first or second for first, second in QUOTED.findall(self.initial)}
        self.report.check("CLI108", bool(expected) and expected <= repeated, "instrucción y error")

    def confirm(self):
        def selected():
            return confirmation_choice(self.viewport().rpartition(self.options.at)[2])

        first = selected()
        wanted = "no" if DESTRUCTIVE.search(self.heading) else "sí" if CONSTRUCTIVE.search(self.heading) else None
        if wanted and first:
            self.report.check("CLI102", first == wanted, "foco inicial", actual=first)
        if first and "❯" in self.below():
            away, back = ("right", "left") if first == "sí" else ("left", "right")
            self.press(away)
            moved = selected()
            self.press(back)
            self.report.check("CLI102", moved and moved != first and selected() == first, "←/→", actual=moved)
        if self.options.answer:
            self.process.send("n", pause=self.settle)
            line = self.answer_line()
            self.report.check("CLI102", line is not None and line.rstrip().endswith("no"), "N contesta")

    def other(self):
        """El campo de «Otro…» está abierto y vacío."""
        def listed():
            return read_list(self.process, self.options.at)

        self.press("escape")
        self.write(normalized(OTHER))
        found = listed()
        self.report.check("CLI105", found.focused is not None and found.focused.contains(OTHER), "el filtro la encuentra")
        self.press("escape")
        self.write(UNKNOWN)
        self.press("enter")
        carried = UNKNOWN + EMPTY in self.question_line()
        self.report.check("CLI105", carried, "sin coincidencias")
        if not carried:
            return
        self.press("escape")
        emptied = UNKNOWN not in self.question_line() and EMPTY in self.question_line()
        self.press("escape")
        # La lista puede volver con el filtro que tenía: no perderlo también está bien.
        is_back = EMPTY not in self.question_line() and listed().is_open
        self.report.check("CLI105", emptied and is_back, "Esc vacía y después vuelve")
        if self.options.answer and is_back:
            self.press("escape")
            self.write(UNKNOWN)
            self.press("enter", "enter")
            line = self.answer_line()
            self.report.check("CLI105", line is not None and UNKNOWN in line and OTHER not in line.rpartition("›")[2], "respuesta")

    def production(self):
        """El cartel va arriba de la pregunta: fondo rojo, el nombre del entorno y hasta 80 columnas."""
        screen = self.process.snapshot()
        lines = screen.viewport().splitlines()
        end = next((row for row in range(len(lines) - 1, -1, -1) if self.options.at in lines[row]), 0)
        widths = [sum(is_red(getattr(cell, "style", (None, None))[1]) for cell in screen.screen[row]) for row in range(end)]
        painted = [width for width in widths if width]
        problem = "no hay cartel" if not painted else "ancho" if max(painted) > min(BANNER_WIDTH, screen.columns) else None
        self.report.check("VIS074", problem is None, "cartel", actual=problem or max(painted))

    def paste(self):
        """Solo si el CLI pide el pegado marcado: sin él, la terminal entrega el salto como un Enter y no se distinguen."""
        raw = self.process.raw
        if raw.rfind(PASTE_ON) <= raw.rfind(PASTE_OFF):
            return
        self.press("escape")
        self.write("\x1b[200~" + "\r".join(PASTED) + "\x1b[201~")
        is_open = self.process.is_running and not has_answer(self.viewport().splitlines(), self.options.at)
        self.report.check("CLI147", is_open and PASTED[0] in self.question_line(), "pegado de dos renglones")


def inspect_parity(report, process, options, env, settle):
    """El mismo valor por el flag y en la pregunta: los dos lo aceptan o los dos lo rechazan."""
    result = subprocess.run([*options.command, options.flag, options.value], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    error = result.stderr.decode("utf-8", errors="replace")
    # Con el flag dado, un error de faltantes no lo nombra.
    is_rejected = result.returncode == USAGE and re.search(re.escape(options.flag) + r"(?![\w-])", error) is not None
    process.send_text(options.value, settle)
    process.send("enter", pause=settle)
    is_answered = not process.is_running or bool(has_answer(process.snapshot().viewport().splitlines(), options.at))
    report.check("CLI106", is_answered != is_rejected, options.flag,
                 actual=f"el flag lo {'rechaza' if is_rejected else 'acepta'} y la pregunta lo {'acepta' if is_answered else 'rechaza'}")


def plain_hint(report, process, options):
    """Sin color no se puede dibujar debajo: la pista va en el renglón anterior a la pregunta."""
    lines = process.snapshot().viewport().splitlines()
    hint = next((row for row, line in enumerate(lines) if options.hint in line), None)
    question = next((row for row, line in enumerate(lines) if options.at in line), None)
    report.check("CLI103", hint is not None and question is not None and hint < question, "NO_COLOR")
