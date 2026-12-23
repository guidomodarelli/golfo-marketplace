"""Perfiles que recorren menús y pasos: responder, volver, buscar en todo, marcar varias, detalle y menú numerado.

Los que confirman una respuesta mandan Enter de verdad, así que solo lo hacen con `--answer`, pensado para datos de prueba."""
import re

from choices import ANSWERED
from controls import is_muted
from listing import has_answer, read_list

SHORT_ROWS = (6, 10)
LEGEND = re.compile(r"^\s?(?:↑/↓|Enter|Espacio)\s+\w+")
NUMBERED = re.compile(r"^\s*(\d+)\)\s+(\S.*)$")
NUMBER_RANGE = re.compile(r"entre 1 y (\d+)")
DEFAULT_MARK = "(por defecto)"
LAST_USED = re.compile(r"último usado", re.IGNORECASE)
SEARCH_KEY = re.compile(r"(?:Ctrl\+|⌃)R\b")
MARK_ALL = re.compile(r"(?:Ctrl\+|⌃)A\s+(?:marcar\s+)?tod[oa]s?\b", re.IGNORECASE)
AT_LEAST = re.compile(r"al menos (\d+)", re.IGNORECASE)
PANEL_WIDTH = 56
PANEL_MARGIN = 2
# Un título de grupo o la fila de «N más» corren el centro de la ventana en un renglón.
CENTER_TOLERANCE = 2
MAXIMUM_MENUS = 2
CENTERING_STEPS = 60


