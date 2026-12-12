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
import threading
import time
import traceback
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "launcher"))

from effects import RESET, create_theme, foreground  # noqa: E402
from keyboard import ENTER_KEYS, create_keyboard, is_printable_key  # noqa: E402
from kit import (  # noqa: E402
    THEME, create_output, graphemes, option_label, pad_visible, visible_width, paint, paint_bold, render_box, render_table, status_label, truncate_visible,
)
from pinned_header import create_pinned_header  # noqa: E402

# ── Constantes del proyecto (las del CLI que lo copia) ──────────────────────────────────────────────────────────
TOOL_NAME = "equipo"
TOOL_VERSION = "1.0.0"
TOOL_DESCRIPTION = "Da de alta personas en el equipo y les asigna permisos."
LAUNCHER_EFFECT = "brillo"
LAUNCHER_THEME = create_theme()  # reemplazar por los colores del proyecto
CHIP_BACKGROUND = (44, 62, 70)  # el de la tecla F2 del encabezado
LEGEND_GAP = "   "
TRUECOLOR_DEPTH = 24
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
ARROW_UP = "\x1b[A"
ARROW_DOWN = "\x1b[B"
BACKSPACE_KEYS = ("\x7f", "\b")
SPACE = " "
SAMPLE_ANSWERS = {
    "name": "Lucía Fernández", "email": "lucia@ejemplo.com", "role": "editor", "country": "uy", "notifications": ["email", "slack"],
}
STEP_MS = 900
FAST_STEP_MS = 150
USAGE = "Uso: python3 showcase.py [--fast]\n  --fast      pasos de 150 ms\n  -h, --help  muestra esta ayuda\n"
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
        self.ui = create_output(self.stream)
        self.interactive = (self.stream.isatty() and sys.stdin.isatty() and self.ui.depth > 1 and not self.ui.is_agent)
        self.header = None
        self.keyboard = None
        self.restored = False
        if self.interactive:
            self.header = create_pinned_header(TOOL_NAME, TOOL_VERSION, TOOL_DESCRIPTION, LAUNCHER_EFFECT, theme=LAUNCHER_THEME, stream=self.stream)
            self.keyboard = create_keyboard(on_interrupt=self.interrupt)
            self.keyboard.intercept_key = self.header.handle_picker_key
            for shortcut in self.header.shortcuts:
                self.keyboard.add_shortcuts(shortcut["keys"], shortcut["action"])

    # ── Pintura ──────────────────────────────────────────────────────────────────────────────────────────────
    def muted(self, text):
        return paint(self.ui, "muted", text)

    def accent(self, text):
        return paint(self.ui, "accent", text, bold=True)

    def label(self, item):
        return option_label(self.ui, item["emoji"], item["word"])

    def write(self, text):
        # Con el encabezado fijo, toda la salida pasa por él: el hilo de la animación no se mezcla con la del script.
        if self.header:
            self.header.write(text)
        else:
            self.ui.write(text)

    def print(self, text):
        if self.header:
            self.header.print(text)
        else:
            self.ui.write(text)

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
        self.write(f"\n{self.muted('Interrumpido: no se creó nada.')}\n")
        self.stream.flush()
        os._exit(EXIT_INTERRUPTED)

    # ── Preguntas ────────────────────────────────────────────────────────────────────────────────────────────
    def chip(self, key):
        """La tecla como el chip de F2 del encabezado; sin color de 24 bits, entre corchetes y en negrita."""
        if self.ui.depth == TRUECOLOR_DEPTH:
            background = ";".join(str(channel) for channel in CHIP_BACKGROUND)
            return f"[48;2;{background}m[1m{foreground(LAUNCHER_THEME['highlight'])} {key} {RESET}"
        return paint_bold(self.ui, f"[{key}]")

    def legend(self, pairs):
        """La leyenda de teclas, separada de la pregunta por una línea en blanco."""
        return ["", LEGEND_GAP.join(f"{self.chip(key)} {self.muted(action)}" for key, action in pairs)]

    def footer(self, error, pairs):
        return ["", self.error_line(error)] if error else self.legend(pairs)

    def answered(self, question, answer):
        return f"{paint(self.ui, 'done', '✔')} {question} {self.muted('›')} {self.accent(answer)}"

    def error_line(self, message):
        return f"{paint(self.ui, 'error', '✖')} {paint(self.ui, 'error', message)}"

    def ask(self, render, on_key):
        """Una pregunta es el bloque vivo del encabezado: `render()` da sus líneas y `on_key(key, finish)` la
        actualiza. Bloquea hasta la respuesta: las teclas llegan por el hilo del teclado."""
        state = {"value": None}
        done = threading.Event()
        lock = threading.Lock()
        header, keyboard = self.header, self.keyboard

        def finish(value, summary):
            keyboard.set_active_prompt(None)
            header.live([])
            header.print(f"{summary}\n")
            state["value"] = value
            done.set()

        class Prompt:
            @staticmethod
            def on_key(key):
                with lock:
                    if done.is_set():
                        return
                    on_key(key, finish)
                    if not done.is_set():
                        header.live(render())

        with lock:
            keyboard.set_active_prompt(Prompt)
            header.live(render())
        done.wait()
        return state["value"]

    def select(self, question, choices, initial_value):
        width = max(visible_width(self.label(choice)) for choice in choices)
        """Opciones fijas: flechas y Enter."""
        cursor = [max(next((index for index, choice in enumerate(choices) if choice["value"] == initial_value), 0), 0)]

        def render():
            rows = [
                f"{self.accent('❯')} {self.accent(pad_visible(self.label(choice), width))}  {self.muted(choice['detail'])}" if index == cursor[0]
                else f"  {pad_visible(self.label(choice), width)}  {self.muted(choice['detail'])}"
                for index, choice in enumerate(choices)
            ]
            return [f"{self.accent('?')} {question}", *rows, *self.legend([("↑↓", "mover"), ("Enter", "elegir")])]

        def on_key(key, finish):
            if key == ARROW_UP:
                cursor[0] = (cursor[0] - 1 + len(choices)) % len(choices)
            elif key == ARROW_DOWN:
                cursor[0] = (cursor[0] + 1) % len(choices)
            elif key in ENTER_KEYS:
                finish(choices[cursor[0]]["value"], self.answered(question, self.label(choices[cursor[0]])))

        return self.ask(render, on_key)

    def text_input(self, question, placeholder, validate):
        """Texto libre: se escribe en el lugar; el error aparece debajo al confirmar y se va al volver a escribir."""
        state = {"value": "", "error": ""}

        def render():
            shown = state["value"] if state["value"] else self.muted(placeholder)
            return [
                f"{self.accent('?')} {question} {shown}{self.accent('▏')}",
                *self.footer(state["error"], [("Enter", "confirmar")]),
            ]

        def on_key(key, finish):
            if key in ENTER_KEYS:
                trimmed = state["value"].strip()
                state["error"] = validate(trimmed) or ""
                if not state["error"]:
                    finish(trimmed, self.answered(question, trimmed))
                return
            if key in BACKSPACE_KEYS:
                state["value"] = "".join(graphemes(state["value"])[:-1])
            elif is_printable_key(key):
                state["value"] += key
            else:
                return
            state["error"] = ""

        return self.ask(render, on_key)

    def filter_select(self, question, choices):
        """Lista larga con filtro: lo que se escribe filtra (sin importar tildes) y las flechas mueven dentro del
        resultado."""
        state = {"query": "", "cursor": 0}

        def matches():
            folded_query = fold_text(state["query"])
            return [choice for choice in choices if folded_query in fold_text(choice["word"])]

        def render():
            found = matches()
            cursor = state["cursor"]
            first_visible = min(max(cursor - FILTER_VISIBLE_ROWS + 1, 0), max(len(found) - FILTER_VISIBLE_ROWS, 0))
            visible = found[first_visible:first_visible + FILTER_VISIBLE_ROWS]
            rows = [
                f"{self.accent('❯')} {self.accent(self.label(choice))}" if first_visible + offset == cursor else f"  {self.label(choice)}"
                for offset, choice in enumerate(visible)
            ]
            counter = self.muted(f"{len(found)} de {len(choices)}")
            query = state["query"] or self.muted("escribí para filtrar")
            no_results = f"  {self.muted('Sin resultados para «' + state['query'] + '»: borrá letras para ver más.')}"
            return [
                f"{self.accent('?')} {question} {query}{self.accent('▏')}  {counter}",
                *(rows if rows else [no_results]),
                *self.legend([("↑↓", "mover"), ("Enter", "elegir"), ("Retroceso", "borrar")]),
            ]

        def on_key(key, finish):
            found = matches()
            if key == ARROW_UP and found:
                state["cursor"] = (state["cursor"] - 1 + len(found)) % len(found)
            elif key == ARROW_DOWN and found:
                state["cursor"] = (state["cursor"] + 1) % len(found)
            elif key in ENTER_KEYS and found:
                finish(found[state["cursor"]]["value"], self.answered(question, self.label(found[state["cursor"]])))
            elif key in BACKSPACE_KEYS:
                state["query"] = "".join(graphemes(state["query"])[:-1])
                state["cursor"] = 0
            elif is_printable_key(key):
                state["query"] += key
                state["cursor"] = 0

        return self.ask(render, on_key)

    def checklist(self, question, choices):
        width = max(visible_width(self.label(choice)) for choice in choices)
        """Checklist: Espacio marca, «a» marca o desmarca todo, Enter confirma con al menos uno."""
        checked = {choice["value"] for choice in choices if choice.get("checked")}
        state = {"cursor": 0, "error": ""}

        def render():
            rows = []
            for index, choice in enumerate(choices):
                box = paint(self.ui, "done", "◉") if choice["value"] in checked else self.muted("◯")
                text = f"{box} {pad_visible(self.label(choice), width)}  {self.muted(choice['detail'])}"
                rows.append(f"{self.accent('❯')} {text}" if index == state["cursor"] else f"  {text}")
            footer = self.footer(state["error"], [("↑↓", "mover"), ("Espacio", "marcar"), ("a", "todos"), ("Enter", "confirmar")])
            return [f"{self.accent('?')} {question} {self.muted(f'{len(checked)} de {len(choices)}')}", *rows, *footer]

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
                    finish([choice["value"] for choice in picked], self.answered(question, ", ".join(self.label(choice) for choice in picked)))

        return self.ask(render, on_key)

    def confirm(self, question):
        """Sí o no, con el default en mayúscula."""
        def render():
            return [f"{self.accent('?')} {question} {self.muted('[S/n]')}", *self.legend([("s", "sí"), ("n", "no")])]

        def on_key(key, finish):
            if key.lower() == "s" or key in ENTER_KEYS:
                finish(True, self.answered(question, "sí"))
            elif key.lower() == "n":
                finish(False, self.answered(question, "no"))

        return self.ask(render, on_key)

    # ── Pasos ────────────────────────────────────────────────────────────────────────────────────────────────
    def run_step(self, index, total, title):
        counter = self.accent(f"[{index}/{total}]")
        started_at = time.monotonic()
        duration_seconds = self.step_ms / 1000

        def elapsed():
            return self.muted(f"{time.monotonic() - started_at:.1f} s")

        if not self.header:
            time.sleep(duration_seconds)
            self.ui.write(f"[{index}/{total}] {title}… ok\n")
            return
        frames = THEME["spinner_frames"]
        frame = 0
        # El spinner es el bloque vivo; al terminar, el paso queda como línea fija.
        while time.monotonic() - started_at < duration_seconds:
            self.header.live([f"{self.accent(frames[frame % len(frames)])} {counter} {title} {elapsed()}"])
            frame += 1
            remaining = duration_seconds - (time.monotonic() - started_at)
            time.sleep(max(0, min(THEME["spinner_interval_ms"] / 1000, remaining)))
        self.header.live([])
        self.header.print(f"{paint(self.ui, 'done', '✔')} {counter} {title} {elapsed()}\n")

    # ── Resultado ────────────────────────────────────────────────────────────────────────────────────────────
    def member_row(self, member):
        status = member["status"]
        return {
            "name": member["name"],
            "role": self.label(find_by(ROLES, member["role"])),
            "country": self.label(find_by(COUNTRIES, member["country"])),
            "status": f"{status_label(status).split(' ')[0]} {STATUS_WORDS[status]}",
            "status_color": status,
            "last_seen": member["last_seen"],
        }

    def render_result(self, user):
        user_id = user_id_for(user["email"])
        notifications = ", ".join(self.label(find_by(NOTIFICATIONS, value)) for value in user["notifications"])
        box = render_box(self.ui, f"✔ Usuario creado · {user['name']}", [
            f"ID         {user_id}",
            f"Mail       {user['email']}",
            f"Rol        {self.label(find_by(ROLES, user['role']))}",
            f"País       {self.label(find_by(COUNTRIES, user['country']))}",
            f"Avisos     {notifications}",
            f"Invitación https://equipo.ejemplo.com/invitaciones/{user_id}",
        ])
        members = [self.member_row(member) for member in [*EXISTING_MEMBERS, {**user, "status": "changed", "last_seen": "recién"}]]
        table = render_table(self.ui, [
            {"title": "Persona", "read": lambda row: row["name"]},
            {"title": "Rol", "read": lambda row: row["role"]},
            {"title": "País", "read": lambda row: row["country"]},
            {"title": "Estado", "read": lambda row: row["status"], "color_of": lambda row: row["status_color"]},
            {"title": "Última vez", "read": lambda row: row["last_seen"], "align_right": True},
        ], members)
        return f"\n{box}\n\n{paint_bold(self.ui, f'Equipo ({len(members)})')}\n{table}\n"

    def main(self):
        user = SAMPLE_ANSWERS
        if self.interactive:
            if not self.header.pin():
                self.header.print(f"{self.muted('(ventana baja: el encabezado no se fija)')}\n")
            self.keyboard.start()
            self.header.print("\n")
            name = self.text_input(
                "¿Cómo se llama?", "nombre y apellido",
                lambda value: "Poné nombre y apellido, por ejemplo «Lucía Fernández»." if len(re.split(r"\s+", value)) < 2 else None,
            )
            email = self.text_input(
                "¿Su mail?", "nombre@empresa.com",
                lambda value: None if EMAIL_PATTERN.fullmatch(value)
                else f"«{truncate_visible(value or ' ', 30)}» no parece un mail: falta la @ o el dominio.",
            )
            role = self.select("¿Qué rol tiene?", ROLES, "editor")
            country = self.filter_select("¿Desde qué país trabaja?", COUNTRIES)
            notifications = self.checklist("¿Por dónde le avisamos?", NOTIFICATIONS)
            user = {"name": name, "email": email, "role": role, "country": country, "notifications": notifications}
            self.print("\n")
            if not self.confirm(f"¿Creo a {name} como {self.label(find_by(ROLES, role))}?"):
                self.restore_terminal()
                self.write(f"\n{self.muted('↷ Cancelado: no se creó nada.')}\n")
                return EXIT_CANCELLED
            self.print("\n")
        else:
            self.ui.write(f"{TOOL_NAME} v{TOOL_VERSION}\n{TOOL_DESCRIPTION}\nSin terminal interactiva: uso respuestas de ejemplo.\n\n")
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
        sys.stdout.write(USAGE)
        return EXIT_SUCCESS
    unknown = [argument for argument in argv if argument != "--fast"]
    if unknown:
        sys.stderr.write(f"✖ Opción desconocida: {unknown[0]}\n{USAGE}")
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
        sys.stderr.write(f"✖ showcase.py falló: {traceback.format_exc()}\n")
        return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
