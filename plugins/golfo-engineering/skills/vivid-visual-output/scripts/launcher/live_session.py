"""Un solo lector y una sola superficie para las preguntas y los pasos del lanzador."""

import threading
import time

from keyboard import ENTER_KEYS
from terminal_page import print_page as print_page
from terminal_controls import Confirmation, ConfirmLegend, IconLabel, Options, Prompt
from terminal_time import TimePrompt, TimeSelection, time_label
from terminal_ui import Answer, Inline, Legend, Question, SPINNER_FRAMES, Step

ARROW_UP = "\x1b[A"
ARROW_DOWN = "\x1b[B"


class LiveSession:
    """Las vistas entregan componentes. En cada resize se compone el mismo árbol con el ancho nuevo."""

    def __init__(self, header, keyboard, ui, columns):
        self.header = header
        self.keyboard = keyboard
        self.ui = ui
        self.columns = columns

    def live(self, component):
        def draw():
            return self.ui.render(component, max(4, self.columns() - 1))
        self.header.live(draw(), draw)

    def print(self, component):
        self.header.print(self.ui.text(component, max(4, self.columns() - 1)) + "\n")

    def ask(self, render, on_key):
        """El hilo de teclado entrega el valor una sola vez y libera la pregunta incluso si el callback falla."""
        done = threading.Event()
        lock = threading.Lock()
        result = {}
        session = self

        def finish(value, summary):
            session.keyboard.set_active_prompt(None)
            session.header.live([])
            session.print(summary)
            result["value"] = value
            done.set()

        class ActivePrompt:
            @staticmethod
            def on_key(key):
                with lock:
                    if done.is_set():
                        return
                    try:
                        on_key(key, finish)
                        if not done.is_set():
                            session.live(render())
                    except Exception as error:
                        session.keyboard.set_active_prompt(None)
                        result["error"] = error
                        done.set()

        try:
            with lock:
                self.keyboard.set_active_prompt(ActivePrompt)
                self.live(render())
            done.wait()
        finally:
            self.keyboard.set_active_prompt(None)
        if "error" in result:
            raise result["error"]
        return result["value"]

    def select(self, question, choices, *, initial=None, answer_props=None):
        if not choices:
            raise ValueError("LiveSession.select necesita al menos una opción")
        choices = [{**choice, "label": self.ui.text(IconLabel(choice.get("icon"), choice["label"]))}
                   for choice in choices]
        cursor = next((index for index, choice in enumerate(choices) if choice["value"] == initial), 0)
        legend = Legend([("↑/↓", "mover"), ("Enter", "elegir")], layout="row", gap=3, margin={"top": 1})

        def render():
            return Prompt(Question(question), Options(choices, cursor), legend)

        def on_key(key, finish):
            nonlocal cursor
            if key in (ARROW_UP, ARROW_DOWN):
                cursor = (cursor + (-1 if key == ARROW_UP else 1)) % len(choices)
            elif key in ENTER_KEYS:
                choice = choices[cursor]
                finish(choice["value"], Answer(question, choice["label"], **(answer_props or {})))

        return self.ask(render, on_key)

    def time(self, message, *, initial, answer_props=None, **props):
        """El mismo selector declarativo que usa PromptSession, con el teclado del lanzador."""
        selection = TimeSelection(initial)

        def on_key(key, finish):
            value = selection.input(key)
            if value is not None:
                finish(value, Answer(message, time_label(value), **(answer_props or {})))

        return self.ask(lambda: TimePrompt(message, selection, **props), on_key)

    def confirm(self, question, *, answer_props=None, **props):
        def render():
            title = Inline(Question(question), Confirmation(True, tone="muted"), gap=1)
            return Prompt(title, None, ConfirmLegend(True, layout="row", gap=3, margin={"top": 1}), **props)

        def on_key(key, finish):
            if key.lower() in ("s", "n") or key in ENTER_KEYS:
                accepted = key.lower() != "n"
                finish(accepted, Answer(question, "sí" if accepted else "no", **(answer_props or {})))

        return self.ask(render, on_key)

    def step(self, index, total, title, duration_ms, *, interval_ms, frames=SPINNER_FRAMES):
        """Los ejemplos simulan trabajo. Step recibe el cuadro y el tiempo como datos."""
        started = time.monotonic()
        frame = 0

        def elapsed():
            return f"{time.monotonic() - started:.1f} s"

        try:
            while (time.monotonic() - started) * 1000 < duration_ms:
                self.live(Step(index, total, title, frame=frame, frames=frames, elapsed=elapsed(), clip=True))
                frame += 1
                remaining = duration_ms / 1000 - (time.monotonic() - started)
                time.sleep(max(0, min(interval_ms / 1000, remaining)))
        finally:
            self.header.live([])
        self.print(Step(index, total, title, elapsed=elapsed()))
