"""Listas para el auditor. Sin argumentos, dibuja una lista correcta; cada `--roto` rompe una sola regla.

No usa los módulos del kit: la prueba negativa necesita una pantalla que el kit no puede dibujar."""
import json
import os
from pathlib import Path
import sys
import termios
import time
import tty
import unicodedata

BROKEN = sys.argv[sys.argv.index("--roto") + 1] if "--roto" in sys.argv else ""
MINIMUM = int(sys.argv[sys.argv.index("--minimo") + 1]) if "--minimo" in sys.argv else 2
SAVE_SECONDS = 1 if "--lento" in sys.argv else 0
KIND = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "select"
LABELS = {"select": ["Crear recurso", "Modificar recurso", "Dar acceso a México", "Quitar permiso", "Producción"],
          "multi": ["billing", "search", "geolocation", "mobile"], "uno": ["Única"], "recent": ["norte", "sur", "este"],
          "detail": ["norte", "sur", "este"], "larga": [f"Zona {number}" for number in range(1, 21)]}[KIND]
LABELS = ["Washington, DC", "Boston", "Lima", "Quito"] if "--comas" in sys.argv else LABELS
QUESTION, ACCENT, RED, MUTED, RESET = "¿Qué hacemos?", "\x1b[1;38;2;94;196;182m", "\x1b[38;2;220;80;80m", "\x1b[2m", "\x1b[0m"
WINDOW = 9
KEYS = {"\x1b[A": "up", "\x1b[B": "down", "\x1b[H": "home", "\x1b[F": "end", "\x1b[3~": "delete", "\x1b": "escape", "\r": "enter",
        "\x7f": "backspace", "\x15": "clear", "\x17": "word", "\x03": "cancel", "\t": "tab", "\x01": "all",
        "\x1b[5~": "page_up", "\x1b[6~": "page_down"}


def normalized(text):
    if BROKEN == "acentos":
        return text
    return "".join(letter for letter in unicodedata.normalize("NFD", text) if not unicodedata.combining(letter)).casefold()


def positions(label, query):
    """Las letras que coinciden, o `None`. Todo junto o, si no, las iniciales de las palabras."""
    text, wanted = normalized(label), normalized(query)
    if BROKEN == "escapes" and query in "\x1b[38;2;94m":
        return []
    start = text.find(wanted)
    if start >= 0:
        return list(range(start, start + len(wanted)))
    initials = [index for index in range(len(text)) if index == 0 or text[index - 1] == " "]
    if BROKEN != "subcadena" and len(wanted) > 1 and "".join(text[index] for index in initials).startswith(wanted):
        return initials[:len(wanted)]
    return None


def configuration():
    return Path(os.environ["XDG_CONFIG_HOME"]) / "list-demo.json"


def remembered():
    try:
        return json.loads(configuration().read_text(encoding="utf-8"))["last"]
    except FileNotFoundError:
        return None
    except (ValueError, KeyError):
        if BROKEN == "archivo":
            raise
        print("No pude leer la respuesta guardada. Sigo sin ella.", file=sys.stderr)
        return None


