"""Ejercita la API pública de Python con las mismas teclas y temas que time-parity.test.mjs."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from cli_prompts import Painter, TimePicker, TimePrompt, TimeSelection, parse_time, time_input, time_label, time_pattern
from cli_prompts.terminal_ui import prompt_ui


def render_case(case):
    initial = case["initial"]
    selection = TimeSelection(initial)
    painter = Painter(case["depth"])
    renderer = prompt_ui(painter)
    for key in case["keys"]:
        selection.input(key)
    fields = TimePicker(selection.value, gap=2, margin={"left": 1})
    prompt = TimePrompt("Inicio", selection, painter=painter)
    parsed = parse_time(case.get("sample", time_input(selection.value)), initial)
    return [renderer.text(fields, case["width"]), renderer.text(prompt, case["width"]),
            time_input(selection.value), time_label(selection.value), time_pattern(selection.value),
            json.dumps(parsed, separators=(",", ":"))]


for request in json.load(sys.stdin):
    try:
        lines = render_case(request)
    except ValueError as error:
        lines = [str(error)]
    sys.stdout.buffer.write("\n".join(lines).encode("utf-8") + b"\0")
