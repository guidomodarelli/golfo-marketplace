"""Una pregunta en una sesión y un informe, sin el kit. El primer argumento elige cuál y `SESSION_DEMO_FAULT` rompe una sola regla.

- `pregunta`: lista con filtro, panel de efectos y repintado al cambiar el tamaño. Con `tres`, la lista tiene tres opciones.
- `informe`: una tabla que se adapta al ancho y a los colores de la terminal."""
import os
import re
import shutil
import signal
import sys
import time

from raw_terminal import has_input, raw_terminal, read_input

KIND, FAULT = sys.argv[1], os.environ.get("SESSION_DEMO_FAULT", "")
LABELS = ["norte", "sur", "este", "oeste"][:3 if "tres" in sys.argv else None]
SEQUENCE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x1b|.", re.S)
ESCAPE_SECONDS, RESIZE_SECONDS = 0.08, 0.05


def write(text):
    data = text.replace("\n", "\r\n").encode()
    if sys.platform == "win32":
        sys.stderr.buffer.write(data)
        sys.stderr.flush()
    else:
        os.write(2, data)  # la señal de tamaño puede llegar mientras se escribe, y ese buffer no admite reentrar


class Question:
    def __init__(self):
        self.query, self.cursor, self.has_panel = "", 0, False

    def shown(self):
        return [label for label in LABELS if self.query in label]

    def draw(self, *_):
        head = "Demo\n Ctrl+E efectos\n\n"
        if self.has_panel:
            write("\x1b[H\x1b[J" + head + "Efectos\n")
            return
        rows = "".join(f"{'❯' if index == self.cursor else ' '} 🔹 {label}\n" for index, label in enumerate(self.shown()))
        legend = " ↑/↓  mover    Enter  elegir" + ("    Espacio  marcar" if FAULT == "leyenda" else "") + ("    Esc  limpiar" if self.query else "")
        write(f"\x1b[H\x1b[J{head}? ¿Zona?{f' › {self.query}' if self.query else ''}\n{rows}{'' if FAULT == 'pegada' else chr(10)}{legend}")

    def resized(self, *_):
        if FAULT == "tamano":
            self.query = ""
        self.draw()

    def key(self, sequence):
        if sequence == "\x05":
            self.has_panel = True
        elif self.has_panel:
            self.has_panel = False
            self.query = "" if FAULT == "efectos" else self.query
        elif sequence == "\x1b[B":
            self.cursor = (self.cursor + 1) % len(self.shown())
        elif sequence == "\x1b[A":
            self.cursor = (self.cursor - 1) % len(self.shown())
        elif sequence == "\x1b":
            self.query, self.cursor = "", 0
        elif sequence.isprintable():
            self.query, self.cursor = self.query + sequence, 0


def wait_for_key(question):
    """Windows no avisa que cambió el tamaño: se compara mientras se espera una tecla."""
    size = os.get_terminal_size(2)
    while sys.platform == "win32" and not has_input(RESIZE_SECONDS):
        if size != os.get_terminal_size(2):
            size = os.get_terminal_size(2)
            question.resized()


def ask():
    question = Question()
    if sys.platform == "win32":
        signal.signal(signal.SIGBREAK, lambda *_: sys.exit(130))
    else:
        signal.signal(signal.SIGWINCH, question.resized)
        signal.signal(signal.SIGHUP, signal.SIG_IGN if FAULT in ("cierre", "colgado") else signal.SIG_DFL)
    write("\x1b[?1000h")
    question.draw()
    while True:
        try:
            wait_for_key(question)
            data = read_input()
        except OSError:
            data = b""
        if not data:
            while FAULT == "colgado":
                signal.pause()
            return 0 if FAULT == "cierre" else 1
        while FAULT != "partida" and data.endswith((b"\x1b", b"\x1b[")) and has_input(ESCAPE_SECONDS):
            data += read_input()
        text = data.decode()
        for sequence in [text] if FAULT == "juntas" else SEQUENCE.findall(text):
            if sequence == "\x03":
                return 130
            question.key(sequence)
        question.draw()


def report():
    columns = shutil.get_terminal_size().columns
    environment = os.environ
    if FAULT == "no-color":
        is_plain = environment.get("NO_COLOR") == "1"
    else:
        is_plain = bool(environment.get("NO_COLOR")) or environment.get("FORCE_COLOR") == "0"
    is_plain = is_plain or bool(environment.get("CI")) and (FAULT == "ci" or environment["CI"] != "false")
    depth = 24 if environment.get("COLORTERM") or FAULT == "profundidad" else 8 if "256" in environment["TERM"] else 4
    start = "" if is_plain else {24: "\x1b[38;2;94;196;182m", 8: "\x1b[38;5;79m", 4: "\x1b[36m"}[depth]
    # Un estilo también se cierra con su propio código, sin `0`.
    start, end = ("", "") if is_plain else (f"\x1b[1m{start}", "\x1b[39m\x1b[22m")
    if FAULT == "abierto":
        print(f"{start}Servicios\n{end}")
    else:
        print(f"{start}Servicios{end}\n" + ("\n\n" if FAULT == "aire" else ""))
    address = "https://ejemplo.test/servicios/notificaciones"
    width = columns if FAULT == "ancha" else min(columns, 80)
    print("─" * width)
    if columns >= 80:
        print(f"notificaciones  activo  {address}")
    else:
        print("notificaciones\nactivo\n" + (address[:20] + "…" if FAULT == "recorte" else address))
    replicas = "" if columns < 80 and FAULT == "numeros" else " 42"
    # El proceso y la hora cambian en cada corrida.
    print(f"réplicas{replicas}\nproceso {os.getpid()} a las {time.strftime('%H:%M:%S')}")
    return 0


if KIND == "informe":
    sys.exit(report())


def change_input_mode(added):
    import termios
    mode = termios.tcgetattr(0)
    mode[0] |= getattr(termios, added)
    termios.tcsetattr(0, termios.TCSANOW, mode)


status = 1
try:
    with raw_terminal():
        if FAULT == "ixon":
            change_input_mode("IXON")
        try:
            status = ask()
        finally:
            write("\n" if FAULT == "mouse" else "\x1b[?1000l\n")
            if FAULT == "modo":
                os._exit(status)
    if FAULT == "retorno":
        change_input_mode("IGNCR")
except Exception as error:
    # La terminal se cerró: `termios.error` no es un `OSError`.
    if not isinstance(error, OSError) and type(error).__module__ != "termios":
        raise
sys.exit(status)
