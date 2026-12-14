"""Progress for Android scenarios. Keep terminal control out of redirected output."""

import os
import sys
import time
from contextlib import contextmanager
from threading import Event, Thread

STYLES = {
    "pending": ("⏳", "Pendiente", "33"),
    "running": ("🚀", "En curso", "36"),
    "passed": ("✅", "Aprobado", "32"),
    "failed": ("❌", "Falló", "31"),
    "blocked": ("🔒", "Bloqueado", "33"),
    "partial": ("🟠", "Parcial", "33"),
}
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
TICK_SECONDS = 0.1


class Progress:
    """Show the full inventory first, then the execution and final group totals."""

    def __init__(self, stream=None, environment=None):
        environment = os.environ if environment is None else environment
        self.stream = stream or sys.stderr
        self.color = (self.stream.isatty() and "NO_COLOR" not in environment
                      and environment.get("TERM") != "dumb"
                      and (os.name != "nt" or environment.get("WT_SESSION") or environment.get("ANSICON")))

    def write(self, text, code=None, end="\n"):
        if self.color and code:
            text = f"\033[{code}m{text}\033[0m"
        print(text, file=self.stream, flush=True, end=end)

    def status(self, state, name, detail=""):
        icon, label, code = STYLES[state]
        suffix = f"  ·  {detail}" if detail else ""
        self.write(f"  {icon} {label}  {name}{suffix}", code)

    def plan(self, cases):
        self.write(f"📱 Android  ·  {len(cases)} {'escenario' if len(cases) == 1 else 'escenarios'}", "1;35")
        for case in cases:
            if case.get("needs") and isinstance(case["needs"], list):
                self.write(f"  ⚠ {case['id']} · revisá needs y justificá cada bloqueo en el plan", "33")
            self.status("pending", f"{case['name']}  [{case['id']}]", case.get("pending", case.get("file")))

    @contextmanager
    def running(self, step, name):
        self.status("running", f"{step} {name}")
        if not self.color:
            yield
            return
        stop = Event()
        start = time.monotonic()

        def spin():
            index = 0
            while not stop.is_set():
                self.write(f"\r  {SPINNER[index]} Maestro  {int(time.monotonic() - start)} s", "36", "")
                index = (index + 1) % len(SPINNER)
                stop.wait(TICK_SECONDS)

        worker = Thread(target=spin, daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join()
            self.write("\r\033[2K", end="")

    def summary(self, report):
        self.write("\n📊 Resultados por flujo", "1;35")
        for group in report["groups"]:
            self.status(group["state"], group["name"], group["score"])
        self.status(report["state"], "Total", report["score"])
        for case in report["cases"]:
            if case["state"] != "passed":
                self.status(case["state"], case["name"], case["detail"])