class MenuAudit:
    def __init__(self, report, process, options, settle):
        self.report, self.process, self.options, self.settle = report, process, options, settle

    def read(self, question=None):
        return read_list(self.process, question or self.options.at)

    def press(self, *keys, question=None):
        self.process.send(*keys, pause=self.settle)
        return self.read(question)

    def write(self, text):
        self.process.send_text(text, self.settle)
        return self.read()

    def check(self, rule, passed, step, row=None, actual=None):
        self.report.check(rule, bool(passed), step, row=row, actual=actual)

    def history(self):
        """Toda la salida que quedó, también la que se desplazó hacia arriba."""
        return self.read().screen.lines()

    # ── Listas ────────────────────────────────────────────────────────────────────────────────────────────────
    def inspect_window(self):
        """Inicio y Fin, los avisos de filas ocultas y el foco en el centro."""
        view = self.read()
        if not view.focused:
            return
        names = [item.name for item in view.items]
        if not view.navigation and not view.scrolls and not view.typed:
            self.check("CLI092", len(names) != 1, "una opción", view.items[0].row + 1)
        if not view.scrolls or not view.position:
            return
        total = view.position[1]
        end, start = self.press("end"), self.press("home")
        self.check("CLI091", end.position == (total, total) and start.position == (1, total) and start.marks == view.marks, "Inicio y Fin")
        for _ in range(min(total, CENTERING_STEPS)):
            view = self.press("down")
            if len(view.scrolls) == 2:
                break
        muted = all(is_muted(cell) for row, _, _ in view.scrolls for cell in view.screen.screen[row] if cell != " ")
        centered = True
        if len(view.scrolls) == 2:
            above, below = (row for row, _, _ in view.scrolls)
            centered = view.focused and abs(view.focused.row - (above + below) / 2) <= CENTER_TOLERANCE
        self.check("VIS044", muted and centered, "ventana")
        self.press("home")

    def inspect_tint(self):
        """Un color que es parte del dato se conserva cuando la opción recibe el foco."""
        label = self.options.tinted
        view = self.read()
        shades = {}
        for _ in range(max(1, view.total) + len(view.navigation)):
            item = view.find(label)
            if item:
                shades.setdefault(item.is_focused, {getattr(cell, "style", (None,))[0] for cell in view.cells(item) if cell != " "})
            if len(shades) == 2:
                break
            view = self.press("down")
        self.check("VIS046", len(shades) == 2 and shades[True] == shades[False] and None not in shades[True], "color del dato")
        self.press("home")

    def answer(self):
        """↓ ↑ ↓ Enter elige lo que tiene ❯ y deja un solo renglón."""
        view = self.press("down", "up", "down")
        if not view.focused:
            self.check("CLI085", False, "elegir")
            return
        previous = self.history()
        self.process.send("enter", pause=self.settle)
        self.check_answer(view, previous)

    def check_answer(self, view, previous):
        chosen, lines = view.focused.name, self.history()
        # En un menú de varios niveles, la respuesta puede nombrar la primera pregunta y no la última lista.
        answered = [line for line in lines if ANSWERED.match(line) and line not in previous]
        opened = next((line for line in reversed(lines) if line.startswith("?")), "")
        if not answered and chosen in opened:
            self.check("CLI085", True, "elegir")  # una sección abre su lista y todavía no contesta nada
            return
        self.check("CLI085", answered and chosen in answered[-1], "elegir")
        if not answered:
            self.check("CLI086", False, "respuesta")
            return
        self.check("CLI086", len(answered) == 1 and not self.has_leftovers(view, previous, lines, answered[-1]), "respuesta")

    @staticmethod
    def has_leftovers(view, previous, lines, answer):
        """Si quedó algo de la lista contestada, arriba o abajo de su resumen. La pregunta siguiente puede repetir opciones."""
        rows = {view.lines[item.row].strip() for item in view.items} | {view.heading_text.strip()}
        opened = max(row for row, line in enumerate(previous) if line == view.heading_text)
        summary = max(row for row, line in enumerate(lines) if line == answer)
        following = next((row for row in range(summary + 1, len(lines)) if lines[row].startswith("?")), len(lines))
        return any(line.strip() in rows or LEGEND.match(line) for line in lines[min(opened, summary):following])

    def inspect_path(self):
        """Cuántos menús seguidos hubo que pasar antes de llegar a esta pregunta."""
        lists = self.options.lists_before + bool(self.read().items)
        self.check("CLI095", lists <= MAXIMUM_MENUS, "menús", actual=lists)

    # ── Volver y buscar en todo ───────────────────────────────────────────────────────────────────────────────
    def back(self):
        steps = self.options.step
        previous, first = self.options.back_to or steps[-1][0], steps[0][0]
        self.process.send("ctrl_a", pause=self.settle)
        # Ctrl+A deja abierta la pregunta anterior y saca su respuesta del historial.
        returned = self.is_open(previous) and not self.is_open(self.options.at) and not has_answer(self.read().lines, previous)
        if returned:
            resumed = next(index for index, (question, _) in enumerate(steps) if question == previous)
            self.process.send(*(key for _, key in steps[resumed:]), pause=self.settle)
            returned = self.is_open(self.options.at) and len(has_answer(self.read().lines, previous)) <= 1
        self.check("CLI087", returned, "Ctrl+A")
        if returned:
            self.process.send("ctrl_s", pause=self.settle)
            self.check("CLI087", self.is_open(first) and not has_answer(self.read().lines, first), "Ctrl+S")

    def is_open(self, question):
        """La pregunta abierta es la última que se ve sin contestar."""
        lines = self.read().lines
        opened = [line for line in lines if line.startswith("?")]
        return bool(opened) and question in opened[-1]

    def search_all(self):
        before = self.read()
        announced = any(SEARCH_KEY.search(line) for line in before.lines)
        typed = self.write("a")
        silent = not any(SEARCH_KEY.search(line) for line in typed.lines)
        ignored = self.press("ctrl_r")
        kept = ignored.is_open and ignored.typed == "a"
        self.press("escape")
        self.process.send("ctrl_r", pause=self.settle)
        lines = self.read().lines
        heading = next((line for line in reversed(lines) if line.startswith("?")), "")
        question = heading.lstrip("? ").strip()
        listed = read_list(self.process, question) if question and question != before.heading_text.lstrip("? ").strip() else None
        grouped = listed and listed.titles and listed.total >= len(before.items)
        self.process.send("escape", pause=self.settle)
        self.check("CLI088", announced and silent and kept and grouped and self.read().names == before.names, "Ctrl+R")

    # ── Selección múltiple ────────────────────────────────────────────────────────────────────────────────────
    def multiselect(self):
        options, initial = self.options, self.read()
        if options.minimum:
            self.process.send("enter", pause=self.settle)
            warned = AT_LEAST.search("\n".join(self.read().lines))
            is_open = self.read().is_open
            self.check("CLI083", not initial.marks and is_open and warned and int(warned[1]) == options.minimum, "mínimo")
            if not is_open:
                return
        base = initial.marked_count or 0
        filtered = self.write(options.query)
        target = filtered.focused
        if not target:
            self.check("CLI082", False, "filtrar")
            return
        if MARK_ALL.search("\n".join(filtered.lines)):
            self.mark_all(filtered, base)
        marked = self.press("space")
        kept = (marked.typed == options.query.strip() and target.name in marked.marks and marked.marked_count == base + 1)
        self.check("CLI082", kept, "Espacio con filtro")
        restored = self.press("escape")
        self.check("CLI082", restored.marked_count == base + 1 and self.is_marked(restored, target.name), "limpiar el filtro")
        second = self.press("down")
        if second.focused and second.focused.name == target.name:
            second = self.press("down")
        other = second.focused
        both = self.press("space")
        self.check("CLI082", both.marked_count == base + (0 if other and other.is_marked else 2), "otra marca")
        self.press("home")  # si el foco ya está al final, Fin no prueba nada
        end, start = self.press("end"), self.press("home")
        keeps_marks = start.marked_count == both.marked_count == end.marked_count
        self.check("CLI091", (end.is_at_end or not end.items) and keeps_marks and (start.names == both.names or bool(both.scrolls)), "marcas")
        if options.answer:
            marked_count = self.reach_minimum(both.marked_count)
            self.process.send("enter", pause=self.settle)
            self.check_values([item.name for item in initial.items], marked_count)

    def reach_minimum(self, marked_count):
        """Marca opciones libres, de arriba abajo, hasta llegar al mínimo. Devuelve cuántas quedaron."""
        view = self.read()
        for _ in range(view.total):
            if marked_count >= self.options.minimum:
                break
            if view.focused and not view.focused.is_marked:
                marked_count = self.press("space").marked_count
            view = self.press("down")
        return marked_count

    @staticmethod
    def is_marked(view, name):
        item = view.find(name)
        return item is None and bool(view.scrolls) or item is not None and item.is_marked

    def mark_all(self, filtered, base):
        """Marca todas sobre lo filtrado y las vuelve a desmarcar. Lo que el filtro oculta no cambia."""
        everything = self.press("ctrl_a")
        selected = {item.name for item in everything.matches} <= everything.marks
        cleared = self.press("escape")
        self.check("CLI084", selected and cleared.marked_count == base + everything.total - len(filtered.marks), "marcar todo")
        self.write(self.options.query)
        self.press("ctrl_a")

    def check_values(self, order, count):
        lines = self.history()
        answered = has_answer(lines, self.options.at)
        values = split_values(answered[-1].rpartition("›")[2], order) if answered else []
        positions = [next((index for index, name in enumerate(order) if value.casefold() == name.casefold()), None) for value in values]
        # El valor puede no parecerse a la etiqueta: ahí solo se controla cuántos hay.
        known = [position for position in positions if position is not None]
        if len(values) > count and len(known) < len(values):
            return  # un valor desconocido puede llevar comas: no se sabe cuántos hay
        self.check("CLI083", len(answered) == 1 and len(values) == count and known == sorted(known), "respuesta", actual=len(values))

    # ── Detalle, «agregar otro» y menú numerado ───────────────────────────────────────────────────────────────
    def detail(self):
        before = self.read()
        valid = True
        for close in ("enter", "escape"):
            opened = self.press("enter")
            border = next((line for line in opened.lines if "╭" in line and "╮" in line), "")
            left, right = border.find("╭"), border.find("╮")
            fits = border and right - left + 1 <= PANEL_WIDTH and left >= PANEL_MARGIN and self.process.columns - right - 1 >= PANEL_MARGIN
            closed = self.press(close)
            valid = valid and fits and closed.names == before.names and closed.typed == before.typed \
                and closed.focused and before.focused and closed.focused.name == before.focused.name
        self.check("VIS045", valid, "detalle")

    def loop(self):
        """«¿Agregar otra…?» queda contestada y el elemento nuevo abre con su encabezado."""
        self.process.send("s", pause=self.settle)
        lines = self.history()
        rows = [row for row, line in enumerate(lines) if line in has_answer(lines, self.options.at)]
        after = lines[rows[-1] + 1:] if rows else []
        opened = next((row for row, line in enumerate(after) if line.startswith("?")), None)
        titled = opened is not None and any(re.search(r"\b\d+\b", line) for line in after[:opened])
        self.check("CLI094", bool(rows) and titled, "agregar otro")

    def numbered(self):
        rows = numbered_options(self.history(), self.options.at)
        total = len(rows)
        self.check("CLI089", total and [int(row[1]) for row in rows] == list(range(1, total + 1)), "numeradas")
        if not total:
            return
        for typed in (str(total + 1), "²"):
            offset = len(self.process.visible)
            self.process.send_text(typed, self.settle)
            self.process.send("enter", pause=self.settle)
            limit = NUMBER_RANGE.search(self.process.visible[offset:])
            self.check("CLI089", limit and int(limit[1]) == total, typed)
        default = next((row[2] for row in rows if DEFAULT_MARK in row[2]), None)
        if self.options.answer:
            offset = len(self.process.visible)
            self.process.send("enter", pause=self.settle)
            written = self.process.visible[offset:]
            label = default and default.partition(DEFAULT_MARK)[0].split("  ")[0].strip()
            self.check("CLI089", label in written if default else NUMBER_RANGE.search(written), "Enter vacío")


