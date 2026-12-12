"""Reglas públicas de cli-audit. Cada hallazgo conserva su ID y explica la reparación."""

import json
import re
import unicodedata

from pty_harness import strip_ansi

RULES = {
    "CLI001": ("Indicador de selección incorrecto", "Usá ◯ para opciones libres y ◉ para las marcadas. Reservá [ ] y [x] para texto plano."),
    "CLI002": ("Foco ambiguo", "Mostrá ❯ en una única opción y mantenelo separado de la marca."),
    "CLI003": ("Falta la guía de teclas", "Mostrá ↑/↓ para mover, Espacio para marcar y Enter para confirmar junto a la lista."),
    "CLI004": ("Falta el total de marcas", "Mostrá el contador de opciones marcadas junto a la pregunta, incluso cuando vale cero."),
    "CLI005": ("Espacio no alterna la opción enfocada", "Cambiá solo la marca de la fila enfocada y conservá el foco al redibujar."),
    "CLI006": ("La flecha no mueve el foco", "Mové ❯ a la opción siguiente sin perder las marcas existentes."),
    "CLI007": ("Contador desactualizado", "Actualizá el total al marcar y desmarcar, incluyendo las opciones ocultas por el filtro."),
    "CLI008": ("La cancelación no devuelve el código esperado", "Capturá Ctrl+C, limpiá la pregunta y salí con 130."),
    "CLI009": ("La salida no es un documento JSON", "Escribí un solo documento JSON en stdout. Mandá diagnósticos y progreso a stderr."),
    "CLI010": ("Código de salida inesperado", "Revisá el contrato de salida para la operación y usá --exit para indicar el valor esperado."),
    "CLI011": ("El comando no terminó a tiempo", "Evitá preguntas sin TTY o en CI. Acotá las esperas y comprobá el modo agente."),
    "CLI012": ("Falta la pregunta esperada", "Revisá el paso, el tamaño, la detección de agente y el texto indicado con --at o --step."),
    "CLI013": ("Cambió una marca ajena al foco", "Al pulsar Espacio conservá el estado de las demás filas de la selección."),
    "CLI014": ("La lista no volvió al estado inicial", "Al alternar dos veces la misma opción restaurá las marcas y el foco."),
    "CLI015": ("La selección y el contador no coinciden", "Si se ven todas las opciones, el total debe coincidir con la cantidad de ◉."),
    "VIS001": ("Decoración en salida plana", "Desactivá ANSI, animaciones y movimientos del cursor cuando el stream no admite color."),
    "VIS002": ("Fila demasiado ancha", "Medí el ancho visible, acortá la descripción o apilá los datos antes de llegar al borde."),
    "VIS003": ("El cursor quedó oculto", "Restaurá la visibilidad del cursor en finally, también ante Ctrl+C."),
    "VIS004": ("Pantalla alternativa sin restaurar", "Devolvé la pantalla original al salir con unpin() en finally."),
    "VIS005": ("Cuadro sin cerrar", "Emparejá cada apertura DEC 2026 con su cierre en la misma escritura."),
    "VIS006": ("Borrado antes de pintar", "Sobrescribí primero las filas del encabezado y borrá solo el sobrante con CSI K."),
    "VIS007": ("Faltan controles del encabezado", "Mostrá F2 efecto, F3 modo, F4 paleta y F5 pausa en la línea del encabezado."),
    "VIS008": ("Encabezado sin movimiento comprobable", "Usá el módulo de encabezado fijo con cuadros sincronizados y activá truecolor para la prueba."),
    "VIS009": ("La pausa no detiene el encabezado", "Con F5 dejá el nombre quieto, suspendé la rotación y ofrecé reanudar."),
    "VIS014": ("Orden del encabezado incorrecto", "Dejá una fila entre la animación y F2–F5 y reservá dos filas antes de vX.Y.Z · descripción. Solo la primera admite el aviso."),
    "VIS015": ("Teclas sin el mismo estilo", "Usá el mismo color de texto, fondo, negrita y espacio a ambos lados en todas las teclas."),
    "VIS016": ("Cuenta regresiva incorrecta", "Mostrá los segundos restantes junto a auto, actualizalos cada segundo y ocultalos en manual."),
    "VIS019": ("Faltan combinaciones en la leyenda", "Incluí Shift+F2, Ctrl+F2, Shift+F4 y Ctrl+F4 debajo de F2–F5."),
    "VIS020": ("Shift+F4 no recuperó la paleta", "Recorré el catálogo en sentido inverso con Shift+F4."),
    "VIS021": ("El selector no muestra la vista previa o no vuelve", "Ctrl+F2 y Ctrl+F4 abren listas. ↑/↓ previsualizan y Esc restaura la selección sin contestar la pregunta."),
    "VIS023": ("Efecto o paleta inicial inesperados", "Usá brillo y Tokyo Night. Si elegiste otro efecto, indicá --initial-effect."),
    "VIS022": ("El selector no se superpone como modal", "Mostrá la lista en un marco centrado debajo del encabezado, sobre la pregunta existente."),
    "VIS018": ("Modo inicial inesperado", "Iniciá en manual salvo elección automática explícita. Verificá --initial-mode."),
    "VIS017": ("Falta una tecla solicitada", "Comprobá el estado de la pregunta y las etiquetas indicadas con --key."),
    "VIS012": ("F3 no alternó el modo", "Conectá F3 a la sesión del encabezado y mostrá manual o auto según el estado actual."),
    "VIS013": ("F4 no cambió la paleta", "Registrá F4 y mostrá el nombre de la nueva paleta en el encabezado."),
    "VIS010": ("El menú interactivo no distingue el foco con color", "Aplicá el acento al foco en terminales con color y conservá el puntero."),
    "VIS011": ("La pausa interrumpió la pregunta", "Dejá los atajos en el único lector y conservá la pregunta en el bloque vivo."),
}

