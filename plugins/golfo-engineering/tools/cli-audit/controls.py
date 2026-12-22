"""Pruebas de los controles de la galería sobre pantallas reales y sin servicios externos."""
import json
from pathlib import Path
import re

from choices import width
from pty_harness import ScreenEmulator, strip_ansi

CONTROL_PROFILES = ("time", "placeholder", "secret", "digits", "integer", "validation", "segment", "number", "range", "color", "order",
                    "radio", "switches", "table-demo", "table-pages", "table-layout", "tree", "states", "summary", "progress",
                    "confirm", "phrase", "search", "other", "calendar", "production")
TEST_SECRET = "prueba-947"
EMPTY = "▏"
# Se escribe al lado de la pregunta: su renglón también es parte de la respuesta.
TEXT_PROFILES = ("placeholder", "validation", "secret", "digits", "integer", "phrase", "production", "other")
FIELD_KEYS = re.compile(r"(?:Enter(?! usa)|Esc|Backspace|Ctrl)\b|↑/↓")
ANSI_GRAY = 90
# Un gris: canales parecidos y ni casi blanco ni casi negro.
GRAY_SPREAD = 64
GRAY_RANGE = (60, 200)
NAVIGATION_OPTIONS = 2
ERROR_GLYPH = re.compile("[✗✖]")
# Los glifos de la galería y los que define `vivid-visual-output` (`references/terminal.md`, «Estados»).
STATES = [re.compile(rf"\s*([{glyphs}]) (?:{words})", re.IGNORECASE) for glyphs, words in (
    ("✓✔", "hecho"), ("–↷", "omitido|saltado"), ("↻~", "cambio|cambiado"), ("!▲⚠", "aviso"), ("✗✖", "error"))]
TIME_UNITS = json.loads((Path(__file__).resolve().parents[1] / "terminal-ui" / "time-units.json").read_text(encoding="utf-8"))
TIME_LIMITS = {unit["symbol"]: unit["maximum"] for unit in TIME_UNITS.values()}


def snapshot(process):
    return ScreenEmulator(process.rows, process.columns).feed(process.raw)


def active(snapshot_text, question, with_heading=False):
    return snapshot_text.rpartition(question)[2].splitlines()[0 if with_heading else 1:]


