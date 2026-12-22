"""Recorridos para el auditor, sin el kit. El primer argumento elige cuál y `--roto` lo rompe.

- `pasos`: dos preguntas. Ctrl+A y Ctrl+S vuelven. Roto, deja en pantalla la respuesta vieja.
- `otra`: «¿Agregar otra?». Roto, no titula el elemento nuevo.
- `numerado`: un menú sin flechas. Roto, acepta cualquier número.
- `numerados`: dos menús sin flechas seguidos.
- `corto`: una lista que con menos de 12 filas pide un número.
- `menus`: tres listas seguidas."""
import os
import sys
import termios
import tty

KIND, IS_BROKEN = sys.argv[1], "--roto" in sys.argv
OPTIONS = ("uno", "dos")


def write(text):
    sys.stderr.write(text.replace("\n", "\r\n"))
    sys.stderr.flush()


def read_key():
    data = os.read(sys.stdin.fileno(), 64)
    if data == b"\x03":
        raise KeyboardInterrupt
    return data


def ask_list(question):
    write(f"? {question}\n❯ 🔹 uno\n  🔹 dos\n\n ↑/↓  mover    Enter  elegir")
    while read_key() != b"\r":
        pass
    write(f"\r\x1b[4A\x1b[J✓ {question} › uno\n")


def run_steps():
    questions, step = ("Nombre", "Edad"), 0
    while step < len(questions):
        write(f"? {questions[step]}")
        key = read_key()
        if key in (b"\x01", b"\x13") and step:
            write("\r\x1b[J" if IS_BROKEN else "\r\x1b[1A\x1b[J")
            step -= 1
        elif key == b"\r":
            write(f"\r\x1b[J✓ {questions[step]} › Ana\n")
            step += 1


def run_another():
    write("? ¿Agregar otra?")
    while read_key() != b"s":
        pass
    write("\r\x1b[J✓ ¿Agregar otra? › sí\n" + ("" if IS_BROKEN else "\nInvitación 2\n") + "? Mail")
    while True:
        read_key()


def run_numbered(question="Elegí una", is_last=True):
    write(f"{question}\n" + "".join(f"  {index}) {label}\n" for index, label in enumerate(OPTIONS, 1)) + "> ")
    typed = b""
    while True:
        key = read_key()
        if key != b"\r":
            typed += key
        elif IS_BROKEN or not is_last or typed in (b"1", b"2"):
            write("\nlisto\n")
            if not is_last:
                return
            typed = b""
        else:
            write(f"\nElegí un número entre 1 y {len(OPTIONS)}.\n> ")
            typed = b""


previous = termios.tcgetattr(sys.stdin)
try:
    tty.setraw(sys.stdin)
    if KIND == "pasos":
        run_steps()
    elif KIND == "otra":
        run_another()
    elif KIND == "numerados":
        run_numbered("Área", is_last=False)
        run_numbered()
    elif KIND == "numerado" or KIND == "corto" and os.get_terminal_size(2).lines < 12:
        run_numbered("Zona" if KIND == "corto" else "Elegí una")
    else:
        for name in ("Área", "Equipo", "Zona")[2 if KIND == "corto" else 0:]:
            ask_list(name)
        write("? Detalle")
        read_key()
except KeyboardInterrupt:
    sys.exit(130)
finally:
    termios.tcsetattr(sys.stdin, termios.TCSANOW, previous)