def split_values(summary, names):
    """Separa por comas los valores de un resumen, sin cortar las etiquetas conocidas que llevan una."""
    values, rest = [], summary.strip()
    ordered = sorted(names, key=len, reverse=True)
    while rest:
        known = next((name for name in ordered if f"{rest},".casefold().startswith(f"{name},".casefold())), None)
        value = rest[:len(known)] if known else rest.partition(",")[0]
        values.append(value.strip())
        rest = rest[len(value):].removeprefix(",").strip()
    return values


def numbered_options(lines, question):
    """Las opciones de la última pregunta: en el historial pueden seguir las de otro menú."""
    asked = max((row for row, line in enumerate(lines) if question in line and not NUMBERED.match(line)), default=0)
    after = [match for line in lines[asked:] if (match := NUMBERED.match(line))]
    if after:
        return after
    # Hay menús que preguntan debajo de las opciones: son las que siguen al último texto anterior.
    before = []
    for line in reversed(lines[:asked]):
        match = NUMBERED.match(line)
        if match:
            before.insert(0, match)
        elif before and line.strip():
            break
    return before


def inspect_short(report, open_question, options):
    """Con pocas filas la lista sigue siendo de flechas: no pasa a pedir un número."""
    for rows in SHORT_ROWS:
        process = open_question(rows=rows)
        if process is None:
            return
        try:
            view = read_list(process, options.at)
            numbered = any(NUMBERED.match(line) for line in view.lines[view.heading or 0:])
            has_legend = any(LEGEND.match(line) for line in view.lines)
            report.check("CLI090", bool(view.focused or view.navigation) and not numbered and not (rows == min(SHORT_ROWS) and has_legend), f"{rows} filas")
        finally:
            process.send("ctrl_c")
            process.close()


