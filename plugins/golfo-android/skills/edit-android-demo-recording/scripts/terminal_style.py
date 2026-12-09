"""Colored step output for the skill scripts, with a plain-text fallback.

Color is used only on a TTY without `NO_COLOR` and with a terminal other than `dumb`;
otherwise every line is plain text with the same symbols.
"""

import argparse
import os
import sys

EXIT_USAGE = 64

STATUS_STYLES = {
    "done": ("✔", "32"),
    "changed": ("↻", "36"),
    "skipped": ("–", "90"),
    "warning": ("!", "33"),
    "error": ("✖", "31"),
    "missing": ("✖", "31"),
}


def color_enabled(stream=None, environment=None):
    stream = stream or sys.stdout
    environment = os.environ if environment is None else environment
    if "NO_COLOR" in environment or environment.get("TERM") == "dumb":
        return False
    return hasattr(stream, "isatty") and stream.isatty()


class StepPrinter:
    """Print a banner, numbered steps, per-item status lines and a summary."""

    def __init__(self, total_steps, stream=None, use_color=None):
        self.total_steps = total_steps
        self.stream = stream or sys.stdout
        self.use_color = color_enabled(self.stream) if use_color is None else use_color

    def paint(self, text, code):
        return f"\033[{code}m{text}\033[0m" if self.use_color else text

    def write(self, line=""):
        print(line, file=self.stream, flush=True)

    def banner(self, title):
        self.write(self.paint(f"▶ {title}", "1;35"))

    def step(self, number, title):
        self.write(self.paint(f"[{number}/{self.total_steps}] {title}", "1"))

    def status(self, kind, text):
        symbol, code = STATUS_STYLES[kind]
        self.write(f"  {self.paint(symbol, code)} {text}")

    def summary(self, ok, text):
        symbol, code = ("✔", "1;32") if ok else ("✖", "1;31")
        self.write(self.paint(f"{symbol} {text}", code))


class UsageParser(argparse.ArgumentParser):
    """argparse that exits with 64 on invalid arguments, so a script can keep 1 and 2 for
    its own outcomes."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")