class List:
    def __init__(self):
        self.query, self.cursor, self.marks, self.drawn, self.error = "", 0, set(), 0, ""
        last = remembered() if KIND == "recent" else None
        self.last = last if BROKEN != "olvida" else None
        self.labels = sorted(LABELS, key=lambda label: label != self.last) if self.last else list(LABELS)
        self.cached = None

    def shown(self):
        if BROKEN == "no-filtra" or not self.query:
            return self.labels
        found = [label for label in self.labels if positions(label, self.query) is not None]
        if BROKEN == "vacio-guardado":
            self.cached = self.cached or (None if found else "vacío")
            found = [] if self.cached else found
        if BROKEN != "orden":
            found.sort(key=lambda label: positions(label, self.query)[:1] != [0])
        return found

    def label(self, label, focused):
        matched = positions(label, self.query) if self.query else []
        color = RED if label == "Producción" and not (focused and BROKEN == "tinte") else ACCENT if focused else ""
        mark = {"resaltado": "\x1b[33m", "subrayado": "\x1b[4m"}.get(BROKEN, "\x1b[7m" if focused else "\x1b[4m")
        return "".join(f"{color}{mark if index in (matched or []) else ''}{letter}{RESET}" for index, letter in enumerate(label))

    def draw(self):
        shown = self.shown()
        count = f" · {len(self.marks)} marcadas" if KIND == "multi" else ""
        typed = f" › {'' if BROKEN == 'escrito' else ACCENT}{self.query}{RESET}" if self.query else ""
        start, position = 0, ""
        if KIND == "larga" and (len(shown) > WINDOW or BROKEN == "contador"):
            start = max(0, self.cursor - WINDOW + 1) if BROKEN == "ventana" else max(0, min(self.cursor - WINDOW // 2, len(shown) - WINDOW))
            position = f" · {self.cursor + 1}/{len(self.labels) if BROKEN == 'contador' else len(shown)} · PgUp/PgDn"
        position = "" if BROKEN == "sin-contador" and self.query else position
        rows = [f"? {QUESTION}{count}{typed}{position}"]
        dim = "" if BROKEN == "avisos" else MUTED
        if start:
            rows.append(f"  {dim}↑ {start} más{RESET}")
        for index, label in enumerate(shown):
            if KIND == "larga" and not start <= index < start + WINDOW:
                continue
            focused = index == self.cursor
            box = ("◉ " if label in self.marks else "◯ ") if KIND == "multi" else ""
            used = "  (último usado)" if label == self.last else ""
            rows.append(f"{ACCENT}❯{RESET} {box}🔹 {self.label(label, True)}{used}" if focused else f"  {box}🔹 {self.label(label, False)}{used}")
        if KIND == "larga" and len(shown) > start + WINDOW:
            rows.append(f"  {dim}↓ {len(shown) - start - WINDOW} más{RESET}")
        if not shown:
            rows.append(f"  {MUTED}nada coincide. Probá con otro filtro.{RESET}")
        extra = "  Ctrl+A todas" if KIND == "multi" else ""
        rows += ["", self.error or f" ↑/↓  mover    Enter  elegir{extra}"]
        self.erase()
        sys.stderr.write("\r\n".join(rows))
        sys.stderr.flush()
        self.drawn = len(rows)

    def erase(self):
        sys.stderr.write("\r" + (f"\x1b[{self.drawn - 1}A" if self.drawn > 1 else "") + "\x1b[J")

    def key(self, name, text):
        shown, self.error = self.shown(), ""
        if name in ("up", "down") and shown:
            self.cursor = (self.cursor + (1 if name == "down" else -1)) % len(shown)
        elif name in ("page_up", "page_down") and shown:
            self.cursor = max(0, min(len(shown) - 1, self.cursor + (WINDOW if name == "page_down" else -WINDOW)))
        elif name == "home":
            self.cursor = 0
            self.query = "" if BROKEN == "inicio" else self.query
        elif name == "end":
            self.cursor = self.cursor if BROKEN == "fin" else max(0, len(shown) - 1)
        elif name == "space" and KIND == "multi" and BROKEN != "espacio":
            value = self.cursor if BROKEN == "posicion" else shown[self.cursor]
            self.marks ^= {LABELS[value] if BROKEN == "posicion" else value}
        elif name == "all" and KIND == "multi":
            self.marks ^= set(LABELS if BROKEN == "todas" else shown)
        elif name in ("escape", "clear", "word", "backspace") or text:
            focused = shown[self.cursor] if shown else None
            before = self.query
            self.query = {"escape": "", "clear": "", "word": before.rstrip().rpartition(" ")[0], "backspace": before[:-1]}.get(name, before + text)
            if BROKEN == "digitos" and text.isdigit():
                self.query = before
            self.cached = None if name == "escape" else self.cached
            self.cursor = 0 if self.query or BROKEN == "foco" or focused not in self.labels else self.labels.index(focused)


def keys(stream):
    while True:
        data = os.read(stream, 1024).decode("utf-8", "ignore")
        while data:
            sequence = next((known for known in sorted(KEYS, key=len, reverse=True) if data.startswith(known)), data[0])
            data = data[len(sequence):]
            name = "space" if sequence == " " and KIND == "multi" else KEYS.get(sequence, "")
            yield name, "" if name and not (name == "space" and BROKEN == "espacio") else sequence


def show_panel(view):
    """El detalle en una caja, centrada en 100 columnas."""
    margin, width = (0, 90) if BROKEN == "margen" else (24, 50)
    view.erase()
    edge = "─" * (width - 2)
    lines = [f"{' ' * margin}╭{edge}╮", f"{' ' * margin}│{view.shown()[view.cursor]:<{width - 2}}│", f"{' ' * margin}╰{edge}╯"]
    sys.stderr.write("\r\n".join(lines))
    sys.stderr.flush()
    view.drawn = len(lines)


def ask():
    view = List()
    view.draw()
    is_open = False
    for name, text in keys(sys.stdin.fileno()):
        if KIND == "detail" and (is_open or name == "enter"):
            if not is_open:
                show_panel(view)
            else:
                view.cursor = 1 if BROKEN == "pierde-foco" else view.cursor
                view.draw()
            is_open = not is_open
            continue
        if name == "cancel":
            view.erase()
            return None
        if name == "enter" and view.shown():
            if KIND == "multi" and len(view.marks) < MINIMUM and BROKEN != "minimo":
                view.error = f"  Marcá al menos {MINIMUM}."
            else:
                chosen = [label for label in LABELS if label in view.marks] if KIND == "multi" else [view.shown()[view.cursor]]
                if BROKEN == "elige-primera":
                    chosen = [LABELS[0]]
                if BROKEN == "desordena":
                    chosen.reverse()
                if BROKEN == "restos":
                    sys.stderr.write("\r\n")
                else:
                    view.erase()
                sys.stderr.write(f"✓ {QUESTION} › {', '.join(chosen) or 'ninguna'}\r\n")
                return chosen
        else:
            view.key(name, text)
        view.draw()


# Bajo un agente no se pregunta, ni se usa en silencio la respuesta guardada.
if os.environ.get("AI_AGENT") and BROKEN != "agente":
    sys.exit(2)
previous = termios.tcgetattr(sys.stdin)
try:
    tty.setraw(sys.stdin)
    answer = ask()
finally:
    termios.tcsetattr(sys.stdin, termios.TCSANOW, previous)
if answer is None:
    sys.exit(130)
if KIND == "recent":
    time.sleep(SAVE_SECONDS)
    configuration().write_text(json.dumps({"last": answer[0]}), encoding="utf-8")
