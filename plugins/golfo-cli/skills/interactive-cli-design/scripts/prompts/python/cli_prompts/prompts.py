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

import errno
import _thread
from contextlib import contextmanager
import math
import os
import queue
import signal
import sys
import threading
import time
from types import SimpleNamespace
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .mouse import Mouse, mouse_available, wheel_key
from .pinned_header import create_pinned_header, launcher_config_file
from .action_menu import all_actions, section_actions, section_choices, validate_sections
from .flow import SEARCH_COMMAND, Navigate, capture, navigation_by_key, navigation_commands, page_size, panel, search_key
from .keyboard import Keyboard
from .keys import Key, describe_key
from .terminal_page import print_page
from .terminal_time import TimePrompt, TimeSelection, parse_time, time_input, time_label, time_pattern
from .legend import legend_pairs
from .terminal_ui import (Answer, EmptyState, Feedback, Inline, Legend, Lines, Notice, Option, Paragraph, Question,
                          Stack, Text, Wrap, prompt_ui)
from .terminal_controls import (Confirmation, ConfirmButtons, ConfirmLegend, History, IconLabel, InputGuide, InputLabel,
                                ListHeading, NumberedList, Prompt, TextPrompt, confirm_button_at, selection_page)
from .filtering import SUGGESTIONS_TITLE, filter_choices
from .matching import MINIMUM_VISIBLE_OPTIONS, Choice, choices_show_icons, display_label, option_groups, option_subgroups, shown_characters
from .header_colors import terminal_background
from .recent_choices import RecentChoices
from .style import DEFAULT_THEME, Painter, detect_color_depth, enable_windows_virtual_terminal, prompt_availability, theme_for_background
from .text import edited_text, visible_width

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
REPEATED_INTERRUPT_SECONDS = 0.5
YES_ANSWERS = {"s", "si", "sí", "y", "yes"}
BACK_PAIR = ("Esc", "volver")
NO_ANSWERS = {"n", "no"}
SECRET_SUMMARY = "••••••"
OTHER_VALUE = object()
# «Volver atrás» en el menú numerado de una lista auxiliar.
LEAVE_VALUE = ":volver"

