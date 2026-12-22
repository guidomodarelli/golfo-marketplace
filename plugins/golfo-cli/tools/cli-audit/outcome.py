"""Cómo termina una corrida: sin resultados, cortada en medio de un paso o con el comando que la repite."""

import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

from pty_harness import strip_ansi
from scripted import INTERRUPTED, cancelled_cleanly

FLAG = re.compile(r"(?<!\S)--?[A-Za-z][\w-]*")
SPINNER = re.compile("[\u2801-\u28ff◐◓◑◒]")
CHILD_GRACE = 1.0


def has_empty_list(document):
    """`[]`, o una lista vacía en el documento o en su `data`."""
    scopes = [document, document.get("data")] if isinstance(document, dict) else [document]
    return any(value == [] for scope in scopes for value in (scope, *(scope.values() if isinstance(scope, dict) else ())))


def inspect_empty(report, options, env):
    """La consulta indicada no tiene resultados: no es un error y stderr dice qué se buscó."""
    result = subprocess.run(options.command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    output, error = (stream.decode("utf-8", errors="replace").strip() for stream in (result.stdout, result.stderr))
    is_empty = not output
    if output:
        try:
            is_empty = has_empty_list(json.loads(output))
        except json.JSONDecodeError:
            pass
    problem = "salida" if result.returncode else "stdout" if not is_empty else "stderr" if not error else None
    report.check("CLI114", problem is None, problem or "sin resultados", actual=result.returncode)


def session_members(session):
    """Procesos vivos de la sesión, o `None` si el sistema no ofrece `/proc`."""
    if not sys.platform.startswith("linux"):
        return None
    members = []
    for entry in Path("/proc").glob("[0-9]*/stat"):
        try:
            # El nombre va entre paréntesis y puede traer espacios.
            state, _, _, owner = entry.read_text(errors="replace").rpartition(")")[2].split()[:4]
        except (OSError, ValueError):
            continue
        if owner == str(session) and state != "Z":
            members.append(int(entry.parent.name))
    return members


def inspect_cancel(report, process, options):
    """Ctrl+C dos veces con el paso de `--at` en curso."""
    session = process.session
    start = len(process.raw)
    process.send("ctrl_c", pause=0.01)
    if process.is_running:
        process.send("ctrl_c", pause=0.01)
    status = process.wait(options.timeout)
    report.check("CLI126", status == INTERRUPTED and cancelled_cleanly(strip_ansi(process.raw[start:])), "Ctrl+C dos veces", actual=status)
    deadline = time.monotonic() + CHILD_GRACE
    while (alive := session_members(session)) and time.monotonic() < deadline:
        time.sleep(0.05)
    has_spinner = SPINNER.search(process.snapshot().viewport()) is not None
    if alive is not None:
        report.check("CLI128", not alive and not has_spinner, "Ctrl+C en un paso", actual=f"{len(alive)} procesos vivos" if alive else "spinner" if has_spinner else None)


def printed_command(text):
    """Los renglones del último comando con flags, unidos por ` \\` al final."""
    lines = [line.rstrip() for line in text.splitlines()]
    last = next((index for index in range(len(lines) - 1, -1, -1) if FLAG.search(lines[index])), None)
    if last is None:
        return []
    first = last
    while first and lines[first - 1].endswith("\\"):
        first -= 1
    return lines[first:last + 1]


def inspect_equivalent(report, process, options, env, output):
    """Contesta la última pregunta y vuelve a correr, sin terminal, el comando que imprimió."""
    start = len(process.raw)
    process.send("enter")
    status = process.wait(options.timeout)
    report.check("CLI010", status == options.exit, "salida", actual=status)
    lines = printed_command(strip_ansi(process.raw[start:]).replace("\r", ""))
    if not lines:
        report.check("CLI109", False, "comando", actual="no aparece")
        return
    joined = " ".join(line.rstrip("\\").strip() for line in lines)
    is_multiline = len(lines) > 1
    report.check("VIS049", all(line.startswith(" ") for line in lines) and all(line.endswith(" \\") for line in lines[:-1])
                 and (not is_multiline or all(len(FLAG.findall(line)) <= 1 for line in lines[1:])), "comando")
    try:
        words = shlex.split(joined)
    except ValueError:
        report.check("CLI109", False, "comando", actual="comillas sin cerrar")
        return
    # Se conserva el ejecutable de esta corrida: el impreso puede ser un alias que acá no está instalado.
    arguments = words[next(index for index, word in enumerate(words) if word.startswith("-")):]
    known = next((index for index, word in enumerate(options.command) if index and word.startswith("-")), len(options.command))
    again = subprocess.run([*options.command[:known], *arguments], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    output.seek(0)
    problem = again.returncode if again.returncode != status else "otra salida" if again.stdout != output.read() else None
    report.check("CLI109", problem is None, "repetir el comando", actual=problem)
