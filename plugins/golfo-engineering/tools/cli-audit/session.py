"""La pregunta como parte de una sesión: teclas partidas o juntas, ventana que cambia de tamaño y terminal devuelta como estaba."""

import re
import time

from listing import read_list
from rules import terminal

UP, DOWN = "\x1b[A", "\x1b[B"
# Un SSH lento puede entregar Esc y el resto de la flecha en dos lecturas.
SPLIT_PAUSE = 0.03
# Con la máquina cargada, el auditor puede tardar más de lo que un CLI tiene que esperar: ese intento no prueba nada.
SPLIT_LIMIT, SPLIT_ATTEMPTS = 0.045, 5
SMALL_ROWS = 20
RESIZE_SETTLE = 0.5
# Cuánto se espera que la pregunta vuelva a su lugar antes de darla por perdida.
RETURN_TIMEOUT = 3
EFFECTS_KEY, EFFECTS = "\x05", "Ctrl+E"
MARK_HINT = re.compile(r"\bEspacio\s+marcar\b", re.I)
CLEAR_HINT = re.compile(r"\bEsc\s+limpiar\b|\bBackspace\s+borrar\b", re.I)
LEGEND = re.compile(r"^\s*(?:↑|\[?Enter\b)")


class SessionAudit:
    """Manda flechas, un filtro y Esc. No contesta la pregunta: la corrida termina con Ctrl+C."""

    def __init__(self, report, process, options, settle):
        self.report, self.process, self.options, self.settle = report, process, options, settle

    def view(self):
        return read_list(self.process, self.options.at)

    def press(self, *writes, pause=0.0):
        for text in writes:
            self.process.send_text(text, pause)
        self.process.settle(self.settle)
        return self.view()

    def inspect(self):
        mode = self.process.input_mode()
        if mode is not None:
            self.report.check("CLI097", not mode.has_flow_control, "pregunta")
        first = self.view()
        self.legend(first)
        self.sequences(first)
        self.keep_draft()

    def legend(self, view):
        """Con el campo vacío no hay nada que limpiar y en una lista de una sola respuesta no hay nada que marcar."""
        if not view.items:
            return
        last = max(item.row for item in (*view.items, *view.navigation))
        row = next((row for row in range(last + 1, len(view.lines)) if LEGEND.match(view.lines[row])), None)
        if row is None:
            return
        text = " ".join(view.lines[row:])
        is_checklist = view.marked_count is not None or any(re.match(r"^[❯ ] *[◉◯○●]", view.lines[item.row]) for item in view.items)
        problem = ("Espacio marcar" if MARK_HINT.search(text) and not is_checklist else "limpiar sin filtro" if CLEAR_HINT.search(text) and not view.typed
                   else "sin renglón en blanco" if view.lines[row - 1].strip() else None)
        self.report.check("VIS047", problem is None, "leyenda", row + 1, problem)

    def sequences(self, first):
        names = first.names
        if len(names) < 3 or first.focused is None or first.focused.name != names[0]:
            return
        together = self.press(DOWN + DOWN).focused
        self.report.check("CLI098", together is not None and together.name == names[2], "dos ↓ en una escritura", actual=together and together.name)
        for _ in range(SPLIT_ATTEMPTS):
            if self.split_arrow():
                return

    def split_arrow(self):
        """Devuelve si el intento sirvió: la flecha se leyó bien, o llegó a tiempo y se leyó mal."""
        before = self.view()
        index = before.names.index(before.focused.name) if before.focused else 0
        # Desde la última opción, ↓ puede no moverse o dar la vuelta.
        arrow, name, target = (DOWN, "↓", index + 1) if index + 1 < len(before.names) else (UP, "↑", index - 1)
        start = time.monotonic()
        self.process.send_text(arrow[:1], SPLIT_PAUSE)
        self.process.send_text(arrow[1:], 0)
        is_late = time.monotonic() - start > SPLIT_LIMIT
        split = self.press()
        is_read = split.focused is not None and split.focused.name == before.names[target] and not split.typed
        if is_late and not is_read:
            if split.typed:
                self.press("\x1b")  # saca del filtro lo que se leyó como texto
            return False
        self.report.check("CLI098", is_read, f"{name} en dos partes", actual=split.focused and split.focused.name)
        return True

    def draft(self):
        view = self.view()
        return view.typed, view.focused and view.focused.name

    def returns_to(self, expected, lines=frozenset()):
        """Con la máquina cargada, un repintado correcto tarda más que una pausa fija."""
        deadline = time.monotonic() + RETURN_TIMEOUT
        while self.draft() != expected or lines - self.visible_lines():
            if time.monotonic() > deadline:
                return False
            self.process.settle(self.settle)
        return True

    def visible_lines(self):
        return {line.strip() for line in self.view().lines if line.strip()}

    def keep_draft(self):
        """El filtro y el foco siguen igual después de un atajo global y de achicar y agrandar la ventana."""
        if self.options.query:
            self.process.send_text(self.options.query, self.settle)
        expected = self.draft()
        if not self.view().is_open or self.options.query and expected[0] != self.options.query:
            return
        if any(EFFECTS in line for line in self.view().lines):
            self.press(EFFECTS_KEY)
            self.press("\x1b")
            self.report.check("CLI096", self.returns_to(expected), f"{EFFECTS} y Esc", actual=" ".join(filter(None, self.draft())))
            expected = self.draft()  # lo que se haya perdido acá no es culpa del tamaño
        rows, columns = self.process.rows, self.process.columns
        if rows <= SMALL_ROWS:
            return
        before = self.visible_lines()
        self.process.resize(rows=SMALL_ROWS, columns=columns)
        time.sleep(RESIZE_SETTLE)
        self.process.resize(rows=rows, columns=columns)
        time.sleep(RESIZE_SETTLE)
        is_back = self.returns_to(expected, before)
        lost = before - self.visible_lines()
        self.report.check("VIS062", is_back, f"{SMALL_ROWS} filas y de vuelta a {rows}", actual=f"{len(lost)} renglones perdidos" if lost else None)


