"""Tema RGB del lanzador y composiciones puras del encabezado fijo."""

from effects import ESCAPE, RESET, foreground
from terminal_ui import (Columns, Detail, Fit, Inline, Lines, Notice, Row, Shortcut, Stack,
                         TerminalUI, Text, keycap)

FAVORITE_COLOR = (255, 205, 90)
SUCCESS_COLOR = (120, 210, 140)
WARNING_COLOR = (240, 190, 90)


def launcher_ui(theme, *, measure=None):
    """El encabezado, el reproductor y la demo comparten teclas y roles de color."""
    def color(rgb, bold=False):
        prefix = (ESCAPE + "1m" if bold else "") + foreground(rgb)
        return lambda text: prefix + text + RESET

    return TerminalUI(
        key=lambda label: keycap(label, foreground(theme["highlight"])),
        muted=color(theme["muted"]), accent=color(theme["accent"]),
        tones={"strong": color(theme["accent"], True), "highlight": color(theme["highlight"]),
               "favorite": color(FAVORITE_COLOR), "done": color(SUCCESS_COLOR), "warning": color(WARNING_COLOR)},
        **({"measure": measure} if measure else {}))


def HeaderControls(actions, values, *, mode=None, vertical=False, gap=0, **props):
    cells = [Shortcut(key, Detail(Text(label, tone="muted"), Text(value, tone="muted")) if mode else label)
             for (key, label), value in zip(actions, values)]
    if mode:
        cells.append(Text(mode, tone="strong"))
    return Stack(*cells, **props) if vertical else Row(*cells, gap=gap, **props)


def FixedHeader(frame, controls, metadata, *, notice=None, side=None, gap=0, trim=True, **props):
    """La fila del aviso sigue reservada cuando vence. El bloque vivo no cambia de posición."""
    banner = Lines(frame)
    main = Columns(banner, controls, at=side) if side is not None else Stack(banner, controls, gap=gap)
    return Stack(main, notice or Text(""), Lines(metadata), trim=trim, **props)


def ChoiceNotice(label, *, description="", saved=False, **props):
    title = Inline(Text("✦", tone="highlight"), Text(label, tone="strong"), gap=1)
    full = Detail(title, Text(description, tone="muted") if description else None,
                  Text("guardado", tone="muted") if saved else None)
    return Fit(full, title, Text(""), **props)


def SaveWarning(reason, **props):
    return Fit(Notice(f"no pude guardar la elección ({reason})", tone="warning", mark="⚠"),
               Notice("sin guardar", tone="warning", mark="⚠"), Text(""), **props)
