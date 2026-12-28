"""Proyecta la misma matriz de controles que el consumidor de Node y emite sus bytes sin traducir saltos."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from cli_prompts import Painter
from cli_prompts.terminal_controls import (Checklist, CloseLegend, ConfirmButtons, ConfirmLegend, EquivalentCommand, Filter, FilterSelect, Flag, Help,
                                         History, IconLabel, InlineQuestion, InputGuide, InputLabel, ListHeading, More, NumberedList, PromptFooter,
                                         TextPrompt, detail_panel, menu_page, selection_page)
from cli_prompts.terminal_ui import (Answer, AppTitle, BriefTitle, Button, Checkbox, Columns, Command, CountLabel, Counter, Detail, EmptyState, Favorite, Feedback, Key, Layout, Legend,
                                   Lines, Metadata, Notice, Option, Paragraph, Progress, Question, ResultTitle, Search, Shortcut, Spinner, Stack, Step, StepDetails, Text,
                                   Wrap, prompt_ui)


def draw(case):
    width, rows, word, focus = case["width"], case["rows"], case["word"], case["focus"]
    ui = prompt_ui(Painter(case["depth"]))
    title = ListHeading("Lugar", marked="1 marcada", query=word)
    footer = PromptFooter([("↑/↓", "mover"), ("Enter", "elegir")], gap=2, margin={"top": 1})
    options = [{"label": word + str(index), "checked": index == 1, "description": "dato de prueba",
                "before": int(index == 2)} for index in range(8)]
    items = [Option(item["label"], index == focus, leading=Favorite(index == 1),
                    description=item["description"]) for index, item in enumerate(options)]
    empty = EmptyState("Sin resultados")
    page = selection_page(ui, width, rows, heading=title, items=items, cursor=focus, legend=footer, indent=2)
    menu = menu_page(ui, width, rows, heading=Search(word, label="Buscar", count=Counter(8, 16)),
                     items=items if focus else [], cursor=focus, legend=footer, empty=empty, reserve=9)
    body = ("Destino " + word + ("\r\n" if focus % 2 else "\n")) * 14
    dialog, start = detail_panel(ui, ui.render(menu.content, width), title=word, body=body,
                                 offset=focus * 3, columns=width, rows=rows)
    localized = Shortcut(("Enter", "Esc"), "cerrar", theme={"key": lambda label: "<" + label + ">", "muted": str})
    return [
        Help("demo", [(Flag("help", short="h"), "muestra ayuda sin iniciar sesión"),
                      (Flag("name", argument="nombre"), word)], indent=2),
        Stack(
            Notice("listo", mark="✔", gap=2), AppTitle("demo", 1, gap=0), ResultTitle("ok", gap=2),
            Detail(Text("a"), Text("b"), gap=0), IconLabel("+", "api", gap=2),
            ConfirmButtons(True, gap=1), Filter(word, gap=0), Flag("perfil", argument="id", gap=3),
            Option("api", True, gap=3), Question("¿Cuál?", gap=0), Answer("País", word, gap=2),
            Feedback("fallo", gap=2), TextPrompt("Clave", "", footer, error=Text("falta")),
            Progress("subir", indicator=Text("+"), gap=3), Step(1, 3, "subir", plain=True, gap=2),
            Step(1, 3, "subir", counter=Text("hoy"), indicator=Text(">"), gap=0),
            More(4, tone="done"), Favorite(True, tone="strong"), Button("api", True, tone="done"),
            Checkbox(True, tone="muted"), Checkbox(False, tone="strong"),
        ),
        CountLabel(focus, "lugar", "lugares"), AppTitle(word, "1"), BriefTitle(word, "1", "Publica servicios en el entorno elegido."), ResultTitle("Listo"),
        Legend([localized, Shortcut("F1", "ayuda")], gap=2), CloseLegend(paged=True), Key("Enter"),
        Columns(IconLabel(word, "demo"), Counter(1, 8), at=10),
        Layout(lambda _ui, inner: Text(inner), margin={"top": 1, "left": 2, "right": 1}),
        Wrap(Text(word * 10)), Text(word * 20, clip=True, margin={"left": 1}),
        Metadata("1.2", word + " versión de prueba " + word),
        Metadata("1", "\x1b[1mtexto\x1b[0m  " + word * 15 + "\x1b[0m"), ConfirmButtons(bool(focus)),
        ConfirmLegend(bool(focus), gap=2), TextPrompt("Clave", "secreto", footer, masked=True, problem="Repetí"),
        TextPrompt("¿Con qué etiqueta?", "", footer, hint="por ejemplo, 2.3 · Enter usa " + word),
        InputLabel("Valor"), InputLabel("¿Cuál?"), InputGuide("m:s", "", ":menu"), InlineQuestion("Buscar", "", footer, placeholder=word),
        FilterSelect("País", options, focus, footer, query=word, total=10, limit=4, placeholder="", empty=empty),
        Checklist("Elegí", options[:3], 1, footer), NumberedList(options[:3], indent=2), menu.content,
        History(["Inicio", word, "Destino"], page.content, rows), Text(f"{page.size} {int(page.fits)} {menu.size} {start}"),
        Text("a\r\n\r\nb\r"), Paragraph("a\r\n\r\nb\r"), Lines(dialog),
        Progress(word, counter=Counter(2, 4), indicator=Spinner(focus, frames="🌕🌑"), note="casi"),
        Step(1, 3, "Compilar", frame=focus, elapsed="2 s"), StepDetails([word, "dos"]),
        EquivalentCommand(["demo", "--lugar", word, "--sí"], nerd_font=case["depth"] == 24,
                          indent=2, multiline=focus > 0, margin={"top": 1}),
        Command(["demo", "--lugar", word, "--sí"]), Notice("Listo", mark="✔", tone="done"),
    ], ui


for request in json.load(sys.stdin):
    components, renderer = draw(request)
    for component in components:
        sys.stdout.buffer.write(renderer.text(component, request["width"]).encode("utf-8") + b"\0")
