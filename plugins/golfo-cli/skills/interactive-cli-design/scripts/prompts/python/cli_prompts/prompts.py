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
from types import SimpleNamespace
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .mouse import Mouse, mouse_available, wheel_key
from .flow import Navigate, capture, navigation_by_key, navigation_commands, page_size, panel
from .keyboard import Keyboard
from .keys import Key, describe_key
from .terminal_page import print_page
from .terminal_time import TimePrompt, TimeSelection, parse_time, time_input, time_label, time_pattern
from .legend import legend_pairs
from .terminal_ui import (Answer, EmptyState, Feedback, Inline, Legend, Lines, Notice, Option, Paragraph, Question,
                          Stack, Text, Wrap, prompt_ui)
from .terminal_controls import (CommandPrompt, Confirmation, ConfirmButtons, ConfirmLegend, History, IconLabel, InputLabel,
                                ListHeading, NumberedList, Prompt, TextPrompt, confirm_button_at, selection_page)
from .matching import MINIMUM_VISIBLE_OPTIONS, Choice, choices_show_icons, display_label, option_groups, rank_choices
from .style import DEFAULT_THEME, Painter, detect_color_depth, enable_windows_virtual_terminal, prompt_availability
from .text import visible_width

EXIT_INTERRUPTED = 130
EXIT_TERMINATED = 143
ESCAPE = "\x1b["
HIDE_CURSOR = f"{ESCAPE}?25l"
SHOW_CURSOR = f"{ESCAPE}?25h"
CLEAR_TO_END = f"{ESCAPE}0J"
DEFAULT_COLUMNS = 80
# A 46 columnas, un menú de captura con dos opciones, navegación y leyendas usa 13 filas y el cursor otra.
MINIMUM_PROMPT_ROWS = 14
KEY_WAIT_SECONDS = 0.05
YES_ANSWERS = {"s", "si", "sí", "y", "yes"}
BACK_PAIR = ("Esc", "volver")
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
    "no_matches": "nada coincide. Probá con otro filtro.",
    "no_matches_with_other": lambda query: f"nada coincide. Podés usar «{query}» como otro valor.",
    "other_label": "Otro…",
    "other_description": "escribir un valor",
    "answer_yes_or_no": "Respondé s o n.",
    "mark_at_least": lambda minimum: f"Marcá al menos {minimum}.",
    "number_in_range": lambda total: f"Elegí un número entre 1 y {total}.",
    "numbers_in_range": lambda total: f"Usá números entre 1 y {total}, separados por coma.",
    "number_prompt": lambda total: f"Número [1-{total}]: ",
    "numbers_prompt": "Números separados por coma (vacío: ninguna): ",
    "numbers_prompt_keep": "Números separados por coma (vacío: como está; 0: ninguna): ",
    "current_mark": "(elegida)",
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


class _LiveFrame(NamedTuple):
    """La sesión recompone la pantalla sin modificar el control que recibe."""

    render: Callable[[], List[str]]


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


def show_help(component, *, tool_name, version, description, short_name=None, effect=None, font=None, palette=None, output_stream=None):
    """Imprime la ayuda declarativa en stdout con el mismo encabezado que el comando."""
    stream = output_stream or sys.stdout
    enable_windows_virtual_terminal(stream)
    ui = prompt_ui(Painter(detect_color_depth(stream, tool_name)))
    print_page(component, name=tool_name, version=version, description=description,
               short_name=short_name, effect=effect, font=font, palette=palette, stream=stream, ui=ui, fixed_header=True)


