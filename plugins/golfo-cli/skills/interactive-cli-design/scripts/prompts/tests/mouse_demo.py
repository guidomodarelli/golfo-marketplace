"""Preguntas para los tests de mouse y grupos. `mouse-demo.mjs` hace lo mismo en Node."""
import json
import os
import sys

from cli_prompts import Choice, PromptSession

ACTIONS = [Choice(name) for name in ("crear", "copiar", "importar", "renombrar", "pausar", "borrar")]
GROUPS = [(0, "Crear"), (3, "Cambiar")]

with PromptSession("mouse-demo", fixed_header=os.getenv("FIXED_HEADER") == "1") as session:
    answers = [session.select("Acción", ACTIONS, groups=GROUPS),
               session.multiselect("Zonas", [Choice("norte"), Choice("sur"), Choice("este")]),
               session.confirm("¿Borrar todo?", destructive=True), session.confirm("¿Crear otra?")]
print(json.dumps(answers, separators=(",", ":")))
sys.exit(0)
