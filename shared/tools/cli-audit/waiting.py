"""Esperas: ritmo del spinner, latido sin terminal, tope de tiempo y demoras que no hacen falta.

La orden se ejecuta varias veces. Usá una simulación o datos de prueba."""

import json
import os
import queue
import re
import signal
import statistics
import subprocess
import sys
import threading
import time

from environment import agent_free
from outcome import SPINNER
from pty_harness import PtyProcess

SAMPLE_SECONDS, POLL = 2.5, 0.004
# La skill pide 80–120 ms. El margen es lo que tarda en repartir el tiempo una máquina ocupada.
FASTEST, SLOWEST = 0.06, 0.2
MINIMUM_FRAMES = 5
ELAPSED = re.compile(r"\d+:\d\d|\d+(?:[.,]\d+)?\s?s\b")
HEARTBEAT_MARGIN = 3
STILL_FRAMES = 1
SPEED_RUNS = 5
DEADLINE_SECONDS, DEADLINE_MARGIN = 1, 4
TIMEOUT_CODE = "timeout"


def frame_times(process, seconds):
    """Cuándo apareció cada cuadro distinto y el último renglón que lo tuvo."""
    times, last, line = [], None, ""
    limit = time.monotonic() + seconds
    while time.monotonic() < limit and process.is_running:
        raw = process.raw
        found = SPINNER.findall(raw)
        if found and (len(found), found[-1]) != last:
            if last is None or found[-1] != last[1]:
                times.append(time.monotonic())
                line = next((row for row in reversed(process.snapshot().viewport().splitlines()) if SPINNER.search(row)), line)
            last = (len(found), found[-1])
        time.sleep(POLL)
    return times, line


def inspect_spinner(report, process, options):
    times, line = frame_times(process, SAMPLE_SECONDS)
    if len(times) < MINIMUM_FRAMES:
        report.check("VIS054", False, "spinner", actual=f"{len(times)} cuadros")
        return
    interval = statistics.median(after - before for before, after in zip(times, times[1:]))
    report.check("VIS054", FASTEST <= interval <= SLOWEST, "ritmo", actual=f"{round(interval * 1000)} ms")
    if times[-1] - times[0] > 1:
        report.check("VIS054", ELAPSED.search(SPINNER.sub("", line)) is not None, "tiempo transcurrido")
    try:
        process.wait(options.timeout)
    except AssertionError:
        return
    report.check("VIS054", SPINNER.search(process.snapshot().viewport()) is None, "al terminar", actual="quedó un cuadro")


def stop_tree(process):
    """Corta el proceso y los que haya lanzado: un hijo que sigue vivo mantiene abierta la salida."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdin=subprocess.DEVNULL, capture_output=True, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # ya terminaron todos (macOS contesta con el segundo si solo queda un zombi)
    if process.poll() is None:
        process.kill()
    process.wait()


def longest_silence(command, env, timeout):
    """El hueco más largo entre dos escrituras, sin terminal, y todo lo que se escribió. Nunca tarda más que `timeout`."""
    started = time.monotonic()
    process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    written = queue.Queue()

    def read():
        # Un hijo en otra sesión sobrevive a `stop_tree`. Leer en un hilo evita que eso frene la auditoría.
        with process.stdout as stream:
            while chunk := stream.read1(65536):
                written.put((time.monotonic(), chunk))
        written.put((time.monotonic(), b""))

    threading.Thread(target=read, daemon=True).start()
    previous, longest, chunks = started, 0.0, []
    try:
        while True:
            try:
                now, chunk = written.get(timeout=max(0, started + timeout - time.monotonic()))
            except queue.Empty:
                now, chunk = time.monotonic(), b""
            longest, previous = max(longest, now - previous), now
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        stop_tree(process)
    return longest, b"".join(chunks).decode("utf-8", errors="replace")


def inspect_wait(report, process, options, env):
    inspect_spinner(report, process, options)
    longest, output = longest_silence(options.command, env, options.timeout)
    report.check("VIS054", SPINNER.search(output) is None, "sin terminal", actual="spinner")
    # Una corrida más corta que un latido no prueba nada.
    if longest > options.heartbeat or output.count("\n") and longest * 2 > options.heartbeat:
        report.check("CLI150", longest <= options.heartbeat + HEARTBEAT_MARGIN * min(1, options.heartbeat / 20), "sin terminal", actual=f"{longest:.1f} s callado")
    if options.still_env:
        name, _, value = options.still_env.partition("=")
        still = PtyProcess(options.command, env={**env, name: value or "1"}, rows=options.rows, columns=options.columns)
        try:
            still.expect(options.at, options.timeout)
            times, _ = frame_times(still, SAMPLE_SECONDS / 2)
            report.check("VIS055", len(times) <= STILL_FRAMES, name, actual=f"{len(times)} cuadros")
        except AssertionError:
            report.check("CLI012", False, name)
        finally:
            still.close()


def median_seconds(command, env, timeout):
    samples = []
    for _ in range(SPEED_RUNS):
        started = time.monotonic()
        subprocess.run(command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
        samples.append(time.monotonic() - started)
    return statistics.median(samples)


def inspect_speed(report, options, env, program):
    """La misma instalación con `--version` mide el arranque. Lo que sobra es trabajo o una pausa."""
    extra = median_seconds(options.command, env, options.timeout) - median_seconds([*program, "--version"], env, options.timeout)
    report.check("VIS056", extra <= options.budget, "tiempo sobre --version", actual=f"{round(extra * 1000)} ms")


def inspect_deadline(report, options, env):
    """La orden espera más de un segundo. Con el tope, sale enseguida y dice cómo seguir."""
    started = time.monotonic()
    command = [*options.command, options.limit_flag, str(DEADLINE_SECONDS)]
    try:
        result = subprocess.run(command, env={**agent_free(env), "AI_AGENT": "1"}, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=DEADLINE_SECONDS + DEADLINE_MARGIN)
    except subprocess.TimeoutExpired:
        report.check("CLI131", False, options.limit_flag, actual="no respeta el tope")
        return
    if result.returncode == 0:
        raise ValueError(f"la orden terminó bien en {time.monotonic() - started:.1f} s. Usá una que espere más de {DEADLINE_SECONDS} s")
    output = result.stdout.decode("utf-8", errors="replace")
    problem = None
    if "--json" in options.command:
        try:
            document = json.loads(output)
        except json.JSONDecodeError:
            document = {}
        error = document.get("error") if isinstance(document, dict) else None
        problem = ("error.code" if not isinstance(error, dict) or error.get("code") != TIMEOUT_CODE
                   else "resume_command" if not document.get("resume_command") else "done" if not isinstance(document.get("done"), list) else None)
    elif not result.stderr.strip():
        problem = "sin mensaje"
    report.check("CLI131", problem is None, options.limit_flag, actual=problem)
