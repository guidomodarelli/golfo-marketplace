#!/usr/bin/env python3
"""Vidriera de todo lo que dibujan juntos el lanzador y el kit de terminal: un alta de usuario con cada tipo de
pregunta (opciones fijas con emoji, texto libre con validación, lista con filtro, checklist y confirmación), pasos con
spinner y el resultado (un recuadro con los datos creados y una tabla con íconos y estados de color). Versión de Python
de `showcase.mjs`, con el mismo recorrido y la misma salida.

Uso: python3 showcase.py [--fast]
  --fast   pasos de 150 ms
Sin terminal interactiva (un pipe, NO_COLOR, un agente), no pregunta: usa respuestas de ejemplo y muestra el resultado
sin escapes, como lo vería un log.
"""

import os
import re
import signal
import sys
import time
import traceback
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "launcher"))

from effects import create_theme  # noqa: E402
from keyboard import ENTER_KEYS, create_keyboard, is_printable_key  # noqa: E402
import kit  # noqa: E402
from live_session import ARROW_DOWN, ARROW_UP, LiveSession, print_page  # noqa: E402
from terminal_controls import Checklist, FilterSelect, Flag, Help, IconLabel, InlineQuestion, PromptFooter  # noqa: E402
from terminal_reports import Definitions, LaunchBanner, Status, Summary, Table, report_ui  # noqa: E402
from terminal_ui import Answer, Detail, EmptyState, Feedback, Notice, ResultTitle, Stack, Step, TerminalUI, Text  # noqa: E402
from pinned_header import create_pinned_header, launcher_config_file  # noqa: E402

# ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────────
TOOL_NAME = "equipo"
TOOL_VERSION = "1.0.0"
TOOL_DESCRIPTION = "Da de alta personas en el equipo y les asigna permisos."
LAUNCHER_EFFECT = "brillo"
LAUNCHER_THEME = create_theme()  # reemplazar por los colores del proyecto
PLAIN = TerminalUI()
ROLES = [
    {"value": "admin", "emoji": "👑", "word": "admin", "detail": "todo, también facturación"},
    {"value": "editor", "emoji": "✏️", "word": "editor", "detail": "crea y edita contenido"},
    {"value": "reader", "emoji": "👀", "word": "lector", "detail": "solo mira"},
]
COUNTRIES = [
    {"value": value, "emoji": emoji, "word": word}
    for value, emoji, word in [
        ("ar", "🇦🇷", "Argentina"), ("bo", "🇧🇴", "Bolivia"), ("br", "🇧🇷", "Brasil"), ("cl", "🇨🇱", "Chile"),
        ("co", "🇨🇴", "Colombia"), ("cr", "🇨🇷", "Costa Rica"), ("ec", "🇪🇨", "Ecuador"), ("es", "🇪🇸", "España"),
        ("us", "🇺🇸", "Estados Unidos"), ("mx", "🇲🇽", "México"), ("pa", "🇵🇦", "Panamá"), ("py", "🇵🇾", "Paraguay"),
        ("pe", "🇵🇪", "Perú"), ("pt", "🇵🇹", "Portugal"), ("uy", "🇺🇾", "Uruguay"), ("ve", "🇻🇪", "Venezuela"),
    ]
]
NOTIFICATIONS = [
    {"value": "email", "emoji": "📧", "word": "Mail", "detail": "resumen diario", "checked": True},
    {"value": "slack", "emoji": "💬", "word": "Slack", "detail": "menciones y alertas", "checked": True},
    {"value": "sms", "emoji": "📱", "word": "SMS", "detail": "solo incidentes"},
    {"value": "push", "emoji": "🔔", "word": "Push", "detail": "en la app móvil"},
    {"value": "weekly", "emoji": "📊", "word": "Reporte semanal", "detail": "los lunes"},
]
EXISTING_MEMBERS = [
    {"name": "Ana Pereyra", "role": "admin", "country": "ar", "status": "done", "last_seen": "hace 5 min"},
    {"name": "Bruno Costa", "role": "editor", "country": "br", "status": "warning", "last_seen": "hace 12 días"},
    {"name": "Carla Méndez", "role": "reader", "country": "mx", "status": "skipped", "last_seen": "nunca"},
]
STATUS_WORDS = {"done": "activo", "warning": "inactivo", "skipped": "invitado", "changed": "nuevo", "error": "bloqueado"}
FILTER_VISIBLE_ROWS = 6
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
BACKSPACE_KEYS = ("\x7f", "\b")
SPACE = " "
SAMPLE_ANSWERS = {
    "name": "Lucía Fernández", "email": "lucia@ejemplo.com", "role": "editor", "country": "uy", "notifications": ["email", "slack"],
}
STEP_MS = 900
FAST_STEP_MS = 150
USAGE = Help("python3 showcase.py [--fast]", [
    (Flag("fast"), "pasos de 150 ms"), (Flag("help", short="h"), "muestra esta ayuda"),
], indent=2)
FNV_OFFSET_BASIS = 0x811C9DC5
FNV_PRIME = 0x01000193
BASE36_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
EXIT_SUCCESS = 0
EXIT_CANCELLED = 1
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130
EXIT_TERMINATED = 143


