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
    "CLI016": ("No se encontró la lista", "Usá el perfil choices sobre una lista activa con el puntero ❯."),
    "CLI017": ("Falta la posición o la ayuda de página", "Mostrá posición/total y PgUp/PgDn al tener opciones fuera de la ventana."),
    "CLI018": ("El contador y el desplazamiento no coinciden", "Indicá ↑ N más y ↓ N más con el total oculto en cada dirección."),
    "CLI019": ("La tecla de página no movió el foco esperado", "Avanzá o retrocedé por el tamaño de la ventana y frená en los extremos."),
    "CLI020": ("La tecla de salida no permite salir desde el índice", "Anunciá F1 salir (⌃X en macOS) y terminá con código 0 restaurando el cursor."),
    "CLI021": ("La escala de estrellas no corresponde al valor", "Mostrá cinco posiciones, primero ★ y después ☆, y seleccioná entre una y cinco."),
    "CLI022": ("Las flechas no ajustan de a una estrella", "Usá ← y →, respetando los extremos 1 y 5."),
    "CLI023": ("No se confirmó la puntuación", "Al pulsar Enter mostrá el valor elegido como N/5."),
    "CLI024": ("Pista de entrada incorrecta", "Mostrá el ejemplo en vacío, ocultalo al escribir y reponelo al borrar."),
    "CLI025": ("Entrada sensible expuesta", "Enmascará cada carácter y omití el valor en el resumen."),
    "CLI026": ("El campo acepta letras o no avisa", "Aceptá 0–9 y un único - inicial en integer. Conservá los ceros y avisá al descartar otro carácter."),
    "CLI027": ("Ajuste horizontal inconsistente", "Mantené un solo segmento activo y actualizá el valor y la barra dentro de los límites."),
    "CLI028": ("No se conserva el orden", "Mové la opción enfocada con ←/→ y conservá su foco."),
    "CLI029": ("Confirmación ambigua", "Mostrá [s/N] y rechazá respuestas inválidas."),
    "CLI030": ("Confirmación exacta incorrecta", "Rechazá la entrada incorrecta sin continuar y enmascará la de producción."),
    "CLI031": ("Filtro incorrecto", "Buscá sin distinguir mayúsculas ni tildes y limpiá con Esc."),
    "CLI032": ("Falta el valor libre", "Agregá Otro… con entrada editable y Esc para volver."),
    "CLI033": ("Calendario sin navegación jerárquica", "Permití elegir año, mes y día con las flechas y Enter."),
    "VIS027": ("Muestras de color incompletas", "Usá una muestra distinta por fila con nombre visible y un único foco."),
    "CLI034": ("Interruptores inconsistentes", "Espacio cambia solo el interruptor enfocado. Distinguí sus estados por posición, color y Sí/No."),
    "CLI035": ("Paginación incorrecta", "Mostrá la página actual y el total y permití pasar a los siguientes registros."),
    "CLI036": ("Orden parcial o sin indicador", "Ordená la tabla completa antes de paginar e indicá la dirección en el encabezado."),
    "CLI037": ("El árbol pierde el estado", "Plegá solo la rama enfocada. Conservá las demás y restaurá los hijos al abrir."),
    "CLI038": ("Progreso incompleto", "Mostrá etapa, spinner, texto y porcentaje creciente. Al 100 % dejá la lista de etapas terminadas."),
    "CLI039": ("Selección exclusiva incorrecta", "Separá el foco de la marca. Espacio selecciona una única opción en el grupo de radio."),
    "VIS028": ("Estados indistinguibles", "Combiná un símbolo, una palabra y un color por estado."),
    "VIS029": ("Resumen incompleto", "Destacá el resultado en el borde de una sola caja y alineá las métricas con íconos."),
    "VIS030": ("Leyenda sí/no incompleta", "Incluí s sí, n no y el valor de Enter según el predeterminado."),
    "CLI040": ("No se puede corregir el valor", "Mostrá el error junto al campo y conservá el texto editable hasta validarlo."),
    "CLI041": ("La tabla no recuperó su orden", "Seleccioná una columna con ←/→ y alterná ascendente, descendente y sin ordenar. Shift+S restaura la secuencia inicial."),
    "CLI042": ("No se pudo configurar la tabla", "Recalculá los totales al cambiar filas, columnas, tamaño y página de destino."),
    "VIS031": ("Hexadecimal ausente, desalineado o incorrecto", "Mostrá #RRGGBB alineado y del mismo color que la muestra en truecolor."),
    "CLI043": ("Paginación de colores incorrecta", "Mostrá posición/total y permití ir y volver con PgDn/PgUp."),
    "CLI044": ("No hay vista previa reversible", "Abrí el alta con +, mostrá el RGB y permití volver con Esc sin guardar."),
    "CLI045": ("Borrado de números incorrecto", "Anunciá Backspace borrar y Esc vaciar. Backspace quita un carácter y Esc borra también el signo."),
    "CLI047": ("Falta el segmento de filas por página", "T muestra tamaños habituales y Otro… con la cantidad activa resaltada."),
    "CLI048": ("El tamaño personalizado no se conserva", "Aplicá el entero elegido y permití desplazarse dentro de la página sin reducir su tamaño lógico."),
    "CLI046": ("Inicio o Fin no llega al extremo", "Usá Inicio y Fin para ir a la primera y última página."),
    "VIS032": ("Leyenda de tabla incompleta", "Mostrá los atajos de columna, orden, navegación, tamaño, filas, columnas, páginas, confirmación y salida."),
    "VIS033": ("La tabla no identifica la columna activa o el rango", "Resaltá el título entre corchetes y los valores de la columna. Incluí los totales y el intervalo visible."),
    "CLI049": ("Tabla no identificada", "Usá una captura de la tabla con encabezado y datos, dos espacios o separadores verticales."),
    "VIS034": ("Columnas desalineadas", "Mantené el número de columnas y alineá cada una a izquierda o derecha por celdas visibles."),
    "CLI050": ("El desplazamiento de página no coincide", "Mostrá ↑ N más y ↓ N más para las filas ocultas de la página actual."),
    "VIS035": ("Leyenda alejada del nombre", "Anclá las dos columnas al borde del dibujo y no al borde de la terminal."),
    "CLI051": ("La columna pierde su posición", "Shift+←/→ mueve la columna, su foco, su filtro y su orden."),
    "CLI052": ("No se actualizan las columnas", "En V mové con ←/→, alterná con Espacio, aplicá con Enter y descartá con Esc."),
    "CLI053": ("Combinación de filtros incorrecta", "Filtrá por la identidad de la columna, antes de ordenar y paginar. Permití alternar Y/O y limpiar."),
    "VIS036": ("Leyenda extensa sin columnas", "Separá los atajos largos en columnas verticales alineadas por ancho disponible."),
    "VIS024": ("Falta el emoji de una opción", "Anteponé un emoji a cada etiqueta en la lista con color."),
    "VIS025": ("Las descripciones no están alineadas", "Medí las etiquetas con emoji en celdas visibles y alineá el inicio de las descripciones."),
    "VIS026": ("El foco no usa el acento esperado", "Aplicá el color solicitado al puntero activo en truecolor."),
    "VIS001": ("Decoración en salida plana", "Desactivá ANSI, animaciones y movimientos del cursor cuando el stream no admite color."),
    "VIS002": ("Fila demasiado ancha", "Medí el ancho visible, acortá la descripción o apilá los datos antes de llegar al borde."),
    "VIS003": ("El cursor quedó oculto", "Restaurá la visibilidad del cursor en finally, también ante Ctrl+C."),
    "VIS004": ("Pantalla alternativa sin restaurar", "Devolvé la pantalla original al salir con unpin() en finally."),
    "VIS005": ("Cuadro sin cerrar", "Emparejá cada apertura DEC 2026 con su cierre en la misma escritura."),
    "VIS006": ("Borrado antes de pintar", "Sobrescribí primero las filas del encabezado y borrá solo el sobrante con CSI K."),
    "VIS007": ("Faltan controles del encabezado", "Mostrá efecto, modo, paleta y pausa con las teclas de la plataforma en la línea del encabezado."),
    "VIS008": ("Encabezado sin movimiento comprobable", "Usá el módulo de encabezado fijo con cuadros sincronizados y activá truecolor para la prueba."),
    "VIS009": ("La pausa no detiene el encabezado", "Al pausar dejá el nombre quieto, suspendé la rotación y ofrecé reanudar."),
    "VIS014": ("Orden del encabezado incorrecto", "En terminales anchas alineá los atajos junto al nombre. En las demás dejá una fila vacía antes de la leyenda. Reservá dos filas antes de la versión."),
    "VIS015": ("Teclas sin el mismo estilo", "Usá el mismo color de texto, fondo, negrita y espacio a ambos lados en todas las teclas."),
    "VIS016": ("Cuenta regresiva incorrecta", "Mostrá los segundos restantes junto a auto, actualizalos cada segundo y ocultalos en manual."),
    "VIS019": ("Faltan combinaciones en la leyenda", "Incluí los ocho atajos de la plataforma según el contrato del encabezado fijo."),
    "VIS020": ("No se recuperó la paleta anterior", "Recorré el catálogo en sentido inverso con Shift+F4 (⌃B en macOS)."),
    "VIS021": ("El selector no muestra la vista previa o no vuelve", "Ctrl+F2 y Ctrl+F4 (⌃E y ⌃G en macOS) abren listas. ↑/↓ previsualizan y Esc restaura la selección sin contestar la pregunta."),
    "VIS023": ("Efecto o paleta inicial inesperados", "Usá brillo y Tokyo Night. Si elegiste otro efecto, indicá --initial-effect."),
    "VIS022": ("El selector no se superpone como modal", "Mostrá la lista en un marco centrado debajo del encabezado, sobre la pregunta existente."),
    "VIS018": ("Modo inicial inesperado", "Iniciá en manual salvo elección automática explícita. Verificá --initial-mode."),
    "VIS017": ("Falta una tecla solicitada", "Comprobá el estado de la pregunta y las etiquetas indicadas con --key."),
    "VIS012": ("El atajo no alternó el modo", "Conectá F3 (⌃T en macOS) a la sesión del encabezado y mostrá manual o auto según el estado actual."),
    "VIS013": ("El atajo no cambió la paleta", "Registrá F4 (⌃F en macOS) y mostrá el nombre de la nueva paleta en el encabezado."),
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


