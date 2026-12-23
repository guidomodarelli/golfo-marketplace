"""Perfil `mouse`: rueda, clic y la variable que lo apaga. El teclado alcanza para todo, así que acá no se prueba."""

import re
import sys
import time

from controls import confirmation_choice
from listing import has_answer, read_list

MOUSE_MODE = "1000"
WHEEL_DOWN = 65
CLICK_TIMEOUT = 1
MOUSE_OFF = {"PROMPT_MOUSE": "0"}
YES_ICON = "✅"
YES_BUTTON = re.compile(YES_ICON + r"\s+sí\b")
DESTRUCTIVE_HINT = re.compile(r"¿\s*(?:borr|elimin|quit|venc|destru|delete|remove)", re.I)


def is_tracking(raw):
    return raw.rfind(f"\x1b[?{MOUSE_MODE}h") > raw.rfind(f"\x1b[?{MOUSE_MODE}l")


def click(process, text, settle):
    """Un CLI que ubica el clic sin preguntar dónde está el cursor también vale."""
    try:
        process.click(text, CLICK_TIMEOUT)
    except (AssertionError, StopIteration):
        pass
    process.settle(settle)


def inspect_mouse(report, process, options, settle):
    view = read_list(process, options.at)
    prompt = process.snapshot().viewport().rpartition(options.at)[2]
    choice = confirmation_choice(prompt)
    if not view.items and choice is None:
        # Con el mouse prendido, la terminal no deja seleccionar lo que se escribe.
        report.check("CLI101", not is_tracking(process.raw), "campo de texto")
        return
    if not is_tracking(process.raw):
        if sys.platform == "win32":
            return  # la consola no siempre entrega el mouse: tenerlo apagado es válido
        report.check("CLI101", False, "pregunta", actual="mouse apagado")
        return
    if choice is not None:
        if DESTRUCTIVE_HINT.search("¿" + options.at.lstrip("¿")) and YES_BUTTON.search(prompt):
            # Sobre el botón: la leyenda de abajo también dice «sí».
            click(process, YES_ICON, settle)
            lines = process.snapshot().viewport().splitlines()
            report.check("CLI101", process.is_running and not has_answer(lines, options.at), "un clic en un borrado")
        return
    if len(view.items) < 2 or view.focused is None:
        return
    before = view.focused.name
    process.send(f"\x1b[<{WHEEL_DOWN};5;{view.focused.row + 1}M", pause=settle)
    after = read_list(process, options.at)
    report.check("CLI101", after.focused is not None and after.focused.name != before, "rueda")
    if options.answer and after.items:
        target = next(item for item in reversed(after.items) if not item.is_focused)
        is_checklist = after.marked_count is not None
        click(process, target.name, settle)
        lines = process.snapshot().viewport().splitlines()
        chosen = target.name in read_list(process, options.at).marks if is_checklist else any(target.name in line for line in has_answer(lines, options.at))
        report.check("CLI101", chosen, "clic")


def inspect_mouse_off(report, process):
    report.check("CLI101", f"\x1b[?{MOUSE_MODE}h" not in process.raw, "PROMPT_MOUSE=0")