def fold_text(text):
    """Sin tildes ni mayúsculas, para que «mex» encuentre «México»."""
    return "".join(character for character in unicodedata.normalize("NFD", text) if not unicodedata.category(character).startswith("M")).lower()


def user_id_for(email):
    """ID estable a partir del mail (FNV-1a de 32 bits en base 36): la misma corrida da la misma salida en Node y Python."""
    hash_value = FNV_OFFSET_BASIS
    for byte in email.encode("utf-8"):
        hash_value = ((hash_value ^ byte) * FNV_PRIME) & 0xFFFFFFFF
    digits = ""
    while True:
        hash_value, remainder = divmod(hash_value, 36)
        digits = BASE36_DIGITS[remainder] + digits
        if hash_value == 0:
            return f"usr_{digits}"


def find_by(items, value):
    return next(item for item in items if item["value"] == value)


class Showcase:
    def __init__(self, fast):
        self.step_ms = FAST_STEP_MS if fast else STEP_MS
        self.stream = sys.stdout
        self.output = kit.create_output(self.stream)
        self.ui = report_ui(kit, self.output, key_color=LAUNCHER_THEME["highlight"])
        self.interactive = (self.stream.isatty() and sys.stdin.isatty() and self.output.depth > 1 and not self.output.is_agent)
        self.header = None
        self.keyboard = None
        self.restored = False
        if self.interactive:
            self.header = create_pinned_header(
                TOOL_NAME, TOOL_VERSION, TOOL_DESCRIPTION, project_effect=LAUNCHER_EFFECT,
                config_file=launcher_config_file(TOOL_NAME, os.environ.get("VIVID_LAUNCHER_CONFIG_DIR")),
                theme=LAUNCHER_THEME, stream=self.stream,
            )
            self.keyboard = create_keyboard(on_interrupt=self.interrupt)
            self.keyboard.intercept_key = self.header.handle_picker_key
            for shortcut in self.header.shortcuts:
                self.keyboard.add_shortcuts(shortcut["keys"], shortcut["action"])

            self.session = LiveSession(self.header, self.keyboard, self.ui, lambda: self.output.width)

    def label(self, item):
        icon = item["emoji"] if self.output.depth > 1 and not self.output.is_agent else None
        return self.ui.text(IconLabel(icon, item["word"]))

    def write(self, text):
        # Con el encabezado fijo, toda la salida pasa por él: el hilo de la animación no se mezcla con la del script.
        if self.header:
            self.header.write(text)
        else:
            self.output.write(text)

    def restore_terminal(self):
        if self.restored:
            return
        self.restored = True
        if self.keyboard:
            self.keyboard.stop()
        if self.header:
            self.header.unpin()
        if self.interactive:
            self.write("\x1b[0m\x1b[?25h")

    def interrupt(self):
        """Ctrl+C llega como tecla (modo crudo): deja la terminal como estaba y sale con 130, desde cualquier hilo."""
        self.restore_terminal()
        self.write(self.ui.text(Notice("Interrumpido: no se creó nada.", margin={"top": 1})) + "\n")
        self.stream.flush()
        os._exit(EXIT_INTERRUPTED)

    # ── Preguntas ────────────────────────────────────────────────────────────────────────────────────────────
    def text_input(self, question, placeholder, validate):
        """Texto libre: se escribe en el lugar; el error aparece debajo al confirmar y se va al volver a escribir."""
        state = {"value": "", "error": ""}

        def render():
            footer = PromptFooter([("Enter", "confirmar")], problem=state["error"], margin={"top": 1})
            return InlineQuestion(question, state["value"], footer, placeholder=placeholder)

        def on_key(key, finish):
            if key in ENTER_KEYS:
                trimmed = state["value"].strip()
                state["error"] = validate(trimmed) or ""
                if not state["error"]:
                    finish(trimmed, Answer(question, trimmed))
                return
            if key in BACKSPACE_KEYS:
                state["value"] = "".join(kit.graphemes(state["value"])[:-1])
            elif is_printable_key(key):
                state["value"] += key
            else:
                return
            state["error"] = ""

        return self.session.ask(render, on_key)

    def filter_select(self, question, choices):
        """Lista larga con filtro: lo que se escribe filtra (sin importar tildes) y las flechas mueven dentro del
        resultado."""
        state = {"query": "", "cursor": 0}

        def matches():
            folded_query = fold_text(state["query"])
            return [choice for choice in choices if folded_query in fold_text(choice["word"])]

        def render():
            items = [{"label": self.label(choice)} for choice in matches()]
            footer = PromptFooter([("↑/↓", "mover"), ("Enter", "elegir"), ("Retroceso", "borrar")],
                                  gap=3, margin={"top": 1})
            empty = EmptyState(f"Sin resultados para «{state['query']}»: borrá letras para ver más.", margin={"left": 2})
            return FilterSelect(question, items, state["cursor"], footer, query=state["query"], total=len(choices),
                                limit=FILTER_VISIBLE_ROWS, placeholder="escribí para filtrar", empty=empty)

        def on_key(key, finish):
            found = matches()
            if key == ARROW_UP and found:
                state["cursor"] = (state["cursor"] - 1 + len(found)) % len(found)
            elif key == ARROW_DOWN and found:
                state["cursor"] = (state["cursor"] + 1) % len(found)
            elif key in ENTER_KEYS and found:
                finish(found[state["cursor"]]["value"], Answer(question, self.label(found[state["cursor"]])))
            elif key in BACKSPACE_KEYS:
                state["query"] = "".join(kit.graphemes(state["query"])[:-1])
                state["cursor"] = 0
            elif is_printable_key(key):
                state["query"] += key
                state["cursor"] = 0

        return self.session.ask(render, on_key)

    def checklist(self, question, choices):
        """Checklist: Espacio marca, «a» marca o desmarca todo, Enter confirma con al menos uno."""
        checked = {choice["value"] for choice in choices if choice.get("checked")}
        state = {"cursor": 0, "error": ""}

        def render():
            items = [{"label": self.label(choice), "description": choice["detail"], "checked": choice["value"] in checked}
                     for choice in choices]
            hints = [("↑/↓", "mover"), ("Espacio", "marcar"), ("a", "todos"), ("Enter", "confirmar")]
            footer = PromptFooter(hints, problem=state["error"], gap=3, margin={"top": 1})
            return Checklist(question, items, state["cursor"], footer)

        def on_key(key, finish):
            state["error"] = ""
            if key == ARROW_UP:
                state["cursor"] = (state["cursor"] - 1 + len(choices)) % len(choices)
            elif key == ARROW_DOWN:
                state["cursor"] = (state["cursor"] + 1) % len(choices)
            elif key == SPACE:
                value = choices[state["cursor"]]["value"]
                if value in checked:
                    checked.discard(value)
                else:
                    checked.add(value)
            elif key.lower() == "a":
                if len(checked) == len(choices):
                    checked.clear()
                else:
                    checked.update(choice["value"] for choice in choices)
            elif key in ENTER_KEYS:
                if not checked:
                    state["error"] = "Elegí al menos un canal: sin ninguno no se entera de nada."
                else:
                    picked = [choice for choice in choices if choice["value"] in checked]
                    finish([choice["value"] for choice in picked], Answer(question, ", ".join(self.label(choice) for choice in picked)))

        return self.session.ask(render, on_key)

    def run_step(self, index, total, title):
        if not self.header:
            time.sleep(self.step_ms / 1000)
            self.output.write(self.ui.text(Step(index, total, title, plain=True)) + "\n")
            return
        self.session.step(index, total, title, self.step_ms, interval_ms=self.output.theme["spinner_interval_ms"],
                          frames=self.output.theme["spinner_frames"])

    # ── Resultado ────────────────────────────────────────────────────────────────────────────────────────────
    def member_row(self, member):
        status = member["status"]
        return {
            "name": member["name"],
            "role": self.label(find_by(ROLES, member["role"])),
            "country": self.label(find_by(COUNTRIES, member["country"])),
            "status": Status(status, STATUS_WORDS[status]),
            "status_color": status,
            "last_seen": member["last_seen"],
        }

    def render_result(self, user):
        user_id = user_id_for(user["email"])
        notifications = ", ".join(self.label(find_by(NOTIFICATIONS, value)) for value in user["notifications"])
        fields = Definitions([
            ("ID", user_id), ("Mail", user["email"]), ("Rol", self.label(find_by(ROLES, user["role"]))),
            ("País", self.label(find_by(COUNTRIES, user["country"]))), ("Avisos", notifications),
            ("Invitación", f"https://equipo.ejemplo.com/invitaciones/{user_id}"),
        ])
        title = Detail(ResultTitle("Usuario creado"), Text(user["name"]))
        box = Summary(title, fields)
        members = [self.member_row(member) for member in [*EXISTING_MEMBERS, {**user, "status": "changed", "last_seen": "recién"}]]
        table = Table([
            {"title": "Persona", "read": lambda row: row["name"]},
            {"title": "Rol", "read": lambda row: row["role"]},
            {"title": "País", "read": lambda row: row["country"]},
            {"title": "Estado", "read": lambda row: row["status"], "color_of": lambda row: row["status_color"]},
            {"title": "Última vez", "read": lambda row: row["last_seen"], "align_right": True},
        ], members)
        listing = Stack(Text(f"Equipo ({len(members)})", tone="bold"), table)
        return self.ui.text(Stack(box, listing, gap=1, margin={"top": 1}), self.output.layout_width) + "\n"

    def main(self):
        user = SAMPLE_ANSWERS
        if self.interactive:
            if not self.header.pin():
                self.session.print(Notice("(ventana baja: el encabezado no se fija)"))
            self.keyboard.start()
            name = self.text_input(
                "¿Cómo se llama?", "nombre y apellido",
                lambda value: "Poné nombre y apellido, por ejemplo «Lucía Fernández»." if len(re.split(r"\s+", value)) < 2 else None,
            )
            email = self.text_input(
                "¿Su mail?", "nombre@empresa.com",
                lambda value: None if EMAIL_PATTERN.fullmatch(value)
                else f"«{kit.truncate_visible(value or ' ', 30)}» no parece un mail: falta la @ o el dominio.",
            )
            roles = [{"value": item["value"], "label": self.label(item), "description": item["detail"]} for item in ROLES]
            role = self.session.select("¿Qué rol tiene?", roles, initial="editor")
            country = self.filter_select("¿Desde qué país trabaja?", COUNTRIES)
            notifications = self.checklist("¿Por dónde le avisamos?", NOTIFICATIONS)
            user = {"name": name, "email": email, "role": role, "country": country, "notifications": notifications}
            question = f"¿Creo a {name} como {self.label(find_by(ROLES, role))}?"
            if not self.session.confirm(question, margin={"top": 1}, answer_props={"margin": {"bottom": 1}}):
                self.restore_terminal()
                self.write(self.ui.text(Notice("Cancelado: no se creó nada.", mark="↷", margin={"top": 1})) + "\n")
                return EXIT_CANCELLED
        else:
            intro = Stack(LaunchBanner(TOOL_NAME, TOOL_VERSION, TOOL_DESCRIPTION),
                          Notice("Sin terminal interactiva: uso respuestas de ejemplo."), margin={"bottom": 1})
            self.output.write(self.ui.text(intro, self.output.layout_width) + "\n")
        self.run_step(1, 3, "Crear la cuenta")
        self.run_step(2, 3, "Asignar permisos")
        self.run_step(3, 3, f"Enviar la invitación a {user['email']}")
        self.restore_terminal()
        self.write(self.render_result(user))
        return EXIT_SUCCESS