MAC_LABELS = {
    "F2": "⌃N", "F3": "⌃T", "F4": "⌃F", "F5": "⌃R",
    "Shift+F2": "⌃P", "Ctrl+F2": "⌃E", "Shift+F4": "⌃B", "Ctrl+F4": "⌃G",
}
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
    stable = settled.viewport().splitlines() if settled else lines
    metadata = next((index for index, line in enumerate(lines) if METADATA.match(line)), len(lines))
    matches = [(row, match) for row, line in enumerate(lines[:metadata])
               for match in re.finditer(r"(?<!\S)(?:(?:(?:Shift|Ctrl)\+)?F[2-5]|⌃[A-Z])(?=\s|$)", line)]
    aliases = {label: key for key, label in MAC_LABELS.items()} if any(
        match[0].startswith("⌃") for _, match in matches) else {}
    names = [aliases.get(match[0], "" if aliases else match[0]) for _, match in matches]
    report.check("VIS007", all(key in names for key in FUNCTION_KEYS), "encabezado")
    extras = ["Shift+F2", "Ctrl+F2", "Shift+F4", "Ctrl+F4"]
    report.check("VIS019", sorted(names) == sorted([*FUNCTION_KEYS, *extras]), "leyenda")
    if not matches:
        report.check("VIS014", False, "encabezado")
        return
    row = matches[0][0]
    end = matches[-1][0]
    wide = current.columns >= 132
    if wide:
        expected = [["F2", "F4"], ["Shift+F2", "Shift+F4"], ["Ctrl+F2", "Ctrl+F4"], ["F3", "F5"]]
        left = matches[0][1].start()
        edge = max((len(line[:max(0, left - 1)].rstrip()) for line in stable[row:max(row, metadata - 2)]), default=0)
        report.check("VIS035", edge > 0 and 1 <= left - edge <= 6, "leyenda", row + 1)
        location = row == 1 and end < metadata - 2
    else:
        count = 4 if current.columns >= 80 else 2 if current.columns >= 44 else 1
        keys = [*FUNCTION_KEYS, *extras]
        expected = [keys[index:index + count] for index in range(0, len(keys), count)]
        location = row >= 2 and stable[row - 2].strip() and not lines[row - 1].strip() and metadata == end + 3
    actual = [[name for (index, _), name in zip(matches, names) if index == number] for number in range(row, end + 1)]
    ordered = (metadata < len(lines) and metadata >= 2 and location and actual == expected
               and not lines[metadata - 1].strip()
               and (not lines[metadata - 2].strip() or re.match(r"^\s*[✦⚠]\s+\S", lines[metadata - 2])))
    report.check("VIS014", ordered, "encabezado", row + 1)
    positions = [(index, *match.span()) for index, match in matches]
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
