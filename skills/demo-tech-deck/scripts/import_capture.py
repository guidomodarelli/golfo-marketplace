"""Importa una captura HTTP ya obtenida (archivo HAR) y extrae lo que puede ir a un panel REAL.

Uso:
  python3 -B -I scripts/import_capture.py <captura.har> --environment test \
      --match "POST /v1/reservations" --keep reservation_id --keep status [--output extracto.json]

No ejecuta pedidos ni abre la red: solo lee el archivo local. De la entrada elegida produce un JSON con
- `capture`: los metadatos que pide `response_panel(..., "real", capture=...)` (status, method,
  environment, captured_at, body_retained, body_received);
- `request`: método, URL sin query string y solo los headers no sensibles de ALLOWED_HEADERS;
- `excerpt`: los campos de la respuesta pedidos con `--keep` (rutas con puntos, índices numéricos
  para listas: `items.0.id`) y nada más.

Rechaza la entrada (sale con 1) si el entorno no es de prueba, si un campo pedido no existe o si el
extracto parece contener un secreto (mismo control que check_deck.py). Sale con 0 al escribir el
extracto. Solo usa la librería estándar de Python (3.9 o posterior).
"""
import argparse
import base64
import binascii
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit, urlunsplit

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import check_deck  # noqa: E402
import deck_components  # noqa: E402

# Headers que describen el formato del pedido; el resto (Authorization, Cookie, claves) nunca se copia.
ALLOWED_HEADERS = ("accept", "content-type", "idempotency-key")


class CaptureError(ValueError):
    """Entrada inválida: el mensaje dice qué corregir."""


def _select_entry(entries, match):
    """Elige la entrada por «MÉTODO ruta» (la primera que coincide) o la única entrada del archivo."""
    if match is None:
        if len(entries) != 1:
            raise CaptureError(f"el archivo tiene {len(entries)} entradas: elegí una con --match \"MÉTODO /ruta\"")
        return entries[0]
    method, _, path = match.partition(" ")
    for entry in entries:
        request = entry.get("request", {})
        if request.get("method", "").upper() == method.upper() and urlsplit(request.get("url", "")).path == path:
            return entry
    raise CaptureError(f"ninguna entrada coincide con --match {match!r}")


def _host_and_port(url):
    """Autoridad de la URL sin credenciales: solo host y puerto."""
    host = url.hostname or ""
    if ":" in host:  # IPv6
        host = f"[{host}]"
    return f"{host}:{url.port}" if url.port else host


def _field(document, dotted_path):
    """Devuelve el valor en una ruta con puntos; los segmentos numéricos indexan listas."""
    current = document
    for segment in dotted_path.split("."):
        if isinstance(current, list) and segment.isdigit() and int(segment) < len(current):
            current = current[int(segment)]
        elif isinstance(current, dict) and segment in current:
            current = current[segment]
        else:
            raise CaptureError(f"la respuesta no tiene el campo {dotted_path!r}")
    return current


def import_capture(har, environment, match=None, keep=()):
    """Devuelve el extracto {capture, request, excerpt} de una entrada de un HAR ya cargado."""
    if environment not in deck_components.CAPTURE_ENVIRONMENTS:
        raise CaptureError(
            f"entorno {environment!r} no admitido (usar {', '.join(deck_components.CAPTURE_ENVIRONMENTS)})"
        )
    entries = har.get("log", {}).get("entries") if isinstance(har, dict) else None
    if not isinstance(entries, list) or not entries:
        raise CaptureError("el archivo no es un HAR con log.entries")
    entry = _select_entry(entries, match)
    request, response = entry.get("request", {}), entry.get("response", {})
    content = response.get("content", {})
    body_text = content.get("text") or ""
    if body_text and str(content.get("encoding", "")).lower() == "base64":
        try:
            body_text = base64.b64decode(body_text, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError) as decode_error:  # ValueError: texto no ASCII
            raise CaptureError("content.text dice estar en base64 pero no se pudo decodificar como UTF-8") from decode_error
    # Un HAR puede omitir content.text aunque el servidor haya mandado cuerpo: lo dicen los tamaños.
    body_received = bool(body_text) or any(
        isinstance(size, int) and size > 0 for size in (content.get("size"), response.get("bodySize"))
    )
    excerpt = {}
    if keep:
        if not body_text:
            raise CaptureError("la captura no conserva el cuerpo de la respuesta: no se pueden extraer campos con --keep")
        try:
            body = json.loads(body_text)
        except ValueError as parse_error:
            raise CaptureError("el cuerpo de la respuesta no es JSON: no se pueden extraer campos con --keep") from parse_error
        excerpt = {path: _field(body, path) for path in keep}
    url = urlsplit(request.get("url", ""))
    extract = {
        "capture": {
            "status": response.get("status"),
            "method": request.get("method", "").upper(),
            "environment": environment,
            "captured_at": entry.get("startedDateTime"),
            "body_retained": bool(excerpt),
            "body_received": body_received,
        },
        "request": {
            "method": request.get("method", "").upper(),
            # Sin usuario ni clave («https://usuario:clave@host»), sin query string ni fragmento.
            "url": urlunsplit((url.scheme, _host_and_port(url), url.path, "", "")),
            "headers": [
                [header["name"], header["value"]]
                for header in request.get("headers", [])
                if header.get("name", "").lower() in ALLOWED_HEADERS
            ],
        },
        "excerpt": excerpt,
    }
    # Valida los metadatos con la misma regla del panel REAL, así el extracto no falla al renderizar.
    deck_components.response_panel("", "", "", "real", capture=extract["capture"])
    secrets = check_deck._secret_problems("extracto", (json.dumps(excerpt, ensure_ascii=False),))
    if secrets:
        raise CaptureError("el extracto parece contener un secreto: " + "; ".join(problem.message for problem in secrets))
    return extract


def main(argv=None):
    parser = argparse.ArgumentParser(description="Extrae de un HAR local los datos de un panel REAL, sin ejecutar pedidos.")
    parser.add_argument("har", type=Path, help="Captura HTTP ya obtenida, en formato HAR (JSON).")
    parser.add_argument("--environment", required=True, help="Entorno de prueba donde se tomó la captura.")
    parser.add_argument("--match", help="Entrada a usar, como «POST /v1/reservations». Obligatorio si hay varias.")
    parser.add_argument("--keep", action="append", default=[], help="Campo de la respuesta a conservar (repetible).")
    parser.add_argument("--output", type=Path, help="Archivo donde escribir el extracto (por defecto, stdout).")
    arguments = parser.parse_args(argv)
    try:
        har = json.loads(arguments.har.read_text(encoding="utf-8"))
        extract = import_capture(har, arguments.environment, arguments.match, arguments.keep)
    except OSError as read_error:
        print(f"✗ import_capture: no se pudo leer {arguments.har}: {read_error.strerror}", file=sys.stderr)
        return 1
    except ValueError as invalid:  # JSON inválido, CaptureError o metadatos rechazados por response_panel
        print(f"✗ import_capture: {arguments.har}: {invalid}", file=sys.stderr)
        return 1
    text = json.dumps(extract, ensure_ascii=False, indent=2) + "\n"
    if arguments.output:
        arguments.output.write_text(text, encoding="utf-8")
        print(f"✓ import_capture: extracto en {arguments.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
