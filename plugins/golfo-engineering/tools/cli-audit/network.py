"""Más perfiles contra el servidor de `remote.py`: qué hace el CLI cuando la red responde otra cosa.

Cada perfil fija qué contesta el servidor. Ninguno sale de 127.0.0.1."""

from collections import Counter
import json
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import threading

from outcome import program_length
from remote import TestServer
from scripted import TRACE
from waiting import stop_tree

USAGE, UNAVAILABLE, FORBIDDEN, FAILED = 2, 503, 403, 500
RETRY_NOTE = re.compile(r"(?:reintent\w*|retry\w*)\D{0,20}(\d+)\s*/\s*(\d+)", re.I)
SUGGESTION = re.compile(r"quisiste decir|did you mean", re.I)
SKIPPED_STEP = re.compile(r"403|permiso|permission|no se pudo|omitid|pendiente|saltad", re.I)
FIRST_ID = 900001
HISTORY_FLAG, LIST_FLAG = "--history", "--list"
PARALLEL_RUNS = 2


class Session:
    """Corridas de la orden contra un servidor que contesta lo que diga `reply`."""

    def __init__(self, server, options, env):
        self.server, self.options = server, options
        self.canary = "cli-audit-" + secrets.token_hex(12)
        self.environment = {**env, options.server_env: server.url, **({options.secret_env: self.canary} if options.secret_env else {})}

    def run(self, command=None, **variables):
        self.server.requests = []
        result = subprocess.run(command or self.options.command, env={**self.environment, **variables}, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=self.options.timeout)
        return result.returncode, result.stdout.decode("utf-8", errors="replace"), result.stderr.decode("utf-8", errors="replace")

    @property
    def writes(self):
        return [request for request in self.server.requests if request.is_write]

    @property
    def program(self):
        return self.options.command[:program_length(self.options.command)]


def load_responses(source):
    """`{"GET /ruta": cuerpo}`. La ruta se compara sin la consulta."""
    responses = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(responses, dict) or not all(re.fullmatch(r"[A-Z]+ /\S*", key) for key in responses):
        raise ValueError(f"{source.name} tiene que ser un objeto como {{\"GET /items\": []}}")
    return lambda request: (200, responses.get(f"{request.method} {request.path.partition('?')[0]}", {}))


def require_requests(session):
    if not session.server.requests:
        raise ValueError(f"la orden no consultó el servidor. Revisá que lea su dirección de {session.options.server_env}")


def always(status):
    return lambda request: (status, {})


def inspect_gates(report, session):
    """Lo que tiene que frenar antes del primer pedido, bajo un agente."""
    options = session.options
    agent = {"AI_AGENT": "1"}
    if options.confirm_flag:
        if options.confirm_flag not in options.command:
            raise ValueError(f"la orden no lleva {options.confirm_flag}: sin él no hay nada que comparar")
        index = options.command.index(options.confirm_flag)
        width = 2 if options.command[index + 1:index + 2] and not options.command[index + 1].startswith("-") else 1
        status, output, error = session.run([*options.command[:index], *options.command[index + width:]], **agent)
        text = output + error
        problem = (f"{len(session.server.requests)} pedidos" if session.server.requests else status if status != USAGE
                   else next((name for name in (options.confirm_flag, "--dry-run") if name not in text), None))
        report.check("CLI122", problem is None, f"sin {options.confirm_flag}", actual=problem if problem is None or isinstance(problem, int) or " " in str(problem) else f"no nombra {problem}")
    if options.secret_env:
        previous = session.environment.pop(options.secret_env)
        status, _, _ = session.run(**agent)
        session.environment[options.secret_env] = previous
        count = len(session.server.requests)
        report.check("CLI123", status == USAGE and not count, f"sin {options.secret_env}", actual=f"{count} pedidos" if count else status)


def inspect_retry(report, session):
    """Todo contesta 503: el máximo que muestra la nota es el de intentos que hizo."""
    session.server.reply = always(UNAVAILABLE)
    _, output, error = session.run()
    attempts = max(Counter(session.server.requests).values(), default=0)
    if attempts < 2:
        raise ValueError(f"la orden no reintentó ningún pedido con un {UNAVAILABLE}")
    notes = [(int(current), int(limit)) for current, limit in RETRY_NOTE.findall(output + error)]
    problem = ("sin nota" if not notes else f"dice {notes[-1][1]} y son {attempts}" if any(limit != attempts for _, limit in notes)
               else "el intento pasa del máximo" if any(current > limit for current, limit in notes) else None)
    report.check("CLI130", problem is None, f"respuesta {UNAVAILABLE}", actual=problem)


def inspect_access(report, session):
    """La orden solo revisa permisos. Uno que no se pudo comprobar no es un permiso concedido."""
    for status_code in (FAILED, FORBIDDEN):
        session.server.reply = always(status_code)
        status, output, error = session.run()
        require_requests(session)
        problem = f"{len(session.writes)} escrituras" if session.writes else "salida 0" if status == 0 else "traza" if TRACE.search(output + error) else None
        report.check("CLI136", problem is None, f"respuesta {status_code}", actual=problem)


