"""Una pregunta de cada tipo hecha con el kit. `KIT_FAULT` cambia una sola pieza del kit y rompe una sola regla del auditor."""
import os
import re
import signal
import sys
import threading
import time

from cli_prompts import Choice, Other, PromptSession, Shortcut, pinned_header, prompts
from cli_prompts.style import DEFAULT_THEME
from cli_prompts.terminal_controls import Prompt
from cli_prompts.terminal_ui import Feedback, Field, Inline, Paragraph, Question, Stack, Text, Wrap

FAULT, KIND = os.environ.get("KIT_FAULT", ""), sys.argv[1]
EXIT_USAGE = 2
CODE = re.compile(r"\d{4}")
BANNER = "PRODUCCIÓN · clientes reales"
WIDE_BANNER, WIDE_COLUMNS = 90, 200
FEW_ROWS, FRAME_SECONDS = 5, 0.1
LONG_QUESTION = "¿Zona? " + "Se usa para calcular el costo de cada envío y se puede cambiar después. " * 2


def both_notes(message, value, footer, *, painter=None, problem="", hint="", **_props):
    below = {"left": 2}
    return Prompt(Wrap(Inline(Question(message + ":", painter), Field(value, painter, pointer=False), gap=1)),
                  Stack(Feedback(problem, painter, margin=below) if problem else None, Paragraph(hint, tone="muted", margin=below) if hint else None),
                  Stack(footer, margin={"top": 1}))


def break_kit():
    session, messages = PromptSession, prompts.DEFAULT_MESSAGES
    if FAULT == "pista-fija":
        prompts.TextField.render = lambda self: self.session._render(prompts.TextPrompt(
            self.message, self.value, self.session._legend(self.kind, value=self.value, can_leave=self.can_leave()), painter=self.session.painter,
            problem=self.error, hint=self.session._field_hint(self.placeholder, self.default)))
    elif FAULT == "error-y-pista":
        prompts.TextPrompt = both_notes
    elif FAULT == "sin-pista":
        read = session._read_line
        session._read_line = lambda self, prompt, masked=False, hint="": read(self, prompt, masked)
    elif FAULT == "largo":
        prompts.SECRET_SUMMARY = "•" * 12
    elif FAULT == "frase":
        messages["typed_mismatch"] = lambda _expected: "No coincide."
    elif FAULT == "otra-frase":
        messages["typed_mismatch"] = lambda _expected: "No coincide. Escribí «otro-servicio»."
    elif FAULT == "ene":
        prompts.NO_ANSWERS = ()
    elif FAULT == "pierde-escrito":
        create = prompts.TextField.__init__
        prompts.TextField.__init__ = lambda self, *arguments, **options: create(self, *arguments, **{**options, "initial_value": ""})
    elif FAULT == "rueda":
        prompts.wheel_key = lambda _sequence: None
    elif FAULT == "mouse-siempre":
        prompts.mouse_available = lambda _environment: True
    elif FAULT == "mouse-en-campo":
        prompts.TextField.can_click = lambda _self: True
    elif FAULT == "no-guarda":
        pinned_header.save_preferences = lambda *_arguments, **_options: None
    elif FAULT == "claro":
        prompts.theme_for_background = lambda theme, _background: theme
    elif FAULT == "ancho-de-stdout":
        measured = session.columns
        session.columns = property(lambda self: measured.fget(self) if sys.stdout.isatty() else WIDE_COLUMNS)
    elif FAULT == "sigint" and signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
        dispatch = session._dispatch
        session._dispatch = lambda self, key: None if key.name == "interrupt" else dispatch(self, key)


def animate():
    while True:
        os.write(2, b"\x1b[s.\x1b[u")
        time.sleep(FRAME_SECONDS)


def ask(session):
    if KIND == "defecto":
        session.text("Proyecto", placeholder="mi-proyecto", default="demo")
    elif KIND == "codigo":
        session.text("Código", placeholder="cuatro dígitos", validate=lambda value: None if CODE.fullmatch(value) or FAULT == "paridad" else "Usá solo números.")
    elif KIND == "secreto":
        session.secret("Token")
    elif KIND == "frase":
        session.typed_confirmation("Nombre del servicio", "billing")
    elif KIND == "borrar":
        # Sin `destructive`, el primer clic sobre Sí borra.
        session.confirm("¿Borrar las zonas?", True if FAULT == "foco" else False, destructive=FAULT != "clic-borra")
    elif KIND == "otro":
        session.select("Etiqueta", [Choice("latest"), Choice("stable")], other=Other(lambda value: None, "por ejemplo, 2.3"))
    elif KIND == "produccion":
        if FAULT != "sin-cartel":
            session.print(Text(f"{BANNER:<{WIDE_BANNER if FAULT == 'cartel-ancho' else 40}}", tone=session.painter.danger, margin={"bottom": 1}))
        session.secret("Confirmación", validate=lambda value: None if value == "PROD!" else "La confirmación no coincide.")
    elif KIND == "entorno":
        session.select("Entorno", [Choice("staging", icon="🧪"), Choice("production", icon="🚀" if FAULT == "emoji" else "🚨")])
    else:
        session.select(LONG_QUESTION.strip() if KIND == "larga" else "¿Zona?", [Choice("norte"), Choice("sur"), Choice("este"), Choice("oeste")])


if "--code" in sys.argv:
    if not CODE.fullmatch(sys.argv[sys.argv.index("--code") + 1]):
        print("--code: usá cuatro dígitos.", file=sys.stderr)
        sys.exit(EXIT_USAGE)
    sys.exit(0)
break_kit()
# La leyenda promete otra cosa con una combinación que la terminal se queda.
shortcuts = [Shortcut(("f9",), lambda _session: None, ("Ctrl+Z", "ocultar"))] if FAULT == "atajo" else []
with PromptSession("faulty-kit", fixed_header=True, version="1.0.0", description="Pregunta una cosa", shortcuts=shortcuts, theme=DEFAULT_THEME, mouse=True) as current:
    if FAULT == "dos-encabezados":
        current.print(Text("faulty-kit 1.0.0 · Pregunta otra vez"))
    if FAULT == "sin-version" and current.columns <= 40:
        os.write(2, b"\x1b[H\x1b[2J\x1b[3J")
    if FAULT == "anima" and current.rows <= FEW_ROWS:
        threading.Thread(target=animate, daemon=True).start()
    if FAULT == "redibuja" and current.mode == "plain":
        os.write(2, b"\x1b[1A\r\n")
    ask(current)
