"""Auditoría de tablas impresas. Esta ruta no genera pulsaciones de teclado."""
import re

from choices import width
from pty_harness import strip_ansi

SEPARATOR = re.compile(r" {2,}|[│|]")
# Cifras, porcentajes, tamaños y duraciones. Un ID con letras es texto.
NUMBER = re.compile(r"[-+]?[$€]?\s?\d[\d.,:]*\s?(?:%|ms|s|m|h|min|[KMGT]?i?B)?")
DIVIDER = re.compile(r"[\s─━┼┬┴┌┐└┘├┤│+|=-]+")


def columns(line):
    """Pares de coordenadas en celdas visibles, tanto para texto como para cifras a la derecha."""
    spans = []
    offset = 0
    for separator in SEPARATOR.finditer(line + "  "):
        cell = line[offset:separator.start()]
        if cell.strip():
            start = offset + len(cell) - len(cell.lstrip())
            spans.append((width(line[:start]), width(line[:offset + len(cell.rstrip())])))
        offset = separator.end()
    return spans


def blocks(lines):
    """Las filas con varias columnas, separadas por renglones en blanco. La tabla es el bloque con más filas: un resumen
    como `Total  3` en otro párrafo no es una fila."""
    found = [[]]
    for row, line in enumerate(lines, 1):
        if not line.strip():
            found.append([])
        elif not DIVIDER.fullmatch(line):
            cells = columns(line)
            if len(cells) > 1:
                found[-1].append((row, cells))
    return found


def fixed_table(report, raw):
    """Acepta una tabla con encabezado y filas alineadas a izquierda o derecha, sin exigir interacción."""
    raw_lines = strip_ansi(raw).expandtabs(8).splitlines()
    matrix = max(blocks(raw_lines), key=len, default=[])
    report.check("CLI049", len(matrix) >= 2, "tabla")
    if len(matrix) < 2:
        return
    count = len(matrix[0][1])
    for row, cells in matrix:
        report.check("VIS034", len(cells) == count, "columnas", row)
    for index in range(count):
        bounds = [cells[index] for _, cells in matrix if len(cells) == count]
        starts, ends = zip(*bounds)
        is_aligned = len(set(starts)) == 1 or len(set(ends)) == 1
        report.check("VIS034", is_aligned, "alineación", actual=index + 1)
        if is_aligned:
            inspect_numbers(report, raw_lines, [(row, cells[index]) for row, cells in matrix[1:] if len(cells) == count], index)


def inspect_numbers(report, lines, cells, index):
    """Las unidades se comparan si los dígitos terminan en la misma columna. La primera fila es el encabezado."""
    texts = [cell_text(lines[row - 1], span) for row, span in cells]
    if len(cells) > 1 and all(NUMBER.fullmatch(text.strip()) for text in texts):
        report.check("VIS075", len({end for _, (_, end) in cells}) == 1, "números", actual=index + 1)


def cell_text(line, span):
    """El texto entre dos columnas visibles, aunque antes haya caracteres de dos celdas."""
    offsets = [width(line[:position]) for position in range(len(line) + 1)]
    return line[offsets.index(span[0]):offsets.index(span[1])]
