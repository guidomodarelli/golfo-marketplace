"""Una pregunta que corre en cualquier sistema, sin el kit. `WINDOWS_DEMO_FAULT` la rompe solo en Windows.

Enter imprime el comando que la repite. Ctrl+C y Ctrl+Break cancelan."""
import os
import signal
import sys
import time

FAULT, ARGUMENTS = os.environ.get("WINDOWS_DEMO_FAULT", ""), sys.argv[1:]
MESSAGE = os.environ.get("WINDOWS_DEMO_MESSAGE", "Ana María")


def write(text):
    sys.stderr.write(text)
    sys.stderr.flush()


def cancel(*_):
    write("" if FAULT == "cursor" else "\x1b[?25h")
    write("\r\nCancelado.\r\n")
    os._exit(130)


def wait_for_enter():
    if sys.platform != "win32":
        import tty
        tty.setcbreak(sys.stdin)
        sys.stdin.read(1)
        return
    import msvcrt
    # Sin bloquear: Python atiende la señal entre una consulta y la siguiente.
    while not msvcrt.kbhit() or msvcrt.getwch() != "\r":
        time.sleep(0.02)


for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")
if "--message" in ARGUMENTS:
    value = ARGUMENTS[ARGUMENTS.index("--message") + 1]
    print({"espacios": value.replace(" ", ""), "alfabeto": value.replace("日本", "韓国")}.get(FAULT, value))
    sys.exit(0 if "--yes" in ARGUMENTS else 2)
signal.signal(signal.SIGINT, cancel)
if hasattr(signal, "SIGBREAK") and FAULT != "break":
    signal.signal(signal.SIGBREAK, cancel)
write("\x1b[?25l? ¿Publico?")
wait_for_enter()
quote = {"simples": "'"}.get(FAULT, '"')
write(f"\x1b[?25h\r\n  publicar --message {quote}{MESSAGE}{quote}" + ("" if FAULT == "incompleto" else " --yes") + "\r\n")
print(MESSAGE)
