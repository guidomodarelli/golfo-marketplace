"""Mensaje de un fallo sin prever, apto para `error.message` de `--json`: nombra la causa y tapa lo que podría ser una
credencial. Todo cambio va también en `node/safe-message.mjs`, con su caso en `tests/run-cli.test.mjs`."""

import re

HIDDEN = "••••••"
MAXIMUM_LENGTH = 200
MINIMUM_SECRET_LENGTH = 4
CREDENTIALS = (
    (re.compile(r"(://)[^\s/@]+@"), rf"\1{HIDDEN}@"),
    (re.compile(r"\b(bearer|basic)\s+[^\s\"',;]+", re.IGNORECASE | re.ASCII), rf"\1 {HIDDEN}"),
    (re.compile(r"([a-zA-Z0-9_-]*(?:token|secret|password|passwd|authorization|cookie|api[_-]?key|clave|contraseña)[\"']?\s*[=:]\s*)"
                r"(?!(?:bearer|basic)\s)(?:\"[^\"]*\"|'[^']*'|[^\s\"',;&]+)", re.IGNORECASE), rf"\1{HIDDEN}"),
    (re.compile(r"[A-Za-z0-9_]{32,}"), HIDDEN),
)


def unexpected_message(error, secrets=()):
    """Una línea con el tipo de error y su mensaje. `secrets` son valores que nunca pueden aparecer, como el contenido de
    un `--token-file`."""
    detail = str(error)
    for secret in secrets:
        if len(secret) >= MINIMUM_SECRET_LENGTH:
            detail = detail.replace(secret, HIDDEN)
    detail = re.split(r"\r?\n", detail.strip(), maxsplit=1)[0]
    for pattern, replacement in CREDENTIALS:
        detail = pattern.sub(replacement, detail)
    if len(detail) > MAXIMUM_LENGTH:
        detail = detail[:MAXIMUM_LENGTH] + "…"
    return f"Falló sin un motivo previsto ({type(error).__name__}" + (f"): {detail}" if detail else ").")
