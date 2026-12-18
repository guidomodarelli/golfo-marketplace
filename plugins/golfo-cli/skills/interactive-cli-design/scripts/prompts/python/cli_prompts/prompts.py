"""Sesión de prompts para un CLI, igual a `prompts.mjs`: confirm, select con filtro y ventana, multiselect con
filtro y mínimo, «✎ Otro…», input, secreto, confirmación escribiendo el nombre y menú numerado de respaldo.

Contrato (`interactive-cli-design`, `references/native-prompts.md`):

- dibuja en stderr y deja `✓ pregunta › respuesta` al responder;
- nunca pregunta sin terminal, en CI, con `TERM=dumb`, bajo un agente o con `--no-input`: lanza
  `PromptUnavailableError` para que el CLI salga con 2 nombrando el flag;
- una sola sesión de teclado para toda la corrida, con atajos globales que valen durante los pasos y dentro de
  cada pregunta;
- Ctrl+C borra la pregunta abierta, restaura cursor y modo, avisa y sale con 130 (SIGTERM, con 143).

Uso: `with PromptSession(tool_name="mi-cli", no_input=args.no_input) as session: ...`.
"""

import _thread
import math
import os
import queue
import signal
import sys
import threading
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .flow import COMMANDS, NAVIGATION, Navigate, capture, page_size, panel
from .text import physical_lines
from .keyboard import Keyboard
from .keys import Key
from .legend import layout_legend, legend_pairs
from .matching import (MINIMUM_VISIBLE_OPTIONS, Choice, choices_show_icons, display_label, rank_choices,
                       physical_window, window_size)
from .style import DEFAULT_THEME, Painter, detect_color_depth, enable_windows_virtual_terminal, prompt_availability
from .text import truncate_to_width, visible_width

EXIT_INTERRUPTED = 130
EXIT_TERMINATED = 143
ESCAPE = "\x1b["
HIDE_CURSOR = f"{ESCAPE}?25l"
SHOW_CURSOR = f"{ESCAPE}?25h"
CLEAR_TO_END = f"{ESCAPE}0J"
DEFAULT_COLUMNS = 80
KEY_WAIT_SECONDS = 0.05
YES_ANSWERS = {"s", "si", "sí", "y", "yes"}
NO_ANSWERS = {"n", "no"}
SECRET_SUMMARY = "••••••"
OTHER_VALUE = object()

DEFAULT_MESSAGES = {
    "interrupted": "Cancelado: no se cambió nada.",
    "terminated": "Terminado: no se cambió nada.",
    "yes": "sí",
    "no": "no",
    "none": "ninguna",
    "marked": lambda count: f"{count} {'marcada' if count == 1 else 'marcadas'}",
    "no_matches": "nada coincide: Backspace borra, Esc limpia",
    "no_matches_with_other": lambda query: f"nada coincide: Enter escribe «{query}» como otro valor",
    "other_label": "Otro…",
    "other_description": "escribir un valor",
    "answer_yes_or_no": "Respondé s o n.",
    "mark_at_least": lambda minimum: f"Marcá al menos {minimum}.",
    "number_in_range": lambda total: f"Elegí un número entre 1 y {total}.",
    "numbers_in_range": lambda total: f"Usá números entre 1 y {total}, separados por coma.",
    "number_prompt": lambda total: f"Número [1-{total}]: ",
    "numbers_prompt": "Números separados por coma (vacío: ninguna): ",
    "other_prompt": "Valor",
    "default_mark": "(por defecto)",
    "typed_mismatch": lambda expected: f"No coincide: escribí «{expected}».",
    "blockers": {
        "no-input": "se pasó --no-input",
        "not-a-terminal": "stdin o stderr no es una terminal",
        "ci": "corre en CI",
        "dumb-terminal": "la terminal es TERM=dumb",
        "agent": "corre bajo un agente",
    },
}

Validator = Callable[[str], Optional[str]]


class PromptUnavailableError(Exception):
    """Se lanza al pedir un prompt cuando no se puede preguntar. El CLI sale con 2 y nombra `flag`."""

    def __init__(self, question: str, reason: Optional[str], flag: Optional[str] = None,
                 description: Optional[str] = None):
        suffix = f"; pasá {flag}" if flag else ""
        super().__init__(f"PromptSession: no puedo preguntar «{question}»: {description or reason}{suffix}")
        self.reason = reason
        self.flag = flag


class PromptTerminated(BaseException):
    """SIGTERM durante la sesión: `PromptSession.__exit__` limpia y sale con 143."""


