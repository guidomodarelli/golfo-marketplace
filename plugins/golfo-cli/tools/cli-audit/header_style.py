"""Perfil `style`: el estilo elegido se guarda con Enter, Esc no guarda y en poco espacio la presentación queda quieta."""

import re
import time

from rules import METADATA

HEADER_CHOICE = re.compile(r"Ctrl\+E\s+\S+ · (\S+)")
EFFECTS_KEY = "\x05"
FEW_ROWS, FEW_COLUMNS = 3, 40
STILL_SAMPLE = 0.6
START_TIMEOUT = 3
PRESENTATION = re.compile(r"\bv?\d+\.\d+\.\d+\S*\s+·\s+\S")


def chosen_effect(process):
    match = HEADER_CHOICE.search(process.snapshot().viewport())
    return match[1] if match else None


def saved(directory):
    """El contenido de cada archivo. La fecha no alcanza: dos escrituras pueden caer en el mismo instante."""
    return {path: path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def choose_next_effect(process, key, settle):
    for name in (EFFECTS_KEY, "down", key):
        process.send(name, pause=settle)
    process.settle(settle)


def inspect_persistence(report, reopen, directory, settle):
    """`reopen` abre la pregunta con la misma configuración temporal."""
    process = reopen()
    if process is None:
        return
    try:
        initial = chosen_effect(process)
        if initial is None:
            return  # el encabezado no dice qué efecto usa: no hay con qué comparar
        before = saved(directory)
        choose_next_effect(process, "escape", settle)
        report.check("VIS063", chosen_effect(process) == initial and saved(directory) == before, "Esc")
        choose_next_effect(process, "enter", settle)
        applied = chosen_effect(process)
        report.check("VIS063", applied is not None and applied != initial, "Enter", actual=applied)
        process.send("ctrl_c", pause=settle)
    finally:
        process.close()
    if applied is None or applied == initial:
        return
    process = reopen()
    if process is None:
        return
    try:
        report.check("VIS063", chosen_effect(process) == applied, "corrida siguiente", actual=chosen_effect(process))
        process.send("ctrl_c", pause=settle)
    finally:
        process.close()


def inspect_small(report, start):
    """`start(rows, columns)` corre el CLI. Con pocas filas no puede esperarse la pregunta: el menú pasa a ser numerado."""
    for rows, columns in ((FEW_ROWS, 100), (30, FEW_COLUMNS)):
        process = start(rows, columns)
        try:
            deadline = time.monotonic() + START_TIMEOUT
            size = -1
            # Esperar a que termine de dibujar antes de medir.
            while time.monotonic() < deadline and (not process.raw or len(process.raw) != size):
                size = len(process.raw)
                time.sleep(STILL_SAMPLE)
            if rows == FEW_ROWS:
                report.check("VIS064", len(process.raw) == size, f"{rows} filas", actual="sigue animando" if len(process.raw) != size else None)
            else:
                text = re.sub(r"\s*\n\s*", " ", process.screen())
                report.check("VIS064", PRESENTATION.search(text) is not None, f"{columns} columnas", actual="sin nombre, versión y descripción")
            process.send("ctrl_c")
        except OSError:
            pass  # terminó antes de la tecla
        finally:
            process.close()


def single_header(report, process):
    """Las pantallas anteriores cuentan: un subcomando que vuelve a presentarse deja dos en el historial."""
    lines = process.snapshot().text().splitlines()
    shown = [line.strip() for line in lines if METADATA.match(line) or PRESENTATION.search(line)]
    if shown:
        report.check("VIS060", len(shown) == 1, "encabezado", actual=len(shown))
