"""Una pregunta que se puede leer: contraste, ancho del stream correcto, modo sin redibujado y emojis del catálogo."""

import importlib.util
from pathlib import Path
import re
import sys

from choices import width
from controls import rgb
from pty_harness import ScreenEmulator, strip_ansi

MINIMUM_CONTRAST = 3
BACKGROUNDS = {"dark": (0, 0, 0), "light": (255, 255, 255)}
NARROW = 40
PAPER = 300
REDRAW = re.compile(r"\x1b\[\d*(?:;\d*)*[ABCDEFGHJKf]|\r(?!\n)|\x1b[78]")
NUMBERED_OPTION = re.compile(r"^\s*\d+[).]\s+\S", re.M)
EMOJI_LABEL = re.compile(r"^(?P<emoji>[^\w\s]\S*)\s+(?P<label>\S.*)$")
CATALOG_MODULE = "catalog.py"
CATALOG_PATH = Path("skills/vivid-visual-output/scripts/emoji")


def luminance(color):
    channels = [value / 255 for value in color]
    red, green, blue = (value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def channels(color):
    """Los 16 colores básicos los define cada terminal: no se pueden medir."""
    return rgb(color) if isinstance(color, tuple) and None not in color else None


def lowest_contrast(screen, background):
    """`(relación, fila)` de la celda que peor se lee, o `None` si no hay color que medir."""
    lowest = None
    for row, cells in enumerate(screen.screen):
        for cell in cells:
            if cell == " " or not hasattr(cell, "style") or not (cell.isalnum() or cell in "✓✔✗✖❯?!"):
                continue
            text, behind = channels(cell.style[0]), channels(cell.style[1])
            if text is None or cell.style[1] and behind is None:
                continue
            ratio = contrast(text, behind or background)
            if lowest is None or ratio < lowest[0]:
                lowest = ratio, row
    return lowest


def inspect_contrast(report, reopen):
    """`reopen(**variables)` abre la pregunta con otro fondo declarado."""
    for name, background in BACKGROUNDS.items():
        process = reopen(VIVID_BACKGROUND=name)
        if process is None:
            return
        try:
            lowest = lowest_contrast(process.snapshot(), background)
            if lowest:
                report.check("VIS059", lowest[0] >= MINIMUM_CONTRAST, f"VIVID_BACKGROUND={name}", lowest[1] + 1, f"{lowest[0]:.1f}:1")
            process.send("ctrl_c")
        finally:
            process.close()


def inspect_redirected(report, process, columns):
    """stdout va a un archivo, que no tiene ancho. La pregunta se mide en stderr: ningún renglón pasa del borde."""
    screen = ScreenEmulator(process.rows, PAPER).feed(process.raw)
    widths = [width("".join(cells).rstrip()) for cells in screen.screen]
    report.check("VIS052", max(widths) <= columns, f"{columns} columnas y stdout a un archivo", widths.index(max(widths)) + 1, max(widths))


def inspect_accessible(report, process, question):
    """Un lector de pantalla lee en orden lo que se escribe: nada se borra ni se vuelve a dibujar."""
    redraw = REDRAW.search(process.raw)
    report.check("CLI132", redraw is None, "pregunta", actual=repr(redraw[0]) if redraw else None)
    after = strip_ansi(process.raw)
    if "❯" in after:
        report.check("CLI132", False, "opciones", actual="lista con flechas")
    elif question in after and NUMBERED_OPTION.search(after):
        report.check("CLI132", True, "opciones")


def load_catalog(directory):
    """El catálogo es de `vivid-visual-output`. Va en este plugin o en la carpeta que se indique; sin él la regla no se evalúa."""
    source = (directory or Path(__file__).resolve().parents[2] / CATALOG_PATH) / CATALOG_MODULE
    if not source.is_file():
        if directory:
            raise ValueError(f"no encontré {CATALOG_MODULE} en {directory}")
        return None
    if str(source.parent) not in sys.path:
        sys.path.insert(0, str(source.parent))
    spec = importlib.util.spec_from_file_location("emoji_catalog", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inspect_emojis(report, view, catalog):
    """Un valor con emoji propio en el catálogo lleva ese y no otro parecido: 🚀 no dice «producción»."""
    for item in view.items:
        match = EMOJI_LABEL.match(re.sub(r"^[◉◯○●]\s+", "", item.text))
        expected = match and catalog.emoji_for(item.name)
        if expected:
            shown = match["emoji"].replace("\ufe0f", "")
            report.check("VIS073", shown == expected, item.name, item.row + 1, shown)
