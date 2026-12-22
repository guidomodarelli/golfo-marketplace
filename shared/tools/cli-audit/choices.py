"""Reglas observables para la lista enfocada. No se incluyen etiquetas del usuario en los informes."""
import re
import unicodedata

from rules import available_keys

POINTER = "❯"
ROW = re.compile(r"^(?:❯ |  )(?:[◯◉] )?(\S.*)$")
EMOJI = re.compile(
    r"^(?:[\U0001f000-\U0001faff\u2600-\u27bf⌚⌛⏩-⏳⏸-⏺⬛⬜⭐⭕]|[↔-↙↩↪⬅-⬇]\ufe0f)[^ ]* +\S"
)
SCROLL = re.compile(r"^\s*([↑↓]) (\d+) más\s*$")
COUNTER = re.compile(r"\b(\d+)(?:/| de )(\d+)\b")
DETAIL = re.compile(r" {2,}(?=\S)")
GROUP_TITLE = re.compile(r"^── \S")
SUBGROUP_TITLE = re.compile(r"^  ── \S")
# Lo escrito en el filtro va después de la pregunta: `? Acción › cop`.
FILTERED = re.compile(r"^\? .+ › \S")
ANSWERED = re.compile(r"^\s*[✓✔+] .+? › (.+?)\s*$")
ICON = re.compile(r"^[^\w¿(]+ +")
# Los comandos de la captura no son respuestas de la pregunta.
NAVIGATION_LABELS = {"Volver atrás", "Volver al menú principal"}
# Son un rol fijo de la interfaz: llevan el ícono de la fuente (área de uso privado) o su respaldo de una celda.
NAVIGATION_ICON = re.compile(r"^[\ue000-\uf8ff←⌂] +\S")
MINIMUM_GROUPED_OPTIONS = 6
MINIMUM_GROUPS = 2


def width(label):
    """Cuenta una unión de emojis y una bandera como un solo glifo de dos celdas."""
    cells = 0
    joined = False
    previous = ""
    for character in label:
        if character == "\ufe0f" and previous and unicodedata.east_asian_width(previous) not in "WF":
            cells += 1
        if character == "\u200d":
            joined = True
        elif joined:
            joined = False
        elif not (unicodedata.combining(character) or character == "\ufe0f" or "🏻" <= character <= "🏿"):
            cells += 2 if unicodedata.east_asian_width(character) in "WF" else 1
        previous = character
    return cells


def is_option(lines, row):
    return 0 <= row < len(lines) and bool(ROW.match(lines[row])) and not SCROLL.match(lines[row]) and not is_subtitle(lines, row)


def is_title(lines, row):
    return 0 <= row < len(lines) and bool(GROUP_TITLE.match(lines[row]))


def is_subtitle(lines, row):
    return 0 <= row < len(lines) and bool(SUBGROUP_TITLE.match(lines[row]))


def list_rows(lines, focus):
    """Filas de las opciones, de los títulos de grupo y de los de subgrupo alrededor del foco. Un título, o un renglón en
    blanco pegado a uno de grupo, no corta la lista."""
    options, titles, subtitles = [focus], [], []
    for direction in (-1, 1):
        row = focus + direction
        while True:
            if is_option(lines, row):
                options.append(row)
            elif is_title(lines, row):
                titles.append(row)
            elif is_subtitle(lines, row):
                subtitles.append(row)
            elif not (0 <= row < len(lines) and not lines[row].strip() and (is_title(lines, row + direction) or is_title(lines, row - direction))):
                break
            row += direction
    return sorted(options), sorted(titles), sorted(subtitles)


def inspect_groups(report, lines, options, titles, subtitles, is_partial, step):
    """Los títulos separan grupos reales: cada uno con opciones o subgrupos debajo, y con aire arriba salvo el primero. La
    lista entera tiene al menos dos grupos; una página o un filtro (`is_partial`) pueden mostrar uno solo."""
    if titles and not is_partial:
        report.check("VIS039", len(titles) >= MINIMUM_GROUPS and len(options) >= MINIMUM_GROUPED_OPTIONS, step, titles[0] + 1)
    for index, row in enumerate(titles):
        has_content = is_option(lines, row + 1) or is_subtitle(lines, row + 1)
        report.check("VIS039", has_content and (index == 0 or not lines[row - 1].strip()), step, row + 1)
    for row in subtitles:
        report.check("VIS039", is_option(lines, row + 1), step, row + 1)


