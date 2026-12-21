"""Repite sobre el armador de Python las mismas teclas que builder-parity.test.mjs."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_prompts import command_line
from cli_prompts.command_builder import COMMAND_ROW, CommandBuilder
from cli_prompts.keys import split_keys
from cli_prompts.terminal_ui import TerminalUI
from definition_driver import build


def replay(builder, request, answers):
    ui, frames = TerminalUI(), []
    for step in request["steps"]:
        if "load" in step:
            try:
                frames.append([problem["message"] for problem in builder.load(step["load"])])
            except command_line.UsageError as error:
                frames.append(str(error))
        else:
            result = builder.handle_key(split_keys(step["key"], flush=True)[0][0])
            if result and result.action == "edit":
                if result.item is COMMAND_ROW:
                    builder.set_command(step["command"])
                else:
                    builder.set_value(result.item.key, answers[result.item.key][step["answer"] % len(answers[result.item.key])])
            frames.append(result.action if result else None)
        frames.append(ui.text(builder.view(ui=ui, columns=request["columns"], rows=request["rows"]), request["columns"]))
    return [frames, builder.parts("powershell"), builder.dry_run_parts()]


def main():
    payload = json.load(sys.stdin)
    definitions = {name: build(source) for name, source in payload["definitions"].items()}
    lines = []
    for request in payload["cases"]:
        if "split" in request:
            try:
                result = command_line.split_command(request["split"], request["shell"])
            except command_line.UsageError as error:
                result = str(error)
        else:
            result = replay(CommandBuilder(definitions[request["cli"]], shell="posix"), request, payload["answers"])
        lines.append(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    sys.stdout.buffer.write("\n".join(lines).encode("utf-8", "surrogatepass"))


main()