class Shortcut(NamedTuple):
    """Atajo de toda la corrida. `action(session)` corre en el hilo lector; si dibuja, usa `session.write`."""

    keys: Tuple[str, ...]
    action: Callable[["PromptSession"], None]
    legend: Optional[Tuple[str, str]] = None


class Outcome(NamedTuple):
    value: object
    summary: str


class Other(NamedTuple):
    """Opción «✎ Otro…» de un select: `validate` es la misma función que valida el flag."""

    validate: Validator = lambda value: None
    placeholder: str = ""


def _edit(current: str, key: Key) -> str:
    if key.name == "backspace":
        return current[:-1]
    if key.name == "clearLine":
        return ""
    return current + key.text if key.text else current


class PromptSession:
    """Sesión de prompts. `mode`: `rich` (flechas y redibujo), `plain` (sin color: menú numerado y renglones que
    no se borran) o `none` (no se puede preguntar; `blocker` dice por qué)."""

    def __init__(self, tool_name: str, no_input: bool = False, shortcuts: Sequence[Shortcut] = (),
                 theme: Optional[Dict] = None, reserved_rows: int = 0,
                 on_interrupt: Optional[Callable[[], Optional[str]]] = None, messages: Optional[Dict] = None,
                 input_stream=None, output_stream=None, environment=None, intercept_key: Optional[Callable[[str], bool]] = None, surface=None):
        if not tool_name:
            raise TypeError("PromptSession: falta tool_name, que decide la variable <TOOL>_AGENT")
        self.input_stream = input_stream or sys.stdin
        self.output = output_stream or sys.stderr
        environment = os.environ if environment is None else environment
        self.messages = dict(DEFAULT_MESSAGES)
        self.messages.update(messages or {})
        self.messages["blockers"] = {**DEFAULT_MESSAGES["blockers"], **(messages or {}).get("blockers", {})}
        availability = prompt_availability(tool_name, no_input, self.input_stream, self.output, environment)
        self.can_prompt = availability.allowed
        self.blocker = availability.reason
        self._depth = detect_color_depth(self.output, tool_name, environment)
        self.painter = Painter(self._depth, theme or DEFAULT_THEME)
        self.mode = "none" if not self.can_prompt else ("plain" if self.painter.plain else "rich")
        self.navigable = False
        self.history = None
        self.pending_summary = ""
        self.shortcuts = list(shortcuts)
        self.intercept_key = intercept_key
        self._surface = surface
        self.reserved_rows = reserved_rows
        self.on_interrupt = on_interrupt
        self._lock = threading.RLock()
        self._keys: "queue.Queue[Key]" = queue.Queue()
        self._active = None
        self._drawn_lines = 0
        self._input_ended = False
        self._interrupt_requested = False
        self._closed = False
        self._previous_handlers = {}
        self._keyboard = None if self.mode == "none" else Keyboard(self._dispatch, self._end_of_input, self.input_stream)

    @property
    def blocker_description(self) -> Optional[str]:
        """Por qué no se puede preguntar, en palabras (para el error de exit 2)."""
        return self.messages["blockers"].get(self.blocker) if self.blocker else None

    # ── Ciclo de vida ─────────────────────────────────────────────────────────────────────────────────────────
    def __enter__(self) -> "PromptSession":
        self.start()
        return self

    def __exit__(self, exception_type, exception, traceback) -> bool:
        if exception_type is not None and issubclass(exception_type, KeyboardInterrupt):
            self._cancel(EXIT_INTERRUPTED)
        if exception_type is not None and issubclass(exception_type, PromptTerminated):
            self._cancel(EXIT_TERMINATED)
        self.close()
        return False

    def start(self) -> None:
        """Toma el teclado hasta `close()`, así los atajos andan también durante los pasos."""
        if not self._keyboard or self._keyboard.active or self._closed:
            return
        enable_windows_virtual_terminal(self.output)
        self._keyboard.start()
        if self.mode == "rich":
            self._write(HIDE_CURSOR)
        if threading.current_thread() is threading.main_thread():
            self._install_handler(signal.SIGTERM, self._on_sigterm)
            if hasattr(signal, "SIGBREAK"):
                self._install_handler(signal.SIGBREAK, signal.default_int_handler)

    def close(self) -> None:
        """Restaura la terminal: modo de teclado, cursor y handlers de señales. Se puede llamar varias veces."""
        if self._closed:
            return
        self._closed = True
        if self._keyboard:
            self._keyboard.stop()
        if self.mode == "rich":
            self._write(SHOW_CURSOR)
        for signal_number, handler in self._previous_handlers.items():
            signal.signal(signal_number, handler)
        self._previous_handlers = {}

    def _install_handler(self, signal_number, handler) -> None:
        self._previous_handlers[signal_number] = signal.signal(signal_number, handler)

    def _on_sigterm(self, _signal_number, _frame) -> None:
        raise PromptTerminated()

    def _end_of_input(self) -> None:
        self._input_ended = True
        _thread.interrupt_main()

    def _cancel(self, code: int) -> None:
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # desde el segundo Ctrl+C: ignorarlo mientras se cierra
        notice = self.on_interrupt() if self.on_interrupt else None
        with self._lock:
            if self._active is not None and self.mode == "rich":
                self._erase()
            else:
                self._write("\n")
            self._active = None
        self.close()
        fallback = self.messages["terminated" if code == EXIT_TERMINATED else "interrupted"]
        self._write(self.painter.muted(notice or fallback) + "\n")
        raise SystemExit(code)

    # ── Salida ────────────────────────────────────────────────────────────────────────────────────────────────
    def _write(self, text: str) -> None:
        self.output.write(text)
        self.output.flush()

    def write(self, text: str) -> None:
        """Escribe en el stream de los prompts sin pisarse con un atajo que dibuja desde el hilo lector."""
        with self._lock:
            self._write(text)

    @property
    def columns(self) -> int:
        try:
            return os.get_terminal_size(self.output.fileno()).columns or DEFAULT_COLUMNS
        except (OSError, ValueError, AttributeError):
            return int(os.environ.get("COLUMNS", DEFAULT_COLUMNS))

    @property
    def rows(self) -> float:
        try:
            return os.get_terminal_size(self.output.fileno()).lines or math.inf
        except (OSError, ValueError, AttributeError):
            return math.inf

    def set_theme(self, theme: Dict) -> None:
        """Cambia el tema y redibuja la pregunta abierta."""
        with self._lock:
            self.painter = Painter(self._depth, theme)
            self.redraw()

    def redraw(self) -> None:
        with self._lock:
            if self.mode == "rich" and self._active is not None and getattr(self._active, "render", None):
                self._draw(self._active.render())

    def _back_to_start(self) -> str:
        return f"\r{ESCAPE}{self._drawn_lines - 1}A" if self._drawn_lines > 1 else "\r"

    def _refresh(self):
        """Recalcula las filas con la geometría actual sin bloquear el lector de teclas."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            if not getattr(self._active, "render", None):
                return None
            self.reserved_rows = self._surface.rows if self._surface.pinned else 0
            width = max(1, self.columns - 1)
            return [truncate_to_width(line, width) for line in self._active.render()]
        finally:
            self._lock.release()

    def _draw(self, lines: List[str]) -> None:
        width = max(1, self.columns - 1)
        if self._surface is not None:
            self._surface.live([truncate_to_width(line, width) for line in lines], self._refresh)
            self._drawn_lines = len(lines)
            return
        # Pintar antes de borrar el sobrante evita un cuadro vacío entre pulsaciones.
        body = f"{ESCAPE}K\n".join(truncate_to_width(line, width) for line in lines)
        self._write(self._back_to_start() + body + CLEAR_TO_END)
        self._drawn_lines = len(lines)

    def _erase(self) -> None:
        if self._surface is not None:
            self._surface.live([])
        elif self._drawn_lines:
            self._write(self._back_to_start() + CLEAR_TO_END)
        self._drawn_lines = 0

    def _question(self, message: str, suffix: str = "") -> str:
        return f"{self.painter.accent(self.painter.glyphs['question'], bold=True)} {self.painter.bold(message)}{suffix}"

    def _answered(self, message: str, answer: str) -> str:
        if self.mode == "plain":
            return f"{self.painter.glyphs['answered']} {message}: {answer}"
        return (f"{self.painter.paint('done', self.painter.glyphs['answered'])} {message} "
                f"{self.painter.muted('›')} {self.painter.accent(answer)}")

    def _error(self, problem: str) -> str:
        return "  " + self.painter.paint("error", f"{self.painter.glyphs['error']} {problem}")

    def capture(self, next_step):
        return capture(self, next_step)

    def _available(self):
        reserved = self._surface.rows if self._surface and self._surface.pinned else self.reserved_rows
        return max(1, (24 if math.isinf(self.rows) else self.rows) - reserved - 1)

    def _legend(self, kind: str, **state) -> List[str]:
        shortcuts = [shortcut.legend for shortcut in self.shortcuts if shortcut.legend]
        pairs = legend_pairs(kind, shortcuts=shortcuts, **state)
        def layout(entries):
            return layout_legend(entries, self.columns, self.painter.key, self.painter.muted)
        lines = layout(pairs)
        if self.navigable:
            lines.extend(["", *layout([("Ctrl+" + key[-1].upper(), entry[1]) for key, entry in NAVIGATION.items()])])
        return lines

    def _field(self, value: str, masked: bool, placeholder: str) -> str:
        glyphs = self.painter.glyphs
        shown = glyphs["secret"] * len(value) if masked else value
        field = self.painter.accent(shown) if shown else self.painter.muted(placeholder or "")
        return f"  {self.painter.accent(glyphs['pointer'])} {field}{self.painter.accent(glyphs['caret'])}"

    # ── Teclado ───────────────────────────────────────────────────────────────────────────────────────────────
    def _dispatch(self, key: Key) -> None:
        """Corre en el hilo lector: Ctrl+C corta, los atajos actúan y el resto va a la pregunta abierta."""
        if key.name == "interrupt":
            self._interrupt_requested = True  # la pregunta abierta lo ve aunque SIGINT esté ignorada
            _thread.interrupt_main()  # corta también un paso que no está leyendo teclas
            return
        if self.intercept_key and self.intercept_key(key.name if key.name != "character" else key.text):
            return
        for shortcut in self.shortcuts:
            if key.name in shortcut.keys or key.sequence in shortcut.keys:
                with self._lock:
                    shortcut.action(self)
                    self.redraw()
                return
        if self._active is not None:
            self._keys.put(key)

    def _next_key(self) -> Key:
        while True:
            try:
                return self._keys.get(timeout=KEY_WAIT_SECONDS)
            except queue.Empty:
                if self._input_ended or self._interrupt_requested:
                    raise KeyboardInterrupt from None

    def _ensure_can_prompt(self, message: str, flag: Optional[str]) -> None:
        if self.mode == "none":
            raise PromptUnavailableError(message, self.blocker, flag, self.blocker_description)
        if self._closed:
            raise RuntimeError(f"PromptSession: la sesión ya se cerró; no puedo preguntar «{message}»")
        if self._active is not None:
            raise RuntimeError(f"PromptSession: ya hay una pregunta abierta; no puedo abrir «{message}» a la vez")
        self.start()

    def _run_rich(self, prompt) -> object:
        """`prompt.render()` da las líneas y `prompt.handle_key(key)` devuelve un `Outcome` al terminar."""
        # El historial editable pertenece a la misma región que la pregunta, incluso al redimensionar.
        render = prompt.render

        def frame():
            lines = render()
            history = []
            for answer in self.history or []:
                if answer:
                    wrapped = physical_lines(answer, self.columns - 1)
                    history.extend([answer] if len(wrapped) == 1 else wrapped)
            room = max(0, self._available() - len(lines))
            background = history[max(0, len(history) - room):] + lines
            return prompt.overlay(background) if getattr(prompt, "detail", None) is not None else background

        prompt.render = frame
        with self._lock:
            self._clear_pending_keys()
            self._active = prompt
            self._draw(prompt.render())
        while True:
            key = self._next_key()
            with self._lock:
                if self.navigable and key.name in NAVIGATION and getattr(prompt, "detail", None) is None:
                    self._active = None
                    self._erase()
                    raise Navigate(NAVIGATION[key.name][0])
                outcome = prompt.handle_key(key)
                if outcome is None:
                    self._draw(prompt.render())
                    continue
                self._active = None
                if self.history is not None:
                    self.pending_summary = outcome.summary
                    self._erase()
                elif not outcome.summary:
                    self._erase()
                elif self._surface is not None:
                    self._surface.live([])
                    self._surface.print(outcome.summary + "\n")
                else:
                    self._write(self._back_to_start() + CLEAR_TO_END + outcome.summary + "\n")
                self._drawn_lines = 0
                return outcome.value

    def _clear_pending_keys(self) -> None:
        while not self._keys.empty():
            self._keys.get_nowait()

    def _read_line(self, prompt: str, masked: bool = False) -> str:
        """Renglón editable sin redibujo (modo plano), con eco de lo tipeado salvo en un secreto."""
        with self._lock:
            self._clear_pending_keys()
            self._active = prompt  # cualquier valor no nulo: las teclas van a la cola
            self._write((":atras · :menu · " if self.navigable else "") + prompt)
        value = ""
        try:
            while True:
                key = self._next_key()
                with self._lock:
                    if key.name == "enter":
                        self._write("\n")
                        if self.navigable and value in (":atras", ":menu"):
                            raise Navigate(value)
                        return value
                    if key.name == "backspace" and value:
                        value = value[:-1]
                        if not masked:
                            self._write("\b \b")
                    elif key.name == "clearLine":
                        if not masked:
                            self._write("\b \b" * len(value))
                        value = ""
                    elif key.text:
                        value += key.text
                        if not masked:
                            self._write(key.text)
        finally:
            self._active = None

    def _read_valid_line(self, prompt: str, validate: Validator, masked: bool = False,
                         default: Optional[str] = None) -> str:
        while True:
            typed = self._read_line(prompt, masked)
            value = default if typed == "" and default is not None else typed
            problem = validate(value)
            if not problem:
                return value
            self.write(self._error(problem).lstrip() + "\n")

    # ── Confirm ───────────────────────────────────────────────────────────────────────────────────────────────
    def confirm(self, message: str, default: Optional[bool] = None, flag: Optional[str] = None, *, destructive=False, transient=False) -> bool:
        """Sí o no. El default va en mayúscula (`[s/N]`); otra respuesta repite la pregunta."""
        self._ensure_can_prompt(message, flag)
        default = not destructive if default is None else default
        marks = "[S/n]" if default else "[s/N]"
        answer_text = lambda value: self.messages["yes"] if value else self.messages["no"]  # noqa: E731

        def parse(typed: str) -> Optional[bool]:
            if typed in YES_ANSWERS:
                return True
            if typed in NO_ANSWERS:
                return False
            return None

        if self.mode == "plain":
            while True:
                typed = self._read_line(f"{message} {marks}: ").strip().casefold()
                value = default if typed == "" else parse(typed)
                if value is not None:
                    self.write(self._answered(message, answer_text(value)) + "\n")
                    return value
                self.write(self.messages["answer_yes_or_no"] + "\n")

        session = self

        class ConfirmPrompt:
            focused = default
            error = ""

            def render(self):
                return [session._question(message),
                        "   ".join(session.painter.accent("❯ " + label, bold=True) if self.focused == value else "  " + label
                                   for value, label in [(True, "✅ " + answer_text(True)), (False, "❌ " + answer_text(False))]),
                        *([session._error(self.error)] if self.error else []), "",
                        *session._legend("confirm", default_yes=self.focused)]

            def handle_key(self, key):
                if key.name in ("left", "right"):
                    self.focused = key.name == "left"
                    self.error = ""
                    return None
                value = self.focused if key.name == "enter" else parse(key.text.casefold())
                if value is None:
                    self.error = session.messages["answer_yes_or_no"] if key.text else self.error
                    return None
                return Outcome(value, "" if transient else session._answered(message, answer_text(value)))

        return self._run_rich(ConfirmPrompt())

    # ── Texto, secreto y confirmación escribiendo ─────────────────────────────────────────────────────────────
    def text(self, message: str, placeholder: str = "", default: Optional[str] = None,
             validate: Validator = lambda value: None, flag: Optional[str] = None, *, local=False) -> str:
        """Texto libre con validación; el error va junto al campo y no lo cierra."""
        return self._ask_text(message, placeholder, default, validate, flag, masked=False, local=local)

    def secret(self, message: str, validate: Validator = lambda value: None, flag: Optional[str] = None) -> str:
        """Texto enmascarado: nunca se muestra, ni en la línea resumida."""
        return self._ask_text(message, "", None, validate, flag, masked=True)

    def typed_confirmation(self, message: str, expected: str, flag: Optional[str] = None) -> bool:
        """Confirma una acción grave escribiendo `expected` (el nombre del recurso)."""
        mismatch = self.messages["typed_mismatch"](expected)
        self._ask_text(message, "", None, lambda value: None if value == expected else mismatch, flag, masked=False)
        return True

    def _ask_text(self, message, placeholder, default, validate, flag, masked, local=False) -> str:
        self._ensure_can_prompt(message, flag)
        summary_of = lambda value: SECRET_SUMMARY if masked else value  # noqa: E731
        if self.mode == "plain":
            hints = [f"({placeholder})" if placeholder else "", f"[{default}]" if default is not None and not masked else ""]
            hint = " ".join(part for part in hints if part)
            value = self._read_valid_line(f"{message}{' ' + hint if hint else ''}: ", validate, masked, default)
            self.write(self._answered(message, summary_of(value)) + "\n")
            return value

        session = self

        class TextPrompt:
            value = ""
            error = ""

            def render(self):
                shown_placeholder = placeholder or ("" if masked or default is None else default)
                return [session._question(message), session._field(self.value, masked, shown_placeholder),
                        *([session._error(self.error)] if self.error else []), "",
                        *([session.painter.muted(placeholder)] if local and placeholder and self.value else []),
                        *session._legend("text", value=self.value)]

            def handle_key(self, key):
                self.error = ""
                if key.name == "enter":
                    candidate = default if self.value == "" and default is not None else self.value
                    problem = validate(candidate)
                    if problem:
                        self.error = problem
                        if masked:
                            self.value = ""
                        return None
                    return Outcome(candidate, session._answered(message, summary_of(candidate)))
                self.value = "" if key.name == "escape" else _edit(self.value, key)
                if local and self.value:
                    self.error = validate(self.value) or ""
                return None

        return self._run_rich(TextPrompt())

    # ── Select y multiselect ──────────────────────────────────────────────────────────────────────────────────
    def select(self, message: str, choices: Sequence[Choice], default: Optional[str] = None,
               other: Optional[Other] = None, flag: Optional[str] = None, *, details=None, transient=False) -> str:
        """Una opción, con filtro y ventana. Con `other`, la última opción «✎ Otro…» abre texto libre."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        listed = list(choices) + (COMMANDS if self.navigable else [])
        if not self._arrow_menu_fits(listed + ([self._other_choice()] if other else []), False, message):
            while True:
                value = self._plain_list(message, listed, default, other, multiple=False, minimum=0)
                if self.navigable and value in (":atras", ":menu"):
                    raise Navigate(value)
                if not details or value not in details:
                    return value
                self.write(details[value] + "\n")
        value = self._rich_list(message, listed, default, other, False, 0, details, transient)
        if self.navigable and value in (":atras", ":menu"):
            raise Navigate(value)
        return value

    def multiselect(self, message: str, choices: Sequence[Choice], minimum: int = 0,
                    flag: Optional[str] = None) -> List[str]:
        """Varias opciones, con filtro: Espacio marca (no entra al filtro) y las marcas sobreviven al filtro."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        if not self._arrow_menu_fits(choices, True, message):
            return self._plain_list(message, list(choices), None, None, multiple=True, minimum=minimum)
        return self._rich_list(message, list(choices), None, None, multiple=True, minimum=minimum)

    def _arrow_menu_fits(self, choices, multiple: bool, message) -> bool:
        """Si el menú con flechas entra en el alto de la terminal (al menos 3 opciones o la lista entera, con la
        pregunta, las flechas y la leyenda). Si no, va el menú numerado: se imprime una vez y el scroll no lo rompe."""
        if self.mode != "rich":
            return False
        legend = self._legend("multiselect" if multiple else "select", query="")
        total = len(choices)
        fixed_rows = len(physical_lines("? " + message, self.columns - 1)) + 3 + len(legend)
        if self.navigable and not multiple:
            fixed_rows += 1 + sum(len(physical_lines("    " + command.shown_label, self.columns - 1)) for command in COMMANDS)
            total -= len(COMMANDS)
        label = self._labeler(choices)
        width = max(visible_width(label(choice)) for choice in choices)
        for choice in choices[:total]:
            line = " " * (4 if multiple else 2) + label(choice)
            if choice.description:
                line += " " * (width - visible_width(label(choice)) + 2) + choice.description
            if len(physical_lines(line, self.columns - 1)) > self._available() - fixed_rows:
                return False
        return window_size(self._available(), fixed_rows, total=total) > 0

    @staticmethod
    def _validate_choices(message: str, choices: Sequence[Choice]) -> None:
        if not choices:
            raise ValueError(f"PromptSession: «{message}» necesita al menos una opción")

    def _other_choice(self) -> Choice:
        label = self.messages["other_label"]
        shown = f"{self.painter.glyphs['other']} {label}" if self.painter.plain else label
        return Choice(label, shown, self.messages["other_description"], "📝")

    def _labeler(self, choices):
        """Etiqueta de una opción del grupo, con emoji cuando hay color."""
        show_icons = choices_show_icons(choices, not self.painter.plain)
        return lambda choice: display_label(choice, show_icons)

    def _plain_list(self, message, choices, default, other, multiple, minimum):
        listed = choices + ([self._other_choice()] if other else [])
        label_of = self._labeler(choices)
        # La columna es estable incluso al filtrar o cambiar de página.
        label_width = max(visible_width(label_of(choice)) for choice in listed)
        is_other = lambda index: bool(other) and index == len(listed) - 1  # noqa: E731
        lines = [message]
        for index, choice in enumerate(listed):
            mark = f" {self.messages['default_mark']}" if not multiple and default is not None and choice.value == default else ""
            label = label_of(choice)
            gap = " " * (label_width - visible_width(label) + 2)
            description = gap + choice.description if choice.description else ""
            if self.navigable and choice == COMMANDS[0]:
                lines.append("")
            lines.append(f"  {index + 1:>{len(str(len(listed)))}}) {label}{description}{mark}")
        self.write("\n".join(lines) + "\n")
        in_range = lambda part: part.isascii() and part.isdigit() and 1 <= int(part) <= len(listed)  # noqa: E731
        if multiple:
            while True:
                parts = [part.strip() for part in self._read_line(self.messages["numbers_prompt"]).split(",") if part.strip()]
                if not all(in_range(part) for part in parts):
                    self.write(self.messages["numbers_in_range"](len(listed)) + "\n")
                    continue
                picked = {listed[int(part) - 1].value for part in parts}
                if len(picked) < minimum:
                    self.write(self.messages["mark_at_least"](minimum) + "\n")
                    continue
                values = [choice.value for choice in choices if choice.value in picked]
                self.write(self._answered(message, ", ".join(values) if values else self.messages["none"]) + "\n")
                return values
        while True:
            typed = self._read_line(self.messages["number_prompt"](len(listed))).strip()
            if typed == "" and default is not None:
                index = next((position for position, choice in enumerate(listed) if choice.value == default), -1)
            else:
                index = int(typed) - 1 if in_range(typed) else -1
            if index < 0:
                self.write(self.messages["number_in_range"](len(listed)) + "\n")
                continue
            if is_other(index):
                label = self.messages["other_prompt"]
                prompt = f"{label} ({other.placeholder}): " if other.placeholder else f"{label}: "
                value = self._read_valid_line(prompt, other.validate)
                self.write(self._answered(message, value) + "\n")
                return value
            self.write(self._answered(message, label_of(listed[index])) + "\n")
            return listed[index].value

    def _rich_list(self, message, choices, default, other, multiple, minimum, details=None, transient=False):
        session = self
        other_choice = self._other_choice() if other else None
        actions = [choice for choice in choices if choice not in COMMANDS] if self.navigable and not multiple else choices
        navigation = COMMANDS if self.navigable and not multiple else []
        listed = actions + ([other_choice] if other_choice else []) + navigation
        label_of = self._labeler(choices)
        # La columna es estable incluso al filtrar o cambiar de página.
        label_width = max(visible_width(label_of(choice)) for choice in listed)
        messages = self.messages

        class ListPrompt:
            detail = None
            offset = 0
            query = ""
            cursor = max(0, next((index for index, choice in enumerate(listed) if choice.value == default), 0))
            page_size = MINIMUM_VISIBLE_OPTIONS
            before_search = 0
            marked = set()
            error = ""
            other_text = None  # texto de «Otro…» mientras se escribe

            def shown(self) -> List[int]:
                if not navigation:
                    return rank_choices(listed, self.query)
                boundary = len(listed) - len(navigation)
                matches = rank_choices(listed[:boundary], self.query)
                return matches + list(range(boundary, len(listed)))

            def overlay(self, background):
                lines, self.offset = panel(background, self.detail.shown_label, details[self.detail.value], self.offset,
                                           session.columns, session._available(), session.painter)
                return lines

            def render(self):
                painter = session.painter
                if self.other_text is not None:
                    return [session._question(message), session._field(self.other_text, False, other.placeholder),
                            *([session._error(self.error)] if self.error else []), "",
                            *session._legend("other", value=self.other_text)]
                shown = self.shown()
                counter = painter.muted(f" · {messages['marked'](len(self.marked))}") if multiple else ""
                typed = f" {painter.muted('›')} {painter.accent(self.query, bold=True)}" if self.query else ""
                self.page_size = MINIMUM_VISIBLE_OPTIONS
                legend = session._legend("multiselect" if multiple else "select", query=self.query)
                errors = [session._error(self.error)] if self.error else []
                width = session.columns - 1
                heading = session._question(message, counter + typed)
                capacity = session._available() - len(physical_lines(heading, width)) - len(errors) - len(legend) - 1
                rows = []
                if len(shown) == len(navigation):
                    hint = messages["no_matches_with_other"](self.query) if other_choice else messages["no_matches"]
                    rows.append("  " + painter.muted(hint))
                if shown:
                    blocks = []
                    for position in range(len(shown)):
                        choice = listed[shown[position]]
                        focused = position == self.cursor
                        pointer = painter.accent(painter.glyphs["pointer"], bold=True) if focused else " "
                        box = ""
                        if multiple:
                            box = (painter.paint("done", painter.glyphs["checked"]) if choice.value in self.marked
                                   else painter.muted(painter.glyphs["unchecked"])) + " "
                        label = painter.accent(label_of(choice), bold=True) if focused else label_of(choice)
                        gap = " " * (label_width - visible_width(label) + 2)
                        description = gap + painter.muted(choice.description) if choice.description else ""
                        line = f"{pointer} {box}{label}{description}"
                        wrapped = physical_lines(line, width)
                        block = [line] if len(wrapped) == 1 else [painter.accent(part, bold=True) if focused else part for part in wrapped]
                        blocks.append(([""] if choice == COMMANDS[0] else []) + block)
                    footer = blocks[-len(navigation):] if navigation else []
                    if footer:
                        blocks = blocks[:-len(footer)]
                        capacity -= sum(map(len, footer))
                    focus = max(0, min(self.cursor, len(blocks) - 1))
                    visible = physical_window([len(block) for block in blocks], focus, max(1, capacity))
                    self.page_size = max(1, visible.end - visible.start)
                    if visible.hidden_above:
                        rows.append("  " + painter.muted(f"↑ {visible.hidden_above} más"))
                    for block in blocks[visible.start:visible.end]:
                        rows.extend(block)
                    if visible.hidden_below:
                        rows.append("  " + painter.muted(f"↓ {visible.hidden_below} más"))
                    for block in footer:
                        rows.extend(block)
                paged = len(shown) - len(navigation) > self.page_size
                position = painter.muted(f" · {self.cursor + 1}/{len(shown)} · PgUp/PgDn") if paged else ""
                question = physical_lines(heading, width)
                if len(question) == 1:
                    question = [heading + position]
                return [*question, *rows, *errors, "", *legend]

            def handle_other_key(self, key):
                self.error = ""
                if key.name == "enter":
                    problem = other.validate(self.other_text)
                    if problem:
                        self.error = problem
                        return None
                    return Outcome(self.other_text, session._answered(message, self.other_text))
                if key.name == "escape":
                    self.other_text = "" if self.other_text else None
                else:
                    self.other_text = _edit(self.other_text, key)
                return None

            def handle_key(self, key):
                if self.detail is not None:
                    if key.name in ("enter", "escape"):
                        self.detail = None
                    size = page_size(session._available())
                    self.offset += {"up": -1, "down": 1, "pageUp": -size, "pageDown": size}.get(key.name, 0)
                    return None
                if self.other_text is not None:
                    return self.handle_other_key(key)
                shown = self.shown()
                self.error = ""
                if key.name == "up" and shown:
                    self.cursor = (self.cursor - 1) % len(shown)
                elif key.name == "down" and shown:
                    self.cursor = (self.cursor + 1) % len(shown)
                elif key.name == "home" and shown:
                    self.cursor = 0
                elif key.name == "end" and shown:
                    self.cursor = len(shown) - 1
                elif key.name == "pageUp" and shown:
                    self.cursor = max(0, self.cursor - self.page_size)
                elif key.name == "pageDown" and shown:
                    self.cursor = min(len(shown) - 1, self.cursor + self.page_size)
                elif key.name == "space" and multiple:
                    if shown:
                        value = listed[shown[self.cursor]].value
                        self.marked ^= {value}
                elif key.name == "enter":
                    if multiple:
                        if len(self.marked) < minimum:
                            self.error = messages["mark_at_least"](minimum)
                            return None
                        values = [choice.value for choice in choices if choice.value in self.marked]
                        return Outcome(values, session._answered(message, ", ".join(values) if values else messages["none"]))
                    if not shown or self.cursor < 0:
                        if other_choice:
                            self.other_text = self.query
                        return None
                    choice = listed[shown[self.cursor]]
                    if choice is other_choice:
                        self.other_text = ""
                        return None
                    if details and choice.value in details:
                        self.detail = choice
                        self.offset = 0
                        return None
                    return Outcome(choice.value, "" if transient or choice in COMMANDS else session._answered(message, label_of(choice)))
                elif key.name in ("backspace", "escape", "clearLine") or key.text:
                    if not self.query:
                        self.before_search = self.cursor
                    self.query = "" if key.name == "escape" else _edit(self.query, key)
                    self.cursor = 0 if self.query else (shown[self.cursor] if shown and self.cursor >= 0 else self.before_search)
                    if other_choice and self.query and len(self.shown()) == len(navigation):
                        self.cursor = -1
                return None

        prompt = ListPrompt()
        prompt.marked = set()
        return self._run_rich(prompt)