BOX = re.compile(r"^\s*(?:[❯>›→]\s*)?(\[[ xX✓]\]|[☑☐☒□■●○◉◯])\s+")
FOCUS = re.compile(r"^\s*❯\s+([◯◉])\s+(.+)$")
COUNT = re.compile(r"\b(\d+)\s+marcadas?\b", re.I)
BEGIN, END = "\x1b[?2026h", "\x1b[?2026l"


class Report:
    def __init__(self, profile):
        self.profile = profile
        self.checked = set()
        self.findings = []

    def check(self, code, passed, step, row=None, actual=None):
        self.checked.add(code)
        if not passed:
            message, fix = RULES[code]
            self.findings.append(dict(rule=code, severity="error", step=step, row=row, actual=actual, message=message, fix=fix))

    def result(self):
        failed = {item["rule"] for item in self.findings}
        return dict(schemaVersion=1, profile=self.profile, passed=sorted(self.checked - failed),
                    unchecked=sorted(RULES.keys() - self.checked), findings=self.findings)


def checklist(report, current):
    """Revisa la pantalla vigente y excluye las filas borradas del historial."""
    screen = current.viewport()
    boxes = []
    for row, line in enumerate(screen.splitlines(), 1):
        match = BOX.match(line)
        if match:
            boxes.append(match[1])
            report.check("CLI001", match[1] in ("◯", "◉"), "lista", row, match[1])
    if not boxes:
        report.check("CLI001", False, "lista", actual="sin indicadores reconocibles")
    report.check("CLI002", len(focused(screen)) == 1, "lista")
    report.check("CLI003", all(key in screen for key in ("↑", "↓", "Espacio", "Enter")), "lista")
    counter = COUNT.search(screen)
    report.check("CLI004", counter is not None, "lista")
    if counter and boxes and not re.search(r"[↑↓] \d+ más|›", screen):
        report.check("CLI015", int(counter[1]) == boxes.count("◉"), "lista", actual=int(counter[1]))
    for row, line in enumerate(screen.splitlines()):
        match = FOCUS.match(line)
        if match:
            columns = [line.index("❯"), match.start(2)]
            report.check("VIS010", any(current.colored(row, column) for column in columns), "lista", row + 1)


def preserved_marks(before, after):
    """Las opciones fuera de la ventana siguen contando aunque el scroll oculte su marca."""
    def marks(snapshot):
        return {line[match.end():]: match[1] for line in snapshot.splitlines() if (match := BOX.match(line))}

    previous, current = COUNT.search(before), COUNT.search(after)
    if previous and (not current or previous[1] != current[1]):
        return False
    old, new = marks(before), marks(after)
    return all(old[label] == new[label] for label in old.keys() & new.keys())


def focused(screen):
    return [match.groups() for line in screen.splitlines() if (match := FOCUS.match(line))]


def toggled(report, before, after, step):
    old, new = focused(before), focused(after)
    changed = len(old) == len(new) == 1 and old[0][1] == new[0][1] and old[0][0] != new[0][0]
    report.check("CLI005", changed, step)
    other_rows = lambda text: [line.strip() for line in text.splitlines() if BOX.match(line) and not FOCUS.match(line)]
    report.check("CLI013", other_rows(before) == other_rows(after), step)
    previous, current = COUNT.search(before), COUNT.search(after)
    if previous and old:
        delta = 1 if old[0][0] == "◯" else -1
        report.check("CLI007", current and int(current[1]) == int(previous[1]) + delta, step)