def main(argv):
    # UTF-8 para los glifos y \n como en Node: sin esto, Windows escribe en cp1252 y convierte cada salto en \r\n.
    for standard_stream in (sys.stdout, sys.stderr):
        standard_stream.reconfigure(encoding="utf-8", newline="\n")
    if "-h" in argv or "--help" in argv:
        print_page(USAGE, name=TOOL_NAME, version=TOOL_VERSION, description=TOOL_DESCRIPTION,
                   theme=LAUNCHER_THEME, agent=kit.is_agent_session(), fixed_header=True)
        return EXIT_SUCCESS
    unknown = [argument for argument in argv if argument != "--fast"]
    if unknown:
        sys.stderr.write(PLAIN.text(Stack(Feedback(f"Opción desconocida: {unknown[0]}"), USAGE)) + "\n")
        return EXIT_USAGE
    showcase = Showcase(fast="--fast" in argv)

    # Un SIGTERM o un SIGINT de verdad (del proceso padre o de `kill`; el Ctrl+C del teclado llega como tecla) no pasan
    # por el teclado: sin esto, la shell quedaría en modo crudo, con la región de scroll fija y el cursor oculto.
    def terminate(exit_code):
        def handle(signal_number, frame):
            showcase.restore_terminal()
            sys.stdout.flush()
            os._exit(exit_code)

        return handle

    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, terminate(EXIT_TERMINATED))
    signal.signal(signal.SIGINT, terminate(EXIT_INTERRUPTED))
    try:
        return showcase.main()
    except Exception:  # noqa: BLE001 — cualquier falla deja la terminal como estaba antes de salir
        showcase.restore_terminal()
        sys.stderr.write(PLAIN.text(Feedback(f"showcase.py falló: {traceback.format_exc()}")) + "\n")
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
