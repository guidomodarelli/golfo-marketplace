"""Driver de paridad del kit de terminal de Python (tests/terminal-kit-parity.test.mjs). Lee de stdin un JSON con una
lista de casos, corre cada uno con kit.py y escribe en stdout, en UTF-8, un JSON con un resultado por caso. Los mismos
casos corren con kit.mjs, y los dos resultados tienen que coincidir.

Cada caso: {"call": nombre, "output"?: {"depth", "isAgent", "isTTY", "columns", "rows"}, "args": [...]}. Las columnas
de una tabla llegan como {"title", "key", "colorKey"?, "alignRight"?} y se leen de cada fila por clave.

Python 3.9 o más nuevo.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts", "terminal"))

import kit  # noqa: E402


class FakeStream:
    """Una terminal o un pipe falso: tamaño, TTY y lo que se le escribió."""

    def __init__(self, spec):
        self.is_tty = bool(spec.get("isTTY", False))
        self.columns = spec.get("columns")
        self.rows = spec.get("rows")
        self.text = ""

    def write(self, text):
        self.text += text


def make_output(spec):
    return kit.output_for(FakeStream(spec), spec.get("depth", 1), spec.get("isAgent", False))


def make_columns(specs):
    columns = []
    for spec in specs:
        column = {"title": spec["title"], "read": (lambda row, key=spec["key"]: row[key])}
        if spec.get("colorKey"):
            column["color_of"] = lambda row, key=spec["colorKey"]: row[key]
        if spec.get("alignRight"):
            column["align_right"] = True
        columns.append(column)
    return columns


class FakeClock:
    """Reloj en milisegundos que solo avanza cuando el trabajo del paso lo pide."""

    def __init__(self):
        self.current = 0

    def __call__(self):
        return self.current


class StepFailure(Exception):
    pass


def run_step_case(output, label, advance_ms, fail, note):
    clock = FakeClock()

    def work(spinner):
        if note:
            spinner.set_note(note)
        clock.current += advance_ms
        if fail:
            raise StepFailure("falló el paso")
        return "listo"

    try:
        result = kit.run_step(output, label, work, now=clock)
    except StepFailure:
        result = "error"
    return {"result": result, "written": output.stream.text}


def run_case(case):
    call, args = case["call"], case.get("args", [])
    output = make_output(case["output"]) if "output" in case else None
    if call == "visibleWidth":
        return kit.visible_width(*args)
    if call == "graphemes":
        return kit.graphemes(*args)
    if call == "wrapText":
        return kit.wrap_text(*args)
    if call == "sliceVisible":
        return kit.slice_visible(*args)
    if call == "truncateVisible":
        return kit.truncate_visible(*args)
    if call == "padVisible":
        return kit.pad_visible(args[0], args[1], align_right=args[2])
    if call == "stripAnsi":
        return kit.strip_ansi(*args)
    if call == "paint":
        return kit.paint(output, args[0], args[1], bold=args[2])
    if call == "paintBold":
        return kit.paint_bold(output, *args)
    if call == "paintGradient":
        return kit.paint_gradient(output, *args)
    if call == "statusLabel":
        return kit.status_label(*args)
    if call == "optionLabel":
        return kit.option_label(output, *args)
    if call == "fitColumnWidths":
        return kit.fit_column_widths(*args)
    if call == "renderTable":
        return kit.render_table(output, make_columns(args[0]), args[1])
    if call == "renderBox":
        return kit.render_box(output, *args)
    if call == "bigText":
        return kit.big_text(*args)
    if call == "renderDangerBanner":
        return kit.render_danger_banner(output, *args)
    if call == "wordmarkRows":
        return kit.wordmark_rows(*args)
    if call == "renderLauncher":
        launcher = kit.render_launcher(output, args[0]["name"], args[0]["version"], args[0]["description"])
        return {"wordmark": launcher.wordmark, "lines": launcher.lines}
    if call == "shimmerCycle":
        return kit.shimmer_cycle(output, *args)
    if call == "formatElapsed":
        return kit.format_elapsed(*args)
    if call == "isAgentSession":
        return kit.is_agent_session(*args)
    if call == "detectColorDepth":
        return kit.detect_color_depth(FakeStream(args[0]), args[1])
    if call == "terminalColorDepth":
        return kit.terminal_color_depth(args[0])
    if call == "outputWidths":
        return {"width": None if output.width == float("inf") else output.width, "layoutWidth": output.layout_width,
                "canAnimate": output.can_animate}
    if call == "runStep":
        return run_step_case(output, *args)
    raise ValueError(f"terminal-kit-driver: llamada desconocida {call!r}")


def main():
    cases = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    results = [run_case(case) for case in cases]
    sys.stdout.buffer.write(json.dumps(results, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