class PromptSession:
    """Sesión de prompts. `mode`: `rich` (flechas y redibujo), `plain` (sin color: menú numerado y renglones que
    no se borran) o `none` (no se puede preguntar; `blocker` dice por qué)."""

    def __init__(self, tool_name: str, no_input: bool = False, shortcuts: Sequence[Shortcut] = (),
                 theme: Optional[Dict] = None, reserved_rows: int = 0,
                 on_interrupt: Optional[Callable[[], Optional[str]]] = None, messages: Optional[Dict] = None,
                 input_stream=None, output_stream=None, environment=None, intercept_key: Optional[Callable[[str], bool]] = None, surface=None,
                 *, version=None, description=None, short_name=None, effect=None, font=None, palette=None, fixed_header=True,
                 navigation_keys: Optional[Dict[str, str]] = None, mouse=True, presentation=True):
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
        self._mouse = Mouse(mouse and self.mode == "rich" and mouse_available(environment), self._write)
        # Con presentation=False el CLI ya se presentó con su lanzador: ni encabezado fijo ni renglón de respaldo.
        self._owns_header = surface is None and not reserved_rows and intercept_key is None and presentation
        self._header = None
        title = f"{tool_name} v{version}" if version else tool_name
        self._fallback = Paragraph(f"{title} · {description}" if description else title, tone="strong")
        if self.mode == "rich" and self._owns_header and fixed_header:
            from .pinned_header import create_pinned_header, launcher_config_file

            config_file = launcher_config_file(tool_name, environment.get("VIVID_LAUNCHER_CONFIG_DIR"), env=environment)
            self._header = create_pinned_header(tool_name, version, description or tool_name, short_name=short_name,
                                                stream=self.output, env=environment, effect=effect, font=font, palette=palette, config_file=config_file,
                                                minimum_scroll_rows=MINIMUM_PROMPT_ROWS)
            surface = self._header
            intercept_key = self._header.handle_picker_key
            controls = [Shortcut((*item["keys"], describe_key(item["keys"][0]).name), item["action"])
                        for item in self._header.shortcuts]
            shortcuts = [*controls, *shortcuts]
        self._navigation = navigation_by_key(navigation_keys, shortcuts)
        self._commands = navigation_commands(environment)
        self.navigable = False
        self._nested = False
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
        if self._closed or self._keyboard and self._keyboard.active:
            return
        if not self._keyboard:
            self._watch_signals()  # sin preguntas también se cancela con aviso y 143
            return
        enable_windows_virtual_terminal(self.output)
        try:
            if self._owns_header and not (self._header and self._header.pin()):
                self.print(self._fallback)
            self._keyboard.start()
            if self.mode == "rich":
                self._write(HIDE_CURSOR)
        except BaseException:
            self.close()
            raise
        self._watch_signals()

    def _watch_signals(self) -> None:
        if not self._previous_handlers and threading.current_thread() is threading.main_thread():
            self._install_handler(signal.SIGTERM, self._on_sigterm)
            if hasattr(signal, "SIGBREAK"):
                self._install_handler(signal.SIGBREAK, signal.default_int_handler)

    def close(self) -> None:
        """Restaura la terminal: modo de teclado, cursor y handlers de señales. Se puede llamar varias veces."""
        if self._closed:
            return
        self._closed = True
        try:
            if self._keyboard:
                self._keyboard.stop()
        finally:
            self._mouse.track(False)
            if self._header:
                self._header.unpin()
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
        self._write(self._line(Notice(notice or fallback)) + "\n")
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
            return self._fit_lines(self._active.render())
        finally:
            self._lock.release()

    def _fit_lines(self, lines):
        return prompt_ui(self.painter).render(Lines(lines, clip=True), max(1, self.columns - 1))

    def _draw(self, lines: List[str]) -> None:
        visible = self._fit_lines(lines)
        if self._surface is not None:
            self._surface.live(visible, self._refresh)
            self._drawn_lines = len(lines)
            return
        # Pintar antes de borrar el sobrante evita un cuadro vacío entre pulsaciones.
        body = f"{ESCAPE}K\n".join(visible)
        self._write(self._back_to_start() + body + CLEAR_TO_END)
        self._drawn_lines = len(lines)

    def _erase(self) -> None:
        if self._surface is not None:
            self._surface.live([])
        elif self._drawn_lines:
            self._write(self._back_to_start() + CLEAR_TO_END)
        self._drawn_lines = 0

    def _render(self, component):
        return prompt_ui(self.painter).render(component, max(4, self.columns - 1))

    def _line(self, component):
        return "\n".join(self._render(component))

    def print(self, component):
        """Agrega una vista al historial del encabezado."""
        with self._lock:
            write = self._surface.print if self._surface is not None else self._write
            write(self._line(component) + "\n")

    def live(self, component):
        """Reemplaza la vista temporal de un paso y la recompone al redimensionar."""
        with self._lock:
            if component is None:
                self._erase()
            elif self.mode != "rich":
                self.print(component)
            elif self._surface is not None:
                self._surface.live(self._render(component), lambda: self._render(component))
            else:
                self._draw(self._render(component))

    def _answered(self, message: str, answer: str) -> str:
        return self._line(Answer(message, answer, self.painter))

    def capture(self, next_step):
        return capture(self, next_step, write=self._surface.print if self._surface is not None else self.write)

    def _available(self):
        reserved = self._surface.rows if self._surface and self._surface.pinned else self.reserved_rows
        return max(1, (24 if math.isinf(self.rows) else self.rows) - reserved - 1)

    def _navigation_legend(self):
        if not self.navigable:
            return None
        commands = [(key, command.label) for key, command in self._navigation.values()]
        return Legend(commands, gap=3, margin={"top": 1})

    def _legend(self, kind: str, *, before=0, **state):
        back = [BACK_PAIR] if state.pop("can_leave", True) and self._nested else []
        shortcuts = back + [shortcut.legend for shortcut in self.shortcuts if shortcut.legend]
        if kind == "confirm":
            controls = ConfirmLegend(state["default_yes"], yes=self.messages["yes"], no=self.messages["no"],
                                     extra=shortcuts, gap=3)
        else:
            pairs = [pair for pair in legend_pairs(kind, shortcuts=(), **state) if not back or pair[0] != BACK_PAIR[0]]
            controls = Legend([*pairs, *shortcuts], gap=3)
        return Stack(controls, self._navigation_legend(), margin={"top": before})

    # ── Teclado ───────────────────────────────────────────────────────────────────────────────────────────────
    def _dispatch(self, key: Key) -> None:
        """Corre en el hilo lector: Ctrl+C corta, los atajos actúan y el resto va a la pregunta abierta."""
        if key.name == "interrupt":
            self._interrupt_requested = True  # la pregunta abierta lo ve aunque SIGINT esté ignorada
            _thread.interrupt_main()  # corta también un paso que no está leyendo teclas
            return
        wheel = wheel_key(key.sequence)
        if wheel:
            self._dispatch(describe_key(wheel))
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

    def _run_rich(self, prompt, *, active_overlay=lambda: None) -> object:
        """Solo un control que declara una capa activa bloquea la navegación de la captura. `prompt.handle_click(line, column)`
        responde a un clic, en coordenadas de la pregunta, mientras `prompt.can_click()`."""
        can_click = getattr(prompt, "can_click", lambda: False)
        line_count = 0

        def frame():
            nonlocal line_count
            lines = prompt.render()
            line_count = len(lines)
            background = self._render(History(self.history or [], Lines(lines), self._available()))
            overlay = active_overlay()
            return overlay(background) if overlay is not None else background

        def show():
            self._draw(frame())
            self._mouse.track(can_click())

        with self._lock:
            self._clear_pending_keys()
            self._active = _LiveFrame(frame)
            show()
        while True:
            key = self._next_key()
            with self._lock:
                click = self._mouse.read(key.sequence, line_count)
                if click is not None and (not click or not can_click() or active_overlay() is not None):
                    continue
                if self.navigable and key.sequence in self._navigation and active_overlay() is None:
                    self._active = None
                    self._mouse.track(False)
                    self._erase()
                    raise Navigate(self._navigation[key.sequence][1].value)
                is_leaving = self._nested and key.name == "escape" and prompt.can_leave()
                outcome = Outcome(None, "") if is_leaving else prompt.handle_click(*click) if click else prompt.handle_key(key)
                if outcome is None:
                    show()
                    continue
                self._active = None
                self._mouse.track(False)
                if self._nested:
                    self._erase()
                elif self.history is not None:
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
            commands = [command.value for command in self._commands] if self.navigable else []
            self._write(self._line(CommandPrompt(commands, prompt)))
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
            self.write(self._line(Feedback(problem, self.painter)) + "\n")

    # ── Tiempo ───────────────────────────────────────────────────────────────────────────────────────────────
    def time(self, message: str, *, initial: Dict[str, int], flag=None, **props) -> Dict[str, int]:
        """Las claves de initial determinan los campos visibles y la forma del resultado."""
        self._ensure_can_prompt(message, flag)
        selection = TimeSelection(initial)
        if self.mode == "plain":
            default = time_input(initial)
            label = self._line(InputLabel(message, placeholder=time_pattern(initial), default=default))
            while True:
                typed = self._read_line(label)
                try:
                    value = parse_time(typed or default, initial)
                except ValueError as error:
                    self.print(Feedback(str(error), self.painter))
                    continue
                self.write(self._answered(message, time_label(value)) + "\n")
                return value

        session = self
        shortcuts = [BACK_PAIR] * self._nested + [shortcut.legend for shortcut in self.shortcuts if shortcut.legend]

        class TimeController:
            def can_leave(self):
                return selection.draft is None

            def render(self):
                return session._render(TimePrompt(message, selection, painter=session.painter, extra=shortcuts,
                                                  navigation=session._navigation_legend(), **props))

            def handle_key(self, key):
                value = selection.input(key.text or key.name)
                if value is not None:
                    return Outcome(value, session._answered(message, time_label(value)))

        return self._run_rich(TimeController())

    # ── Confirm ───────────────────────────────────────────────────────────────────────────────────────────────
    def confirm(self, message: str, default: Optional[bool] = None, flag: Optional[str] = None, *, destructive=False, transient=False) -> bool:
        """Sí o no. El default va en mayúscula (`[s/N]`); otra respuesta repite la pregunta."""
        self._ensure_can_prompt(message, flag)
        default = not destructive if default is None else default
        answer_text = lambda value: self.messages["yes"] if value else self.messages["no"]  # noqa: E731

        def parse(typed: str) -> Optional[bool]:
            if typed in YES_ANSWERS:
                return True
            if typed in NO_ANSWERS:
                return False
            return None

        if self.mode == "plain":
            while True:
                question = self._line(Inline(Text(message), Confirmation(default), gap=1))
                typed = self._read_line(self._line(InputLabel(question))).strip().casefold()
                value = default if typed == "" else parse(typed)
                if value is not None:
                    self.write(self._answered(message, answer_text(value)) + "\n")
                    return value
                self.write(self._line(Notice(self.messages["answer_yes_or_no"], tone="plain")) + "\n")

        session = self
        heading = Question(message, self.painter)

        class ConfirmPrompt:
            focused = default
            error = ""

            def can_leave(self):
                return True

            def can_click(self):
                return True

            def buttons(self):
                return ConfirmButtons(self.focused, answer_text(True), answer_text(False))

            def answered(self, value):
                return Outcome(value, "" if transient else session._answered(message, answer_text(value)))

            def handle_click(self, line, column):
                value = confirm_button_at(prompt_ui(session.painter), max(4, session.columns - 1), self.buttons(),
                                          line - len(session._render(heading)), column)
                if value is None:
                    return None
                # En algo que quita datos, el primer clic sobre Sí solo mueve el foco: el que activa la ventana no ejecuta.
                if destructive and value and not self.focused:
                    self.focused = True
                    self.error = ""
                    return None
                return self.answered(value)

            def render(self):
                return session._render(Prompt(
                    heading, self.buttons(),
                    session._legend("confirm", before=1, default_yes=self.focused),
                    error=Feedback(self.error, session.painter, margin={"left": 2}) if self.error else None))

            def handle_key(self, key):
                if key.name in ("left", "right"):
                    self.focused = key.name == "left"
                    self.error = ""
                    return None
                value = self.focused if key.name == "enter" else parse(key.text.casefold())
                if value is None:
                    self.error = session.messages["answer_yes_or_no"] if key.text else self.error
                    return None
                return self.answered(value)

        return self._run_rich(ConfirmPrompt())

    # ── Texto, secreto y confirmación escribiendo ─────────────────────────────────────────────────────────────
    def text(self, message: str, placeholder: str = "", default: Optional[str] = None,
             validate: Validator = lambda value: None, flag: Optional[str] = None, *, local=False, initial_value="") -> str:
        """Texto libre con validación; el error va junto al campo y no lo cierra. `initial_value` ya está escrito al abrir."""
        return self._ask_text(message, placeholder, default, validate, flag, masked=False, local=local, initial_value=initial_value)

    def secret(self, message: str, validate: Validator = lambda value: None, flag: Optional[str] = None) -> str:
        """Texto enmascarado: nunca se muestra, ni en la línea resumida."""
        return self._ask_text(message, "", None, validate, flag, masked=True)

    def typed_confirmation(self, message: str, expected: str, flag: Optional[str] = None) -> bool:
        """Confirma una acción grave escribiendo `expected` (el nombre del recurso)."""
        mismatch = self.messages["typed_mismatch"](expected)
        self._ask_text(message, "", None, lambda value: None if value == expected else mismatch, flag, masked=False)
        return True

    def _ask_text(self, message, placeholder, default, validate, flag, masked, local=False, initial_value="") -> str:
        self._ensure_can_prompt(message, flag)
        summary_of = lambda value: SECRET_SUMMARY if masked else value  # noqa: E731
        if self.mode == "plain":
            prompt = self._line(InputLabel(message, placeholder=placeholder, default=None if masked else default))
            value = self._read_valid_line(prompt, validate, masked, default)
            self.write(self._answered(message, summary_of(value)) + "\n")
            return value

        session = self

        class TextController:
            value = initial_value
            error = ""

            def can_leave(self):
                return self.value in ("", initial_value)

            def render(self):
                shown_placeholder = placeholder or ("" if masked or default is None else default)
                return session._render(TextPrompt(
                    message, self.value, session._legend("text", value=self.value, can_leave=self.can_leave()),
                    painter=session.painter, placeholder=shown_placeholder, masked=masked, problem=self.error,
                    hint=placeholder if local and self.value else "", indent=2))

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

        return self._run_rich(TextController())

    # ── Select y multiselect ──────────────────────────────────────────────────────────────────────────────────
    def select(self, message: str, choices: Sequence[Choice], default: Optional[str] = None,
               other: Optional[Other] = None, flag: Optional[str] = None, *, details=None, transient=False, initial_text=None,
               groups: Sequence[Tuple[int, str]] = ()) -> str:
        """Una opción, con filtro y ventana. Con `other`, la última opción «✎ Otro…» abre texto libre. `groups` son títulos no
        elegibles, `(posición de la primera opción, texto)`: se omiten con menos de seis opciones, al filtrar o si no
        entran con la lista completa."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        groups = option_groups(groups, len(choices))
        listed = list(choices) + (self._commands if self.navigable else [])
        if not self._arrow_menu_fits(listed, False, message, other):
            while True:
                value = self._plain_list(message, listed, default, other, multiple=False, minimum=0, groups=groups)
                if self.navigable and value in (":atras", ":menu"):
                    raise Navigate(value)
                if not details or value not in details:
                    return value
                self.write(self._line(Text(details[value])) + "\n")
        value = self._rich_list(message, listed, default, other, False, 0, details, transient, initial_text, groups=groups)
        if self.navigable and value in (":atras", ":menu"):
            raise Navigate(value)
        return value

    def multiselect(self, message: str, choices: Sequence[Choice], minimum: int = 0,
                    flag: Optional[str] = None, *, default: Sequence[str] = ()) -> List[str]:
        """Varias opciones, con filtro: Espacio marca (no entra al filtro) y las marcas sobreviven al filtro."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        if not self._arrow_menu_fits(choices, True, message):
            return self._plain_list(message, list(choices), default, None, multiple=True, minimum=minimum)
        return self._rich_list(message, list(choices), None, None, multiple=True, minimum=minimum, initial_marks=default)

    def nested(self, step):
        """Preguntas auxiliares de una vista: no dejan resumen y Esc devuelve `None` sin cambiar nada."""
        previous, self._nested = self._nested, True
        try:
            return step()
        finally:
            self._nested = previous

    def custom(self, message, view, handle_key):
        """Vista propia con el mismo teclado, encabezado y redibujo. Termina cuando `handle_key` devuelve un valor."""
        self._ensure_can_prompt(message, None)
        if self.mode != "rich":
            raise RuntimeError(f"PromptSession: «{message}» necesita una terminal con color y flechas")
        session = self

        class CustomPrompt:
            def can_leave(self):
                return False

            def render(self):
                return session._render(view(SimpleNamespace(
                    ui=prompt_ui(session.painter), columns=max(4, session.columns - 1), rows=session._available(), painter=session.painter,
                    shortcuts=[shortcut.legend for shortcut in session.shortcuts if shortcut.legend])))

            def handle_key(self, key):
                value = handle_key(key)
                return None if value is None else Outcome(value, "")

        return self._run_rich(CustomPrompt())

    def _list_page(self, message, listed, shown, *, multiple, navigation, other, cursor=0, query="",
                   marked=(), error="", labels=None, groups=()):
        """La decisión de mostrar el menú usa los mismos componentes que la página activa."""
        painter = self.painter
        if labels is None:
            labels = list(map(self._labeler(listed), listed))
        width = max(map(visible_width, labels))
        items = [Option(labels[index], position == cursor, painter,
                        checked=listed[index].value in marked if multiple else None,
                        description=listed[index].description, label_width=width if listed[index].description else 0)
                 for position, index in enumerate(shown)]
        boundary = len(items) - len(navigation)
        items, fixed = items[:boundary], items[boundary:]
        empty = None
        if not items:
            hint = self.messages["no_matches_with_other"](query) if other else self.messages["no_matches"]
            empty = EmptyState(hint, margin={"left": 2})
        return selection_page(
            prompt_ui(painter), self.columns - 1, self._available(),
            heading=ListHeading(message, painter=painter, query=query,
                                marked=self.messages["marked"](len(marked)) if multiple else None),
            items=items, cursor=cursor, commands=fixed, empty=empty, minimum=MINIMUM_VISIBLE_OPTIONS, indent=2, groups=groups,
            legend=self._legend("multiselect" if multiple else "select", before=1, query=query, can_leave=not query),
            error=Feedback(error, painter, margin={"left": 2}) if error else None)

    def _arrow_menu_fits(self, choices, multiple: bool, message, other=None) -> bool:
        if self.mode != "rich":
            return False
        navigation = self._commands if self.navigable and not multiple else []
        listed = list(choices)
        if other:
            listed.insert(len(listed) - len(navigation), self._other_choice())
        return self._list_page(message, listed, range(len(listed)), multiple=multiple,
                               navigation=navigation, other=other).fits

    @staticmethod
    def _validate_choices(message: str, choices: Sequence[Choice]) -> None:
        if not choices:
            raise ValueError(f"PromptSession: «{message}» necesita al menos una opción")

    def _other_choice(self) -> Choice:
        label = self.messages["other_label"]
        shown = self._line(IconLabel(self.painter.glyphs["other"], label)) if self.painter.plain else label
        return Choice(label, shown, self.messages["other_description"], "📝")

    def _labeler(self, choices):
        """Etiqueta de una opción del grupo, con emoji cuando hay color."""
        show_icons = choices_show_icons(choices, not self.painter.plain)
        return lambda choice: display_label(choice, show_icons)

    def _plain_list(self, message, choices, default, other, multiple, minimum, groups=()):
        listed = choices + ([self._other_choice()] if other else [])
        label_of = self._labeler(choices)
        is_other = lambda index: bool(other) and index == len(listed) - 1  # noqa: E731
        current = [choice.value for choice in choices if choice.value in default] if multiple else []
        titles = dict(groups)
        items = [{"label": label_of(choice), "group": titles.get(index), "description": choice.description,
                  "before": int(self.navigable and choice == self._commands[0]),
                  "mark": (self.messages["current_mark"] if choice.value in current else "") if multiple
                  else self.messages["default_mark"] if choice.value == default else ""}
                 for index, choice in enumerate(listed)]
        self.write(self._line(Stack(Text(message), NumberedList(items, indent=2))) + "\n")
        in_range = lambda part: part.isascii() and part.isdigit() and 1 <= int(part) <= len(listed)  # noqa: E731
        if multiple:
            while True:
                prompt = self.messages["numbers_prompt_keep" if current else "numbers_prompt"]
                parts = [part.strip() for part in self._read_line(prompt).split(",") if part.strip()]
                clears = bool(current) and parts == ["0"]
                if not clears and not all(in_range(part) for part in parts):
                    self.write(self._line(Notice(self.messages["numbers_in_range"](len(listed)), tone="plain")) + "\n")
                    continue
                picked = set() if clears else {listed[int(part) - 1].value for part in parts} if parts else set(current)
                if len(picked) < minimum:
                    self.write(self._line(Notice(self.messages["mark_at_least"](minimum), tone="plain")) + "\n")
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
                self.write(self._line(Notice(self.messages["number_in_range"](len(listed)), tone="plain")) + "\n")
                continue
            if is_other(index):
                label = self.messages["other_prompt"]
                prompt = self._line(InputLabel(label, placeholder=other.placeholder))
                value = self._read_valid_line(prompt, other.validate)
                self.write(self._answered(message, value) + "\n")
                return value
            self.write(self._answered(message, label_of(listed[index])) + "\n")
            return listed[index].value

    def _rich_list(self, message, choices, default, other, multiple, minimum, details=None, transient=False,
                   initial_text=None, initial_marks=(), groups=()):
        session = self
        other_choice = self._other_choice() if other else None
        actions = [choice for choice in choices if choice not in self._commands] if self.navigable and not multiple else choices
        navigation = self._commands if self.navigable and not multiple else []
        listed = actions + ([other_choice] if other_choice else []) + navigation
        labels = list(map(self._labeler(listed), listed))
        messages = self.messages

        class ListPrompt:
            detail = None
            offset = 0
            query = ""
            cursor = max(0, next((index for index, choice in enumerate(listed) if choice.value == default), 0))
            page_size = MINIMUM_VISIBLE_OPTIONS
            targets = []
            before_search = 0
            marked = set()
            error = ""
            other_text = initial_text  # texto de «Otro…» mientras se escribe

            def can_leave(self):
                return not self.query and self.detail is None and self.other_text is None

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
                if self.other_text is not None:
                    return session._render(TextPrompt(
                        message, self.other_text, session._legend("other", value=self.other_text, can_leave=False),
                        painter=session.painter, placeholder=other.placeholder, problem=self.error, indent=2))
                page = session._list_page(message, listed, self.shown(), multiple=multiple, navigation=navigation,
                                          other=other, cursor=self.cursor, query=self.query, marked=self.marked,
                                          error=self.error, labels=labels, groups=() if self.query else groups)
                self.page_size = page.size
                self.targets = page.targets
                return session._render(page.content)

            def can_click(self):
                return self.other_text is None

            def handle_click(self, line, _column):
                """Un clic enfoca la opción y hace lo que haría la tecla: Enter la elige y Espacio la marca."""
                position = self.targets[line] if line < len(self.targets) else None
                if position is None:
                    return None
                self.cursor = position
                return self.handle_key(describe_key(" " if multiple else "\r"))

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
                    return Outcome(choice.value, "" if transient or choice in session._commands else session._answered(message, labels[shown[self.cursor]]))
                elif key.name in ("backspace", "escape", "clearLine") or key.text:
                    if not self.query:
                        self.before_search = self.cursor
                    self.query = "" if key.name == "escape" else _edit(self.query, key)
                    self.cursor = 0 if self.query else (shown[self.cursor] if shown and self.cursor >= 0 else self.before_search)
                    if other_choice and self.query and len(self.shown()) == len(navigation):
                        self.cursor = -1
                return None

        prompt = ListPrompt()
        prompt.marked = set(initial_marks)
        return self._run_rich(prompt, active_overlay=lambda: prompt.overlay if prompt.detail is not None else None)
