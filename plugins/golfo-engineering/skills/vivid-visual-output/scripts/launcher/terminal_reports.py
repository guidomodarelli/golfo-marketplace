"""Componentes de informe. El kit se inyecta para que cada proyecto pueda copiarlo de forma independiente."""

from types import SimpleNamespace

if __package__:
    from .terminal_ui import Component, Inline, Layout, Stack, TerminalUI, Text, themed_key
else:
    from terminal_ui import Component, Inline, Layout, Stack, TerminalUI, Text, themed_key


def Definitions(fields, *, gap=1, **props):
    """Pares etiqueta/valor alineados por el ancho visible de la etiqueta más larga."""
    def compose(ui, _columns):
        width = max((ui.measure(label) for label, _ in fields), default=0)
        return Stack(*(Inline(Text(label, minimum=width), value if hasattr(value, "kind") else Text(value),
                              gap=gap) for label, value in fields))
    return Layout(compose, **props)


def Summary(title, *children, gap=0, **props):
    return Component("summary", (title, Stack(*children, gap=gap)), props)


def Table(columns, rows, **props):
    """Usa el formato de columnas del kit. Cada read puede devolver texto o un componente."""
    return Component("table", (columns, rows), props)


def Status(name, label=None, **props):
    return Component("status", (name, label), props)


def DangerBanner(environment, subtitle, **props):
    return Component("danger", (environment, subtitle), props)


def LaunchBanner(name, version, description, **props):
    return Component("launcher", (name, version, description), props)


def report_ui(kit, output, *, palette=None, key_color=None):
    """Conecta los renderizadores del kit sin I/O. El ancho y la paleta se resuelven por instancia."""
    base = palette or getattr(output, "theme", kit.THEME)

    def context(columns, props):
        return SimpleNamespace(width=columns, layout_width=min(columns, output.layout_width), is_agent=output.is_agent,
                               depth=output.depth, theme=props.get("palette", base))

    def children_ui(ui, target):
        if target.theme is base:
            return ui
        return ui.with_defaults(report_ui(kit, output, palette=target.theme, key_color=key_color))

    def summary(ui, columns, content, props):
        title, body = content
        target = context(columns, props)
        local = children_ui(ui, target)
        if not props.get("framed", True):
            return local.render(body, target.layout_width)
        inner = max(1, target.layout_width - 4)
        heading = kit.strip_ansi(local.text(title, inner)) if hasattr(title, "kind") else title
        return kit.render_box(target, heading, local.render(body, inner)).split("\n")

    def table(ui, width, content, props):
        columns, rows = content
        target = context(width, props)
        local = children_ui(ui, target)

        def column_with_text(column):
            # El kit mide cada celda varias veces. Componerla una vez por fila y por render.
            cells = {}

            def read(row):
                key = id(row)
                if key not in cells:
                    cell = column["read"](row)
                    cells[key] = local.text(cell, target.layout_width) if hasattr(cell, "kind") else str(cell)
                return cells[key]
            return {**column, "read": read}

        render = kit.render_stacked_rows if props.get("stacked") else kit.render_table
        return render(target, list(map(column_with_text, columns)), rows).split("\n")

    def status(_ui, columns, content, props):
        name, label = content
        target = context(columns, props)
        definition = target.theme["statuses"][name]
        word = definition["word"] if label is None else label
        if props.get("compact"):
            return [word]
        return [kit.status_label(name, theme=target.theme) if label is None else definition["glyph"] + " " + word]

    def danger(_ui, columns, content, props):
        return kit.render_danger_banner(context(columns, props), *content)

    def launcher(_ui, columns, content, props):
        return kit.render_launcher(context(columns, props), *content).lines

    def task(_ui, columns, label, props):
        return [kit.render_task(context(columns, props), kit.Task(label, **props))]

    target = context(output.layout_width, {})

    def tone(name, bold=False):
        return lambda text: kit.paint(target, name, text, bold=bold)

    accent = tone("accent", True)

    def key(label):
        return themed_key(label, output.depth, accent, key_color)

    return TerminalUI(measure=kit.visible_width, truncate=kit.truncate_visible, key=key,
                      accent=accent, muted=tone("muted"),
                      tones={"bold": lambda text: kit.paint_bold(output, text),
                             "done": tone("done"), "error": tone("error"), "warning": tone("warning")},
                      renderers={"summary": summary, "table": table, "status": status,
                                 "danger": danger, "launcher": launcher, "task": task})
