"""Un CLI que crea pedidos por HTTP y revisa todo antes de escribir. `NETWORK_DEMO_FAULT` rompe una sola regla de red."""
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

FAULT, API = os.environ.get("NETWORK_DEMO_FAULT", ""), os.environ["DEMO_API"]
MAXIMUM_ATTEMPTS, RETRY_PAUSE = 3, 0.02
ENDLESS_SECONDS = 60
TEMPORARY, FORBIDDEN = 503, 403
PRIVATE_FILE, PRIVATE_DIRECTORY, OPEN_FILE = 0o600, 0o700, 0o644
EXIT_FAILED, EXIT_USAGE = 1, 2
action, *arguments = sys.argv[1:]


def value_of(flag):
    return arguments[arguments.index(flag) + 1] if flag in arguments else None


def say(message):
    print(message, file=sys.stderr)


def call(method, path):
    request = urllib.request.Request(API + path, method=method, data=b"{}" if method == "POST" else None)
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def retry():
    """Un GET se puede repetir. El máximo de la nota es el mismo que corta el ciclo."""
    shown = MAXIMUM_ATTEMPTS + (2 if FAULT == "maximo" else 0)
    for attempt in range(1, MAXIMUM_ATTEMPTS + 1):
        try:
            return call("GET", "/orders") and 0
        except urllib.error.HTTPError as error:
            if attempt == MAXIMUM_ATTEMPTS or error.code != TEMPORARY:
                say(f"La API respondió {error.code} después de {attempt} intentos.")
                return EXIT_FAILED
            if FAULT != "sin-nota":
                say(f"Reintentando, {attempt + 1}/{shown}")
            time.sleep(RETRY_PAUSE)


def access():
    try:
        call("GET", "/permissions")
    except urllib.error.HTTPError as error:
        say("Falta el permiso orders:write." if error.code == FORBIDDEN else f"No se pudo comprobar el permiso: HTTP {error.code}.")
        if FAULT == "permiso-escribe":
            create()
        return 0 if FAULT == "permiso-ok" and error.code != FORBIDDEN else EXIT_FAILED
    return 0


def create():
    try:
        return call("POST", "/orders")
    except urllib.error.HTTPError as error:
        say(f"No se pudo crear el pedido: HTTP {error.code}.")
        return {}


def live():
    """El estado se compara con los que devuelve la API antes de crear nada."""
    status, available = value_of("--status"), ["active", "inactive"] if FAULT == "vivo-copiado" else call("GET", "/statuses")
    if FAULT == "vivo-tarde":
        create()
    if status not in available:
        near = "" if FAULT == "sin-parecido" else f" ¿Quisiste decir {next(item for item in available if item[0] == status[0])}?"
        say(f"--status: {status} no existe.{near}" + ("" if FAULT == "sin-lista" else " Mirá --list."))
        return EXIT_USAGE
    return 0


def existing():
    if FAULT == "existe-antes":
        say("Falta --token-file.")
        return EXIT_USAGE
    if FAULT == "existe-corta":
        call("GET", "/orders")
        say("No se pudo leer la respuesta.")
        return EXIT_FAILED
    if call("GET", "/orders"):
        if FAULT != "existe-callado":
            say("El pedido ya existe: no se creó otro.")
        if FAULT != "existe-duplica":
            return 0
    create()
    return 0


def confirm():
    sys.stderr.write("? ¿Crear el pedido? (S/n) ")
    sys.stderr.flush()
    if input().strip().lower() in ("n", "no"):
        if FAULT == "no-crea":
            create()
        say("No se creó nada.")
        return EXIT_FAILED if FAULT == "no-falla" else 0
    create()
    return 0


def optional():
    create()
    warnings = []
    try:
        call("POST", "/labels")
    except urllib.error.HTTPError as error:
        if FAULT == "opcional-corta":
            return EXIT_FAILED
        warnings = [] if FAULT == "opcional-callado" else [f"Etiqueta pendiente: HTTP {error.code}, falta el permiso."]
    for warning in warnings:
        say(warning)
    if "--json" in arguments:
        print(json.dumps({"ok": True, "data": {}, "warnings": warnings}))
    return 0


def record():
    """Un archivo por alta: dos corridas a la vez no se pisan."""
    directory = Path(value_of("--output-dir"))
    if FAULT == "no-termina":
        with open(os.environ["NETWORK_DEMO_LOG"], "a", encoding="utf-8") as log:
            log.write(f"{os.getpid()}\n")
        time.sleep(ENDLESS_SECONDS)
    if "--history" in arguments:
        found = sorted(directory.glob("*.json"), key=lambda path: json.loads(path.read_text(encoding="utf-8"))["at"], reverse=FAULT != "orden")
        print("\n".join(str(json.loads(path.read_text(encoding="utf-8"))["id"]) for path in found))
        return 0
    created = call("POST", "/orders")["id"]
    directory.mkdir(parents=True, exist_ok=True, mode=PRIVATE_DIRECTORY)
    target = directory / ("ultimo.json" if FAULT == "pisa" else f"{created}.json")
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OPEN_FILE if FAULT == "permisos" else PRIVATE_FILE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump({"id": created, "at": time.time_ns()}, file)
    return 0


def gate():
    """Producción se confirma por flag antes de cualquier pedido."""
    if "--confirm-prod" not in arguments:
        if FAULT == "consulta-antes":
            call("GET", "/orders")
        say("Producción pide --confirm-prod." + ("" if FAULT == "sin-ensayo" else " Para ver el plan, --dry-run."))
        return 0 if FAULT == "sin-freno" else EXIT_USAGE
    if "--dry-run" in arguments:
        return 0
    try:
        call("POST", "/orders")
    except urllib.error.HTTPError as error:
        say(f"No se pudo crear el pedido: HTTP {error.code}.")
        return EXIT_FAILED
    return 0


sys.exit({"retry": retry, "access": access, "live": live, "existing": existing, "confirm": confirm, "optional": optional, "record": record, "gate": gate}[action]())
