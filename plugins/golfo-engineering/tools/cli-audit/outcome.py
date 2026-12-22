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
# Listas que acompañan al resultado y casi siempre están vacías.
ENVELOPE_LISTS = {"warnings", "errors"}
INTERPRETER = re.compile(r"(?:python|node|ruby|perl|php|bun|bash|zsh|sh)[\d.]*(?:\.exe)?")
INTERPRETER_VALUES = {"-W", "-X", "-r", "--require", "--import", "--loader"}
# Lo que sigue es el programa: un módulo o el código mismo.
INTERPRETER_PROGRAMS = {"-m", "-c", "-e"}


def has_no_results(document):
    """Si el resultado (`data` o, sin él, el documento) es una lista vacía o la contiene. `None` si no se sabe qué lista es la del resultado."""
    result = document.get("data", document) if isinstance(document, dict) else document
    if not isinstance(result, dict):
        return result == []
    lists = [value for key, value in result.items() if isinstance(value, list) and key not in ENVELOPE_LISTS]
    if any(lists) and not all(lists):
        return None
    return bool(lists) and not any(lists)


def inspect_empty(report, options, env):
    """La consulta indicada no tiene resultados: no es un error y stderr dice qué se buscó."""
    result = subprocess.run(options.command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    output, error = (stream.decode("utf-8", errors="replace").strip() for stream in (result.stdout, result.stderr))
    is_empty = not output
    if output:
        try:
            is_empty = has_no_results(json.loads(output))
        except json.JSONDecodeError:
            pass
    problem = "salida" if result.returncode else "stdout" if is_empty is False else "stderr" if not error else None
    if is_empty is None and not problem:
        return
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


def program_length(command):
    """Cuántas palabras son el programa y sus subcomandos. Las opciones del intérprete (`python3 -u`) son parte del programa."""
    index = 1 if Path(command[0]).name != "env" else next((index for index, word in enumerate(command) if INTERPRETER.fullmatch(Path(word).name)), 0) + 1
    if INTERPRETER.fullmatch(Path(command[index - 1]).name):
        while index < len(command) and command[index].startswith("-"):
            index += 1 + (command[index] in INTERPRETER_VALUES | INTERPRETER_PROGRAMS)
            if command[index - 2] in INTERPRETER_PROGRAMS:
                break
    return next((position for position in range(index, len(command)) if command[position].startswith("-")), len(command))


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
    """Contesta la última pregunta y vuelve a correr, sin terminal, el comando que imprimió. Sin `output` (la salida de la primera corrida)
    solo se puede comparar el código."""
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
    again = subprocess.run([*options.command[:program_length(options.command)], *arguments], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    if output is None and again.returncode == status:
        return
    if output is not None:
        output.seek(0)
    problem = again.returncode if again.returncode != status else "otra salida" if again.stdout != output.read() else None
    report.check("CLI109", problem is None, "repetir el comando", actual=problem)