USAGE = 2


def inspect_recent(report, open_question, options, configuration, settle, agent_status=None):
    """`agent_status` corre la orden bajo un agente y devuelve su código. Elige la segunda opción, vuelve a abrir y rompe el archivo. `configuration` es un directorio temporal."""
    process = open_question()
    if process is None:
        return
    try:
        process.send("down", pause=settle)
        chosen = read_list(process, options.at).focused
        process.send("enter", pause=settle)
        # Cerrarlo antes de que termine le impediría guardar la respuesta.
        process.wait(options.timeout)
    except AssertionError:
        report.check("CLI093", False, "primera corrida", actual="no terminó")
        return
    finally:
        process.close()
    process = open_question()
    if process is None or not chosen:
        report.check("CLI093", False, "segunda corrida")
        return
    try:
        view = read_list(process, options.at)
        offered = view.items and view.focused and view.focused.row == view.items[0].row and chosen.name in view.focused.name
        report.check("CLI093", bool(offered and LAST_USED.search(view.lines[view.focused.row])), "segunda corrida")
    finally:
        process.send("ctrl_c")
        process.close()
    saved = [path for path in configuration.rglob("*") if path.is_file()]
    report.check("CLI093", bool(saved), "archivo")
    if saved and agent_status is not None:
        status = agent_status()
        report.check("CLI121", status == USAGE, "modo agente con una respuesta guardada", actual=status)
    for path in saved:
        path.write_text("{roto", encoding="utf-8")
    process = open_question()
    report.check("CLI093", process is not None and read_list(process, options.at).is_open, "archivo ilegible")
    if process:
        process.send("ctrl_c")
        process.close()
