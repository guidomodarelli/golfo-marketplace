"""Cómo termina una corrida: sin resultados, cortada en medio de un paso o con el comando que la repite."""

import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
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


def joined_command(lines):
    """El comando en un renglón. La barra final solo es continuación si sigue otro renglón: en el último es parte del valor."""
    return " ".join([*(line.rstrip("\\").strip() for line in lines[:-1]), *(line.strip() for line in lines[-1:])])


# La ConPTY saltea los espacios con el cursor en vez de escribirlos.
SKIPPED_CELLS, MOVED_CURSOR = re.compile(r"\x1b\[(\d*)C"), re.compile(r"\x1b\[[\d;]*H")
UNREADABLE = "\ufffd"


def shown_text(raw):
    """Todo lo que se escribió en la terminal, en orden y con sus espacios."""
    spaced = SKIPPED_CELLS.sub(lambda match: " " * int(match[1] or 1), raw)
    return strip_ansi(MOVED_CURSOR.sub("\n", spaced)).replace("\r", "")


def line_pattern(line):
    """`line` con todos sus caracteres. La terminal puede cortarla en cualquier punto, y en el corte se pierden los espacios.
    Una tabulación puede llegar como los espacios que ocupa."""
    parts = []
    for part in re.findall(r"[ \t]+|[^ \t]", line.strip()):
        if part.strip(" \t"):
            parts.append(re.escape(part) + "\n?")
        else:
            gap = r"[ \t]+" if "\t" in part else f" {{{len(part)}}}"
            parts.append(f"(?:{gap}\n?|[ \\t]*\n[ \\t]*)")
    return "".join(parts)


def shows(seen, output):
    """Si los renglones de `output` están en `seen`, en ese orden. En la terminal puede haber algo más, como un ✓ adelante."""
    position = 0
    for line in shown_text(output).split("\n"):
        if line.strip():
            match = re.compile(line_pattern(line)).search(seen, position)
            if match is None:
                return False
            position = match.end()
    return True


def paste(shell, line, env, timeout):
    """Corre `line` como si se pegara en `powershell` o en `cmd`."""
    # Sin consola, Python escribiría en la codificación regional y no se podría comparar.
    options = dict(env={"PYTHONIOENCODING": "utf-8", **env}, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    if shell == "cmd":
        return subprocess.run(f'cmd /d /s /c "{line}"', **options)
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / "pegado.ps1"
        # Con BOM, Windows PowerShell 5.1 lee el archivo como UTF-8.
        script.write_text(f"[Console]::OutputEncoding = [Text.Encoding]::UTF8\n& {line}\nexit $LASTEXITCODE\n", encoding="utf-8-sig")
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], **options)


VERBATIM = "--%"
WINDOWS_SHELLS = ("powershell", "cmd")


def pasted_arguments(text, shell):
    """Los argumentos impresos para `shell`. PowerShell usa el comando con `--%`, si el CLI imprimió uno para cada shell."""
    lines = text.replace("\r", "").splitlines()
    verbatim = [line for line in lines if VERBATIM in line.split()]
    if shell == "powershell" and verbatim:
        return verbatim[-1][verbatim[-1].index(VERBATIM):].strip()
    line = joined_command(printed_command("\n".join(line for line in lines if line not in verbatim)))
    return line[FLAG.search(line).start():] if line else ""


def inspect_pasted(report, program, text, env, timeout, status, shown):
    """El comando impreso da lo mismo pegado en los dos shells de Windows. `shown` es lo que se escribió en la primera corrida.
    Si no anda en ninguno, lo que está mal es el comando (`CLI109`) y no sus comillas (`CLI146`)."""
    results = {shell: paste(shell, f"{subprocess.list2cmdline(program)} {pasted_arguments(text, shell)}", env, timeout) for shell in WINDOWS_SHELLS}
    codes = {again.returncode for again in results.values()}
    if status not in codes:
        report.check("CLI109", False, "repetir el comando", actual=min(codes))
        return
    seen = shown_text(shown)
    for shell in WINDOWS_SHELLS:  # el valor también está en el comando impreso: ahí no cuenta como salida
        if arguments := pasted_arguments(text, shell):
            seen = re.sub(line_pattern(arguments), "\n", seen)
    for shell, again in results.items():
        output = again.stdout.decode("utf-8", errors="replace").strip()
        if again.returncode != status:
            report.check("CLI146", False, f"pegar en {shell}", actual=again.returncode)
        elif output and UNREADABLE not in output:  # sin una salida legible, un argumento que llegó distinto no se notaría
            report.check("CLI146", shows(seen, output), f"pegar en {shell}", actual="otra salida")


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
    joined = joined_command(lines)
    is_multiline = len(lines) > 1
    report.check("VIS049", all(line.startswith(" ") for line in lines) and all(line.endswith(" \\") for line in lines[:-1])
                 and (not is_multiline or all(len(FLAG.findall(line)) <= 1 for line in lines[1:])), "comando")
    program = options.command[:program_length(options.command)]
    if sys.platform == "win32":
        inspect_pasted(report, [str(part) for part in program], strip_ansi(process.raw[start:]), env, options.timeout, status, process.raw)
        return
    try:
        words = shlex.split(joined)
    except ValueError:
        report.check("CLI109", False, "comando", actual="comillas sin cerrar")
        return
    # Se conserva el ejecutable de esta corrida: el impreso puede ser un alias que acá no está instalado.
    arguments = words[next(index for index, word in enumerate(words) if word.startswith("-")):]
    again = subprocess.run([*program, *arguments], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
    if output is None and again.returncode == status:
        return
    if output is not None:
        output.seek(0)
    problem = again.returncode if again.returncode != status else "otra salida" if again.stdout != output.read() else None
    report.check("CLI109", problem is None, "repetir el comando", actual=problem)