def find_detail(text):
    """La separación entre la etiqueta y su descripción. El ícono de la fuente mide una celda y deja dos espacios antes
    de la etiqueta: esos no cuentan."""
    icon = ICON.match(text)
    return DETAIL.search(text, icon.end() if icon else 0)


def option_name(line):
    """La etiqueta sin foco, marca, ícono ni descripción."""
    text = ROW.match(line)[1]
    detail = find_detail(text)
    return ICON.sub("", text[:detail.start()] if detail else text).strip()


def inspect_repetition(report, lines, options, first, step):
    """Una pregunta con una sola respuesta que repite la anterior no decide nada."""
    previous = next((match[1] for line in reversed(lines[:first]) if (match := ANSWERED.match(line))), None)
    if previous is None:
        return
    names = [name for name in (option_name(lines[row]) for row in options) if name not in NAVIGATION_LABELS]
    report.check("CLI068", names != [ICON.sub("", previous)], step, options[0] + 1)


def inspect_navigation(report, lines, step):
    """Las opciones de navegación van separadas de la lista por un renglón en blanco: se buscan en toda la pantalla."""
    for row, line in enumerate(lines):
        if is_option(lines, row) and option_name(line) in NAVIGATION_LABELS:
            report.check("VIS040", NAVIGATION_ICON.match(ROW.match(line)[1]), step, row + 1)


def choices(report, current, step, accent=None):
    lines = current.viewport().splitlines()
    focus = next((index for index, line in enumerate(lines) if line.startswith(POINTER + " ")), None)
    report.check("CLI016", focus is not None, step)
    if focus is None:
        return None
    if accent:
        style = getattr(current.screen[focus][0], "style", None)
        report.check("VIS026", style and style[0] == accent, step, focus + 1)
    options, titles, subtitles = list_rows(lines, focus)
    start, end = min(options + titles + subtitles), max(options)
    above = SCROLL.match(lines[start - 1]) if start else None
    below = SCROLL.match(lines[end + 1]) if end + 1 < len(lines) else None
    heading = start - 1 - int(bool(above))
    line = lines[heading] if heading >= 0 else ""
    inspect_groups(report, lines, options, titles, subtitles, bool(above or below or FILTERED.match(line)), step)
    inspect_repetition(report, lines, options, start, step)
    inspect_navigation(report, lines, step)
    available_keys(report, lines, step)
    details = []
    for row in options:
        match = ROW.match(lines[row])
        if option_name(lines[row]) not in NAVIGATION_LABELS:
            report.check("VIS024", match and not match[1].startswith("🆕") and EMOJI.match(match[1]), step, row + 1)
        if match:
            gap = find_detail(match[1])
            if gap:
                details.append((row, width(lines[row][:match.start(1) + gap.end()])))
    if len(details) >= 2:
        for row, column in details:
            report.check("VIS025", column == details[0][1], step, row + 1, column + 1)

    # Un indicador del asistente como [1/3] no cuenta opciones ni implica páginas.
    counter = COUNTER.search(re.sub(r"\[\d+/\d+\]", "", line))
    visible = len(options)
    if not (above or below or counter):
        return None
    report.check("CLI017", counter and "PgUp" in line and "PgDn" in line, step)
    if not counter:
        return None
    position, total = map(int, counter.groups())
    before = int(above[2]) if above else 0
    after = int(below[2]) if below else 0
    report.check("CLI018", (not above or above[1] == "↑" and before > 0)
                 and (not below or below[1] == "↓" and after > 0)
                 and total == before + visible + after and position == before + options.index(focus) + 1, step)
    return position, total, visible
