"""Un CLI que crea un recurso por HTTP. `REMOTE_DEMO_FAULT` rompe una sola regla de red."""
import json
import os
import sys
import urllib.error
import urllib.request

FAULT, TOKEN = os.environ.get("REMOTE_DEMO_FAULT", ""), os.environ.get("DEMO_TOKEN", "").strip()
API = os.environ["DEMO_API"] if FAULT != "otra-variable" else None


def call(method, path, body=b"{}"):
    request = urllib.request.Request(API + path, method=method, headers={"Authorization": f"Bearer {TOKEN}"}, data=body if method == "POST" else None)
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def create_batch():
    """Sigue con el resto aunque uno falle: son escrituras distintas a la misma ruta. En partes, urllib no manda el largo."""
    failed = 0
    for name in ("uno", "dos"):
        body = json.dumps({"name": name}).encode()
        try:
            call("POST", "/items", iter([body]) if FAULT == "lote-en-partes" else body)
        except urllib.error.HTTPError as error:
            print(f"No se pudo crear {name}: la API respondió {error.code}.", file=sys.stderr)
            failed += 1
    return int(bool(failed))


def create():
    if API is None:
        return 0
    path = "/items" + (f"?token={TOKEN}" if FAULT == "direccion" else "")
    for attempt in range(2):
        try:
            call("POST", path)
            return 0
        except urllib.error.HTTPError as error:
            if FAULT == "traza":
                raise
            # Un 5xx puede haber creado el recurso: antes de repetir se lee.
            can_retry = error.code >= 500 or FAULT == "insiste"
            if attempt or not can_retry:
                print(f"La API respondió {error.code}." + (f" Token {TOKEN}" if FAULT == "secreto" else ""), file=sys.stderr)
                return 0 if FAULT == "exito" else 1
            if FAULT == "lee-otra-cosa":
                call("GET", "/health")
            elif FAULT not in ("a-ciegas", "insiste") and call("GET", "/items/demo"):
                return 0


if not TOKEN:
    if FAULT == "sin-secreto":
        call("GET", "/items")
    print("Falta DEMO_TOKEN.", file=sys.stderr)
    sys.exit(2)
if "--dry-run" in sys.argv and FAULT != "ensayo":
    print("Se crearía 1 recurso.")
    sys.exit(0)
sys.exit(create_batch() if FAULT.startswith("lote") else create())
