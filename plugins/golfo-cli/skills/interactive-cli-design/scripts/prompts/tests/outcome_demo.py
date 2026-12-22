"""Finales de corrida para el auditor, sin el kit. El primer argumento elige cuál y `OUTCOME_DEMO_FAULT` lo rompe.

- `vacio`: una búsqueda sin resultados.
- `paso`: un paso con un proceso hijo.
- `comando`: una pregunta que imprime el comando para repetirla."""
import os
import signal
import subprocess
import sys
import time
import tty

KIND, FAULT, ARGUMENTS = sys.argv[1], os.environ.get("OUTCOME_DEMO_FAULT", ""), sys.argv[2:]
is_cancelling = False


def write(text):
    sys.stderr.write(text)
    sys.stderr.flush()


def search():
    if FAULT != "callado":
        write("Sin resultados para «zzz». Probá con menos letras.\n")
    if FAULT == "stdout":
        print("Nada")
    elif "--json" in ARGUMENTS:
        data = {"llena": '[{"id": 1}]', "mixta": '{"items": [{"id": 1}], "tags": []}'}.get(FAULT, '{"items": []}')
        print(f'{{"ok": true, "data": {data}, "warnings": []}}')
    return 1 if FAULT == "codigo" else 0


def cancel_once(*_):
    """El segundo Ctrl+C puede llegar en cualquier momento, también al cerrar Python: por eso se sale con `os._exit`."""
    global is_cancelling
    if not is_cancelling:
        is_cancelling = True
        raise KeyboardInterrupt


def run_step():
    # El hijo ignora Ctrl+C y el cierre de la terminal: solo termina si el CLI lo corta.
    child = subprocess.Popen([sys.executable, "-c", "import signal, time; [signal.signal(number, signal.SIG_IGN) for number in (signal.SIGINT, signal.SIGHUP)]; time.sleep(20)"])
    signal.signal(signal.SIGINT, cancel_once)
    try:
        # Dentro del `try`: el Ctrl+C puede llegar apenas se ve el paso.
        write("⠋ Publicando")
        time.sleep(20)
    except KeyboardInterrupt:
        if FAULT != "hijos":
            child.kill()
            child.wait()
        write("\n" if FAULT == "spinner" else "\r\x1b[J")
        write("Cancelado.\n")
        os._exit(130)


def answer():
    if "--name" not in ARGUMENTS:
        tty.setcbreak(sys.stdin)
        write("? Nombre › Ana")
        sys.stdin.read(1)
        write("\r\x1b[J✓ Nombre › Ana\n\n")
        if FAULT == "pegado":
            write("publicar --name Ana --yes --force\n".replace("publicar", "$ publicar") + "\n")
        elif FAULT != "sin-comando":
            write("  publicar \\\n    --name Ana" + ("" if FAULT == "incompleto" else " \\\n    --yes") + "\n")
    elif "--yes" not in ARGUMENTS:
        return 2
    print("Ana")
    return 0


sys.exit({"vacio": search, "paso": run_step, "comando": answer}[KIND]())