def terminal(report, raw):
    for code, mode, start, end in (("VIS003", "25", "l", "h"), ("VIS004", "1049", "h", "l")):
        prefix = "\x1b[?" + mode
        if prefix + start in raw:
            report.check(code, raw.rfind(prefix + end) > raw.rfind(prefix + start), "salida")
    if BEGIN in raw or END in raw:
        controls = re.findall(r"\x1b\[\?2026[hl]", raw)
        report.check("VIS005", controls == [BEGIN, END] * (len(controls) // 2), "salida")


FUNCTION_KEYS = ("F2", "F3", "F4", "F5")
PROMPT_KEY = re.compile(r"(?<!\S)(?:↑/↓|↑↓|↑|↓|Espacio|Enter|escribí|Esc|Backspace|s|n)(?=\s+(?:mover|marcar|confirmar|elegir|filtrar|limpiar|volver|borrar|vaciar|sí|no)\b)", re.I)
METADATA = re.compile(r"^\s*v\d[\w.+-]*\s+·\s+\S")


def key_styles(report, current, positions):
    """Compara las celdas visibles de cada tecla, incluido el margen interior."""
    reference = None
    for row, start, end in positions:
        cells = current.screen[row]
        style = getattr(cells[start], "style", None)
        if reference is None:
            reference = style
        valid = (style and style == reference and style[1] and style[2]
                 and start > 0 and end < len(cells) and cells[start - 1] == cells[end] == " "
                 and all(getattr(cell, "style", None) == style for cell in cells[start - 1:end + 1]))
        report.check("VIS015", valid, "teclas", row + 1)


def custom_keys(report, current, keys):
    """Busca etiquetas literales sin suponer idioma, acciones ni secuencias de teclado."""
    lines = current.viewport().splitlines()
    positions = []
    for key in keys:
        pattern = re.compile(r"(?<![\w+])" + re.escape(key) + r"(?![\w+])")
        found = [(row, *match.span()) for row, line in enumerate(lines) for match in pattern.finditer(line)]
        report.check("VIS017", bool(found), "teclas")
        positions.extend(found)
    key_styles(report, current, positions)


def header_layout(report, current, settled=None):
    lines = current.viewport().splitlines()
    controls = [(row, match) for row, line in enumerate(lines) for match in re.finditer(r"(?<!\+)\bF[2-5]\b", line)]
    report.check("VIS007", {match[0] for _, match in controls} == set(FUNCTION_KEYS), "encabezado")
    if not controls:
        return
    row = controls[0][0]
    end = row
    modifiers = []
    while end + 1 < len(lines):
        matches = list(re.finditer(r"\b(?:Shift|Ctrl)\+F[24]\b", lines[end + 1]))
        if not matches:
            break
        end += 1
        modifiers.extend((end, match) for match in matches)
    report.check("VIS019", [match[0] for _, match in modifiers] == ["Shift+F2", "Ctrl+F2", "Shift+F4", "Ctrl+F4"], "leyenda")
    # Una animación puede dejar vacía la última fila de un cuadro. En pausa se ve el nombre entero.
    stable = settled.viewport().splitlines() if settled else lines
    ordered = ([(index, match[0]) for index, match in controls] == [(row, key) for key in FUNCTION_KEYS]
               and row >= 2 and end < len(lines) - 3 and stable[row - 2].strip() and not lines[row - 1].strip()
               and (not lines[end + 1].strip() or re.match(r"^\s*[✦⚠]\s+\S", lines[end + 1]))
               and lines[row].lstrip().startswith("F2") and not lines[end + 2].strip()
               and METADATA.match(lines[end + 3]))
    report.check("VIS014", ordered, "encabezado", row + 1)
    positions = [(index, *match.span()) for index, match in controls + modifiers]
    positions.extend((index, *match.span()) for index, line in enumerate(lines) if index > row + 1
                     for match in PROMPT_KEY.finditer(line))
    key_styles(report, current, positions)


def launcher(report, raw, current, settled=None):
    header_layout(report, current, settled)
    frames = [part.split(END)[0] for part in raw.split(BEGIN)[1:] if "\x1b7" in part.split(END)[0]]
    report.check("VIS008", len(set(frames)) > 1, "animación")
    report.check("VIS006", not re.search(r"\x1b\[2J|\x1b\[\d+;1H\x1b\[2K", raw), "animación")


def plain(report, output, columns, step):
    report.check("VIS001", "\x1b" not in output and "\r" not in output.replace("\r\n", ""), step)
    for row, line in enumerate(strip_ansi(output).splitlines(), 1):
        width = sum(0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in "WF" else 1
                    for char in line.expandtabs(8))
        report.check("VIS002", width <= columns, step, row, width)


def machine(report, output):
    try:
        json.loads(output, parse_constant=lambda token: int(token))
    except ValueError:
        report.check("CLI009", False, "stdout")
    else:
        report.check("CLI009", True, "stdout")