def inspect_hangup(report, process, timeout):
    """La terminal se cierra con la pregunta abierta: es una cancelación, no un Enter."""
    process.hang_up()
    try:
        status = process.wait(timeout)
    except AssertionError:
        report.check("CLI100", False, "cerrar la terminal", actual="sigue vivo")
        return
    report.check("CLI100", status != 0, "cerrar la terminal", actual=status)


def inspect_restored(report, process):
    """Después de salir, la terminal tiene el mismo modo de entrada que antes de arrancar."""
    mode = process.input_mode()
    if mode is not None and process.initial_mode is not None:
        report.check("VIS048", mode == process.initial_mode, "salida")


def inspect_break(report, process, timeout):
    """En Windows, Ctrl+Break cancela como Ctrl+C: sale con 130 y devuelve la terminal."""
    if process is None:
        return
    try:
        process.send_break()
        status = process.wait(timeout)
        report.check("CLI146", status == 130, "Ctrl+Break", actual=status)
        terminal(report, process.raw, process.rows)
    except AssertionError:
        report.check("CLI146", False, "Ctrl+Break", actual="sigue abierto")
    finally:
        process.close()


def inspect_ignored_interrupt(report, process, timeout):
    """Un lanzador que ignora SIGINT se lo hereda al CLI: Ctrl+C tiene que llegar igual, como una tecla."""
    if process is None:
        return
    try:
        process.send("ctrl_c")
        status = process.wait(timeout)
        report.check("CLI129", status == 130, "Ctrl+C con SIGINT ignorado", actual=status)
    except AssertionError:
        report.check("CLI129", False, "Ctrl+C con SIGINT ignorado", actual="sigue abierto")
    finally:
        process.close()