def inspect_live(report, session):
    """La orden lleva un valor con un error de tipeo y `--match` es el correcto, que está en la respuesta."""
    status, output, error = session.run()
    require_requests(session)
    text = output + error
    problem = (f"{len(session.writes)} escrituras" if session.writes else status if status != USAGE
               else "sin sugerencia" if not SUGGESTION.search(text) or session.options.match not in text else f"sin {LIST_FLAG}" if LIST_FLAG not in text else None)
    report.check("CLI135", problem is None, "valor inexistente", actual=problem)


def inspect_existing(report, session):
    """El recurso ya está en la respuesta: se avisa y no se crea otro."""
    status, output, error = session.run()
    require_requests(session)
    if status and not session.writes:
        raise ValueError(f"la orden salió con {status}: no se sabe si encontró el recurso. Corregila hasta que salga con 0 cuando ya existe")
    problem = f"{len(session.writes)} escrituras" if session.writes else None if (output + error).strip() else "sin aviso"
    report.check("CLI137", problem is None, "el recurso ya existe", actual=problem)


def inspect_decline(report, session, process):
    """`process` espera en la confirmación. Un «no» no es una falla."""
    before = len(session.writes)
    process.send("n")
    if process.is_running:
        process.send("enter")
    status = process.wait(session.options.timeout)
    writes = len(session.writes)
    report.check("CLI137", status == 0 and not writes and not before, "«no» en la confirmación", actual=f"{writes} escrituras" if writes else status)


def inspect_optional(report, session):
    """Un 403 en un paso que no hace falta para el resultado."""
    options = session.options
    session.server.reply = lambda request: (FORBIDDEN if request.path.startswith(options.optional) else 200, {"id": FIRST_ID})
    status, output, error = session.run()
    if not any(request.path.startswith(options.optional) for request in session.server.requests):
        raise ValueError(f"la orden no llamó a {options.optional}")
    has_warning = bool(SKIPPED_STEP.search(error))
    if "--json" in options.command:
        try:
            has_warning = bool(json.loads(output).get("warnings"))
        except (json.JSONDecodeError, AttributeError):
            has_warning = False
    report.check("CLI148", status == 0 and has_warning, options.optional, actual=status or (None if has_warning else "sin aviso"))


def is_private(path):
    return not stat.S_IMODE(path.stat().st_mode) & (stat.S_IRWXG | stat.S_IRWXO)


def inspect_record(report, session, directory):
    """Dos altas a la vez y otra después. `directory` no existe: lo crea el CLI."""
    options, counter, lock = session.options, iter(range(FIRST_ID, FIRST_ID + 100)), threading.Lock()

    def reply(request):
        with lock:
            return 200, {"id": next(counter)} if request.is_write else {}

    session.server.reply = reply
    command = [*options.command, options.record_flag, str(directory)]
    running = []
    try:
        for _ in range(PARALLEL_RUNS):
            running.append(subprocess.Popen(command, env=session.environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            start_new_session=True))
        codes = [process.wait(options.timeout) for process in running]
    finally:
        for process in running:
            if process.poll() is None:
                stop_tree(process)
    if any(codes):
        raise ValueError(f"la orden con {options.record_flag} salió con {max(codes)}")
    session.run(command)
    files = [path for path in directory.rglob("*") if path.is_file()] if directory.is_dir() else []
    stored = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in files)
    created = [str(FIRST_ID + index) for index in range(PARALLEL_RUNS + 1)]
    lost = [identifier for identifier in created if identifier not in stored]
    report.check("CLI140", not lost, "altas en paralelo", actual=f"faltan {len(lost)} de {len(created)}" if lost else None)
    if files:
        exposed = [path for path in (directory, *files) if not is_private(path)]
        report.check("CLI140", not exposed, "permisos", actual=oct(stat.S_IMODE(exposed[0].stat().st_mode)) if exposed else None)
    if lost:
        return
    status, output, error = session.run([*session.program, HISTORY_FLAG, options.record_flag, str(directory)])
    text = output + error
    positions = [text.find(identifier) for identifier in created]
    report.check("CLI140", status == 0 and min(positions) >= 0 and positions[-1] == min(positions), HISTORY_FLAG, actual=status or None)



RUNS = {"retry": inspect_retry, "access": inspect_access, "live": inspect_live, "existing": inspect_existing, "optional": inspect_optional}
NETWORK_PROFILES = (*RUNS, "record")
# Escriben en el servidor de prueba si el CLI está bien. El resto no debería escribir nunca.
WRITING_PROFILES = ("retry", "optional", "record")


def inspect_network(report, options, env):
    with TestServer() as server:
        session = Session(server, options, env)
        if options.responses:
            server.reply = load_responses(options.responses)
        if options.profile == "record":
            with tempfile.TemporaryDirectory() as directory:
                inspect_record(report, session, Path(directory) / "registro")
        else:
            RUNS[options.profile](report, session)


def inspect_confirmation(report, options, env, open_question):
    """`open_question(env)` llega hasta la confirmación."""
    with TestServer() as server:
        session = Session(server, options, env)
        if options.responses:
            server.reply = load_responses(options.responses)
        process = open_question(session.environment)
        if process is not None:
            try:
                inspect_decline(report, session, process)
            finally:
                process.close()
