"""Tema RGB del lanzador y composiciones puras del encabezado fijo."""

if __package__:
    from .effects import ESCAPE, RESET, foreground, gradient_color
    from .terminal_ui import (Columns, Detail, Fit, Inline, Lines, Metadata, Notice, Paragraph, Row, Shortcut, Stack,
                             TerminalUI, Text, keycap)
else:
    from effects import ESCAPE, RESET, foreground, gradient_color
    from terminal_ui import (Columns, Detail, Fit, Inline, Lines, Metadata, Notice, Paragraph, Row, Shortcut, Stack,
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
        key=lambda label: keycap(label, foreground(theme.get("key", theme["highlight"]))),
        muted=color(theme["muted"]), accent=color(theme["accent"]),
        tones={"strong": color(theme["accent"], True), "highlight": color(theme["highlight"]),
               "favorite": color(FAVORITE_COLOR), "done": color(SUCCESS_COLOR), "warning": color(WARNING_COLOR)},
        **({"measure": measure} if measure else {}))


def Swatches(gradient, count):
    """Muestras equidistantes para una fila del selector de paletas."""
    blocks = []
    for index in range(count):
        color = foreground(gradient_color(gradient, index / max(1, count - 1)))
        blocks.append(Text("██", tone=lambda text, prefix=color: prefix + text + RESET))
    return Inline(*blocks)


def HeaderMetadata(version, description):
    """Las sesiones anteriores a la opción de versión siguen mostrando una descripción legible."""
    return Metadata(version, description) if version else Paragraph(description)


def HeaderControls(actions, values, *, mode=None, vertical=False, gap=0, **props):
    labels = [Shortcut(key, label) for key, label in actions]
    if vertical:
        return Stack(*labels, **props)
    if not mode:
        return Row(*labels, gap=gap, **props)
    status = Text(mode, tone="strong")
    detailed = [Shortcut(key, Detail(Text(label, tone="muted"), Text(value, tone="muted")))
                for (key, label), value in zip(actions, values)]
    compact = [Shortcut(key, value) for (key, _), value in zip(actions, values)]
    return Fit(Inline(*detailed, status, gap=gap), Inline(*compact, status, gap=1),
               Row(*labels, gap=gap), **props)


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