DEFAULT_MESSAGES = {
    "interrupted": "Cancelado: no se cambió nada.",
    "terminated": "Terminado: no se cambió nada.",
    "yes": "sí",
    "no": "no",
    "none": "ninguna",
    "marked": lambda count: f"{count} {'marcada' if count == 1 else 'marcadas'}",
    "suggestions": SUGGESTIONS_TITLE,
    "recent_unsaved": lambda path, reason: f"No pude recordar la opción elegida en {path} ({reason}).",
    "search_all": "Buscar en todo",
    "back": "Volver atrás",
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
    "uses_default": lambda value: f"Enter usa {value}",
    "typed_hint": lambda expected: f"Escribí «{expected}» para confirmar",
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
    return current + key.text if key.text else edited_text(current, key.name)


def show_help(component, *, tool_name, version, description, short_name=None, effect=None, font=None, palette=None, fixed_header=False, output_stream=None):
    """Imprime la ayuda declarativa en stdout con el mismo encabezado que el comando."""
    stream = output_stream or sys.stdout
    enable_windows_virtual_terminal(stream)
    ui = prompt_ui(Painter(detect_color_depth(stream, tool_name)))
    print_page(component, name=tool_name, version=version, description=description,
               short_name=short_name, effect=effect, font=font, palette=palette, stream=stream, ui=ui, fixed_header=fixed_header)


class TextField:
    """El único campo que se escribe: texto, secreto, «Otro…» y confirmación escribiendo. `live` valida con cada tecla."""

    def __init__(self, session, message, validate, *, placeholder="", default=None, masked=False, live=False,
                 initial_value="", kind="text"):
        self.session, self.message, self.validate, self.kind = session, message, validate, kind
        self.placeholder, self.default, self.masked, self.live = placeholder, default, masked, live
        self.value = self.initial_value = initial_value
        self.error = ""

    def can_leave(self):
        return self.kind == "text" and self.value in ("", self.initial_value)

    def render(self):
        # Con algo escrito, Enter ya no usa el valor por defecto. En un secreto no se muestra.
        default = None if self.masked or self.value else self.default
        return self.session._render(TextPrompt(
            self.message, self.value, self.session._legend(self.kind, value=self.value, can_leave=self.can_leave()),
            painter=self.session.painter, masked=self.masked, problem=self.error,
            hint=self.session._field_hint(self.placeholder, default)))

    def handle_key(self, key):
        self.error = ""
        if key.name == "enter":
            candidate = self.default if self.value == "" and self.default is not None else self.value
            problem = self.validate(candidate)
            if not problem:
                return Outcome(candidate, self.session._answered(self.message, SECRET_SUMMARY if self.masked else candidate))
            self.error = problem
            if self.masked:
                self.value = ""
            return None
        self.value = "" if key.name == "escape" else _edit(self.value, key)
        if self.live and self.value:
            self.error = self.validate(self.value) or ""
        return None


def ignore_interrupt() -> None:
    """Ignora Ctrl+C. Si uno llega justo durante el cambio, Python imprimiría un aviso con su traceback."""
    previous_hook = sys.unraisablehook

    def discard_race_warning(warning):
        if not isinstance(warning.exc_value, OSError):
            previous_hook(warning)

    sys.unraisablehook = discard_race_warning
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # atiende acá mismo la que haya quedado pendiente
    finally:
        sys.unraisablehook = previous_hook


class PromptSession:
    """Sesión de prompts. `mode`: `rich` (flechas y redibujo), `plain` (sin color: menú numerado y renglones que
    no se borran) o `none` (no se puede preguntar; `blocker` dice por qué)."""

    def __init__(self, tool_name: str, no_input: bool = False, shortcuts: Sequence[Shortcut] = (),
                 theme: Optional[Dict] = None, reserved_rows: int = 0,
                 on_interrupt: Optional[Callable[[], Optional[str]]] = None, messages: Optional[Dict] = None,
                 input_stream=None, output_stream=None, environment=None, intercept_key: Optional[Callable[[str], bool]] = None, surface=None,
                 *, version=None, description=None, short_name=None, effect=None, font=None, palette=None, fixed_header=False,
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
        self._background = terminal_background(environment)
        self.painter = Painter(self._depth, theme_for_background(theme or DEFAULT_THEME, self._background))
        self.mode = "none" if not self.can_prompt else ("plain" if self.painter.plain else "rich")
        self._mouse = Mouse(mouse and self.mode == "rich" and mouse_available(environment), self._write)
        # Con presentation=False el CLI ya se presentó con su lanzador: ni encabezado fijo ni renglón de respaldo.
        self._owns_header = surface is None and not reserved_rows and intercept_key is None and presentation
        self._header = None
        title = f"{tool_name} v{version}" if version else tool_name
        self._fallback = Paragraph(f"{title} · {description}" if description else title, tone="strong")
        config_file = launcher_config_file(tool_name, environment.get("VIVID_LAUNCHER_CONFIG_DIR"), env=environment)
        self._recent = RecentChoices(config_file if self.mode == "rich" else None,
                                     read_only=environment.get("GOLFO_LAUNCHER_READ_ONLY") == "1")
        if self.mode == "rich" and self._owns_header and fixed_header:
            self._header = create_pinned_header(tool_name, version, description or tool_name, short_name=short_name,
                                                stream=self.output, env=environment, effect=effect, font=font, palette=palette, config_file=config_file,
                                                minimum_scroll_rows=MINIMUM_PROMPT_ROWS)
            surface = self._header
            intercept_key = self._header.handle_picker_key
            controls = [Shortcut((*item["keys"], describe_key(item["keys"][0]).name), item["action"])
                        for item in self._header.shortcuts]
            shortcuts = [*controls, *shortcuts]
        self._navigation = navigation_by_key(navigation_keys, shortcuts)
        self._navigation_keys = navigation_keys
        self._commands = navigation_commands(environment)
        self.navigable = False
        self.search_shortcut = None  # `(secuencia, tecla)` mientras se puede buscar en todas las acciones
        self.search_requested = False
        self._nested = False
        self.history = None
        self.pending_summary = ""
        self.shortcuts = list(shortcuts)
        self.intercept_key = intercept_key
        self._surface = surface
        self.reserved_rows = reserved_rows
        self.on_interrupt = on_interrupt
        self._has_live_step = False
        self._lock = threading.RLock()
        self._keys: "queue.Queue[Key]" = queue.Queue()
        self._active = None
        self._drawn_lines = 0
        self._input_ended = False
        self._interrupt_requested = False
        self._closed = False
        self._interrupted_at = -math.inf
        self._previous_handlers = {}
        self._keyboard = None if self.mode == "none" else Keyboard(self._dispatch, self._end_of_input, self.input_stream)
        if self._keyboard and self._header:
            self._keyboard.on_start = self._header.query_background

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
            if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
                self._install_handler(signal.SIGINT, self._on_sigint)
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

    def _on_sigint(self, _signal_number, _frame) -> None:
        """Un segundo Ctrl+C pegado al primero no corta el cierre, que todavía no llegó a ignorarlo."""
        now = time.monotonic()
        is_repeated = now - self._interrupted_at < REPEATED_INTERRUPT_SECONDS
        self._interrupted_at = now
        if not is_repeated:
            raise KeyboardInterrupt

    def _on_sigterm(self, _signal_number, _frame) -> None:
        raise PromptTerminated()

    def _end_of_input(self) -> None:
        self._input_ended = True
        _thread.interrupt_main()

    def _cancel(self, code: int) -> None:
        if threading.current_thread() is threading.main_thread():
            ignore_interrupt()  # desde el segundo Ctrl+C: ignorarlo mientras se cierra
            self._previous_handlers.pop(signal.SIGINT, None)  # `close()` no lo restaura: falta escribir el aviso y salir
        notice = self.on_interrupt() if self.on_interrupt else None
        with self._lock:
            # También el paso en curso: su spinner quedaría congelado encima del aviso.
            if (self._active is not None or self._has_live_step) and self.mode == "rich":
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
            self.painter = Painter(self._depth, theme_for_background(theme, self._background))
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
            self._has_live_step = component is not None and self.mode == "rich"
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
        """Filas libres para la pregunta. Debajo del encabezado fijo el bloque no termina en un salto y usa hasta la última."""
        rows = 24 if math.isinf(self.rows) else self.rows
        if self._surface and self._surface.pinned:
            return max(1, rows - self._surface.rows)
        return max(1, rows - (0 if self._surface else self.reserved_rows) - 1)

    def _navigation_legend(self, can_search=True):
        commands = [(key, command.label) for key, command in self._navigation.values()] if self.navigable else []
        if self.search_shortcut and can_search:
            commands.append((self.search_shortcut[1], self.messages["search_all"]))
        return Legend(commands, gap=3, margin={"top": 1}) if commands else None

    def _legend(self, kind: str, *, before=0, **state):
        can_leave = state.pop("can_leave", True)
        back = [BACK_PAIR] if can_leave and self._nested else []
        shortcuts = back + [shortcut.legend for shortcut in self.shortcuts if shortcut.legend]
        if kind == "confirm":
            controls = ConfirmLegend(state["default_yes"], yes=self.messages["yes"], no=self.messages["no"],
                                     extra=shortcuts, gap=3)
        else:
            pairs = [pair for pair in legend_pairs(kind, shortcuts=(), **state) if not back or pair[0] != BACK_PAIR[0]]
            controls = Legend([*pairs, *shortcuts], gap=3)
        return Stack(controls, self._navigation_legend(can_leave), margin={"top": before})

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
        if self.intercept_key and self.intercept_key({"character": key.text, "unknown": key.sequence}.get(key.name, key.name)):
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
                command = self._navigation[key.sequence][1].value if self.navigable and key.sequence in self._navigation else None
                if self.search_shortcut and key.sequence == self.search_shortcut[0] and prompt.can_leave():
                    command = SEARCH_COMMAND
                if command and active_overlay() is None:
                    self._active = None
                    self._mouse.track(False)
                    self._erase()
                    raise Navigate(command)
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

    def _read_line(self, prompt: str, masked: bool = False, hint: str = "") -> str:
        """Renglón editable sin redibujo (modo plano), con eco de lo tipeado salvo en un secreto. La pista y los
        comandos van en un renglón propio antes de la pregunta."""
        with self._lock:
            self._clear_pending_keys()
            self._active = prompt  # cualquier valor no nulo: las teclas van a la cola
            commands = [command.value for command in self._commands] if self.navigable else []
            if hint or commands:
                self._write(self._line(InputGuide(hint, *commands)) + "\n")
            self._write(prompt)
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
                    edited = _edit(value, key)
                    if not masked:
                        self._write(key.text or "\b \b" * (len(value) - len(edited)))
                    value = edited
        finally:
            self._active = None

    def _read_valid_line(self, prompt: str, validate: Validator, masked: bool = False,
                         default: Optional[str] = None, hint: str = "") -> str:
        while True:
            typed = self._read_line(prompt, masked, hint)
            value = default if typed == "" and default is not None else typed
            problem = validate(value)
            if not problem:
                return value
            self.write(self._line(Feedback(problem, self.painter)) + "\n")
            hint = ""  # el aviso la reemplaza

    # ── Tiempo ───────────────────────────────────────────────────────────────────────────────────────────────
    def time(self, message: str, *, initial: Dict[str, int], flag=None, **props) -> Dict[str, int]:
        """Las claves de initial determinan los campos visibles y la forma del resultado."""
        self._ensure_can_prompt(message, flag)
        selection = TimeSelection(initial)
        if self.mode == "plain":
            default = time_input(initial)
            hint = self._field_hint(time_pattern(initial), default)
            while True:
                typed = self._read_line(self._line(InputLabel(message)), hint=hint)
                try:
                    value = parse_time(typed or default, initial)
                except ValueError as error:
                    self.print(Feedback(str(error), self.painter))
                    hint = ""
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
                                                  navigation=session._navigation_legend(self.can_leave()), **props))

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
        self._ask_text(message, self.messages["typed_hint"](expected), None,
                       lambda value: None if value == expected else mismatch, flag, masked=False)
        return True

    def _field_hint(self, placeholder: str, default: Optional[str]) -> str:
        """Pista y valor por defecto en un solo texto."""
        return " · ".join(part for part in (placeholder, "" if default is None else self.messages["uses_default"](default)) if part)

    def _ask_text(self, message, placeholder, default, validate, flag, masked, local=False, initial_value="") -> str:
        self._ensure_can_prompt(message, flag)
        summary_of = lambda value: SECRET_SUMMARY if masked else value  # noqa: E731
        shown_default = None if masked else default
        if self.mode == "plain":
            value = self._read_valid_line(self._line(InputLabel(message)), validate, masked, default,
                                          self._field_hint(placeholder, shown_default))
            self.write(self._answered(message, summary_of(value)) + "\n")
            return value
        return self._run_rich(TextField(self, message, validate, placeholder=placeholder, default=default, masked=masked,
                                        live=local, initial_value=initial_value))

    # ── Select y multiselect ──────────────────────────────────────────────────────────────────────────────────
    def select(self, message: str, choices: Sequence[Choice], default: Optional[str] = None,
               other: Optional[Other] = None, flag: Optional[str] = None, *, details=None, transient=False, initial_text=None,
               groups: Sequence[Tuple[int, str]] = (), subgroups: Sequence[Tuple[int, str]] = ()) -> str:
        """Una opción, con filtro y ventana. Con `other`, la última opción «✎ Otro…» abre texto libre. `groups` son títulos no
        elegibles, `(posición de la primera opción, texto)`: siguen a la vista al desplazarse y al filtrar, y se omiten con
        menos de seis opciones. `subgroups` son títulos de segundo nivel dentro de cada grupo, con las mismas reglas."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        groups = option_groups(groups, len(choices))
        subgroups = option_subgroups(subgroups, len(choices))
        listed = list(choices) + (self._commands if self.navigable else [])
        with self._menu_room(message, listed, False, other, groups, subgroups) as has_room:
            if has_room:
                value = self._rich_list(message, listed, default, other, False, 0, details, transient, initial_text, groups=groups,
                                        subgroups=subgroups)
                if self.navigable and value in (":atras", ":menu"):
                    raise Navigate(value)
                if not transient and any(choice.value == value for choice in choices):
                    self._remember(message, [value])
                return value
        # Con flechas, de una lista auxiliar se sale con Esc. El menú numerado no lo tiene y lleva una opción para volver.
        if self._nested:
            listed = [*choices, Choice(LEAVE_VALUE, self.messages["back"]),
                      *(choice for choice in listed[len(choices):] if choice.value != ":atras")]
        while True:
            value = self._plain_list(message, listed, default, other, multiple=False, minimum=0, groups=groups, subgroups=subgroups)
            if value == LEAVE_VALUE:
                return None
            if self.navigable and value in (":atras", ":menu"):
                raise Navigate(value)
            if not details or value not in details:
                return value
            self.write(self._line(Text(details[value])) + "\n")

    def multiselect(self, message: str, choices: Sequence[Choice], minimum: int = 0,
                    flag: Optional[str] = None, *, default: Sequence[str] = ()) -> List[str]:
        """Varias opciones, con filtro: Espacio marca (no entra al filtro) y las marcas sobreviven al filtro."""
        self._ensure_can_prompt(message, flag)
        self._validate_choices(message, choices)
        with self._menu_room(message, choices, True) as has_room:
            if has_room:
                values = self._rich_list(message, list(choices), None, None, multiple=True, minimum=minimum, initial_marks=default)
                if values is not None:
                    self._remember(message, values)
                return values
        return self._plain_list(message, list(choices), default, None, multiple=True, minimum=minimum)

    def _remember(self, message, values):
        """Recordar es una comodidad: si el archivo no se puede escribir, avisa una vez y sigue."""
        try:
            self._recent.remember(message, values)
        except OSError as error:
            self._recent.read_only = True
            self.print(Notice(self.messages["recent_unsaved"](self._recent.config_file, errno.errorcode.get(error.errno, error.strerror))))

    # ── Menú de acciones ──────────────────────────────────────────────────────────────────────────────────────
    def menu(self, message: str, sections, flag: Optional[str] = None) -> str:
        """El menú de un CLI con muchas acciones: `MenuSection` con sus `MenuAction`. Devuelve el valor de la acción elegida.
        La tecla de búsqueda (Ctrl+R) abre una lista con las acciones de todas las secciones. Si el menú es la primera
        pregunta de una captura, también vale en las siguientes, mientras no se haya escrito nada."""
        self._ensure_can_prompt(message, flag)
        validate_sections(sections)
        if self.mode == "rich":
            self.search_shortcut = search_key(self._navigation_keys, self.shortcuts, self._navigation)
        is_searching, self.search_requested = self.search_requested, False
        try:
            while True:
                try:
                    chosen = self._search_actions(message, sections) if is_searching else self._browse_actions(message, sections)
                except Navigate as navigation:
                    if navigation.args[0] != SEARCH_COMMAND:
                        raise
                    is_searching = True
                    continue
                if chosen is not None:
                    self._report_answer(self._answered(message, chosen.shown_label))
                    return chosen.value
                is_searching = False
        finally:
            if self.history is None:
                self.search_shortcut = None

    def _search_actions(self, message, sections):
        """Todas las acciones en una lista. `None` si se vuelve a las secciones."""
        listed = all_actions(sections)
        # Buscar otra vez dentro de la búsqueda no lleva a ningún lado.
        shortcut, self.search_shortcut = self.search_shortcut, None
        try:
            value = self.nested(lambda: self.select(self.messages["search_all"], listed.choices, groups=listed.groups, subgroups=listed.subgroups))
        finally:
            self.search_shortcut = shortcut
        return next((choice for choice in listed.choices if choice.value == value), None)

    def _browse_actions(self, message, sections):
        """Sección, acción y, si tiene, su submenú. `None` si se vuelve a las secciones."""
        section = sections[int(self.select(message, section_choices(sections), transient=True))]
        listed = section_actions(section)
        value = self.nested(lambda: self.select(section.title, listed.choices, groups=listed.groups))
        action = next((action for action in section.actions if action.value == value), None)
        if action is None:
            return None
        if action.searches:
            value = self.nested(lambda: self.select(action.label, list(action.searches)))
        return next((choice for choice in all_actions([section]).choices if choice.value == value), None)

    def _report_answer(self, summary):
        """Deja el resumen de una respuesta que llevó varias listas."""
        if self.mode == "plain":
            return  # cada lista numerada ya dejó la suya
        if self.history is not None:
            self.pending_summary = summary
        elif self._surface is not None:
            self._surface.print(summary + "\n")
        else:
            self._write(summary + "\n")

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
                   marked=(), error="", labels=None, groups=(), subgroups=(), characters=None, matches=None, rows=None):
        """La página activa y la decisión de mostrar el menú usan los mismos componentes. Si no entra ni una opción, pasa al
        modo compacto: sin leyenda ni títulos, y con los comandos de navegación al final de la lista."""
        characters = characters or {}
        matches = len(shown) - len(navigation) if matches is None else matches
        painter = self.painter
        if labels is None:
            labels = list(map(self._labeler(listed), listed))
        width = max(map(visible_width, labels))
        items = [Option(labels[index], position == cursor, painter,
                        matched=shown_characters(labels[index], listed[index], characters.get(index, ())),
                        checked=listed[index].value in marked if multiple else None,
                        description=listed[index].description, label_width=width if listed[index].description else 0)
                 for position, index in enumerate(shown)]
        boundary = len(items) - len(navigation)
        empty = None
        if not matches and (other or not boundary):
            hint = self.messages["no_matches_with_other"](query) if other else self.messages["no_matches"]
            empty = EmptyState(hint, margin={"left": 2})
        shared = dict(
            heading=ListHeading(message, painter=painter, query=query,
                                marked=self.messages["marked"](len(marked)) if multiple else None),
            cursor=cursor, empty=empty, minimum=1, indent=2,
            error=Feedback(error, painter, margin={"left": 2}) if error else None)
        ui, columns, rows = prompt_ui(painter), self.columns - 1, rows or self._available()
        page = selection_page(
            ui, columns, rows, items=items[:boundary], commands=items[boundary:], groups=groups, subgroups=subgroups, **shared,
            legend=self._legend("multiselect" if multiple else "select", before=1, query=query, can_leave=not query))
        if page.fits:
            return page, False
        return selection_page(ui, columns, rows, items=items, legend=None, **shared), True

    @contextmanager
    def _menu_room(self, message, choices, multiple: bool, other=None, groups=(), subgroups=()):
        """Entrega si el menú con flechas entra. Antes de rendirse al numerado le pide lugar al encabezado fijo, que lo
        recupera al salir."""
        if self.mode != "rich":
            yield False
            return
        navigation = self._commands if self.navigable and not multiple else []
        listed = list(choices)
        if other:
            listed.insert(len(listed) - len(navigation), self._other_choice())
        wanted = min(MINIMUM_VISIBLE_OPTIONS, len(listed) - len(navigation))

        def measure(rows=None):
            return self._list_page(message, listed, range(len(listed)), multiple=multiple, navigation=navigation,
                                   other=other, groups=groups, subgroups=subgroups, rows=rows)

        def is_enough(rows=None):
            page, is_compact = measure(rows)
            return not is_compact and page.size >= wanted

        reserve = getattr(self._surface, "reserve_free_rows", None) if self._surface and self._surface.pinned else None
        yields_header = reserve is not None and not is_enough()
        try:
            if yields_header:
                reserve(next((rows for rows in range(self._available() + 1, self.rows + 1) if is_enough(rows)), self.rows + 1))
            has_room = measure()[0].fits
            if yields_header and not has_room:
                reserve(0)
            yield has_room
        finally:
            if yields_header:
                reserve(0)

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

    def _plain_list(self, message, choices, default, other, multiple, minimum, groups=(), subgroups=()):
        listed = choices + ([self._other_choice()] if other else [])
        label_of = self._labeler(choices)
        is_other = lambda index: bool(other) and index == len(listed) - 1  # noqa: E731
        current = [choice.value for choice in choices if choice.value in default] if multiple else []
        titles, subtitles = dict(groups), dict(subgroups)
        items = [{"label": label_of(choice), "group": titles.get(index), "subgroup": subtitles.get(index), "description": choice.description,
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
                prompt = self._line(InputLabel(self.messages["other_prompt"]))
                value = self._read_valid_line(prompt, other.validate, hint=other.placeholder)
                self.write(self._answered(message, value) + "\n")
                return value
            self.write(self._answered(message, label_of(listed[index])) + "\n")
            return listed[index].value

    def _rich_list(self, message, choices, default, other, multiple, minimum, details=None, transient=False,
                   initial_text=None, initial_marks=(), groups=(), subgroups=()):
        session = self
        other_choice = self._other_choice() if other else None
        actions = [choice for choice in choices if choice not in self._commands] if self.navigable and not multiple else choices
        navigation = self._commands if self.navigable and not multiple else []
        listed = actions + ([other_choice] if other_choice else []) + navigation
        labels = list(map(self._labeler(listed), listed))
        messages = self.messages
        boundary = len(listed) - len(navigation)
        recent = self._recent.of(message, [choice.value for choice in actions])

        def other_field(value):
            return TextField(session, message, other.validate, placeholder=other.placeholder, initial_value=value, kind="other")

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
            other_field = None if initial_text is None else other_field(initial_text)  # «Otro…» mientras se escribe

            def can_leave(self):
                return not self.query and self.detail is None and self.other_field is None

            filtered_by = None

            def filtered(self):
                """Lo que coincide con lo escrito. Se calcula una vez por consulta."""
                if self.filtered_by != self.query:
                    self.filtered_by = self.query
                    self.found = filter_choices(listed[:boundary], self.query, groups, recent, messages["suggestions"], subgroups)
                return self.found

            def shown(self) -> List[int]:
                return self.filtered().indexes + list(range(boundary, len(listed)))

            def overlay(self, background):
                lines, self.offset = panel(background, self.detail.shown_label, details[self.detail.value], self.offset,
                                           session.columns, session._available(), session.painter)
                return lines

            def render(self):
                if self.other_field is not None:
                    return self.other_field.render()
                found = self.filtered()
                page, _ = session._list_page(message, listed, self.shown(), multiple=multiple, navigation=navigation,
                                             other=other, cursor=self.cursor, query=self.query, marked=self.marked,
                                             error=self.error, labels=labels, groups=found.groups, subgroups=found.subgroups,
                                             characters=found.characters, matches=found.matches)
                self.page_size = page.size
                self.targets = page.targets
                return session._render(page.content)

            def can_click(self):
                return self.other_field is None

            def handle_click(self, line, _column):
                """Un clic enfoca la opción y hace lo que haría la tecla: Enter la elige y Espacio la marca."""
                position = self.targets[line] if line < len(self.targets) else None
                if position is None:
                    return None
                self.cursor = position
                return self.handle_key(describe_key(" " if multiple else "\r"))

            def handle_key(self, key):
                if self.detail is not None:
                    if key.name in ("enter", "escape"):
                        self.detail = None
                    size = page_size(session._available())
                    self.offset += {"up": -1, "down": 1, "pageUp": -size, "pageDown": size}.get(key.name, 0)
                    return None
                if self.other_field is not None:
                    if key.name == "escape" and not self.other_field.value:
                        self.other_field = None
                        return None
                    return self.other_field.handle_key(key)
                shown = self.shown()
                self.error = ""
                if key.name == "up" and shown:
                    self.cursor = (max(self.cursor, 0) - 1) % len(shown)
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
                            self.other_field = other_field(self.query)
                        return None
                    choice = listed[shown[self.cursor]]
                    if choice is other_choice:
                        self.other_field = other_field("")
                        return None
                    if details and choice.value in details:
                        self.detail = choice
                        self.offset = 0
                        return None
                    return Outcome(choice.value, "" if transient or choice in session._commands else session._answered(message, labels[shown[self.cursor]]))
                elif key.name in ("backspace", "deleteWord", "clearLine", "escape") or key.text:
                    if not self.query:
                        self.before_search = self.cursor
                    self.query = "" if key.name == "escape" else _edit(self.query, key)
                    self.cursor = 0 if self.query else (shown[self.cursor] if shown and self.cursor >= 0 else self.before_search)
                    if other_choice and self.query and not self.filtered().matches:
                        self.cursor = -1
                return None

        prompt = ListPrompt()
        prompt.marked = set(initial_marks)
        return self._run_rich(prompt, active_overlay=lambda: prompt.overlay if prompt.detail is not None else None)
