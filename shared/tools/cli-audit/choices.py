"""Reglas observables para la lista enfocada. No se incluyen etiquetas del usuario en los informes."""
import re
import unicodedata

POINTER = "❯"
ROW = re.compile(r"^(?:❯ |  )(?:[◯◉] )?(\S.*)$")
EMOJI = re.compile(
    r"^(?:[\U0001f000-\U0001faff\u2600-\u27bf⌚⌛⏩-⏳⏸-⏺⬛⬜⭐⭕]|[↔-↙↩↪⬅-⬇]\ufe0f)[^ ]* +\S"
)
SCROLL = re.compile(r"^\s*([↑↓]) (\d+) más\s*$")
COUNTER = re.compile(r"\b(\d+)(?:/| de )(\d+)\b")
DETAIL = re.compile(r" {2,}(?=\S)")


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


def choices(report, current, step, accent=None):
    lines = current.viewport().splitlines()
    focus = next((index for index, line in enumerate(lines) if line.startswith(POINTER + " ")), None)
    report.check("CLI016", focus is not None, step)
    if focus is None:
        return None
    if accent:
        style = getattr(current.screen[focus][0], "style", None)
        report.check("VIS026", style and style[0] == accent, step, focus + 1)
    start = end = focus
    while start and ROW.match(lines[start - 1]) and not SCROLL.match(lines[start - 1]):
        start -= 1
    while end + 1 < len(lines) and ROW.match(lines[end + 1]) and not SCROLL.match(lines[end + 1]):
        end += 1
    details = []
    for row in range(start, end + 1):
        match = ROW.match(lines[row])
        report.check("VIS024", match and not match[1].startswith("🆕") and EMOJI.match(match[1]), step, row + 1)
        if match:
            gap = DETAIL.search(match[1])
            if gap:
                details.append((row, width(lines[row][:match.start(1) + gap.end()])))
    if len(details) >= 2:
        for row, column in details:
            report.check("VIS025", column == details[0][1], step, row + 1, column + 1)

    above = SCROLL.match(lines[start - 1]) if start else None
    below = SCROLL.match(lines[end + 1]) if end + 1 < len(lines) else None
    heading = start - 1 - int(bool(above))
    line = lines[heading] if heading >= 0 else ""
    # Un indicador del asistente como [1/3] no cuenta opciones ni implica páginas.
    counter = COUNTER.search(re.sub(r"\[\d+/\d+\]", "", line))
    visible = end - start + 1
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
                 and total == before + visible + after and position == before + focus - start + 1, step)
    return position, total, visible