def rgb(color):
    """Los canales de un color de 24 bits o de los 240 fijos de la paleta de 256."""
    if len(color) == 3:
        return color
    index = color[0] - 16
    if index < 0:
        return None
    if index >= 216:
        return ((index - 216) * 10 + 8,) * 3
    return tuple(55 + 40 * level if level else 0 for level in (index // 36, index // 6 % 6, index % 6))


def is_muted(cell):
    """Texto atenuado: SGR 2 o un gris. El valor, el acento y los errores llevan color."""
    if cell == " " or not hasattr(cell, "style"):
        return False
    color = cell.style[0]
    if cell.faint or color == ANSI_GRAY:
        return True
    channels = rgb(color) if isinstance(color, tuple) and None not in color else None
    return bool(channels) and max(channels) - min(channels) <= GRAY_SPREAD and GRAY_RANGE[0] <= max(channels) <= GRAY_RANGE[1]


def inspect_field(report, current, question, step):
    """El renglón de la pregunta lleva solo lo escrito; la leyenda va debajo, separada por un renglón en blanco."""
    lines = current.viewport().splitlines()
    row = max((index for index, line in enumerate(lines) if question in line), default=None)
    if row is None:
        report.check("VIS041", False, step)
        return
    beside = current.screen[row][lines[row].rindex(question) + len(question):]
    legend = next((index for index in range(row + 1, len(lines)) if FIELD_KEYS.search(lines[index])), None)
    is_below = legend is not None and legend > row + 1 and not lines[legend - 1].strip()
    report.check("VIS041", not any(map(is_muted, beside)) and is_below, step, row + 1)


def read_value(profile, lines):
    text = "\n".join(lines)
    if profile == "segment":
        selected = re.findall(r"\[([^\]\n]+)\]", text)
        return selected[0] if len(selected) == 1 else None
    if profile == "number":
        match = re.search(r"−\s+(\d+)\s+\+", text)
        return int(match[1]) if match else None
    if profile == "range":
        match = re.search(r"(━*)(─*) +(\d+)%", text)
        if not match:
            return None
        width = len(match[1] + match[2])
        value = int(match[3])
        if width and 0 <= value <= 100 and abs(len(match[1]) - width * value / 100) <= 0.5:
            return value
    return None


def confirmation_choice(prompt):
    """Solo el foco de la pregunta activa o su marca de texto define qué hará Enter."""
    heading, _, controls = prompt.partition("\n")
    if "❯" in controls:
        buttons = re.findall(r"(❯ +)?(✅ +sí|❌ +no)\b", controls)
        focused = [label.split()[-1] for pointer, label in buttons if pointer]
        if len(focused) == 1 and {label.split()[-1] for _, label in buttons} == {"sí", "no"}:
            return focused[0]
        return None
    if "[S/n]" in heading:
        return "sí"
    if "[s/N]" in heading:
        return "no"
    return None


def confirmation_legend(text, focused):
    """Las teclas directas tienen su respuesta y Enter solo puede acompañar la que tiene foco."""
    if not focused:
        return False
    labels = re.findall(r"\b([sn])(?: */ *Enter)? +(sí|no)\b", text)
    return ({("s", "sí"), ("n", "no")} <= set(labels)
            and set(re.findall(r"\bEnter +(sí|no)\b", text)) == {focused})


def time_fields(text):
    """La fila puede partirse entre unidades completas. Rechaza otra separación o unidades mezcladas."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    rows = []
    for line in lines:
        if not line.startswith("["):
            break
        rows.append(line)
    row = " ".join(rows)
    fields = re.findall(r"\[ (0|[1-9][0-9]?) ([hms]) \]", row)
    if not fields or row != " ".join(f"[ {number} {symbol} ]" for number, symbol in fields):
        return {}
    if "".join(symbol for _, symbol in fields) not in "".join(TIME_LIMITS):
        return {}
    if any(int(number) > TIME_LIMITS[symbol] for number, symbol in fields):
        return {}
    return {symbol: int(number) for number, symbol in fields}


def inspect_time(report, text, send):
    """Prueba cada unidad sin enviar el Enter que cerraría la pregunta completa."""
    fields = time_fields(text)
    actions = ["↑/↓", "E", "Enter"] + (["←/→"] if len(fields) > 1 else [])
    valid = fields and all(re.search(r"(?<!\S)" + re.escape(key) + r"(?=\s|$)", text) for key in actions)
    report.check("VIS037", valid, "inicio")
    if not valid:
        return
    for index, (unit, value) in enumerate(fields.items()):
        if index:
            send("right")
        adjusted = time_fields(send("up"))
        returned = time_fields(send("down"))
        expected = (value + 1) % (TIME_LIMITS[unit] + 1)
        moves = adjusted == {**fields, unit: expected} and returned == fields
        report.check("CLI054", moves, unit)
        if not moves:
            return
    for _ in range(len(fields) - 1):
        send("left")
    first = next(iter(fields))
    if EMPTY not in send("E"):
        report.check("CLI055", False, "E")
        return
    invalid = str(TIME_LIMITS[first] + 1)
    if invalid + EMPTY not in send(invalid):
        report.check("CLI055", False, "edición")
        return
    rejected = send("enter")
    correctable = invalid + EMPTY in rejected and f"0 a {TIME_LIMITS[first]}" in rejected
    restored = correctable and time_fields(send("escape")) == fields
    report.check("CLI056", restored, "Esc")
    if not restored:
        return
    target = 1 if fields[first] != 1 else 2
    editing = EMPTY in send("e") and str(target) + EMPTY in send(str(target))
    applied = editing and time_fields(send("enter")) == {**fields, first: target}
    report.check("CLI055", applied, "Enter")


def inspect_control(report, process, options, settle):
    """Las rutas que confirman se ejecutan solo contra simulaciones elegidas por el llamador."""
    profile = options.profile

    def view():
        return active(snapshot(process).viewport(), options.at, profile in TEXT_PROFILES)

    def send(key):
        process.send(key, pause=settle)
        return "\n".join(view())

    initial = view()
    text = "\n".join(initial)
    offset = len(process.raw)
    if profile in TEXT_PROFILES and profile != "other":
        inspect_field(report, snapshot(process), options.at, profile)
    if profile == "time":
        inspect_time(report, text, send)
    elif profile == "placeholder":
        def hint_below():
            return any(options.hint in line for line in view()[1:])
        shown = [hint_below()]
        for key in ("x", "backspace"):
            send(key)
            shown.append(hint_below())
        report.check("CLI024", all(shown), profile)
    elif profile == "validation":
        send("12")
        invalid = send("enter")
        corrected = send("34")
        report.check("CLI040", ERROR_GLYPH.search(invalid) and "12" + EMPTY in invalid
                     and "1234" + EMPTY in corrected and not ERROR_GLYPH.search(corrected), profile)
    elif profile == "secret":
        masked = send(TEST_SECRET)
        report.check("CLI025", "•" * len(TEST_SECRET) in masked
                     and TEST_SECRET not in strip_ansi(process.raw[offset:]), profile)
    elif profile in ("digits", "integer"):
        signed = profile == "integer"
        expected = "-001" if signed else "001"
        edited = send(expected + "EeNn-")
        report.check("CLI026", "0–9" in text and expected + EMPTY in edited and "Solo se aceptan" in edited
                     and expected + "2" + EMPTY in send("2") and (not signed or "- al inicio" in text), profile)
        legend = "\n".join(view())
        erased = send("backspace")
        cleared = send("escape")
        report.check("CLI045", re.search(r"Backspace\s+borrar", legend) and re.search(r"Esc\s+vaciar", legend)
                     and expected + EMPTY in erased and expected + EMPTY not in cleared
                     and "7" + EMPTY in send("7") and "0017" + EMPTY not in "\n".join(view()), profile)
    elif profile in ("segment", "number", "range"):
        value = read_value(profile, initial)
        if value is None:
            report.check("CLI027", False, profile)
            return
        for key, sign in (("right", 1), ("left", -1)):
            send(key)
            following = read_value(profile, view())
            if profile == "segment":
                valid = following is not None and following != value
            else:
                low, high, step = (0, 100, 5) if profile == "range" else (1, 99, 1)
                valid = following == max(low, min(high, value + step * sign))
            report.check("CLI027", valid, profile)
            if not valid:
                return
            value = following
    elif profile == "color":
        current = snapshot(process)
        lines = current.viewport().splitlines()
        samples = [(row, line) for row, line in enumerate(lines) if re.match(r"^[❯ ] ███ +\S", line)]
        shades = {getattr(current.screen[row][2], "style", (None,))[0] for row, line in samples}
        report.check("VIS027", len(shades) == len(samples) >= 2 and None not in shades
                     and sum(line.startswith("❯") for _, line in samples) == 1, profile)
        codes = [re.search(r"#[0-9A-F]{6}$", line) for _, line in samples]
        positions = {width(line[:code.start()]) for (_, line), code in zip(samples, codes) if code}
        report.check("VIS031", samples and all(codes) and len(positions) == 1
                     and all(getattr(current.screen[row][2], "style", (None,))[0] == tuple(bytes.fromhex(code[0][1:]))
                             for (row, _), code in zip(samples, codes)), profile)
        heading = current.viewport().rpartition(options.at)[2].splitlines()[0]
        counter = re.search(r"(\d+)/(\d+)", heading)
        if counter and len(samples) < int(counter[2]):
            position, total = map(int, counter.groups())
            send("page_down")
            page = snapshot(process).viewport()
            send("page_up")
            previous = snapshot(process).viewport()
            report.check("CLI043", "PgUp/PgDn" in text and f"{min(total, position + len(samples))}/{total}" in page
                         and f"{position}/{total}" in previous, profile)
        else:
            report.check("CLI043", bool(counter), profile)
        send("+")
        preview = send("#5ec4b6")
        restored = send("escape")
        report.check("CLI044", "Vista previa" in preview and "#5EC4B6" in preview
                     and "Vista previa" not in restored and "███" in restored, profile)
    elif profile == "order":
        def items():
            return re.findall(r"^[❯ ] \d+\. (.+)$", "\n".join(view()), re.M)
        before = items()
        send("right")
        changed = items()
        send("left")
        report.check("CLI028", len(before) > 1 and changed == [before[1], before[0], *before[2:]]
                     and items() == before, profile)
    elif profile == "confirm":
        def selected():
            return confirmation_choice(snapshot(process).viewport().rpartition(options.at)[2])

        answer = selected()
        report.check("VIS030", confirmation_legend(text, answer), profile)
        error = send("x")
        report.check("CLI029", answer and selected() == answer and "Respondé s o n" in error, profile)
    elif profile in ("phrase", "production"):
        send("incorrecta")
        error = send("enter")
        report.check("CLI030", ("No coincide" in error or "no coincide" in error)
                     and (profile != "production" or "incorrecta" not in strip_ansi(process.raw[offset:])), profile)
    elif profile == "other":
        reached = send("end")
        # Dentro de una captura, «Volver atrás» y «Volver al menú principal» cierran la lista después de «Otro…».
        for _ in range(NAVIGATION_OPTIONS):
            if re.search(r"^❯ .*Otro", reached, re.M):
                break
            reached = send("up")
        report.check("CLI032", "Otro" in text and re.search(r"^❯ .*Otro", reached, re.M) and "volver a la lista" in send("enter"), profile)
        inspect_field(report, snapshot(process), options.at, profile)
    elif profile == "calendar":
        def calendar_view(key):
            process.send(key, pause=settle)
            return snapshot(process).viewport()
        report.check("CLI033", "Años" in calendar_view("a") and "Meses" in calendar_view("enter")
                     and "Días" in calendar_view("enter") and "Meses" in calendar_view("m"), profile)
    elif profile == "switches":
        def switches():
            current = snapshot(process)
            states = []
            for row, line in enumerate(current.viewport().splitlines()):
                match = re.match(r"^([❯ ]) (━● Sí|●─ No)\s+(.+)$", line)
                if match:
                    style = getattr(current.screen[row][2], "style", None)
                    states.append((match[1], match[2], match[3], style[0] if style else None))
            return states
        before = switches()
        send("space")
        changed = switches()
        send("space")
        differences = [(old, new) for old, new in zip(before, changed) if old != new]
        valid = (len(before) == len(changed) and len(differences) == 1 and before == switches()
                 and "Espacio" in text and sum(item[0] == "❯" for item in before) == 1)
        if valid:
            old, new = differences[0]
            valid = (old[0] == new[0] == "❯" and old[2] == new[2] and old[1] != new[1]
                     and old[3] and new[3] and old[3] != new[3])
        report.check("CLI034", valid, profile)
    elif profile == "table-layout":
        # Configuración aislada de la galería. En la tabla real no se generan filas ni columnas.
        first = send("shift_left")
        second = send("shift_right")
        report.check("CLI051", "Columna 1/5" in first and "Columna 2/5" in second
                     and "[Duración ↑]" in first and "[Duración ↑]" in second, profile)
        opened = send("v")
        send("left")
        hidden = send("space")
        applied = send("enter")
        report.check("CLI052", "5 visibles" in opened and "4 visibles" in hidden and "Columna 1/4" in applied, profile)
        send("v")
        send("r")
        send("enter")
        for _ in range(3):
            send("right")
        state = send("b")
        for key in ("down", "space", "down", "space"):
            send(key)
        selected = send("enter")
        for _ in range(3):
            send("left")
        send("b")
        send("right")
        send("20")
        combined = send("enter")
        union = send("y")
        reset = send("x")
        report.check("CLI053", "Filtrar · Estado" in state and "4/6" in selected and "2/6" in combined
                     and "4/6" in union and "1–6 de 6" in reset, profile)
    elif profile == "table-pages":
        sizes = send("t")
        report.check("CLI047", all(item in sizes for item in ("Filas por página", "[10]", "Otro…"))
                     and "[20]" in send("right") and "Página 1/5" in send("enter"), profile)
        send("t")
        send("end")
        custom = send("enter")
        send("37")
        page = send("enter")
        moved = send("down")
        interval = re.search(r"2–(\d+) de 100", moved)
        report.check("CLI050", interval and "↑ 1 más" in moved
                     and f"↓ {37 - int(interval[1])} más" in moved, profile)
        report.check("CLI048", "Otro tamaño" in custom and "Página 1/3" in page
                     and "37 filas/pág." in page and "2–" in moved
                     and "75–" in send("end"), profile)
    elif profile == "table-demo":
        def page():
            body = "\n".join(view())
            values = [(match[1], int(match[2])) for match in re.finditer(r"^ +(.+?) {2,}(\d+) s(?: +|$)", body, re.M)]
            return body, values

        first, beginning = page()
        labels = ("←/→ columna", "↑/↓ filas", "s ordenar", "Shift+S sin orden", "PgUp/PgDn página", "G ir a página",
                  "F +filas", "C +columnas", "T filas/pág.", "P páginas", "Inicio/Fin extremos", "Enter listo")
        legend = " ".join(first.split())
        key_spans = [re.search(r"\b" + key + r" +", line) for key, action in (("V", "columnas"), ("B", "filtrar"), ("Y", "Y/O"), ("X", "limpiar"))
                     for line in first.splitlines() if key + "  " + action in line]
        if options.columns >= 100:
            report.check("VIS036", len(key_spans) == 4 and all(key_spans)
                         and len({span.start() for span in key_spans}) == 1 and " · Shift+" not in first, profile)
        menu_key = re.search(r"(?<!\S)(F1|⌃X) menú", legend)
        report.check("VIS032", menu_key and all(label in legend for label in labels), profile)
        current = snapshot(process)
        lines = current.viewport().splitlines()
        heading = next((row for row, line in enumerate(lines) if "[Duración ↑]" in line), None)
        highlighted = False
        if heading is not None and heading + 3 < len(lines):
            column = lines[heading].index("[Duración ↑]")
            styles = [getattr(current.screen[row][column], "style", None) for row in range(heading, heading + 4)]
            highlighted = all(style and style[0] for style in styles) and len({style[0] for style in styles}) == 1
        report.check("VIS033", highlighted and "6 filas · 5 columnas" in current.viewport()
                     and "1–3 de 6 · Columna 2/5" in first, profile)
        send("page_down")
        second, end = page()
        send("s")
        reversed_page, descending = page()
        send("page_down")
        _, rest = page()
        rows = beginning + end
        report.check("CLI035", beginning and end and "Página 1/2" in first and "Página 2/2" in second
                     and beginning != end, profile)
        report.check("CLI046", "Página 1/2" in send("home") and "Página 2/2" in send("end"), profile)
        report.check("CLI036", rows and "↑" in first and "↓" in reversed_page and "Página 1/2" in reversed_page
                     and rows == sorted(rows, key=lambda item: item[1])
                     and descending + rest == sorted(rows, key=lambda item: item[1], reverse=True), profile)
        send("s")
        original = page()[1]
        send("right")
        sorted_again = send("s")
        unchanged = send("0")
        reset = send("S")
        report.check("CLI041", "[Pruebas ↑]" in unchanged and "[Pruebas ↑]" in sorted_again and "[Pruebas]" in reset
                     and original == page()[1] and "Duración ↑" not in reset, profile)
        for key, number, marker in (("f", "6", "Página 1/4"), ("g", "3", "Página 3/4"),
                                    ("c", "2", "Columna 7/7"), ("t", "4", "Página 1/3"), ("p", "4", "Página 1/4")):
            send(key)
            send(number)
            report.check("CLI042", marker in send("enter"), key)
    elif profile == "tree":
        directories = re.findall("▾ 📂 (.+)", text)
        folded = send("space")
        report.check("CLI037", len(directories) >= 2 and f"▸ 📁 {directories[0]}" in folded
                     and f"▾ 📂 {directories[1]}" in folded and folded.count("📄") < text.count("📄")
                     and send("space") == text, profile)
    elif profile == "states":
        current = snapshot(process)
        colors = set()
        for state in STATES:
            for row, line in enumerate(current.viewport().splitlines()):
                match = state.match(line)
                if match:
                    cell = current.screen[row][match.start(1)]
                    style = getattr(cell, "style", None)
                    if style and (style[0] or cell.faint):
                        colors.add(style[0] or "atenuado")
        report.check("VIS028", len(colors) == 5, profile)
    elif profile == "summary":
        current = snapshot(process).viewport()
        report.check("VIS029", all(marker in current for marker in ("╭─", "─╮", "╰─", "─╯")) and re.search("[✓✔]", current)
                     and len(re.findall(r"│ [\U0001f300-\U0001faff\u2300-\u27bf]", current)) >= 2, profile)
    elif profile == "progress":
        # Solo los cuadros reales del proceso. Evitar capturar un porcentaje del encabezado o de otra tarea.
        process.send("r", pause=settle)
        offset = len(process.visible)
        try:
            process.expect("100%", options.timeout, after=offset)
        except AssertionError:
            report.check("CLI038", False, profile)
            return
        history = process.visible[offset:]
        percentages = [int(value) for value in re.findall(r"(\d+)%", history)]
        steps = re.findall(r"\[([123])/3\] (\S+) (\w+)", history)
        report.check("CLI038", len(set(percentages)) > 2 and percentages == sorted(percentages)
                     and percentages[-1] == 100 and {step[0] for step in steps} == {"1", "2", "3"}
                     and len({step[2] for step in steps}) >= 3 and len({step[1] for step in steps}) >= 3
                     and len(re.findall("[✓✔]", "\n".join(view()))) >= 3, profile)
    elif profile == "radio":
        def marks():
            return re.findall(r"^([❯ ]) ([◯◉]) (.+)$", "\n".join(view()), re.M)
        before = marks()
        if not before:
            # Un select también es una selección exclusiva: el foco es la única marca y Enter la confirma.
            pointers = lambda: [line for line in view() if line.startswith("❯ ")]  # noqa: E731
            first = pointers()
            send("down")
            moved = pointers()
            send("up")
            returned = pointers()
            report.check("CLI039", len(first) == len(moved) == 1 and first != moved and returned == first, profile)
            return
        send("down")
        moved = marks()
        send("space")
        after = marks()
        report.check("CLI039", len(before) == len(moved) == len(after) >= 2
                     and [item[1:] for item in before] == [item[1:] for item in moved]
                     and moved != before and sum(item[1] == "◉" for item in before) == 1
                     and sum(item[1] == "◉" for item in after) == 1
                     and any(item[:2] == ("❯", "◉") for item in after), profile)
