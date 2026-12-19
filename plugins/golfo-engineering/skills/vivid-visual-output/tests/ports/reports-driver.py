"""Devuelve por stdout los bytes de cada informe y de sus controles con salidas de distinto tamaño."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

scripts = Path(__file__).resolve().parents[2] / "scripts"
sys.path[:0] = [str(scripts / "launcher"), str(scripts / "terminal")]
import kit
from terminal_reports import DangerBanner, Definitions, LaunchBanner, Status, Summary, Table, report_ui
from terminal_ui import Detail, Key, Layout, Legend, Notice, Stack, Text


def themed_summary(local):
    fields = [Key("Esc"), Text("Listo", tone="done"), Status("done")]
    summary = Summary("", *fields, framed=False, palette=local, theme={"tones": {"done": lambda text: "+ " + text}})
    return Stack(Stack(Key("F1"), summary, theme={"key": lambda label: "<" + label + ">"}), *fields)


def services(stacked):
    return Table([
        {"title": "Servicio", "read": lambda row: Stack(Text("api"), Text("worker"), Text("東京"))},
        {"title": "Estado", "read": lambda row: Stack(Text("listo"), Text("en cola"), gap=1)},
        {"title": "N", "read": lambda row: "12\r\n3", "align_right": True},
    ], [{}], stacked=stacked)


def render(case):
    stream = SimpleNamespace(is_tty=True, columns=case["width"])
    output = kit.output_for(stream, case["depth"], case["agent"])
    local = dict(kit.THEME, spinner_frames="🌕🌑", statuses={
        **kit.THEME["statuses"], "done": {"glyph": "✓", "word": "listo"}})
    ui = report_ui(kit, output)
    columns = [
        {"title": "Nombre", "read": lambda row: row["name"]},
        {"title": "Estado", "read": lambda row: Status(row["status"]), "color_of": lambda row: row["status"]},
        {"title": "Total", "read": lambda row: row["number"], "align_right": True},
    ]
    title = Detail(Notice("Resultado", mark="✔"), Text("Centro"))
    fields = Definitions([("Región", "🇦🇷"), ("Ruta", case["url"]), ("Estado", Status("done"))])
    view = Stack(
        themed_summary(local), LaunchBanner("demo", "1.7", "Publicar una versión para el equipo"),
        Summary(title, fields, palette=local, margin={"left": 1}),
        Summary("", Layout(lambda _ui, width: Text(width)), framed=False),
        Table(columns, case["rows"], palette=local, stacked=case["stacked"]), services(case["stacked"]),
        Status("done"), Status("warning", "atención", compact=True),
        kit.Task("Descargar", frame=3, note="1 de 2", elapsed="1 s", palette=local),
        kit.Task("Descargar", state="note", margin={"left": 2}),
        kit.Task("Aplicar", elapsed="2 s", state="done"),
        kit.Task("Revertir", state="error"),
        DangerBanner("prod", "Requiere confirmación"),
        Legend([(("Enter", "Esc"), "cerrar")]), gap=1)
    return ui.text(view, case["width"])


for report in json.load(sys.stdin):
    sys.stdout.buffer.write(render(report).encode("utf-8") + b"\0")
