"""Cliente de prueba. Solo la confirmación final habilita la API de loopback."""
import os
import json
import sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from cli_prompts import Choice, PromptSession

url = sys.argv[1]
details = {"plan": "🛡️ Destino\n" + "Dato largo 🗑️ " * 100 + "\nÚltimo dato"}


def validate(value):
    return None if value.isascii() and value.isdigit() and len(value) == 3 else "Faltan tres dígitos"


def step(answers):
    if not answers:
        return session.select("Sección", [Choice("alta", "Crear", icon="🛡️", description="dato " * 200 if os.getenv("LONG_OPTION") else ""), Choice("baja", "Borrar", icon="🗑️")], default="alta")
    if len(answers) == 1:
        return session.text("Código", placeholder="000", validate=validate, local=True)
    if len(answers) == 2:
        return session.select("Revisar", [Choice("plan", "Ver plan"), Choice("run", "Ejecutar")], details=details, transient=True)
    if len(answers) == 3:
        return session.confirm("¿Aplicar?", destructive=answers[0] == "baja", transient=True)


if len(sys.argv) > 2:
    action, code = sys.argv[2:4]
    if validate(code) or "--yes" not in sys.argv:
        sys.exit(2)
else:
    with PromptSession("demo") as session:
        action, code, _, accepted = session.capture(step)
    if not accepted:
        sys.exit(0)

request = Request(url, json.dumps({"code": code}).encode(), method="POST" if action == "alta" else "DELETE",
                  headers={"Authorization": "Bearer ficticio", "Content-Type": "application/json"})
try:
    with urlopen(request, timeout=3) as response:
        print(response.status)
except HTTPError as error:
    print(request.method, "/demo", error.code, error.headers.get("X-Request-ID"), file=sys.stderr)
    sys.exit(1)
