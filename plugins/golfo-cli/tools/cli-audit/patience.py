"""Pausas que no dependen de lo ocupada que esté la máquina."""

import os
import time
from pathlib import Path

POLL_SECONDS = 0.01
EXACT_SECONDS = 0.1  # una pausa menor separa a propósito las partes de una tecla: alargarla cambia lo que se prueba
MAXIMUM_FACTOR = 15  # una máquina muy cargada alarga la pausa, pero no la hace infinita
NANOSECONDS = 1e9
PROC = Path("/proc")


def _tasks(pid):
    """Los hilos de un proceso y de sus hijos."""
    for task in (PROC / str(pid) / "task").iterdir():
        yield task
        for child in (task / "children").read_text().split():
            yield from _tasks(child)


def _queue_waits(pid):
    """Segundos que cada hilo esperó un turno de CPU y si alguno lo espera ahora. En `schedstat` es el segundo número."""
    waits, is_queued = {}, False
    for task in _tasks(pid):
        waits[task.name] = int((task / "schedstat").read_text().split()[1]) / NANOSECONDS
        is_queued = is_queued or (task / "stat").read_text().rpartition(")")[2].split()[0] == "R"
    return waits, is_queued


def pause_for(pid, seconds):
    """Espera `seconds` sin contar lo que `pid` o este proceso pasaron en la cola de la CPU. Donde no se puede medir, es una
    espera común."""
    if seconds < EXACT_SECONDS:
        time.sleep(seconds)
        return
    started = time.monotonic()
    try:
        initial = {**_queue_waits(pid)[0], **_queue_waits(os.getpid())[0]}
    except (OSError, ValueError, IndexError):
        time.sleep(seconds)
        return
    time.sleep(seconds)
    while time.monotonic() - started < seconds * MAXIMUM_FACTOR:
        try:
            child, is_queued = _queue_waits(pid)
            waits = {**child, **_queue_waits(os.getpid())[0]}
        except (OSError, ValueError, IndexError):
            return  # el proceso terminó
        # Los hilos esperan a la vez: cuenta la espera más larga, no la suma.
        longest = max((wait - initial.get(task, 0) for task, wait in waits.items()), default=0)
        if not is_queued and time.monotonic() - started - longest >= seconds:
            return
        time.sleep(POLL_SECONDS)
